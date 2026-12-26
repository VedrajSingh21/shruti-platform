"""Allowlisted research tools, scoped to the authenticated local account.

Tools read actual records, not UI fixtures. They do not know how to call an external
provider, publish data, mutate audio, or verify a human judgment.
"""

from __future__ import annotations

import json
from typing import Any

from ..acoustic_model import inspect_signal, model_info
from ..audio import SLOT, get_audio, reviewed_breaths
from ..catalog import CASES, case_assertions
from ..comparison import compare_audio
from ..db import digest, dumps
from ..debugger import diagnose_pair, ledger_diagnostics, paired_evidence
from ..hub import VALIDATION_SLOT, manifest
from ..normalize import screen
from ..research import owned_pair, readiness, summary
from ..stress import analyze_series

TOOLS: dict[str, str] = {
    "workspace_inventory": "Read owned inventory, missing metadata and bounded resource choices.",
    "server_readiness": "Read actual runtime readiness and reserved free-credit limits; no API call.",
    "dataset_integrity": "Validate owned WAV bytes against PCM metadata and stored SHA-256.",
    "recording_integrity": "Verify WAV digest and retrieve stored acoustic measurements.",
    "signal_inference": "Run original local Shruti Signal weights on one verified WAV.",
    "acoustic_comparison": "Compute measured differences without a quality score.",
    "series_measurement": "Compute descriptive repeated-recording variation and review counts.",
    "typed_screen": "Screen the explicitly provided fictional transcript against typed assertions.",
    "evidence_ledger": "Read actual run stages, independent review outcomes and control counts.",
    "controlled_variant_search": "Evaluate candidate script variants; propose a checked local draft.",
}


class ToolContext:
    def __init__(self, request, user: dict[str, Any]):
        self.request = request
        self.user = user
        self.db = request.app.state.db
        self.owner = user["id"]

    def inventory(self):
        with self.db.connect() as c:
            counts = {
                key: c.execute(
                    f"SELECT count(*) FROM {table} WHERE owner=?", (self.owner,)
                ).fetchone()[0]
                for key, table in (
                    ("datasets", "datasets"),
                    ("recordings", "audio"),
                    ("profiles", "profiles"),
                    ("experiments", "experiments"),
                )
            }
            datasets = [
                dict(r)
                for r in c.execute(
                    "SELECT d.id,d.name,d.version,count(a.id) AS samples FROM datasets d LEFT JOIN audio a ON a.dataset=d.id AND a.owner=d.owner WHERE d.owner=? GROUP BY d.id ORDER BY d.created DESC,d.id LIMIT 25",
                    (self.owner,),
                )
            ]
            samples = []
            missing = clipping = unattested = 0
            for row in c.execute(
                "SELECT id,digest,report FROM audio WHERE owner=? ORDER BY created DESC,id",
                (self.owner,),
            ):
                r = json.loads(row["report"])
                missing += not bool(r.get("transcript", "").strip())
                clipping += bool(r.get("metrics", {}).get("clippingEvents", 0))
                unattested += not bool(r.get("rightsAttested", False))
                if len(samples) < 32:
                    samples.append(
                        {
                            "id": row["id"],
                            "title": r["title"],
                            "sha256": row["digest"],
                            "source_type": r["sourceType"],
                            "duration_ms": r["durationMs"],
                        }
                    )
        return {
            "counts": counts,
            "datasets": datasets,
            "recordings": samples,
            "metadata_flags": {
                "missing_transcripts": missing,
                "clipped_recordings": clipping,
                "missing_rights_attestations": unattested,
            },
            "selection_lists_bounded": True,
        }

    def ready(self):
        return readiness(self.request, self.user)

    def dataset(self, did):
        if not VALIDATION_SLOT.acquire(False):
            raise ValueError("A dataset validation is already in progress.")
        try:
            with self.db.connect() as c:
                result = manifest(c, self.owner, did, verify=True)
            invalid = {
                "checksum_mismatch",
                "invalid_pcm",
                "pcm_metadata_mismatch",
                "duplicate_checksum",
            }
            return {
                "dataset": result["dataset"],
                "checked_recordings": len(result["samples"]),
                "manifest_sha256": digest(dumps(result)),
                "integrity_passed": not any(
                    x["issue"] in invalid for x in result["issues"]
                ),
                "issues": result["issues"],
                "scope": result["scope"],
                "sample_refs": [
                    {"id": x["id"], "sha256": x["sha256"]} for x in result["samples"]
                ],
            }
        finally:
            VALIDATION_SLOT.release()

    def check_recording(self, sid):
        a, m = get_audio(self.db, self.owner, sid)
        raw = get_audio(self.db, self.owner, sid, raw=True)
        actual = digest(raw)
        if actual != a["checksumSha256"]:
            raise ValueError(
                "Stored audio checksum mismatch; no acoustic conclusion can be made."
            )
        return {
            "id": sid,
            "audio_sha256": actual,
            "title": a["title"],
            "source_type": a["sourceType"],
            "language": a["language"],
            "duration_seconds": m["duration_seconds"],
            "sample_rate": m["sample_rate"],
            "channels": m["channels"],
            "metrics": m["metrics"],
            "candidate_breath_count": len(m["breath_candidates"]),
            "self_attested_breath_reviews": len(reviewed_breaths(a)),
            "analysis_version": m["version"],
            "warnings": m["warnings"],
            "scope": "Stored measurements bound to verified WAV digest. Candidate breaths remain unconfirmed.",
        }

    def signal(self, sid):
        # No raw WAV or model input is returned; only a measured model summary.
        a, _ = get_audio(self.db, self.owner, sid)
        raw = get_audio(self.db, self.owner, sid, raw=True)
        if digest(raw) != a["checksumSha256"]:
            raise ValueError("Audio integrity check failed.")
        if not SLOT.acquire(False):
            raise ValueError("A local analysis is already in progress.")
        try:
            r = inspect_signal(raw)
        finally:
            SLOT.release()
        info = model_info()
        return {
            k: r[k]
            for k in (
                "model_id",
                "model_sha256",
                "audio_sha256",
                "window_ms",
                "total_full_windows",
                "evaluated_windows",
                "counts",
                "warnings",
            )
        } | {
            "recording_id": sid,
            "scope": info["scope"],
            "calibration": info["evaluation"]["held_out"],
        }

    def comparison(self, ids):
        a, ma = get_audio(self.db, self.owner, ids[0])
        b, mb = get_audio(self.db, self.owner, ids[1])
        if a["checksumSha256"] == b["checksumSha256"]:
            raise ValueError(
                "Identical recordings cannot form an independent comparison."
            )
        result = compare_audio(
            ma,
            mb,
            left_annotations=reviewed_breaths(a),
            right_annotations=reviewed_breaths(b),
            left_label=a["title"],
            right_label=b["title"],
            context={
                "left_sha256": a["checksumSha256"],
                "right_sha256": b["checksumSha256"],
            },
        )
        # Conditions affect interpretation, not an automated quality verdict.
        return {
            "sample_ids": ids,
            "comparison": result,
            "conditions": {
                "source_matches": a["sourceType"] == b["sourceType"],
                "language_matches": a["language"] == b["language"],
                "sample_rate_matches": a["sampleRateHz"] == b["sampleRateHz"],
                "channel_count_matches": a["channels"] == b["channels"],
            },
            "scope": "Descriptive comparison, not a naturalness, identity or speech-failure verdict.",
        }

    def series(self, ids):
        items = []
        for sid in ids:
            self.check_recording(sid)
            a, m = get_audio(self.db, self.owner, sid)
            items.append(
                {
                    "id": sid,
                    "source": {
                        "human_reference": "human",
                        "ai_generated": "synthetic",
                    }.get(a["sourceType"], "unknown"),
                    "sha256": a["checksumSha256"],
                    "name": a["title"],
                    "analysis": m,
                    "annotations": reviewed_breaths(a),
                }
            )
        return {
            "sample_ids": ids,
            "series": analyze_series(items, name="Agent-selected descriptive series"),
            "scope": "Actual saved recordings; no causal or statistical significance claim.",
        }

    def typed(self, case_id, transcript):
        case = next((c for c in CASES if c["id"] == case_id), None)
        if not case:
            raise LookupError("Benchmark case unavailable.")
        return {
            "case_id": case_id,
            "screen": screen(transcript, case_assertions(case)).model_dump(mode="json"),
            "scope": "Manually supplied fictional text; not generated audio, ASR or human evidence.",
        }

    def evidence(self):
        with self.db.connect() as c:
            c.execute("BEGIN")
            pair_rows = c.execute(
                "SELECT id,report,input FROM experiments WHERE owner=? AND kind='pair' ORDER BY created DESC,id",
                (self.owner,),
            ).fetchall()
            outcomes = {k: 0 for k in ("A", "B", "C", "D", "unresolved")}
            stage_counts = {}
            pending = []
            root_eligible = {}
            for row in pair_rows:
                s = summary(c, row["id"])
                outcomes[s["matched_outcome"]] += 1
                report = json.loads(row["report"])
                linked = c.execute(
                    "SELECT root,idx FROM confirmation_links WHERE experiment=?",
                    (row["id"],),
                ).fetchone()
                repeat_count = c.execute(
                    "SELECT count(*) FROM confirmation_links WHERE root=?", (row["id"],)
                ).fetchone()[0]
                incomplete_repeats = any(
                    summary(c, x["experiment"])["matched_outcome"] == "unresolved"
                    for x in c.execute(
                        "SELECT experiment FROM confirmation_links WHERE root=?",
                        (row["id"],),
                    )
                )
                root_id = linked["root"] if linked else row["id"]
                if linked or s["matched_outcome"] == "B":
                    if root_id not in root_eligible:
                        root_row = owned_pair(c, self.owner, root_id) if linked else row
                        root_eligible[root_id] = (
                            paired_evidence(c, self.owner, root_row)[
                                "eligible_matched_outcome"
                            ]
                            == "B"
                        )
                if s["identical_clip_digests"] and s["matched_outcome"] in ("B", "C"):
                    action = "resolve_conflicting_duplicate_audio"
                elif root_eligible.get(root_id) is False and (
                    linked or s["matched_outcome"] == "B"
                ):
                    action = "inspect_ineligible_debugger_case"
                elif (
                    not linked
                    and s["matched_outcome"] == "B"
                    and repeat_count < 5
                    and not incomplete_repeats
                ):
                    action = "prepare_confirmation_repeat"
                elif s["clips_saved"] == 2 and s["matched_outcome"] == "unresolved":
                    judgments = [
                        o["judgment"]
                        for o in s["observations"].values()
                        if o.get("judgment")
                    ]
                    if len(judgments) == 2:
                        action = "review_unresolved_result"
                    else:
                        action = (
                            "await_independent_listener"
                            if s["reviewer_claimed"]
                            else "invite_independent_listener"
                        )
                elif (
                    not s["run_count"]
                    and not report.get("results")
                    and report.get("execution_state") is None
                ):
                    action = "review_exact_draft"
                elif s["matched_outcome"] != "unresolved":
                    action = "resolved"
                else:
                    action = "inspect_incomplete_ledger"
                stage_counts[action] = stage_counts.get(action, 0) + 1
                if action != "resolved":
                    pending.append(
                        {
                            "experiment_id": row["id"],
                            "next": action,
                            "clips_saved": s["clips_saved"],
                            "matched_outcome": s["matched_outcome"],
                            "repeat_count": repeat_count,
                            "confirmation_root": linked["root"]
                            if linked
                            else row["id"],
                        }
                    )
            controls = {
                "correct_resolved": 0,
                "incorrect_resolved": 0,
                "false_alarms": 0,
                "missed_errors": 0,
                "unresolved": 0,
            }
            for row in c.execute(
                "SELECT report FROM experiments WHERE owner=? AND kind='control'",
                (self.owner,),
            ):
                r = json.loads(row["report"])
                status = (r.get("screen") or {}).get("status")
                if status not in ("automated_pass", "suspected_mismatch"):
                    controls["unresolved"] += 1
                elif r["truth"] == "correct":
                    controls["correct_resolved"] += 1
                    controls["false_alarms"] += status == "suspected_mismatch"
                else:
                    controls["incorrect_resolved"] += 1
                    controls["missed_errors"] += status == "automated_pass"
            # Screen versus confirmation denominators are kept distinct.
            confirmation = []
            for row in c.execute(
                "SELECT DISTINCT l.root FROM confirmation_links l JOIN experiments e ON e.id=l.root WHERE e.owner=?",
                (self.owner,),
            ):
                result = diagnose_pair(c, self.owner, row["root"])["confirmation"]
                confirmation.append(
                    {
                        "root": row["root"],
                        "drafts": result["repeat_count"],
                        "outcomes": result["outcomes"],
                        "baseline_failures": result["baseline_failures"],
                        "variant_failures": result["variant_failures"],
                        "threshold_reached": result["threshold_reached"],
                    }
                )
            diagnostics = ledger_diagnostics(c, self.owner, pair_rows)
        return {
            "paired_records": len(pair_rows),
            "outcomes_all_pairs": outcomes,
            "action_counts": stage_counts,
            "pending": pending[:30],
            "confirmations": confirmation,
            "asr_controls": controls,
            "debugger": diagnostics,
            "scope": "Raw recorded pair outcomes are separate from byte-verified eligible confirmation counts. Metadata-only diagnostic labels need case inspection. Unresolved cases and drafts are not findings.",
        }

    def variant(self, case_id, representation):
        case = next((c for c in CASES if c["id"] == case_id), None)
        if not case:
            raise LookupError("Benchmark case unavailable.")
        variants = case.get("variants", {})
        if not variants:
            raise ValueError("This case has no controlled variant.")
        if representation and representation not in variants:
            raise ValueError("Requested representation is not in the selected case.")
        rules = case_assertions(case)
        baseline = case["inputText"]
        baseline_screen = screen(baseline, rules).model_dump(mode="json")
        candidates = []
        for key, text in variants.items():
            if not text.strip() or text.strip() == baseline.strip():
                continue
            result = screen(text, rules).model_dump(mode="json")
            candidates.append({"representation": key, "text": text, "screen": result})
        if not candidates:
            raise ValueError("No distinct candidate variants.")
        chosen = (
            next((c for c in candidates if c["representation"] == representation), None)
            if representation
            else next(
                (c for c in candidates if c["screen"]["status"] == "automated_pass"),
                candidates[0],
            )
        )
        if not chosen:
            raise ValueError("Requested variant is not distinct.")
        payload = {
            "baseline": baseline,
            "variant": chosen["text"],
            "language": "hi-IN",
            "expression": "neutral",
            "pace": 1.0,
            "model": "sarvam-latest",
            "case_id": case_id,
            "assertions": [a.model_dump(mode="json") for a in rules],
            "script_screens": {
                "baseline": baseline_screen,
                "variant": chosen["screen"],
            },
        }
        return {
            "case_id": case_id,
            "representation": chosen["representation"],
            "candidate_checks": [
                {"representation": c["representation"], "status": c["screen"]["status"]}
                for c in candidates
            ],
            "proposal": payload,
            "draft_checksum": "sha256:" + digest(dumps(payload)),
            "scope": "Original fictional draft. Automatic written checks are only a screening signal; independent text review is required before any provider calls.",
        }
