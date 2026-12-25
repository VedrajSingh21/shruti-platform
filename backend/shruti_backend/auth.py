"""GitHub OAuth with state/PKCE and local-only optional password authentication."""

import base64
import hashlib
import hmac
import re
import secrets
import sqlite3
import time
from urllib.parse import urlencode

import httpx
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse, RedirectResponse
from pydantic import BaseModel, Field

from .db import digest, ident

COOKIE = "shruti_session"
STATE_COOKIE = "shruti_oauth_state"
TTL = 60 * 60 * 24 * 7
router = APIRouter(prefix="/api/v1/auth")


class Credentials(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=128)
    name: str = Field(default="", max_length=100)
    accepted: bool = False


def password_hash(password, salt=None):
    salt = salt or secrets.token_hex(16)
    value = hashlib.scrypt(
        password.encode(), salt=bytes.fromhex(salt), n=2**14, r=8, p=1
    )
    return salt + ":" + value.hex()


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
        for k, limit in ((key, 8), (peer, 40)):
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
    }


@router.post("/register")
def register(body: Credentials, request: Request):
    if not request.app.state.settings.local_auth:
        raise HTTPException(403, "Use GitHub sign-in; local accounts are disabled.")
    email = body.email.strip().lower()
    limit_login(request, email)
    if (
        not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email)
        or len(body.name.strip()) < 2
        or len(body.password) < 12
        or not body.accepted
    ):
        raise HTTPException(
            400,
            "Provide a name, valid email, password of at least 12 characters, and consent.",
        )
    user_id = ident()
    try:
        with request.app.state.db.connect(write=True) as c:
            c.execute(
                "INSERT INTO users VALUES(?,?,?,?,NULL)",
                (user_id, email, body.name.strip(), password_hash(body.password)),
            )
    except sqlite3.IntegrityError:
        raise HTTPException(409, "Unable to register this local account.") from None
    return create_session(request, user_id, JSONResponse({"ok": True}))


@router.post("/login")
def login(body: Credentials, request: Request):
    if not request.app.state.settings.local_auth:
        raise HTTPException(403, "Use GitHub sign-in; local accounts are disabled.")
    email = body.email.strip().lower()
    limit_login(request, email)
    with request.app.state.db.connect() as c:
        row = c.execute(
            "SELECT id,password FROM users WHERE email=?", (email,)
        ).fetchone()
    stored = row["password"] if row and row["password"] else "00" * 16 + ":" + "00" * 64
    valid = hmac.compare_digest(
        password_hash(body.password, stored.split(":")[0]), stored
    )
    if not row or not row["password"] or not valid:
        raise HTTPException(401, "Invalid credentials.")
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
        or not hmac.compare_digest(state, request.cookies.get(STATE_COOKIE, ""))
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
