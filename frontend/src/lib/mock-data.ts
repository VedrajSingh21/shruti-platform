// Design-only synthetic illustration values. Never persisted or treated as research evidence.
import type { AcousticAnalysisResult } from "./types";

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
      peaks.push(Number((0.04 + (Math.sin(i * 1.7 + seed) + 1) * 0.02).toFixed(3)));
    } else {
      const env =
        0.35 +
        0.45 * Math.abs(Math.sin(i * 0.42 + seed)) * Math.cos(i * 0.13 + seed * 0.5);
      peaks.push(Number(Math.min(0.96, Math.max(0.1, Math.abs(env))).toFixed(3)));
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
  title: "Illustrative human-style signal (not measured speech)",
  sourceType: "human_reference",
  modelOrSpeaker: "Illustrative fixture • no real speaker",
  language: "hi-IN",
  durationMs: 4820,
  sampleRateHz: 24000,
  channels: 1,
  checksumSha256: "illustration-no-audio",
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
      verification: "unverified",
      note: "Illustrative interval, not recorded speech",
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
      verification: "unverified",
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
  id: "ana_synthetic_hi_01",
  title: "Illustrative synthetic-style signal (not provider output)",
  sourceType: "ai_generated",
  modelOrSpeaker: "Illustrative fixture • no provider run",
  language: "hi-IN",
  durationMs: 4460,
  sampleRateHz: 24000,
  channels: 1,
  checksumSha256: "illustration-no-audio",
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
      verification: "unverified",
      note: "Illustrative interval, not a verified breath",
    },
    {
      id: "reg_ai_2",
      type: "pause",
      startMs: 1310,
      endMs: 1545,
      rmsDb: -54.0,
      linguisticPosition: "sentence_boundary",
      verification: "unverified",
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
      note: "Illustrative interval, not a measured finding",
    },
  ],
};
