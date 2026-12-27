"""Start one bounded, product-scoped private provider validation session.

Never checks an external balance, prices, or entitlement itself. Requires the
operator to inspect the actual provider dashboard and attest the reviewed
small plan. No request occurs here; the backend still requires per-request
rights and credit consent and validates the actual content before dispatch.
"""
import argparse
from decimal import Decimal, InvalidOperation
import os
import sqlite3
import sys
from pathlib import Path
from contextlib import closing

from launch import main as launch
from shruti_backend.config import LIVE_OPERATIONS, REPO_ROOT, Settings
from shruti_backend.foundation.schema import SCHEMA_VERSION
from studio_live import configured_or_hidden


def bounded_credit_plan(balance: str, estimate: str, ceiling: str) -> tuple[Decimal, Decimal]:
    try:
        credits, cost, remaining_ceiling = map(Decimal, (balance, estimate, ceiling))
    except InvalidOperation:
        raise ValueError("Enter numeric dashboard credits and conservative estimate.") from None
    if not all(x.is_finite() and x > 0 for x in (credits, cost, remaining_ceiling)):
        raise ValueError("Credit amounts must be finite and positive.")
    if remaining_ceiling > 500 or cost > min(credits, remaining_ceiling):
        raise ValueError("Plan exceeds the available free-credit balance or project's remaining ceiling.")
    return credits, cost


def authorized_scope(operation: str, requests: int) -> str:
    if operation == "beta_screening":
        if requests != 4:
            raise ValueError("A supervised paired screening authorizes exactly four requests.")
        return "speech_generation,speech_recognition"
    if operation not in LIVE_OPERATIONS or requests not in (1, 2):
        raise ValueError("A single product stage authorizes only one or two requests.")
    return operation


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=(*LIVE_OPERATIONS, "beta_screening"))
    parser.add_argument("--requests", type=int, choices=(1, 2, 4), default=1)
    parser.add_argument("--production", action="store_true")
    args = parser.parse_args()
    try:
        scope = authorized_scope(args.operation, args.requests)
    except ValueError as exc:
        parser.error(str(exc))
    if not sys.stdin.isatty():
        raise SystemExit("Use an interactive terminal on your own computer.")
    os.environ.setdefault("SHRUTI_DATABASE", str(REPO_ROOT / "private" / "shruti.sqlite3"))
    settings = Settings.load()
    if settings.origin != "http://localhost:3000" or not settings.database.is_file():
        raise SystemExit("Start Shruti in private loopback mode, create your local account, then stop it.")
    # Read only: do not unexpectedly migrate or initialize the user's private DB.
    email = input("Existing local Shruti account email: ").strip().lower()
    with closing(sqlite3.connect(settings.database.resolve().as_uri() + "?mode=ro", uri=True)) as c:
        if c.execute("PRAGMA user_version").fetchone()[0] != SCHEMA_VERSION:
            raise SystemExit("Back up and migrate through normal local startup first.")
        owner = c.execute("SELECT id FROM users WHERE email=?", (email,)).fetchone()
        if not owner:
            raise SystemExit("Existing local account not found.")
        pending = c.execute("SELECT count(*) FROM shared_jobs WHERE status IN ('queued','running','cancellation_requested')").fetchone()[0]
        unresolved = c.execute("SELECT count(*) FROM shared_jobs WHERE outcome_unknown=1").fetchone()[0]
        prior = c.execute("SELECT count(*) FROM shared_usage WHERE state!='cancelled'").fetchone()[0]
        prior += c.execute("SELECT coalesce(sum(tts+asr),0) FROM provider_reservations").fetchone()[0]
    if pending or unresolved:
        raise SystemExit("Resolve pending or uncertain provider dispatches first; never replay blindly.")
    if prior + args.requests > 100:
        raise SystemExit("Local lifetime request limit reached.")
    print(f"Authorized scope: {args.operation}; at most {args.requests} additional local reservations.")
    print("Review actual organization-wide balance, entitlement, current rate, permitted input size and zero billing liability on Indus.")
    try:
        bounded_credit_plan(
            input("Current remaining free credits shown in dashboard: ").strip(),
            input("Conservative maximum cost of this exact short plan (credits): ").strip(),
            input("Remaining project credit ceiling (at most 500): ").strip(),
        )
    except ValueError as exc:
        raise SystemExit(str(exc)) from None
    if input("Confirmed actual dashboard and plan, including no billing liability? Type FREE: ").strip() != "FREE":
        raise SystemExit("Provider remains disabled.")
    key = configured_or_hidden(settings.provider_key, "Sarvam API key (hidden): ")
    if not key:
        raise SystemExit("Provider key missing.")
    private = {"SARVAM_API_KEY": key}
    if args.operation in ("speech_generation", "beta_screening"):
        model = configured_or_hidden(settings.preview_model, "Exact private entitled model (hidden): ")
        voice = configured_or_hidden(settings.preview_voice, "Exact entitled speaker ID (hidden): ")
        if not model or not voice:
            raise SystemExit("Verified entitled model and speaker required.")
        private.update(SARVAM_TTS_MODEL=model, SARVAM_TTS_VOICE=voice,
                       SARVAM_TTS_VOICE_LANGUAGE=settings.preview_voice_language)
        if args.requests == 2:
            second = configured_or_hidden(settings.preview_voice_two, "Second distinct entitled speaker ID (hidden): ")
            if not second or second == voice:
                raise SystemExit("Two distinct supported speakers required for two-voice pilot.")
            private.update(SARVAM_TTS_VOICE_TWO=second,
                           SARVAM_TTS_VOICE_TWO_LANGUAGE=settings.preview_voice_two_language)
    os.environ.update({
        **private, "SHRUTI_APP_ORIGIN":"http://localhost:3000",
        "SHRUTI_LOCAL_AUTH":"1", "SHRUTI_ENABLE_LIVE":"1",
        "SHRUTI_LIVE_OWNER":"account:" + owner[0],
        "SHRUTI_FOUNDATION_ENABLE":"1", "SHRUTI_FOUNDATION_FREE_CREDITS_CONFIRMED":"1",
        "SHRUTI_FOUNDATION_MAX_REQUESTS":str(prior+args.requests),
        "SHRUTI_FOUNDATION_OPERATIONS":scope,
        "SHRUTI_MAX_TTS_CALLS":"0", "SHRUTI_MAX_ASR_CALLS":"0",
        "SHRUTI_ASR_BATCH_FREE_CREDITS_CONFIRMED":"0",
    })
    print("No provider request made. Only the selected operation(s) are enabled; review the exact UI plan again before dispatch.")
    if args.operation == "beta_screening":
        print("Use only the supervised Beta Lab plan: one voice, one pair, one short TTS and ASR per side. Verify actual charges after each separately approved step; do not use other provider tools in this session.")
    print("Stop after the plan completes and recheck dashboard balance. The local reservation cap is NOT a monetary cap.")
    sys.argv = [sys.argv[0], "--local-account"] + (["--production"] if args.production else [])
    return launch()


if __name__ == "__main__":
    raise SystemExit(main())
