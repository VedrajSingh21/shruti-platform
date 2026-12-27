# Direct provider acceptance — Dec 27, 2026

**Current engineering revision:** PR #22 merged at `f9de76e0407d195b21c7a610ea3e5c30764f1e3f` (tested head `cf1f9b6810fc64d39d252d8ecd65807d24ae3ef5`, zero file differences). All four Windows and Ubuntu PR jobs passed: [platform](https://github.com/VedrajSingh21/shruti-platform/actions/runs/52125954071), [research agent](https://github.com/VedrajSingh21/shruti-platform/actions/runs/52125954017). The final Windows offline regression was 164/164 backend tests (189.852 s), with unchanged frontend and 13/13 frontend CI tests, lint, TypeScript, production build, OpenAPI drift and public-source boundary passing. Linux browser workflow CI passed. The private UI recordings showed the real saved evidence and blocked release state; they are silent walkthroughs, not footage of live dispatch or a recording of independent judgment.

**Historical Windows baseline:** PR #20 merged at `4ceb2b24456e423b7ebac0b636198f02d1a35590`. The existing Windows checkout was updated to this revision. After a verified SQLite backup, its existing database migrated from schema 5 to 16; integrity and foreign-key checks passed and the existing local account was preserved. Pinned requirements, Node, FFmpeg and FFprobe were verified. No credentials were printed, copied to GitHub or placed in a browser.

## Verified on Windows (earlier direct acceptance baseline)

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

## Later live newsroom and acoustic study acceptance

- The real one-page fictional scan was imported; local extraction correctly required OCR. The direct Document AI job completed with 1/1 pages succeeded, and its actual draft was reviewed against the authored text to create a versioned story.
- The direct newsroom 105B claim job returned evidence-linked candidates. Two candidates failed exact-source/value validation and were rejected; the supported numeric claim was retained and approved by the QA operator.
- A real source-bound English-to-Hindi edition preserved 150, and its approved translation produced an actual narration. One segment-timing ASR response failed strict validation and remained recorded failed, with no invented transcript and no blind retry. Its billing was reconciled before a distinct documented word-timing plan was reviewed and executed.
- The word-timing request completed. The contextual verifier identified the actual spoken Hindi number words for 150. The old literal-only newsroom screen was replaced by the same contextual normalization used by Speech Verification; the exact retained transcript was re-screened without another call. A separate bounded EOF-rounding regression retains original provider timestamp values and rejects larger errors; the precise cause of the earlier invalid response was not available.
- The fictional source was intentionally corrected from 150 to 175, marking the prior edition stale. A distinct live translation, narration and word-timed ASR on the corrected source completed. Contextual screening normalized the observed spoken Hindi words to 175. This is an editorial revision exercise, not evidence of a synthesis error.
- The Editorial Agent executed separately approved scoped local typed operations over the actual saved fictional story, generation/transcription jobs and edition report, retrieving the contextual 175 screen and a still-blocked release draft. It reused existing stored outputs without new provider calls. Native provider function calling is not claimed. Private editorial and original-versus-technical-edit listening invitations were created but remain unclaimed.
- Actual production PDF exports were verified with parsed evidence attachments, original media checksums and genuine stored report inputs.
- An authorized private human reference was ingested and measured alongside the two generated recordings; a private one-recording reference profile, versioned dataset and loudness-matched anonymous listening copies were created. Missing transcripts were reported honestly. The owner supplied a brief listening observation, not independent ratings. No perceptual improvement, speaker identity, breath defect, voice-cloning or universal naturalness claim is made. Human audio and private acoustic details are not published.
- The owner's separate listening observation recognized the changed quantities in both narration versions. It is not independent approval. The live release plan remained blocked precisely on independent listening approval for the latest exact recording and transcript. No approved production package was manufactured.

## Later retained-evidence checks

- Seventeen actual local resource exports were made from exact stored newsroom audio, transcript and source records: six audio outputs (original checksum and actual output codecs verified), six transcript outputs including SRT/WebVTT/PDF, and five source outputs including PDF. These are private resource exports, not an independently approved production ZIP.
- A separately budget-reviewed real Saaras request transcribed the AI-only technical gain derivative. Its provider-original transcript text matched the original recording exactly, with two genuine cues in each. The actual measured comparison and PDF evidence were retained. This is a useful spoken-information screen, not independent fluent listening, proof of naturalness improvement or authority to release the derivative.
- A two-condition public-model controlled-suite plan was created through the real Beta Lab with at most two TTS and two ASR requests. The plan was not approved or executed; no beta quality or paired screening result is inferred.

## Remaining acceptance boundary

- Private beta preview REST pricing and exact entitlement are not verified; the public model is not the private beta. Do not send a preview request or disclose restricted identifiers until verified.
- The end-to-end live newsroom path through source correction and contextual word-timed verification was exercised for one fictional English-to-Hindi story. A genuine independent listener and corresponding editorial release approval remain necessary. Wider language coverage and controlled preview experiments are not established.
- Acoustic analysis, profile, dataset and matched listening preparation have been exercised on a consented reference. Independent masked preference ratings, human-confirmed breath candidates and justified naturalness improvements remain pending. Absence of a reported defect must not be presented as a successful correction.
- Public deployment, live hosted authentication, SMTP and external publishing remain outside the verified private single-node scope.

All media, exact provider receipts, private acoustic evidence, billing details and QA databases remain private. See [live acceptance](LIVE_ACCEPTANCE.md) for bounded operator procedures.
