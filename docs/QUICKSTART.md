# Local quickstart

Run all commands from the repository root unless a step says otherwise. The frontend lives in `frontend/`; running npm install at the root will not install it.

## Easy first-time setup

Download the [setup helper](https://shruti-platform.vercel.app/#setup), or run `py setup_shruti.py` (Windows) / `python3 setup_shruti.py` (macOS/Linux) from a freshly extracted repository. It checks prerequisites, installs dependencies and starts the private local workspace after explicit confirmation. A separately downloaded helper clones the official repository into a new folder. Use `--check-only` to check requirements or `--install-only` to install without launching. It refuses a pre-existing database or .env; use the update guide for existing installations.

## Manual first install

Windows PowerShell:

```powershell
git clone https://github.com/VedrajSingh21/shruti-platform.git
cd shruti-platform
npm --prefix frontend ci --legacy-peer-deps
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
.\.venv\Scripts\python.exe backend\launch.py --local-account
```

macOS/Linux:

```sh
git clone https://github.com/VedrajSingh21/shruti-platform.git
cd shruti-platform
npm --prefix frontend ci --legacy-peer-deps
python3 -m venv .venv
.venv/bin/python -m pip install -r backend/requirements.txt
.venv/bin/python backend/launch.py --local-account
```

Install FFmpeg and FFprobe on PATH first; run `ffmpeg -version` and `ffprobe -version`. Use Python 3.11 or newer (3.12 is the CI-tested version) and Node.js 24. Visit [localhost:3000](http://localhost:3000), create a unique local account, and sign in. Local authentication is only enabled when explicitly requested on loopback. The minimum password is six characters, but choose a long unique password (16+ recommended); the address is not a verified identity. Do not use your GitHub password.

## First useful session (no API key)

1. Explore Hub and read the Signal model card.
2. Upload a permitted, non-sensitive integer PCM WAV in Voice Anatomy. Inspect and listen to measured regions.
3. Create a private dataset in Hub, attach the recording, validate and create an immutable metadata snapshot.
4. Use Comparison Lab with two distinct recorded files, or open Studio and create a fictional benchmark draft.
5. Open Research Agent from the dashboard or Hub, choose **Plan next experiment**, or run the [research agent CLI](../backend/AGENT.md) with `--goal next_experiment`. Review the private JSON result and approve a specific proposed draft only if desired.
6. Open the Beta Testing Lab (Stress Lab → Open custom Beta Testing Lab) locally and create a custom paired draft, then inspect the maximum planned request count without approving live execution.
7. Open Hub → Editorial agent; create a scoped private session and approve an exact local tool proposal such as finding recordings. This is separate from Sarvam planning and does not contact the provider.
8. Open Reports → Production exports. Choose an existing recording or saved report, create a real private artifact and download it. A newsroom release is blocked until all selected source, script, audio and review evidence is current and approved.
9. Open Hub → Experiments and Reports to inspect saved records. No actual provider call occurs in these offline steps.

## Update an existing clone

Stop the launcher and any separately started servers first. Preserve your local edits.

```powershell
git status
git pull --ff-only
# If an existing private database predates schema v16, back it up before launching:
# .\.venv\Scripts\python.exe backend\backup.py private\shruti.sqlite3 private\shruti-before-v16.sqlite3
npm --prefix frontend ci --legacy-peer-deps
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
.\.venv\Scripts\python.exe backend\launch.py --local-account
```

If Git cannot fast-forward, inspect your changes instead of using a destructive reset. Before running the v16 migration, use the verified online backup command above with your actual existing database path and a new destination. The default example stays in the ignored private directory; use secure storage and restrictive permissions for backups. See [operator checklist](../backend/README.md#operator-checklist-and-recovery). Never commit a backup. For production-mode **local** preview: stop the launcher, run `npm --prefix frontend run build`, then append `--production` to the launch command.

## Local operator preflight

After dependency installation, run `python backend/preflight.py` (use the virtual
environment's Python). Add `--production` after building the frontend. This only
checks local dependencies, FFmpeg/FFprobe, writable storage, database integrity
and schema version, origin and configuration presence. It prints no credentials,
does not create or migrate a database and never contacts Sarvam. If the database
needs migration, make a verified new backup before launch. The launcher is
loopback-only; do not expose it with a tunnel or reverse proxy.

## Configuration

The launcher uses `http://localhost:3000` and `127.0.0.1:8000`. `SHRUTI_DATABASE` defaults to `private/shruti.sqlite3` at the repository root when launched this way. The [environment template](../backend/.env.example) documents variable names; copy the needed names into a private repository-root `.env`, which is ignored by Git and loaded by the backend. An already configured process environment takes precedence. Never put private keys into frontend variables.

- Email/password, Google and GitHub are the only sign-in options. Hosted sign-in requires separate email OTP. Configure real SMTP and OAuth apps for the exact origin using [authentication deployment](../backend/README.md#authentication-deployment). Local fixture mode is solely for private loopback development; no real SMTP or OAuth is needed for offline research. CI uses mocked OAuth and SMTP.
- Real Sarvam research is optional and disabled by default. Follow [the research protocol](RESEARCH.md). Never put a key in browser code, `NEXT_PUBLIC_*`, Git, screenshots, or a chat message.
- Do not share the local service through a public tunnel. The database, exports and backups require local access controls; the database is not encrypted at rest by Shruti. Use Account → Sign out to revoke your session.

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| `Python was not found` on Windows | Try `py --version`; use the virtual environment executable directly. |
| Missing package.json | Run npm with `--prefix frontend` from the root. |
| Port 3000 or 8000 already used | Stop previous Shruti processes before restarting. |
| Request blocked / 403 | Use the configured exact browser origin (default localhost, not 127.0.0.1). Signed-in mutations use the session cookie and `X-Shruti-Request: 1`. |
| Provider calls disabled or budget-limited | Offline tools still work. Check authenticated readiness and the private provider configuration; don't bypass review or quota limits. |
| Agent created a draft but no audio | Expected: a draft plan is not a completed provider result. Check the exact operation approval, private live gate and persisted job status. |

Check `http://localhost:3000/api/v1/health` for basic API health or `http://localhost:3000/api/v1/ready` for local database/worker readiness; signed-in research readiness is separate and does not prove provider access.

## Optional disposable browser smoke

After building the frontend, stop existing servers. In a separate development environment install Playwright (`python -m pip install playwright` and `python -m playwright install chromium`), then run `python scripts/smoke_workspace.py` from the repository root. It starts isolated local servers against a temporary synthetic SQLite database, verifies project links, durable validation, the agent draft, evidence downloads and mobile layout, and shuts them down. It refuses existing port listeners and never sends provider requests.

## Newsroom production rehearsal

After local sign-in, open Newsroom and create your own story or import a document you have permission to use. Review all source claims before confirming the source, save and approve a language script, attach a permitted PCM WAV, screen an actual transcript, listen and record a decision. Use Corrections and Evidence for version impact and private release checks. No live API key is required; artificial calibration fixtures are not speech evidence.

For Audio Library, install FFmpeg and FFprobe and verify both on PATH before starting. See [Audio Library setup](AUDIO_LIBRARY.md).

For the offline production browser walk-through, run `python scripts/smoke_production.py` after building the frontend and installing Playwright. It uses isolated artificial fixtures, provider calls disabled, and verifies private export bytes and release blocking. Run `python scripts/smoke_routes.py` to check every route and mobile navigation and `python scripts/smoke_playground.py` to test the actual API Playground and generated client commands. Run these sequentially; each uses the same loopback ports and its own temporary database. Use `python scripts/export_developer_schema.py --check` to verify the generated Playground contracts match FastAPI.
