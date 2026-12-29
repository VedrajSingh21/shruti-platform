import Link from "next/link";
import { AudioWaveform, FlaskConical } from "lucide-react";
import { VoiceStudio } from "@/components/voice-studio";
import { HostedVoiceTrial } from "@/components/hosted-voice-trial";
import { AppShell } from "@/components/app-shell";
import { Card, SectionHeader, StatusNotice } from "@/components/ui/primitives";

export default function VoiceStudioPage() {
  return (
    <AppShell>
      <div className="space-y-6">
        <SectionHeader
          eyebrow="Voice Studio"
          title="Voice Studio · Speech Production"
          description="Write and preserve your own narration scripts, generate real speech, and reuse recordings across Shruti."
          actions={<Link href="/labs/anatomy" className="inline-flex items-center gap-2 rounded-lg border border-[#C8BCAB] bg-[#FAF7F2] px-3.5 py-2 text-xs font-medium hover:bg-[#EBE4D7]"><AudioWaveform className="h-3.5 w-3.5"/> Open Voice Anatomy</Link>}
        />
        <HostedVoiceTrial/>
        <VoiceStudio/>
        <StatusNotice title="API Key Safety">
          Production synthesis requires authorized server configuration and verified free credits. Credentials never enter the browser. Only actual provider responses can become recordings.
        </StatusNotice>
        <Card className="p-5 space-y-3">
          <div className="flex items-center gap-2"><FlaskConical className="h-5 w-5 text-[#986443]"/><h2 className="text-sm font-semibold">Controlled speech research</h2></div>
          <p className="text-sm text-[#5C594F]">Create an original baseline and controlled variants, select documented model settings, preview request counts and approve the exact manifest in Beta Testing Lab. Existing written drafts and listening evidence remain in the experiment repository. No live call occurs when creating a draft.</p>
          <div className="flex flex-wrap gap-3"><Link href="/labs/beta" className="rounded-lg bg-[#75492F] px-3 py-2 text-sm text-white hover:bg-[#633D28]">Open Beta Testing Lab</Link><Link href="/hub/experiments" className="rounded-lg border border-[#9C8E7E] px-3 py-2 text-sm text-[#75492F] hover:bg-[#EFE8DC]">Open saved experiments</Link><Link href="/labs/stress" className="rounded-lg border border-[#9C8E7E] px-3 py-2 text-sm text-[#75492F] hover:bg-[#EFE8DC]">Existing research protocol</Link></div>
        </Card>
      </div>
    </AppShell>
  );
}
