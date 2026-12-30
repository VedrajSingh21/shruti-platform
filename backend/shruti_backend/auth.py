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
from .email_delivery import send_otp
from . import preview_onboarding

COOKIE = "shruti_session"
OTP_COOKIE = "shruti_otp"
OTP_TTL = 600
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
    return settings.email_configured or settings.development_auth


def pilot_email_allowed(settings, email):
    return not settings.hosted_verified_accounts or email in settings.hosted_verified_email_allowlist



class VerifyOTP(BaseModel):
    code: str = Field(pattern=r"^[0-9]{6}$")


class PasswordResetStart(BaseModel):
    email: str = Field(min_length=3, max_length=254)


class PasswordResetComplete(VerifyOTP):
    password: str = Field(min_length=6)


def current_user(request):
    settings = request.app.state.settings
    args = {"allow_guest": settings.hosted_guest_enabled or settings.hosted_preview_enabled} if settings.postgres_dsn else {}
    user = request.app.state.db.session(request.cookies.get(COOKIE),
                                        require_otp=not settings.development_auth, **args)
    return user if user and pilot_email_allowed(settings, user.get("email")) else None


def start_otp(request, email, kind, response, owner=None, name=None, hashed=None, *, deliver=True):
    settings = request.app.state.settings
    if not settings.smtp_configured:
        raise HTTPException(503, "Email delivery is not configured.")
    token = secrets.token_urlsafe(32)
    code = f"{secrets.randbelow(1000000):06d}"
    code_digest = hmac.new(token.encode(), code.encode(), hashlib.sha256).hexdigest()
    db = request.app.state.db
    with db.connect(write=True) as c:
        c.execute("DELETE FROM auth_otp_challenges WHERE expires<=? OR digest=?",
                  (int(time.time()), digest(request.cookies.get(OTP_COOKIE, ""))))
        c.execute("INSERT INTO auth_otp_challenges VALUES(?,?,?,?,?,?,?,?,0)",
                  (digest(token), code_digest, kind, owner, email, name, hashed, int(time.time()) + OTP_TTL))
    try:
        if deliver:
            if kind == "password_reset":
                send_otp(settings, email, code, purpose="password_reset")
            else:
                send_otp(settings, email, code)
    except (OSError, smtplib.SMTPException, ValueError):
        with db.connect(write=True) as c:
            c.execute("DELETE FROM auth_otp_challenges WHERE digest=?", (digest(token),))
        raise HTTPException(503, "Email delivery unavailable. Try again later.") from None
    response.set_cookie(OTP_COOKIE, token, httponly=True, secure=settings.secure_cookie,
                        samesite="lax", max_age=OTP_TTL, path="/api/v1/auth")
    return response


def require_user(request: Request):
    user = current_user(request)
    if not user:
        raise HTTPException(401, "Sign in to your private workspace.")
    return user


def persist_session(c, request, user_id, token, *, otp_verified=False, ttl=TTL):
    c.execute(
        "DELETE FROM sessions WHERE expires<=? OR digest=?",
        (int(time.time()), digest(request.cookies.get(COOKIE, ""))),
    )
    c.execute(
        "INSERT INTO sessions VALUES(?,?,?)",
        (digest(token), user_id, int(time.time()) + ttl),
    )
    if otp_verified:
        c.execute("INSERT INTO auth_otp_sessions VALUES(?)", (digest(token),))


def session_cookie(request, token, response, *, ttl=TTL):
    response.set_cookie(
        COOKIE,
        token,
        httponly=True,
        secure=request.app.state.settings.secure_cookie,
        samesite="lax",
        max_age=ttl,
        path="/",
    )
    return response


def create_session(request, user_id, response, *, otp_verified=False):
    token = secrets.token_urlsafe(32)
    with request.app.state.db.connect(write=True) as c:
        persist_session(c, request, user_id, token, otp_verified=otp_verified)
    return session_cookie(request, token, response)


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
                "INSERT INTO login_attempts VALUES(?,1,?) ON CONFLICT(key) DO UPDATE SET count=login_attempts.count+1",
                (k, t + 900),
            )


@router.get("/session")
def session(request: Request):
    user = current_user(request)
    s = request.app.state.settings
    kind = None
    with request.app.state.db.connect() as c:
        if user:
            # Guest capabilities authorize one private workspace, but they do
            # not prove ownership of the onboarding mailbox or provider identity.
            guest = s.postgres_dsn and c.execute(
                "SELECT 1 FROM hosted_guest_sessions WHERE digest=?",
                (digest(request.cookies.get(COOKIE, "")),),
            ).fetchone()
            kind = "temporary_guest" if guest else "local" if s.development_auth else "verified_account"
        pending = c.execute("SELECT kind FROM auth_otp_challenges WHERE digest=? AND expires>?",
                            (digest(request.cookies.get(OTP_COOKIE, "")), int(time.time()))).fetchone()
    return {
        "user": user,
        "sessionKind": kind,
        "hostedGuestConfigured": s.hosted_guest_enabled and not s.hosted_preview_enabled,
        "hostedPublicPreview": s.hosted_preview_enabled,
        "otpPending": pending["kind"] if pending else None,
        "githubConfigured": bool(s.github_id and s.github_secret and (s.smtp_configured or s.development_auth)),
        "localAuth": s.development_auth,
        "emailConfigured": email_available(s),
        "emailVerificationRequired": s.email_configured,
        "googleConfigured": s.google_configured and (s.smtp_configured or s.development_auth),
    }


class GuestAccess(BaseModel):
    code: str = Field(min_length=1, max_length=128)
    consent: bool = False


@router.post("/guest")
def guest(body: GuestAccess, request: Request):
    s = request.app.state.settings
    if not s.hosted_guest_enabled:
        raise HTTPException(403, "Guest access is disabled.")
    limit_login(request, "hosted-guest")
    if not body.consent or not hmac.compare_digest(body.code.encode(), s.hosted_guest_code.encode()):
        raise HTTPException(403, "Invalid judging access code or missing consent.")
    if current_user(request):
        raise HTTPException(409, "A workspace session already exists.")
    user_id, token = ident(), secrets.token_urlsafe(32)
    db = request.app.state.db
    with db.connect(write=True) as c:
        total = c.execute("SELECT count(*) FROM hosted_guest_accounts").fetchone()[0]
        if total >= s.hosted_guest_limit:
            raise HTTPException(429, "Judging workspace capacity reached.")
        c.execute("INSERT INTO users VALUES(?,?,?,?,NULL)", (user_id, None, "Judging Guest", None))
        c.execute("INSERT INTO hosted_guest_accounts VALUES(?,?)", (user_id, now()))
        persist_session(c, request, user_id, token)
        c.execute("INSERT INTO hosted_guest_sessions VALUES(?)", (digest(token),))
    return session_cookie(request, token, JSONResponse({"ok": True}))


class PreviewAccess(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    newsroom_name: str = Field(min_length=2, max_length=80)
    role: str = Field(min_length=1, max_length=32)
    consent: bool = False


PREVIEW_TTL = 24 * 60 * 60


@router.post("/preview", status_code=201)
def public_preview(body: PreviewAccess, request: Request):
    """Mint a fresh temporary isolated account; supplied email is never identity."""
    s = request.app.state.settings
    if not s.hosted_preview_enabled:
        raise HTTPException(403, "Public preview is disabled.")
    if not body.consent:
        raise HTTPException(400, "Confirm private onboarding-data storage and preview-use terms.")
    email, newsroom, role = preview_onboarding.validate(body.email, body.newsroom_name, body.role)
    if current_user(request):
        raise HTTPException(409, "A workspace session already exists. Continue from the newsroom.")
    # The unverified email, organization and role are only consented onboarding
    # metadata; none of them is used to look up or authenticate another user.
    # A smaller public cap reserves at least 6 places for private judge access
    # when the configured total is 20. No automatic deletion or reassignment.
    limit_login(request, "hosted-public-preview")
    db = request.app.state.db
    uid, token, wid = ident(), secrets.token_urlsafe(32), ident()
    with db.connect(write=True) as c:
        preview_onboarding.purge_expired(c)
        total = c.execute("SELECT count(*) FROM hosted_guest_accounts").fetchone()[0]
        if total >= min(14, s.hosted_guest_limit):
            raise HTTPException(429, "Public preview capacity reached. The recorded demo and local workspace remain available.")
        c.execute("INSERT INTO users VALUES(?,?,?,?,NULL)", (uid, None, "Preview Guest", None))
        c.execute("INSERT INTO hosted_guest_accounts VALUES(?,?)", (uid, now()))
        c.execute("INSERT INTO shared_workspaces VALUES(?,?,?,?)", (wid, uid, "Preview newsroom", now()))
        preview_onboarding.store(c, uid, wid, email, newsroom, role)
        persist_session(c, request, uid, token, ttl=PREVIEW_TTL)
        c.execute("INSERT INTO hosted_guest_sessions VALUES(?)", (digest(token),))
    response = JSONResponse({"ok": True, "workspace_id": wid, "email_verified": False, "temporary_preview": True}, status_code=201)
    return session_cookie(request, token, response, ttl=PREVIEW_TTL)


@router.delete("/preview/onboarding")
def forget_preview_details(request: Request):
    user = require_user(request)
    if not request.app.state.settings.hosted_preview_enabled:
        raise HTTPException(403, "Public preview is disabled.")
    with request.app.state.db.connect() as c:
        preview_onboarding.forget(c, user["id"])
    return {"ok": True}


@router.post("/register")
def register(body: Credentials, request: Request):
    settings = request.app.state.settings
    if not email_available(settings):
        raise HTTPException(403, "Email authentication is not configured.")
    email = normalized_email(body.email)
    limit_login(request, email)
    if not pilot_email_allowed(settings, email):
        raise HTTPException(403, "This deployment is limited to invited email accounts.")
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
        # A duplicate account receives no new registration challenge. Existing
        # accounts cannot be overwritten; the response shape stays generic.
        with db.connect() as c:
            existing = c.execute("SELECT 1 FROM users WHERE email=?", (email,)).fetchone()
        response = JSONResponse({"ok": True, "otpRequired": True}, status_code=202)
        if existing:
            with db.connect(write=True) as c:
                c.execute("DELETE FROM auth_otp_challenges WHERE digest=?", (digest(request.cookies.get(OTP_COOKIE, "")),))
            response.delete_cookie(OTP_COOKIE, path="/api/v1/auth")
            return response
        return start_otp(request, email, "register", response, name=body.name.strip(), hashed=hashed)
    user_id = ident()
    try:
        with db.connect(write=True) as c:
            c.execute("INSERT INTO users VALUES(?,?,?,?,NULL)",
                      (user_id, email, body.name.strip(), hashed))
    except sqlite3.IntegrityError:
        raise HTTPException(409, "Unable to register this local account.") from None
    return create_session(request, user_id, JSONResponse({"ok": True}))


@router.post("/otp/verify")
def verify_otp(body: VerifyOTP, request: Request):
    token = request.cookies.get(OTP_COOKIE, "")
    if not token or len(token) > 100:
        raise HTTPException(400, "Invalid or expired code. Start again.")
    key = digest(token)
    supplied = hmac.new(token.encode(), body.code.encode(), hashlib.sha256).hexdigest()
    uid = None
    session_token = secrets.token_urlsafe(32)
    with request.app.state.db.connect(write=True) as c:
        pending = c.execute("SELECT * FROM auth_otp_challenges WHERE digest=?", (key,)).fetchone()
        if pending and pending["kind"] in ("register", "login", "github", "google"):
            if (pending["expires"] <= int(time.time()) or pending["attempts"] >= 5
                    or not pilot_email_allowed(request.app.state.settings, pending["email"])):
                c.execute("DELETE FROM auth_otp_challenges WHERE digest=?", (key,))
            elif not hmac.compare_digest(supplied, pending["code_digest"]):
                if pending["attempts"] >= 4:
                    c.execute("DELETE FROM auth_otp_challenges WHERE digest=?", (key,))
                else:
                    c.execute("UPDATE auth_otp_challenges SET attempts=attempts+1 WHERE digest=?", (key,))
            else:
                c.execute("DELETE FROM auth_otp_challenges WHERE digest=?", (key,))
                if pending["kind"] == "register":
                    if not c.execute("SELECT 1 FROM users WHERE email=?", (pending["email"],)).fetchone():
                        uid = ident()
                        c.execute("INSERT INTO users VALUES(?,?,?,?,NULL)",
                                  (uid, pending["email"], pending["name"], pending["password_hash"]))
                        c.execute("INSERT INTO auth_verified_emails VALUES(?,?)", (uid, now()))
                else:
                    uid = pending["owner"]
                    if pending["kind"] == "login" and uid:
                        c.execute("INSERT OR IGNORE INTO auth_verified_emails VALUES(?,?)", (uid, now()))
        # Keep challenge consumption and session insertion atomic. A concurrent
        # password reset cannot revoke sessions then have this older OTP create
        # a new authenticated session after the reset commits.
        if uid:
            persist_session(c, request, uid, session_token, otp_verified=True)
    if not uid:
        raise HTTPException(400, "Invalid or expired code. Start again if attempts are exhausted.")
    response = session_cookie(request, session_token, JSONResponse({"ok": True}))
    response.delete_cookie(OTP_COOKIE, path="/api/v1/auth")
    return response


@router.post("/login")
def login(body: Credentials, request: Request):
    settings = request.app.state.settings
    if not email_available(settings):
        raise HTTPException(403, "Email authentication is not configured.")
    email = normalized_email(body.email)
    limit_login(request, email)
    if not pilot_email_allowed(settings, email):
        raise HTTPException(403, "This deployment is limited to invited email accounts.")
    db = request.app.state.db
    with db.connect() as c:
        row = c.execute(
            "SELECT u.id,u.password,v.owner AS verified FROM users u LEFT JOIN auth_verified_emails v ON v.owner=u.id WHERE u.email=?", (email,)
        ).fetchone()
    valid = verify_password(body.password, row["password"] if row else None)
    if not row or not valid:
        raise HTTPException(401, "Invalid credentials or email not verified.")
    if not row["password"].startswith("scrypt-v2:"):
        upgraded = password_hash(body.password)
        with db.connect(write=True) as c:
            c.execute("UPDATE users SET password=? WHERE id=? AND password=?", (upgraded, row["id"], row["password"]))
    if settings.email_configured:
        return start_otp(request, email, "login", JSONResponse({"ok": True, "otpRequired": True}, status_code=202), owner=row["id"])
    return create_session(request, row["id"], JSONResponse({"ok": True}))


@router.post("/otp/cancel")
def cancel_otp(request: Request):
    """Cancel only this browser's pending OTP without revoking its session."""
    token = request.cookies.get(OTP_COOKIE, "")
    if token and len(token) <= 100:
        with request.app.state.db.connect(write=True) as c:
            c.execute("DELETE FROM auth_otp_challenges WHERE digest=?", (digest(token),))
    response = JSONResponse({"ok": True})
    response.delete_cookie(OTP_COOKIE, path="/api/v1/auth")
    return response


@router.post("/password-reset/start")
def start_password_reset(body: PasswordResetStart, request: Request):
    """Start verified email recovery without changing a password or signing in.

    Local development accounts have no mailbox proof, so recovery by supplied
    email is intentionally unavailable. OAuth identities recover at the provider.
    """
    settings = request.app.state.settings
    if not settings.email_configured:
        raise HTTPException(403, "Email password recovery is not configured.")
    email = normalized_email(body.email)
    limit_login(request, email)
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
        raise HTTPException(400, "Provide a valid email address.")
    db = request.app.state.db
    with db.connect() as c:
        row = c.execute(
            "SELECT u.id FROM users u JOIN auth_verified_emails v ON v.owner=u.id "
            "WHERE u.email=? AND u.password IS NOT NULL",
            (email,),
        ).fetchone()
    # Unknown/unverified accounts receive a browser-bound dummy challenge, no
    # email. Same status and response shape; a dummy challenge can never reset
    # an account. SMTP delivery is not promised by this generic response.
    response = JSONResponse({"ok": True, "otpRequired": True}, status_code=202)
    allowed = bool(row) and pilot_email_allowed(settings, email)
    try:
        return start_otp(request, email, "password_reset", response,
                         owner=row["id"] if allowed else None, deliver=allowed)
    except HTTPException as exc:
        if exc.status_code != 503:
            raise
        return start_otp(request, email, "password_reset", response, deliver=False)


@router.post("/password-reset/complete")
def complete_password_reset(body: PasswordResetComplete, request: Request):
    settings = request.app.state.settings
    if not settings.email_configured:
        raise HTTPException(403, "Email password recovery is not configured.")
    token = request.cookies.get(OTP_COOKIE, "")
    if not token or len(token) > 100:
        raise HTTPException(400, "Invalid or expired reset code. Start again.")
    db = request.app.state.db
    key = digest(token)
    supplied = hmac.new(token.encode(), body.code.encode(), hashlib.sha256).hexdigest()
    # Consume bad attempts under the write transaction without any expensive
    # hashing. Only a matching, bound, still-live recovery challenge makes a
    # password hash necessary. Recheck it atomically after hashing.
    with db.connect(write=True) as c:
        pending = c.execute("SELECT * FROM auth_otp_challenges WHERE digest=?", (key,)).fetchone()
        valid = False
        if pending and pending["kind"] == "password_reset":
            if (pending["expires"] <= int(time.time()) or pending["attempts"] >= 5
                    or not pilot_email_allowed(settings, pending["email"])):
                c.execute("DELETE FROM auth_otp_challenges WHERE digest=?", (key,))
            elif not pending["owner"] or not hmac.compare_digest(supplied, pending["code_digest"]):
                if pending["attempts"] >= 4:
                    c.execute("DELETE FROM auth_otp_challenges WHERE digest=?", (key,))
                else:
                    c.execute("UPDATE auth_otp_challenges SET attempts=attempts+1 WHERE digest=?", (key,))
            else:
                valid = True
    if not valid:
        raise HTTPException(400, "Invalid or expired reset code. Start again if attempts are exhausted.")
    hashed = password_hash(body.password)
    with db.connect(write=True) as c:
        pending = c.execute("SELECT * FROM auth_otp_challenges WHERE digest=?", (key,)).fetchone()
        if (not pending or pending["kind"] != "password_reset" or not pending["owner"]
                or pending["expires"] <= int(time.time()) or pending["attempts"] >= 5
                or not hmac.compare_digest(supplied, pending["code_digest"])):
            raise HTTPException(400, "Invalid or expired reset code. Start again.")
        uid = pending["owner"]
        result = c.execute(
            "UPDATE users SET password=? WHERE id=? AND email=? AND password IS NOT NULL "
            "AND EXISTS(SELECT 1 FROM auth_verified_emails WHERE owner=?)",
            (hashed, uid, pending["email"], uid),
        )
        if result.rowcount != 1:
            raise HTTPException(400, "Invalid or expired reset code. Start again.")
        # Revoke all sessions and outstanding sign-in/reset challenges for the
        # account, including another browser's challenge. Foreign-key cascade
        # removes corresponding OTP session markers.
        c.execute("DELETE FROM sessions WHERE owner=?", (uid,))
        c.execute("DELETE FROM auth_otp_challenges WHERE owner=?", (uid,))
    response = JSONResponse({"ok": True, "signInRequired": True})
    response.delete_cookie(COOKIE, path="/")
    response.delete_cookie(OTP_COOKIE, path="/api/v1/auth")
    return response


@router.post("/logout")
def logout(request: Request):
    with request.app.state.db.connect(write=True) as c:
        c.execute(
            "DELETE FROM sessions WHERE digest=?",
            (digest(request.cookies.get(COOKIE, "")),),
        )
    response = JSONResponse({"ok": True})
    response.delete_cookie(COOKIE, path="/")
    with request.app.state.db.connect(write=True) as c:
        c.execute("DELETE FROM auth_otp_challenges WHERE digest=?", (digest(request.cookies.get(OTP_COOKIE, "")),))
    response.delete_cookie(OTP_COOKIE, path="/api/v1/auth")
    # OAuth state cookies are scoped to callback paths and are not visible to
    # logout itself. Clearing both prevents a pending browser callback from
    # silently signing the user in again; unconsumed DB states expire.
    response.delete_cookie(STATE_COOKIE, path="/api/v1/auth/github/callback")
    response.delete_cookie(GOOGLE_STATE_COOKIE, path=GOOGLE_CALLBACK)
    return response


@router.get("/github")
def github(request: Request):
    s = request.app.state.settings
    if not s.github_id or not s.github_secret or not (s.smtp_configured or s.development_auth):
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
            "scope": "read:user user:email" if s.smtp_configured else "read:user",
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
        or not (s.smtp_configured or s.development_auth)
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
            if s.smtp_configured:
                result = client.get("https://api.github.com/user/emails", headers={
                    "Authorization": "Bearer " + token, "Accept": "application/vnd.github+json",
                    "User-Agent": "Shruti-Platform"})
                result.raise_for_status()
                mailbox = next((item["email"] for item in result.json()
                                if item.get("primary") is True and item.get("verified") is True
                                and isinstance(item.get("email"), str)), None)
                if not mailbox:
                    return fail()
    except (httpx.HTTPError, KeyError, TypeError, ValueError, AttributeError):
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
    if s.smtp_configured:
        limit_login(request, "otp:" + normalized_email(mailbox))
        r.headers["location"] = s.origin + "/signin?auth=otp"
        return start_otp(request, normalized_email(mailbox), "github", r, owner=uid)
    return create_session(request, uid, r)


GOOGLE_STATE_COOKIE = "shruti_google_state"
GOOGLE_CALLBACK = "/api/v1/auth/google/callback"


@router.get("/google")
def google(request: Request):
    settings = request.app.state.settings
    if not settings.google_configured or not (settings.smtp_configured or settings.development_auth):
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
            or not (settings.smtp_configured or settings.development_auth)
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
    if settings.smtp_configured:
        mailbox = normalized_email(me["email"])
        limit_login(request, "otp:" + mailbox)
        response.headers["location"] = settings.origin + "/signin?auth=otp"
        return start_otp(request, mailbox, "google", response, owner=uid)
    return create_session(request, uid, response)
