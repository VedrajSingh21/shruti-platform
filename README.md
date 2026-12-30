<div align="center">
<div align="right">
<img src="frontend/public/brand/myna-perched.png" alt="Shruti's myna mascot — brand illustration" width="220" />
</div>
# Shruti.

**Listen deeper. Tell better stories.**

A private, local-first **AI voice editorial production and verification workspace** for regional and digital newsrooms. Every language. Every voice. The same facts.

**Generate with Sarvam. Verify and publish with Shruti.** (Private release workflow implemented; five public Sarvam integrations directly validated. Independent editorial approval and private-preview acceptance remain pending.)

[![Backend and frontend CI](https://github.com/VedrajSingh21/shruti-platform/actions/workflows/ci.yml/badge.svg)](https://github.com/VedrajSingh21/shruti-platform/actions/workflows/ci.yml)
[![Research agent CI](https://github.com/VedrajSingh21/shruti-platform/actions/workflows/research-agent.yml/badge.svg)](https://github.com/VedrajSingh21/shruti-platform/actions/workflows/research-agent.yml)

[Product vision](docs/PRODUCT_VISION.md) · [Quickstart](docs/QUICKSTART.md) · [Architecture](docs/ARCHITECTURE.md) · [Research workflow](docs/RESEARCH.md) · [Agent](backend/AGENT.md) · [API](backend/README.md) · [Newsroom API](docs/NEWSROOM_API.md) · [Developer API](docs/DEVELOPER_API.md) · [Engineering readiness](docs/FINAL_ENGINEERING_REPORT.md) · [External provider pilot](docs/EXTERNAL_PROVIDER_PILOT.md) · [Direct provider acceptance](docs/DIRECT_PROVIDER_ACCEPTANCE.md)

</div>

## Watch Shruti in action

[**Launch live Shruti workspace (Vercel)**](https://shruti-workspace.vercel.app/signin) · [**Recorded public demo (Vercel)**](https://shruti-platform.vercel.app/) · [**Narrated 1:54 working demo (MP4)**](https://github.com/VedrajSingh21/shruti-platform/releases/download/v0.1.0-hackathon-demo/Shruti-Narrated-Submission-Demo.mp4) · [Original two-minute demo](https://github.com/VedrajSingh21/shruti-platform/releases/download/v0.1.0-hackathon-demo/Shruti-Two-Minute-Product-Demo.mp4) · [Demo-only pre-release and verified build](https://github.com/VedrajSingh21/shruti-platform/releases/tag/v0.1.0-hackathon-demo)

The live workspace is a limited hosted preview of the existing Next.js/FastAPI platform using a private Supabase PostgreSQL database and real server-side FFmpeg audio processing. It provides isolated temporary browser sessions, no verified email identities, and an optional tightly bounded live Bulbul/Saaras trial in Voice Studio when server-configured. Other hosted Sarvam operations remain disabled. The original read-only public demo remains available alongside the local full workflow. Neither public deployment exposes credentials or existing private user audio. The recordings replay genuine fictional newsroom and generated-speech acoustic evidence. It demonstrates source-revision invalidation, real narration and transcription, measured comparison, non-destructive refinement and the independent-review gate. It contains no private human recordings, restricted model configuration or fabricated approval. The tagged local build `8bb0c3e` passed [combined platform CI](https://github.com/VedrajSingh21/shruti-platform/actions/runs/52136302401) and [research CI](https://github.com/VedrajSingh21/shruti-platform/actions/runs/52136302385): 168 backend tests, 13 frontend tests and seven Linux browser suites; 84 real viewport checks are documented in the [responsive audit](docs/MOBILE_VIEWPORT_AUDIT.md).

## Why Shruti?

News organizations need to scale multilingual audio without losing editorial control over names, numbers, dates, quotes or qualifications. Shruti links each narration to an immutable source segment, editor-approved claims, versioned language scripts and exact recording bytes. A source correction invalidates only affected editions (or all editions when editorial context changes), preserving unaffected evidence after source reapproval. Transcript screens flag possible discrepancies; actual listening and editorial sign-off determine release eligibility. This is source fidelity, not independent fact-checking. The original speech debugger remains a research laboratory for investigating synthesis and transcription issues.

Direct live validation on Windows produced two real public-model Studio recordings, Saaras subtitles, Document AI OCR, source-linked 105B claims and a live English-to-Hindi newsroom workflow. A deliberate 150-to-175 source revision invalidated the older edition, then generated and transcribed corrected narration with contextual numerical screening. A consented reference was measured with the same local acoustic tools; independent editorial and masked listening decisions are pending. See [direct provider acceptance](docs/DIRECT_PROVIDER_ACCEPTANCE.md) for measured evidence, the explicit beta/independent-review limits and the distinction from the earlier external pilot.

Built for the Sarvam Year-End Hackathon. The mascot and landing graphics are illustrative, not research recordings or provider results.

## Explore the workspace

| Workspace | What you can do |
| --- | --- |
| **Newsroom** | Import authorized documents and recordings, manage source revisions, review evidence-linked claim suggestions, prepare and review multilingual production drafts, attach actual audio and release privately. Provider-backed results require configured access and verified free credits. |
| **Voice Studio** | Persistent multilingual scripts, per-paragraph voices, generation manifests, glossary, actual provider audio and local assembly; two distinct public-model voices verified; private-preview acceptance remains pending. |
| **Transcription & subtitles** | Real Saaras jobs, language detection, timestamp-preserving revisions, cue playback and TXT/JSON/SRT/WebVTT export verified on genuine Saaras output. |
| **Voice Anatomy** | Cache real waveform, spectrogram, mel, pitch, energy, native loudness, clipping, and experimental breath/pause measurements; inspect and annotate exact regions. |
| **Speech Verification** | Context-bound source/script screening of actual stored provider transcripts, independent listening reviews, controlled corrections and traceable retests. Contextual screening of actual Hindi provider transcripts verified; independent editorial listening remains pending. |
| **Refinement Editor** | Preview and save actual, non-destructive region edits, gain, fades, silence, stretch, split/join and restoration; retain explicit edit provenance. |
| **Comparison Lab** | Compare actual recordings, computed acoustic differences, transcript evidence, synchronized playback and separately recorded subjective reviews. |
| **Voice Stress Lab** | Screen fictional written cases, examine repeat variability and collect ASR-only controls against independently attested spoken truth. |
| **Hub** | Manage private datasets, immutable metadata snapshots, measured reference profiles, benchmark cases and experiment evidence. |
| **Experiments & Reports** | Inspect private byte-checked debugger cases, distinguish listener and automated observations, and export reproducible inputs, outcome counts and SHA-256 evidence. No raw audio or provider credentials in reports. |
| **Research Agent** | Audit source bytes and records, run local measurement tools and prepare the next evidence-gathering step through the Research Agent screen, CLI or API. |
| **Beta Testing Lab** | Author custom controlled suites or import cases, approve exact request plans, collect actual generated recordings and transcriptions, separate screening from human listening, preserve fresh-repeat counts and export evidence. Live acceptance remains pending. |
| **Editorial Agent** | Persist scoped sessions, typed tool proposals, explicit approvals and actual service/job results. Optional server-gated Sarvam planning produces proposals, not automatic execution. |
| **Developer API Playground** | Execute curated, authorized real REST contracts; inspect statuses, operation IDs and stored artifacts; generate exact cURL/Python snippets without revealing provider credentials. |
| **Production exports** | Convert actual owned recordings, export stored reports and subtitle renditions, assemble checksum-bound private editorial release ZIPs, and retain superseded releases. |

## Actual workspace screenshots

Captured at 1440 × 960 from the locally built application in an isolated Windows Chrome QA environment. These are screenshots of the running UI, not mockups. Only fictional/generated-only evidence and empty workspace UI are shown. No personal accounts, private reference speech, confidential preview configuration, or reviewer invitations are included.

[![Shruti homepage and guided entry points](docs/screenshots/homepage.png)](docs/screenshots/homepage.png)

### Fictional stored evidence — real local processing

| Newsroom correction desk | Voice Anatomy |
| --- | --- |
| [![Fictional 150-to-175 book source revision](docs/screenshots/newsroom-fictional-correction.png)](docs/screenshots/newsroom-fictional-correction.png) | [![Measured acoustic characteristics of fictional generated narration](docs/screenshots/anatomy-generated-fictional.png)](docs/screenshots/anatomy-generated-fictional.png) |
| The actual saved fictional source revision changed 150 to 175 books; the current edition has 1/1 audio linked and transcript-screened but 0/1 independent reviews. This is not release approval. | Actual DSP computed from the revised fictional public-model narration. The experimental candidate breath counts are measurements for inspection, not speech quality or AI-origin proof. |

[![Actual measured comparison of the two fictional generated source revisions](docs/screenshots/comparison-generated-fictional.png)](docs/screenshots/comparison-generated-fictional.png)

**Comparison Lab:** actual local metrics from the original and corrected fictional public-model narrations. These recordings have different source wording, not matched-text perceptual alternatives. The numeric differences are not a listening verdict or an improvement claim.

<details>
<summary>Explore the empty workspace screens</summary>

The following UI views are intentionally empty entry points; they do not depict a successful provider operation, beta result, completed report, or approval.

| Newsroom empty state | Voice Studio script editor |
| --- | --- |
| [![Newsroom start with source](docs/screenshots/newsroom-empty.png)](docs/screenshots/newsroom-empty.png) | [![Voice Studio blank script editor](docs/screenshots/studio.png)](docs/screenshots/studio.png) |
| **Speech Verification form** | **Voice Anatomy recording picker** |
| [![Speech Verification input form](docs/screenshots/verification.png)](docs/screenshots/verification.png) | [![Voice Anatomy empty recording workspace](docs/screenshots/anatomy.png)](docs/screenshots/anatomy.png) |
| **Comparison Lab inputs** | **Beta Testing Lab suite draft** |
| [![Comparison Lab empty recording inputs](docs/screenshots/comparison.png)](docs/screenshots/comparison.png) | [![Beta Testing Lab live-disabled draft builder](docs/screenshots/beta-lab.png)](docs/screenshots/beta-lab.png) |
| **Reports Center entry point** | |
| [![Reports Center navigation](docs/screenshots/reports.png)](docs/screenshots/reports.png) | |

</details>

See the [responsive browser audit](docs/MOBILE_VIEWPORT_AUDIT.md) for the six-viewport QA scope and the narrow-screen fixes.


## Start locally

Requires Python 3.11+ (CI uses 3.12), Node.js 24, npm, FFmpeg and FFprobe. From the repository root on Windows:

```powershell
npm --prefix frontend ci --legacy-peer-deps
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
.\.venv\Scripts\python.exe backend\launch.py --local-account
```

Run `backend/preflight.py` using the virtual environment Python to check local prerequisites without spending credits. For a built local preview use `--production` with both preflight and launcher after building. Visit **http://localhost:3000**. Create a local test account with a unique long password (minimum six characters; prefer 16+); it is not a verified email identity. No provider API key is needed for the local workflow. Ctrl+C stops the launcher. For macOS/Linux, production-mode local preview, configuration and troubleshooting, use the [quickstart](docs/QUICKSTART.md).

## Original AI components

**Shruti Research Agent v1** is an observation-driven, bounded deterministic tool agent, not an LLM. Nine supported goals select ten account-scoped tools. Runs produce a private digest-checked audit; a checksum-bound approval saves one local experiment draft without any provider calls.

```powershell
.\.venv\Scripts\python.exe backend\agent_cli.py --goal next_experiment
```

**Shruti Signal v1** is an original CPU-trained 3-class softmax model that prioritizes quiet, periodic and noise-like intervals for inspection. It has 18 learned parameters and was evaluated on 480 held-out artificial calibration windows: 478 correct, two abstentions. That is **synthetic calibration performance only**, not speech accuracy, naturalness, or breath detection. See the [model card](backend/SIGNAL_MODEL.md) and [agent guide](backend/AGENT.md) to reproduce and interpret results.

## Audio Library

Store actual authorized recordings as original bytes plus separate analysis PCM. Upload, record, search, tag, collect, version, trim, stream and reuse recordings in the existing tools. Install FFmpeg/FFprobe locally. See the [Audio Library guide](docs/AUDIO_LIBRARY.md). No production sample recordings are included.

## Shared backend foundation

Task 01 adds workspace-scoped versioned private assets, validated Sarvam adapters, a persistent one-dispatch job and usage ledger, cancellation, safe error contracts and documented capability registry. All provider requests remain disabled by default. See the [shared backend API and setup](docs/SHARED_BACKEND.md).

## Architecture

```text
Browser / Next.js (localhost:3000)
                 │ /api/v1
        FastAPI (127.0.0.1:8000)
      ┌────────────┼─────────────┐
      │            │             │
  Audio DSP   Research agent   Reviewed provider
  + Signal    + typed checks   execution gate
      └────────────┼─────────────┘
         Private SQLite ledger
      recordings · datasets · evidence
```

Next.js, React, TypeScript, Tailwind CSS, GSAP, Framer Motion; Python, FastAPI, Pydantic and SQLite. The browser never receives provider credentials. A local SQLite-backed worker handles read-only dataset validation; live provider execution remains a separate, non-retrying workflow. See the [repository map](docs/ARCHITECTURE.md).

## Research and responsible use

The key workflow is **draft → independent script review → actual paired audio → blind listening → recorded verdict → diagnostic case → confirmation → report**. The debugger distinguishes recorded judgments from byte-verified eligible matched outcomes and labels a passing alternative as a candidate workaround, not a proven universal fix. Written screens and mocked transports are not voice evidence. Live provider execution is disabled by default, restricted to an explicitly configured local owner, and requires verified free credits and review. Never publish private preview identifiers, documentation links, audio, credentials or personal data.

- Local storage: ignored `private/shruti.sqlite3`, audio BLOBs and private metadata; SQLite is not encrypted at rest.
- No automatic provider calls, paid agent inference, public data publishing or synthetic claims about real speech.
- Email/password, Google OAuth and GitHub OAuth are supported in appropriately configured private installations. The hosted judging/public preview remains a temporary guest workspace, not verified authentication. A separate, default-off invited-email pilot with verified SMTP OTP and password recovery is described in [Hosted judging and account pilot](docs/HOSTED_JUDGING.md). The explicit loopback development account mode bypasses OTP only when no SMTP is configured; do not deploy it.

## Verification

```powershell
cd backend
..\.venv\Scripts\python.exe -m unittest discover -s tests -v
cd ..
npm --prefix frontend run lint
npm --prefix frontend run build
cd frontend
npx --no-install tsc --noEmit
node --test tests/*.test.mjs
cd ..
.\.venv\Scripts\python.exe scripts\check_public_tree.py
```

The cross-platform CI matrix verifies Windows and Ubuntu with isolated databases, artificial audio and mocked provider/OAuth transport, including lint, TypeScript, production build, frontend unit tests and OpenAPI contract drift. Linux additionally runs disposable real-browser workflow checks. Actual real-provider performance, human findings and public multi-user deployment are **not established** by CI. The tested PR #22 merged at `f9de76e0407d195b21c7a610ea3e5c30764f1e3f` after all four Windows/Ubuntu CI jobs passed, with 164 backend and 13 frontend tests; see [current acceptance matrix](docs/FINAL_ACCEPTANCE_MATRIX.md). Schema v16 adds independent edition reviews, masked comparison studies, exact Beta pair acoustic reports, scoped live acceptance, real private PDF reports and guided workflow navigation. Schema v15 adds [the beta testing lab](docs/BETA_LAB.md), [the editorial agent](docs/EDITORIAL_AGENT.md), and [production exports](docs/PRODUCTION_EXPORTS.md). Schema v14 adds [consented Voice Profiles](docs/VOICE_PROFILES.md) and the private [Speech Atlas](docs/SPEECH_ATLAS.md). Schema v13 adds [speech verification](docs/SPEECH_VERIFICATION.md), [Voice Anatomy](docs/VOICE_ANATOMY.md), [Comparison Lab](docs/VOICE_COMPARISON.md), and [audio refinement](docs/AUDIO_REFINEMENT.md); schema v12 adds [Story import](docs/NEWSROOM_INGESTION.md), [Editorial intelligence](docs/EDITORIAL_INTELLIGENCE.md), and [Multilingual production](docs/MULTILINGUAL_PRODUCTION.md); schema v11 adds [Transcription and subtitles](docs/TRANSCRIPTION.md); schema v10 adds versioned production Voice Studio and recoverable narration assembly ([guide](docs/VOICE_STUDIO.md)); schema v9 hardens job replay protection and audio integrity; schema v8 adds the streaming private audio library; schema v7 adds shared workspace assets, provider adapters, durable jobs and usage accounting; schema v6 adds the newsroom ledger; schema v5 includes verified email/OTP and OAuth authentication; the v4 infrastructure adds owner-scoped project/resource APIs, durable dataset-validation jobs, private experiment exports and local readiness. Projects & validation and Research Agent screens connect these APIs to the existing workspace design. Back up before upgrading.

## Documentation

- [Install, update and troubleshoot](docs/QUICKSTART.md)
- [Architecture and data boundaries](docs/ARCHITECTURE.md)
- [End-to-end research protocol](docs/RESEARCH.md)
- [Research agent CLI and contracts](backend/AGENT.md)
- [Beta lab and controlled trial protocol](docs/BETA_LAB.md)
- [Editorial agent and service tools](docs/EDITORIAL_AGENT.md)
- [Production export and release packages](docs/PRODUCTION_EXPORTS.md)
- [Signal model card and training](backend/SIGNAL_MODEL.md)
- [Developer API contracts and Playground](docs/DEVELOPER_API.md)
- [Live acceptance stage launcher](docs/LIVE_ACCEPTANCE.md)
- [65-workflow final acceptance matrix](docs/FINAL_ACCEPTANCE_MATRIX.md)
- [Guided newsroom and acoustic workflows](docs/GUIDED_WORKFLOWS.md)
- [Controlled naturalness study](docs/NATURALNESS_STUDY.md)
- [Independent security review](docs/SECURITY_REVIEW.md)
- [Final engineering and deployment readiness](docs/FINAL_ENGINEERING_REPORT.md)
- [Backend API and private configuration](backend/README.md)
- [Backend MIT license](backend/LICENSE)

Shruti is a private, single-node local-first research implementation. Public hosting is not part of the verified release scope.

### Hosted judging workspace
A restricted hosted deployment can use a private Supabase PostgreSQL database and the existing full UI without installing the local application. Standard live Sarvam production operations stay disabled in this shared environment; a separate capped hosted voice trial can be configured. Private local setup remains supported. See [hosted setup and constraints](docs/HOSTED_JUDGING.md).
