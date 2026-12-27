# Task 10 — Voice Comparison Lab

Open **Comparison Lab**, select two to four distinct recordings from the private Audio Library, upload permitted files or record a microphone reference, or open a saved Voice Profile and select one of its actual recording references. The profile average itself is not audio. Existing versions and generated/edited recordings are ordinary library input assets; the original bytes are retained. The earlier research comparison view remains under the legacy comparison route.

- Choose a comparison mode and title; each input can pin an existing original or human-corrected transcript revision belonging to that exact recording. No automatic provider requests.
- **Compare and save measured report** computes or reuses Task 09's actual, versioned acoustic measurements. The immutable report pins original and analysis checksums, analysis ID/algorithm version, transcript ID/version/checksum, input provenance and pairwise measured deltas. Missing values remain missing. Different sample rates and stereo use the actual original metadata. Task 09 standard analysis provides pitch percentiles, RMS/peak, EBU R128 integrated loudness/true peak, measured spectral bands and energy quantiles, silence/pause and candidate breath summaries and clipping. Words/minute is available only for an exact stored transcript input.
- Ordinary playback uses the actual canonical mono analysis recording for browser compatibility, and the native original is downloadable. Each player has independent seek/play. Shared elapsed-time seek, play all, A/B switching, timeline zoom and loop controls assist comparisons. Simultaneous playback is browser-controlled elapsed-time synchronization, not sample-locked DSP alignment.
- Existing transcript versions are compared as actual text, with same-language lexical diff and conservative normalized literal/word-number entity candidates. Short exact neighboring context must uniquely identify both occurrences of a value before suggesting a difference, and unresolved context/value is marked uncertain. Leading-zero identifier forms stay strings; normalized numbers/dates/times/currencies/units reuse Task 08 logic. Arbitrary named entities and semantic changes require human evidence and verification. Different/unknown-language transcripts show separate literal inventories only. Word-to-word timing is offered only when the editor explicitly confirms same script, normalized full transcripts are equal, and actual complete monotonic provider word timings match both texts. No fabricated timing, resampling alignment, or one-to-one acoustic comparison of unrelated or multilingual content. Very long text diffs/alignment are deliberately bounded (1,200 tokens and 100 entity candidates per side).
- Optional **loudness-matched listening** separately measures each actual 16 kHz mono playback copy with EBU R128 and applies lower-only gain toward a common target (quietest or -23 LUFS, whichever is lower). Actual resulting LUFS is remeasured, and output is rejected if it does not converge within 1.5 LU. Silent, unmeasurable, excessively quiet or over-two-minute recordings do not create matched copies. These private audition files are separately labeled, range-streamed and checksum-verified; they never replace originals, do not constitute editorial release material, and do not alter measured original results.
- Save timestamped annotations and listening reviews for clarity, pronunciation, naturalness, comfort, editorial suitability and preference. Ratings are explicit user observations, not automatic scores, and the local owner explicitly confirms listening to each exact input. The signed-in reviewer is recorded; this is not a controlled independent blind experiment.
- Download a private JSON report with the exact measurements, pairwise transcript comparisons and append-only annotation/review history, or export an earlier observation revision (revision 0 is original measures). Processed audition availability reflects current private assets, separate from historical annotation/review revisions. No original audio is embedded in JSON.

## API

Prefix: `/api/v1/comparison`. Existing legacy POST /comparison remains unchanged.

| Route | Purpose |
| --- | --- |
| GET /comparison | List authenticated owner's persistent reports |
| GET /comparison/recordings/{asset}/transcripts | Owner-scoped exact recording transcript history choices |
| POST /comparison/run | 2–4 distinct audio assets, optional exact transcript pins, selected mode, explicit same-text indication; offline measured report |
| GET /comparison/{id}?revision=N | Report with exact source/analysis integrity and optionally historical observation revision |
| POST /comparison/{id}/annotations | Timestamped observation on a selected exact source recording |
| POST /comparison/{id}/review | Authenticated listener's ratings for every selected recording and explicit listening declaration |
| GET /comparison/{id}/export?revision=N | Private measured report and observation history JSON, with payload checksum |
| POST /comparison/{id}/loudness-match | Explicitly authorized local gain-only processed audition copies |
| GET/HEAD /comparison/{id}/audition/{preview} | Authorized checksummed actual PCM playback with byte range |
| GET/POST /comparison/profiles/{id}/inputs | Concrete saved profile recording references; resolve/import an actual selected recording with rights confirmation |

Source inputs cannot be deleted while retained as comparison evidence. Owners must have rights to each recording and transcript; no access to others' private inputs, previews or reports. Local database backups include the report and optional processed audio. All tests use isolated calibration PCM and mocked HTTP for fixture transcript creation, not production sample data or real provider acceptance. No provider requests or credits are consumed by the Comparison Lab.
