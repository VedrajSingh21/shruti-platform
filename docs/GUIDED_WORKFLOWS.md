# Guided Shruti workflows

The same private, persistent services are available without forcing a new user
to understand every research lab. The existing myna hero, warm ivory, charcoal
rail, editorial typography, brown controls and gold highlights remain intact.
No fictional story, audio, transcript, result or score is loaded.

## Starting points and navigation

Open Newsroom to see five real actions: start a news story, generate narration,
upload a recording, verify an existing recording, or run a voice experiment.
The landing page now gives the editorial source-to-release and recording-to-
evidence workflows comparable visual emphasis. The workspace rail places
Newsroom, Studio, Audio Library and Verification first; expand **Advanced** for
Voice Anatomy, Comparison, Refinement, Voice Profiles, Speech Atlas, Beta Lab,
Editorial Agent and Experiments. Reports, documentation and the API Playground
remain accessible. Existing legacy tools and URLs are retained. The header
search link opens actual private resource search in Speech Atlas; the public
navbar search explicitly navigates to available tools.

## Editorial workflow

1. Import an actual source and review the extraction (or enter original text).
2. Approve exact source claims for the current version.
3. Draft and approve each target language script; choose either the direct
   segment editor or the existing Language production engine.
4. Generate actual narration through a gated provider workflow or attach a
   permitted recording. A local generation draft is never treated as audio.
5. Screen actual transcript evidence, then separately listen and record a
   verdict. Refine only if needed and preserve original evidence.
6. Review exact audio and run the authoritative production release plan before
   creating a private package. An old package cannot establish current approval.

The story progress view reads the current server-owned source, segment status,
full-language editions, generated outputs and review records. Counts refer to
source segments × intended target languages, using sets so overlapping segment
and full-language coverage cannot inflate completion. Translation means an
approved exact script, audio means a current saved recording, verification
means stored transcript-screen evidence (not final listening), and approval
means recorded current review evidence (not automatic release authority).
Archived stories remain historical. If loading modern production evidence fails,
the guide says so and shows only known segment evidence. Click Refresh workflow
or open a different tab to retrieve current production records. Export indicates
that a package exists for the source revision only; exact current readiness
must be checked separately in Reports.

Open an approved current newsroom script in Studio to explicitly copy its text
into a separate private draft; the title records source and script version
references. It re-reads exact current approval and checks the supported
language/voice configuration before copying. It does not claim to retain the
newsroom's immutable approval or create a provider call, and does not invent a
new database provenance field. Review and link the actual recording afterward.
The newsroom, library, anatomy, refinement and shell navigation preserve an
opaque validated story ID, segment and language on linked routes. Return to the
source story restores the contextual editor view. No approval is changed by
opening a linked tool.

## Acoustic workflow

Voice Anatomy suggests the next genuine step: select a library asset or upload
actual bytes, run local DSP, compare real versions, choose a precise interval,
refine if needed, listen, annotate, and save private measurement evidence.
Selection, measurement and region display derive from current asset/analysis;
comparison, editing and listening aren't auto-completed merely by opening the
tool. The region handoff carries exact start/end milliseconds. A saved
experiment status is shown only after its API confirms persistence in the
current view. Other completed evidence remains in the corresponding tool
history. V2 pitch, pause, candidate breath width/intensity and spacing
measurements use actual signal units; incomplete distributions are unavailable,
not zero variance or an AI score. Candidate events require human listening.

The Verification workspace requires actual Studio generation provenance or an
allowed derivative. For arbitrary human recordings, use the newsroom approved
script and attached-recording review pathway or inspect/transcribe the real
library asset; no fake provider provenance is substituted.

## Usability verification

Run `node --test frontend/tests/workflow-navigation.test.mjs`, frontend ESLint
and TypeScript checks, then the production build. On the built UI and a
throwaway database with provider dispatch disabled, run
`python scripts/smoke_guided_workflows.py --chromium-executable /path/to/chromium`.
It tests exact contextual link restoration, first-time actions, source revision
and script approval progress, explicit approved-text draft copy, local DSP,
precise refinement handoff and mobile drawer keyboard navigation. Existing
route/workspace/production/browser tests cover other paths. Focus indicators,
reduced-motion handling, menu accessible states, and keyboard Escape/Tab behavior
were improved; this does not claim a formal WCAG conformance audit.
