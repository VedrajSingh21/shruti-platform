"use client";
import { Suspense } from "react";
import { useSearchParams } from "next/navigation";
import { AppShell } from "@/components/app-shell";
import { SectionHeader } from "@/components/ui/primitives";
import { AudioRefinementWorkspace } from "@/components/audio-refinement-workspace";
function Tool(){
  const q=useSearchParams(),asset=q.get("asset");
  const number=(name:string)=>{const value=q.get(name);return value&&/^\d{1,9}$/.test(value)?Number(value):undefined;};
  return <AudioRefinementWorkspace assetId={asset&&/^[a-f0-9]{32}$/.test(asset)?asset:undefined} startMs={number("start")} endMs={number("end")}/>;
}
export default function RefinementPage(){
  return <AppShell><div className="space-y-5">
    <SectionHeader eyebrow="Audio production" title="Refinement Editor" description="Preview and save actual audio edits as new private versions. Originals and journalistic source evidence remain unchanged."/>
    <Suspense fallback={<p>Opening audio refinement…</p>}><Tool/></Suspense>
  </div></AppShell>;
}
