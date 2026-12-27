# Editorial and research agent

The authenticated **Editorial Agent** at `/hub/editorial-agent` extends the local Research Agent without replacing its reproducible experiment tools. It binds a session to a private, owned shared workspace, or to one owned newsroom story's dedicated edition workspace. Story collaborators continue using their separately authorized Newsroom role; the agent does not widen their permissions.

## Workflow

1. Choose a workspace or owned story and create a private session.
2. Submit an instruction using conservative local routing, choose a typed tool and JSON arguments, or request a one-call Sarvam 105B JSON planning draft. Unknown IDs are not guessed.
3. Review the exact operation, selected resources, version/checksum pins and local provider-request count. An approval checksum binds the operation identifier and exact plan. Approve each operation separately.
4. Provider operations additionally require explicit data-processing permission, verified free credits/no billing, configured account access and sufficient local request reservations. The displayed request count is **not** a credit or currency estimate.
5. The dispatcher calls existing service functions and persists the returned record identifiers, evidence categories, job references, and operation outcome. A completed **operation** may have only submitted a processing job; linked provider statuses remain separate. Refresh the session and use `get_job_status` with the actual returned ID for materialized audio/transcripts and screen results.
6. A pending proposal can be cancelled. Explicit cancellation of an exact linked provider job is recorded separately; other operations may share a deduplicated job. Dispatched work can have unknown/cost-bearing outcomes. Interrupted running agent operations are never automatically replayed. Check linked service histories before approving new work.

## Tools

`get_story`, `analyze_story` (local claim candidates or Sarvam summary draft), `extract_claims`, `find_audio_assets`, `find_datasets`, `translate_script`, `generate_voice` (Studio script or approved language edition), `transcribe_audio`, `inspect_audio`, `compare_voices`, `verify_script` (contextual script or approved edition), `suggest_correction`, `run_regression` (immutable Beta Lab **draft**), `create_experiment` (actual saved Anatomy analysis), `prepare_report` (stored verification/comparison/anatomy/edition), `create_release_draft` (read-only release plan), `get_job_status`, `materialize_edition`, and `plan_with_sarvam`.

The live planner uses the existing Sarvam 105B chat-completion adapter with a strictly validated bounded JSON proposal list. The current adapter does **not** expose verified native provider function calling; it does not claim that capability. The planner receives the explicit instruction and bounded owned resource identifiers, not article bodies, transcripts, credentials or cross-workspace content. A completed model response is manually imported as validated proposals, not automatically executed. Each new operation requires a distinct approval.

All source claims, model suggestions, stored screening results and actual local DSP observations remain explicitly distinguished. No review, source approval, deletion, release packaging/publishing or correction approval is performed autonomously. Regression drafts are executed only through the Beta Lab's separate exact manifest, credit and fluent-review gates. A release draft is not a release approval.

### Multilingual production

Create a story-bound session and approve the source through Newsroom, then request translation for explicit supported language codes (for example "translate this story into hi-IN and en-IN"). Approve the exact translation plan; the same-language edition can be saved locally. After actual provider completion, submit `materialize_edition` using the returned ID. Review and approve that edition in Newsroom yourself. Then use `generate_voice` with its `edition_id`, exact `version`, `checksum`, supported `model` and `voice`. After real audio materializes, use `verify_script` with the `edition_id` and returned generation ID. The exact edition verification proposal and dispatch share the same verbatim word-timing plan, including the audio and revision checksums. Outdated proposals are rejected before dispatch; create a fresh proposal instead of replaying an uncertain request. Check the edition job status to receive real generated audio, transcript and claim screen artifacts. Repeat the workflow for other approved editions. Human listening and source accuracy remain independent requirements.

## API

- `GET /api/v1/agent/editorial-tools`: strict tool contracts and provider readiness.
- `POST /api/v1/agent/sessions`, `GET /api/v1/agent/sessions`, `GET /api/v1/agent/sessions/{id}`.
- `POST /api/v1/agent/sessions/{id}/messages`: instruction and optional typed calls, or `planner: "sarvam"`.
- `GET /api/v1/agent/sessions/{id}/operations`.
- `POST /api/v1/agent/operations/{id}/approve`: exact checksum, explicit approval, optional provider-credit attestations.
- `POST /api/v1/agent/operations/{id}/cancel`: cancel proposal, or explicit exact linked job cancellation.
- `POST /api/v1/agent/operations/{id}/materialize-plan`: strictly parse a completed Sarvam planning output; create new unapproved tool proposals.

Sessions and operations are private, bounded and persisted. The audit stores only actual instruction, typed proposals, approvals, status, output and failure metadata, not hidden thought traces. Raw provider completion assets follow the shared foundation storage policy; malformed/invalid plans are rejected and no arbitrary commands or URLs are accepted.

## Validation boundary

Tests exercise actual workspace ownership, media checksum/DSP, approval and cancellation gates, audit integrity and the multilingual translation → generation → transcription → verification pipeline using isolated mocked HTTP transport. This validates service integration, not live provider access, speech quality, or human editorial approval. No live requests or credits were used.
