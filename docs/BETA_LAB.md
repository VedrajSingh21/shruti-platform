# Sarvam Beta Testing Lab

Shruti retains private, immutable test designs, actual durable provider jobs and audio, provider-original transcripts, contextual screening and independently attested human listening. It makes no claim about preview model performance or access. Private preview identifiers are represented only by configured aliases.

**Planning acceptance update:** the real Beta Lab created a private two-condition public-model draft with a bounded plan of two TTS and two ASR requests. It remained unapproved and unexecuted; a plan is not an audio or transcription result, and request counts are not credits. Private-preview entitlement and applicable rate remain unverified. Do not repeat generation or infer empirical model performance from this draft.

## Run the lab

Open **Beta Testing Lab** (/labs/beta). Choose a private workspace, a configured model, language, one to three supported voices and sample rate. Create an immutable suite:

* **Custom cases:** write a baseline and one distinct variant, expected claim and exact text spans. For multiple variants/claims in a case use JSON import. Category labels cover number formatting, script, code mixing, abbreviation, punctuation, context, currency, date, name, identifier, measurement, long-form and expressive-setting changes. A text variant cannot also change numeric delivery settings; an expressive-setting variant changes only one supported numeric setting. Semantic equivalence and independent text review are explicitly attested, not inferred automatically. Inapplicable variants require a reason and are never scheduled.
* **CSV:** one variant per row, same case key for multiple variants sharing the same baseline/expectation. Required columns: case_key,kind,expected,baseline,baseline_binding,variant,variant_binding,category,label. Optional: unit,date_order. CSV is for text variants; JSON additionally supports settings and controls.
* **JSON:** a case array, or object with a cases array. For example, this is a fictional input case only, not a result:

```json
[{"key":"count","expected":[{"key":"total","kind":"number","value":"10"}],
  "baseline":{"text":"The total is 10 today.","bindings":{"total":"10"}},
  "variants":[{"label":"Words","category":"number_format","text":"The total is ten today.","bindings":{"total":"ten"}}]}]
```

Optional expression contains pace, pitch, loudness (defaults 1, 0, 1). For dates, set date_order to dmy or mdy where appropriate. A variant may be marked applicable:false with a nonempty reason. Every applicable condition provides the exact binding for every typed expected claim. Numeric changes that can be normalized deterministically are rejected at suite creation.
* **Existing pilot:** import selected synthetic pilot cases, excluding held P06. Its original draft review status, checksum and legacy typed assertions are retained. Review the exact input text before enabling calls. Pilot controls do not become automatically validated data.

For evaluator controls, upload or record consented human speech in Audio Library, then attach the authorized asset in the same workspace with independently known spoken truth (correct or deliberately changed) and expected script. Known truth is a user attestation; it cannot be derived from ASR. ASR discrepancies against controls are reported separately from synthesis discrepancies.

## Execution and evidence

1. Plan a screening run: each applicable baseline/variant pair gets one independently generated recording per side for each voice. Exact conditions, input chunks, provider configuration pin and ASR mode are frozen in a checksummed manifest. Ineligible cases are not silently executed. For long speech, Studio splits into exact chunks; ASR uses actual sample-boundary segments.
2. Review the manifest, estimated maximum requests and local remaining request slots. Configurable parallel trial limit is 1–3; the underlying provider worker schedules jobs serially, so the limit is on active orchestration, not simultaneous HTTP threads. Request count = precomputed TTS parts + selected maximum ASR parts per trial. ASR uses one request per 30-second chunk; actual generated duration is unknown before synthesis. For longer recordings, explicitly choose a larger ASR bound. Audio longer than the approved bound remains saved; it is not automatically transcribed at extra cost.
3. The local provider reservation ceiling is **not a billing quote or provider credit balance**. Approval requires independent fluent review, same-meaning attestation, exact manifest checksum, exact maximum request count and verified free-credit/no-billing and permitted-processing attestations. Approving checks available local request slots, not prepaid reservation of future ASR requests. Other jobs may consume slots before dispatch; the shared global gate and each trial bound still prevent overspending the configured call limit. There is no automatic provider balance endpoint. Config change, disabled live gates or exhausted budget prevent new dispatch.
4. The durable worker advances approved runs through existing generation and transcription services. Duplicate active calls wait rather than count as independent trials; unknown outcomes cannot be replayed or counted as fresh. Job receipts and IDs are retained with each trial. Cancellation stops queued work, requests cancellation of in-flight jobs and preserves saved artifacts; dispatched calls can still consume usage. Failed/partial trials are identified explicitly. Uncertain results do not become passes or errors.
5. Original provider transcripts and exact source checksums are retained. Custom claims reuse the contextual normalization engine; pilot cases retain legacy role-based screens. Results are candidates, not synthesis-failure verdicts. Human listening records are append-only, checksum-bound and explicitly marked as independently assessed or not. The system does not certify a person's independence or fluent expertise.
6. On a finished screening run, select an eligible pair and plan five fresh confirmation repeats with the same model/speaker settings and suite. New approval required. Report eligible baseline–variant pairs both ways: baseline correct/variant incorrect, baseline incorrect/variant correct. Screened and independently listened counts are separate. The predeclared five-repeat rule is variant >=3 incorrect and baseline <=1 incorrect, with all five pairs independently listened and conclusive; otherwise confirmation is not evaluable. No significance claim. A corrected suite references the prior run checksum and exact pair, preserves expected information and starts a separately approved screening; custom pilot corrections should use an explicit typed-claim suite.
7. Export JSON or a bounded ZIP with actual retained original media and transcript JSON revisions (up to 100 MiB of original audio, 20 MiB report metadata), checksums and raw outcomes. No placeholder audio, fabricated transcript or missing file is substituted. Workspace authorization applies to every read and export. Data is private and not published automatically.

## Supervised first pilot (four calls maximum)

The private preview must use supervised mode. The same mode is enabled by default in the Beta Lab UI for public-model plans; explicit opt-out remains available for public-model general tests. The primary track requires the actual organizer-authorized preview model; a public-model pair does not establish that acceptance. As of the last verified dashboard, signed account catalogue and organizer guide review, REST entitlement and the applicable private-preview REST rate are **unverified**. The listed HTTP streaming price does not establish REST pricing; the production adapter supports REST JSON WAV, not streaming, so do not substitute a streaming or public-model request.

Only after entitlement, exact rate, balance, no-billing and independent fluent text review are verified, start a clean, backed-up private local session with:

```powershell
.\.venv\Scripts\python.exe backend\live_acceptance.py beta_screening --requests 4 --production
```

The launcher reads the ignored local configuration (or hidden inputs) and enables only speech generation/recognition, with four additional cumulative request slots. It rejects pending or unresolved provider dispatches; do not clear or replay a failed request merely to bypass this check. No live request occurs on launcher start. The operator must verify the conservative monetary/credit ceiling against the actual dashboard; the four request slots are not a monetary cap. Do not run other provider tools in this session.

1. In Beta Lab choose the server's public-safe configured model and one entitled Hindi voice. Create **one** brief independently reviewed sentence with one baseline and one meaning-preserving variant, exact quantity binding and identical settings. Choose supervised, concurrency one, max one ASR part per trial, no human recording controls for this initial pilot. Freeze the exact two TTS + two ASR manifest and approve it only after genuine text review, verified rights and credits.
2. Approval alone reserves no job. `next_supervised_step` displays the exact trial, operation, single request, and checksum. Check prior usage and price on Indus, then authorize that exact step. Wait for actual materialization. The durable worker reconciles but cannot enqueue the next supervised step automatically.
3. Reconcile actual organization usage and credit balance after the first TTS, then authorize only the matching ASR step. Continue one exact approval at a time for variant TTS and variant ASR. No additional step is enabled while a shared job is queued/running/cancelling. If any operation fails or has an uncertain outcome, stop; the run becomes partial and preserves known evidence. Do not retry blindly. Audio over one ASR chunk is retained; no extra ASR request is authorized.
4. Newly planned runs use verbatim word timestamps through the shared Saaras adapter. The exact settings are pinned and verified against persisted transcription configuration. Older segment-timing manifests cannot start new dispatch; previously stored completed evidence remains readable. Confirmation requires new screening under the current protocol.
5. Measure the actual pair locally and separately obtain independent listening in Comparison Lab. The Beta Lab semantic listening endpoint is presently owner-scoped and directly records an attestation, not authenticated independent reviewer identity. It does not satisfy a genuine independent semantic review by itself. No human verdict or confirmed beta finding may be claimed without real listening evidence. Never fabricate a defect.

## API

All routes under /api/v1/beta-lab require authenticated workspace ownership:

- GET /configuration, GET /suites, POST /suites, POST /suites/csv, POST /suites/pilot
- GET /suites/{id}, POST /suites/{id}/plan
- GET /runs/{id}, POST /runs/{id}/approve, POST /runs/{id}/advance (local reconciliation for supervised runs), POST /runs/{id}/step (requires exact current step and manifest checksums plus fresh attestations), POST /runs/{id}/cancel
- POST /runs/{id}/trials/{trial_id}/review, POST /runs/{id}/correction
- GET /runs/{id}/report, GET /runs/{id}/export

Tests use isolated temporary databases, artificial PCM and mocked HTTP solely to exercise actual code paths. No live provider requests were made. Genuine acceptance requires authorized provider access, verified free credits, approved inputs and independent listening evidence. Run python -m unittest discover -s tests -p test_beta_lab.py -v from backend.


## Acoustic analysis linked to actual paired generation

When both actual assembled recordings for a selected pair and repeat exist, choose **Measure acoustic pair locally**. The result pins both exact trial IDs, source/analysis checksums, original transcript revisions where available, and actual voice analysis/comparison evidence. A repeat with identical output bytes is reported as identical, not as an independent perceptual comparison. No provider call is made. Missing transcript data stays missing. The real Comparison Lab report offers separate private masked-order A/B listening invitations. Current Beta Lab exports retain the acoustic result with the paired semantic evidence; no automatic naturalness claim is generated.

- POST /runs/{id}/acoustic with exact pair_key and repeat
- GET /runs/{id}/acoustic

See [controlled naturalness study](NATURALNESS_STUDY.md).
