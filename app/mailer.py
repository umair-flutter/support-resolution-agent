"""Real email delivery through an SMTP server such as Gmail. Optional.

It is off unless SMTP_USER and SMTP_PASSWORD are set, in the environment or in a
`.env` file in the project folder. Without them, replies are only saved in the
database, as before.

Addresses at example.com, example.org, example.net and the .test, .invalid,
.example and .localhost endings are never mailed: they are the synthetic demo
customers. Set MAIL_ALLOW to a comma list of addresses or @domains to mail only those.
"""
from __future__ import annotations

import os
import smtplib
import ssl
from email.message import EmailMessage
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FAKE_DOMAINS = ("example.com", "example.org", "example.net")
FAKE_ENDINGS = (".test", ".invalid", ".example", ".localhost")


def load_env_file(path: Path = ROOT / ".env") -> None:
    """Read KEY=VALUE lines. Values already in the environment win."""
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key, value = key.strip(), value.strip()
        if key.lower().startswith("set "):
            key = key[4:].strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        os.environ.setdefault(key, value)


class MailError(RuntimeError):
    """Delivery failed. Retryable means a later try may work."""

    def __init__(self, message: str, retryable: bool):
        super().__init__(message)
        self.retryable = retryable


class Mailer:
    def __init__(self, host: str, port: int, user: str, password: str, sender: str,
                 allow: list[str] | None = None, timeout: float = 15):
        self.host, self.port, self.user, self.password = host, port, user, password
        self.sender, self.allow, self.timeout = sender, [a.lower() for a in (allow or [])], timeout

    @classmethod
    def from_env(cls) -> "Mailer | None":
        load_env_file()
        user, password = os.environ.get("SMTP_USER", "").strip(), os.environ.get("SMTP_PASSWORD", "")
        if not user or not password:
            return None
        allow = [a.strip() for a in os.environ.get("MAIL_ALLOW", "").split(",") if a.strip()]
        return cls(host=os.environ.get("SMTP_HOST", "smtp.gmail.com"),
                   port=int(os.environ.get("SMTP_PORT", "587")),
                   user=user, password=password.replace(" ", ""),
                   sender=os.environ.get("SMTP_FROM", user), allow=allow)

    def allowed(self, to: str) -> bool:
        to = to.strip().lower()
        domain = to.rsplit("@", 1)[-1]
        if domain in FAKE_DOMAINS or domain.endswith(FAKE_ENDINGS):
            return False
        if not self.allow:
            return True
        return any(to == a or (a.startswith("@") and to.endswith(a)) for a in self.allow)

    def deliver(self, to: str, body: str, subject: str = "About your support request") -> None:
        msg = EmailMessage()
        msg["From"], msg["To"], msg["Subject"] = self.sender, to, subject
        msg.set_content(body)
        try:
            if self.port == 465:
                server = smtplib.SMTP_SSL(self.host, self.port, timeout=self.timeout,
                                          context=ssl.create_default_context())
            else:
                server = smtplib.SMTP(self.host, self.port, timeout=self.timeout)
            with server:
                if self.port != 465:
                    server.starttls(context=ssl.create_default_context())
                server.login(self.user, self.password)
                server.send_message(msg)
        except smtplib.SMTPAuthenticationError as e:
            raise MailError("The mail server refused the login. Check SMTP_USER and the app password.",
                            retryable=False) from e
        except smtplib.SMTPRecipientsRefused as e:
            raise MailError(f"The mail server refused the address {to}.", retryable=False) from e
        except (smtplib.SMTPException, OSError) as e:
            raise MailError(f"Mail could not be sent: {e}", retryable=True) from e
