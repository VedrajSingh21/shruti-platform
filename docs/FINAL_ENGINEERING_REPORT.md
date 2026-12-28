# Shruti — final engineering report

**Release scope:** private, single-node, loopback deployment for the Sarvam
Year-End Hackathon. The editorial production and verification architecture is
implemented across the 17 task specifications. Implementation and automated
acceptance are distinct from genuine live-provider and human-reviewed acceptance.
This is **not** a public production-readiness certification.

Product promise: Every language. Every voice. The same facts. This is an
editorial goal, not a demonstrated universal accuracy claim.

**Dec 27 update:** [External provider pilot](EXTERNAL_PROVIDER_PILOT.md) records a later, limited real public-model test. Schema v16 also added genuine private PDF reports and independent edition reviewer controls; see the [final acceptance matrix](FINAL_ACCEPTANCE_MATRIX.md). The following report preserves the previous baseline, not the latest live-acceptance state.

**Later Dec 27 direct validation:** [Direct provider acceptance on Windows](DIRECT_PROVIDER_ACCEPTANCE.md) records real Studio generation for two voices, Saaras transcription and subtitle downloads, shared Translate and 105B jobs, actual acoustic comparison and verification. The subsequent PR #22 adds direct Document AI OCR, real newsroom 105B claims, English-to-Hindi source correction 150→175, actual word-timed narration screening, private acoustic study and real PDF exports. PR #22 merged at `f9de76e0407d195b21c7a610ea3e5c30764f1e3f`, exact tested head `cf1f9b6810fc64d39d252d8ecd65807d24ae3ef5` with zero file differences. All four Windows/Ubuntu PR checks passed ([platform](https://github.com/VedrajSingh21/shruti-platform/actions/runs/52125954071), [research](https://github.com/VedrajSingh21/shruti-platform/actions/runs/52125954017)); 164 backend and 13 frontend tests passed, with schema v16, 29 routes, 76 curated operations, six browser workflow suites, lint, type checking, build, drift and public-tree gates. See [current 65-workflow register](FINAL_ACCEPTANCE_MATRIX.md#b-mandatory-65-workflow-acceptance-register). The Editorial Agent also executed five separately approved local typed operations against genuine saved newsroom outputs, including a report and blocked release draft, without fresh provider calls. Private editorial and original-versus-technical-edit listening invitations were prepared but remain unclaimed. Private-preview access and independent reviewer evidence remain blocked.

**Further acceptance supplement:** [PR #23](https://github.com/VedrajSingh21/shruti-platform/pull/23) merged the updated documentation and acceptance register at `d87af290dc67ba49c775f7c1ec6cee83cd37d00d` with both platform CI jobs passing. Later actual local exports validated 17 stored newsroom outputs, and an authorized Saaras request on the AI-only technical gain derivative matched the original transcript text. Independent listening and production ZIP approval remain blocked. A real 41-check route smoke (29 desktop, 12 mobile) returned HTTP 200 throughout with no API/page errors, but identified two populated mobile overflow defects. The [mobile fix PR #25](https://github.com/VedrajSingh21/shruti-platform/pull/25) passed isolated local build/retest at 390px with zero overflow in both routes; [both platform CI jobs](https://github.com/VedrajSingh21/shruti-platform/actions/runs/52130661513) passed, including the Linux browser regression, and the PR merged at `27f6d26711cd4774e3a341e39175623781fb05e5`. [PR #24](https://github.com/VedrajSingh21/shruti-platform/pull/24) separately aligns editorial-agent word-timing approval and dispatch, with targeted agent tests and 164/164 offline backend tests passing locally; [platform](https://github.com/VedrajSingh21/shruti-platform/actions/runs/52129102861) and [research](https://github.com/VedrajSingh21/shruti-platform/actions/runs/52129102856) CI passed all four OS jobs; it merged at `029aa5a7144de2c281da9acec90b3c3b1124d199`. [PR #26](https://github.com/VedrajSingh21/shruti-platform/pull/26) recorded the supplemental evidence and merged at `c7990f34422e95957ad26be0192a96a63ca9a58f` after both [platform checks](https://github.com/VedrajSingh21/shruti-platform/actions/runs/52130265931) passed. Combined-main workflow [52132621165](https://github.com/VedrajSingh21/shruti-platform/actions/runs/52132621165) subsequently passed both Windows and Ubuntu platform checks, including Linux browser workflows. None of these engineering or documentation merges implies a new live provider acceptance result. A public-model pair plan was created but not executed. Private-preview eligibility/rates remain unverified.

**Dec 28 demo closeout:** PRs #27–30 are merged. The exact demo-tag commit `8bb0c3eeae3b5df9b577dc049c7741faa998b427` passed [platform CI](https://github.com/VedrajSingh21/shruti-platform/actions/runs/52136302401) and [research CI](https://github.com/VedrajSingh21/shruti-platform/actions/runs/52136302385) (all four Windows/Ubuntu jobs; 168 backend tests, 13 frontend tests, seven Linux browser workflow suites). PR #28 adds the scoped independent newsroom reviewer entry (fixture-only review validation); PR #29 verified 84 browser navigations across six widths with zero horizontal overflow and added eleven real screenshots; PR #30 pins word-timed recognition and supervises individual beta requests, with no new live calls. The [public demo-only pre-release](https://github.com/VedrajSingh21/shruti-platform/releases/tag/v0.1.0-hackathon-demo) includes the 120-second actual stored-result replay with real fictional generated speech and a verified MP4 checksum, not a public deployed app or a human-reviewed release. Independent human judgments and private-preview REST eligibility/rate remain unresolved. The current 65-workflow evidence register remains unchanged pending real acceptance.

## 1. Historical implemented features and validation boundary

This table records the earlier Task 17 implementation audit. Current actual evidence is captured below and in the updated acceptance register.

| Task | Delivered engineering scope | Acceptance boundary |
|---|---|---|
| 01 | Shared configuration, capability registry, scoped assets, durable job and usage ledger, provider adapters | Offline persistence, errors, idempotency, limits and mocked provider contracts exercised |
| 02 | Real audio library, validated FFmpeg ingestion, recording, streaming, metadata, versioning | Actual local byte processing; operator's real recording rehearsal still needed |
| 03 | Versioned scripts, segmentation, supported speakers, generation and assembly | Mocked provider contract; actual distinct voices not yet validated |
| 04 | Transcription job lifecycle, provider originals, corrected versions, subtitle exports | Mocked provider contract; genuine Saaras speech acceptance pending |
| 05 | Newsroom story imports, document provenance, source versions, review and lifecycle | Local parsers and user-authored project TXT tested; live document AI and an original newsroom document pending |
| 06 | Evidence-linked deterministic claims and structured editorial intelligence | Deterministic extraction and mocked reasoning; actual 105B and editorial judgment pending |
| 07 | Source-pinned translation, language editions and narration workflow | Integrated mocked provider execution; actual regional translation, speech and fluent review pending |
| 08 | Context-sensitive verification, evidence, reviewer decisions and corrections | Local normalization and stored evidence contracts tested; genuine speech and independent listening pending |
| 09 | Actual DSP waveform, pitch, spectrogram, energy, loudness and candidate events | Local media computation tested; breath detection experimental and not evidence of AI origin |
| 10 | Real recording comparison, audition and subjective review | Local measured fixture differences tested; subjective quality not established |
| 11 | Non-destructive edits, previews, retained versions and provenance | Actual local media bytes and history tested |
| 12 | Consented voice reference collections, measurements and presets | Local measurement and authorization tested; no voice cloning claim |
| 13 | Private searchable Speech Atlas, validation, dataset snapshots and exports | Local database/file checks tested; no public dataset publishing |
| 14 | Custom paired beta suites, manifests, bounded execution, repeats, reviews and evidence packages | Mocked HTTP and actual local artifact checks; true beta performance pending |
| 15 | Scoped persistent editorial agent, typed tool proposals, approvals and job links | Real local tool execution and mocked provider integration; native function calling not asserted |
| 16 | Actual exports, checksum-bound release plans, immutable private packages | Local artifact and release gates tested; real provider-backed newsroom release pending |
| 17 | Developer API Playground, contract generation, frontend truthfulness audit, workflow integration, deployment preflight, quality checks | Offline engineering audit and release-candidate checks; real-provider acceptance remains open |

See [workflow validation](WORKFLOW_VALIDATION.md) for all fifteen requested
real workflow cases, their distinct automated coverage, and the live acceptance
runbook. See [frontend audit](FRONTEND_AUDIT.md) for route dispositions and
[Developer API](DEVELOPER_API.md) for supported execution contracts.

## 2. Current partially completed / live integration status

- **Sarvam TTS (Bulbul), ASR (Saaras), Translate, Document AI and 105B:** all five public service paths validated through actual Shruti requests. Two public-model voices generated real WAVs; Saaras returned genuine transcripts and subtitles; a fictional scan completed OCR; reasoning candidates were checked against exact source; translations/narrations followed a live 150-to-175 source revision. One rejected segment-timing response remains recorded, and a distinct word-timing request subsequently succeeded. No private-preview request is verified; entitlement and applicable REST pricing remain prerequisites.
- **Credit budget:** offline engineering tests did not use credits. Actual direct calls were individually reviewed and reconciled privately, within the authorized ceiling with no payment. Reuse stored artifacts; verify actual credits, rates and zero billing liability before any additional dispatch. A local request cap is not a credit balance.
- **Research:** actual generated recordings and a consented reference were measured privately; a technical non-destructive gain edit and retained original were verified. No human-confirmed breath defect, independent preference, model ranking, naturalness improvement, nor universal speech-accuracy claim follows from signal measurements or screening.
- **Editorial release:** private package gates and actual PDF reports are implemented and locally verified. The live fictional story completed contextual numerical screening after correction but release remained blocked pending independent review of exact audio and transcript. External CMS publishing is not verified. Do not publish private recordings, reports, or unreviewed news.
- **Production:** live OAuth/SMTP, public multi-user infrastructure, public
  security/load testing, distributed queue and encrypted managed storage are
  not verified or part of the local release scope. SQLite contains private
  media and metadata and is not encrypted by Shruti.

## 3. Historical Task 17 engineering evidence

This earlier baseline is retained for traceability. See the current PR #22 test summary above for latest counts.

- Backend: **146/146** tests passed (155.344 seconds in the local engineering environment).
- Frontend: **9/9** unit tests passed (including schema-driven requests, consent, actual artifact links and route integrity).
- Frontend lint, TypeScript, production build: all passed on the final combined source tree.
- Dependency consistency: Python `pip check` passed; installed Node dependencies resolved.
- Offline operator preflight: local prerequisites met, FFmpeg/FFprobe available,
  private POSIX database mode, schema v15 integrity ready; provider key absent.
- OpenAPI curated contracts: drift check passed; **44 allowlisted operations**.
- Route smoke: **29/29** pages rendered; all static internal page links resolve,
  no failed same-origin API requests, nine mobile entry points checked.
- Workspace smoke: actual test PCM upload, byte-range streaming and download,
  microphone test-device recording, decoded Anatomy, authored TXT import,
  numeric claim review, correction proposal/stale release blocking, persistent
  project job, approved local research draft, private evidence export and sign-in/scope.
- Production tools smoke: custom manifest with live dispatch blocked, approved
  scoped agent search, byte-identical private audio export and reload,
  unapproved release blocked, mobile layouts.
- Playground smoke: actual HTTP 200/201/404, multipart upload, returned asset
  link, byte-identical download, generated authenticated Python and Bash cURL
  commands executed against the local API, provider approval gate, mobile layout.
- CI: Windows/Ubuntu workflow results are recorded on the final pull request;
  the local results above do not pre-assert CI success. The initial CI drift check exposed unpinned FastAPI/Pydantic versions (CI resolved newer versions than the local schema generator); release-tested dependencies are now pinned and the schema check remains strict. The following Linux run passed schema drift and the 29-route browser suite, then encountered a false port-busy detection from TCP TIME_WAIT before the next disposable suite. The harness now distinguishes active listeners from closed reusable ports, without weakening isolation. Windows/Ubuntu jobs are allowed to finish independently.

All checks use isolated databases or read-only local readiness and no external provider requests. A separate
disposable import of user-provided project positioning text returned HTTP 201
and preserved the exact bytes and checksum. This was not an original uploaded
news article. No actual speech-quality claim follows from software tests.

## 4. Deployment instructions (Windows PowerShell)

From the repository clone, stop any existing Shruti processes. Preserve local
edits; do not overwrite a diverged branch or a private database.

```powershell
git status
git pull --ff-only
ffmpeg -version
ffprobe -version
npm --prefix frontend ci --legacy-peer-deps
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
# If the existing database needs migration, back it up to a new private file.
# .\.venv\Scripts\python.exe backend\backup.py private\shruti.sqlite3 private\shruti-before-v16.sqlite3
npm --prefix frontend run build
.\.venv\Scripts\python.exe backend\preflight.py --production
.\.venv\Scripts\python.exe backend\launch.py --local-account --production
```

Visit http://localhost:3000 and create/sign in to the operator's private local
account. Local preflight must finish without blockers; it does not verify that
the provider is reachable or that real credits remain. Check
`/api/v1/health` and `/api/v1/ready`; the latter returns 503 for missing
media executables. The launcher uses a single API process and one shared job
worker, no exposed public listener. Restrict filesystem access, especially on
Windows where directory ACL verification is manual. Use the ignored root
`.env` only; copy variable names from [backend/.env.example](../backend/.env.example),
never actual values into Git, API Playground, frontend, screenshots or logs.

**Backup/restore:** Follow the verified backup and restore process in
[backend operator guidance](../backend/README.md#operator-checklist-and-recovery).
Keep new backups encrypted and access controlled; do not overwrite the only
copy. Stop all processes before restoring into a new database file and
reconcile provider receipts/reservations before enabling additional requests.

**Operational checks:** dependency consistency, supported Node/Python,
FFmpeg/FFprobe, private file modes, writable database storage, schema version,
bounded uploads and decoder concurrency, exact Origin and request header for
mutations (no wildcard CORS), trusted host, authenticated owner-scope checks,
no-store headers, structured error/request IDs, and provider request cap.
These protect a local deployment; they are not a full public security audit.

## 5. Repository traceability

Baseline: PR #16 merged at `56a10ef40496ef681a7d8118b155259ff7e92916`.
Task 17 is delivered as separate reviewable engineering commits:

- [Private database startup and preflight](https://github.com/VedrajSingh21/shruti-platform/commit/443da821bdceee2fea0d3e2659272629488b3244)
- [Integrated editorial workflows and recovery](https://github.com/VedrajSingh21/shruti-platform/commit/1c8deb2a3cb4adeac8f36df034bf6530c4973b68)
- [Developer Playground and contracts](https://github.com/VedrajSingh21/shruti-platform/commit/e343a4c304e4b23350223a6447ce3090402de25d)
- [Remove simulated surfaces and unsupported controls](https://github.com/VedrajSingh21/shruti-platform/commit/ac5ffe52edab507bfbe9137264005186dc2a5d37)
- [Workspace navigation and evidence status](https://github.com/VedrajSingh21/shruti-platform/commit/1b1563ee05d14f59769e1a718932ca937d56715f)

The final Task 17 pull request records the complete commit list, including this
engineering report, and Windows/Ubuntu CI check receipts.

## 6. Hackathon submission readiness

Use the [submission checklist](HACKATHON_SUBMISSION_CHECKLIST.md) for organizer instructions, the current blocked prerequisites and public-safe evidence packaging.

The engineering deliverable is designed for an honest private working-product
demonstration. The private real-provider demo now demonstrates a fictional regional newsroom source import, claim review, translation, narration, transcription, contextual verification and source-correction invalidation. The latest corrected edition remains blocked at independent editorial review. The final independent masked listening and private-preview experiment also remain incomplete. The two saved-result UI walkthroughs and real audio/report artifacts are retained privately; no approved production package was fabricated.
Use the [budget-controlled acceptance plan](WORKFLOW_VALIDATION.md).
If any live step remains unverified, label it pending in the submission.
Do not publish the private beta model name, guide link, speaker identifiers,
credentials, personal recordings, private reports, or unreviewed news content.
