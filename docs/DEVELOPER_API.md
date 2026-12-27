# Developer API Playground

The in-app **API Playground** at `/api-playground` executes a curated set of real FastAPI routes through the same-origin frontend API rewrite. It is not an arbitrary HTTP proxy, a provider-key console, or a synthetic response simulator.

## Authentication and scope

- Use the existing signed-in Shruti account. Private requests require the server-issued session cookie; all writes also require the exact configured `Origin` and `X-Shruti-Request: 1`.
- The UI sends credentials only to the selected application's own origin. It never asks for cookies, provider keys, or an outbound URL. Private objects retain existing backend workspace and story authorization rules.
- Discover real IDs through **Workspaces**, **Audio library**, **Studio scripts**, **Newsroom stories**, **Find test suites** and **Find reports and exports**. JSON editors contain empty required fields, not example datasets. The backend validates each request; invalid fields are not treated as success.
- Provider-specific settings come from **Capabilities**, **Speech models**, **Speech voices**, **Transcription capabilities**, and **Beta lab capabilities**. Their documented/configured aliases are not proof of provider availability, remaining credits, or billing terms.

## Workflow paths

The Playground presents the exact request schema and constraints, paths/query parameters, OpenAPI operation ID and response codes for each operation. The underlying public contract is generated directly from FastAPI's `app.openapi()`, with only the curated paths and referenced schemas included. The full private application's Swagger/OpenAPI HTTP endpoints remain disabled.

| Workflow | Real API sequence (prefix `/api/v1`) |
|---|---|
| Upload audio | GET `/workspaces`; POST multipart `/audio/upload`; GET `/audio/{aid}`; returned download link |
| Speech generation | Discover models/voices; POST `/studio/scripts`; POST `/studio/plan`; POST `/studio/generate` or `/studio/generate-batch`; GET `/studio/generations/{gid}` |
| Transcription | POST `/transcription/plan`; POST `/transcription/jobs`; GET `/transcription/jobs/{rid}`; GET `/transcripts/{tid}` |
| Story | POST `/newsroom/stories`; GET `/newsroom/stories/{sid}`, `/sources`, `/lifecycle`, `/intelligence`, `/attachments`, `/audit`; revise or approve the source in Newsroom |
| Translation and narration | POST `/newsroom/stories/{sid}/translation-plan`, then `/translate`; GET `/newsroom/stories/{sid}/editions`; GET `/newsroom/editions/{eid}`, POST `/materialize` to save a completed translation draft; approve the exact script in Newsroom; POST `/generation-plan`, `/generate`, `/verification-plan`, `/verify`; return to edition status and human listening review |
| Acoustic analysis | POST `/anatomy/analyze`; GET `/anatomy/analyses/{aid}` |
| Comparison | POST `/comparison/run`; GET `/comparison/{cid}`; returned export link |
| Verification | POST `/verification/plan`; POST `/verification/run`; GET `/verification/{rid}/report` |
| Custom beta test | POST `/beta-lab/suites`; POST `/beta-lab/suites/{sid}/plan`; POST `/beta-lab/runs/{rid}/approve`; GET `/beta-lab/runs/{rid}/report` |
| Editorial agent | GET `/agent/editorial-tools`; POST `/agent/sessions`; GET `/agent/sessions` and `/agent/sessions/{sid}`; POST `/agent/sessions/{sid}/messages` to draft proposals; GET `/agent/sessions/{sid}/operations` for exact checksums, output and job state; POST `/agent/operations/{oid}/materialize-plan` imports completed model proposals but does not execute them |
| Saved reports | GET `/reports`; POST `/exports`; GET `/exports` and `/exports/{eid}`; returned authorized file download |
| Release readiness and history | POST `/newsroom/stories/{sid}/production-release-plan`; GET `/newsroom/stories/{sid}/production-releases`; GET `/releases/{rid}`; approve the exact release in its dedicated workflow |
| Persistent job status | GET `/jobs` (include shared_jobs=true for provider jobs); GET `/jobs/{jid}`; GET `/usage` (local request count, not billing or remaining credits) |

An HTTP 202 is acceptance, not successful generation. Inspect actual status and artifact IDs before reporting a result. Review required plans, exact checksums, authorization fields, estimated request count and confirmed free credits before executing provider jobs. The Playground never automatically retries. Do not use a fresh idempotency key to replay a request whose outcome is unknown. Human verification, editorial approval, agent execution approval or cancellation, and release approval remain separate operations handled by the dedicated tools. The Playground includes safe draft creation and status/history, not generic agent approval, arbitrary commands, deletion, or release publishing. The agent response shows the stored exact proposal and operation ID and links to Editorial Agent for review. Returned artifact links are constructed only from validated IDs and a fixed resource map, never from model-supplied external URLs.

## Using generated client examples

After completing the actual request values, copy the Python or Bash cURL snippet. Both accept a local shell environment variable `SHRUTI_ORIGIN` containing the exact configured application origin (for the default local frontend this is `http://localhost:3000`). The cookie jar is a **private authentication credential** and is unrelated to the server-side Sarvam key.

For local password-authenticated accounts only, the following Python bootstrap stores a private cURL-compatible cookie jar. Use a new absolute path in your user-only directory, **outside this repository and OneDrive/shared folders**, with restricted permissions. This is optional: the signed-in Playground uses the browser's HTTP-only cookie internally. Never extract another person's cookie, print the jar, paste a cookie into the Playground, or commit it. OAuth and email OTP flows continue to use the browser; this bootstrap does not bypass them.

```python
import getpass
import os
from http.cookiejar import MozillaCookieJar
from pathlib import Path
from urllib.parse import urlsplit

import httpx

origin = os.environ["SHRUTI_ORIGIN"].rstrip("/")
path = Path(os.environ["SHRUTI_COOKIE_JAR"]).expanduser()
jar = MozillaCookieJar(str(path))
with httpx.Client(cookies=jar, follow_redirects=False, timeout=30, trust_env=False) as client:
    result = client.post(
        origin + "/api/v1/auth/login",
        headers={"Origin": origin, "X-Shruti-Request": "1"},
        json={"email": input("Local Shruti email: "),
              "password": getpass.getpass("Local password: ")},
    )
    result.raise_for_status()
    if result.status_code != 200 or not any(c.name == "shruti_session" for c in client.cookies.jar):
        raise SystemExit("Local session not created. Use normal browser sign-in.")
    # Use the actual host for a host-only localhost cookie in the curl-format
    # jar. Python snippets restore cookiejar's localhost.local convention.
    if urlsplit(origin).hostname == "localhost":
        for cookie in list(jar):
            if cookie.domain == "localhost.local" and not cookie.domain_specified:
                jar.clear(cookie.domain, cookie.path, cookie.name)
                cookie.domain = "localhost"
                jar.set_cookie(cookie)
    # Refuse to overwrite an existing path or follow a symlink.
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    os.close(fd)
    try:
        jar.save(ignore_discard=True)
    except Exception:
        path.unlink(missing_ok=True)
        raise
print("Local cookie jar created. Keep it private.")
```

Use HTTPS for non-loopback deployment and verify the server origin before supplying credentials. The cookie file is a bearer secret even though no API key is shown. Sign out that client using the authenticated logout endpoint and remove the jar when done. For an upload, additionally set `SHRUTI_AUDIO_FILE` to the selected actual recording on your local filesystem; snippets do not guess its path. The API does not accept arbitrary path or URL requests.

## Schema maintenance and verification

Install the release-tested versions in `backend/requirements.txt` before generating the contract. FastAPI and Pydantic version changes can alter the generated OpenAPI shape even when route source is unchanged. Upgrade deliberately, regenerate, inspect the schema diff and rerun contract tests. The drift check normalizes platform line endings only.

From the repository root in the backend Python environment:

```sh
python scripts/export_developer_schema.py
python scripts/export_developer_schema.py --check
node --test frontend/tests/developer-playground.test.mjs
```

The generated `frontend/src/lib/developer-schema.json` includes the request fields, parameter schema, response codes, operation IDs and dependent component definitions from FastAPI. Some existing FastAPI operations return untyped dictionaries and therefore expose an empty success response schema. The Playground shows the actual response body instead of claiming a richer contract than the server declares. HTTP transport errors show that no response arrived; they do not imply no operation was started.

After building the frontend, run the optional browser smoke in an isolated environment:

```sh
python scripts/smoke_playground.py
```

It exercises private local auth, health, upload of test-only audio bytes, actual status/ID/download links, client snippets, an honest missing-resource response, scoped agent draft/history without execution, and byte-identical private exports. It disables live providers; these are not credit or speech quality tests.
