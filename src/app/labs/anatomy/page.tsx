import { AppShell } from "@/components/app-shell";
import { AcousticInspector } from "@/components/acoustic-inspector";
import { SectionHeader } from "@/components/ui/primitives";
import {
  SAMPLE_AI_ANALYSIS,
  SAMPLE_HUMAN_ANALYSIS,
} from "@/lib/mock-data";

export default function VoiceAnatomyPage() {
  return (
    <AppShell>
      <div className="space-y-6">
        <SectionHeader
          eyebrow="Pillar 01 • Acoustic Intelligence"
          title="Voice Anatomy"
          description="Inspect waveforms, pitch contours, energy timelines, pause distributions, and candidate breath events. Upload a local WAV/MP3 or record from your microphone for private server-side measurement after local decoding."
        />

        <AcousticInspector
          initialAnalysis={SAMPLE_HUMAN_ANALYSIS}
          alternateAnalysis={SAMPLE_AI_ANALYSIS}
        />
      </div>
    </AppShell>
  );
}
