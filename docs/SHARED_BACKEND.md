# Task 01 · Shared backend infrastructure

Schema v7 introduced and schema v9 hardens a reusable, owner-scoped foundation. It does not replace the existing newsroom, account, project or speech research workflows. No frontend design files changed. The existing local dataset validation API retains its original `succeeded` state and response shape; new provider jobs use the six explicit states below.

## Configuration and access

`backend/shruti_backend/config.py` loads server settings, validates the application origin and clamps numeric limits. Passwords, OAuth/SMTP credentials and provider configuration are excluded from settings representations; the launcher does not pass Sarvam, Shruti, Google or GitHub configuration to Next.js. Never put credentials in a `NEXT_PUBLIC_*` variable, browser payload, Git history, or exported evidence.

An ordinary local account can create workspaces and store authorized assets with no provider key. All external execution stays disabled until a local operator explicitly configures:

| Server environment setting | Purpose |
| --- | --- |
| `SHRUTI_ENABLE_LIVE` | Existing loopback live owner gate, default 0 |
| `SHRUTI_LIVE_OWNER` | Exact existing local account identity, e.g. `local:your-email`, or `account:<id>` |
| `SHRUTI_FOUNDATION_ENABLE` | Separate shared provider-job switch, default 0 |
| `SHRUTI_FOUNDATION_FREE_CREDITS_CONFIRMED` | Operator confirmed free credits and no billing liability, default 0 |
| `SHRUTI_FOUNDATION_MAX_REQUESTS` | Conservative lifetime reservations across shared and legacy calls, default 0 |
| `SARVAM_API_KEY` | Server-only key, injected securely through environment |
| `SARVAM_TTS_MODEL`, `SARVAM_TTS_VOICE` | Optional exact private model and voice from organizer configuration; never returned or committed |

Each job also requires explicit rights to send the input to Sarvam and confirmation of free credits/no billing liability. The request cap is not a monetary cap or a provider credit balance. OCR can consume page credits, TTS character credits and LLM token credits; verify the account and input's actual budget before enabling. Do not set these flags simply to clear a readiness warning. No live credentials, provider calls or real service access were exercised by the foundation's tests.

## Provider capability registry

`GET /api/v1/capabilities` returns the documented, locally supported inputs. It distinguishes configured and historical validated successes from current account access (which is not verified without a real request). The implementation supports a bounded subset of official model settings, not every possible voice or language. Unsupported parameters, aliases or languages are rejected before reserving a request. A configured private preview uses only public-safe aliases `configured-preview` and `configured-voice`, with documented local conservative constraints; real identifiers remain server-side. Schema v10 allows a second privately configured voice alias and supported locale; see [Voice Studio](VOICE_STUDIO.md).

| Operation | Public model | Transport and result |
| --- | --- | --- |
| speech_generation | Bulbul v3; limited documented public v4 Flash personas | REST `/text-to-speech`, exactly one validated PCM WAV with requested sample rate |
| speech_recognition | Saaras v4 | REST `/speech-to-text`, owned short WAV ≤30 seconds, optional documented timestamps; v11 adds bounded chunks and separately gated batch ([guide](TRANSCRIPTION.md)) |
| translation | Sarvam Translate v1; Mayura v1 | REST `/translate`, nonempty translated text and requested source/target pair |
| document_processing | Sarvam Vision v1 | `/doc-ai/v1/job/parse`, bounded authenticated status polling and structured results; partial/failed/rejected results are not successes |
| llm_reasoning | Sarvam 105B | `/v2/chat/completions`, bounded non-streamed plain text with explicit 105B non-thinking mode and completed finish reason; no tools executed |

References checked 26–27 Dec 2026: [TTS](https://docs.sarvam.ai/api-reference/text-to-speech/convert), [STT](https://docs.sarvam.ai/api/api-guides-tutorials/speech-to-text/rest-api), [translation](https://docs.sarvam.ai/api-reference/text/translate-text), [document parse](https://docs.sarvam.ai/api-reference/doc-ai/job/parse), [document status](https://docs.sarvam.ai/api-reference/doc-ai/job/status), [document structured results](https://docs.sarvam.ai/doc-ai/parse/response-format), [reasoning](https://docs.sarvam.ai/api/token-factory/models/sarvam-105b), [rate limits](https://docs.sarvam.ai/api/getting-started/rate-limits).

The shared provider protocol accepts only typed operations; the existing bounded Sarvam HTTP transport has fixed host, disabled redirects and environment proxies, deadlines, response size caps, validation and safe error categories. No provider response error is considered a successful output. HTTP status and numeric Retry-After are persisted; 429 pauses other queued submissions during the backoff. Quota/access errors pause further shared dispatch for an hour. No generation retry on any uncertain outcome. Document creation sends the local job ID as the provider's documented idempotency header, persists its remote ID and makes only fixed-host GET polls; no remote URL from a response is visited.

## Jobs and usage

- `queued`: stored before dispatch, permission and request budget reserved.
- `running`: a transaction assigns a one-use lease and records start/progress/attempt.
- `completed`: validated result bytes, output metadata, usage receipt and final job state committed together.
- `failed`: error reason, optional provider HTTP status/backoff and uncertainty flag, never a successful result.
- `cancellation_requested`: in-flight request cannot be assumed stopped; worker checks before proceeding and during polling.
- `cancelled`: queued cancellation releases the local reservation; cancellation after dispatch retains usage/uncertainty.

A unique workspace/idempotency key pins the exact request fingerprint. Repeating it returns the original job, including a failed or cancelled job; changing the payload gives 409. A different key for the same queued, running, cancellation-requested or uncertain request is permanently bound to the original job. A deliberately new key after a known successful outcome can represent a new operation. Requests with an unknown outcome or a completed provider response whose output could not be saved are blocked from identical redispatch pending reconciliation. Interrupted running leases become failed (or cancelled if cancellation requested) after expiry, retain evidence of possible dispatch and are never automatically re-run. Remote document IDs are retained internally for reconciliation, not exposed as links. A lease token prevents late completion. Queued work survives restart. When provider execution is disabled, it remains queued rather than being silently failed. Each new job is pinned to the exact credential and private model configuration via an internal digest, never written into the downloadable input asset; a changed key or modified input fails before dispatch. Existing v8 queued jobs without this pin must be cancelled and reauthorized rather than sent under an unknown credential. Up to 5 ordinary active jobs per account; a Studio batch can reserve up to 20 active jobs, still within the same lifetime budget; 500 historical jobs. A shared worker and the legacy dataset worker have separate lifecycles.

Usage is reservations and validated numeric provider receipts, not actual invoices, credits or cost estimates. Unknown/failed dispatched operations continue counting against the cap. Legacy reservation totals are also included in the conservative total gate. Legacy research remains gated by its existing independent-review workflow. The API does not send data anywhere by default.

## Shared assets

`BlobStore` abstracts opaque byte storage and metadata; the SQLite implementation commits metadata and bytes atomically, so the existing online backup includes both. An S3-compatible driver would require its own atomicity/reconciliation, access policies and configuration; none is deployed. Data is **not encrypted at rest** by Shruti. Protect the local database and backups.

Supported classes: original/generated/processed PCM WAV, authorized PDF documents, JSON transcripts, analysis results and JSON evidence/export packages. Internal provider input and output assets record provenance; public uploads cannot label data as provider-generated. Upload names are ignored; downloads use opaque IDs, attachment disposition and sandbox headers. Size/signature/PCM/JSON checks, ownership, workspace match, version lineage and SHA-256/byte-length validation protect local storage. PDFs are opaque attachments, never rendered or executed by the backend; known active/encrypted markers are rejected, which is not a comprehensive malware scan. No ZIP extraction, arbitrary paths, client redirects or open URL fetch. Limits: 16 MiB asset, 8 MiB PDF, 256 MiB per workspace, 512 MiB per owner. Explicit legacy audio import copies only rights-attested, digest-verified owned recordings into the selected workspace; old research references remain intact.

## API

All paths below start with `/api/v1`. Use an authenticated session cookie, `Origin` matching the configured origin and `X-Shruti-Request: 1` on writes. The frontend already has a same-origin API proxy. Errors retain the existing `detail` and add a stable `error` object and request ID. Structured logs include request ID, method, status and elapsed time, plus job ID/operation/status; no prompt, transcript, audio, provider response body or credentials.

| Method / route | Purpose |
| --- | --- |
| GET /health, /ready | Health and database/worker readiness, not live provider verification |
| GET /capabilities | Registry and configuration status |
| GET, POST /workspaces | List or create private workspaces (`{"name":"Editorial desk"}`) |
| GET /workspaces/{id} | Scoped workspace |
| GET /assets?workspace_id={id} | List metadata (optional workspace filter) |
| POST /assets | Multipart: `workspace_id`, `kind`, `rights_confirmed=true`, `file`, optional previous asset ID |
| POST /assets/import-audio | `workspace_id`, owned legacy `audio_id`, `rights_confirmed:true` |
| GET /assets/{id} | Metadata; optional workspace_id filter |
| GET /assets/{id}/download | Verify checksum; authorized opaque attachment |
| POST /jobs/submit | Validated provider operation, persistent job and input asset |
| GET /jobs?workspace_id={id} | List shared jobs (or `shared_jobs=true` for all owned shared jobs); without filters preserves legacy list |
| GET /jobs/{id} | Shared or legacy detail, owner-scoped |
| POST /jobs/{id}/cancel | `{"confirm":true}`; cooperative cancellation for shared jobs |
| GET /usage?workspace_id={id} | Reservation/receipt ledger and summary; account-wide query includes legacy reservation counts |

Example body for a **fictional** translation draft after secure real-provider setup:

```json
{
  "workspace_id": "<owned workspace UUID without hyphens>",
  "idempotency_key": "jaipur-translation-001",
  "permits_provider_processing": true,
  "confirms_free_credits_and_no_billing": true,
  "input": {
    "operation": "translation",
    "model": "sarvam-translate:v1",
    "text": "Fictional bulletin: 150 electric buses.",
    "source_language": "en-IN",
    "target_language": "hi-IN",
    "mode": "formal"
  }
}
```

An output is a **provider draft**, not a verified editorial translation, source truth, human verdict or publication authorization. The next feature phase may consume these authorized inputs/results through the existing newsroom’s exact script, claim and audio review gates. It is intentionally not wired to buttons that would spend credits without a separately confirmed workflow.

## Migration and verification

Stop the servers; pull main and create a new private database backup using `backend/backup.py` before startup. The additive transactional v9 migration preserves schema v6 and earlier records. It refuses databases from newer versions. Existing jobs, audio and newsroom endpoints remain compatible. Test both legacy and new APIs:

```text
cd backend
python -m unittest discover -s tests -v
```

The new tests use `httpx.MockTransport` at the real HTTP adapter boundary (no calls to Sarvam), exercise all 5 request shapes, validated results, provider failures, idempotency, actual worker lifecycle, restart, storage integrity, access and migration. Windows/Ubuntu CI runs alongside existing research and frontend builds.

## Reliability hardening (v9)

The private provider job history in Audio Library shows actual states, attempts, errors, reservations and completed output references, with explicit cancellation and result import. A validated response that cannot be saved is recorded as failed with known completed provider usage, not as successful audio. The receipt and opaque idempotency aliases prevent accidental redispatch across tabs/restarts. No provider calls are made while the server gate is disabled.
