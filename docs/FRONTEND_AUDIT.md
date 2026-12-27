# Task 17 — frontend evidence and navigation audit

This audit is against the Task 01–16 integrated platform, not a claim of live
provider performance. The newsroom/editorial layout, colors, myna illustration,
existing API service boundaries and versioned private records are preserved.

## Later actual browser route smoke

A separate Windows QA smoke covered 29 desktop routes and 12 mobile routes (41 checks), all HTTP 200 with no API or page errors. This is not exhaustive input/control or accessibility testing. Populated Audio Library and Voice Studio originally overflowed a 390px mobile viewport. [PR #25](https://github.com/VedrajSingh21/shruti-platform/pull/25) constrains native controls and wrapping without hiding/removing functionality; an isolated local production build/retest recorded zero overflow in both at 390px. The PR subsequently merged at `27f6d26711cd4774e3a341e39175623781fb05e5` after [both platform CI jobs](https://github.com/VedrajSingh21/shruti-platform/actions/runs/52130661513) passed, including its populated-route regression in the Linux browser suite. The added test uses locally generated fixture media only in its disposable test context. No live provider request was needed for these checks.

## Changes

- Removed unused `landing-specimen`, `acoustic-prism-25d` and `mock-data` modules.
  They contained synthetic plotted tracks, precomputed metrics and oscillator
  playback. They are not a substitute for a stored audio recording. The hero's
  decorative waveform motion remains aria-hidden and is not an analysis graph.
- The landing correction illustration is now a process diagram, not a fictional
  story or apparent source/edition state.
- Studio uses the existing persistent production editor, supported server model
  capabilities and generation plan. Removed the duplicate prefilled controlled
  draft form and undocumented expressive controls; linked to the real custom Beta
  Testing Lab, legacy protocol, and saved experiments instead. Bounded numeric
  settings/sample rate are checked before saving new revisions.
- Legacy comparison now starts all subjective ratings unselected, resets them
  when either source changes, and requires each rating before submitting it.
  Modern comparison renders measured waveform bars only after the response is
  present; an error is not a waveform.
- Legacy Anatomy won't play or export an unselected recording; clears old decoded
  bytes when selection changes; leaves gaps for unvoiced pitch; surfaces upload
  failures; renders zero amplitude as zero. Modern Anatomy still uses measured
  server DSP outputs.
- Stress Lab distinguishes the documented written protocol from actual generated
  recordings and human evidence; it no longer displays static readiness, flagged
  percentage or human-verification result tiles for unexecuted cases. Explicit
  synthetic protocol fixtures are still available on document-backed research
  routes, not inserted into new users' recording libraries or stories.
- Model Registry shows authenticated server capability configuration, completed
  stored provider jobs and gate status. Static model cards are documented adapter
  metadata, not current access or free-credit claims.
- Shared JSON API helper now rejects non-JSON success responses, and reports genuine HTTP errors instead of casting malformed responses into successful data.
- Docs now reference actual local scripts, source import, review and Developer API
  Playground. Removed invented/uninstalled CLI commands and stale example loader
  instructions. Improved resource/benchmark navigation (including legacy
  research inspector for legacy recordings), and distinguished editorial voice
  preferences from actual supported provider controls.

## Route inventory and disposition

| Route | Data and actions reviewed |
|---|---|
| `/` | Existing visual design and process illustration; no loaded fictional story or audio |
| `/signin`, `/signup` | Local login/register and server-configured provider/OTP gates; external OAuth/SMTP not validated |
| `/dashboard` | Actual source import, claims, narrative scripts, attachments, corrections and editorial approvals; source upload errors surfaced |
| `/library` | Actual shared media, decoded waveform, recording/upload, version metadata, downloads and private job history |
| `/studio` | Persistent real scripts, actual capability registry, exact generation plan and shared job history; no fake presets |
| `/transcription` | Actual recording selection, transcription job/versions/subtitle export, no fabricated timing |
| `/verification` | Versioned generation and evidence findings, actual audio, human review and correction/retest gates |
| `/refinement` | Real audio edit preview/new version; original preserved |
| `/labs/anatomy` | Measured DSP and optional transcript-derived speaking rate, region/annotation workflow |
| `/labs/anatomy/legacy` | Existing private sample analysis and metadata, no playback before actual selection, missing pitch gaps |
| `/labs/comparison` | Private audio references and measured comparisons; ratings unselected; no waveform substitute |
| `/labs/comparison/legacy` | Explicit listening ratings, real recordings only; no prefilled scores |
| `/labs/stress` | Local measurement controls and clearly labeled written benchmark protocol; links to custom executable tests |
| `/labs/beta` | Authenticated mutable suite drafts, immutable exact plans, credit gating, actual jobs/output references and review |
| `/hub/datasets` | Private resource search, versions and actual recorded media; links to projects and agent tools |
| `/hub/datasets/legacy` | Existing datasets, version manifests and actual stored recordings |
| `/hub/benchmarks` | Documented protocol catalog, navigation to correct Stress Lab tabs; no model score claims |
| `/hub/models` | Actual capability registry plus documented metadata; no current provider access claim |
| `/hub/profiles` | Actual consented reference assets, measured distributions, supported presets; no cloning |
| `/hub/profiles/legacy` | Existing saved measured profiles, actual reference selection/export |
| `/hub/experiments` | Private stored experiments and evidence exports; human and automated research controls separate |
| `/hub/projects` | Owned resources, local validation jobs and actual results |
| `/hub/agent` | Bounded local research agent, exact draft approval, no autonomous provider use |
| `/hub/editorial-agent` | Scoped server tool outputs and operation approvals, real jobs; no autonomous publication |
| `/reports` | Actual private research report JSON/Markdown, no invented findings |
| `/reports/production` | Generated private packages and explicit release approval, checksum evidence; no external CMS |
| `/docs` | Current local operator commands and methodology |
| `/api-playground` | Scoped live API requests to implemented endpoints; companion Task 17 developer API contract audit |

Shared shell/navigation, auth control, library picker/microphone, legacy dataset
and research controls, worksheet/job history, all newsroom tools and modern
workspace components were included in inspection. UI changes intentionally focus
on truthfulness and operational controls, not design redesign. A new empty
workspace stays empty until the user saves actual data.

## Automated verification

`frontend/tests/` holds isolated synthetic software test fixtures. The browser
fixtures are temporary, explicitly fictional QA content and test tones; none
should be published or represented as real speech-quality evidence.

```sh
npm --prefix frontend run lint
cd frontend && npx tsc --noEmit --incremental false && npm run build
cd ..
python scripts/smoke_routes.py --chromium-executable /path/to/chromium
python scripts/smoke_workspace.py --chromium-executable /path/to/chromium
```

Each browser script starts an isolated database with all actual provider dispatch
disabled, on ports 3000 and 8000; stop other listeners first. `smoke_routes.py`
checks each discovered app route and its static internal route links, initial
render and underlying HTTP failures, then checks mobile entry points. The
workspace regression now uploads a real authorized QA TXT document through the
same user-facing flow, explicitly extracts and reviews source text, and never
loads a fictional example story from the application.

This is not a complete external usability evaluation or evidence of live Sarvam,
OAuth, SMTP or real independent listener acceptance. Provider workflows require
separate authorized live tests with confirmed safe budget and actual audio.

Final isolated local run: frontend lint, TypeScript, production build and all nine
frontend unit tests passed. All 29 application pages opened with no failed
same-origin API calls, uncaught JavaScript errors or missing route navigation;
nine key 390px mobile entry points also passed. The expanded workspace browser
regression passed real TXT ingestion, source-candidate review, exact editorial
revision/approval and release-denial controls, byte-range download, real fixture
microphone capture, actual DSP, private validation jobs, local agent and export.
These tests consumed zero Sarvam requests or credits.

The smoke launcher rejects live listeners and uses reusable local binds on POSIX so sequential disposable tests do not mistake closed TCP connections in TIME_WAIT for an existing server.
