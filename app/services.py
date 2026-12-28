"""Three simulated company systems: orders, payments and the help desk's mailer.

They behave like real ones: they can be slow, fail, or finish the work and then lose
the reply. The agent only talks to them through Client, which retries safely.

The mailer always saves each reply in the mails table. When SMTP is set up (see
app/mailer.py), it also delivers the reply as a real email.
"""
from __future__ import annotations

import random
import time

from .kit import DB, new_id, now
from .mailer import Mailer, MailError

SCHEMA = """
CREATE TABLE IF NOT EXISTS orders(
  id TEXT PRIMARY KEY, email TEXT, item TEXT, total INTEGER, status TEXT,
  address TEXT, delivered_at REAL, final_sale INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS refunds(
  id TEXT PRIMARY KEY, idem_key TEXT UNIQUE NOT NULL, order_id TEXT, amount INTEGER, at REAL);
CREATE TABLE IF NOT EXISTS mails(id TEXT PRIMARY KEY, idem_key TEXT UNIQUE, to_addr TEXT, body TEXT, at REAL);
"""


class ServiceDown(RuntimeError):
    """The call failed in a way that is worth retrying."""


class Rejected(RuntimeError):
    """The service understood the call and said no. Retrying will not help."""


class Faults:
    MODES = ("ok", "flaky", "slow", "lost_reply", "down")

    def __init__(self):
        self.mode = {"orders": "ok", "payments": "ok", "mail": "ok"}
        self.rng = random.Random(7)
        self.lost: set[str] = set()

    def before(self, service: str):
        mode = self.mode[service]
        if mode == "down" or (mode == "flaky" and self.rng.random() < 0.5):
            raise ServiceDown(f"{service} did not answer")
        if mode == "slow":
            time.sleep(0.25)

    def after(self, service: str, key: str):
        """The work is saved, but the first reply for this key never arrives."""
        if self.mode[service] == "lost_reply" and key not in self.lost:
            self.lost.add(key)
            raise ServiceDown(f"{service} timed out after the request was sent")


class Services:
    def __init__(self, db: DB, faults: Faults | None = None, mailer: Mailer | None = None):
        self.db = db
        self.faults = faults or Faults()
        self.mailer = mailer

    # orders
    def get_order(self, order_id: str) -> dict | None:
        self.faults.before("orders")
        order = self.db.one("SELECT * FROM orders WHERE id=?", (order_id,))
        if order:
            order["refunded"] = self.db.val(
                "SELECT COALESCE(SUM(amount),0) FROM refunds WHERE order_id=?", (order_id,))
        return order

    def orders_for(self, email: str) -> list[dict]:
        self.faults.before("orders")
        return self.db.all("SELECT * FROM orders WHERE email=? ORDER BY id DESC", (email,))

    def recent_refunds(self, email: str, days: int = 90) -> int:
        self.faults.before("payments")
        return self.db.val("SELECT COUNT(*) FROM refunds r JOIN orders o ON o.id=r.order_id "
                           "WHERE o.email=? AND r.at>?", (email, now() - days * 86400))

    def cancel(self, order_id: str, key: str) -> dict:
        self.faults.before("orders")
        with self.db.tx() as c:
            row = c.execute("SELECT status FROM orders WHERE id=?", (order_id,)).fetchone()
            if row["status"] not in ("processing", "cancelled"):
                raise Rejected("The order has already left the warehouse")
            c.execute("UPDATE orders SET status='cancelled' WHERE id=?", (order_id,))
        self.faults.after("orders", key)
        return {"status": "cancelled"}

    def change_address(self, order_id: str, address: str, key: str) -> dict:
        self.faults.before("orders")
        with self.db.tx() as c:
            cur = c.execute("UPDATE orders SET address=? WHERE id=? AND status='processing'", (address, order_id))
            if cur.rowcount == 0:
                raise Rejected("The address can only change before shipping")
        self.faults.after("orders", key)
        return {"address": address}

    # payments
    def refund(self, order_id: str, amount: int, key: str) -> dict:
        self.faults.before("payments")
        with self.db.tx() as c:
            seen = c.execute("SELECT * FROM refunds WHERE idem_key=?", (key,)).fetchone()
            if seen:
                if seen["order_id"] != order_id or seen["amount"] != amount:
                    raise Rejected("This key was used for a different refund")
                result = {"refund_id": seen["id"], "replayed": True}
            else:
                total = c.execute("SELECT total FROM orders WHERE id=?", (order_id,)).fetchone()["total"]
                done = c.execute("SELECT COALESCE(SUM(amount),0) FROM refunds WHERE order_id=?",
                                 (order_id,)).fetchone()[0]
                if amount <= 0 or done + amount > total:
                    raise Rejected("The refund is larger than the amount left on this order")
                rid = new_id("re")
                c.execute("INSERT INTO refunds VALUES(?,?,?,?,?)", (rid, key, order_id, amount, now()))
                result = {"refund_id": rid, "replayed": False}
        self.faults.after("payments", key)
        return result

    # mail
    def send(self, to: str, body: str, key: str) -> dict:
        self.faults.before("mail")
        if self.db.one("SELECT id FROM mails WHERE idem_key=?", (key,)):
            self.faults.after("mail", key)
            return {"sent": True, "replayed": True}
        delivered = False
        if self.mailer and self.mailer.allowed(to):
            try:
                self.mailer.deliver(to, body)
            except MailError as e:
                raise (ServiceDown if e.retryable else Rejected)(str(e)) from e
            delivered = True
        with self.db.tx() as c:
            c.execute("INSERT OR IGNORE INTO mails VALUES(?,?,?,?,?)", (new_id("m"), key, to, body, now()))
        self.faults.after("mail", key)
        return {"sent": True, "emailed": delivered}


class Client:
    """Calls a service with a few retries. Safe because every write carries a key."""

    def __init__(self, services: Services, attempts: int = 4, base_delay: float = 0.02):
        self.s, self.attempts, self.base_delay = services, attempts, base_delay

    def call(self, name: str, *args):
        for attempt in range(1, self.attempts + 1):
            try:
                return getattr(self.s, name)(*args), attempt
            except ServiceDown:
                if attempt == self.attempts:
                    raise
                time.sleep(self.base_delay * 2 ** (attempt - 1))
