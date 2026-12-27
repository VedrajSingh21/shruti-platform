# Task 17 — Workflow validation and live acceptance

**Evidence boundary:** Automated tests use actual application routes, a disposable
SQLite database, actual media decoding/processing via FFmpeg and validated output
artifacts. Synthetic PCM, fictional documents and mocked provider HTTP are confined
to tests. They are not evidence that Sarvam generated speech or transcribed an
interview correctly. No fixture may be imported into a real user's workspace to
simulate success. No live provider request or credit expenditure is required to
run the automated suite.

## Workflow-by-workflow acceptance matrix

| # | Requested workflow | Automated coverage | Actual-user/live acceptance |
|---|---|---|---|
| 1 | Upload, play and download audio | Audio Library actual formats, range streaming, byte-identical downloads; integrated media flow and isolated browser playback | Pending an operator's real permitted recording and playback |
| 2 | Generate speech from original user text | Voice Studio validates script versions, request bodies, job materialization, WAV bytes and failure paths | Pending real authorized Sarvam TTS |
| 3 | Two supported voices and actual comparison | Integrated test creates two distinct provider-fixture results from one script, compares measured durations and downloads both; Comparison Lab separately measures actual PCM | Pending real two-voice generation and comparison |
| 4 | Transcribe uploaded recording | Transcription suite covers exact multipart inputs, provider response and timing contracts, export/revision, partial failures; integrated upload + transcript | Pending real Saaras on an authorized recording |
| 5 | Import authorized document | Document suite passes TXT/MD/DOCX/PDF bytes, rejects unreadable and unsafe content; integrated document import and original SHA-256 | Passed scoped local import of 244 bytes of actual user-provided project positioning assembled in memory into TXT; original external news document remains untested |
| 6 | Extract critical information and manually approve | Deterministic number extraction, claim review, source approval and stale checks; mocked 105B structured evidence validated; integrated source lifecycle | Operator must review actual story; live 105B extraction still pending |
| 7 | Translate approved story | Edition pipeline tests source pins, translation, manual binding, approval, partial failures | Pending actual Sarvam Translate and fluent editorial review |
| 8 | Generate regional narration | Integrated translation-to-narration worker/materialization produces real local fixture bytes retained in library and release | Pending real regional-language TTS |
| 9 | Speech verification and reviewer decision | Contextual normalization, independent review, correction, stale source, exact pinned audio/transcript; integrated release gate and decision persistence | Pending actual generated speech, actual transcript and independent listening |
| 10 | Non-destructive edit | Actual PCM editing, preview checksum, version history, original preservation; integrated trim | Pending operator's real recording and listening |
| 11 | Custom stress test | Custom suite planning, 4-request paired screening and separate 20-request confirmation using mocked HTTP; immutable manifests, cancellation, evidence archive | Pending budget-safe opt-in real baseline/variant TTS and ASR |
| 12 | Export approved audio, transcripts and reports | Actual FFmpeg conversion, original bytes, subtitle exports and verified ZIP checksums; integrated release package | Local artifact correctness tested; actual-user/provider production release pending |
| 13 | Restart and recover | Integrated test closes and reopens app against same DB and fresh sign-in, downloads original document, audio, release again; shared workers tested for interrupted jobs | Verified on disposable fixtures; repeat with operator's actual workspace |
| 14 | Deny unauthorized access | Cross-account tests across audio, jobs, imports, stories, editions, verification, agent and exports; integrated second account receives 404 | Verified on disposable accounts; hosted isolation not independently tested |
| 15 | Provider outage | Integrated HTTP read timeout persists failed unknown outcome without output or retry across restart; foundation tests cover 429, malformed success, interrupted dispatch | Verified simulated outage; no live provider fault injection necessary |

New integrated test file: [test_integrated_readiness.py](../backend/tests/test_integrated_readiness.py).
It covers the full document → claims → source approval → translation → manually
bound and approved edition → generation → transcription verification → reviewer
gate → checked ZIP → app restart → unauthorized access workflow, then a separate
two-voice generation → Audio Library → Comparison Lab flow with uploaded-byte
streaming, non-destructive trim and transcription. Transport checks assert the
expected host and test key; nothing leaves the test process. Both tests use
synthetic audio, and the fixture-only explicit review exercises the approval route
without representing human listening.

A separate private, disposable import exercised actual user-provided project
positioning text (244 UTF-8 bytes assembled into a TXT document in memory).
The endpoint returned HTTP 201; extracted text, SHA-256 and downloaded original
bytes matched exactly. This is real user text, not an original uploaded news
document or speech evidence. No source text was committed; no provider call occurred.

## Reproduce the offline integration gate

From repository root, after installing [dependencies and FFmpeg](QUICKSTART.md):

```sh
cd backend
SHRUTI_SKIP_DOTENV=1 ../.venv/bin/python -m unittest discover -s tests -p 'test_integrated_readiness.py' -v
```

PowerShell equivalent:

```powershell
Set-Location backend
$env:SHRUTI_SKIP_DOTENV = "1"
..\.venv\Scripts\python.exe -m unittest discover -s tests -p 'test_integrated_readiness.py' -v
Remove-Item Env:SHRUTI_SKIP_DOTENV
Set-Location ..
```

Use the same command without the `-p` filter for the full backend suite. The
configuration skip keeps local credential files out of test startup; test
transports replace provider HTTP and temporary databases are removed automatically.
After the Next.js production build, see [optional browser checks](QUICKSTART.md)
for the existing workspace and production browser smoke tests. Their isolated
media and fictional source fixtures likewise do not establish actual-provider
or human-reviewed results.

## Separate real acceptance runbook (operator-controlled)

The following is an acceptance plan, not a record of completed live calls. The
implementation session did not have a provider account with independently
verified balance/model rates, current zero-billing confirmation, or an original
news document/recording supplied as a file. A separate disposable offline check
imported user-authored project positioning assembled in memory into a TXT file:
244 bytes, exact extracted text and SHA-256/byte-identical download, no provider
request. This is genuine user-provided text, not an original attached document
or a news article. The content was not committed. The latest stated ceiling is 500 credits;
it is a **maximum**, not a requirement to spend that amount.

1. Start the normal private loopback launcher and create/sign in to the exact
   local account. Back up the existing private database before any migration.
   Verify FFmpeg and FFprobe and perform offline checks 1, 5, 6, 10, 13, 14 with
   real permitted recordings and source documents. Do not copy production
   data into fixture tests. Keep original audio and documents private.
2. Independently check the actual Sarvam dashboard credit balance, preview
   entitlement/rate, other endpoint rates and absence of billing liability.
   Do not assume a dashboard balance from the number of local reservations.
   Verify the specific operations are covered and no older queued paid calls
   are pending. If the corresponding cost cannot be bounded within the
   remaining ceiling, leave that operation disabled.
3. Configure locally using the ignored repository-root `.env` or hidden terminal
   prompts. Do not paste a key or restricted model/speaker identifiers into
   chat, the API Playground, frontend configuration, screenshots or the repo.
   If the key was exposed, revoke it and use a replacement. The
   [shared configuration guide](SHARED_BACKEND.md) explains owner, live and
   foundation gates. The private preview is described publicly only as
   Sarvam's latest TTS model.
4. Run the [two-voice studio launch](VOICE_STUDIO.md) with a short,
   owner-authored permitted text and two documented speakers supporting the
   same language. The launcher permits at most **two additional lifetime
   reservations** after explicit operator confirmation. Review the exact
   plan for two requests, generate once, download and listen to both actual
   recordings, then compare them in Comparison Lab. Record the job and asset
   IDs, checksums, durations, observed measurements and actual dashboard
   balance before/after. Do not infer quality from successful status alone.
5. If sufficient free credits remain, run the [transcription launch](TRANSCRIPTION.md)
   with the default **one** additional request reservation and one short
   permitted recording. Check the exact one-request plan and real result.
   Compare transcript against actual audio, save corrections, and export timed
   subtitles only if timing exists or has been manually reviewed.
6. For the newsroom, import a permitted short article and approve actual claims
   after checking source details. If budget permits, opt into 105B extraction,
   validate evidence against the source and approve manually. Plan a one-segment
   single-target translation via [multilingual production](MULTILINGUAL_PRODUCTION.md),
   obtain actual translated text, manually bind claims and have a fluent reviewer
   approve. Generate short regional narration and screen its actual Saaras
   transcript. A second reviewer independently listens to the pinned audio and
   records the editorial decision. Reuse the same source/audio/transcript IDs
   where supported; do not generate unnecessary alternatives. A release is
   permitted only if all required evidence is present, current and approved.
7. If budget still permits, start one custom [Beta Testing Lab](BETA_LAB.md)
   paired screening case: one baseline and one semantic-preserving variant,
   one supported voice, one short segment each, concurrency one, bounded to
   one ASR chunk per trial. Check the exact planned upper bound (normally
   four requests: two short TTS, two short ASR) and approve only if
   conservatively affordable. **Do not run the optional 20-request five-repeat
   confirmation unless separately affordable and justified.** No case need
   produce a discrepancy; report the actual findings.
8. Check the dashboard and job status after every deliberately approved
   operation, before any additional request. If a request timed out or may
   already have been accepted, investigate its saved status/receipt and
   dashboard usage instead of generating again. The request-count cap is
   lifetime across legacy and shared calls; set only a deliberately bounded
   allowance after verifying credits, not a number of credits. Retain
   remaining credits rather than trying all workflows blindly. Mark work
   that cannot fit the cap pending.
9. Use [production exports](PRODUCTION_EXPORTS.md) and verify ZIP checksums and
   the actual media, script, transcript and review contents. Stop the live
   launcher; restart in offline mode and confirm resources remain accessible.
   Record exact repository revision, date/time, model alias (not restricted
   identifier), operation, planned and actual request count, privately retained
   receipt/job/asset IDs, checksum, actual balance delta, reviewer evidence,
   errors and limitations.

No external CMS publishing, public deployment, API billing, or third-party
credentials are needed for the offline readiness gate. Real acceptance is
separate and must not be described as passed until the corresponding recorded
evidence exists.
