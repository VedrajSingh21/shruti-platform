"use client";

import { useState } from "react";
import { ResearchControls,BlindListeningControls } from "@/components/research-controls";
import { AttachedLibrary,LibraryPicker } from "@/components/library-picker";
import { AppShell } from "@/components/app-shell";
import { Badge, Button, Card, SectionHeader } from "@/components/ui/primitives";
import { api, useWorkspace } from "@/lib/api";
import { message } from "@/lib/research-workspace";

export default function ExperimentsPage() {
  const {data,error,refresh}=useWorkspace();
  const [selected,setSelected]=useState("");
  const [detail,setDetail]=useState<{id:string;data:unknown}|null>(null);
  const [notice,setNotice]=useState("");
  const [busy,setBusy]=useState(false);
  const [attachmentRevision,setAttachmentRevision]=useState(0);
  async function inspect(id:string){setBusy(true);setNotice("");try{setDetail({id,data:await api("/experiments/"+id)});}catch(e){setNotice(message(e));}finally{setBusy(false);}}
  async function exportEvidence(id:string){setBusy(true);setNotice("");try{const response=await fetch("/api/v1/experiments/"+id+"/export",{credentials:"same-origin",cache:"no-store"});if(!response.ok)throw Error("Private evidence export failed. Sign in and try again.");const url=URL.createObjectURL(await response.blob());const a=document.createElement("a");a.href=url;a.download=`shruti-experiment-${id}.json`;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);setNotice("Private evidence exported; no raw WAV included.");}catch(e){setNotice(message(e));}finally{setBusy(false);}}
  const open=(id:string)=>{setSelected(id);refresh();};
  const EXPERIMENTS=data.experiments;
  return (
    <AppShell>
      <div className="space-y-6">
        {error&&<p role="status" className="text-xs text-[#986443]">{error}</p>}
        <SectionHeader
          eyebrow="Pillar 02 • Shruti Hub"
          title="Experiment Repository"
          description="Reproducible experiment records pinned with model version, dataset version, benchmark version, checksum, and human verification status."
        />

        {notice&&<p role="status" className="text-sm text-[#75492F]">{notice}</p>}
        <BlindListeningControls/>
        {selected&&<ResearchControls key={selected} id={selected} onNew={open}/>}
        <div className="space-y-4">
          {EXPERIMENTS.map((exp) => (
            <Card key={exp.id} className="p-5 space-y-3">
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div>
                  <h2 className="text-sm font-semibold text-[#292923]">{exp.title}</h2>
                  <p className="font-mono-num break-all text-[11px] text-[#986443]">
                    {exp.id} • {exp.pillar} • {exp.timestamp}
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <Badge variant={exp.status === "Needs Review" ? "warn" : "gold"}>
                    {exp.status}
                  </Badge>
                  <Badge variant="neutral">{exp.verificationStatus}</Badge>
                </div>
              </div>

              <p className="text-xs text-[#5C594F]">{exp.summary}</p>
              <div className="flex flex-wrap gap-2">{exp.research&&<Button variant="outline" size="sm" onClick={()=>open(exp.id)}>Open research controls</Button>}<Button variant="outline" size="sm" disabled={busy} onClick={()=>inspect(exp.id)}>Inspect private evidence</Button><Button variant="outline" size="sm" disabled={busy} onClick={()=>exportEvidence(exp.id)}>Export evidence JSON</Button></div>
              <LibraryPicker label="Attach library audio to experiment" onSelect={async a=>{await api("/audio/"+a.id+"/attach",{kind:"experiment",target_id:exp.id});setNotice("Library asset attached; no experimental verdict was created.");setAttachmentRevision(n=>n+1);}}/>
              <AttachedLibrary kind="experiment" target={exp.id} revision={attachmentRevision}/>
              {detail?.id===exp.id&&<details open><summary className="cursor-pointer text-xs">Exact saved evidence</summary><pre className="mt-2 max-h-80 overflow-auto whitespace-pre-wrap break-all text-xs">{JSON.stringify(detail.data,null,2)}</pre></details>}

              <div className="grid min-w-0 grid-cols-2 gap-3 border-t border-[#EBE4D7] pt-3 text-xs sm:grid-cols-4">
                <div>
                  <span className="text-[#7D796D]">Model</span>
                  <p className="font-mono-num font-medium text-[#292923]">{exp.model}</p>
                </div>
                <div>
                  <span className="text-[#7D796D]">Dataset Version</span>
                  <p className="font-mono-num font-medium text-[#292923]">{exp.datasetVersion}</p>
                </div>
                <div>
                  <span className="text-[#7D796D]">Benchmark</span>
                  <p className="font-mono-num font-medium text-[#292923]">{exp.benchmarkVersion}</p>
                </div>
                <div>
                  <span className="text-[#7D796D]">Checksum</span>
                  <p className="font-mono-num break-all font-medium text-[#292923]">{exp.checksum}</p>
                </div>
              </div>
            </Card>
          ))}
        </div>
      </div>
    </AppShell>
  );
}
