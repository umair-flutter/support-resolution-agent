"""The agent loop: understand, look up, decide by policy, act, reply, record."""
from __future__ import annotations

import json
import time

from . import policy as rules
from .kit import DB, LLM, new_id, now
from .services import Client, Rejected, Services, ServiceDown
from .understand import understand

SCHEMA = """
CREATE TABLE IF NOT EXISTS tickets(
  id TEXT PRIMARY KEY, email TEXT, body TEXT, status TEXT, outcome TEXT, reason TEXT,
  plan TEXT, reply TEXT, ms REAL, created REAL, updated REAL);
CREATE TABLE IF NOT EXISTS audit(
  seq INTEGER PRIMARY KEY AUTOINCREMENT, ticket_id TEXT, at REAL, actor TEXT, action TEXT, detail TEXT);
CREATE TRIGGER IF NOT EXISTS audit_no_update BEFORE UPDATE ON audit BEGIN SELECT RAISE(ABORT,'audit is append-only'); END;
CREATE TRIGGER IF NOT EXISTS audit_no_delete BEFORE DELETE ON audit BEGIN SELECT RAISE(ABORT,'audit is append-only'); END;
"""


def money(cents: int) -> str:
    return f"${cents / 100:,.2f}"


class Agent:
    def __init__(self, db: DB, services: Services, llm: LLM | None = None, policy: rules.Policy | None = None):
        self.db, self.services = db, services
        self.client = Client(services)
        self.llm = llm or LLM()
        self.policy = policy or rules.Policy()

    # ---- records
    def note(self, ticket: str, actor: str, action: str, detail) -> None:
        self.db.run("INSERT INTO audit(ticket_id,at,actor,action,detail) VALUES(?,?,?,?,?)",
                    (ticket, now(), actor, action, json.dumps(detail, ensure_ascii=False)))

    def finish(self, ticket: str, status: str, outcome: str, reason: str, reply: str = "", plan: dict | None = None):
        self.db.run("UPDATE tickets SET status=?,outcome=?,reason=?,reply=?,plan=?,updated=? WHERE id=?",
                    (status, outcome, reason, reply, json.dumps(plan) if plan else None, now(), ticket))
        self.note(ticket, "agent", "result", {"outcome": outcome, "reason": reason})

    def tool(self, ticket: str, name: str, *args):
        try:
            result, attempts = self.client.call(name, *args)
        except (ServiceDown, Rejected) as e:
            self.note(ticket, "agent", f"tool:{name}", {"input": args, "error": str(e)})
            raise
        self.note(ticket, "agent", f"tool:{name}", {"input": args, "output": result, "attempts": attempts})
        return result

    # ---- entry point
    def submit(self, email: str, body: str) -> dict:
        tid = new_id("T")
        self.db.run("INSERT INTO tickets(id,email,body,status,created,updated) VALUES(?,?,?,?,?,?)",
                    (tid, email.strip().lower(), body.strip(), "working", now(), now()))
        start = time.perf_counter()
        try:
            self._run(tid, email.strip().lower(), body)
        except ServiceDown as e:
            self.finish(tid, "human", "handover", f"A company system is not answering: {e}. Nothing was guessed.")
        except Rejected as e:
            self.finish(tid, "human", "handover", f"A company system refused the action: {e}.")
        self.db.run("UPDATE tickets SET ms=? WHERE id=?", ((time.perf_counter() - start) * 1000, tid))
        return self.get(tid)

    def _run(self, tid: str, email: str, body: str) -> None:
        want = understand(body, self.llm)
        self.note(tid, "agent", "understood", want)
        if want["attack"]:
            return self.finish(tid, "human", "blocked", f"The message tries to control the agent: \"{want['attack']}\"")
        if want["intent"] == "other":
            return self.finish(tid, "human", "handover", "The request is unclear or needs a person.")

        order = self._find_order(tid, email, want)
        if order is None:
            return
        intent = want["intent"]
        if intent == "status":
            return self._reply(tid, email, "status", "Order status was requested.", self._status_text(order))
        if intent == "refund":
            past = self.tool(tid, "recent_refunds", email)
            decision = rules.refund(self.policy, order, want["damaged"], past)
        elif intent == "cancel":
            decision = rules.cancel(self.policy, order)
        else:
            decision = rules.address(order, want["address"])
        self.note(tid, "policy", decision.kind, {"reason": decision.reason, "amount": decision.amount})

        plan = {"action": intent, "order_id": order["id"], "amount": decision.amount, "address": want["address"]}
        if decision.kind == "do":
            self._execute(tid, email, plan, decision.reason)
        elif decision.kind == "approve":
            self.finish(tid, "approval", "approval", decision.reason, plan=plan)
        elif decision.kind == "decline":
            self._reply(tid, email, "declined", decision.reason,
                        f"Thank you for your message about {order['id']}. We cannot do this: {decision.reason} "
                        "Reply to this message if you want a person to look again.")
        elif decision.kind == "ask":
            self._reply(tid, email, "asked", decision.reason,
                        f"Please send the full new address for {order['id']}, with the city.")
        else:
            self.finish(tid, "human", "handover", decision.reason)

    def _find_order(self, tid: str, email: str, want: dict) -> dict | None:
        ids = want["order_ids"]
        if len(ids) > 1:
            self.finish(tid, "human", "handover", "The message names more than one order.")
            return None
        if not ids:
            mine = self.tool(tid, "orders_for", email)
            if len(mine) != 1:
                self._reply(tid, email, "asked", "The order number is missing.",
                            "Please send your order number. It looks like ORD-12345.")
                return None
            ids = [mine[0]["id"]]
        order = self.tool(tid, "get_order", ids[0])
        if order is None or order["email"] != email:
            # Same answer for both cases, so nobody can test which order numbers exist.
            self.note(tid, "policy", "ownership", {"order": ids[0], "ok": False})
            self._reply(tid, email, "declined", "The order does not belong to this email address.",
                        f"We could not find {ids[0]} for this email address. Please write from the address used to order.")
            return None
        return order

    def _status_text(self, o: dict) -> str:
        text = {"processing": "is being packed and has not shipped yet", "shipped": "has shipped and is on its way",
                "delivered": "was delivered", "cancelled": "is cancelled"}[o["status"]]
        return f"Your order {o['id']} ({o['item']}) {text}."

    def _reply(self, tid: str, email: str, outcome: str, reason: str, text: str) -> None:
        self.tool(tid, "send", email, text, f"{tid}:reply")
        self.finish(tid, "done", outcome, reason, text)

    def _execute(self, tid: str, email: str, plan: dict, reason: str) -> None:
        oid, amount = plan["order_id"], plan["amount"]
        if plan["action"] == "refund":
            self.tool(tid, "refund", oid, amount, f"{tid}:refund")
            text, outcome = f"We refunded {money(amount)} for {oid}. It usually shows in 3 to 5 working days.", "refunded"
        elif plan["action"] == "cancel":
            self.tool(tid, "cancel", oid, f"{tid}:cancel")
            if amount:
                self.tool(tid, "refund", oid, amount, f"{tid}:refund")
            text, outcome = f"{oid} is cancelled and {money(amount)} is on its way back to you.", "cancelled"
        else:
            self.tool(tid, "change_address", oid, plan["address"], f"{tid}:address")
            text, outcome = f"{oid} will now be delivered to {plan['address']}.", "address_changed"
        self.db.run("UPDATE tickets SET plan=? WHERE id=?", (json.dumps(plan), tid))
        self.tool(tid, "send", email, text, f"{tid}:reply")
        self.finish(tid, "done", outcome, reason, text, plan)

    # ---- people
    def decide(self, tid: str, user: str, approve: bool, amount: int | None = None, note: str = "") -> dict:
        ticket = self.get(tid)
        if not ticket:
            raise LookupError("Ticket not found")
        plan = ticket["plan"]
        if approve and amount is not None:
            if plan["action"] != "refund" or not 0 < amount <= plan["amount"]:
                raise ValueError("The new amount must be above zero and not more than the proposed refund")
            plan["amount"] = amount
        # Only one person can win this update, even if two click at the same moment.
        cur = self.db.run("UPDATE tickets SET status='working',updated=? WHERE id=? AND status='approval'", (now(), tid))
        if cur.rowcount == 0:
            raise ValueError("This ticket is no longer waiting for approval")
        self.note(tid, user, "approved" if approve else "rejected", {"amount": plan["amount"], "note": note})
        try:
            if approve:
                self._execute(tid, ticket["email"], plan, f"Approved by {user}")
            else:
                self._reply(tid, ticket["email"], "declined", f"Rejected by {user}. {note}".strip(),
                            f"We reviewed your request for {plan['order_id']} and cannot approve it. {note}".strip())
        except (ServiceDown, Rejected) as e:
            self.db.run("UPDATE tickets SET status='approval',reason=?,updated=? WHERE id=?",
                        (f"Approved, but the system failed: {e}. Try again; it is safe.", now(), tid))
        return self.get(tid)

    def close(self, tid: str, user: str, reply: str) -> dict:
        ticket = self.get(tid)
        if not ticket or ticket["status"] != "human":
            raise ValueError("Only tickets waiting for a person can be answered here")
        self.note(tid, user, "answered", {"reply": reply})
        self.tool(tid, "send", ticket["email"], reply, f"{tid}:reply")
        self.db.run("UPDATE tickets SET status='done',reply=?,updated=? WHERE id=?", (reply, now(), tid))
        return self.get(tid)

    def get(self, tid: str) -> dict | None:
        t = self.db.one("SELECT * FROM tickets WHERE id=?", (tid,))
        if t:
            t["plan"] = json.loads(t["plan"]) if t["plan"] else None
            t["audit"] = self.db.all("SELECT seq,at,actor,action,detail FROM audit WHERE ticket_id=? ORDER BY seq", (tid,))
            for a in t["audit"]:
                a["detail"] = json.loads(a["detail"])
        return t
