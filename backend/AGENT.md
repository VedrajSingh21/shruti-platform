# Shruti Research Agent v1

**Type:** an original bounded, observation-driven tool agent. It does not use an
LLM, hosted model, or paid AI service. The agent uses the existing acoustic DSP
engine, original CPU-trained Shruti Signal model, dataset store, typed
normalizer and private research ledger. The agent runs through the existing Next.js proxy and standalone CLI. No frontend redesign or provider API key is needed.

## Why an agent?

A generic language model would not independently establish whether speech was
correct or whether a candidate was a real breath. Shruti's agent instead
selects tools that produce actual evidence, verifies source digests, compares
measured features and identifies the next missing research step. It never
generates accuracy scores or human judgments.

## Architecture

```text
  authenticated Studio API / local CLI
                |
     constrained goal router
                |
       bounded research policy
        observe -> choose -> run
                |
   allowlisted, account-scoped tools
    | datasets | DSP | Signal model |
    | typed checks | evidence ledger |
                |
       private audit + SHA-256
                |
   optional exact-checksum approval
    -> save one private pair draft
```

The router accepts a structured goal or a limited vocabulary of ordinary
requests (e.g. `audit my workspace`, `validate the dataset`). Ambiguous or
unsupported requests return concrete choices, not fabricated answers. Missing
recording or dataset IDs trigger an actual inventory lookup; if multiple
choices exist, the agent asks the researcher to select them. Each successful
tool returns its observation, measured execution time and canonical SHA-256.
A blocked tool stops the policy. The agent never exposes an arbitrary SQL,
network, shell, file, provider, deletion or publishing tool.

## Supported goals

| Goal | Actual operation |
| --- | --- |
| `workspace_audit` | Read owned inventory, metadata flags, runtime readiness and existing evidence. |
| `validate_dataset` | Revalidate original PCM bytes, SHA-256, metadata and technical flags. |
| `inspect_recording` | Verify WAV digest, load stored measurements and execute Shruti Signal locally. |
| `compare_recordings` | Check two distinct recording digests, compute actual signed deltas and condition differences. |
| `measure_variability` | Verify 2–32 selected recordings and compute descriptive statistics and review observations. |
| `screen_transcript` | Check fictional written text against a specific typed benchmark case. |
| `review_evidence` | Review recorded paired outcomes, debugger disagreement labels, eligible confirmation denominators and ASR-only controls. |
| `next_experiment` | Prioritize missing review, interrupted reservation, conflicting identical audio, blind listening or confirmation from the current ledger. |
| `prepare_pair` | Explore actual typed draft variants, prefer a written-screen match, and return a checksum-bound proposal. |

A goal may use multiple tools. The default budget is eight steps, maximum ten.
Full results are at most 512 KiB and capped at 200 agent runs per account. No
external inference is invoked. The acoustic model's original held-out result
is for artificial non-speech calibration only.

## Run it (Windows)

Start the existing application from the repo root, using local account mode
for the CLI. Install dependencies via [the quickstart](../docs/QUICKSTART.md) first; npm commands target `frontend/`. Use the same local account you use in Studio; do not reuse your GitHub password.

```powershell
.\.venv\Scripts\python.exe backend\launch.py --local-account
```

In a second terminal, run the agent. The password is requested through the
hidden local terminal prompt. If email OTP is configured, the CLI also asks for the code at a private hidden prompt. No user or provider credential is included in
the agent audit.

```powershell
.\.venv\Scripts\python.exe backend\agent_cli.py --tools
.\.venv\Scripts\python.exe backend\agent_cli.py --task "audit my workspace"
.\.venv\Scripts\python.exe backend\agent_cli.py --goal next_experiment
.\.venv\Scripts\python.exe backend\agent_cli.py --goal prepare_pair --case-id P01
```

After a real recording exists, use its actual ID from the workspace:

```powershell
.\.venv\Scripts\python.exe backend\agent_cli.py --goal inspect_recording --sample-id RECORDING_ID
.\.venv\Scripts\python.exe backend\agent_cli.py --goal compare_recordings --sample-id LEFT_ID --sample-id RIGHT_ID
.\.venv\Scripts\python.exe backend\agent_cli.py --goal validate_dataset --dataset-id DATASET_ID
.\.venv\Scripts\python.exe backend\agent_cli.py --list
.\.venv\Scripts\python.exe backend\agent_cli.py --run-id AGENT_RUN_ID
```

The CLI prints the complete JSON result. For a run that includes a proposed
pair, use the actual agent run ID and exact `proposal.approval_checksum` from
the result. Approval is explicit and idempotent:

```powershell
.\.venv\Scripts\python.exe backend\agent_cli.py --run-id AGENT_RUN_ID --approve SHA256_APPROVAL_CHECKSUM
```

Typing APPLY at the local prompt saves a private draft, or reuses an identical
existing pair. It never starts synthesis or reserves provider credits. Open
Hub → Experiments to review the draft under the [established research process](../docs/RESEARCH.md). A `saved_draft` receipt with `provider_calls: 0` is the expected successful result.

The CLI supports an exact loopback origin via `--server`, defaulting to
`http://localhost:3000`. It never sends local passwords elsewhere. With
Google or GitHub OAuth instead of local accounts, use the authenticated same-origin API
from the existing signed-in Studio rather than extracting HTTP-only cookies.

## API integration

All private requests require an authenticated Shruti session. Writes also
require the configured exact Origin and `X-Shruti-Request: 1`. Existing Next
rewrites proxy these endpoints. The new Research Agent screen is available through the dashboard and Hub workspace links. The CLI and API remain available.

| Method/path | Purpose |
| --- | --- |
| GET /api/v1/agent/tools | Public capability metadata |
| POST /api/v1/agent/runs | Run a supported goal; save exact private audit |
| GET /api/v1/agent/runs | List current account's audit summaries |
| GET /api/v1/agent/runs/{id} | Retrieve exact evidence trace and audit SHA-256 |
| POST /api/v1/agent/runs/{id}/apply | Apply only an approved exact private draft proposal |

Example request body (from an existing authenticated origin):

```json
{"goal":"prepare_pair","case_id":"P01","max_steps":8}
```

Example apply body (use returned checksum, not this placeholder):

```json
{"approval_checksum":"sha256:<exact-returned-digest>","confirm":true}
```

The v3 agent audit is retained under the additive v4 infrastructure and v5 authentication migrations. Existing data is preserved; hosted accounts require a fresh OTP-verified session. Back up before upgrading; see the [operator checklist](README.md#operator-checklist-and-recovery). The agent result is immutable, account-scoped and
digest-checked, while the separate application receipt records the one local
draft ID. Retry cannot create duplicate drafts or trigger provider calls.
Actual provider use remains with the separate reviewed and quota-gated
research workflow. No autonomous public sharing, authentication setup or API
key handling is part of this agent.

## Verification and limitations

The regression tests exercise the actual API, empty versus populated
workspace decisions, ambiguous goal handling, real artificial calibration
WAVs, local model inference, comparison deltas, written checks, corrupt
audio rejection, owner isolation, step budgets, exact draft approval,
idempotency and persisted audit tamper detection. Provider reservations remain
zero. This validates engineering behavior, not production speech or breath
quality, LLM reasoning, or actual live Sarvam access.

The `review_evidence` tool emits metadata-only debugger case labels, including possible checker/ASR disagreement, independent listener failure and unreconciled identical audio. Use `/api/v1/debugger/cases/{id}/export` to verify exact audio bytes and inspect an actionable controlled case. It does not infer a model's internal cause or authorize new synthesis.
