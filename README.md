# Shruti — Voice AI Developer Platform

Listen deeper. Build better.

This repository uses the original Next.js frontend, with a Python FastAPI backend on loopback. The existing design, layout, styling, motion and navigation are preserved; frontend changes connect real data and authentication in place of preview-only handlers.

## Start locally (Windows)

Requires Python 3.11+ and Node.js 24. In the repository root:

```powershell
npm ci --legacy-peer-deps
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
.\.venv\Scripts\python.exe backend\launch.py --local-account
```

Open **http://localhost:3000**. With the explicit `--local-account` flag you can create a local-only account (12+ character password; not a verified email identity). Do not use your GitHub password. The backend is on 127.0.0.1:8000, and Next proxies `/api/v1` requests; the browser never receives provider secrets. Ctrl+C stops the launcher. Without the local-account flag, GitHub OAuth is the only sign-in method.

On macOS/Linux, replace the two `.venv\Scripts\python.exe` paths with `.venv/bin/python`. For production-mode local preview run `npm run build` first and add `--production` to the launcher command. Don't expose either development server through a tunnel.

## Shruti Research Agent v1

The original local tool agent audits datasets, verifies actual waveforms,
runs Shruti Signal, compares measured acoustic evidence, and determines the
next research action from the private ledger. It can prepare a typed pair
draft for explicit checksum-bound approval without any provider request.
It is a deterministic agent, not an LLM; no paid model or additional API
key is required. The [agent guide](backend/AGENT.md) documents CLI, API,
policy, tools, audit format and evaluation.

## Backend and data

- **GitHub sign-in** with OAuth state, PKCE, stable GitHub user ID, HTTP-only session cookies; tokens are not retained. Optional local accounts are disabled by default.
- **Voice Anatomy**: upload a supported integer PCM WAV, or convert an MP3/recording to PCM locally before uploading; explicitly confirm recording rights. Real CPU waveform, pitch estimate, relative energy, spectrogram, pause and unverified breath candidates. Inspect and review saved regions, listen to stored audio, export reports. Shruti Signal v1 is the project's own learned model; see [model card](backend/SIGNAL_MODEL.md). Unknown metrics remain unknown, not zero.
- **Shruti Hub**: isolated private datasets with actual PCM/checksum validation, versioned immutable manifests, recording assignment and measured acoustic reference profiles, not voice clones. No data is published automatically.
- **Comparison Lab**: compare saved recordings and record explicitly attested subjective listening notes. Label hiding is not a scientifically blind protocol. Measurements are separate from subjective ratings.
- **Voice Stress Lab**: original fictional quick cases and nine eligible synthetic pilot cases, deterministic written transcript checks, repeated-recording variability, ASR-only human controls, blinded independent listening and five-repeat confirmation. No claimed real provider or human results from tests.
- **Studio**: persistent typed generation-pair drafts with exact text/settings checksum. Live execution is off by default; explicit owner-only gated background jobs save real clips, receipts and partial failures, with no automatic retry.
- **Reports**: actual account-scoped JSON and Markdown; no raw WAV or API key in a report.
- **Storage**: local SQLite, bounded WAV BLOBs, ownership checks, immutable experiment IDs, separate provider reservations. Data remains on the running computer in ignored `private/shruti.sqlite3`. SQLite is not encrypted at rest. Do not use actual regulated or sensitive records. Backend delete endpoints respect references; no promise of forensic secure erasure.

Public landing graphics remain illustrations, not actual recordings or evidence of provider performance.

## GitHub OAuth

Create an OAuth app under your own GitHub developer settings only when you are ready to connect live sign-in. Set homepage URL to `http://localhost:3000` and authorization callback URL to `http://localhost:3000/api/v1/auth/github/callback`. Set `GITHUB_CLIENT_ID` and `GITHUB_CLIENT_SECRET` in your private server environment before launch. Do not put them in Next.js public configuration or paste them into chat. [Official GitHub OAuth flow](https://docs.github.com/en/apps/oauth-apps/building-oauth-apps/authorizing-oauth-apps). Live OAuth requires the app's actual identifiers; the integration tests use a mocked GitHub exchange.

## Provider research

See [backend/API notes](backend/README.md) for exact routes, private setup and safety boundaries. Provider calls are never made by the launcher, upload, benchmark draft, training or written checks. The only execution route requires local explicit enablement, matching owner identity, independent review bound to the exact draft checksum, fictional inputs and user's verified free-credit attestation. Actual provider access, independent listening, and human-validated findings are not established by this build. No private preview name or link belongs in public source or reports.

## Test

```powershell
cd backend
..\.venv\Scripts\python.exe -m unittest discover -s tests -v
cd ..
npm run build
```

A public hosted multi-user deployment needs persistent database and audio storage, reviewed OAuth callback configuration, HTTPS, quota and moderation controls, legal/rights review and operational testing. This release is a free, local-first implementation, not a deployed public upload service.
