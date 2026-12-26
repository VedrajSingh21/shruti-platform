"""Read-only, evidence-led speech diagnostics.

A saved TTS/ASR observation is not a model bug. Keep the exact experiment,
provider-stage evidence, typed checks and independent listener attestations
separate. Never call a provider or infer a fresh human judgment here.
"""

from __future__ import annotations

import json
import threading
from collections import Counter
from difflib import SequenceMatcher

from fastapi import HTTPException

from .catalog import CASES
from .db import digest, dumps
from .research import owned_pair, status_for_runs, summary

ROLES = ("baseline", "variant")
PASS = "human_verified_pass"
FAIL = "human_confirmed_speech_failure"
DEBUG_SLOT = threading.BoundedSemaphore(1)


def classify_role(run, judgment, integrity):
    """Classify evidence, not the actual underlying cause of a speech error."""
    if not run:
        return "draft_only"
    if integrity == "mismatch" or integrity == "missing":
        return "evidence_integrity_problem"
    if integrity not in ("verified", "metadata_only"):
        return "pipeline_incomplete"
    automated = (run.get("automated_screen") or {}).get("status")
    if judgment == FAIL:
        if automated == "automated_pass":
            return "listener_failure_checker_pass"
        return "listener_attested_failure"
    if judgment == PASS:
        if automated == "suspected_mismatch":
            return "listener_pass_checker_mismatch"
        return "listener_attested_pass"
    if automated == "suspected_mismatch":
        return "automated_suspicion_only"
    if run["stage"] != "complete":
        return "pipeline_incomplete"
    return "awaiting_listener_or_unresolved"


def audio_integrity(c, owner, run):
    """Verify the exact stored bytes against both saved digests without exporting audio."""
    if not run or not run.get("sample_id"):
        return "not_saved"
    row = c.execute(
        "SELECT digest,wav FROM audio WHERE owner=? AND id=?", (owner, run["sample_id"])
    ).fetchone()
    if row is None:
        return "missing"
    actual = digest(bytes(row["wav"]))
    return (
        "verified" if actual == row["digest"] == run.get("audio_digest") else "mismatch"
    )


def paired_evidence(c, owner, row, *, verify_bytes=True):
    eid = row["id"]
    draft = json.loads(row["input"])
    review = summary(c, eid)
    report = json.loads(row["report"])
    expected_checksum = "sha256:" + digest(dumps(draft))
    checksum_matches = report.get("checksum") == expected_checksum
    review_matches = (report.get("review_attestation") or {}).get(
        "checksum"
    ) == expected_checksum
    script_checks_pass = all(
        ((draft.get("script_screens") or {}).get(role) or {}).get("status")
        == "automated_pass"
        for role in ROLES
    )
    reservation = c.execute(
        "SELECT tts,asr,created FROM provider_reservations WHERE owner=? AND experiment=?",
        (owner, eid),
    ).fetchone()
    valid_reservation = bool(
        reservation and reservation["tts"] == 2 and reservation["asr"] == 2
    )
    runs = {r["role"]: r for r in status_for_runs(c, eid)}
    observations = []
    for role in ROLES:
        run = runs.get(role)
        listener = review["observations"].get(role, {})
        integrity = (
            audio_integrity(c, owner, run)
            if verify_bytes
            else ("metadata_only" if run and run.get("sample_id") else "not_saved")
        )
        # A lightweight ledger scan explicitly marks integrity as metadata-only.
        label = classify_role(run, listener.get("judgment"), integrity)
        observations.append(
            {
                "role": role,
                "script": draft.get(role),
                "script_screen": (draft.get("script_screens") or {}).get(role),
                "run": run,
                "audio_integrity": integrity,
                "listener": listener or None,
                "classification": label,
            }
        )
    raw_outcome = review["matched_outcome"]
    integrity_ok = all(x["audio_integrity"] == "verified" for x in observations)
    fingerprints = {r["settings_digest"] for r in runs.values()}
    identical_conflict = review["identical_clip_digests"] and raw_outcome in ("B", "C")
    provider_provenance_complete = bool(
        valid_reservation
        and len(runs) == 2
        and len(fingerprints) == 1
        and all(r.get("tts_receipt") for r in runs.values())
    )
    eligible = bool(
        verify_bytes
        and integrity_ok
        and provider_provenance_complete
        and checksum_matches
        and review_matches
        and script_checks_pass
        and draft.get("assertions")
        and raw_outcome in ("A", "B", "C", "D")
        and not identical_conflict
    )
    return {
        "experiment_id": eid,
        "draft_sha256": digest(dumps(draft)),
        "draft_checksum_matches_record": checksum_matches,
        "script_review_checksum_matches": review_matches,
        "written_invariant_screen_passes": script_checks_pass,
        "reservation": dict(reservation) if reservation else None,
        "provider_provenance_complete": provider_provenance_complete,
        "settings_sha256": next(iter(fingerprints)) if len(fingerprints) == 1 else None,
        "order": [r["role"] for r in sorted(runs.values(), key=lambda r: r["ordinal"])],
        "observations": observations,
        "recorded_matched_outcome": raw_outcome,
        "eligible_matched_outcome": raw_outcome if eligible else None,
        "identical_audio_conflicting_judgments": identical_conflict,
        "scope": "Eligibility requires actual byte verification, fixed settings, recorded reviewer and reservation, both written screens passing and resolved listener judgments. Listener results are independent-account attestations, not proof of identity or causal diagnosis.",
    }


def changed_spans(baseline, variant):
    """Character offsets into the exact scripts; not audio alignment or proof of minimality."""
    matcher = SequenceMatcher(None, baseline, variant, autojunk=False)
    return [
        {
            "operation": op,
            "baseline_range": [a, b],
            "variant_range": [x, y],
            "baseline_text": baseline[a:b],
            "variant_text": variant[x:y],
        }
        for op, a, b, x, y in matcher.get_opcodes()
        if op != "equal"
    ]


def known_representation(draft):
    case = next((c for c in CASES if c["id"] == draft.get("case_id")), None)
    if not case or case["inputText"] != draft.get("baseline"):
        return None
    return next(
        (
            key
            for key, value in case.get("variants", {}).items()
            if value == draft.get("variant")
        ),
        None,
    )


def next_step(pair, repeats):
    roles = pair["observations"]
    if all(x["run"] is None for x in roles):
        return (
            "inspect_incomplete_pipeline_no_retry"
            if pair["reservation"]
            else "review_exact_draft"
        )
    if (
        not pair["draft_checksum_matches_record"]
        or not pair["script_review_checksum_matches"]
    ):
        return "review_draft_and_attestation_integrity"
    if pair["identical_audio_conflicting_judgments"]:
        return "reconcile_conflicting_listener_judgments"
    if not pair["written_invariant_screen_passes"]:
        return "review_or_replace_unresolved_written_invariant"
    if any(x["audio_integrity"] in ("missing", "mismatch") for x in roles):
        return "inspect_audio_integrity"
    if any(x["audio_integrity"] != "verified" for x in roles):
        return "inspect_incomplete_pipeline_no_retry"
    if not pair["provider_provenance_complete"]:
        return "inspect_pipeline_provenance_no_retry"
    outcome = pair["eligible_matched_outcome"]
    if outcome is None:
        return "collect_or_reconcile_independent_listening"
    if outcome == "B":
        if repeats["threshold_reached"] is True:
            return "export_reproduced_issue_and_candidate_workaround"
        if repeats["threshold_reached"] is False:
            return "report_unconfirmed_hypothesis"
        if repeats["repeat_count"] >= 5 or repeats["outcomes"]["unresolved"]:
            return "resolve_or_reconcile_existing_repeats"
        return "prepare_reviewed_confirmation_repeat"
    if outcome == "C":
        return "review_inverse_pair_as_separate_hypothesis"
    if outcome == "D":
        return "review_common_script_or_provider_failure_hypothesis"
    if any(x["classification"] == "listener_pass_checker_mismatch" for x in roles):
        return "investigate_asr_or_checker_disagreement"
    return "report_no_listener_attested_error_in_this_pair"


def diagnose_pair(c, owner, eid):
    """Bound concurrent byte verification across private diagnostic reads."""
    if not DEBUG_SLOT.acquire(False):
        raise HTTPException(409, "Speech diagnosis is busy; try again shortly.")
    try:
        return _diagnose_pair(c, owner, eid)
    finally:
        DEBUG_SLOT.release()


def _diagnose_pair(c, owner, eid):
    """Create a private, bounded, reproducible case from one actual owned ledger."""
    row = owned_pair(c, owner, eid)
    draft = json.loads(row["input"])
    pair = paired_evidence(c, owner, row)
    link = c.execute(
        "SELECT root,idx FROM confirmation_links WHERE experiment=?", (eid,)
    ).fetchone()
    root_id = link["root"] if link else eid
    root_row = row if root_id == eid else owned_pair(c, owner, root_id)
    root = pair if root_id == eid else paired_evidence(c, owner, root_row)
    confirmations = []
    for linked in c.execute(
        "SELECT experiment,idx FROM confirmation_links WHERE root=? ORDER BY idx",
        (root_id,),
    ).fetchall():
        candidate = paired_evidence(
            c, owner, owned_pair(c, owner, linked["experiment"])
        )
        expected_order = (
            ["variant", "baseline"] if linked["idx"] % 2 else ["baseline", "variant"]
        )
        comparable = bool(
            candidate["settings_sha256"]
            and candidate["settings_sha256"] == root["settings_sha256"]
            and candidate["draft_sha256"] == root["draft_sha256"]
            and candidate["order"] == expected_order
        )
        confirmations.append(
            {
                "experiment_id": candidate["experiment_id"],
                "index": linked["idx"],
                "draft_sha256": candidate["draft_sha256"],
                "settings_sha256": candidate["settings_sha256"],
                "order": candidate["order"],
                "comparable": comparable,
                "recorded_outcome": candidate["recorded_matched_outcome"],
                "eligible_outcome": candidate["eligible_matched_outcome"]
                if comparable
                else None,
                "audio_integrity": {
                    x["role"]: x["audio_integrity"] for x in candidate["observations"]
                },
            }
        )
    counts = Counter(x["eligible_outcome"] or "unresolved" for x in confirmations)
    counts = {k: counts[k] for k in ("A", "B", "C", "D", "unresolved")}
    evaluable = (
        root["eligible_matched_outcome"] == "B"
        and len(confirmations) == 5
        and counts["unresolved"] == 0
    )
    repeats = {
        "root": root_id,
        "repeat_count": len(confirmations),
        "outcomes": counts,
        "baseline_failures": counts["C"] + counts["D"],
        "variant_failures": counts["B"] + counts["D"],
        "threshold_reached": (
            counts["C"] + counts["D"] <= 1 and counts["B"] + counts["D"] >= 3
        )
        if evaluable
        else None,
        "runs": confirmations,
        "scope": "Five eligible comparable fresh pairs; descriptive threshold, not statistical significance.",
    }
    passing = {"B": "baseline", "C": "variant"}.get(pair["eligible_matched_outcome"])
    workaround = None
    if passing:
        workaround = {
            "passing_role": passing,
            "text": draft[passing],
            "verification": "repeated_descriptive_support"
            if passing == "baseline"
            and root_id == eid
            and repeats["threshold_reached"] is True
            else "one_matched_pair_only",
            "scope": "Candidate alternate wording under recorded conditions; not a universal fix or proof of internal model cause.",
        }
    return {
        "format": "shruti-debugger-case-v1",
        "pair": pair,
        "reproduction": {
            "case_id": draft.get("case_id"),
            "representation": known_representation(draft),
            "draft": draft,
            "text_delta": changed_spans(
                draft.get("baseline", ""), draft.get("variant", "")
            ),
            "scope": "Exact saved controlled input with Unicode code-point offsets; not an automatically minimized counterexample. Model and voice identifiers remain server-private; the settings fingerprint is not a credential.",
        },
        "confirmation": repeats,
        "candidate_workaround": workaround,
        "recommended_next_step": next_step(root if link else pair, repeats),
        "provider_calls": 0,
        "scope": "Read-only private diagnosis from recorded evidence. Do not infer naturalness, root cause, provider access or independent identity from this report.",
    }


def ledger_diagnostics(c, owner, pair_rows):
    """Cheap metadata-only summary for the existing agent; full export verifies bytes."""
    counts = Counter()
    issues = []
    for row in pair_rows:
        pair = paired_evidence(c, owner, row, verify_bytes=False)
        classifications = [x["classification"] for x in pair["observations"]]
        counts.update(classifications)
        notable = [
            x
            for x in classifications
            if x
            in (
                "listener_failure_checker_pass",
                "listener_pass_checker_mismatch",
                "listener_attested_failure",
                "automated_suspicion_only",
            )
        ]
        if pair["identical_audio_conflicting_judgments"]:
            notable.append("identical_audio_conflicting_judgments")
        if not pair["draft_checksum_matches_record"] or (
            any(x["run"] for x in pair["observations"])
            and not pair["script_review_checksum_matches"]
        ):
            notable.append("review_draft_and_attestation_integrity")
        if notable and len(issues) < 20:
            issues.append({"experiment_id": row["id"], "classifications": notable})
    return {
        "role_classifications": dict(counts),
        "notable_cases": issues,
        "scope": "Metadata-only evidence labels; verify exact WAV integrity in a private debugger export. Counts are roles, not population failure rates.",
    }
