# Voice Anatomy (Task 09)

The production inspector starts with an authorized owned recording from the Audio Library, which may include recordings uploaded through the microphone/video/import paths. The original media bytes remain intact. Analysis is local-only: no Sarvam call, model billing, provider credential, sample tone or hardcoded graph is involved.

## Measured processing

- Original and 16 kHz mono PCM analysis checksum verification precede processing. Results are pinned to asset ID, exact original and analysis bytes, algorithm version `voice-anatomy-dsp-2` (historical v1 snapshots retained), optional exact transcript revision, and configuration. The result checksum is revalidated on access. Cached jobs reuse exact inputs and never invent successful results after an error.
- Native decoded channels are measured for sample peak and RMS (dBFS) plus near-full-scale sample count/fraction (threshold 32767/32768). This is a clipping **candidate**, not proof of audible clipping. For very long high-rate multi-channel recordings above a 250 million scalar budget, sample metrics explicitly use the canonical mono analysis representation instead of claiming native-channel precision.
- FFmpeg's `ebur128=peak=true` filter measures integrated loudness (LUFS), loudness range (LU) and oversampled true peak (dBTP) on the original decoded stream. A missing or gated-out value is null, not invented zero. Reference: [FFmpeg ebur128](https://ffmpeg.org/ffmpeg-filters.html#ebur128-1). Normalized waveforms and numeric spectral summaries are calculated from real decoded samples.
- NumPy/SciPy supply Hann-window FFT spectrum (32ms windows, single-sided dBFS amplitude), triangular mel-band power (40 bands), measured frequency centroid and power ratios, RMS blocks, and normalized autocorrelation F0 from 50 ms windows. Pitch only uses 60–500 Hz with a conservative periodicity threshold, prominence and amplitude gate. Unvoiced/missing observations are null; no interpolation. A periodic musical signal may yield a frequency: the pitch detector is not a speech detector.
- Energy and events use actual 20 ms blocks, with an adaptive silence threshold bounded at −55 dBFS. Silence ≥120ms contributes to pause summaries. Detected-speech means a voiced-periodicity candidate; unvoiced speech can fall into uncertain non-speech. Breath candidates are short noise-like uncertain regions, using energy and zero-crossings; this is experimental, not a validated breath classifier or AI detector. Each event has exact measured interval, duration, RMS and a spectral centroid from a bounded first-second window. Human breath confirmations/rejections are separate annotations and retained history, never changes to calculated candidates.
- V2 additionally measures full-event-list pause and candidate-breath duration percentiles and population SD, candidate RMS and onset-spacing percentiles/SD, pause fraction, candidate regions per minute, pitch SD and voiced-pitch fraction before truncating event displays. A single region has no dispersion estimate; zero candidates have null distributions. These are descriptive features, not naturalness scores or causal indicators.
- If an exact original or human-corrected Saaras transcript revision belongs to the same audio, speech rate is measured as lexical whitespace-token count over the whole recording duration, not an articulatory or phoneme rate. Without transcript it is unavailable. Indic orthographic tokens may differ from words; multilingual comparison must acknowledge that limitation.
- Analysis keeps a bounded plot of up to 2,400 waveform bins and pitch/energy observations and up to 700 spectral columns; long timelines use evenly spaced sampled windows, not fabricated interpolation. Waveform zoom requests recompute exact min/max bins for the selected time window. Short unmeasured intervals in pitch/event view stay uncertain. The event plot retains up to 5,000 largest measured intervals; full pause and candidate statistics remain computed before truncation. Two concurrent analysis workers maximum, bounded FFT batches, bounded FFmpeg processes, 120 historical analyses per owner. Native processing has a timeout. Local jobs remain `running` if interrupted and can be explicitly retried after ten minutes.

## Workspace

Open **Voice Anatomy**, choose or upload an actual asset, then analyze. Optionally select an actual pinned transcript revision. Inspect the waveform, spectrogram, mel bands, pitch (missing intervals omitted), RMS and measured summaries. Zoom and choose timestamped regions, listen to the exact selected canonical recording interval, download a derived 16 kHz mono region WAV (maximum 120 seconds), or send the interval to Audio Refinement. Save manual note and breath candidate decisions separately; saved analysis evidence and exact original checksum remain unchanged. Save an analysis as a private experiment linked to the measurements. The private raw recording is never automatically shared or released.

## Routes

Prefix `/api/v1/anatomy`, authenticated; existing legacy inspector remains separate.

- POST `/analyze`: asset ID, optional transcript ID and exact version. Synchronous bounded processing recorded durably, returning completed evidence or truthful error.
- GET `/analyses`: owner-filtered persistent job/status history.
- GET `/analyses/{id}`: full measured evidence, metadata and annotations.
- GET `/analyses/{id}/waveform?start_ms=…&end_ms=…`: exact bounded zoom min/max bins (omit bounds for cached global waveform).
- GET `/analyses/{id}/spectrogram`, `/pitch`, `/events`: stored measurements.
- POST `/analyses/{id}/annotations`: exact interval, note and optional human breath decision on candidate ID.
- GET `/analyses/{id}/region?start_ms=…&end_ms=…`: derived region WAV.
- POST `/analyses/{id}/experiment`: create an owner-private experiment snapshot.

Tests use offline isolated generated calibration waveforms (distinct known pitch, silence, stereo clipping, noise and >60-second audio), verify stored metadata/byte integrity and role isolation, compare measured differences and preserve annotations. The fixture audio is never in production. A natural-speech breath corpus and independent listener validation remain necessary before claiming reliable breath classification.
