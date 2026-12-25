# Shruti backend

FastAPI + SQLite on 127.0.0.1:8000. Next rewrites `/api/v1/:path*` to FastAPI, retaining the current frontend. The browser must use the exact origin set in `SHRUTI_APP_ORIGIN` (default http://localhost:3000). Mutations require the matching Origin and `X-Shruti-Request: 1` header plus the authenticated HTTP-only session cookie. Health and catalog are read-only public metadata. No CORS wildcard. Local-only password access is opt-in.

## Main API contracts

| Method/path (prefix /api/v1) | Purpose |
|---|---|
| GET /health, /catalog | Read-only health, benchmark drafts and model cards |
| GET /auth/session, /auth/github | Session metadata, begin GitHub OAuth |
| POST /auth/register, /auth/login, /auth/logout | Optional local credentials / server-side logout |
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
