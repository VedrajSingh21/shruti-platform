# Live Sarvam acceptance — operator-only, staged and budget conscious

**Status, Dec 27:** [Direct Windows acceptance](DIRECT_PROVIDER_ACCEPTANCE.md)
verified public-model Studio generation with two voices, Saaras subtitles,
Document AI OCR, Translate and 105B through Shruti's actual services. An
end-to-end fictional newsroom workflow completed a source correction, new
translation, new narration and contextual number screening of the actual
word-timed transcript. The private release remained blocked for independent
listening review. An authorized private human reference was analyzed; no
independent acoustic preference was recorded. Credentials stayed in the ignored
local Windows configuration. The private preview remains unverified. After PR #22 merged, all four Windows/Ubuntu PR jobs passed, with actual contextual screening and current release gate behavior recorded. The initial public-model calls are already complete: do not rerun merely to repeat acceptance. Prioritize the independent reviews and verified private-preview entitlement/rate. The commands below remain a staged procedure for an authorized future run, not a checklist that must be replayed.


The current [official FAQ](https://www.sarvam.ai/year-end-hackathon/faq) puts the
cutoff at midnight between Dec 29 and Dec 30 IST; check organizer instructions
on Discord for final submission. Use the authorized participant's actual Luma
email and keep the organizer's private preview documentation and identifiers
out of public materials. Refer to **Sarvam's latest TTS model** publicly.

For closing-day evidence packaging and submission, see the [hackathon checklist](HACKATHON_SUBMISSION_CHECKLIST.md). The public-model pair plan is prepared but unapproved/unexecuted. The current beta-specific prerequisites are confirmed eligibility, exact supported settings and applicable REST/streaming mode/rate, with independently verified free credits and no billing liability. Previously retained actual narration/ASR and source-correction artifacts should be reused; do not spend credits solely to repeat the already verified checks.

## Before any dispatch

1. Connect the secure operator environment; keep the API key in the ignored
   root `.env`. Never paste secrets into chat, the Playground or Git.
2. Sign into [Indus](https://indus.sarvam.ai/), verify the correct organization,
   actual remaining credits, eligible product/model/speaker configuration,
   current rates and no billing liability. See the
   [billing guidance](https://docs.sarvam.ai/api/platform/billing).
   Shared credits are not isolated by creating a new key or workspace.
3. Review a genuinely short exact input. Budget against a conservative maximum
   cost, not a job count. The previously reported project ceiling is 500
   credits; it is not proof of the current balance. Stop if the rate or
   entitlement cannot be verified.
4. Stop Shruti, back up the private database to a new secure file, pull the
   latest code, and run normal local startup once to migrate. Create or sign in
   to your real local account. Stop the development server again before the
   bounded live launch.

## One product at a time, no dispatch on launch

After checking the actual prices and free-credit balance, launch only the
selected stage from the repository root. The script uses the existing local
credential if present; missing private settings are requested with hidden input.
It will not create/migrate a database, print secrets, or dispatch an API request.

```powershell
# First, a two-voice pilot only if two short TTS requests are affordable:
.\.venv\Scripts\python.exe backend\live_acceptance.py speech_generation --requests 2 --production

# Stop the launcher between stages and recheck the dashboard. One short ASR call:
.\.venv\Scripts\python.exe backend\live_acceptance.py speech_recognition --production

# Then a single bounded translation, if still affordable:
.\.venv\Scripts\python.exe backend\live_acceptance.py translation --production
```

The optional `llm_reasoning` and `document_processing` stages are affordable only
after verifying the exact input and applicable token/page charges. One local
reservation is not necessarily one HTTP transfer or one credit. The script
rejects nonfinite/negative or over-ceiling credit attestations, requires a
current database and existing account, refuses queued or uncertain provider
jobs, and allows at most one or two new local reservations for the exact product.
The backend rejects other operations before reserving a job and checks the
operation again before dispatch. An application-level request cap is still **not**
a provider-side monetary cap; recheck the dashboard after each job. A timeout
with uncertain outcome must be reconciled against actual provider usage before
any further dispatch, never silently retried.

The operator must still inspect the exact plan shown by Studio, Transcription,
Newsroom, or the relevant tool and affirm rights and actual free-credit
availability before executing. No new provider call takes place on entering a
key, starting the server, creating a draft, or opening a plan.

For the **private preview Beta Lab** pilot, use the supervised four-slot session only after verified REST entitlement, rate, independent fluent text review and all existing safety prerequisites. The session enables both generation and recognition but queues one request only on a separate exact-step approval. Reconcile actual credits between every step; stopped/uncertain work is not replayed. See [supervised pilot procedure](BETA_LAB.md#supervised-first-pilot-four-calls-maximum).

## Priority 1 — correctness demonstration

Select a short authorized source and approved critical claim. Generate a first
actual recording, store and download it, and obtain the exact immutable Saaras
transcript. If affordable, generate a second entitled speaker reading the same
text and compare the actual files. This checks actual voice access, not a
guarantee of quality. Reuse an exact original provider transcript for screening;
do not submit the same audio twice merely to verify it.

Use the newsroom's actual translation output when it fits the budget. A fluent
person must approve the translation and source claim bindings. Report actual
discrepancies as candidates until a listener independently confirms them. Invite
a distinct reviewer in the private story's access controls; the reviewer
signs in separately, opens the exact scoped recording in Language production,
and records a real judgment. A GET/audio delivery receipt does not establish
that a person actually listened.

Demonstrate a legitimate source revision (e.g. a permitted fictional test
article changes a numerical value). Show that the old evidence is stale, save
the new approved script, generate and transcribe the corrected recording,
invite independent review and export only the current approved package. This is
a legitimate editorial correction, not evidence of a synthesis defect. If no
model failure is observed, state that honestly.

## Priority 2 — naturalness demonstration

Use a consented human recording reading the same authorized text as actual
provider output. Measure and annotate pause/breath candidates, pitch variation,
energy, duration and loudness in Anatomy and Comparison. No arbitrary
human-likeness score. If an actual suspect region is heard, make a localized,
disclosed derivative and compare it with the original. Use the independent
blinded listening review workflow if available; conceal source labels until the
reviewer records a result. Preserve both exact recordings, settings, measurements
and genuine verdicts, and verify that the spoken facts survive the edit. If
there is no defect or preferred refinement, report the negative result.

## Evidence record template

For each executed operation record the repository revision, UTC time, product
and public-safe model alias, exact stored input/output IDs, actual settings,
request count, outcome and receipt, audio asset checksum/duration where
applicable, actual organization balance before/after (when visible), and any
uncertainty. Actual media and confidential configuration remain private.
Only report live results that have genuinely been obtained. See the full
[65-workflow register](FINAL_ACCEPTANCE_MATRIX.md).

**Current blockers:** Verified preview entitlement and applicable REST rates,
genuine independent editorial and masked listening reviews, and a current
approved release package remain required. The direct OCR and contextual
newsroom workflow through the corrected recording have been exercised with real
provider results, and the earlier failed segment response was kept failed rather
than replayed. No private beta or universal speech quality claim is established.
