"""Server-managed sessions, verified email and OAuth authentication."""

import base64
import hashlib
import hmac
import re
import secrets
import smtplib
import threading
import sqlite3
import time
from urllib.parse import urlencode

import httpx
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse, RedirectResponse
from pydantic import BaseModel, Field

from .db import digest, ident, now
from .email_delivery import send_verification

COOKIE = "shruti_session"
STATE_COOKIE = "shruti_oauth_state"
TTL = 60 * 60 * 24 * 7
router = APIRouter(prefix="/api/v1/auth")


class Credentials(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1)
    name: str = Field(default="", max_length=100)
    accepted: bool = False


HASH_SLOTS = threading.BoundedSemaphore(2)


def password_hash(password, salt=None, *, legacy=False):
    salt = salt or secrets.token_hex(16)
    # No password-specific maximum or truncation. RequestBoundary bounds all JSON bodies.
    if not HASH_SLOTS.acquire(timeout=3):
        raise HTTPException(429, "Authentication busy. Try again shortly.")
    try:
        value = hashlib.scrypt(
            password.encode(), salt=bytes.fromhex(salt),
            n=2**14 if legacy else 2**15, r=8, p=1 if legacy else 3,
            maxmem=64 * 1024 * 1024,
        )
    finally:
        HASH_SLOTS.release()
    return ("" if legacy else "scrypt-v2:") + salt + ":" + value.hex()


def verify_password(password, stored):
    # Legacy hashes remain readable and are upgraded on successful login.
    dummy = "scrypt-v2:" + "00" * 16 + ":" + "00" * 64
    value = stored or dummy
    try:
        parts = value.split(":")
        legacy = len(parts) == 2
        salt = parts[0] if legacy else parts[1]
        if not legacy and (len(parts) != 3 or parts[0] != "scrypt-v2"):
            return False
        computed = password_hash(password, salt, legacy=legacy)
        return bool(stored) and hmac.compare_digest(computed, value)
    except (ValueError, IndexError):
        return False


def normalized_email(email):
    return email.strip().lower()


def email_available(settings):
    return settings.email_configured or (settings.local_auth and not settings.email_auth)


class VerifyEmail(BaseModel):
    token: str = Field(min_length=32, max_length=100)
    password: str = Field(min_length=6)


def require_user(request: Request):
    user = request.app.state.db.session(request.cookies.get(COOKIE))
    if not user:
        raise HTTPException(401, "Sign in to your private workspace.")
    return user


def create_session(request, user_id, response):
    token = secrets.token_urlsafe(32)
    settings = request.app.state.settings
    with request.app.state.db.connect(write=True) as c:
        c.execute(
            "DELETE FROM sessions WHERE expires<=? OR digest=?",
            (int(time.time()), digest(request.cookies.get(COOKIE, ""))),
        )
        c.execute(
            "INSERT INTO sessions VALUES(?,?,?)",
            (digest(token), user_id, int(time.time()) + TTL),
        )
    response.set_cookie(
        COOKIE,
        token,
        httponly=True,
        secure=settings.secure_cookie,
        samesite="lax",
        max_age=TTL,
        path="/",
    )
    return response


def limit_login(request, email):
    key = digest((request.client.host if request.client else "local") + ":" + email)
    t = int(time.time())
    with request.app.state.db.connect(write=True) as c:
        c.execute("DELETE FROM login_attempts WHERE expires<=?", (t,))
        # Also restrict aggregate attempts for this peer.
        peer = digest("peer:" + (request.client.host if request.client else "local"))
        for k, limit in ((key, 8), (digest("account:" + email), 12), (peer, 40)):
            row = c.execute(
                "SELECT count FROM login_attempts WHERE key=?", (k,)
            ).fetchone()
            if row and row["count"] >= limit:
                raise HTTPException(429, "Too many attempts. Try again later.")
            c.execute(
                "INSERT INTO login_attempts VALUES(?,1,?) ON CONFLICT(key) DO UPDATE SET count=count+1",
                (k, t + 900),
            )


@router.get("/session")
def session(request: Request):
    user = request.app.state.db.session(request.cookies.get(COOKIE))
    s = request.app.state.settings
    return {
        "user": user,
        "githubConfigured": bool(s.github_id and s.github_secret),
        "localAuth": s.local_auth,
        "emailConfigured": email_available(s),
        "emailVerificationRequired": s.email_configured,
        "googleConfigured": s.google_configured,
    }


@router.post("/register")
def register(body: Credentials, request: Request):
    settings = request.app.state.settings
    if not email_available(settings):
        raise HTTPException(403, "Email authentication is not configured.")
    email = normalized_email(body.email)
    limit_login(request, email)
    if (
        not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email)
        or len(body.name.strip()) < 2
        or len(body.password) < 6
        or not body.accepted
    ):
        raise HTTPException(400, "Provide a name, valid email, password of at least 6 characters, and consent.")
    db = request.app.state.db
    hashed = password_hash(body.password)
    if settings.email_configured:
        token = secrets.token_urlsafe(32)
        with db.connect(write=True) as c:
            c.execute("DELETE FROM auth_pending_emails WHERE expires<=?", (int(time.time()),))
            existing = c.execute(
                "SELECT 1 FROM users WHERE email=?", (email,)
            ).fetchone()
            if not existing:
                c.execute("INSERT INTO auth_pending_emails VALUES(?,?,?,?,?)",
                          (digest(token), email, body.name.strip(), hashed, int(time.time()) + 1800))
        if not existing:
            try:
                send_verification(settings, email, token)
            except (OSError, smtplib.SMTPException, ValueError):
                with db.connect(write=True) as c:
                    c.execute("DELETE FROM auth_pending_emails WHERE digest=?", (digest(token),))
                raise HTTPException(503, "Email delivery unavailable. Try again later.") from None
        # Avoid returning account-existence information for verified email registration.
        return JSONResponse({"ok": True, "verificationRequired": True}, status_code=202)
    user_id = ident()
    try:
        with db.connect(write=True) as c:
            c.execute("INSERT INTO users VALUES(?,?,?,?,NULL)",
                      (user_id, email, body.name.strip(), hashed))
    except sqlite3.IntegrityError:
        raise HTTPException(409, "Unable to register this local account.") from None
    return create_session(request, user_id, JSONResponse({"ok": True}))


@router.post("/verify-email")
def verify_email(body: VerifyEmail, request: Request):
    if not request.app.state.settings.email_configured:
        raise HTTPException(403, "Email verification is not configured.")
    db = request.app.state.db
    token_digest = digest(body.token)
    # The link alone does not activate an attacker-chosen password.
    limit_login(request, "verify:" + token_digest)
    with db.connect() as c:
        pending = c.execute("SELECT * FROM auth_pending_emails WHERE digest=? AND expires>?",
                            (token_digest, int(time.time()))).fetchone()
    if not verify_password(body.password, pending["password_hash"] if pending else None):
        raise HTTPException(400, "Invalid or expired verification request.")
    uid = ident()
    try:
        with db.connect(write=True) as c:
            if not c.execute("DELETE FROM auth_pending_emails WHERE digest=? AND expires>?",
                             (token_digest, int(time.time()))).rowcount:
                raise HTTPException(400, "Invalid or expired verification request.")
            c.execute("INSERT INTO users VALUES(?,?,?,?,NULL)",
                      (uid, pending["email"], pending["name"], pending["password_hash"]))
            c.execute("INSERT INTO auth_verified_emails VALUES(?,?)", (uid, now()))
            c.execute("DELETE FROM auth_pending_emails WHERE email=?", (pending["email"],))
    except sqlite3.IntegrityError:
        raise HTTPException(400, "Invalid or expired verification request.") from None
    return create_session(request, uid, JSONResponse({"ok": True}))


@router.post("/login")
def login(body: Credentials, request: Request):
    settings = request.app.state.settings
    if not email_available(settings):
        raise HTTPException(403, "Email authentication is not configured.")
    email = normalized_email(body.email)
    limit_login(request, email)
    db = request.app.state.db
    with db.connect() as c:
        row = c.execute(
            "SELECT u.id,u.password,v.owner AS verified FROM users u LEFT JOIN auth_verified_emails v ON v.owner=u.id WHERE u.email=?", (email,)
        ).fetchone()
    valid = verify_password(body.password, row["password"] if row else None)
    if not row or not valid or (settings.email_configured and not row["verified"]):
        raise HTTPException(401, "Invalid credentials or email not verified.")
    if not row["password"].startswith("scrypt-v2:"):
        upgraded = password_hash(body.password)
        with db.connect(write=True) as c:
            c.execute("UPDATE users SET password=? WHERE id=? AND password=?", (upgraded, row["id"], row["password"]))
    return create_session(request, row["id"], JSONResponse({"ok": True}))


@router.post("/logout")
def logout(request: Request):
    with request.app.state.db.connect(write=True) as c:
        c.execute(
            "DELETE FROM sessions WHERE digest=?",
            (digest(request.cookies.get(COOKIE, "")),),
        )
    response = JSONResponse({"ok": True})
    response.delete_cookie(COOKIE, path="/")
    return response


@router.get("/github")
def github(request: Request):
    s = request.app.state.settings
    if not s.github_id or not s.github_secret:
        return RedirectResponse(s.origin + "/signin?auth=unconfigured", 303)
    limit_login(request, "github-oauth")
    state = secrets.token_urlsafe(32)
    verifier = secrets.token_urlsafe(48)
    challenge = (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
        .decode()
        .rstrip("=")
    )
    with request.app.state.db.connect(write=True) as c:
        c.execute("DELETE FROM oauth_states WHERE expires<=?", (int(time.time()),))
        c.execute(
            "INSERT INTO oauth_states VALUES(?,?,?)",
            (digest(state), verifier, int(time.time()) + 600),
        )
    target = "https://github.com/login/oauth/authorize?" + urlencode(
        {
            "client_id": s.github_id,
            "redirect_uri": s.origin + "/api/v1/auth/github/callback",
            "scope": "read:user",
            "state": state,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
        }
    )
    response = RedirectResponse(target, 303)
    response.set_cookie(
        STATE_COOKIE,
        state,
        httponly=True,
        secure=s.secure_cookie,
        samesite="lax",
        max_age=600,
        path="/api/v1/auth/github/callback",
    )
    return response


@router.get("/github/callback")
def github_callback(request: Request, code: str = "", state: str = ""):
    s = request.app.state.settings

    def fail():
        r = RedirectResponse(s.origin + "/signin?auth=failed", 303)
        r.delete_cookie(STATE_COOKIE, path="/api/v1/auth/github/callback")
        return r

    if (
        not code
        or not state
        or not s.github_id
        or not s.github_secret
        or len(code) > 4096 or len(state) > 100
        or not hmac.compare_digest(digest(state), digest(request.cookies.get(STATE_COOKIE, "")))
    ):
        return fail()
    with request.app.state.db.connect(write=True) as c:
        row = c.execute(
            "SELECT verifier FROM oauth_states WHERE digest=? AND expires>?",
            (digest(state), int(time.time())),
        ).fetchone()
        c.execute("DELETE FROM oauth_states WHERE digest=?", (digest(state),))
    if not row:
        return fail()
    try:
        with httpx.Client(timeout=15, follow_redirects=False) as client:
            result = client.post(
                "https://github.com/login/oauth/access_token",
                headers={"Accept": "application/json"},
                data={
                    "client_id": s.github_id,
                    "client_secret": s.github_secret,
                    "code": code,
                    "redirect_uri": s.origin + "/api/v1/auth/github/callback",
                    "code_verifier": row["verifier"],
                },
            )
            result.raise_for_status()
            token = result.json()["access_token"]
            result = client.get(
                "https://api.github.com/user",
                headers={
                    "Authorization": "Bearer " + token,
                    "Accept": "application/vnd.github+json",
                    "User-Agent": "Shruti-Platform",
                },
            )
            result.raise_for_status()
            me = result.json()
            if not isinstance(me.get("id"), int) or not isinstance(
                me.get("login"), str
            ):
                return fail()
    except (httpx.HTTPError, KeyError, TypeError, ValueError):
        return fail()
    # Never link accounts by email or retain the OAuth token.
    with request.app.state.db.connect(write=True) as c:
        user = c.execute(
            "SELECT id FROM users WHERE github_id=?", (str(me["id"]),)
        ).fetchone()
        uid = user["id"] if user else ident()
        if not user:
            c.execute(
                "INSERT INTO users VALUES(?,NULL,?,NULL,?)",
                (uid, str(me.get("name") or me["login"])[:100], str(me["id"])),
            )
    r = RedirectResponse(s.origin + "/dashboard", 303)
    r.delete_cookie(STATE_COOKIE, path="/api/v1/auth/github/callback")
    return create_session(request, uid, r)


GOOGLE_STATE_COOKIE = "shruti_google_state"
GOOGLE_CALLBACK = "/api/v1/auth/google/callback"


@router.get("/google")
def google(request: Request):
    settings = request.app.state.settings
    if not settings.google_configured:
        return RedirectResponse(settings.origin + "/signin?auth=google-unconfigured", 303)
    limit_login(request, "google-oauth")
    state = secrets.token_urlsafe(32)
    verifier = secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    with request.app.state.db.connect(write=True) as c:
        c.execute("DELETE FROM auth_google_states WHERE expires<=?", (int(time.time()),))
        c.execute("INSERT INTO auth_google_states VALUES(?,?,?)", (digest(state), verifier, int(time.time()) + 600))
    target = "https://accounts.google.com/o/oauth2/v2/auth?" + urlencode({
        "client_id": settings.google_id,
        "redirect_uri": settings.origin + GOOGLE_CALLBACK,
        "response_type": "code",
        "scope": "openid email profile",
        "state": state,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
        "prompt": "select_account",
    })
    response = RedirectResponse(target, 303)
    response.set_cookie(GOOGLE_STATE_COOKIE, state, httponly=True,
                        secure=settings.secure_cookie, samesite="lax", max_age=600,
                        path=GOOGLE_CALLBACK)
    return response


@router.get("/google/callback")
def google_callback(request: Request, code: str = "", state: str = ""):
    settings = request.app.state.settings
    db = request.app.state.db

    def fail():
        response = RedirectResponse(settings.origin + "/signin?auth=google-failed", 303)
        response.delete_cookie(GOOGLE_STATE_COOKIE, path=GOOGLE_CALLBACK)
        return response

    if (not code or not state or len(code) > 4096 or len(state) > 100
            or not settings.google_configured
            or not hmac.compare_digest(digest(state), digest(request.cookies.get(GOOGLE_STATE_COOKIE, "")))):
        return fail()
    with db.connect(write=True) as c:
        row = c.execute("SELECT verifier FROM auth_google_states WHERE digest=? AND expires>?",
                        (digest(state), int(time.time()))).fetchone()
        c.execute("DELETE FROM auth_google_states WHERE digest=?", (digest(state),))
    if not row:
        return fail()
    # Identity is retrieved from Google's authenticated UserInfo endpoint using
    # the access token obtained by this server's bound authorization-code exchange.
    # No unverified ID token or browser-supplied identity is accepted.
    try:
        with httpx.Client(timeout=15, follow_redirects=False) as client:
            result = client.post("https://oauth2.googleapis.com/token", data={
                "client_id": settings.google_id,
                "client_secret": settings.google_secret,
                "code": code,
                "code_verifier": row["verifier"],
                "grant_type": "authorization_code",
                "redirect_uri": settings.origin + GOOGLE_CALLBACK,
            })
            result.raise_for_status()
            access = result.json()["access_token"]
            if not isinstance(access, str) or not access:
                return fail()
            result = client.get("https://openidconnect.googleapis.com/v1/userinfo",
                                headers={"Authorization": "Bearer " + access})
            result.raise_for_status()
            me = result.json()
            subject = me["sub"]
            if (not isinstance(subject, str) or not subject or len(subject) > 255
                    or me.get("email_verified") is not True
                    or not isinstance(me.get("email"), str)):
                return fail()
    except (httpx.HTTPError, ValueError, TypeError, KeyError, AttributeError):
        return fail()
    # Provider subject is the identity. Never merge automatically by email.
    with db.connect(write=True) as c:
        row = c.execute("SELECT owner FROM auth_google_identities WHERE subject=?", (subject,)).fetchone()
        uid = row["owner"] if row else ident()
        if not row:
            name = str(me.get("name") or "Google developer")[:100]
            c.execute("INSERT INTO users VALUES(?,NULL,?,NULL,NULL)", (uid, name))
            c.execute("INSERT INTO auth_google_identities VALUES(?,?)", (subject, uid))
    response = RedirectResponse(settings.origin + "/dashboard", 303)
    response.delete_cookie(GOOGLE_STATE_COOKIE, path=GOOGLE_CALLBACK)
    return create_session(request, uid, response)
