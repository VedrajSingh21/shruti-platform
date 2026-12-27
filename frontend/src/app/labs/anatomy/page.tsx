import Link from "next/link";
import { AppShell } from "@/components/app-shell";
import { SectionHeader } from "@/components/ui/primitives";
import { VoiceAnatomyWorkspace } from "@/components/voice-anatomy-workspace";
export default function VoiceAnatomyPage() {
  return <AppShell><div className="space-y-6">
    <SectionHeader eyebrow="Pillar 01 • Acoustic Intelligence" title="Voice Anatomy" description="Inspect actual recording features, measured regions and annotations without altering original audio." actions={<Link href="/labs/anatomy/legacy" className="text-sm underline text-[#75492F]">Legacy research inspector</Link>}/>
    <VoiceAnatomyWorkspace/>
  </div></AppShell>;
}
