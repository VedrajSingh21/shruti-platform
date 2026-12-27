import Link from "next/link";
import { AppShell } from "@/components/app-shell";
import { SpeechAtlasWorkspace } from "@/components/speech-atlas-workspace";
export default function SpeechAtlasPage(){
  return <AppShell><div className="space-y-4">
    <nav className="flex flex-wrap gap-4 text-xs text-[#75492F]" aria-label="Private speech resources">
      <Link className="underline" href="/hub/projects">Projects &amp; validation</Link>
      <Link className="underline" href="/hub/agent">Local research agent</Link>
      <Link className="underline" href="/hub/profiles">Voice profiles</Link>
      <Link className="underline" href="/hub/benchmarks">Benchmarks</Link>
      <Link className="underline" href="/hub/experiments">Experiments</Link>
      <Link className="underline" href="/labs/beta">Beta testing</Link>
      <Link className="underline" href="/hub/editorial-agent">Editorial agent</Link>
      <Link className="underline" href="/hub/datasets/legacy">Existing research datasets</Link>
    </nav>
    <SpeechAtlasWorkspace/>
  </div></AppShell>;
}
