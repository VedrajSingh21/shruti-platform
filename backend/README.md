# Shruti backend

FastAPI + SQLite on 127.0.0.1:8000. Next rewrites `/api/v1/:path*` to FastAPI, retaining the current frontend. The browser must use the exact origin set in `SHRUTI_APP_ORIGIN` (default http://localhost:3000). Mutations require the matching Origin and `X-Shruti-Request: 1` header plus the authenticated HTTP-only session cookie. Health and catalog are read-only public metadata. No CORS wildcard. Production sign-in requires a password or authorized OAuth identity, followed by a separate email verification code. Loopback-only development access is opt-in.

## Main API contracts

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

Set exact organizer-authorized identifiers and key server-side, never in version control. Use a local shell/environment secret mechanism. Environment names are in `.env.example`; this file is a template, **not loaded automatically**.

Set `SHRUTI_ENABLE_LIVE=1`, `SHRUTI_LIVE_OWNER=github:<numeric GitHub ID>` (or `local:<local email>`), and the private TTS model, voice and key. The server only permits the explicitly enabled local origin; it reserves two TTS and two ASR calls per pair before execution and never retries. The default lifetime caps are two each. Confirm actual free hackathon credit and no billing liability before enabling or running. Current implementation supports reviewed fictional Hindi neutral pairs only.

Use the signed-in Studio to save a draft. Examine the exact text and settings with an independent fluent reviewer. In an authenticated same-origin API request, submit the experiment id and displayed checksum to `POST /api/v1/tts/execute` with `independent_reviewer`, `independent_review_confirmed: true`, `free_credit_confirmed: true`, and `fictional_only: true`. These are researcher attestations, not independently proven review or actual billing guarantees. The backend validates the checksum and ownership, saves actual WAV and request IDs, and records partial failure without automatic retries. No human verdict is implied by receiving a transcript.

Actual voice and breath reliability require separate independent listening and annotated controls. The current model provides synthetic-calibration signal triage, not validated speech accuracy.

## Original model

The original CPU-only model and bounded DSP modules are carried forward from the previous Shruti repository. Weights are JSON, not executable serialized objects. Recreate them with:

```sh
cd backend
python train_signal_model.py --output retrained-signal.json
```

See [model card](SIGNAL_MODEL.md) for evaluation methodology and limitations. This repository does not contain human recordings or protected preview identifiers.

## Research completion workflow (schema v2)

The existing database migrates in place; account sessions, recordings, projects and provider reservations are retained. No new network calls happen during migration.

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
