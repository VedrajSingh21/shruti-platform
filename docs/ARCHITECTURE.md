# Architecture and repository map

Shruti is one private local workspace, not a hosted public upload service. The Next.js client owns presentation; FastAPI owns authentication, validation, analysis, provider access and data persistence.

**Validated scope:** the shared provider paths are directly exercised for public TTS, ASR, Translate, 105B and Document AI; see [acceptance evidence](DIRECT_PROVIDER_ACCEPTANCE.md). The current production workflow binds generation and word-timed ASR to immutable source/script and exact job approval; the editorial agent reuses the same plan/dispatch contract. [PR #24](https://github.com/VedrajSingh21/shruti-platform/pull/24) completed this alignment in local tests and Windows/Linux CI. Human release authorization and hosted authentication remain separate boundaries. The private beta is not established by public-model acceptance.

| Path | Responsibility |
| --- | --- |
| `frontend/src/app/` | App Router landing, dashboard, Studio, Hub, labs, reports and sign-in pages |
| `frontend/public/brand/` | Visual assets and myna mascot |
| `backend/launch.py` | Starts Next and FastAPI on loopback; sets default database path |
| `backend/shruti_backend/main.py` | FastAPI lifecycle, request boundary and router registration |
| `backend/shruti_backend/auth.py`, `config.py` | Sessions, email/password, Google and GitHub, email OTP and server-only configuration |
| `backend/shruti_backend/audio.py`, `acoustics.py`, `acoustic_model.py` | PCM validation, signal processing and CPU inference |
| `backend/shruti_backend/agent/`, `backend/agent_cli.py` | Bounded research policy, tools, immutable audit and exact draft approval |
| `backend/shruti_backend/hub.py`, `comparison.py`, `stress.py`, `longform.py` | Dataset versions, comparison and descriptive research measurements |
| `backend/shruti_backend/live.py`, `provider.py`, `research.py`, `controls.py`, `evidence.py` | Explicit provider execution, independent listening and research evidence |
| `backend/shruti_backend/model_data/` | Original synthetic benchmark cases and trained Signal weights |
| `backend/shruti_backend/debugger.py`, `evidence.py` | Private derived diagnostic case and evidence exports; WAV, review and repeat validation |
| `backend/shruti_backend/db.py` | SQLite schema, migrations and account-owned state |
| `backend/shruti_backend/projects.py`, `jobs.py`, `backend/backup.py` | Owner-scoped projects, durable local validation, verified SQLite online backup |
| `backend/tests/`, `scripts/check_public_tree.py` | Unit/integration checks and public-source boundary |
| `.github/workflows/` | Windows/Ubuntu CI |

## Data and trust boundaries

- Next rewrites `/api/v1` to the loopback backend. Authenticated mutations require an exact Origin, request header and session; public health and capability metadata do not expose records.
- SQLite contains account-owned metadata, original WAV bytes, technical measurements, immutable dataset snapshots, experiment records and agent audits. Audio access is scoped. A snapshot freezes metadata/digest, not a separate audio archive.
- The agent can read owned evidence and propose a draft; it cannot invoke a provider, publish data, run arbitrary commands or impersonate a reviewer. Its own inference is deterministic and local.
- The execution gateway separately reserves provider calls before actual reviewed use. It saves receipts and partial failure; there is no automatic provider retry. API keys and private preview configuration live in the server process, never client code.
- Independent human hearing and judgment remain separate from typed normalizer results, DSP estimates and provider transcripts. The speech debugger distinguishes raw recorded outcomes from byte-verified eligible matched outcomes and preserves exact input deltas, settings fingerprints and repeat denominators.

## What is verified

The automated suite covers local accounts, owner isolation, mocked OAuth/SMTP, real artificial PCM analysis, typed screening, private research workflow and agent approval, without paid inference. The original Signal score is limited to artificial calibration. Real provider access, human-validated findings, public deployment, load behavior and encrypted production storage are not verified.

Schema v6 adds an isolated private newsroom ledger with immutable source, multilingual script and audio versions, exact reviews, correction impact and private releases. See [newsroom API](NEWSROOM_API.md). Schema v5 adds hosted authentication with email OTP. Schema v4 extends the existing agent audit with owner-only projects and explicit resource links, durable read-only validation jobs, private profile/experiment detail and evidence export. The local worker uses transactional claims, version-pinned input, bounded attempts and lease fencing; live calls do not enter this retry queue. The Projects & validation screen exposes linked resources and durable jobs; Research Agent and experiment evidence panels use account-scoped APIs.

For precise request contracts and limits see [backend README](../backend/README.md); for model details see [Signal model card](../backend/SIGNAL_MODEL.md).

## Shared infrastructure (schema v7)

The separate shared workspace and asset ledger adds immutable BLOB storage, provider input/output references, a one-dispatch background worker and conservative usage reservations. It reuses authentication, SQLite transactions, the bounded Sarvam HTTP transport and existing readiness checks, and preserves the legacy API contracts. See [Task 01](SHARED_BACKEND.md).

## Audio Library (schema v8)

Private workspace media library adds incremental SQLite BLOB storage, actual FFprobe/FFmpeg decode, checksums, original/analysis references, versioning, authorized range playback and links to the existing shared and research ledgers. See [Audio Library](AUDIO_LIBRARY.md).

## Schema v9: stronger cross-tool evidence boundaries

Persisted submission aliases prevent duplicate charges for identical active/uncertain requests even across browser tabs. Internal credential pins protect queued work from configuration changes. Audio library bridges validate exact original/analysis bytes and cached research copies, and the library exposes the authenticated provider job history.

## Schema v10: production Voice Studio

Immutable script revisions and paragraph manifests reference existing shared jobs and private audio assets. A restart-safe local materializer imports validated clips and assembles compatible WAVs without provider replay. [Voice Studio](VOICE_STUDIO.md).

## Schema v11: Transcription

Versioned requests bind exact Audio Library samples to shared Saaras jobs. Provider results retain their original timings and provenance; the local worker creates immutable transcript/cue versions and exports. [Transcription](TRANSCRIPTION.md).

## Schema v12: complete editorial production foundation

Story source ingestion, editorial intelligence and multilingual edition orchestration extend the existing immutable newsroom ledger, with original source documents, traceable evidence, draft-only provider outputs and explicit editor review. They reuse the shared provider reservation ledger and Audio Library, Studio and Transcription; a generated or translated draft is not evidence of truth or an approved release. [Story import](NEWSROOM_INGESTION.md), [Editorial intelligence](EDITORIAL_INTELLIGENCE.md), [Multilingual production](MULTILINGUAL_PRODUCTION.md).

## Schema v13: speech evidence and local audio tools

[Speech verification](SPEECH_VERIFICATION.md) pins exact generation, script, source, audio and original transcript evidence, separating automated screens from listening verdicts. [Voice Anatomy](VOICE_ANATOMY.md) and [Comparison Lab](VOICE_COMPARISON.md) use bounded computed features, and [refinement](AUDIO_REFINEMENT.md) commits new asset versions with immutable operations and disclosure. The shared provider budget remains a local reservation cap, not a credit balance.

## Schema v14: consented profiles and versioned Atlas

Voice reference profiles aggregate local acoustic analyses from documented, authorized recording references. Production presets are restricted to supported server-configured options; applying a preset does not generate audio. Speech Atlas indexes owned records, references shared library bytes and pins exact transcript versions in private dataset manifests. Archived or revoked references cannot be reused. Asset deletion protects reference and snapshot evidence. See [Voice Profiles](VOICE_PROFILES.md) and [Speech Atlas](SPEECH_ATLAS.md).

## Schema v15: controlled suites, scoped agent and production exports

Beta Lab persists private suite definitions, immutable request plans, trial job identifiers, exact source audio and original provider transcript evidence. The shared worker advances approved bounded trials after restarts, but never creates live requests if the account/configuration gate is off. Request slots are not Sarvam credit balances. Human listening attestation is separate from automated screening.

The editorial agent persists scoped sessions and exact tool proposals; only separately approved operations can invoke their allowed service contracts. Optional provider reasoning returns validated proposals, never arbitrary commands or editorial approvals. Production artifacts snapshot actual bytes and checksums, revalidate current release prerequisites before storing a version, and retain past releases privately. No outside publication is automatic. See [Beta Lab](BETA_LAB.md), [Editorial agent](EDITORIAL_AGENT.md), and [Production exports](PRODUCTION_EXPORTS.md).


## Schema v16 — independent listening and acoustic evidence

Additive schema: current edition reviewer audio-delivery records, anonymous
comparison listening sessions, and Beta pair acoustic reports. New release
creation requires separate reviewer identity, current authorization and exact
pinned evidence; opening audio is not proof of a listening judgment. Existing
private history is retained. Standalone PDF evidence exports, staged provider
operation allowlists, email recovery and guided views add no external
publication or billing. See [live acceptance](LIVE_ACCEPTANCE.md),
[naturalness study](NATURALNESS_STUDY.md), and [security review](SECURITY_REVIEW.md).


### End-to-end product map

```mermaid
flowchart TD
  I[Import approved source / record / upload] --> N[Newsroom and Speech Atlas]
  N --> E[Editorial intelligence and claim review]
  E --> T[Approved multilingual script]
  T --> S[Voice Studio / configured Sarvam TTS]
  S --> L[Shared private Audio Library]
  I --> L
  L --> A[Transcription and contextual verification]
  L --> B[Voice Anatomy / reference profiles / comparison]
  B --> C[Localized non-destructive refinement]
  C --> L
  B --> D[Independent masked listening]
  A --> R[Current evidence and distinct editorial reviewer]
  D --> R
  R --> P[Private approved production package]
  N --> Q[Controlled Beta Lab and typed editorial agent]
  Q --> L
```

This is an architecture and intended workflow, not a claim of live-provider
acceptance or external CMS publishing. Every professional claim must reference
actual data, versioned inputs and real review evidence.
