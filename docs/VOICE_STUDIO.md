# Task 03 · Voice Studio

Voice Studio is a private speech-production workspace alongside the existing controlled speech research tools. It starts empty: a user writes, pastes or imports UTF-8 text, splits paragraphs and assigns actual documented speaker/language settings. Scripts persist in SQLite v10 with optimistic revision checks, checksums and version history. Automatic saving runs after valid edits; a revision conflict requires reopening the latest saved script. The production workflow does not use the research catalog, placeholder tones or generated sample recordings.

## Models and real speech

The public REST reference and the organizer's private preview guide were checked on December 26. The private model uses opaque server-configured aliases, not public disclosure of its identifier or restricted guide. Its guide specifies 500 characters per request (including supported expressive markup), pace 0.5–2, pitch −0.5–0.5, loudness 0.1–2.5 and several WAV sample rates. The implemented WAV subset is 16,000, 22,050 and 24,000 Hz. Only the exact locally configured voices and their configured supported language codes appear in the preview's menu. A second alias is available only when a second distinct voice is configured. Public Bulbul v3 and the previously documented v4 Flash subset remain available.

The preview supports documented emotion and sound tags **inside text**, not fabricated API emotion arguments. Tagged paragraphs that exceed the documented limit must be split manually so a tag is not cut in half. The editorial glossary is a non-cascading, literal, case-sensitive script transformation; its exact outgoing text is shown in the plan. It is not Sarvam's native pronunciation dictionary service. No temperature or preprocessing controls are exposed for the private preview. A model or voice being listed does not establish access or sufficient credits.

## Workflow

1. Write/import a script, add paragraphs and select model, language, supported speaker, pace, pitch, loudness and common sample rate. Save a new revision or let the valid draft auto-save.
2. Optionally add glossary replacements. Select individual paragraphs or leave selection empty for all. Optionally choose two or three compatible voices for parallel **variants**.
3. Review the exact generation plan, text, characters and upper-bound request count. The local reservation count is not a billing estimate or provider credit balance. Confirm permission to send the content, adequate verified free credits and zero billing liability.
4. A generation manifest pins the script revision, ordered paragraph/chunk inputs, job keys and shared provider records. At most 20 planned requests per batch; a long script can be generated in selected batches. An atomic reservation transaction rejects a batch if it cannot be accepted safely. Repeated identical active inputs may reuse the same existing provider job rather than spending twice.
5. The existing at-most-one-dispatch worker calls Sarvam REST. Only successful, validated base64 PCM WAV bytes with the requested sample rate are accepted. Each completed result automatically imports to the real Audio Library, keeping its original bytes, normalized analysis copy and measured waveform. Partial batches expose completed clips and real errors.
6. The local worker assembles compatible original WAV segments in paragraph order. Incompatible channel/sample formats or configured size/duration limits produce explicit assembly failure, without discarding completed clips. No synthetic padding or new provider request is used. Local storage failures can be retried without paying again; provider uncertainty is never blindly replayed.
7. Play/download the full recording or individual parts; open the exact saved asset in existing Library, Anatomy, Comparison, Transcription and Newsroom controls. Newsroom attachment is not editorial approval. For full editorial verification, use approved source/script, attach matching narration, and record transcript and independent listener review.
8. Regenerate a chosen paragraph from an existing generation. Its exact retained settings are used; unaffected parts reuse their earlier job and audio. The previous generation remains unchanged.

The shared job ledger retains attempts, safe receipt metadata, model alias, provider outcome and usage; individual generation parts are associated with both that job and the actual library asset. On restart queued jobs and local materialization resume; unknown dispatch outcomes are not replayed. Audio assets referenced by generation evidence cannot be deleted.

## APIs

All are authenticated, owner/workspace-scoped, with existing same-origin write controls. Prefix `/api/v1/studio`.

| Method / path | Purpose |
| --- | --- |
| GET /models, /voices | Verified documented subset, server configuration aliases |
| POST /scripts | Create version 1 |
| GET /scripts, GET /scripts/{id}?version=N | List and read exact historical revision |
| PATCH /scripts/{id} | New revision with expected_version; identical save is idempotent |
| POST /plan | Offline exact segmentation and upper-bound usage count; no provider call |
| POST /generate | Atomic generation queue for selected or all paragraphs |
| POST /generate-batch | Two/three voice variants; entire request transaction |
| POST /regenerate-segment | New generation referencing unchanged prior parts |
| GET /generations, GET /generations/{id} | History with real jobs and asset IDs |
| POST /generations/{id}/retry-storage | Local-only retry of completed provider bytes |

## Two-voice live acceptance (public model verified; private preview pending)

Tests exercise the actual HTTP adapter through isolated mocked responses and media decoding. **They do not establish live Sarvam access or real voice quality.** Live credentials, free credits and no billing must be verified by the operator. No live requests or real-provider audio were used for the implementation tests. Subsequent direct QA through Shruti generated two distinct public-model WAVs with the same authored fictional script and verified original downloads. See [actual acceptance evidence](DIRECT_PROVIDER_ACCEPTANCE.md). Do not repeat these calls just to demonstrate the already-passed public path; private-preview entitlement and pricing remain unverified.

Stop the existing servers, pull the code, and make an online SQLite backup before schema v10 migration. In the repository root on Windows:

```powershell
git pull --ff-only
ffmpeg -version
ffprobe -version
.\.venv\Scripts\python.exe backend\backup.py private\shruti.sqlite3 private\shruti-before-v10.sqlite3
.\.venv\Scripts\python.exe backend\studio_live.py
```

The interactive launch reuses `SARVAM_API_KEY` and configured private identifiers from the repository-root ignored `.env` or server environment; missing values use hidden local prompts. It does not store them in source or browser, and limits the launch to two additional conservative lifetime reservations. Do not paste credentials or the private model/speaker identifiers into chat or GitHub. If a key was exposed, rotate it first. The operator must confirm the actual account's free credits and lack of billing liability before entering FREE; this is not a remote credit check. Only the explicitly selected existing local account can dispatch. Closing the launcher stops the private process.

Use a short permitted script in a language supported by both configured voices (or separate short scripts in the appropriate languages), choose the two configured aliases, review the plan for exactly two requests, then submit once. Record both completed job IDs, checksum, audio duration and actual playback/listening observations. Real provider receipts plus validated decoded bytes for two distinct voices are required before marking Task 03 complete. Do not fabricate results or use fixture recordings as evidence.

For normal offline operation use the standard launcher without live provider configuration. See [shared backend](SHARED_BACKEND.md) and [audio library](AUDIO_LIBRARY.md).
