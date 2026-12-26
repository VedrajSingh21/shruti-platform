import { AppShell } from "@/components/app-shell";
import { AcousticInspector } from "@/components/acoustic-inspector";
import { SectionHeader } from "@/components/ui/primitives";


export default function VoiceAnatomyPage() {
  return (
    <AppShell>
      <div className="space-y-6">
        <SectionHeader
          eyebrow="Pillar 01 • Acoustic Intelligence"
          title="Voice Anatomy"
          description="Inspect waveforms, pitch contours, energy timelines, pause distributions, and candidate breath events. Select or upload a real library recording for private server-side measurement."
        />

        <AcousticInspector/>
      </div>
    </AppShell>
  );
}
