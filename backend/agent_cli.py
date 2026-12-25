"""Local interface to the authenticated Shruti research agent.

The CLI does not access the SQLite file directly and never handles a Sarvam key.
It uses local email login and the same authenticated API as Studio.
"""

from __future__ import annotations

import argparse
import getpass
import json
import sys
import warnings
from urllib.parse import urlsplit

import httpx
from shruti_backend.agent.contracts import GOALS


def response(r):
    payload = r.json()
    if not r.is_success:
        raise RuntimeError(payload.get("detail", "Request failed."))
    return payload


def render(result):
    value = json.dumps(result, indent=2, ensure_ascii=False)
    try:
        value.encode(sys.stdout.encoding or "utf8")
    except UnicodeEncodeError:
        value = json.dumps(result, indent=2, ensure_ascii=True)
    print(value)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--server", default="http://localhost:3000", help="Exact local Studio origin."
    )
    parser.add_argument(
        "--email", help="Local Shruti account email. Password is prompted privately."
    )
    parser.add_argument("--goal", choices=GOALS)
    parser.add_argument(
        "--task", help="A supported research request, e.g. 'audit my workspace'."
    )
    parser.add_argument("--dataset-id")
    parser.add_argument("--sample-id", action="append", default=[])
    parser.add_argument("--case-id")
    parser.add_argument("--representation")
    parser.add_argument(
        "--transcript",
        help="Fictional test text only; do not supply personal information.",
    )
    parser.add_argument("--fictional-only", action="store_true")
    parser.add_argument("--max-steps", type=int, default=8)
    parser.add_argument("--tools", action="store_true")
    parser.add_argument("--list", action="store_true", dest="list_runs")
    parser.add_argument("--run-id", help="Read an existing private agent audit.")
    parser.add_argument(
        "--approve",
        help="Exact proposed approval SHA-256; requires --run-id and interactive confirmation.",
    )
    args = parser.parse_args()
    origin = args.server.rstrip("/")
    url = urlsplit(origin)
    if (
        url.scheme != "http"
        or url.hostname not in ("localhost", "127.0.0.1")
        or url.path
        or url.query
        or url.fragment
        or url.username
    ):
        parser.error(
            "Use an exact loopback http origin; local credentials must never be sent elsewhere."
        )
    if args.approve and not args.run_id:
        parser.error("--approve requires --run-id")
    headers = {"Origin": origin, "X-Shruti-Request": "1"}
    try:
        with httpx.Client(
            base_url=origin,
            headers=headers,
            timeout=120,
            follow_redirects=False,
            trust_env=False,
        ) as client:
            if args.tools:
                render(response(client.get("/api/v1/agent/tools")))
                return 0
            email = args.email or input("Local Shruti account email: ").strip()
            # Never fall back to an echoing terminal for an actual account password.
            with warnings.catch_warnings():
                warnings.simplefilter("error", getpass.GetPassWarning)
                try:
                    pw = getpass.getpass("Local password (hidden): ")
                except getpass.GetPassWarning:
                    raise RuntimeError(
                        "Use an interactive terminal for hidden password entry."
                    ) from None
            login = response(
                client.post("/api/v1/auth/login", json={"email": email, "password": pw})
            )
            del pw
            if login.get("otpRequired"):
                with warnings.catch_warnings():
                    warnings.simplefilter("error", getpass.GetPassWarning)
                    try:
                        code = getpass.getpass("Six-digit email verification code (hidden): ")
                    except getpass.GetPassWarning:
                        raise RuntimeError("Use an interactive terminal for hidden code entry.") from None
                response(client.post("/api/v1/auth/otp/verify", json={"code": code.strip()}))
                del code
            try:
                if args.approve:
                    print(
                        "Approve this exact local draft only? No provider call occurs."
                    )
                    if input("Type APPLY: ").strip() != "APPLY":
                        print("Not applied.")
                        return 0
                    result = response(
                        client.post(
                            "/api/v1/agent/runs/" + args.run_id + "/apply",
                            json={"approval_checksum": args.approve, "confirm": True},
                        )
                    )
                elif args.run_id:
                    result = response(client.get("/api/v1/agent/runs/" + args.run_id))
                elif args.list_runs:
                    result = response(client.get("/api/v1/agent/runs"))
                else:
                    result = response(
                        client.post(
                            "/api/v1/agent/runs",
                            json={
                                "goal": args.goal,
                                "task": args.task,
                                "dataset_id": args.dataset_id,
                                "sample_ids": args.sample_id,
                                "case_id": args.case_id,
                                "representation": args.representation,
                                "transcript": args.transcript,
                                "fictional_only": args.fictional_only,
                                "max_steps": args.max_steps,
                            },
                        )
                    )
                render(result)
            finally:
                try:
                    client.post("/api/v1/auth/logout", json={})
                except httpx.HTTPError:
                    pass
        return 0
    except (httpx.HTTPError, ValueError, RuntimeError, EOFError) as exc:
        print(str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
