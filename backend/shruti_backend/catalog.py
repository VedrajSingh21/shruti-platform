"""Public configuration metadata, not research results."""

import json
from importlib.resources import files

from .acoustic_model import model_info
from .models import Assertion
from .pilot import assertions as pilot_assertions

# Original fictional draft cases; no actual personal or account identifiers.
CASES = [
    {
        "id": "ISR-01",
        "category": "Indian currency",
        "inputText": "आपकी किस्त ₹1,05,000 है।",
        "expectedSemantic": "INR 105000",
        "acceptedEquivalent": "एक लाख पाँच हज़ार रुपये",
        "variants": {"number_words": "आपकी किस्त एक लाख पाँच हज़ार रुपये है।"},
        "assertion": Assertion(
            type="currency",
            target_role="installment",
            expected="105000",
            unit="INR",
            anchors=["किस्त", "installment"],
        ),
    },
    {
        "id": "ISR-02",
        "category": "Indian currency",
        "inputText": "कुल शुल्क ₹250 है।",
        "expectedSemantic": "INR 250",
        "acceptedEquivalent": "दो सौ पचास रुपये",
        "variants": {"number_words": "कुल शुल्क दो सौ पचास रुपये है।"},
        "assertion": Assertion(
            type="currency",
            target_role="fee",
            expected="250",
            unit="INR",
            anchors=["शुल्क", "fee"],
        ),
    },
    {
        "id": "ISR-03",
        "category": "Date format",
        "inputText": "अपॉइंटमेंट 29/12/2026 को है।",
        "expectedSemantic": "2026-12-29",
        "acceptedEquivalent": "उन्तीस दिसंबर दो हज़ार छब्बीस",
        "variants": {"date_words": "अपॉइंटमेंट उन्तीस दिसंबर दो हज़ार छब्बीस को है।"},
        "assertion": Assertion(
            type="date",
            target_role="appointment",
            expected="2026-12-29",
            anchors=["अपॉइंटमेंट", "appointment"],
        ),
    },
]


# Carry forward the existing public synthetic pilot, excluding the held case.
PILOT = json.loads(
    files("shruti_backend").joinpath("model_data/pilot.json").read_text(encoding="utf8")
)
for c in PILOT["cases"]:
    if c["id"] == "P06" or str(c.get("review_status", "")).startswith("HOLD"):
        continue
    rules = pilot_assertions(c)
    CASES.append(
        {
            "id": c["id"],
            "category": c["entity_type"].replace("_", " "),
            "inputText": c["baseline"],
            "expectedSemantic": "; ".join(
                f"{a.target_role}: {a.expected} {a.unit or ''}".strip() for a in rules
            ),
            "acceptedEquivalent": "Independent fluent review required",
            "variants": c["variants"],
            "assertions": rules,
            "suite": "Public synthetic pilot; unreviewed draft",
        }
    )


def case_assertions(case):
    return case.get("assertions") or [case["assertion"]]


def cases():
    return [
        {
            **{k: v for k, v in c.items() if k not in ("assertion", "assertions")},
            "baselineStatus": "pending",
            "variantStatus": "pending",
            "saarasTranscript": "",
            "humanVerified": False,
        }
        for c in CASES
    ]


BENCHMARKS = [
    {
        "id": "bm_indian_reliability",
        "slug": "indian-speech-v1",
        "name": "Indian Speech Reliability Benchmark",
        "version": "v1.0-draft",
        "caseCount": len(CASES),
        "focus": "Fictional currency, date, time, identifier, measurement and EMI formats",
        "description": "Quick examples and nine eligible public synthetic pilot cases; no live speech findings.",
        "measurementMethod": "Deterministic semantic screening and independent listening",
    },
    {
        "id": "bm_breath_var",
        "slug": "breath-variability-v1",
        "name": "Breath Variability Benchmark",
        "version": "v0.1",
        "caseCount": 0,
        "focus": "Candidate duration and intensity distributions",
        "description": "Compare saved recordings; no confirmed breath classifications.",
        "measurementMethod": "Bounded local DSP and manual annotations",
    },
    {
        "id": "bm_pause_behavior",
        "slug": "pause-behavior-v1",
        "name": "Pause Behavior Benchmark",
        "version": "v0.1",
        "caseCount": 0,
        "focus": "Pause placement and duration",
        "description": "Measure consenting recordings under matched punctuation settings.",
        "measurementMethod": "Low-energy interval measurement and independent listening",
    },
    {
        "id": "bm_hinglish",
        "slug": "hinglish-pronunciation-v1",
        "name": "Hinglish Pronunciation Benchmark",
        "version": "v0.1",
        "caseCount": sum("code_mix" in c.get("variants", {}) for c in CASES),
        "focus": "Hindi/English code-mixing",
        "description": "Use typed cases with original code-mixed draft variants.",
        "measurementMethod": "Typed checks and independent listening",
    },
    {
        "id": "bm_longform",
        "slug": "long-form-consistency-v1",
        "name": "Long-form Voice Consistency Benchmark",
        "version": "v0.1",
        "caseCount": 0,
        "focus": "Ordered recording chunks, pitch and relative energy drift",
        "description": "Analyze user-attested contiguous chunks, each within the local clip limit.",
        "measurementMethod": "Descriptive per-chunk pitch, energy and pause distributions",
    },
    {
        "id": "bm_repeated_gen",
        "slug": "repeated-generation-v1",
        "name": "Repeated Generation Benchmark",
        "version": "v0.1",
        "caseCount": 0,
        "focus": "Repeated recordings under fixed conditions",
        "description": "Analyze a selected series, not a claimed provider result.",
        "measurementMethod": "Descriptive repeated-recording measurements",
    },
]


def models():
    m = model_info()
    return [
        {
            "id": "shruti-signal-v1",
            "name": "Shruti Signal",
            "version": "v1",
            "provider": "Shruti / CPU",
            "category": "Acoustic Utility",
            "languages": ["Language-agnostic"],
            "status": "Acoustic Utility",
            "capabilities": [
                "Quiet, periodic and noise-like window triage",
                "Original CPU-trained model",
                f"{m['evaluation']['held_out']['correct']}/{m['evaluation']['held_out']['count']} correct on held-out artificial non-speech windows",
            ],
            "limitations": "Synthetic-only validation; not a voice, breath or speech detector.",
            "model": m,
        },
        {
            "id": "sarvam-latest",
            "name": "Sarvam’s latest TTS model",
            "version": "Private configuration",
            "provider": "Sarvam AI",
            "category": "Text-to-Speech",
            "languages": ["hi-IN"],
            "status": "Primary Integration",
            "capabilities": ["Controlled pair generation when explicitly authorized"],
            "limitations": "Live access not verified; model and voice configured server-side.",
        },
        {
            "id": "saaras",
            "name": "Sarvam Saaras",
            "version": "v4",
            "provider": "Sarvam AI",
            "category": "Speech-to-Text",
            "languages": ["hi-IN"],
            "status": "Primary Integration",
            "capabilities": ["Verbatim transcript screening"],
            "limitations": "Automated signal only; independent listening required.",
        },
    ]
