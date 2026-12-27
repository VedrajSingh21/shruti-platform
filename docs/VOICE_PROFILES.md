# Task 12 · Voice reference profiles

**Actual acceptance update:** a private consented human reference profile was created and measured using actual recordings. A limited reference sample does not establish speaker identity, voice cloning or quality. Private recordings and person-specific measurements are not published. See [direct acceptance](DIRECT_PROVIDER_ACCEPTANCE.md).

Voice reference profiles measure actual authorized original recordings. They do not identify, impersonate or clone speakers. Profiles are private to the authenticated account and hold exact library asset/workspace/checksum/version references. A profile may contain up to 20 active recordings. The library stores every original; no production example audio is inserted.

## Workflow

1. Create a reference profile with speaker description, language and purpose.
2. Document explicit speaker consent and choose an original human-reference recording from the library, upload one, or record the microphone.
3. Listen to the actual recording, attach it, and optionally pin an original or human-corrected transcript revision of the same exact recording.
4. Analyze active references. Each analysis calls the local Task 09 acoustic measurement engine. The report aggregates per-recording distributions for rate, pitch, energy, loudness, pauses, duration and clipping. Candidate breath and pause regions use measured events; event truncation is reported. Unavailable rates and pitch remain null.
5. Select one to three consented recordings and another actual asset for Task 10 comparison. Measurements and listener judgments remain separate.
6. Save a production preset from server-advertised model capabilities. Open it in Studio and explicitly apply it. Supported settings are preferences, not a reconstructed voice. A closest supported output sample rate is suggested from the actual median native reference format; pace, pitch, loudness and voice are never inferred from a few recordings.

Profiles and references are owner-scoped; each asset is validated against exact owner, workspace and checksum. Modifications append immutable versions. Analyses and presets link to the specific source version; stale results cannot be reused as current. Revocation excludes references from future profile playback, analysis and comparison. Deletion archives private profile evidence. Original library assets have a separate lifecycle.

## API

- GET/POST /api/v1/profiles/reference: list/create reference profiles.
- GET /api/v1/profiles/reference/models: available speech-generation capability registry, server-safe aliases.
- GET/PATCH/DELETE /api/v1/profiles/{id}: current details, versioned metadata update, archive.
- POST /api/v1/profiles/{id}/references: attach authorized recording.
- POST /api/v1/profiles/{id}/references/{reference_id}/revoke: revoke consent.
- POST /api/v1/profiles/{id}/analyze: local measured profile summary.
- POST /api/v1/profiles/{id}/compare: persisted Task 10 report for active references and actual recording.
- POST /api/v1/profiles/{id}/presets: create capability-validated preference.
- GET /api/v1/profiles/{id}/presets/{preset_id}: reusable current-version Studio settings.
- GET /api/v1/profiles/{id}/versions/{version}: historical checksum and metadata (not playback permissions).

No provider calls or credits are required. Test fixtures exercise DSP only. They never enter the production library or represent human voice evidence. Candidate breaths are experimental; no biometric similarity, voice identity or naturalness score is fabricated. Limited recordings do not characterize every aspect of a voice.
