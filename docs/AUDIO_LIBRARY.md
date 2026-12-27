# Task 02 · Private Audio Library

The library is initially empty. There are no generated example recordings, sample sets or fabricated waveforms in production storage. Each stored item is an actual uploaded file, MediaRecorder capture, explicitly imported existing recording, validated provider output, or non-destructive derivative. Synthetic audio is used only inside disposable software tests.

## Setup

Install FFmpeg and FFprobe from the [official FFmpeg download page](https://ffmpeg.org/download.html) and make both executables available on the backend computer's PATH. On Windows use a compatible Windows build, add its bin directory to PATH, then check `ffmpeg -version` and `ffprobe -version` from a new PowerShell window. The backend returns a truthful unavailable status when either executable is missing. No paid service is required to upload, record, review, trim, compare or download audio.

The existing private SQLite database migrates additively to **schema v14**. Stop the application and make a fresh backup with `backend/backup.py` before first startup. The database contains original and analysis media bytes; protect it and backups with operating-system access controls. Shruti does not encrypt the SQLite database at rest.

| Environment setting | Default and bounds |
| --- | --- |
| SHRUTI_AUDIO_UPLOAD_MIB | 64 MiB per file (1–256 MiB) |
| SHRUTI_AUDIO_MAX_SECONDS | 1,200 seconds (1–3,600 seconds) |
| SHRUTI_AUDIO_STORAGE_MIB | 1,024 MiB total per owner (16–4,096 MiB) |
| SHRUTI_FFMPEG / SHRUTI_FFPROBE | Executable names or administrator-controlled paths |

Batch upload accepts up to ten files, up to 256 MiB of media per request (plus bounded multipart overhead). Four concurrent upload spools and two decoder slots prevent unbounded resource use. Direct requests and the same-origin Next.js proxy are supported; deployment proxies may impose their own lower upload limits.

## User workflow

1. Open **Library**. Select an existing workspace or save into the private Audio Library workspace. It is created only when explicitly saving or generating.
2. Confirm permission and private storage consent, declare recording origin if known, then drag-and-drop or choose files. Multiple valid files save independently; errors are reported individually. Duplicate identical bytes with the same source declaration/provenance in one workspace return the existing recording.
3. For microphone recording, grant browser access, record, stop, preview, cancel/retry or save. Raw MediaRecorder bytes are sent as an upload; no substituted clip. Device permission denial or encoding failure is surfaced.
4. Search names, descriptions and tags, filter by workspace/source/tag/collection, rename, edit descriptions/tags and create collections. Play the stored original if browser-compatible or the separately stored analysis copy. Download the exact original.
5. Trim a region as a new independent version. The original bytes and checksum remain immutable. A PCM derivative is created; if the original is multichannel/high-rate the edited derivative is bounded for compatibility.
6. Choose library audio in Voice Anatomy, Comparison, Stress Lab, Voice Profiles, Studio, Newsroom and Transcription. Analysis tools reuse a checksum-bound existing research sample, rather than requesting another upload. Long items can be trimmed to the existing 60-second acoustic limit or 30-second ASR limit.
7. Add private story/experiment links and view/detach metadata links. They do not create a human verdict or release approval. For a Newsroom narration, use its existing approved-script recording attachment and listening review; the exact pinned bytes are retained through corrections. Evidence-referenced audio, later versions and provider-generated job outputs cannot be deleted. Unreferenced items can be deleted explicitly.

### Generation and transcription

Studio submits real speech generation through Task 01 only when server configuration and per-request free-credit/permission confirmation allow it. A validated completed job yields actual audio; save/import it to the library from Studio or use **Find completed generated audio** after reload. The library's Transcription page/panel selects an owned recording and submits a real ASR job through the same gate. It displays the returned transcript only after the job completes with a validated output. Provider requests remain disabled by default; neither upload nor local decoding consumes credits. Live provider entitlement remains unverified unless a real successful request is recorded.

## Media implementation

- [FFprobe](https://www.ffmpeg.org/ffprobe.html) identifies container, codec, duration hints, audio stream channels, rate and bitrate; file extension and browser MIME are not trusted.
- [FFmpeg](https://ffmpeg.org/ffmpeg.html) decodes the selected stream only, strips metadata from the analysis derivative and writes 16 kHz mono PCM WAV. Video audio is extracted from compatible MP4/MOV/WebM containers; the original video file is preserved. Actual decoded frame counts determine duration; real minimum/maximum sample values form waveform bins.
- Input is spooled to generated temporary files, with strict per-file/request size caps. FFmpeg uses a fixed command array, local-only protocols, allowlisted media containers, bounded probing/streams, decoder concurrency, output duration and timeout. No playlist/URL fetching or user-controlled command options. Treat FFmpeg like any media decoder: keep it updated; file validation is not a comprehensive malware scanner.
- Incremental SQLite BLOB writes and reads in 256 KiB chunks preserve SHA-256 and original bytes, avoiding whole-file in-memory buffering for uploads, streamed playback and download. Original and analysis storage references are opaque SQLite IDs, not filesystem paths. Range requests support single, suffix and open-ended ranges with 206/416, correct If-Range validation and exact Content-Range; authorized HEAD and normal GET are supported. Integrity is checked before serving bytes.
- Existing research/audio and shared provider asset tables remain intact. The library explicitly imports owned legacy data and validated shared provider output. Its bridge stores only one immutable sample copy per library asset; cached research and provider reuse now verifies both original and analysis version metadata against their bytes, and the exact legacy sample/report digest before reuse. Corrupted inputs fail rather than producing a new narration, profile or comparison. Existing legacy review and release constraints still apply.

## Authenticated API

All paths are relative to `/api/v1/audio`. Existing signed-in session and same-origin write header are required.

| Method | Route | Purpose |
| --- | --- | --- |
| GET | /capabilities | Actual local decoder readiness and limits |
| POST | /upload | Multipart: workspace_id, rights_confirmed, declared_source, one file or repeated files |
| POST | /recordings | Actual microphone bytes, authorized workspace and declared origin |
| GET | / | Owner/workspace list with q, source_type, tag, collection, limit, offset |
| GET | /{id} | Metadata, original/analysis hashes, lineage, attached resources |
| GET/HEAD | /{id}/stream | Byte-range PCM playback; original=true serves original container inline |
| GET | /{id}/waveform | Real measured min/max bins |
| GET/HEAD | /{id}/download | Original byte-exact attachment |
| PATCH | /{id} | Display name, description, tags, collection |
| DELETE | /{id}?confirm=true | Explicit deletion of an unreferenced version |
| GET/POST | /collections | Workspace collection list/create |
| POST | /{id}/trim | start_ms, end_ms, confirm:true → independent version |
| POST | /{id}/attach, /{id}/detach | Story/experiment metadata link |
| GET | /links?kind=story&target_id=... | Owned linked recordings for an authorized target |
| POST | /{id}/inspect | Reuse/create bounded legacy analysis sample, optional dataset |
| POST | /{id}/shared | Reuse bounded workspace analysis asset for Task 01 ASR |
| POST | /import | workspace_id, source: legacy/provider, reference, rights_confirmed:true |

Validation: FFmpeg/FFprobe integration tests encode and decode all nine specified audio/container formats, check exact original bytes, measured waveform, MIME detection independent of filenames, upload limits, private isolation, ranges, versions, restart, microphone-shaped WebM input, shared/legacy bridge and editorial retention. Browser smoke covers actual MediaRecorder with a disposable test device, preview/cancel/save, real stored files, reload, range download and cross-tool selection; test devices and test PCM are never inserted into a user's library.

## Reliability hardening

Task 01 and 02 share the automatically migrated v9 ledger. The library exposes a paginated provider job/usage history, including unknown-outcome warnings and import of actual completed outputs after reload. All-failure batch uploads retain per-file failure information; a browser never substitutes a fake audio result. Version integrity is checked on bridge reuse and new attachments.

### Schema v13: refinement and evidence retention

The [Refinement Editor](AUDIO_REFINEMENT.md) produces actual derived files without altering original bytes. [Voice Anatomy](VOICE_ANATOMY.md), [Comparison Lab](VOICE_COMPARISON.md) and [speech verification](SPEECH_VERIFICATION.md) pin the exact asset version and retain their referenced evidence. Processed or AI-generated recordings require explicit origin disclosure before newsroom source import; processed narration requires disclosure on attachment and approval.
