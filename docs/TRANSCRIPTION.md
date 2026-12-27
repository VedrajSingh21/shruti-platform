# Task 04 · Transcription and subtitle engine

Transcription takes an existing real Audio Library recording or an actual upload/microphone recording, including audio extracted by the library from supported video files and completed Voice Studio recordings. Originals are preserved; the private analysis copy is used for transcription and synchronized playback. The library validates file bytes and rights, not just extensions.

## Provider capabilities and budget

Sarvam's documented Saaras v4 REST endpoint supports up to 30 seconds of audio, explicit language or `unknown` detection, transcribe, verbatim, codemix, translit, and speech-to-English translation modes. It supports segment and word timestamps, except word timestamps in translate mode. Diarization exists **only in the Batch API** and is separately priced. Sources verified December 26: [REST reference](https://docs.sarvam.ai/api-reference/speech-to-text/transcribe), [language codes](https://docs.sarvam.ai/api/api-guides-tutorials/speech-to-text/how-to/specify-language-codes), [word/segment timestamps](https://docs.sarvam.ai/api/api-guides-tutorials/speech-to-text/how-to/word-level-timestamps), [batch](https://docs.sarvam.ai/api/api-guides-tutorials/speech-to-text/batch-api), [speaker diarization](https://docs.sarvam.ai/api/api-guides-tutorials/speech-to-text/how-to/enable-speaker-diarization).

Default strategy:
- Short input: one synchronous REST request in the shared persistent worker.
- Long input: exact consecutive, non-overlapping chunks, each at most 30 seconds at 16 kHz mono PCM, up to 40 chunks/20 minutes. The source is never truncated, padded or resampled again; chunk offsets derive from actual PCM frame counts. Fixed cuts may split a spoken word; this is a known limitation and not equivalent to provider-native batch continuity. Provider times are local to each chunk; the engine offsets them by the source sample position and uses millisecond rounding for subtitle formats. The original returned second values remain in immutable provider output assets.
- Optional provider batch: bounded to the existing private shared asset limit (16 MiB PCM WAV, roughly 8 minutes at 16 kHz mono; never the provider's full two-hour limit by implication). Uses the documented create/upload/start/status/download flow. It supports one file and optional diarization/known speaker count. It is **off by default**. Configure `SHRUTI_ASR_BATCH_STORAGE_HOST` to the exact authorized Azure_V1 Blob hostname independently verified for your Sarvam account, and `SHRUTI_ASR_BATCH_FREE_CREDITS_CONFIRMED=1` only after verifying the particular feature is covered at no cost. Do not guess the host from the documentation's placeholders. Signed storage links are validated against the exact configured HTTPS host and expected filename; no redirects or Sarvam API credentials are sent to storage. Other storage backends are deliberately unsupported. The remote job reference and local reservation are durable; if interrupted or timed out following a possible dispatch it is uncertain and never blindly replayed.
- Both modes require the existing owner, server-only key, local enable switch, confirmed free credits/no billing, explicit content permission, and conservative lifetime reservation cap. A request slot is not a provider credit balance or monetary cap; batch orchestration also makes status/transfer HTTP requests and the provider may charge by duration or diarization. Never enable unless the real account is verified.

## Actual jobs and versions

1. Choose or ingest a recording, review the exact provider request plan and timing granularity, and confirm permission and the free-credit gate.
2. An atomic transaction stores the source/version checksums, chunk ranges, immutable shared audio and job IDs with idempotency keys. Restart-safe jobs keep actual success/failure, receipt metadata and uncertainty; no fabricated text, speaker, timing or confidence. A repeated active request cannot redispatch already successful earlier chunks. Known failed parts can be retried explicitly as a new request, reusing successful ones; uncertain dispatches remain blocked.
3. Completed provider outputs are retained in their immutable shared assets. Once all parts complete, a local-only worker validates provenance and builds a transcript. Partial failures retain real successful part text and the failed job codes. Storage/assembly retries never issue a new provider request.
4. Full transcript text is exactly the returned texts in source order. Word timings and segment/diarization entries use actual response data. Missing timestamps stay null; no invented segment/chunk extents or guessed speaker labels. Word-level subtitle cues are grouped from actual word boundaries; they need review. Provider detected-language probability is included only when returned, not presented as transcription confidence.
5. Edit full text, timed cue text, start/end milliseconds and optional explicitly manual speaker labels. Save a separate human-corrected or user-edited translation revision; previous versions and original provider words remain immutable. Saaras translate mode makes an English provider output, not an invented original-language transcript. Manual translated revisions are labeled user-entered, not model-generated.
6. Play the private analysis recording, seek a timed cue or actual word, highlight current timestamps, and search by transcript text. Validated cues export TXT (full text), JSON (revision & provenance), SRT or WebVTT. SRT/VTT require every cue to have positive, ordered nonoverlapping timings within source duration; manually repair missing/overlapping timings, never invent them automatically. Save an explicit subtitle-rendition revision with its rendered SHA-256. Direct GET export is read-only. No browser rendering of provider strings as HTML.

## API
Authenticated, same-origin writes, workspace/owner scoped. Prefix `/api/v1`.

| Route | Purpose |
| --- | --- |
| GET /transcription/capabilities | Actual document-backed feature flags and configured availability |
| POST /transcription/plan | Read-only exact source ranges and request count |
| POST /transcription/jobs | Atomic durable request |
| GET /transcription/jobs, /transcription/jobs/{id} | History, real child jobs, partial responses |
| POST /transcription/jobs/{id}/cancel | Cancel remaining shared jobs |
| POST /transcription/jobs/{id}/retry-failed | Explicit known-failure retry, retains successful parts |
| POST /transcription/jobs/{id}/retry-storage | Local-only assembly retry |
| GET /transcripts?q=... | Search current title/text |
| GET /transcripts/{id}?version=N | Immutable revision |
| PATCH /transcripts/{id} | Optimistically locked corrected or translated revision |
| POST /transcripts/{id}/renditions | Save separate SRT/VTT edition |
| GET /transcripts/{id}/export?format=srt&version=N | TXT/JSON/SRT/VTT from verified source/version |

## Migration and live acceptance

Schema v11 is additive. Stop the servers, pull the code, verify FFmpeg/FFprobe, back up existing SQLite and start normally. Actual provider requests stay disabled by default.

Windows, repository root:
```powershell
git pull --ff-only
ffmpeg -version
ffprobe -version
.\.venv\Scripts\python.exe backend\backup.py private\shruti.sqlite3 private\shruti-before-v11.sqlite3
.\.venv\Scripts\python.exe backend\transcription_live.py
```

For the first real validation, use a short recording you own and are permitted to send to Sarvam. The launcher reuses `SARVAM_API_KEY` from the repository-root ignored `.env` or server environment; if absent, a hidden local terminal prompt accepts it. It caps additional local reservations (default one). Confirm actual free credits and no billing liability first; don't paste API keys in GitHub, chat, or a browser. Open Transcription, select the recording, select word or segment timing, review the one-request plan, submit once, inspect actual response timestamps, play a cue, save a correction, and export a subtitle. If the response is untimed, manually align against the audio or report that provider limitation honestly. Only test batch diarization after its separate free-credit entitlement and trusted hostname are verified.

Software tests use isolated HTTP fixtures and decoded WAVs; they test actual chunk offset logic, response validation, failure recovery, exports, and storage. **They do not establish live Saaras access or genuine provider transcript accuracy.** No real key or account balance was available to that implementation session. Subsequent direct QA verified genuine Saaras output and TXT/JSON/SRT/WebVTT downloads, as well as successful word-timed transcripts in a live fictional newsroom revision. A rejected segment-timing result remained failed rather than being fabricated or blindly retried. See [direct acceptance](DIRECT_PROVIDER_ACCEPTANCE.md).
