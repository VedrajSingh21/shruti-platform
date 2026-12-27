# Private, non-destructive audio refinement (Task 11)

**Actual acceptance update:** a real synthesized recording was transformed locally with a technical gain adjustment and the original retained checksum-verified. No selected breath defect or perceptual benefit was established; a private original-versus-derivative listening invitation remains unclaimed. See [direct acceptance](DIRECT_PROVIDER_ACCEPTANCE.md).

Open **Refinement Editor** from an Audio Library recording, a Voice Studio generated clip, or a selected Voice Anatomy region. The input remains an immutable reference. Preview writes temporary actual WAV bytes, then discards the server temporary files; save explicitly creates new library assets and an immutable operation record. The original file and original byte checksum never change.

The editor starts with no sample recordings. Select an authorized private library asset and use its measured waveform and actual playback. Select in milliseconds; a Voice Anatomy link can preselect a region. **Play selected region** and listen first before editing a quiet pause or candidate breath. A candidate breath is not a medically inferred breath, nor evidence that a voice is AI-generated. Breath width means elapsed time in milliseconds. Breath intensity means gain in decibels.

## Supported operations

| Operation | Input and actual effect |
|---|---|
| Trim | Retain selected interval only. |
| Split | Split at start marker into two real WAV derivative versions, preview either. |
| Join | Append a second recording from the same workspace; optional overlap crossfade. |
| Gain, fade in/out | Local sample scaling or envelope. Peak clipping from excessive gain is possible and can be inspected in Anatomy. |
| Loudness normalize | Whole-recording FFmpeg loudnorm, target -30 to -12 LUFS, true-peak target -1.5 dBTP. Targets are not guaranteed measured output; analyze the actual result. Silent input rejected. |
| Insert silence | Add measured duration at the start marker. |
| Shorten silence | Remove part of a user-confirmed quiet selection. A local RMS and peak threshold rejects regions likely containing significant signal; it is not a speech detector. |
| Extend pause | Add silence within a user-confirmed quiet selection. |
| Speed | Whole-file pitch-preserving FFmpeg atempo, 0.5x–2x. |
| Local time stretch | Preserve outside region; pitch-preserving atempo applied to selected samples. |
| Candidate breath width / gain | Listen-confirmed local stretch (0.5x–2x) or gain. No physiological interpretation. |
| Replace region | Select a distinct actual provider-generated library segment in same workspace; no provider request is made by editor. |

The server uses real FFmpeg decoding, NumPy sample transforms, SciPy half-Hann boundary blending, SoundFile PCM writing, and FFmpeg atempo/loudnorm where appropriate. Fade and crossfade settings are bounded. Preview immediately reports actual PCM RMS/peak dBFS and full-scale samples, not inferred loudness. Local time or gain edits use only selected frames with blending inside boundaries; joins overlap two streams. Time stretching is approximate and may introduce artifacts; inspect output duration and listen before accepting. Edits decode to 16-bit PCM at original sample rate up to 48 kHz and at most two channels; multichannel/high-rate recordings are explicitly downmixed/resampled for derivatives. Keep original byte-exact media. For resource safety, refinement sessions handle inputs/outputs up to **180 seconds** and configured upload, duration and storage limits. For longer recordings, trim a bounded excerpt with the existing Audio Library trim endpoint first.

## Version history and provenance

Each atomic commit captures owner/workspace, algorithm, operation, exact input and output asset IDs and checksums, selection in frames, parameters, actual frame count, measured output RMS/peak in dBFS and full-scale sample count, rate and channels and creation timestamp. The library output has `source_type=processed`, a version and parent within its original lineage, and a link to the operation. All input/output assets referenced by an edit are retained against deletion. Restoration (undo/redo) copies any earlier or later historical version's exact original AND analysis bytes to a new version in the same lineage. No history is erased; branches remain separately identified. No story/source/release attachments or approvals are copied automatically.

Edited interview material is a **processed derivative** and requires disclosure. Source evidence must continue to reference the original. Audio matching or acoustic measurements do not establish editorial fidelity. Open the resulting asset in Voice Anatomy to recalculate measurable waveform, acoustic metrics and candidate regions; compare before/after with Comparison Lab; run actual transcription/speech verification when authorized. Local edits make no provider requests and consume no Sarvam credits. A provider-generated replacement must already have been generated through the separately gated Studio workflow.

## API

Authenticated endpoints under `/api/v1/audio`:

- POST `/edit/preview` — actual unsaved WAV bytes. Headers contain checksum, actual duration, sample rate, and split-part count. Preview cannot make a provider call.
- POST `/edit` — atomically commit one or two output assets. Optional `preview_checksum` pins the chosen preview byte checksum; edited bytes must match it or the server rejects the commit. No source overwrites.
- GET `/{asset}/versions` — all lineage versions.
- GET `/{asset}/edit-history` — immutable operation metadata with checksum verification. Each download independently validates its actual retained bytes.
- GET `/{asset}/edit-history/export` — privately download JSON operation history.
- POST `/{asset}/restore` — select a distinct same-lineage version, copy exact bytes to a new output, and record the operation.

Every edit requires explicit rights and processed-derivative disclosure. Secondary assets must be owned by the same account/workspace. No arbitrary file paths, model URLs, shell commands or synthetic substitutes are accepted. Isolated tests use fixture-only actual PCM to establish sample transformations, duration, cross-workspace denial, invalid previews/rights, tamper detection, stereo preservation, exact restore and history. No live provider calls or credits were used.
