# Task 05 — Source import and editorial provenance

The Newsroom works with real user-authorized material. It does not fetch stories until an editor explicitly requests an authorized public article, and no sample story is inserted by production controls.

## Workflow

1. **Import story** → write/paste narrative or select source import. TXT/Markdown are strict UTF-8; DOCX uses bounded ZIP+XML local extraction; PDF uses local text extraction in an isolated subprocess. The original bytes, SHA-256, media kind, attribution, extraction status, available page/section text and warnings are stored privately. Uploads do not dispatch a provider.
2. For scanned/partially extracted PDFs, optionally queue one Document AI job with explicit data-processing rights and confirmed free-credit/no-billing attestation. This goes through shared persistent provider jobs and exact original PDF checksum; an incomplete/failed result cannot become a successful extraction. Review pages and collect the completed OCR draft explicitly. The backend and UI require the exact locally parsed page count (maximum 20 per OCR import); unknown page counts cannot dispatch. One reservation is not a page-cost estimate. Check actual per-page rates and free credits before approving.
3. Actual audio/video interview files use Audio Library. Upload or select the existing asset, verify its original/analysis integrity, and attach it with permission. To use interview words as the narrative source, first transcribe in the existing Saaras workspace and import its exact saved original or human-corrected transcript version. It must belong to that exact original audio. No synthetic sample or placeholder transcription is supplied.
4. Review extracted text, edit a draft if required, choose the original locale and up to four target language editions, and explicitly create a source revision. The original extraction is retained separately. A supporting source can be attached without replacing the story text. Current source version is distinct from latest approved version.
5. Review requests, editorial notes, comparison of source versions, and restoration as a **new unapproved** draft are persisted. Source changes use the existing correction ledger, which invalidates affected scripts/audio/release states. The lifecycle is derived from actual source approval, current editions and exact release manifests. Archived stories must be unarchived before edits; historical records remain readable. Release means private release package, not external publication.
6. Edition production and verification remain governed by the exact script and source revision checks. Source approval is an editor's fidelity attestation, not independent fact checking.

## Authorized article retrieval

Use a canonical public HTTP(S) URL without authentication, query, fragment, custom ports or literal IPs. The server rejects private/local/link-local/metadata and other unsafe addresses; all DNS results must be global public addresses, with connection pinned to a validated IP and TLS hostname verification. Each of up to three redirects is independently resolved and validated; HTTPS downgrades are rejected. No proxy, cookies, credentials, JavaScript, embedded subresources or bypass of access controls. Static HTML/text only, ≤2 MiB, identity encoding, bounded DNS/connect/read and wall-time, bounded concurrent fetches. Static extraction omits hidden markup, navigation, scripts and controls and rejects recognizable paywall/access-restriction markers. Sites requiring browser rendering, sign-in, subscriptions, unsupported encoding or reader interaction are not imported; editors should supply authorized text manually instead. Static parsing is deliberately conservative, not a guarantee of equivalence to a full article reader.

## Resource limits

Documents ≤8 MiB; max 100 imports/128 MiB original document storage per owner; up to ten immutable extraction revisions per import. DOCX rejects encrypted/active embedded documents, DTD/entity declarations, duplicate/unsafe ZIP names, expansion >24 MiB and >250 entries. PDF: max100 pages, restricted stream expansion (8 MiB), 12-second worker timeout; on Unix additionally CPU and address-space limits; Windows uses worker timeout and parser byte/page/stream bounds. Active/encrypted/malformed PDFs cannot be extracted; unknown/missing text remains unreadable or needs OCR, never silently approved. Original file downloads are opaque attachments, never rendered/executed by the backend. This is not a malware scanner.

Max reviewed narrative draft 16,000 characters and twenty segments of at most 2,500 characters, matching the existing story contracts. Longer imports keep the complete extracted text within the 160,000-character extraction bound; the editor chooses a reviewed excerpt instead of silent truncation. Original audio/video uses existing library limits and retained references.

## API (prefix /api/v1/newsroom)

- POST /imports/documents multipart (file, attribution, rights_confirmed)
- POST /imports/url (url, attribution, rights_confirmed)
- POST /imports/recordings (asset_id, attribution, rights_confirmed)
- GET /imports, /imports/{id}, /imports/{id}/download — private owner staging
- POST /imports/{id}/ocr, /imports/{id}/ocr/materialize — gated job and actual validated OCR output, no automatic redispatch
- POST /imports/{id}/transcript — exact owned original/corrected transcript version bound to same verified recording
- POST /imports/{id}/story — create a reviewed draft; source import and link are atomic
- GET/POST /stories/{id}/attachments; GET /stories/{id}/attachments/{doc}, /download — explicit story access, opaque document downloads; explicitly shared audio/video streams and original downloads are authorized by exact story+attachment, not general library access
- POST /stories/{id}/sources/import — replace narrative with exact reviewed text; new source revision, stale affected approvals
- GET /stories/{id}/source-diff?base=N&head=M; POST /stories/{id}/sources/restore
- GET /stories/{id}/lifecycle; POST /stories/{id}/review-request; POST /stories/{id}/archive
- GET/POST /stories/{id}/notes — immutable notes pinned to source version

New schema tables are additive to existing newsroom; schema version 12. Use private SQLite backups and normal existing authentication. API never returns API key, private model identifiers or credentials. No live provider request was made in development. Later direct QA imported one authored fictional scanned PDF and successfully processed 1/1 pages through Document AI. The extraction draft was reviewed before creating the story; not a real news source. See [direct acceptance](DIRECT_PROVIDER_ACCEPTANCE.md). Tests cover local formats, original-byte integrity, invalid/unreadable input, role isolation, revision restore, lifecycle/archive, real audio-library ingestion using isolated fixture PCM, SSRF rejection, accessible static HTML and Document AI contract with a mock transport. Live OCR/transcription/generation requires securely configured credentials, verified free credits and explicit user permission.

Schema v13 adds a disclosure guard for processed or AI-generated recordings. The editor must explicitly identify their origin at source import; collaborators see the recording's derivative/generated disclosure, and the actual original is retained in its lineage. Do not use modified or generated speech as original interview evidence.
