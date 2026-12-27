"""Conservative implemented subset of official public Sarvam capabilities.

The private preview is represented by an alias only. Configured does not mean
credential access, remaining credits, or a live capability has been verified.
"""

from copy import deepcopy

LANGUAGES = [
    "hi-IN",
    "en-IN",
    "bn-IN",
    "gu-IN",
    "kn-IN",
    "ml-IN",
    "mr-IN",
    "od-IN",
    "pa-IN",
    "ta-IN",
    "te-IN",
]
V3_VOICES = [
    "shubh",
    "aditya",
    "ritu",
    "priya",
    "neha",
    "rahul",
    "pooja",
    "rohan",
    "simran",
    "kavya",
    "amit",
    "dev",
    "ishita",
    "shreya",
    "ratan",
    "varun",
    "manan",
    "sumit",
    "roopa",
    "kabir",
    "aayan",
    "ashutosh",
    "advait",
    "anand",
    "tanya",
    "tarun",
    "sunny",
    "mani",
    "gokul",
    "vijay",
    "shruti",
    "suhani",
    "mohit",
    "kavitha",
    "rehan",
    "soham",
    "rupali",
]
EXTENDED_LANGUAGES = LANGUAGES + [
    "as-IN",
    "brx-IN",
    "doi-IN",
    "kok-IN",
    "ks-IN",
    "mai-IN",
    "mni-IN",
    "ne-IN",
    "sa-IN",
    "sat-IN",
    "sd-IN",
    "ur-IN",
]
BASE = {
    "speech_generation": {
        "models": {
            "bulbul:v3": {
                "languages": LANGUAGES,
                "voices": V3_VOICES,
                "max_characters": 2500,
                "pace": [0.5, 2.0],
                "pitch": [-0.5, 0.5],
                "loudness": [0.1, 2.5],
                "sample_rates": [16000, 22050, 24000],
                "codec": "wav",
            },
            "bulbul:v4-flash": {
                "languages": ["en-IN", "hi-IN"],
                "voices": ["simran_en_customer", "shubh_hi_devotional"],
                "voice_languages": {
                    "simran_en_customer": "en-IN",
                    "shubh_hi_devotional": "hi-IN",
                },
                "max_characters": 2500,
                "pace": [0.5, 2.0],
                "pitch": [-0.5, 0.5],
                "loudness": [0.1, 2.5],
                "sample_rates": [16000, 22050, 24000],
                "codec": "wav",
            },
        },
        "documentation": "https://docs.sarvam.ai/api-reference/text-to-speech/convert",
    },
    "speech_recognition": {
        "models": {
            "saaras:v4": {
                "languages": EXTENDED_LANGUAGES + ["unknown"],
                "max_seconds": 30,
                "timestamp_granularity": ["segment", "word"],
                "word_timestamp_modes": [
                    "verbatim",
                    "transcribe",
                    "translit",
                    "codemix",
                ],
                "rest_diarization": False,
                "max_bytes": 16 * 1024 * 1024,
                "modes": ["verbatim", "transcribe", "translate", "translit", "codemix"],
            }
        },
        "documentation": "https://docs.sarvam.ai/api/api-guides-tutorials/speech-to-text/rest-api",
    },
    "translation": {
        "models": {
            "sarvam-translate:v1": {
                "languages": EXTENDED_LANGUAGES,
                "max_characters": 2000,
                "modes": ["formal"],
            },
            "mayura:v1": {
                "languages": LANGUAGES,
                "max_characters": 1000,
                "modes": ["formal"],
            },
        },
        "documentation": "https://docs.sarvam.ai/api-reference/text/translate-text",
    },
    "document_processing": {
        "models": {
            "sarvam-vision-v1": {
                "languages": EXTENDED_LANGUAGES,
                "formats": ["application/pdf"],
                "max_bytes": 8 * 1024 * 1024,
                "output_format": "json",
                "max_documents": 1,
                "content_types": ["printed", "handwritten", "mixed"],
            }
        },
        "documentation": "https://docs.sarvam.ai/api-reference/doc-ai/job/parse",
    },
    "llm_reasoning": {
        "models": {
            "sarvam-105b": {
                "languages": LANGUAGES,
                "max_input_characters": 12000,
                "max_output_tokens": 1024,
                "reasoning_effort": "none",
            }
        },
        "documentation": "https://docs.sarvam.ai/api/token-factory/models/sarvam-105b",
    },
}


def registry(settings):
    models = deepcopy(BASE)
    # Verified against the organizer-provided private guide on Dec 26.
    # Only operator-configured voice/locale pairs, never raw private IDs.
    if (
        settings.preview_model
        and settings.preview_voice
        and settings.preview_voice_language in LANGUAGES
    ):
        voice_languages = {"configured-voice": settings.preview_voice_language}
        if (
            settings.preview_voice_two
            and settings.preview_voice_two != settings.preview_voice
            and settings.preview_voice_two_language in LANGUAGES
        ):
            voice_languages["configured-voice-2"] = settings.preview_voice_two_language
        models["speech_generation"]["models"]["configured-preview"] = {
            "languages": sorted(set(voice_languages.values())),
            "voices": list(voice_languages),
            "voice_languages": voice_languages,
            "max_characters": 500,
            "pace": [0.5, 2.0],
            "pitch": [-0.5, 0.5],
            "loudness": [0.1, 2.5],
            "sample_rates": [16000, 22050, 24000],
            "codec": "wav",
            "text_emotion_tags": [
                "happy",
                "sad",
                "angry",
                "fear",
                "confused",
                "whisper",
                "shout",
            ],
            "text_sound_tags": ["LAUGH", "CRY", "SIGH", "COUGH"],
            "private_configuration": True,
        }
    from ..transcription.batch import batch_configured

    asr = models["speech_recognition"]["models"]["saaras:v4"]
    asr["batch_configured"] = batch_configured(settings)
    asr["batch_diarization"] = batch_configured(settings)
    return models
