"""Typed assertions for the existing public synthetic pilot draft."""

from .models import Assertion

ANCHORS = {
    "P01": [
        "इस बार आपकी किस्त",
        "आपकी किस्त",
        "आपकी किश्त",
        "आपका installment amount",
        "installment amount",
        "अभी की किस्त",
        "aapki kist",
    ],
    "P02": [
        "भुगतान की आखिरी तारीख",
        "भुगतान की अंतिम तारीख",
        "payment की due date",
        "due date",
        "aakhri taareekh",
    ],
    "P03": [
        "आपकी अपॉइंटमेंट",
        "आपकी अपॉइंटमेन्ट",
        "आपकी appointment",
        "your appointment",
        "aapki appointment",
    ],
    "P04": [
        "रेफरेंस नंबर",
        "रेफ़रेंस नंबर",
        "रेफरन्स नंबर",
        "reference number",
        "booking reference",
        "ref. no.",
        "ref no",
    ],
    "P05": ["ओटीपी", "ओ टी पी", "otp", "one-time password", "one time password"],
    "P07": [
        "लेबल पर मात्रा",
        "label पर strength",
        "लेबल पर स्ट्रेंथ",
        "maatra",
        "लेबल पर मात्रा",
    ],
    "P08": [
        "पार्सल का वज़न",
        "पार्सल का वजन",
        "parcel का weight",
        "parcel ka vazan",
        "पार्सल का वेट",
    ],
    "P09": ["आपके खाते से", "आपके account से", "aapke khaate se", "your account"],
    "P10": ["ई एम आई", "ईएमआई", "emi", "e m i"],
}


def assertions(case: dict) -> list[Assertion]:
    e = case["expected"]
    t = case["entity_type"]
    cid = case["id"]
    a = ANCHORS[cid]
    if t == "acronym_and_currency":
        return [
            Assertion(
                type="acronym",
                target_role="installment_acronym",
                expected=e["acronym"],
                anchors=a,
            ),
            Assertion(
                type="currency",
                target_role="emi_amount",
                expected=e["amount"],
                unit=e["unit"],
                anchors=a,
            ),
        ]
    field = {
        "currency": "amount",
        "date": "date",
        "time": "time_24h",
        "identifier": "characters",
        "measurement": "value",
    }[t]
    return [
        Assertion(
            type=t,
            target_role=e["target_role"],
            expected=e[field],
            unit=e.get("unit"),
            anchors=a,
        )
    ]
