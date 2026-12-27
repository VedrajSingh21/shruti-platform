# Shruti · Voice AI × Journalism Technology

**Listen deeper. Tell better stories.**

**Customer:** Regional and digital news organizations.  
**Product:** AI voice editorial production and verification infrastructure.  
**Vision:** Enable newsrooms to scale multilingual audio production while retaining editorial control over journalism.  
**Product promise (aspirational):** Every language. Every voice. The same facts.  
**Hackathon pitch:** Generate with Sarvam. Verify and publish with Shruti.

## Two connected product problems

**Preserve what is spoken.** In regional-language reporting, correct source
text can still become a changed spoken number, name, quote or qualification
after translation or synthesis. Shruti traces approved facts through a source,
script, recording, original provider transcript and a human release decision.
A transcription disagreement is a candidate, not proof of a synthesis error.

**Investigate and improve how it is spoken.** Unsuited pacing, phrase boundaries,
pauses, breath-like intervals, pitch or energy may affect editorial listening
comfort. Shruti measures actual user recordings, supports consented references,
local edits with original preservation, and private masked A/B listening with
a distinct reviewer. The presence or absence of a candidate waveform feature
does not establish unnaturalness. A preferred edit must preserve intended
spoken information; if no issue or improvement is found, report that result.
See [naturalness study](NATURALNESS_STUDY.md).

## Editorial workflow

1. Ingest authorized reporting, split into stable segments and define critical claims as exact source excerpts (names, locations, dates, numbers, currency, organizations, quotes and qualifications).
2. Confirm an immutable source revision; produce and explicitly approve a script for every language and segment.
3. Prepare a checksum-bound narration plan using documented, configured Sarvam capabilities; retain genuine returned provider bytes or attach an authorized original recording. The real provider adapters are integrated and contract-tested, but authenticated live acceptance remains unverified.
4. Screen actual transcriptions for literal discrepancies. Require a distinct authorized reviewer for a new release, record decisions, confirm synthetic disclosure and preserve audit evidence. The software does not infer truth, claim naturalness, or substitute ASR for hearing.
5. Correct sources, identify affected scripts and recordings; exact arithmetic substitutions can prepare reviewable local drafts, but uncertain rewrites require editors.
6. Verify every current edition and export an immutable private release manifest and compatible WAV bundles. External publication and recall are not automated.

## Acoustic workflow

1. Select the same authorized script read by a consented human reference and
   actual provider narration. Use the exact stored versions and checksums.
2. Inspect measured waveform, pitch, LUFS, energy, pauses and breath candidates.
   Annotate candidates against actual listening.
3. Compare objective distributions and listen to an identified region. Only
   make a non-destructive derivative when a concrete improvement is justified.
4. Conduct masked-order independent A/B listening, preserve ratings and
   uncertainty, and verify the processed speech preserves approved meaning.
5. Export the original, processed recording, measured evidence and genuine
   recorded review. No arbitrary human-likeness percentages.

## Hackathon demonstration

Use a clearly fictional Jaipur bulletin: 150 electric buses, ₹75 crore, 4 March 2027. Review English, Hindi and Marathi. A correction to 175 buses should invalidate linked editions while retaining untouched budget/date assets after source reapproval. No provider results or human verdict are fabricated. Test fixtures use artificial audio and are not speech evidence.

## Implementation and phases

- Schema v6: account-scoped stories, editor/reviewer roles, source/script/recording versions, checksums, review and correction history, deterministic next-action and private release.
- Existing newsroom UI retains its visual system and connects to the ledger; source, script and audio decisions survive reload.
- Current schema v16: typed Sarvam adapters, actual local DSP, acoustic pair reports, independent masked comparison, distinct reviewer release gates and private evidence exports. Verified provider entitlement, free-credit rates, live operations and real human listening remain acceptance prerequisites.
- Existing Voice Anatomy, Signal, Research Agent, controlled generation, Comparison, Stress Lab and Hub remain separate research resources. No generalized foundation LLM or universal accuracy claim.

See [newsroom API](NEWSROOM_API.md) and [research protocol](RESEARCH.md).

## Historical speech-debugger research context (earlier release snapshots)

# Shruti — the speech debugger for voice AI

**Listen deeper. Build better.**

## Problem and user

Developers shipping Indian-language voice systems need more than convincing samples or a global quality score. When an amount, date, name, identifier or delivery pattern sounds wrong, they need to determine whether the issue is in the written input, synthesis, transcription, acoustic signal or the evaluation itself. They also need a repeatable case for validating improvements rather than regenerating audio until one sample sounds acceptable.

Shruti is a local-first developer research and debugging workspace for speech AI engineers, model evaluators and researchers. It is not a new TTS engine, a generic waveform editor, a clinical breath detector, or a universal classifier of human versus synthetic speech.

## Differentiation hypothesis

Existing systems already offer pieces of this workflow. ElevenLabs offers prompt-controlled delivery and audio editing; Amazon Polly supports breath length and volume for its standard voices; iZotope RX detects and attenuates breaths; Audacity edits regions and gain envelopes. Soniox Compare and Artificial Analysis evaluate provider outputs and pronunciation; TTSProof offers failure-mode QA and equivalence-aware text checks. We do not claim that breath control, speech evaluation or regression testing are novel.

Our hypothesis is that a focused **Indian-language evidence-led debugging loop** can make a particular issue easier to reproduce, investigate, correct and report. This is a testable product hypothesis, not a claim that competitors have no comparable features. See the evidence sources below.

## End-to-end developer workflow

1. **Generate a controlled pair.** Use the original fictional pilot or a carefully reviewed single-variable input. Preserve exact scripts, expected typed values, model configuration fingerprint and settings. The agent can propose a draft without a provider request.
2. **Inspect actual audio.** Use Voice Anatomy to examine acoustic features and candidate breath/pause regions. Record the audio digest and review rights-confirmed regions; an acoustic estimate is not human evidence.
3. **Diagnose the issue.** Compare the typed input screen, actual TTS/ASR stage receipts, actual stored audio integrity, ASR screen and independent listener observations. Unresolved observations remain unresolved; automated transcript mismatch alone is not a synthesis failure.
4. **Reproduce.** Retain the exact controlled pair and textual delta. For an eligible baseline-pass/variant-failure result, use independently reviewed confirmation pairs with alternating order and the same settings fingerprint. An observed pair is not an automatically proven minimal counterexample.
5. **Refine.** Start by testing a semantically equivalent alternate wording under the recorded conditions. The passing member of a single pair is only a candidate workaround. A future localized breath/pause editor is justified only after genuine audio reveals an issue and comparative listening supports a correction; never alter the spoken words or overwrite original audio.
6. **Verify and report.** Compare outcomes with explicit denominators, independently recorded judgments and exact evidence hashes. Only valid comparable repeat pairs enter the confirmation threshold. Export a private diagnostic package; redact private identifiers and sensitive information before any publication.

## Workspace responsibilities

- **Voice Studio:** controlled draft and reviewed provider execution (when opted in and authorized).
- **Voice Anatomy:** waveform, pitch, energy, spectrogram, candidate regions and local calibration-model inference.
- **Speech Atlas / Hub:** owner-scoped datasets, immutable metadata snapshots, acoustic reference profiles, benchmark cases, projects and validation jobs.
- **Stress Lab / Comparison Lab:** typed invariant checks, actual acoustic comparisons, descriptive repeat analysis and independent ASR controls.
- **Experiments / Reports:** private evidence, diagnostic case classification, reproducible input and settings fingerprints, listener judgments, and a confirmation ledger.
- **Research Agent:** bounded evidence-driven action suggestions via existing CLI/API/screen. It is a deterministic local agent, not an LLM or automatic judge.

## What is implemented

The existing schema v5 backend stores account-scoped experiments, WAVs, project links, provider reservations, independent review attestations, confirmation links and private agent audit records. The debugger reads a consistent ledger snapshot, checks exact input and review checksums, verifies stored WAV bytes against recorded digests, separates recorded listener outcomes from eligible matched outcomes, validates repeat settings and order, and exports a SHA-256-pinned private diagnostic package. An existing Experiment Repository evidence detail/export includes the new diagnostic data without a frontend change.

The research agent includes lightweight metadata-only diagnostic labels. Full private case export verifies actual WAV integrity. A candidate workaround is constrained to the exact observed passing wording and conditions. No automatic provider calls, blind human verdicts, causal diagnosis, or public sharing are performed by the debugger.

## Hackathon proof and scope

A strong Beta Testers submission is one independently reviewed real Sarvam issue (or a documented negative result) carried through the evidence loop. Use verified free credits only. Verify actual TTS/STT access; collect consented independent listening; test repeatability and a candidate correction. Do not claim that Sarvam's latest TTS model has a breath defect without data. Do not publish private preview model names or guide URLs.

For a breath pilot, use the same fictional Hindi passages across human references and generated audio, match recording conditions as closely as practical, independently annotate audible inhale regions and phrase boundaries, then compare timing and relative intensity. Acoustic amplitude is not lung volume. If no repeatable defect is found, record that honestly; do not add an unnecessary breath editor. If a defect is found, design a localized non-destructive intervention and random-order blind listening comparison against an unedited control. Check spoken critical values separately. See [research protocol](RESEARCH.md).

## Evidence sources

- [ElevenLabs breathing controls](https://elevenlabs.io/docs/help-center/product/core-capabilities/text-to-speech/can-you-make-voices-produce-the-sound-of-breathing)
- [Amazon Polly breath tags](https://docs.aws.amazon.com/polly/latest/dg/breath-tag.html)
- [iZotope RX breath control](https://downloads.izotope.com/docs/rx6/18-breath-control/index.html)
- [Audacity trim/stretch](https://www.audacityteam.org/manual/clips/trim-and-stretch/)
- [Soniox Compare](https://soniox.com/blog/introducing-soniox-compare)
- [Artificial Analysis pronunciation-robustness methodology](https://artificialanalysis.ai/methodology/text-to-speech/pronunciation-robustness-overview)
- [TTSProof failure-mode QA](https://github.com/Mormolykos/ttsproof)
- [Human speech and breathing coordination](https://pmc.ncbi.nlm.nih.gov/articles/PMC6818725/)
- [Interspeech 2024 frame-wise breath detection](https://www.isca-archive.org/interspeech_2024/yang24c_interspeech.html)

Product documentation and research inform the scope, not a hands-on competitive benchmark or proof that the target model fails.
