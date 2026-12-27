# Task 07 — Multilingual news production

**Actual acceptance update:** one authored fictional source went through direct English-to-Hindi Translate, approved QA drafts, public-model narration and word-timed Saaras contextual screening for both source revisions (150 and 175). Changing the approved source invalidated the prior edition; exact old artifacts remain retained. A separately authorized provider response failed timing validation and was recorded failed before a distinct reviewed plan completed. Independent fluent review and final release remain pending. See [direct acceptance](DIRECT_PROVIDER_ACCEPTANCE.md).

Open an actual newsroom story, approve its current source checksum and choose **Production**. The shared provider infrastructure and Voice Studio/Transcription jobs remain the only dispatch paths; the production page starts empty.

## Workflow

1. Select a supported translation model, one or more story target languages and individual source segments or the complete article. Each language gets its own edition manifest. Selecting the source language copies the exact source locally rather than spending a translation request. Optional terminology entries are stored with the edition; each source term and its preferred target literal are shown for editorial review. They are not undocumented provider parameters or silently substituted into translated facts.
2. Review the bounded exact translation plan (at most 20 calls in a batch) and the real Sarvam dashboard's current rates, remaining free credits and lack of billing liability. The plan's *request slots* are not a credit balance or price. Explicitly authorize that particular content for provider processing. The default remains offline. The owner-scoped queued jobs persist even after refresh. Each request is independently validated at the shared HTTP adapter, and successful chunks retain exact source positions, output asset reference and job receipt. Uncertain outcomes are never silently replayed.
3. Materialize completed translations into an immutable draft revision, keeping original provider outputs. The editor may change the language text/claim renderings and glossary without corrupting the original. Optional 105B risk suggestions operate on a single source/translation segment and are returned only when a bounded JSON list contains excerpts found exactly in those texts. Source content is treated as quoted untrusted material; suggestions remain draft and cannot approve or mutate anything. No 105B or translation output establishes the external truth of the source.
4. The deterministic screen identifies missing/ambiguous claim renderings, numerical mismatches and glossary terms requiring review. An editor reviews the exact draft for factual fidelity and pronunciation; approval creates/reuses the existing newsroom's per-segment language scripts and checksum-bound script approvals. A source revision (even if unrelated) conservatively makes the affected edition workflow stale. Superseded script heads and changed language revisions also invalidate earlier narration approval for further generation/verification; earlier data remains available for inspection.
5. Select a real model/voice appropriate to the language from the shared capability registry. Review exact synthesis request count. Translation support does not imply TTS support. No provider voice or private preview identifier is invented or disclosed. Generate an edition via Studio's persistent manifest, preserving every completed segment and the assembled real library recording. A new explicitly requested attempt creates a new generation; earlier attempts/outputs stay intact. All re-dispatch, budget and idempotency checks remain server-side.
6. Review the actual Saaras source audio length and count of bounded synchronous chunks, then explicitly authorize transcription. The original immutable provider transcript version is pinned; automated literal screening does not equal listening. A private, explicit listening review records generation ID, audio checksum, transcript checksum, decision and notes. The editor must genuinely listen and review facts and pronunciation. Download the actual assembled audio and JSON edition evidence. Neither export is authorization to publicly release a story.

Private billable operations, generation and downloads are currently **story owner only**, matching the existing owner-scoped provider and audio workspace. Authorized story members may read the translation versions but cannot operate another owner's provider credentials or download private library assets. The existing exact-script/recording review and release workflow remains separate; whole-edition playback/listening review is not automatically an independent newsroom release approval. A producer who needs existing per-segment release must attach the relevant real audio assets to the approved segment script and obtain the existing independent review.

Failed language jobs never discard other completed languages. Within a failed language, completed chunks are retained in the immutable history; create a deliberate new targeted language/segment request only after checking existing reservations and the real provider ledger. The shared dispatch gate blocks uncertain replays. No batching/diarization is requested by this workflow. Long inputs are bounded and may require selecting fewer segments. This feature uses the implemented documented model subsets, not a promise of every model or language.

## API (prefix /api/v1/newsroom)

- GET /edition-capabilities — server-configured/documented translation and speech capability subset.
- POST /stories/{id}/translation-plan — exact selected source version/checksum, languages, optional segment keys/model/glossary; no provider requests.
- POST /stories/{id}/translate — same plan plus idempotency key and explicit provider-processing/free-credit attestations.
- GET /stories/{id}/editions; GET /editions/{id} — private history and per-language job states.
- POST /editions/{id}/materialize — save validated translation draft, no additional provider call.
- PATCH /editions/{id} — optimistic draft version, aligned text and exact claim bindings.
- POST /editions/{id}/approve — exact edition version/checksum and explicit fidelity attestation.
- POST /editions/{id}/generation-plan; POST /editions/{id}/generate — exact approved edition version/checksum and supported voice/model/settings.
- POST /stories/{id}/generate-editions — one bounded transaction for explicitly selected edition generation inputs.
- POST /editions/{id}/verification-plan; POST /editions/{id}/verify — actual completed generation ID, one explicit bounded recognition request plan plus consent for submit.
- POST /editions/{id}/listen-review — actual generated audio and original transcript checksum-bound listening decision.
- POST /editions/{id}/risk-draft; GET /editions/{id}/risk-drafts — optional bounded evidence-linked editorial advice, no auto-approval.
- GET /editions/{id}/generations/{generation}/download; GET /editions/{id}/export — actual WAV and private evidence JSON.

## Verification and budget

Automated tests use isolated HTTP transport fixtures for Sarvam Translate, Bulbul and Saaras and disposable PCM test data; no fake content appears in production storage. Tests exercise exact source binding, generation/transcription materialization, factual mismatch, stale source mutation protection, partial language failure, scoped access, idempotency and atomic request reservation rollback. **Real provider acceptance is not established.** Use only the owner's locally configured key and independently verified free-credit balance/rates. The application limits reservations, not rupee/credit expenditure. With 500 credits remaining, start with a reviewed short article segment, one target language and one short narration/transcription. Don't run bulk tests or auto-retries; verify the real dashboard before and after each request.


### Independent review before a release (schema v16)

An owner must invite an actual distinct Reviewer in story access controls.
The reviewer signs in using a separate authorized identity, opens the current
edition's latest exact recording in Language production, and records an honest
judgment with the exact original provider transcript and audio checksum. The
scoped review playback route does not grant general Audio Library or job access.
Self-approval, superseded audio, stale transcript, revoked reviewer membership
and unserved recordings cannot authorize a new release. A delivery receipt is
not proof that a human actually listened. Historical release files remain
immutable and cannot be recalled. For manually attached speech, release also
requires an independent reviewer distinct from the owner and producer.
