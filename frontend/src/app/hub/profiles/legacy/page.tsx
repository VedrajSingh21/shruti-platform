"use client";

import React, {useState} from "react";
import { Download } from "lucide-react";
import { LibraryPicker } from "@/components/library-picker";
import { inspectLibrary } from "@/lib/audio-library";
import { AppShell } from "@/components/app-shell";
import {
  Badge,
  Button,
  Card,
  SectionHeader,
} from "@/components/ui/primitives";
import { api,useWorkspace } from "@/lib/api";
import type { VoiceProfile } from "@/lib/types";

export default function VoiceProfilesPage() {
  const {data,error,refresh}=useWorkspace();const VOICE_PROFILES=data.profiles;
  const [name,setName]=useState(""),[ids,setIds]=useState<string[]>([]),[notice,setNotice]=useState(""),[comparisonSample,setComparisonSample]=useState("");
  async function create(){try{await api("/profiles",{name,sample_ids:ids});setName("");setIds([]);setNotice("Measured profile saved.");refresh();}catch(e){setNotice(e instanceof Error?e.message:"Profile failed.");}}

  const exportProfile = async (profile: VoiceProfile) => {
    try {
    const actual=await api<VoiceProfile>("/profiles/legacy/"+profile.id);
    const blob = new Blob([JSON.stringify(actual, null, 2)], {
      type: "application/json",
    });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${profile.id}.json`;
    a.click();
    setTimeout(()=>URL.revokeObjectURL(url),1000);
    setNotice("Private measured profile exported.");
    } catch(e) {setNotice(e instanceof Error?e.message:"Profile export failed.");}
  };

  return (
    <AppShell>
      <div className="space-y-6">
        <SectionHeader
          eyebrow="Pillar 02 • Shruti Hub"
          title="Voice Profile Registry"
          description="Reusable behavioral acoustic profiles capturing pitch, breath, pause, and rhythm distributions—never unauthorized voice cloning."
        />

        <Card className="p-4 space-y-3">
          <LibraryPicker label="Select library recording for profile" onSelect={async a=>{const r=await inspectLibrary(a.id);setIds(p=>p.includes(r.id)?p:[...p,r.id]);refresh();}}/>
          <input aria-label="Profile name" placeholder="New acoustic profile" value={name} onChange={e=>setName(e.target.value)} className="rounded-lg border border-[#C8BCAB] bg-[#FFFFFF] px-3 py-2 text-xs"/>
          <div className="flex flex-wrap gap-2 text-xs">{data.samples.map(a=><label key={a.id} className="flex items-center gap-1"><input type="checkbox" checked={ids.includes(a.id)} onChange={e=>setIds(p=>e.target.checked?[...p,a.id]:p.filter(x=>x!==a.id))}/>{a.title}</label>)}</div>
          <Button variant="primary" size="sm" onClick={create} disabled={!name.trim()||!ids.length}>Save measured profile</Button>
          {(notice||error)&&<p className="text-xs text-[#986443]" role="status">{notice||error}</p>}
        </Card>
        <div className="grid gap-5 lg:grid-cols-2">
          {VOICE_PROFILES.map((vp) => (
            <Card key={vp.id} className="p-5 space-y-4">
              <div className="flex items-start justify-between gap-3">
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <h2 className="text-sm font-semibold text-[#292923]">
                      {vp.name}
                    </h2>
                    <Badge
                      variant={vp.sourceType === "Human Reference" ? "pass" : "gold"}
                    >
                      {vp.sourceType}
                    </Badge>
                  </div>
                  <p className="mt-1 text-xs text-[#5C594F]">
                    {vp.language} • {vp.version} • {vp.sampleCount} samples •{" "}
                    {vp.recordingCondition}
                  </p>
                </div>
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => exportProfile(vp)}
                >
                  <Download className="h-3.5 w-3.5" />
                  JSON
                </Button>
              </div>

              <div className="grid grid-cols-2 gap-3 rounded-lg border border-[#EBE4D7] bg-[#FFFFFF] p-3 text-xs sm:grid-cols-3">
                <div>
                  <span className="text-[#7D796D]">Mean Pitch (F0)</span>
                  <p className="font-mono-num font-semibold text-[#292923]">
                    {vp.pitchMeanHz ?? "—"} Hz
                  </p>
                </div>
                <div>
                  <span className="text-[#7D796D]">Speaking Rate</span>
                  <p className="font-mono-num font-semibold text-[#292923]">
                    {vp.speakingRateSps ?? "—"} syl/s
                  </p>
                </div>
                <div>
                  <span className="text-[#7D796D]">Mean Breath</span>
                  <p className="font-mono-num font-semibold text-[#292923]">
                    {vp.meanBreathMs ?? "—"} ms
                  </p>
                </div>
                <div>
                  <span className="text-[#7D796D]">Breath Intensity SD</span>
                  <p className="font-mono-num font-semibold text-[#292923]">
                    {vp.breathIntensityStdDb ?? "—"} dB
                  </p>
                </div>
                <div>
                  <span className="text-[#7D796D]">Mean Pause</span>
                  <p className="font-mono-num font-semibold text-[#292923]">
                    {vp.meanPauseMs ?? "—"} ms
                  </p>
                </div>
                <div>
                  <span className="text-[#7D796D]">Speech : Silence</span>
                  <p className="font-mono-num font-semibold text-[#292923]">
                    {vp.speechToSilenceRatio ?? "—"}:1
                  </p>
                </div>
              </div>
              <div className="flex flex-wrap gap-2">
                <select aria-label="Held-out recording" value={comparisonSample} onChange={e=>setComparisonSample(e.target.value)} className="rounded-lg border border-[#C8BCAB] bg-white px-3 py-2 text-xs"><option value="">Select held-out recording</option>{data.samples.map(a=><option key={a.id} value={a.id}>{a.title}</option>)}</select>
                <Button variant="outline" size="sm" disabled={!comparisonSample} onClick={async()=>{try{const record=await api<{summary:string}>("/profiles/compare",{profile_id:vp.id,sample_id:comparisonSample});setNotice(record.summary);refresh();}catch(e){setNotice(e instanceof Error?e.message:"Comparison failed.");}}}>Compare reference</Button>
              </div>
            </Card>
          ))}
        </div>
      </div>
    </AppShell>
  );
}
