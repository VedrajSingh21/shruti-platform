export type VerificationStatus =
  | "unverified"
  | "verified_breath"
  | "verified_pause"
  | "rejected_silence";

export type RegionType = "speech" | "pause" | "candidate_breath";

export interface AcousticRegion {
  id: string;
  type: RegionType;
  startMs: number;
  endMs: number;
  rmsDb: number | null;
  spectralCentroidHz?: number;
  linguisticPosition?: "sentence_boundary" | "mid_sentence" | "utterance_start";
  verification: VerificationStatus;
  note?: string;
}

export interface AcousticAnalysisResult {
  id: string;
  title: string;
  sourceType: "human_reference" | "ai_generated" | "uploaded";
  modelOrSpeaker: string;
  language: string;
  durationMs: number;
  sampleRateHz: number;
  channels: number;
  checksumSha256: string;
  metrics: {
    pitchMeanHz: number | null;
    pitchRangeHz: [number | null, number | null];
    pitchStdHz: number | null;
    speakingRateSps: number | null; // syllables per second
    speechToSilenceRatio: number | null;
    pauseCount: number;
    meanPauseMs: number | null;
    candidateBreathCount: number;
    meanBreathMs: number | null;
    breathIntensityStdDb: number | null;
    rmsDb: number | null;
    clippingEvents: number;
    snrEstimateDb: number | null;
  };
  waveformPeaks: number[];
  pitchContourHz: number[];
  energyContourDb: number[];
  regions: AcousticRegion[];
  transcript: string;
  warnings?: string[];
  signalModel?: { model_id:string; counts:Record<string,number>; evaluated_windows:number; warnings:string[] };
}

export interface DatasetItem {
  id: string;
  name: string;
  category:
    | "Indian-language speech"
    | "Human speech"
    | "AI-generated speech"
    | "Code-mixed speech"
    | "Breath annotations"
    | "Number and currency pronunciation";
  language: string;
  version: string;
  license: string;
  consentVerified: boolean;
  visibility: "Private" | "Approved Public";
  samples: number;
  totalDurationSec: number;
  sampleRateHz: number;
  format: "WAV" | "MP3";
  validationIssues: {
    missingTranscripts: number;
    clippingFiles: number;
    sampleRateMismatches: number;
    duplicateChecksums: number;
  };
  updatedAt: string;
}

export interface VoiceProfile {
  id: string;
  name: string;
  sourceType: "Human Reference" | "Model Baseline" | "Measured Reference";
  language: string;
  version: string;
  sampleCount: number;
  pitchMeanHz: number | null;
  pitchRangeHz: [number | null, number | null];
  speakingRateSps: number | null;
  meanBreathMs: number | null;
  breathIntensityStdDb: number | null;
  meanPauseMs: number | null;
  speechToSilenceRatio: number | null;
  recordingCondition: string;
  analysisVersion: string;
}

export interface ModelCard {
  id: string;
  name: string;
  version: string;
  provider: string;
  category: "Text-to-Speech" | "Speech-to-Text" | "LLM" | "VAD" | "Acoustic Utility";
  languages: string[];
  status: "Primary Integration" | "Secondary Integration" | "Acoustic Utility";
  capabilities: string[];
  limitations: string;
}

export interface BenchmarkCase {
  id: string;
  category: string;
  inputText: string;
  expectedSemantic: string;
  acceptedEquivalent: string;
  baselineStatus: "pass" | "fail" | "flagged" | "pending";
  variantStatus?: "pass" | "fail" | "flagged" | "pending";
  saarasTranscript: string;
  humanVerified: boolean;
  variants?: Record<string,string>;
}

export interface BenchmarkSuite {
  id: string;
  slug: string;
  name: string;
  version: string;
  caseCount: number;
  focus: string;
  description: string;
  measurementMethod: string;
}

export interface ExperimentRecord {
  id: string;
  title: string;
  pillar: "Voice Anatomy" | "Voice Stress Lab" | "Comparison Lab";
  model: string;
  voice: string;
  language: string;
  datasetVersion: string;
  benchmarkVersion: string;
  status: "Completed" | "Needs Review" | "Pilot";
  verificationStatus: "Verified" | "Partial Review" | "Unverified";
  timestamp: string;
  summary: string;
  checksum: string;
  research?: {matched_outcome:string;clips_saved:number};
}
