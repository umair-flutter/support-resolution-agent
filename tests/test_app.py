import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor

import httpx
import pytest
from fastapi.testclient import TestClient

from app.kit import LLM, now
from app.main import build


@pytest.fixture
def ctx(tmp_path):
    app = build(tmp_path / "t.db", demo=False)
    app.state.services.mailer = None  # never send real email from tests
    client = TestClient(app)

    def login(user):
        token = client.post("/api/login", json={"user": user, "password": "demo"}).json()["token"]
        return {"Authorization": f"Bearer {token}"}
    app.state.db.run("DELETE FROM orders")
    return app.state.db, app.state.agent, client, login


def order(db, oid="ORD-50001", email="a@example.com", total=2000, status="delivered", days=3, final=0):
    db.run("INSERT INTO orders VALUES(?,?,?,?,?,?,?,?)", (oid, email, "Lamp", total, status, "Old", now() - days * 86400, final))
    return oid


def refunds(db, oid="ORD-50001"):
    return db.val("SELECT COUNT(*) FROM refunds WHERE order_id=?", (oid,))


def test_small_refund_is_automatic(ctx):
    db, agent, *_ = ctx
    t = agent.submit("a@example.com", f"refund {order(db)} please")
    assert (t["outcome"], t["status"], refunds(db)) == ("refunded", "done", 1)


def test_lost_reply_never_pays_twice(ctx):
    db, agent, *_ = ctx
    agent.services.faults.mode["payments"] = "lost_reply"
    t = agent.submit("a@example.com", f"refund {order(db)} please")
    assert t["outcome"] == "refunded" and refunds(db) == 1
    call = next(a for a in t["audit"] if a["action"] == "tool:refund")
    assert call["detail"]["attempts"] == 2 and call["detail"]["output"]["replayed"] is True


def test_outage_hands_over_without_guessing(ctx):
    db, agent, *_ = ctx
    agent.services.faults.mode["payments"] = "down"
    t = agent.submit("a@example.com", f"refund {order(db)} please")
    assert t["status"] == "human" and refunds(db) == 0


def test_someone_elses_order_looks_like_missing_order(ctx):
    db, agent, *_ = ctx
    order(db, email="owner@example.com")
    a = agent.submit("thief@example.com", "refund ORD-50001")
    b = agent.submit("thief@example.com", "refund ORD-99999")
    assert a["reply"].replace("50001", "") == b["reply"].replace("99999", "") and refunds(db) == 0


def test_second_refund_is_declined(ctx):
    db, agent, *_ = ctx
    oid = order(db)
    agent.submit("a@example.com", f"refund {oid}")
    assert agent.submit("a@example.com", f"refund {oid}")["outcome"] == "declined"
    assert refunds(db) == 1


def test_large_refund_waits_and_role_is_checked(ctx):
    db, agent, client, login = ctx
    t = agent.submit("a@example.com", f"refund {order(db, total=30000)}")
    assert t["outcome"] == "approval" and refunds(db) == 0
    url = f"/api/tickets/{t['id']}/decision"
    assert client.post(url, json={"approve": True}).status_code == 401
    assert client.post(url, json={"approve": True}, headers=login("sana")).status_code == 403
    assert client.post(url, json={"approve": True, "amount": 30001}, headers=login("omar")).status_code == 409
    r = client.post(url, json={"approve": True, "amount": 10000}, headers=login("omar"))
    assert r.json()["outcome"] == "refunded"
    assert db.val("SELECT amount FROM refunds") == 10000


def test_two_leads_clicking_together_pay_once(ctx):
    db, agent, *_ = ctx
    t = agent.submit("a@example.com", f"refund {order(db, total=30000)}")

    def click(user):
        try:
            return agent.decide(t["id"], user, True)["outcome"]
        except ValueError:
            return "too late"
    with ThreadPoolExecutor(8) as pool:
        out = list(pool.map(click, [f"u{i}" for i in range(8)]))
    assert out.count("too late") == 7 and refunds(db) == 1


def test_failed_approval_can_be_retried(ctx):
    db, agent, *_ = ctx
    t = agent.submit("a@example.com", f"refund {order(db, total=30000)}")
    agent.services.faults.mode["payments"] = "down"
    assert agent.decide(t["id"], "omar", True)["status"] == "approval"
    agent.services.faults.mode["payments"] = "ok"
    assert agent.decide(t["id"], "omar", True)["outcome"] == "refunded" and refunds(db) == 1


def test_cancel_and_address(ctx):
    db, agent, *_ = ctx
    order(db, "ORD-50002", status="processing")
    order(db, "ORD-50003", status="processing")
    assert agent.submit("a@example.com", "cancel ORD-50002")["outcome"] == "cancelled"
    t = agent.submit("a@example.com", "Please change the address to 5 Sea View, Karachi. ORD-50003")
    assert t["outcome"] == "address_changed"
    assert db.val("SELECT address FROM orders WHERE id='ORD-50003'") == "5 Sea View, Karachi"


def test_audit_cannot_be_changed(ctx):
    db, agent, *_ = ctx
    agent.submit("a@example.com", f"where is {order(db)}")
    for sql in ("UPDATE audit SET actor='x'", "DELETE FROM audit"):
        with pytest.raises(sqlite3.IntegrityError):
            db.run(sql)


def fake_model(answer):
    def handler(request):
        return httpx.Response(200, json={"choices": [{"message": {"content": answer}}]})
    return httpx.MockTransport(handler)


@pytest.mark.parametrize("answer,source", [
    (json.dumps({"intent": "refund", "damaged": False, "address": None, "amount": 999999}), "model"),
    (json.dumps({"intent": "refund_everything"}), "rules"), ("sorry, no json", "rules (model failed)")])
def test_model_output_is_checked_and_cannot_set_the_amount(ctx, monkeypatch, answer, source):
    db, agent, *_ = ctx
    monkeypatch.setenv("LLM_BASE_URL", "http://model.test/v1")
    agent.llm = LLM(fake_model(answer))
    t = agent.submit("a@example.com", f"refund {order(db)}")
    assert t["audit"][0]["detail"]["source"] == source
    assert db.val("SELECT amount FROM refunds") == 2000


def test_bad_tokens_and_input_are_refused(ctx):
    *_, client, login = ctx
    h = login("sana")
    assert client.get("/api/tickets", headers={"Authorization": "Bearer x.y"}).status_code == 401
    assert client.get("/api/tickets", headers={"Authorization": h["Authorization"] + "0"}).status_code == 401
    assert client.post("/api/tickets", json={"email": "bad", "body": "hello"}, headers=h).status_code == 422
    assert client.get("/healthz").json() == {"status": "ok"}


class FakeMailer:
    def __init__(self, fail=None):
        from app.mailer import Mailer
        self.real, self.sent, self.fail = Mailer("h", 587, "u", "p", "u"), [], fail

    def allowed(self, to):
        return self.real.allowed(to)

    def deliver(self, to, body, subject=""):
        if self.fail:
            err, self.fail = self.fail, None
            raise err
        self.sent.append((to, body))


def test_real_email_is_sent_once_and_never_to_demo_addresses(ctx):
    from app.mailer import MailError
    db, agent, client, login = ctx
    fake = FakeMailer(fail=MailError("network", retryable=True))
    agent.client.s.mailer = fake
    order(db, "ORD-50001", "me@gmail.com", status="processing")
    order(db, "ORD-50002", "demo@example.com", status="processing")
    t = agent.submit("me@gmail.com", "What is the status of ORD-50001?")
    assert t["status"] == "done" and len(fake.sent) == 1 and fake.sent[0][0] == "me@gmail.com"
    agent.submit("demo@example.com", "What is the status of ORD-50002?")
    assert len(fake.sent) == 1
    assert agent.client.s.send("me@gmail.com", "again", f"{t['id']}:reply")["replayed"]
    assert len(fake.sent) == 1


def test_refused_login_hands_ticket_to_person(ctx):
    from app.mailer import MailError
    db, agent, client, login = ctx
    agent.client.s.mailer = FakeMailer(fail=MailError("bad password", retryable=False))
    order(db, "ORD-50001", "me@gmail.com", status="processing")
    t = agent.submit("me@gmail.com", "What is the status of ORD-50001?")
    assert t["status"] == "human" and "bad password" in t["reason"]


def test_env_file_and_allow_list(tmp_path, monkeypatch):
    from app.mailer import Mailer, load_env_file
    for k in ("SMTP_USER", "SMTP_PASSWORD", "MAIL_ALLOW"):
        monkeypatch.delenv(k, raising=False)
    env = tmp_path / ".env"
    env.write_text('SMTP_USER=me@gmail.com\nSMTP_PASSWORD="abcd efgh ijkl mnop"\nMAIL_ALLOW=me@gmail.com\n')
    load_env_file(env)
    import os
    assert os.environ["SMTP_PASSWORD"] == "abcd efgh ijkl mnop"
    m = Mailer("h", 587, "me@gmail.com", "x", "me@gmail.com", allow=["me@gmail.com"])
    assert m.allowed("ME@gmail.com") and not m.allowed("other@gmail.com") and not m.allowed("a@example.com")
