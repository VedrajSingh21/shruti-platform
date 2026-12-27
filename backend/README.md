# Shruti backend

FastAPI + SQLite on 127.0.0.1:8000. Next rewrites `/api/v1/:path*` to FastAPI, retaining the current frontend. The browser must use the exact origin set in `SHRUTI_APP_ORIGIN` (default http://localhost:3000). Mutations require the matching Origin and `X-Shruti-Request: 1` header plus the authenticated HTTP-only session cookie. Health and catalog are read-only public metadata. No CORS wildcard. Production sign-in requires a password or authorized OAuth identity, followed by a separate email verification code. Loopback-only development access is opt-in.

## Getting started

Use the repository-root commands in [the quickstart](../docs/QUICKSTART.md); the Next app now lives in `frontend/`. Run the launcher from the repository root so its default database is `private/shruti.sqlite3`. See the [architecture map](../docs/ARCHITECTURE.md) and [research protocol](../docs/RESEARCH.md) for the user-facing workflow.

## Main API contracts

See the curated [Developer API playground and live OpenAPI-derived contracts](../docs/DEVELOPER_API.md). The complete FastAPI schema can be generated locally without connecting to Sarvam; it is not publicly hosted. Browser and scripts use the same API authorization and origin boundary.

| Method/path (prefix /api/v1) | Purpose |
|---|---|
| GET /health, /catalog | Read-only health, benchmark drafts and model cards |
| GET /auth/session, /auth/github, /auth/google | Session metadata, begin OAuth |
| POST /auth/register, /auth/login | Start password + email-code flow |
| POST /auth/otp/verify, /auth/logout | Complete verification / revoke server session |
| GET /workspace, /datasets, /profiles, /experiments | Scoped list of actual account records |
| POST /datasets | name, language, license, optional category |
| POST /anatomy/inspect | multipart PCM WAV file, rights_confirmed=true, optional dataset_id, language, transcript and source_type |
| GET /anatomy/samples/{id}, /anatomy/samples/{id}/wav | Scoped analysis and actual audio |
| POST /anatomy/samples/{id}/review | region_id, status, listened=true |
| POST /profiles | name, sample_ids, optional recording_condition |
| POST /comparison | left_id, right_id, optional subjective ratings and listened=true |
| POST /stress | sample_ids for descriptive repeated-recording analysis |
| POST /benchmarks/run | benchmark_slug; saves draft only |
| POST /benchmarks/screen | case_id, transcript, fictional=true; typed written check |
| POST /tts/generate | baseline, variant, language, pace, expression, model=sarvam-latest; saves draft only |
| POST /tts/execute | Explicitly enabled restricted owner-only research execution |
| GET /reports | Private aggregate report with actual records |
| POST /datasets/{id}/delete, /anatomy/samples/{id}/delete, /profiles/{id}/delete, /experiments/{id}/delete | confirm=true, reference checks; provider evidence retained |

Uploads max 16 MiB, 60 seconds, 8–48 kHz mono/stereo integer PCM. 200 recordings, 256 MiB audio, 100 datasets/profiles and 200 experiments per account. A single analysis slot bounds expensive DSP. Provider calls cap independently in SQLite; no paid provider is called on startup. Local data not encrypted and not a publicly accessible multi-user hosting environment.

## Private provider settings (optional)

Set exact organizer-authorized identifiers and key server-side, never in version control. Use a local shell/environment secret mechanism. Environment names are in `.env.example`; this file is a template, **not loaded automatically**. The backend reads a separate Git-ignored repository-root `.env` if present; keep keys server-only.

Set `SHRUTI_ENABLE_LIVE=1`, `SHRUTI_LIVE_OWNER=github:<numeric GitHub ID>` (or `local:<local email>`, or `account:<exact internal account ID>` from the signed-in session for Google OAuth), and the private TTS model, voice and key. The server only permits the explicitly enabled local origin; it reserves two TTS and two ASR calls per pair before execution and never retries. The default lifetime caps are two each. Confirm actual free hackathon credit and no billing liability before enabling or running. Current implementation supports reviewed fictional Hindi neutral pairs only.

Use the signed-in Studio to save a draft. Examine the exact text and settings with an independent fluent reviewer. In an authenticated same-origin API request, submit the experiment id and displayed checksum to `POST /api/v1/tts/execute` with `independent_reviewer`, `independent_review_confirmed: true`, `free_credit_confirmed: true`, and `fictional_only: true`. These are researcher attestations, not independently proven review or actual billing guarantees. The backend validates the checksum and ownership, saves actual WAV and request IDs, and records partial failure without automatic retries. No human verdict is implied by receiving a transcript.

Actual voice and breath reliability require separate independent listening and annotated controls. The current model provides synthetic-calibration signal triage, not validated speech accuracy.

## Original model

The original CPU-only model and bounded DSP modules are carried forward from the previous Shruti repository. Weights are JSON, not executable serialized objects. Recreate them with:

```sh
cd backend
python train_signal_model.py --output retrained-signal.json
```

See [model card](SIGNAL_MODEL.md) for evaluation methodology and limitations. This repository does not contain human recordings or protected preview identifiers.

## Research completion workflow (introduced in schema v2)

The existing database migrates in place; recordings, datasets, account records and provider reservations are retained. Schema v5 requires a fresh OTP-verified session for hosted access. No new network calls happen during migration.

1. In Voice Studio choose an optional typed benchmark case (3 quick examples plus nine eligible synthetic pilot cases), edit one controlled variable and save a draft. The exact checksum includes text, settings and typed assertions. A written script screen is not speech evidence. The held pilot case remains excluded.
2. Open the draft in **Hub → Experiments → Open research controls**. Read server readiness; the server never sends secrets to the browser. Live synthesis is disabled by default. Enable it only for the intended local owner with verified free-credit balance. The existing server-only variables in `.env.example` apply. Independently review the exact draft and attest fictional input, independent review and free credits. The execute button reserves exactly two TTS and two ASR calls transactionally, returns immediately, and the local job writes each real receipt and clip as it completes. Refresh/poll is read-only. A stopped job retains its reserved quota; after a process restart, an interrupted job can be closed explicitly without further calls.
3. After actual clips exist, explicitly confirm permission to share with one independent consenting reviewer, then create a private invitation. The code is one-account claimable and expires after 24 hours; the owner cannot claim their own pair. A different authenticated account can enter the code in the existing Experiment Repository. Reviewer audio URLs are scoped and opaque. Reviewer records both immutable heard statements before the role, script or expected assertion is revealed. The reviewer then records one immutable judgment per clip. This is independent-account attestation, not external identity verification. The owner can revoke access or extend a claimed invitation; recorded evidence is retained.
4. Matched outcomes: A = both pass, B = baseline passes and variant fails, C = baseline fails and variant passes, D = both fail; unresolved is separate. Only resolved B supports preparing confirmation drafts. Create at most five fresh repeat drafts one by one from the original screening pair. Each requires independent text review and verified free credits again, exact original provider/settings fingerprint, fresh call reservations, alternating order and independent listening. Report the descriptive confirmation threshold only after all five are human-resolved (baseline failures ≤1, variant failures ≥3). No population-level statistical claim.
5. In Voice Stress Lab, select an actual rights-attested human reference recording (≤30s) and typed case for ASR-only controls. An independent reviewer must know the actual correct/incorrect spoken text, verify the value and consent to provider transmission. The typed checker must be able to represent the known truth unambiguously. Each authorized control reserves one ASR call and no TTS call; a duplicate WAV cannot inflate denominators. Reports distinguish false alarms, missed errors, and unresolved controls. Neither test fixtures nor mere provider transcripts prove human ground truth.
6. Export actual private reports. Model/voice identifiers and API keys remain private; reports distinguish screen, independent attestations, raw counts and confirmation. No automatic provider calls, auto-review or public publication.

### Data hub workflow

Select a private dataset and open Manage dataset: validate actual PCM metadata and SHA-256 from stored WAV bytes, export metadata-only manifests, and freeze immutable version snapshots. The manifest records source, rights attestation, transcript presence, sample rate, duration, digest and validation issues. Attach/detach private recordings explicitly; metadata changes and membership updates advance dataset version. Older snapshots preserve exact metadata and digest. No public publishing, raw exports or cross-owner access occurs. Profile comparisons use measured aggregates from distinct source recordings and a held-out recording, not source identity inference or a synthesized voice.

### Added endpoints

| Method + path (prefix /api/v1) | Function |
|---|---|
| GET /research/readiness | Actual database schema, server configuration status and remaining reserved budget (no secrets or provider requests) |
| GET /research/pairs/{id} | Exact saved draft, run ledger, review state and confirmation summary |
| POST /tts/close-interrupted | Explicitly close unfinished job after restart without retrying or refunding reservations |
| POST /research/pairs/{id}/invite, /revoke-invite, /extend-invite | Owner-controlled private independent listening access |
| POST /research/listening/claim | Claim a private code as a different account |
| GET /research/listening/{id}, /{trial}/wav | Review state and scoped clip; expected text revealed only after both heard statements |
| POST /research/listening/{id}/{trial}/heard, /judgment | Lock actual listening statement and then reviewer judgment |
| POST /research/pairs/{screening_id}/repeat | Create one fresh confirmation draft, max five (no provider call) |
| POST /research/controls, GET /research/controls | Authorize ASR-only control / report resolved denominators |
| POST /research/longform | Descriptive pitch/energy drift across user-attested ordered, same-condition chunks |
| GET /datasets/{id}, /validate | Private dataset manifest and actual technical WAV/digest validation |
| POST /datasets/{id}/update, /snapshot, /datasets/assign | Edit, freeze version, attach/detach recording |
| GET /datasets/{id}/snapshots/{revision} | Exact immutable metadata-only snapshot |
| POST /anatomy/samples/{id}/metadata | User-attested transcript and language, separate from immutable provider transcripts |
| POST /profiles/compare | Compare an actual held-out recording with a measured acoustic reference |

The integration suite uses isolated temporary SQLite, artificial calibration WAVs, mocked GitHub OAuth and mocked Sarvam transport. It exercises the complete five-repeat control flow without a real provider request. Actual beta availability, free credits, voice performance and human results remain unverified until the owner completes genuine experiments. The application is local-first; do not expose it publicly without durable storage, quota/access management, moderation and an independently reviewed production deployment.

## Shruti Research Agent

See [AGENT.md](AGENT.md). Schema v3 adds immutable account-owned agent audit
records and an exactly approved local draft receipt without changing the
existing research evidence tables. The agent reuses the existing measured
backend tools and original Signal model; it never executes live provider
calls or fabricates a judgment. Use the CLI or authenticated same-origin
`/api/v1/agent` endpoints.

## Product infrastructure (schema v4)

The v4 migration is additive: existing resources, session digests, recordings, research
evidence, snapshots and provider reservations remain intact. Back up before upgrading.
New endpoints are under the same authenticated /api/v1 boundary. Projects & validation, experiment evidence export and profile export use these real account-scoped endpoints.

| Method and path | Purpose |
|---|---|
| GET /ready | Database and local dispatcher readiness; no provider requests |
| GET /projects?limit=25&offset=0 | Paginated owner-only project index |
| POST /projects | Create with name and optional description |
| GET /projects/{id} | Project details and explicit resource links |
| PATCH /projects/{id} | Replace project name and description |
| POST /projects/{id}/resources | Attach an owned resource, kind and resource_id |
| POST /projects/{id}/resources/detach | Detach without deleting resource |
| POST /projects/{id}/delete | confirm=true, deletes only project and links |
| POST /jobs/dataset-validation | Queue dataset_id, version and idempotency_key |
| GET /jobs?limit=25&offset=0 | Paginated owner-only job history |
| GET /jobs/{id} | Status, attempts, pinned input, result or safe failure code |
| POST /jobs/{id}/cancel | confirm=true; queued jobs only |
| POST /jobs/{id}/delete | confirm=true; terminal history only |
| GET /profiles/{id} | Private profile detail |
| GET /experiments/{id} | Private experiment metadata and current research summary |
| GET /experiments/{id}/export | JSON attachment with SHA-256 of canonical payload |

Project resources can be datasets, profiles, experiments or audio recordings. All
lookups check the caller's owner id. Links clear when a referenced resource is deleted;
deleting a project does not delete data or research evidence. A workspace can have up
to 100 projects, each with up to 500 resource links.

### Durable validation jobs

A local worker starts and stops with the FastAPI lifespan. It transactionally claims a
persisted SQLite job and uses a lease token to fence stale results. Expired leases can
be claimed again up to three attempts; queued jobs survive a process restart. This is
safe specifically because dataset validation is read-only and has no paid side effects.
The worker validates the exact requested dataset version using a consistent SQLite
read transaction. If it is no longer available, it returns dataset_version_changed
or dataset_not_found rather than silently evaluating a different dataset. Results
contain the actual validation manifest and checksum, not raw audio bytes.

Use a unique client-generated idempotency key for each intended logical validation.
Retrying the same key and payload returns the original job; reusing it for different
input yields 409. The key is retained while job history exists. A workspace can have
five queued/running jobs and up to 200 retained jobs. Poll GET /jobs/{id} until a
terminal state; do not poll indefinitely. Cancelling a running job is not supported.
Deleting terminal jobs removes their retained result and idempotency record. Historical
validation metadata may refer to a dataset that is subsequently changed or deleted.

Live Sarvam calls intentionally retain the original reservation and explicit
interruption policy: they are **not** put into the auto-retry local job queue.
Provider JSON bodies are now bounded while streaming. No live provider access or
billing has been verified by the tests.

### Operator checklist and recovery

This remains a single-node private research system. The local SQLite database stores
private audio and metadata and is not encrypted by the application. Do not expose it
as a public multi-tenant SaaS deployment without implementing and verifying the
production controls described below.

1. Before installing an updated schema (currently v16), create a consistent online backup:

   ```sh
   python backend/backup.py /absolute/path/to/shruti.sqlite3 /secure/backups/shruti-before-v16.sqlite3
   ```

   The command requires an existing source and a new destination, checks integrity
   and foreign keys, and does not overwrite an existing file. Keep backups outside
   Git and public storage, enforce OS access controls and encryption at rest, and
   rotate/expire them according to your privacy policy. On Windows check backup
   filesystem permissions separately. The destination filesystem must support hard links.

2. Run `python backend/preflight.py --production` from the root after building.
   The checks are offline and redact key values, do not prove credits, and refuse
   to migrate an existing database. New POSIX DB files are created owner-only;
   existing files/directories must be secured by the operator. Windows ACLs need
   manual verification. Start the existing launcher on loopback. Use configured email/password, Google or GitHub with email verification for hosted sign-in.
   For a local-only test account the existing --local-account flag is available.
   Do not share a local account or server credentials.

3. Verify GET /api/v1/ready, sign in, create a dataset and poll a validation job.
   The readiness endpoint checks database, workers and media executable availability;
   missing media tools returns 503/degraded. It does not assert provider access.

4. For restore, stop all API/worker processes, preserve the current database and
   WAL as an offline rollback copy, verify the backup in a separate location,
   then use the backup utility to make a new recovered SQLite copy (do not modify
   the sole backup), set the absolute SHRUTI_DATABASE path and start a single process.
   Avoid restoring a provider ledger and issuing calls again without manually
   reconciling reservations and actual provider billing/evidence.

5. Run the regression suite:

   ```sh
   cd backend
   python -m unittest discover -s tests -v
   ```

### Remaining production tasks (not implemented by this release)

- Managed PostgreSQL migration and private object storage with encrypted backups.
- Separate job workers and a production queue, worker heartbeats, monitoring,
  administrative quota policies and global storage/cost limits.
- Public dataset moderation, license/consent verification, deletion/retention
  policy across exports and backups, access audit trails.
- Public-deployment security review, load tests, dependency scanning and disaster
  recovery drills. Do not remove the local-only provider safety gates simply to
  deploy to the internet.
- Live Google and GitHub OAuth/SMTP provider setup, Sarvam beta access and actual human review
  remain dependent on credentials, permissions and independent evidence.


## Authentication deployment

There are three sign-in options: email/password, Google OAuth, and GitHub OAuth.
All hosted sign-ins require a separate six-digit email OTP, valid for 10 minutes
and at most five failed attempts. Email registration creates the account only
after OTP verification. OAuth uses the provider's immutable account ID and
verified email; accounts are not automatically merged by matching email.
Passwords have a six-character minimum and no password-specific maximum
(the shared request-body limit still applies). Use a long unique password.
Email OTP is two-step verification, not phishing-resistant MFA.

Configure server-only environment variables (never commit values):

```dotenv
SHRUTI_APP_ORIGIN=https://your-actual-domain.example
SHRUTI_LOCAL_AUTH=0
SHRUTI_EMAIL_AUTH=1
GOOGLE_CLIENT_ID=
GOOGLE_CLIENT_SECRET=
GITHUB_CLIENT_ID=
GITHUB_CLIENT_SECRET=
SHRUTI_SMTP_HOST=
SHRUTI_SMTP_PORT=587
SHRUTI_SMTP_USER=
SHRUTI_SMTP_PASSWORD=
SHRUTI_SMTP_FROM=
SHRUTI_SMTP_SSL=0
```

Register exact callback URLs with the providers:
`<origin>/api/v1/auth/google/callback` and
`<origin>/api/v1/auth/github/callback`. Google requires openid/email/profile;
GitHub requests read:user and user:email to obtain the verified primary email.
SMTP uses authenticated STARTTLS by default or implicit TLS when
SHRUTI_SMTP_SSL=1 (typically port 465). Provider buttons disable when credentials
or OTP delivery are missing. OAuth access tokens are not persisted.
Existing unverified sessions cannot enter hosted workspaces; legacy password
accounts can verify their email during the next login.

The existing explicit loopback development mode without SMTP retains its
local fixture behavior; never enable or expose it in a deployed environment.
To exercise OTP locally, enable email auth and supply a real test SMTP service.
The automated tests mock OAuth and SMTP. Before launch, verify all three real
provider flows against the actual HTTPS origin, including email delivery and
callback routing. SQLite and process-local hashing concurrency are appropriate
for the current single-instance design; multi-instance deployment needs
shared durable authentication state and coordinated limits. Account recovery,
self-service provider linking, authenticator-app enrollment, and passkeys are
not implemented by this change.

Run `python -m unittest discover -s tests -v` from `backend/`.

## Speech debugger case API (schema v5; additive)

The speech debugger derives a conservative private report from existing experiment, run, WAV, independent listening and confirmation records. No new database schema, provider requests or frontend files are required. The existing `/experiments/{id}` response and metadata export include an additive `debugger` field for controlled pairs.

| Method/path (prefix /api/v1) | Purpose |
| --- | --- |
| GET /debugger/cases/{id} | Owner-only controlled-pair diagnosis, original input and text delta, role-level evidence and candidate workaround |
| GET /debugger/cases/{id}/export | Owner-only JSON attachment with SHA-256 of canonical payload |

A matching stored WAV digest is checked against actual bytes. Draft checksum, independent script-review checksum, written invariant screens, provider reservation and TTS receipt, paired settings, and independently resolved listener observations are required for eligibility. Conflicting judgments of identical audio or invalid evidence cannot justify a repeat; existing and new repeat execution checks enforce eligibility before reserving additional calls. The five-repeat descriptive threshold excludes corrupted/incomparable/unresolved pairs, and the private reports keep raw judgments separate.

The Research Agent's evidence ledger also exposes metadata-only diagnostic classifications; it directs the user to the byte-verified case export rather than claiming it diagnosed a TTS model's internal cause. Candidate alternate wording is not a guaranteed fix. See [product vision](../docs/PRODUCT_VISION.md) and [research protocol](../docs/RESEARCH.md).

## Newsroom API (schema v6)

See [the newsroom API and workflow](../docs/NEWSROOM_API.md) for exact source, editor approvals, versioned scripts, audio, review, corrections, invitations and private releases. The initial ledger has no automatic provider calls; schema v12 adds explicitly gated edition and intelligence jobs. Existing research controls remain separate.

## Shared foundation (schema v7)

See [shared backend infrastructure](../docs/SHARED_BACKEND.md): workspace/asset ownership, local BLOB driver, five validated provider request adapters, persistent jobs, usage, failure and cancellation semantics. No live provider requests have been verified in CI.

## Audio Library (schema v8)

See [Audio Library API](../docs/AUDIO_LIBRARY.md) for authenticated incremental BLOB storage, real FFmpeg decoding, byte-range streaming, versioned trimming, workspace library and research bridges. Install FFmpeg/FFprobe on the backend host. No live provider calls are required for local media operations.

## Schema v9 reliability hardening

Existing v8 keys are backfilled into the persistent request alias ledger; new jobs pin the exact credential configuration without publishing credentials or their fingerprints. See [Task 01](../docs/SHARED_BACKEND.md) and [Task 02](../docs/AUDIO_LIBRARY.md).

## Schema v10 — Voice Studio

See [the production Voice Studio guide](../docs/VOICE_STUDIO.md) for scripts, generation plans, per-segment receipts, library assembly, and the gated two-voice live procedure. Live access remains unverified.

## Schema v11 — Transcription and subtitles

See [Transcription guide](../docs/TRANSCRIPTION.md) for durable Saaras chunk/batch jobs, versioned transcripts and actual timestamp exports. Live Saaras access remains unverified.

## Schema v12 — Editorial source and language production

See [Story import](../docs/NEWSROOM_INGESTION.md), [Editorial intelligence](../docs/EDITORIAL_INTELLIGENCE.md), and [Multilingual production](../docs/MULTILINGUAL_PRODUCTION.md). These use immutable story/source versions, reviewed claim evidence, and the shared provider ledger. Real access remains pending.

## Schema v13 — Speech verification, DSP, comparisons and editing

The [speech verification engine](../docs/SPEECH_VERIFICATION.md) shares real Studio and Saaras job provenance; actual provider acceptance remains pending. [Voice Anatomy](../docs/VOICE_ANATOMY.md), [comparison](../docs/VOICE_COMPARISON.md) and [audio refinement](../docs/AUDIO_REFINEMENT.md) process real owned recordings locally using NumPy/SciPy, FFmpeg and SoundFile. No live credits are needed for local acoustic analysis or editing. Preserve original assets and disclose modifications in editorial evidence.

## Schema v14 — private voice references and Speech Atlas

See [Voice Profiles](../docs/VOICE_PROFILES.md) and [Speech Atlas](../docs/SPEECH_ATLAS.md). Reference analyses, approved presets and dataset snapshots pin exact source asset or transcript versions. These tools do not clone voices, publish datasets, or call providers automatically. Back up the database before migrating.

## Schema v15 — beta suites, editorial assistant, immutable exports

See [Beta Lab](../docs/BETA_LAB.md), [Editorial Agent](../docs/EDITORIAL_AGENT.md) and [Production Exports](../docs/PRODUCTION_EXPORTS.md). Back up before migrating. These additions reuse existing service adapters, authorization and request accounting. No change makes real provider credits free; no provider access or speech-quality claim is validated by mocked HTTP/PCM fixtures.


## Schema v16 — independent listening and acoustic acceptance

Before upgrading, create a new verified private backup. The migration adds
tables for scoped edition reviewer audio delivery, masked comparison sessions,
and actual Beta pair acoustic reports. No existing evidence is overwritten.
Private PDF export and bounded product-specific operator launch are available.
See [final acceptance matrix](../docs/FINAL_ACCEPTANCE_MATRIX.md) and
[live acceptance](../docs/LIVE_ACCEPTANCE.md) for actual status and steps.
