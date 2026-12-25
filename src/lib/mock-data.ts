import type {
  AcousticAnalysisResult,
  BenchmarkCase,
  BenchmarkSuite,
  DatasetItem,
  ExperimentRecord,
  ModelCard,
  VoiceProfile,
} from "./types";

function generateWavePeaks(seed: number, length = 120): number[] {
  const peaks: number[] = [];
  for (let i = 0; i < length; i++) {
    // Deterministic pseudo-speech envelope with pauses
    const t = i / length;
    const isPause =
      (t > 0.28 && t < 0.34) ||
      (t > 0.62 && t < 0.69) ||
      (t > 0.88 && t < 0.92);
    if (isPause) {
      peaks.push(0.04 + ((Math.sin(i * 1.7 + seed) + 1) * 0.02));
    } else {
      const env =
        0.35 +
        0.45 * Math.abs(Math.sin(i * 0.42 + seed)) * Math.cos(i * 0.13 + seed * 0.5);
      peaks.push(Math.min(0.96, Math.max(0.1, Math.abs(env))));
    }
  }
  return peaks;
}

function generatePitchContour(baseHz: number, variance: number, length = 60): number[] {
  const pts: number[] = [];
  for (let i = 0; i < length; i++) {
    const t = i / length;
    const isPause = (t > 0.28 && t < 0.34) || (t > 0.62 && t < 0.69);
    if (isPause) {
      pts.push(0);
    } else {
      pts.push(
        Number(
          (baseHz + Math.sin(i * 0.35 + baseHz) * variance + Math.cos(i * 0.18) * (variance * 0.4)).toFixed(1)
        )
      );
    }
  }
  return pts;
}

function generateEnergyContour(baseDb: number, length = 60): number[] {
  const pts: number[] = [];
  for (let i = 0; i < length; i++) {
    const t = i / length;
    const isPause = (t > 0.28 && t < 0.34) || (t > 0.62 && t < 0.69);
    if (isPause) {
      pts.push(-48 + Math.sin(i) * 2);
    } else {
      pts.push(Number((baseDb + Math.sin(i * 0.5) * 4.5).toFixed(1)));
    }
  }
  return pts;
}

export const SAMPLE_HUMAN_ANALYSIS: AcousticAnalysisResult = {
  id: "ana_human_hi_01",
  title: "Human Reference — Hindi Financial Prompt (hi-IN)",
  sourceType: "human_reference",
  modelOrSpeaker: "Reference Speaker R-04 (Studio Condenser)",
  language: "hi-IN",
  durationMs: 4820,
  sampleRateHz: 24000,
  channels: 1,
  checksumSha256: "e3b0c44298fc1c149afbf4c8996fb924",
  metrics: {
    pitchMeanHz: 142.6,
    pitchRangeHz: [108.4, 196.2],
    pitchStdHz: 22.8,
    speakingRateSps: 4.7,
    speechToSilenceRatio: 3.4,
    pauseCount: 3,
    meanPauseMs: 310,
    candidateBreathCount: 2,
    meanBreathMs: 265,
    breathIntensityStdDb: 3.8,
    rmsDb: -18.4,
    clippingEvents: 0,
    snrEstimateDb: 34.2,
  },
  waveformPeaks: generateWavePeaks(1.2),
  pitchContourHz: generatePitchContour(142, 24),
  energyContourDb: generateEnergyContour(-18),
  transcript: "आपकी किस्त ₹1,05,000 है, कृपया समय पर भुगतान करें।",
  regions: [
    {
      id: "reg_1",
      type: "candidate_breath",
      startMs: 120,
      endMs: 360,
      rmsDb: -39.2,
      spectralCentroidHz: 1840,
      linguisticPosition: "utterance_start",
      verification: "verified_breath",
      note: "Soft pre-utterance inhalation",
    },
    {
      id: "reg_2",
      type: "speech",
      startMs: 380,
      endMs: 1420,
      rmsDb: -17.6,
      verification: "unverified",
    },
    {
      id: "reg_3",
      type: "pause",
      startMs: 1420,
      endMs: 1710,
      rmsDb: -49.1,
      linguisticPosition: "sentence_boundary",
      verification: "verified_pause",
    },
    {
      id: "reg_4",
      type: "candidate_breath",
      startMs: 2980,
      endMs: 3270,
      rmsDb: -36.5,
      spectralCentroidHz: 2110,
      linguisticPosition: "sentence_boundary",
      verification: "unverified",
      note: "Clause-boundary candidate breath (awaiting human check)",
    },
  ],
};

export const SAMPLE_AI_ANALYSIS: AcousticAnalysisResult = {
  id: "ana_bulbul_hi_01",
  title: "Bulbul v4 Pro — Hindi Financial Prompt (hi-IN)",
  sourceType: "ai_generated",
  modelOrSpeaker: "Sarvam Bulbul v4 Pro (Fixed Pilot Voice)",
  language: "hi-IN",
  durationMs: 4460,
  sampleRateHz: 24000,
  channels: 1,
  checksumSha256: "8f434346648f6b96df89dda901c5176b",
  metrics: {
    pitchMeanHz: 148.1,
    pitchRangeHz: [118.0, 184.5],
    pitchStdHz: 15.9,
    speakingRateSps: 5.1,
    speechToSilenceRatio: 4.9,
    pauseCount: 2,
    meanPauseMs: 245,
    candidateBreathCount: 2,
    meanBreathMs: 195,
    breathIntensityStdDb: 0.9,
    rmsDb: -16.8,
    clippingEvents: 0,
    snrEstimateDb: 41.0,
  },
  waveformPeaks: generateWavePeaks(3.7),
  pitchContourHz: generatePitchContour(148, 15),
  energyContourDb: generateEnergyContour(-16.5),
  transcript: "आपकी किस्त ₹1,05,000 है, कृपया समय पर भुगतान करें।",
  regions: [
    {
      id: "reg_ai_1",
      type: "candidate_breath",
      startMs: 90,
      endMs: 280,
      rmsDb: -37.8,
      spectralCentroidHz: 1960,
      linguisticPosition: "utterance_start",
      verification: "verified_breath",
      note: "Consistent initial breath envelope",
    },
    {
      id: "reg_ai_2",
      type: "pause",
      startMs: 1310,
      endMs: 1545,
      rmsDb: -54.0,
      linguisticPosition: "sentence_boundary",
      verification: "verified_pause",
    },
    {
      id: "reg_ai_3",
      type: "candidate_breath",
      startMs: 2790,
      endMs: 2990,
      rmsDb: -38.1,
      spectralCentroidHz: 1995,
      linguisticPosition: "sentence_boundary",
      verification: "unverified",
      note: "Near-identical duration & RMS to initial breath",
    },
  ],
};

export const DATASETS: DatasetItem[] = [
  {
    id: "ds_indian_reliability_66",
    name: "indian-speech-reliability-pilot-v1",
    category: "Number and currency pronunciation",
    language: "hi-IN / en-IN",
    version: "v1.0.0",
    license: "CC-BY-4.0 (Research Pilot)",
    consentVerified: true,
    visibility: "Private",
    samples: 66,
    totalDurationSec: 294,
    sampleRateHz: 24000,
    format: "WAV",
    validationIssues: {
      missingTranscripts: 0,
      clippingFiles: 0,
      sampleRateMismatches: 0,
      duplicateChecksums: 0,
    },
    updatedAt: "2026-12-25",
  },
  {
    id: "ds_human_breath_ref",
    name: "human-conversational-breath-ref-hi",
    category: "Breath annotations",
    language: "hi-IN",
    version: "v0.4.2",
    license: "Restricted Research",
    consentVerified: true,
    visibility: "Private",
    samples: 42,
    totalDurationSec: 380,
    sampleRateHz: 48000,
    format: "WAV",
    validationIssues: {
      missingTranscripts: 2,
      clippingFiles: 1,
      sampleRateMismatches: 0,
      duplicateChecksums: 0,
    },
    updatedAt: "2026-12-25",
  },
  {
    id: "ds_codemixed_hinglish",
    name: "hinglish-support-utterances-v1",
    category: "Code-mixed speech",
    language: "hi-en",
    version: "v1.1.0",
    license: "Apache-2.0",
    consentVerified: true,
    visibility: "Approved Public",
    samples: 120,
    totalDurationSec: 612,
    sampleRateHz: 24000,
    format: "WAV",
    validationIssues: {
      missingTranscripts: 0,
      clippingFiles: 0,
      sampleRateMismatches: 3,
      duplicateChecksums: 1,
    },
    updatedAt: "2026-12-24",
  },
];

export const VOICE_PROFILES: VoiceProfile[] = [
  {
    id: "vp_human_r04",
    name: "Human Reference R-04 (Conversational Hindi)",
    sourceType: "Human Reference",
    language: "hi-IN",
    version: "v1.0",
    sampleCount: 18,
    pitchMeanHz: 142.6,
    pitchRangeHz: [108.4, 196.2],
    speakingRateSps: 4.7,
    meanBreathMs: 265,
    breathIntensityStdDb: 3.8,
    meanPauseMs: 310,
    speechToSilenceRatio: 3.4,
    recordingCondition: "Clean indoor condenser, 24kHz mono",
    analysisVersion: "anatomy-dsp-0.1.0",
  },
  {
    id: "vp_bulbul_pilot",
    name: "Bulbul v4 Pro — Pilot Baseline Profile",
    sourceType: "Model Baseline",
    language: "hi-IN",
    version: "v0.1",
    sampleCount: 66,
    pitchMeanHz: 148.1,
    pitchRangeHz: [118.0, 184.5],
    speakingRateSps: 5.1,
    meanBreathMs: 195,
    breathIntensityStdDb: 0.9,
    meanPauseMs: 245,
    speechToSilenceRatio: 4.9,
    recordingCondition: "Direct API WAV output, 24kHz mono",
    analysisVersion: "anatomy-dsp-0.1.0",
  },
];

export const MODEL_REGISTRY: ModelCard[] = [
  {
    id: "bulbul-v4-pro",
    name: "Sarvam Bulbul v4 Pro",
    version: "v4-pro (Beta)",
    provider: "Sarvam AI",
    category: "Text-to-Speech",
    languages: ["hi-IN", "en-IN", "ta-IN", "te-IN", "kn-IN", "ml-IN", "bn-IN", "mr-IN", "gu-IN", "pa-IN", "od-IN"],
    status: "Primary Integration",
    capabilities: [
      "Multilingual Indian speech synthesis",
      "Controlled generation settings",
      "Repeated generation & breath behavior experiments",
    ],
    limitations: "Exact expressive controls and rate limits governed by official beta documentation.",
  },
  {
    id: "saaras",
    name: "Sarvam Saaras",
    version: "v2.5",
    provider: "Sarvam AI",
    category: "Speech-to-Text",
    languages: ["hi-IN", "en-IN", "Code-mixed"],
    status: "Primary Integration",
    capabilities: [
      "Automated speech transcription",
      "Dataset transcription assistance",
      "Semantic verification signal (paired with human review)",
    ],
    limitations: "Treated as an automated signal, not unquestionable ground truth.",
  },
  {
    id: "sarvam-105b",
    name: "Sarvam 105B",
    version: "105B",
    provider: "Sarvam AI",
    category: "LLM",
    languages: ["hi-IN", "en-IN", "Multilingual"],
    status: "Secondary Integration",
    capabilities: [
      "Controlled sentence variation generation",
      "Pronunciation-safe rewrite suggestions",
      "Research summary drafting from measured results",
    ],
    limitations: "Never generates evaluation scores or replaces deterministic acoustic metrics.",
  },
  {
    id: "silero-vad",
    name: "Silero VAD",
    version: "v5",
    provider: "Silero / Local DSP",
    category: "VAD",
    languages: ["Language-agnostic"],
    status: "Acoustic Utility",
    capabilities: [
      "Speech vs non-speech segmentation",
      "Candidate pause boundary extraction",
    ],
    limitations: "Detects speech activity only; does not classify breath events without acoustic heuristics.",
  },
];

export const BENCHMARKS: BenchmarkSuite[] = [
  {
    id: "bm_indian_reliability",
    slug: "indian-speech-v1",
    name: "Indian Speech Reliability Benchmark",
    version: "v1.0 (Pilot)",
    caseCount: 66,
    focus: "Currency, dates, times, phone numbers, OTPs, abbreviations, code-mixing",
    description:
      "Evaluates whether voice models pronounce critical Indian-format information accurately across baseline and controlled variants.",
    measurementMethod: "Saaras STT + deterministic semantic normalization + mandatory manual review on flagged clips",
  },
  {
    id: "bm_breath_var",
    slug: "breath-variability-v1",
    name: "Breath Variability Benchmark",
    version: "v0.9",
    caseCount: 30,
    focus: "Breath duration, intensity variance, inter-breath intervals, linguistic placement",
    description:
      "Measures whether synthetic speech exhibits repetitive breath durations or unnatural breath placement across sentence lengths.",
    measurementMethod: "Non-speech candidate extraction + spectral centroid/RMS + human verification",
  },
  {
    id: "bm_pause_behavior",
    slug: "pause-behavior-v1",
    name: "Pause Behavior Benchmark",
    version: "v0.9",
    caseCount: 24,
    focus: "Commas, full stops, ellipses, questions, mid-sentence vs boundary pauses",
    description:
      "Evaluates pause duration distributions and linguistic appropriateness across punctuation patterns.",
    measurementMethod: "Silero VAD segmentation + duration distribution analysis",
  },
  {
    id: "bm_hinglish",
    slug: "hinglish-pronunciation-v1",
    name: "Hinglish Pronunciation Benchmark",
    version: "v0.8",
    caseCount: 40,
    focus: "Code-mixed Devanagari/Latin transitions, technical terms, banking vocabulary",
    description:
      "Tests pronunciation stability when switching between Hindi and English within single utterances.",
    measurementMethod: "Controlled baseline-variant pairs + human listening lab",
  },
  {
    id: "bm_longform",
    slug: "long-form-consistency-v1",
    name: "Long-form Voice Consistency Benchmark",
    version: "v0.7",
    caseCount: 12,
    focus: "Pitch drift, speaking rate stability, rhythm consistency over >90s passages",
    description:
      "Tracks acoustic drift across extended multi-paragraph synthesis.",
    measurementMethod: "Windowed F0 & speaking-rate regression over utterance time",
  },
  {
    id: "bm_repeated_gen",
    slug: "repeated-generation-v1",
    name: "Repeated Generation Benchmark",
    version: "v0.8",
    caseCount: 25,
    focus: "5x interleaved repeat confirmation for acoustic variance & failure stability",
    description:
      "Generates the same prompt multiple times under fixed settings to measure acoustic variability and regression stability.",
    measurementMethod: "5x baseline vs 5x variant confirmation threshold (baseline <= 1 fail, variant >= 3 fails)",
  },
];

export const PILOT_CASES: BenchmarkCase[] = [
  {
    id: "ISR-01",
    category: "Indian Currency (Lakhs)",
    inputText: "आपकी किस्त ₹1,05,000 है।",
    expectedSemantic: "INR 105000",
    acceptedEquivalent: "एक लाख पाँच हज़ार रुपये",
    baselineStatus: "pass",
    variantStatus: "pass",
    saarasTranscript: "आपकी किस्त एक लाख पांच हजार रुपये है",
    humanVerified: true,
  },
  {
    id: "ISR-02",
    category: "Synthetic OTP Pattern",
    inputText: "आपका वन टाइम पासवर्ड 409281 है।",
    expectedSemantic: "OTP 4-0-9-2-8-1",
    acceptedEquivalent: "चार शून्य नौ दो आठ एक",
    baselineStatus: "pass",
    variantStatus: "flagged",
    saarasTranscript: "आपका वन टाइम पासवर्ड चार लाख नौ हजार दो सौ इक्यासी है",
    humanVerified: false,
  },
  {
    id: "ISR-03",
    category: "Date & Time Format",
    inputText: "अपॉइंटमेंट 29/12/2026 को सुबह 09:30 बजे है।",
    expectedSemantic: "29 Dec 2026, 09:30 AM",
    acceptedEquivalent: "उन्तीस दिसंबर दो हज़ार छब्बीस, सुबह साढ़े नौ बजे",
    baselineStatus: "pass",
    variantStatus: "pass",
    saarasTranscript: "अपॉइंटमेंट उन्तीस दिसंबर दो हजार छब्बीस को सुबह साढ़े नौ बजे है",
    humanVerified: true,
  },
  {
    id: "ISR-04",
    category: "Code-Mixed Abbreviation",
    inputText: "कृपया अपना PAN और Aadhaar KYC अपडेट करें।",
    expectedSemantic: "P-A-N, Aadhaar, K-Y-C",
    acceptedEquivalent: "पैन और आधार केवाईसी",
    baselineStatus: "pass",
    variantStatus: "fail",
    saarasTranscript: "कृपया अपना पैन और आधार किक अपडेट करें",
    humanVerified: true,
  },
];

export const EXPERIMENTS: ExperimentRecord[] = [
  {
    id: "exp_2026_12_25_001",
    title: "Pilot Run: 66-Sentence Indian Speech Reliability",
    pillar: "Voice Stress Lab",
    model: "Sarvam Bulbul v4 Pro",
    voice: "Pilot Fixed Voice",
    language: "hi-IN",
    datasetVersion: "v1.0.0",
    benchmarkVersion: "indian-speech-v1",
    status: "Needs Review",
    verificationStatus: "Partial Review",
    timestamp: "2026-12-25 14:30 IST",
    summary: "Pilot fixture ready for live API execution; 2/4 sample cases human-verified in UI.",
    checksum: "sha256:9b71d224bd62f378",
  },
  {
    id: "exp_2026_12_25_002",
    title: "Matched Human vs Bulbul Breath Duration Variance",
    pillar: "Comparison Lab",
    model: "Sarvam Bulbul v4 Pro vs Human R-04",
    voice: "Pilot Fixed Voice",
    language: "hi-IN",
    datasetVersion: "v0.4.2",
    benchmarkVersion: "breath-variability-v1",
    status: "Pilot",
    verificationStatus: "Unverified",
    timestamp: "2026-12-25 15:10 IST",
    summary: "Reference comparison comparing breath intensity SD (3.8 dB human vs 0.9 dB synthetic fixture).",
    checksum: "sha256:4a12e88910fc321a",
  },
];
