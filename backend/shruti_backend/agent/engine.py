"""Bounded, observation-driven research planner and executor.

This agent is intentionally a deterministic tool agent, not an LLM or a chatbot.
Its policy chooses the next tool from observed workspace state and stops when a
required input, human action, or authorization is missing.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from typing import Any

from ..db import digest, dumps, ident, now
from .contracts import DESCRIPTIONS, VERSION, RunInput, route
from .tools import ToolContext


class StopRun(Exception):
    def __init__(self, status, message):
        self.status = status
        self.message = message


class Agent:
    def __init__(self, context: ToolContext, request: RunInput):
        self.context = context
        self.request = request
        self.run_id = ident()
        self.trace = []
        self.findings = []
        self.next_actions = []
        self.proposal = None

    def tool(self, name: str, fn: Callable[[], Any]):
        if len(self.trace) >= self.request.max_steps:
            raise StopRun("blocked", "The configured tool-step budget was exhausted.")
        start = time.monotonic()
        try:
            result = fn()
            self.trace.append(
                {
                    "step": len(self.trace) + 1,
                    "tool": name,
                    "status": "ok",
                    "elapsed_ms": round((time.monotonic() - start) * 1000),
                    "observation_sha256": digest(dumps(result)),
                    "observation": result,
                }
            )
            return result
        except LookupError:
            message = "The requested resource is unavailable to this account."
        except ValueError as e:
            message = str(e)
        except Exception:
            message = "The local tool could not complete safely."
        self.trace.append(
            {
                "step": len(self.trace) + 1,
                "tool": name,
                "status": "blocked",
                "elapsed_ms": round((time.monotonic() - start) * 1000),
                "error": message,
            }
        )
        raise StopRun("blocked", message)

    def finding(self, text, status="observed"):
        self.findings.append({"status": status, "text": text, "step": len(self.trace)})

    def action(self, label, tool=None, reference=None):
        # Recommendations are not actions performed by the agent.
        self.next_actions.append(
            {"action": label, "target": tool, "reference": reference}
        )

    def inventory(self):
        return self.tool("workspace_inventory", self.context.inventory)

    def select_dataset(self):
        if self.request.dataset_id:
            return self.request.dataset_id
        inv = self.inventory()
        if inv["counts"]["datasets"] == 1:
            return inv["datasets"][0]["id"]
        if not inv["counts"]["datasets"]:
            self.action(
                "Create a private dataset and add consenting recordings.", "Shruti Hub"
            )
            raise StopRun("needs_input", "No private dataset is available.")
        self.action("Select a dataset ID from the returned inventory.", "Shruti Hub")
        raise StopRun(
            "needs_input", "Multiple datasets exist; choose the exact dataset ID."
        )

    def select_samples(self, minimum, maximum):
        chosen = self.request.sample_ids
        if chosen:
            if len(set(chosen)) != len(chosen) or not minimum <= len(chosen) <= maximum:
                raise StopRun(
                    "needs_input",
                    f"Choose {minimum}–{maximum} distinct saved recording IDs.",
                )
            return chosen
        inv = self.inventory()
        count = inv["counts"]["recordings"]
        if minimum <= count <= maximum and count == minimum:
            return [x["id"] for x in inv["recordings"]]
        self.action(
            "Upload or select the required distinct private recordings.",
            "Voice Anatomy",
        )
        raise StopRun(
            "needs_input",
            f"Choose {minimum}–{maximum} explicit recording IDs; the workspace has {count}.",
        )

    def prepare(self):
        case_id = self.request.case_id
        if not case_id:
            # Choose one canonical public pilot case, not invented data.
            case_id = "P01"
            self.finding(
                "No case selected; using the original fictional installment pilot P01.",
                "selection",
            )
        result = self.tool(
            "controlled_variant_search",
            lambda: self.context.variant(case_id, self.request.representation),
        )
        self.proposal = result["proposal"]
        self.finding(
            "Selected "
            + result["representation"]
            + " for "
            + case_id
            + ". Both exact scripts are in the proposed draft. Written screening is advisory."
        )
        self.action(
            "Approve the exact draft checksum to save it privately; no provider calls are made.",
            "Agent apply",
        )
        self.action(
            "Arrange real independent fluent review before any synthesis.",
            "Voice Studio",
        )
        return "A controlled research draft is ready for exact approval."

    def audit(self):
        inv = self.inventory()
        ready = self.tool("server_readiness", self.context.ready)
        counts = inv["counts"]
        flags = inv["metadata_flags"]
        self.finding(
            f"Workspace contains {counts['datasets']} datasets, {counts['recordings']} recordings, {counts['profiles']} reference profiles and {counts['experiments']} experiment records."
        )
        if not counts["recordings"]:
            self.action(
                "Start with a consenting PCM WAV or a clearly labeled calibration fixture.",
                "Voice Anatomy",
            )
        if not counts["datasets"]:
            self.action(
                "Create a private dataset before collecting a research corpus.",
                "Shruti Hub",
            )
        if flags["missing_transcripts"]:
            self.finding(
                f"{flags['missing_transcripts']} saved recordings lack transcripts.",
                "attention",
            )
        if flags["clipped_recordings"]:
            self.finding(
                f"{flags['clipped_recordings']} recordings contain clipping.",
                "attention",
            )
        if flags["missing_rights_attestations"]:
            self.finding(
                f"{flags['missing_rights_attestations']} recordings lack a rights attestation.",
                "attention",
            )
        if counts["datasets"]:
            self.action(
                "Select a dataset for a raw checksum and PCM integrity validation.",
                "validate_dataset",
            )
        if not ready["can_reserve_pair"]:
            self.finding(
                "A reviewed live pair cannot currently be reserved for this account. Configuration/credit state must be checked privately.",
                "attention",
            )
        if counts["experiments"]:
            result = self.tool("evidence_ledger", self.context.evidence)
            self.finding(
                f"{result['paired_records']} pair records exist; {result['outcomes_all_pairs']['unresolved']} are unresolved. Drafts and unresolved evidence are not speech findings."
            )
        return "Account-scoped workspace audit completed."

    def dataset(self):
        did = self.select_dataset()
        result = self.tool("dataset_integrity", lambda: self.context.dataset(did))
        self.finding(
            f"Checked actual PCM and SHA-256 for {result['checked_recordings']} recording(s) in dataset version {result['dataset']['version']}."
        )
        if not result["integrity_passed"]:
            self.finding(
                "One or more integrity failures were detected; do not use this dataset as a validated reference.",
                "attention",
            )
            self.action(
                "Resolve the flagged private records and rerun validation.",
                "Shruti Hub",
                did,
            )
        elif result["issues"]:
            self.finding(
                f"{len(result['issues'])} technical/metadata flags remain; integrity passing does not prove speech correctness or rights.",
                "attention",
            )
            self.action(
                "Resolve relevant metadata and recording-quality flags.",
                "Shruti Hub",
                did,
            )
        elif not result["checked_recordings"]:
            self.action(
                "Add actual recordings before freezing a version.", "Shruti Hub", did
            )
        else:
            self.action(
                "Review consent and freeze a private immutable manifest if appropriate.",
                "Shruti Hub",
                did,
            )
        return "Dataset integrity audit completed; no data was changed."

    def inspect(self):
        sid = self.select_samples(1, 1)[0]
        a = self.tool("recording_integrity", lambda: self.context.check_recording(sid))
        self.finding(
            f"Verified the original WAV digest; duration {a['duration_seconds']} s at {a['sample_rate']} Hz."
        )
        if a["metrics"]["clipping_ratio"] > 0:
            self.finding(
                "Clipping was measured; use caution when interpreting acoustic features.",
                "attention",
            )
        result = self.tool("signal_inference", lambda: self.context.signal(sid))
        self.finding(
            f"Shruti Signal evaluated {result['evaluated_windows']} of {result['total_full_windows']} full windows. Its labels describe artificial calibration patterns, not verified speech or breathing."
        )
        if result["counts"].get("unresolved", 0):
            self.action(
                "Listen to unresolved or noise-like intervals before drawing a conclusion.",
                "Voice Anatomy",
                sid,
            )
        self.action(
            "Inspect actual candidate regions and record only genuine human observations.",
            "Voice Anatomy",
            sid,
        )
        return "Recording integrity, measured acoustics and local model inference completed."

    def compare(self):
        ids = self.select_samples(2, 2)
        a = self.tool(
            "recording_integrity", lambda: self.context.check_recording(ids[0])
        )
        b = self.tool(
            "recording_integrity", lambda: self.context.check_recording(ids[1])
        )
        if a["audio_sha256"] == b["audio_sha256"]:
            raise StopRun("blocked", "Selected recordings have identical audio bytes.")
        result = self.tool("acoustic_comparison", lambda: self.context.comparison(ids))
        self.finding(
            "Measured signed differences using the exact verified source recordings."
        )
        mismatched = [k for k, v in result["conditions"].items() if not v]
        if mismatched:
            self.finding(
                "Recording conditions differ ("
                + ", ".join(mismatched)
                + "); these differences do not establish a causal model defect.",
                "attention",
            )
        self.action(
            "Listen independently and keep matched wording/settings before generalizing.",
            "Comparison Lab",
        )
        return "Measured comparison completed."

    def series(self):
        ids = self.select_samples(2, 32)
        result = self.tool("series_measurement", lambda: self.context.series(ids))
        self.finding(
            f"Computed descriptive variation over {len(result['sample_ids'])} selected recordings."
        )
        self.action(
            "Review the reported sources, duplicates, unresolved intervals and conditions before making research claims.",
            "Voice Stress Lab",
        )
        return "Repeated-recording measurements completed."

    def typed(self):
        r = self.request
        if not r.case_id or not r.transcript or not r.fictional_only:
            self.action(
                "Choose a benchmark case and supply fictional transcript text with explicit fictional-data confirmation.",
                "Voice Stress Lab",
            )
            raise StopRun(
                "needs_input",
                "A case ID, transcript and fictional-only attestation are required.",
            )
        result = self.tool(
            "typed_screen", lambda: self.context.typed(r.case_id, r.transcript)
        )
        self.finding(
            "Typed screen: "
            + result["screen"]["status"]
            + ". This checks text, not actual speech correctness."
        )
        self.action(
            "Use an independent listener for real audio evidence.", "Voice Stress Lab"
        )
        return "Conservative written-text screening completed."

    def evidence(self):
        result = self.tool("evidence_ledger", self.context.evidence)
        self.finding(
            f"Found {result['paired_records']} actual draft or pair records; {result['outcomes_all_pairs']['unresolved']} have unresolved recorded listener outcomes. Raw judgments require integrity verification."
        )
        for case in result["debugger"]["notable_cases"][:5]:
            self.finding(
                f"Debugger case {case['experiment_id']}: {', '.join(case['classifications'])}. Metadata-only; inspect the private debugger export for byte-verified evidence.",
                "attention",
            )
            self.action(
                "Export the private controlled case; compare listener and automated evidence before drawing conclusions.",
                "Experiment Repository",
                case["experiment_id"],
            )
        for row in result["confirmations"]:
            if row["threshold_reached"] is None:
                self.finding(
                    f"Confirmation {row['root']} has {row['drafts']}/5 drafts; the threshold is not yet evaluable.",
                    "attention",
                )
            else:
                self.finding(
                    f"Confirmation {row['root']}: baseline failures {row['baseline_failures']}, variant failures {row['variant_failures']}; descriptive threshold {'reached' if row['threshold_reached'] else 'not reached'}."
                )
        if result["pending"]:
            self.action(
                "Inspect the next outstanding research record.",
                "Hub → Experiments",
                result["pending"][0]["experiment_id"],
            )
        if not result["paired_records"]:
            self.action(
                "Prepare one fictional controlled pair before generating any evidence.",
                "prepare_pair",
            )
        return "Evidence review completed; no human observations were inferred."

    def next_experiment(self):
        inv = self.inventory()
        ready = self.tool("server_readiness", self.context.ready)
        ledger = self.tool("evidence_ledger", self.context.evidence)
        priorities = [
            "resolve_conflicting_duplicate_audio",
            "inspect_ineligible_debugger_case",
            "inspect_incomplete_ledger",
            "invite_independent_listener",
            "await_independent_listener",
            "review_unresolved_result",
            "prepare_confirmation_repeat",
            "review_exact_draft",
        ]
        pending = sorted(
            ledger["pending"],
            key=lambda r: (
                priorities.index(r["next"])
                if r["next"] in priorities
                else len(priorities)
            ),
        )
        if pending:
            item = pending[0]
            kind = item["next"]
            desc = {
                "resolve_conflicting_duplicate_audio": "Identical saved audio has conflicting listener judgments. Inspect the private debugger case; resolve before confirming or spending new credits.",
                "inspect_ineligible_debugger_case": "The original case is ineligible for confirmation. Inspect its private debugger evidence before any new provider request.",
                "inspect_incomplete_ledger": "Inspect incomplete or legacy reservations; do not retry automatically.",
                "invite_independent_listener": "Invite a distinct consenting reviewer to both saved clips.",
                "await_independent_listener": "Wait for both independent heard statements and judgments.",
                "review_unresolved_result": "Keep the outcome unresolved; review actual evidence rather than inventing a judgment.",
                "prepare_confirmation_repeat": "Create one fresh confirmation draft from the original screening pair using the existing research controls.",
                "review_exact_draft": "Arrange independent fluent text review of the exact saved scripts and settings.",
            }[kind]
            self.action(desc, "Hub → Experiments", item["experiment_id"])
            if (
                kind in {"prepare_confirmation_repeat", "review_exact_draft"}
                and not ready["can_reserve_pair"]
            ):
                self.finding(
                    "Live reservation is not currently available; do not spend or bypass the gate.",
                    "attention",
                )
            return "Prioritized the next step from actual ledger state."
        if ledger["paired_records"]:
            self.action(
                "Review the measured outcome counts and choose a new fictional case if needed.",
                "review_evidence",
            )
            return "No actionable unfinished pair was found. Choose the next research question deliberately."
        if not inv["counts"]["recordings"]:
            self.action(
                "Collect one consenting human reference and store it privately.",
                "Voice Anatomy",
            )
        # With no existing pair, search actual public draft variants; still only a proposal.
        return self.prepare()

    def execute(self):
        goal, options = route(self.request)
        status = "complete"
        if not goal:
            status = "needs_input"
            message = "Choose one supported research goal; no tool was run."
            self.next_actions = [
                {"action": DESCRIPTIONS[g], "target": g, "reference": None}
                for g in options
            ]
        else:
            handlers = {
                "workspace_audit": self.audit,
                "validate_dataset": self.dataset,
                "inspect_recording": self.inspect,
                "compare_recordings": self.compare,
                "measure_variability": self.series,
                "screen_transcript": self.typed,
                "review_evidence": self.evidence,
                "next_experiment": self.next_experiment,
                "prepare_pair": self.prepare,
            }
            try:
                message = handlers[goal]()
            except StopRun as e:
                status = e.status
                message = e.message
        proposal = None
        if self.proposal and status == "complete":
            body = {"operation": "save_local_pair_draft", "payload": self.proposal}
            proposal = {
                **body,
                "approval_checksum": "sha256:" + digest(dumps(body)),
                "requires_explicit_confirmation": True,
            }
        return {
            "id": self.run_id,
            "agent": VERSION,
            "goal": goal,
            "status": status,
            "summary": message,
            "created": now(),
            "findings": self.findings,
            "next_actions": self.next_actions,
            "trace": self.trace,
            "steps_used": len(self.trace),
            "step_limit": self.request.max_steps,
            "proposal": proposal,
            "provider_calls": 0,
            "policy": "Deterministic local tool agent. No LLM, shell, arbitrary network, deletion, public publication, provider execution or fabricated human judgments.",
        }
