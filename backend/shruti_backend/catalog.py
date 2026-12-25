"""Public configuration metadata, not research results."""

from .acoustic_model import model_info
from .models import Assertion

# Original fictional draft cases; no actual personal or account identifiers.
CASES = [
    {
        "id": "ISR-01",
        "category": "Indian currency",
        "inputText": "आपकी किस्त ₹1,05,000 है।",
        "expectedSemantic": "INR 105000",
        "acceptedEquivalent": "एक लाख पाँच हज़ार रुपये",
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
        "assertion": Assertion(
            type="date",
            target_role="appointment",
            expected="2026-12-29",
            anchors=["अपॉइंटमेंट", "appointment"],
        ),
    },
]


def cases():
    return [
        {
            **{k: v for k, v in c.items() if k != "assertion"},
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
        "focus": "Fictional currency and date formats",
        "description": "Draft cases for typed transcript checks; no live speech findings.",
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
