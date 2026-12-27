# Production exports and private editorial packages (Task 16)

**Actual acceptance update:** genuine stored provider-backed and private acoustic PDF reports were rendered and validated with embedded evidence/checksums. Later actual export checks returned 17 real resource outputs from exact retained newsroom records: six audio exports with validated codec/container and original checksum, six transcript exports including SRT/WebVTT/PDF, and five source exports including PDF. The live fictional newsroom release remains blocked pending independent approval; validated fixture ZIPs are not evidence of a genuine approved production package. See [direct acceptance](DIRECT_PROVIDER_ACCEPTANCE.md).

Open **Reports → Production exports** at `/reports/production`, or use the production package link from an owned story. Exported bytes are created locally; no live provider call or paid integration is required. This extends the earlier newsroom release manifest API and does not replace its historical endpoints or authorize publication.

## Private resource export

Select a real existing Audio Library asset (upload, generated, recorded, processed) or a completed language generation. Choose original bytes or actual WAV, MP3, FLAC, OGG/Vorbis or M4A/AAC encoding. Installed FFmpeg/FFprobe validate the original media and output codec/container; incompatible/unsupported encoders produce a failure, not an extension-only rename. For encoded output, a selected millisecond interval is bounded by the original duration. Source and transformed evidence are separate; editing/encoding does not overwrite the source.

Choose an actual saved Studio script, approved source version, transcript, comparison, verification or stored experiment. Supported formats are shown per resource. Transcript SRT/WebVTT requires valid real or manually reviewed timing; missing timing blocks subtitle export rather than inventing it. CSV uses key/value rows with spreadsheet formula escaping, Markdown embeds actual JSON evidence (not invented narrative), JSON preserves the stored version/reviews. PDF reports use the existing pinned pypdf package for actual paginated, selectable private evidence reports. The portable built-in font displays non-ASCII characters as reversible JSON Unicode escapes (no fabricated transliteration); exact multilingual UTF-8 evidence is embedded as evidence.json with a SHA-256 attachment and shown canonical payload checksum. Reports limit displayed evidence to 80 pages; if this cap is reached the report explicitly says so, with all data preserved in its embedded JSON. PDF attachment input is limited to 10 MiB, and the existing 12 MiB document output limit applies. Use the separate JSON export for the full exact native-script text. No external font downloads, browser renderer, or provider calls are required. The controlled [Beta Lab](BETA_LAB.md) report API separately exports actual recordings and trial results, including partial/failure evidence.

## Release

1. Choose an owned current story and explicit target languages from that story.
2. Check release readiness. The server checks latest exact approved source, script/edition revisions, retained audio digests, current transcript and required human editorial review. A full generated edition requires every current source segment in order, current generation, actual original provider transcript and matching listening decision. Linked unresolved or stale speech verification blocks release.
3. Read the manifest with its approval checksum; explicitly confirm the exact plan. The server rechecks it again before saving bytes. Changes invalidate the plan. Existing private newsroom segments may also be used when each exact current script, audio, screen and listening decision is approved.
4. Download the real ZIP. Every edition includes approved script, audio, transcript and actual verification/review data. Full generated editions include timed subtitle files only when valid timing exists. Per-segment approved Audio Library imports/legacy tracks are delivered in order and combined when compatible PCM settings allow. Incompatible tracks remain individually available; no empty placeholder audio is produced. The manifest records source and evidence versions, checksums, provider settings when actually available, reviewers, correction status and known limitations. Every included file is checksum-pinned.
5. Versions remain private. A later release of the same selected language set explicitly supersedes the previous package. Historical bytes remain available with stale/supersession status in the UI. The release history also creates PDF reports containing the exact retained manifest, package checksum, and current stale/supersession status. Already downloaded or externally published copies cannot be recalled or automatically deleted. Synthetic and processed narration disclosures accompany files.

This is editorial source fidelity and recorded human decisions, not independent verification of the real-world truth of the article. The service does not create approvals automatically or publish externally.

## API

- POST /api/v1/exports; GET /api/v1/exports and /exports/{id}; GET /exports/{id}/download
- POST /api/v1/newsroom/stories/{id}/production-release-plan (languages)
- POST /api/v1/newsroom/stories/{id}/production-releases (languages, approval_checksum, confirm=true)
- GET /api/v1/newsroom/stories/{id}/production-releases
- GET /api/v1/releases/{id}; GET /api/v1/releases/{id}/download

The explicit production paths avoid shadowing the legacy newsroom release API. An owner-only snapshot has verified file SHA-256 and immutable input manifest; byte integrity is checked on download. Unauthorized accounts cannot list/download artifacts even with an ID. Archive paths use validated locales and generated fixed filenames, not user-entered paths. All artifacts are SQLite-backed and survive restart/backup. Limit per artifact 64 MiB, total uncompressed ZIP 64 MiB, per account 200 artifacts and 256 MiB total; no automatic deletion. General documents/manifests limited to 12 MiB; release materialization uses a single bounded worker and temporary local files removed on completion. Preserve and protect SQLite and backups; packages include private media and evidence. These limits are local-first design, not public multi-tenant throughput guarantees.

## Verification

Integration tests use artificial PCM and isolated mocked provider transports only. They validate actual local FFmpeg conversion/region output, exact original bytes, approved selected-language release containing real encoded bytes and stored transcripts, approval denial and version supersession, immutable historical download, foreign-account denial, and tamper detection. No real Sarvam credits were used and no human research finding is established by fixture tests.
