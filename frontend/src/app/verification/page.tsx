"use client";
import { Suspense } from "react";
import { useSearchParams } from "next/navigation";
import { AppShell } from "@/components/app-shell";
import { SectionHeader } from "@/components/ui/primitives";
import { SpeechVerificationWorkspace } from "@/components/speech-verification-workspace";
function Tool() {
  const q=useSearchParams();
  const id=(name:string)=>{const value=q.get(name);return value&&/^[a-f0-9]{32}$/.test(value)?value:undefined;};
  return <SpeechVerificationWorkspace assetId={id("asset")} storyId={id("story")} variantId={id("variant")} runId={id("run")}/>;
}
export default function VerificationPage(){
  return <AppShell><div className="space-y-5">
    <SectionHeader eyebrow="Editorial evidence" title="Speech Verification" description="Bind expected claims to actual speech evidence. Treat ASR discrepancies as candidates until a human reviewer evaluates the recording."/>
    <Suspense fallback={<p>Opening verification workspace…</p>}><Tool/></Suspense>
  </div></AppShell>;
}
