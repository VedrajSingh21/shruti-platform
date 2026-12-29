"""Scoped, consented preview metadata. Never use unverified email as identity."""
import re
import time

from fastapi import HTTPException

from .db import now

RETENTION_SECONDS = 30 * 24 * 60 * 60
VALID_ROLES = {"editor", "reporter", "producer", "reviewer", "researcher", "other"}
DISPOSABLE_DOMAINS = {
    "10minutemail.com", "10minutemail.net", "dispostable.com", "emailondeck.com",
    "fakeinbox.com", "getnada.com", "guerrillamail.com", "guerrillamail.net",
    "guerrillamail.org", "maildrop.cc", "mailinator.com", "mailnesia.com",
    "sharklasers.com", "temp-mail.org", "tempmail.com", "throwawaymail.com",
    "trashmail.com", "yopmail.com", "example.com", "example.net", "example.org",
}
RESERVED_SUFFIXES = {"invalid", "localhost", "test", "example", "local", "onion"}
LOCAL = re.compile(r"[a-z0-9!#$%&'*+/=?^_`{|}~.-]{1,64}", re.IGNORECASE)
LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", re.IGNORECASE)


def validate(email: str, newsroom: str, role: str) -> tuple[str, str, str]:
    address = email.strip().lower()
    if address.count("@") != 1:
        raise HTTPException(400, "Enter a valid personal or business email address.")
    local, domain = address.rsplit("@", 1)
    try:
        domain = domain.encode("idna").decode("ascii").lower()
    except UnicodeError:
        domain = ""
    labels = domain.split(".")
    syntax_ok = (
        len(address) <= 254 and len(domain) <= 253 and len(labels) >= 2
        and LOCAL.fullmatch(local) and not local.startswith(".")
        and not local.endswith(".") and ".." not in local
        and all(LABEL.fullmatch(label) for label in labels)
        and not labels[-1].isdigit()
    )
    if not syntax_ok or labels[-1] in RESERVED_SUFFIXES or any(
        domain == blocked or domain.endswith("." + blocked)
        for blocked in DISPOSABLE_DOMAINS
    ):
        raise HTTPException(400, "Use a valid personal or business email. Known disposable and reserved domains are not accepted; email is not verified.")
    name = " ".join(newsroom.split())
    if not 2 <= len(name) <= 80 or any(ord(ch) < 32 for ch in name):
        raise HTTPException(400, "Enter a newsroom or organization name (2–80 characters).")
    if role not in VALID_ROLES:
        raise HTTPException(400, "Select your role.")
    return local + "@" + domain, name, role


def store(conn, uid: str, wid: str, email: str, newsroom: str, role: str) -> None:
    conn.execute(
        "INSERT INTO hosted_preview_onboarding(owner,workspace,email,newsroom_name,role,consented_at,expires_at) VALUES(?,?,?,?,?,?,?)",
        (uid, wid, email, newsroom, role, now(), int(time.time()) + RETENTION_SECONDS),
    )


def purge_expired(conn, *, timestamp=None) -> None:
    conn.execute("DELETE FROM hosted_preview_onboarding WHERE expires_at<=?",
                 (int(time.time()) if timestamp is None else timestamp,))


def cleanup(db) -> None:
    # This maintenance only deletes already-expired onboarding metadata. It
    # cannot expand storage and should still run at the storage cap.
    with db.connect() as conn:
        purge_expired(conn)


def forget(conn, uid: str) -> None:
    conn.execute("DELETE FROM hosted_preview_onboarding WHERE owner=?", (uid,))
