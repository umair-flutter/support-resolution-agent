"""Small platform layer: database, login, logs, metrics and an optional LLM client.

It is kept in one readable file so that the business code stays free of plumbing.
"""
from __future__ import annotations

import base64
import contextlib
import hashlib
import hmac
import json
import logging
import os
import secrets
import sqlite3
import sys
import threading
import time
import uuid
from collections import defaultdict, deque
from pathlib import Path

import httpx
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

ROOT = Path(__file__).resolve().parent.parent
STATIC = Path(__file__).resolve().parent / "static"
log = logging.getLogger("app")


def data_dir() -> Path:
    path = Path(os.environ.get("DATA_DIR", ROOT / "data"))
    path.mkdir(parents=True, exist_ok=True)
    return path


# ---------------------------------------------------------------- database
class DB:
    """SQLite with one connection per thread and explicit write transactions."""

    def __init__(self, path: str | Path, schema: str):
        self.path = str(path)
        self._local = threading.local()
        self.conn().executescript(schema)

    def conn(self) -> sqlite3.Connection:
        c = getattr(self._local, "c", None)
        if c is None:
            c = sqlite3.connect(self.path, isolation_level=None, timeout=15)
            c.row_factory = sqlite3.Row
            c.execute("PRAGMA journal_mode=WAL")
            c.execute("PRAGMA foreign_keys=ON")
            c.execute("PRAGMA synchronous=NORMAL")
            self._local.c = c
        return c

    @contextlib.contextmanager
    def tx(self):
        """Write transaction. BEGIN IMMEDIATE takes the write lock before any read."""
        c = self.conn()
        if c.in_transaction:
            yield c
            return
        c.execute("BEGIN IMMEDIATE")
        try:
            yield c
        except BaseException:
            c.execute("ROLLBACK")
            raise
        c.execute("COMMIT")

    def all(self, sql: str, args=()) -> list[dict]:
        return [dict(r) for r in self.conn().execute(sql, args).fetchall()]

    def one(self, sql: str, args=()) -> dict | None:
        r = self.conn().execute(sql, args).fetchone()
        return dict(r) if r else None

    def val(self, sql: str, args=()):
        r = self.conn().execute(sql, args).fetchone()
        return r[0] if r else None

    def run(self, sql: str, args=()) -> sqlite3.Cursor:
        return self.conn().execute(sql, args)

    def close(self):
        c = getattr(self._local, "c", None)
        if c is not None:
            c.close()
            self._local.c = None


# ---------------------------------------------------------------- login
class Auth:
    """Demo login with signed, expiring tokens. Replace with company SSO in production."""

    def __init__(self, users: dict[str, dict]):
        self.users = users
        self.secret = os.environ.get("APP_SECRET", secrets.token_hex(32)).encode()
        self.password = os.environ.get("DEMO_PASSWORD", "demo")

    def _sign(self, body: str) -> str:
        return hmac.new(self.secret, body.encode(), hashlib.sha256).hexdigest()

    def issue(self, user: str, ttl: int = 8 * 3600) -> str:
        raw = json.dumps({"u": user, "exp": int(time.time()) + ttl}).encode()
        body = base64.urlsafe_b64encode(raw).decode()
        return f"{body}.{self._sign(body)}"

    def user_from_token(self, token: str) -> dict:
        try:
            body, sig = token.split(".")
            if not hmac.compare_digest(sig, self._sign(body)):
                raise ValueError("bad signature")
            claims = json.loads(base64.urlsafe_b64decode(body))
            if claims["exp"] < time.time():
                raise ValueError("expired")
            return {"id": claims["u"], **self.users[claims["u"]]}
        except (ValueError, KeyError, TypeError):
            raise HTTPException(401, "Please sign in again")

    def current(self, request: Request) -> dict:
        header = request.headers.get("authorization", "")
        if not header.startswith("Bearer "):
            raise HTTPException(401, "Please sign in")
        return self.user_from_token(header[7:])

    def need(self, *roles: str):
        def check(request: Request) -> dict:
            user = self.current(request)
            if roles and user["role"] not in roles:
                raise HTTPException(403, f"This action needs one of these roles: {', '.join(roles)}")
            return user
        return Depends(check)

    def install(self, app: FastAPI) -> None:
        @app.get("/api/demo-users")
        def demo_users():
            return [{"id": k, "name": v["name"], "role": v["role"]} for k, v in self.users.items()]

        @app.post("/api/login")
        def login(body: dict):
            user = str(body.get("user", ""))
            ok = hmac.compare_digest(str(body.get("password", "")).encode(), self.password.encode())
            if user not in self.users or not ok:
                raise HTTPException(401, "Wrong user or password")
            return {"token": self.issue(user), "user": {"id": user, **self.users[user]}}


# ---------------------------------------------------------------- app factory
class Metrics:
    def __init__(self):
        self.count = defaultdict(int)
        self.times = defaultdict(lambda: deque(maxlen=2000))

    def add(self, key: str, status: int, ms: float):
        self.count[f"{key} {status}"] += 1
        self.times[key].append(ms)

    def snapshot(self) -> dict:
        out = {}
        for key, values in list(self.times.items()):
            v = sorted(values)
            out[key] = {"n": len(v), "p50_ms": round(v[len(v) // 2], 2),
                        "p95_ms": round(v[min(len(v) - 1, int(len(v) * .95))], 2)}
        return {"requests": dict(self.count), "latency": out}


class JsonLog(logging.Formatter):
    def format(self, record):
        row = {"t": self.formatTime(record), "level": record.levelname, "msg": record.getMessage()}
        row.update(getattr(record, "extra", {}))
        if record.exc_info:
            row["error"] = self.formatException(record.exc_info)
        return json.dumps(row, ensure_ascii=False)


def create_app(title: str, lifespan=None) -> FastAPI:
    if not log.handlers:
        handler = logging.StreamHandler(sys.stderr)
        handler.setFormatter(JsonLog())
        log.addHandler(handler)
        log.setLevel(os.environ.get("LOG_LEVEL", "INFO"))
    app = FastAPI(title=title, lifespan=lifespan)
    app.state.metrics = Metrics()

    @app.middleware("http")
    async def observe(request: Request, call_next):
        rid = uuid.uuid4().hex[:12]
        start = time.perf_counter()
        try:
            response = await call_next(request)
        except Exception:
            log.exception("unhandled error", extra={"extra": {"rid": rid, "path": request.url.path}})
            response = JSONResponse({"detail": f"Unexpected error. Reference: {rid}"}, 500)
        ms = (time.perf_counter() - start) * 1000
        route = request.scope.get("route")
        name = f"{request.method} {getattr(route, 'path', 'other')}"
        app.state.metrics.add(name, response.status_code, ms)
        if request.url.path.startswith(("/api", "/v1")):
            log.info("request", extra={"extra": {"rid": rid, "route": name, "status": response.status_code,
                                                 "ms": round(ms, 1)}})
        response.headers["X-Request-ID"] = rid
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        return response

    @app.get("/healthz")
    def healthz():
        return {"status": "ok"}

    @app.get("/metrics.json")
    def metrics():
        return app.state.metrics.snapshot()

    @app.get("/", include_in_schema=False)
    def index():
        return FileResponse(STATIC / "index.html")

    app.mount("/static", StaticFiles(directory=STATIC), name="static")
    return app


# ---------------------------------------------------------------- optional LLM
class LLMError(RuntimeError):
    pass


class LLM:
    """Client for any OpenAI-compatible chat endpoint (Ollama, vLLM, hosted providers).

    With no LLM_BASE_URL the app uses its built-in deterministic engine instead.
    """

    def __init__(self, transport: httpx.BaseTransport | None = None):
        self.base = os.environ.get("LLM_BASE_URL", "").rstrip("/")
        self.key = os.environ.get("LLM_API_KEY", "")
        self.model = os.environ.get("LLM_MODEL", "")
        self.transport = transport

    @property
    def enabled(self) -> bool:
        return bool(self.base)

    def json(self, system: str, user: str, timeout: float = 30) -> dict:
        headers = {"Authorization": f"Bearer {self.key}"} if self.key else {}
        body = {"model": self.model, "temperature": 0,
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
        try:
            with httpx.Client(timeout=timeout, transport=self.transport) as client:
                r = client.post(f"{self.base}/chat/completions", json=body, headers=headers)
                r.raise_for_status()
                text = r.json()["choices"][0]["message"]["content"]
            start, end = text.index("{"), text.rindex("}") + 1
            out = json.loads(text[start:end])
        except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError) as e:
            raise LLMError(f"model call failed: {type(e).__name__}") from e
        if not isinstance(out, dict):
            raise LLMError("model did not return an object")
        return out


def now() -> float:
    return time.time()


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:10]}"
