# Private newsroom API (v12)

Prefix: `/api/v1/newsroom`. All story operations require the existing authenticated session; writes use same-origin request checks. Private SQLite persistence is additive from schema v5. Stop the app and back up the database before migration. No automatic provider calls, public publishing, independent truth verification or automatic external recall. Tasks 05–07 extend the same prefix with [source ingestion](NEWSROOM_INGESTION.md), [editorial intelligence](EDITORIAL_INTELLIGENCE.md) and [multilingual production](MULTILINGUAL_PRODUCTION.md). Live provider acceptance remains unverified and requires explicitly authorized credits.

| Route (relative to prefix) | Purpose |
|---|---|
| GET /capabilities | Explicit supported scope and provider status |
| POST /claim-candidates | Limited deterministic numeric suggestions only |
| GET, POST /stories | List accessible stories or create an authorized source draft |
| GET /stories/{id} | Current source, script heads, language states and release history |
| GET, POST /stories/{id}/sources | Source history or optimistic immutable source revision |
| GET /stories/{id}/sources/{version} | Exact historical version |
| POST /stories/{id}/sources/approve | Confirm current version and SHA-256 after reviewing all claims |
| GET, POST /stories/{id}/variants | Versioned script history or draft with exact claim bindings |
| GET /stories/{id}/variants/{variant} | Script, review and associated recordings |
| POST /stories/{id}/variants/{variant}/approve | Confirm exact translation and claim fidelity |
| POST /stories/{id}/variants/{variant}/generation-draft | Prepare a provider-independent exact local narration request |
| POST /stories/{id}/variants/{variant}/audio | Link an owned, rights-attested WAV to an approved script |
| GET /stories/{id}/assets/{asset} | Audio digest, anatomy and screen/review history |
| GET /stories/{id}/assets/{asset}/wav | Authorized playback and served-byte receipt (not proof of listening) |
| POST /stories/{id}/assets/{asset}/screen | Manual or imported ASR transcript screen |
| POST /stories/{id}/assets/{asset}/review | Recorded listener decision for exact audio, script and latest screen |
| GET /stories/{id}/corrections | Source impact ledger |
| GET /stories/{id}/corrections/{correction}/proposals | Deterministic exact numeric proposals, or abstention |
| POST /stories/{id}/corrections/{correction}/apply | Checksum-bound save of one proposed local draft |
| GET /stories/{id}/next-action | Deterministic editorial state suggestion |
| POST /stories/{id}/invites | Owner-only one-time editor or reviewer invite |
| POST /invites/claim | Redeem story invite |
| GET /stories/{id}/members | Owner-only membership and invitation list |
| POST /stories/{id}/members/{member}/revoke | Revoke access |
| POST /stories/{id}/invites/{invite}/revoke | Revoke unused invitation |
| GET /stories/{id}/audit | Paginated editorial event trail |
| GET /stories/{id}/release-plan | Integrity-verified readiness and exact manifest checksum |
| POST /stories/{id}/releases | Explicit checksum-bound private release |
| GET /stories/{id}/releases/{release}/export | Private JSON, stale/correction notice included |
| GET /stories/{id}/releases/{release}/audio/{locale} | Current compatible PCM WAV bundle; stale releases rejected |

## Exact workflow

Create a story with title, source_language, target_languages (1–4), rights_confirmed:true and segments with stable lowercase keys, text and typed claims (key, kind, canonical value, exact excerpt). Use canonical decimal values for currency/counts, and preserve dates, names and qualifications explicitly. Confirm the current source version/checksum. Create scripts with source_version, segment_key, language, expected_previous_version, text, bindings (each claim key mapped to an exact script excerpt), and optional delivery settings. Resolve numeric/literal blockers and approve exact script checksum. A draft generation request is not a provider result.

Upload PCM through /api/v1/anatomy/inspect (rights confirmation required), then attach sample_id, script_checksum, source_kind, rights_confirmed and allow_story_members. Accepted audio: 8–48 kHz mono/stereo PCM, up to 60s and 16 MiB. Screen the actual transcript with audio_digest and provenance. Listen using the authenticated WAV route; record review with exact script_checksum, audio_digest, latest screen_id, decision, confirmed_claim_keys, editorial_fidelity_confirmed, disclosure_confirmed and note. Review notes explain discrepancies and uncertainty. Separate listener and producer identities are recorded.

Correct a source using expected_version, title, all current segments, reason, rights_confirmed and optional invalidate_all. Only changed segments become stale unless headline/order/context requires broader invalidation. Approve the corrected source before draft regeneration or reuse. Numeric substitution proposals abstain on ambiguous or broader edits; every proposed script is still unapproved.

Check release-plan; if ready, review manifest and POST approval_checksum with confirm:true. Release retains exact provenance, audit and source version. Compatible WAV output is a private export, not public publication; old packages cannot be downloaded as current after a correction.

See FastAPI /docs for complete input schemas where enabled, and backend/tests/test_newsroom.py for fictional end-to-end examples. The original speech research APIs remain separate.
