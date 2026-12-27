# Direct provider acceptance — Dec 27, 2026

**Baseline:** PR #20 merged at `4ceb2b24456e423b7ebac0b636198f02d1a35590`. The existing Windows checkout was updated to this revision. After a verified SQLite backup, its existing database migrated from schema 5 to 16; integrity and foreign-key checks passed and the existing local account was preserved. Pinned requirements, Node, FFmpeg and FFprobe were verified. No credentials were printed, copied to GitHub or placed in a browser.

## Verified on Windows

- 161 backend tests passed (329.594 seconds), 13 frontend tests passed, lint, TypeScript and production build passed; OpenAPI drift and public-source boundary checks passed.
- Both loopback services served HTTP 200. The release preflight passed with no local blockers. Provider calls are disabled by default for the existing local account. A separate, private QA database held the live acceptance inputs and exact provider artifacts.
- The production health endpoint previously reported a static stale version; it now reports the current schema constant. The platform regression asserts this value.

## Direct calls (not the Indus Playground)

Each stage used the real Shruti service, durable provider job, and normal response validation with the operator's existing ignored server-side configuration. Requests were bounded and reviewed individually, with the organization usage checked after each. No new payment was made and no request was replayed. The earlier [external pilot](EXTERNAL_PROVIDER_PILOT.md) is separate evidence.

| Stage | Actual outcome |
|---|---|
| Voice Studio, public Bulbul v3 / Shubh | Completed; 73-character original fictional Hindi script, 16 kHz WAV, 4.864 s, SHA-256 checked, range stream and download succeeded. |
| Voice Studio, public Bulbul v3 / Aayan | Completed; identical source and sample rate, distinct actual media bytes, 4.864 s; range stream and download succeeded. |
| Transcription, Saaras v4 verbatim | Completed; actual first recording transcribed, two cues using provider timing; text, JSON, SRT, WebVTT downloads HTTP 200. |
| Translation, Sarvam Translate | Completed; actual English-to-Hindi fictional sentence, with 150 preserved in the draft. This is a direct shared adapter result, not approval of a newsroom edition. |
| Reasoning, Sarvam 105B | Completed; bounded non-thinking request, validated provider response and output download; provider logs show HTTP 200, 46 input and 38 output tokens. |

The two actual Studio recordings were measured with Voice Anatomy and Comparison Lab. Example descriptive acoustic measurements:

| Measure | Shubh | Aayan |
|---|---:|---:|
| Duration | 4.864 s | 4.864 s |
| Median pitch | 106.6 Hz | 135.8 Hz |
| Integrated loudness | -14.2 LUFS | -17.8 LUFS |
| Detected pause duration (includes boundary silence) | 360 ms | 544 ms |
| Experimental candidate breath regions | 1 | 5 |
| Clipped samples | 0 | 0 |

The speech-verification service reused the existing exact provider transcript without an additional API request. The contextual numeric claim *150* matched spoken Hindi words normalized to 150; the corresponding region was located at 3.218–3.901 seconds by actual provider timing. Whole-script comparison retained **transcription uncertainty**, because the digit rendering and punctuation differed. No TTS failure, naturalness defect, or human preference is inferred. A real gain-adjusted derivative was saved with the original checksum retained; it is a technical editing check, not a quality-improvement claim.

## Remaining acceptance boundary

- Document AI OCR was verified in the earlier authorized external Playground pilot with a real one-page fictional scanned PDF. Direct Document AI adapter/Newsroom OCR acceptance remains pending.
- The public model is not the private beta. The preview REST pricing and exact entitlement have not been verified; do not send a preview request or disclose restricted identifiers until verified.
- Direct Translate and 105B shared jobs passed. The complete multi-language newsroom orchestration, source/translation approvals, narration, verification and independently reviewed release have not yet been exercised end to end live.
- No independent human reviewer or consented reference recording was supplied. Do not claim naturalness superiority, human-confirmed speech errors, or editorial release approval.
- Public deployment, live hosted authentication, SMTP and external publishing remain outside the verified private single-node scope.

All media, provider response receipts, checksums, billing details and QA database remain private. The repository contains only the public-safe acceptance summary and reproducible code. See [live acceptance](LIVE_ACCEPTANCE.md) for bounded operator procedures.
