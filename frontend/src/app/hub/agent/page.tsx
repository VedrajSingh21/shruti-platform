"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { AppShell } from "@/components/app-shell";
import { Badge, Button, Card, SectionHeader, StatusNotice } from "@/components/ui/primitives";
import { WorkspaceLinks } from "@/components/workspace-links";
import { api, useWorkspace } from "@/lib/api";
import { type AgentCapabilities, type AgentGoal, type AgentInput, type AgentRun, type AgentSummary, getAgentRun, getAgentRuns, message, readable, downloadJson } from "@/lib/research-workspace";

const field = "w-full rounded-lg border border-[#C8BCAB] bg-white px-3 py-2 text-sm";
const recordingGoals = new Set<AgentGoal>(["inspect_recording", "compare_recordings", "measure_variability"]);
const labels: Record<AgentGoal,string> = { workspace_audit:"Audit workspace", validate_dataset:"Validate a dataset", inspect_recording:"Inspect recording", compare_recordings:"Compare two recordings", measure_variability:"Measure repeat variability", screen_transcript:"Screen written transcript", review_evidence:"Review evidence", next_experiment:"Plan next experiment", prepare_pair:"Prepare controlled pair" };

export default function ResearchAgentPage(){
  const { data, error: workspaceError, refresh } = useWorkspace();
  const [capabilities,setCapabilities] = useState<AgentCapabilities|null>(null);
  const [runs,setRuns] = useState<AgentSummary[]>([]);
  const [goal,setGoal] = useState<AgentGoal>("next_experiment");
  const [dataset,setDataset] = useState("");
  const [samples,setSamples] = useState<string[]>([]);
  const [caseId,setCaseId] = useState("P01");
  const [transcript,setTranscript] = useState("");
  const [fictional,setFictional] = useState(false);
  const [representation,setRepresentation] = useState("");
  const [run,setRun] = useState<AgentRun|null>(null);
  const [approved,setApproved] = useState(false);
  const [busy,setBusy] = useState(false);
  const [notice,setNotice] = useState("");
  const [error,setError] = useState("");
  useEffect(()=>{
    const c=new AbortController();
    Promise.all([api<AgentCapabilities>("/agent/tools",undefined,c.signal),getAgentRuns(c.signal)]).then(([a,r])=>{setCapabilities(a);setRuns(r.runs);}).catch(e=>{if(!c.signal.aborted)setError(message(e));});
    return ()=>c.abort();
  },[]);
  const caseRequired=goal==="prepare_pair"||goal==="screen_transcript";
  const selectedCase=data.cases.find(c=>c.id===caseId);
  const sampleLimit=goal==="inspect_recording"?1:goal==="compare_recordings"?2:32;
  const invalid=goal==="validate_dataset"&&!dataset || recordingGoals.has(goal)&&(samples.length<(goal==="inspect_recording"?1:2)||samples.length>sampleLimit) || caseRequired&&!selectedCase || goal==="screen_transcript"&&(!fictional||!transcript.trim());
  function resetGoal(next:AgentGoal){setGoal(next);setSamples([]);setRepresentation("");setFictional(false);setNotice("");setError("");}
  async function execute(){
    if(busy||invalid)return;
    setBusy(true);setApproved(false);setNotice("");setError("");setRun(null);
    const input:AgentInput={goal,max_steps:8};
    if(goal==="validate_dataset")input.dataset_id=dataset;
    if(recordingGoals.has(goal))input.sample_ids=samples;
    if(caseRequired)input.case_id=caseId;
    if(goal==="prepare_pair"&&representation)input.representation=representation;
    if(goal==="screen_transcript"){input.transcript=transcript.trim();input.fictional_only=fictional;}
    try{const r=await api<AgentRun>("/agent/runs",input);setRun(r);setRuns((await getAgentRuns()).runs);}catch(e){setError(message(e));}finally{setBusy(false);}
  }
  async function openRun(id:string){setBusy(true);setApproved(false);setError("");setNotice("");setRun(null);try{setRun(await getAgentRun(id));}catch(e){setError(message(e));}finally{setBusy(false);}}
  async function apply(){
    if(!run?.proposal||run.applied_experiment||!approved||busy)return;
    setBusy(true);setError("");setNotice("");
    try{const r=await api<{status:string;experiment_id:string;provider_calls:number}>("/agent/runs/"+run.id+"/apply",{approval_checksum:run.proposal.approval_checksum,confirm:true});setApproved(false);setNotice(`${readable(r.status)} • ${r.provider_calls} provider calls`);setRun(await getAgentRun(run.id));setRuns((await getAgentRuns()).runs);refresh();}catch(e){setError(message(e));}finally{setBusy(false);}
  }
  return <AppShell><div className="space-y-6">
    <SectionHeader eyebrow="Private workspace · Research Intelligence" title="Research Agent" description="Choose a goal. Shruti follows a bounded local tool policy, records evidence and recommends the next research action." actions={<WorkspaceLinks/>}/>
    <StatusNotice title="Local tools, not a chatbot">{capabilities?.default_policy||"The agent cannot run paid providers, fabricate listening judgments or execute arbitrary code."}</StatusNotice>
    {(error||workspaceError)&&<p role="alert" className="rounded-lg border border-[#D8CEC0] bg-[#FFFDFA] p-3 text-sm text-[#A32E39]">{error||workspaceError}</p>}
    <div className="grid min-w-0 gap-5 xl:grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)]">
      <Card className="space-y-4 p-5"><div className="flex justify-between items-center"><h2 className="font-semibold">Choose a research goal</h2><Badge variant="myna">9 goals</Badge></div>
        <label className="block space-y-1 text-xs font-medium">Goal<select aria-label="Goal" className={field} value={goal} onChange={e=>resetGoal(e.target.value as AgentGoal)} disabled={busy}>{Object.entries(labels).map(([id,label])=><option key={id} value={id}>{label}</option>)}</select></label>
        <p className="text-sm text-[#625A50]">{capabilities?.goals[goal]||"Select the operation to run against private workspace evidence."}</p>
        {goal==="validate_dataset"&&<label className="block space-y-1 text-xs">Dataset<select aria-label="Dataset" className={field} value={dataset} onChange={e=>setDataset(e.target.value)}><option value="">Choose a private dataset</option>{data.datasets.map(d=><option key={d.id} value={d.id}>{d.name} · {d.version}</option>)}</select></label>}
        {recordingGoals.has(goal)&&<fieldset className="space-y-2"><legend className="text-xs font-medium">Select private recordings (up to {sampleLimit})</legend>{!data.samples.length&&<p className="text-xs text-[#625A50]">Upload a permitted recording in <Link href="/labs/anatomy/legacy" className="underline">legacy research inspector</Link>.</p>}<div className="max-h-48 space-y-2 overflow-auto">{data.samples.map(s=><label key={s.id} className="flex items-start gap-2 text-sm"><input type="checkbox" checked={samples.includes(s.id)} disabled={busy||(!samples.includes(s.id)&&samples.length>=sampleLimit)} onChange={e=>setSamples(ids=>e.target.checked?[...ids,s.id]:ids.filter(id=>id!==s.id))}/>{s.title}</label>)}</div></fieldset>}
        {caseRequired&&<label className="block space-y-1 text-xs">Fictional benchmark case<select aria-label="Fictional benchmark case" className={field} value={caseId} onChange={e=>{setCaseId(e.target.value);setRepresentation("");}}>{data.cases.filter(c=>c.id!=="P06").map(c=><option key={c.id} value={c.id}>{c.id} · {c.category}</option>)}</select></label>}
        {goal==="prepare_pair"&&<label className="block space-y-1 text-xs">Representation<select aria-label="Representation" className={field} value={representation} onChange={e=>setRepresentation(e.target.value)}><option value="">Let agent select a valid variant</option>{Object.keys(selectedCase?.variants||{}).map(v=><option key={v} value={v}>{readable(v)}</option>)}</select></label>}
        {goal==="screen_transcript"&&<><label className="block space-y-1 text-xs">Written transcript<textarea className={field} maxLength={500} rows={3} value={transcript} onChange={e=>setTranscript(e.target.value)}/></label><label className="flex gap-2 text-sm"><input type="checkbox" checked={fictional} onChange={e=>setFictional(e.target.checked)}/> This input is fictional and permitted.</label></>}
        <Button disabled={busy||Boolean(invalid)||!capabilities||Boolean(workspaceError)} onClick={execute}>{busy?"Working…":"Run research agent"}</Button>
      </Card>
      <Card className="space-y-3 p-5 min-w-0"><h2 className="font-semibold">Private run history</h2>{!runs.length&&<p className="text-sm text-[#625A50]">No saved agent runs yet.</p>}<div className="max-h-96 overflow-auto space-y-2">{runs.map(r=><button key={r.id} disabled={busy} onClick={()=>openRun(r.id)} className="w-full rounded-lg border border-[#D8CEC0] bg-white p-3 text-left hover:bg-[#EFE8DC] disabled:opacity-50"><div className="flex items-center justify-between gap-2"><span className="text-sm font-medium">{r.goal?labels[r.goal]:"Unresolved goal"}</span><Badge>{readable(r.status)}</Badge></div><p className="mt-1 text-xs text-[#625A50]">{r.summary}</p><p className="mt-1 text-[11px] text-[#70675C]">{r.created}</p></button>)}</div></Card>
    </div>
    {run&&<Card className="space-y-5 p-5 min-w-0"><div className="flex flex-wrap gap-2 justify-between items-center"><h2 className="font-semibold">Actual run result</h2><div className="flex gap-2"><Badge variant={run.status==="complete"?"pass":"warn"}>{readable(run.status)}</Badge><Button size="sm" variant="outline" onClick={()=>downloadJson(run,`shruti-agent-${run.id}.json`)}>Export private audit</Button></div></div><p>{run.summary}</p><p className="text-xs break-all text-[#625A50]">{run.steps_used}/{run.step_limit} tool steps · {run.provider_calls} provider calls · Audit SHA-256: {run.audit_sha256}</p>
      <div className="grid gap-4 md:grid-cols-2"><div className="space-y-2"><h3 className="text-sm font-semibold">Findings</h3>{run.findings.map((f,i)=><p key={i} className="rounded-lg bg-[#F5F0E7] p-2 text-sm"><Badge>{readable(f.status)}</Badge> {f.text}</p>)}{!run.findings.length&&<p className="text-xs">No observations recorded.</p>}</div><div className="space-y-2"><h3 className="text-sm font-semibold">Recommended next actions</h3>{run.next_actions.map((a,i)=><p key={i} className="rounded-lg bg-[#F5F0E7] p-2 text-sm">{a.action}{a.target&&<span className="block text-xs text-[#75492F]">{readable(a.target)}</span>}</p>)}</div></div>
      {run.proposal&&<div className="rounded-xl border border-[#C8BCAB] p-4 space-y-3"><h3 className="font-semibold">Exact controlled draft</h3><div className="grid gap-3 sm:grid-cols-2"><div><p className="text-xs text-[#75492F]">Baseline</p><p>{run.proposal.payload.baseline}</p></div><div><p className="text-xs text-[#75492F]">Variant</p><p>{run.proposal.payload.variant}</p></div></div><p className="text-xs break-all">{run.proposal.approval_checksum}</p><details><summary className="cursor-pointer text-sm">Exact settings and typed screen (not speech evidence)</summary><pre className="mt-2 max-h-72 overflow-auto whitespace-pre-wrap break-all text-xs">{JSON.stringify(run.proposal.payload,null,2)}</pre></details>{run.applied_experiment?<p className="text-sm">Draft saved: <Link className="underline text-[#75492F]" href="/hub/experiments">Open Experiment Repository</Link></p>:<><label className="flex gap-2 text-sm"><input type="checkbox" checked={approved} onChange={e=>setApproved(e.target.checked)}/> I approve saving this exact private draft only. No synthesis or provider request.</label><Button disabled={!approved||busy||run.status!=="complete"} onClick={apply}>Save approved draft</Button></>}{notice&&<p role="status" className="text-sm">{notice}</p>}</div>}
      <div className="space-y-2"><h3 className="text-sm font-semibold">Tool evidence trace</h3>{run.trace.map(t=><details key={t.step} className="rounded-lg border border-[#D8CEC0] p-3"><summary className="cursor-pointer text-sm">{t.step}. {readable(t.tool)} · {t.status} · {t.elapsed_ms}ms</summary>{t.error&&<p className="text-sm text-[#A32E39]">{t.error}</p>}{t.observation_sha256&&<p className="mt-2 text-xs break-all">SHA-256: {t.observation_sha256}</p>}<pre className="mt-2 max-h-72 overflow-auto whitespace-pre-wrap break-all text-xs">{JSON.stringify(t.observation,null,2)}</pre></details>)}</div>
    </Card>}
  </div></AppShell>;
}
