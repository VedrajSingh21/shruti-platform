import Link from "next/link";
import { AppShell } from "@/components/app-shell";
import { VoiceProfileWorkspace } from "@/components/voice-profile-workspace";
export default function ProfilePage(){
  return <AppShell><div className="space-y-4">
    <nav className="flex flex-wrap gap-4 text-xs text-[#75492F]" aria-label="Private profile tools">
      <Link className="underline" href="/hub/datasets">Speech Atlas</Link>
      <Link className="underline" href="/studio">Voice Studio</Link>
      <Link className="underline" href="/hub/profiles/legacy">Existing research profiles</Link>
    </nav>
    <VoiceProfileWorkspace/>
  </div></AppShell>;
}
