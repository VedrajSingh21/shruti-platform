"use client";

import { useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";
import type { DatasetItem } from "@/lib/types";
import { activeJob, datasetVersion, downloadJson, listJobs, message, readable, type ValidationJob } from "@/lib/research-workspace";
import { Badge, Button, Card } from "@/components/ui/primitives";

export function ValidationJobs({datasets}:{datasets:DatasetItem[]}){
  const [jobs,setJobs]=useState<ValidationJob[]>([]),[selected,setSelected]=useState(""),[detail,setDetail]=useState<ValidationJob|null>(null);
  const [busy,setBusy]=useState(false),[notice,setNotice]=useState(""),[pollRound,setPollRound]=useState(0);
  const pending=useRef<{fingerprint:string;key:string}|null>(null);
  const polling=jobs.some(activeJob);
  const chosen=datasets.find(d=>d.id===selected);
  const version=chosen?datasetVersion(chosen.version):null;
  useEffect(()=>{const c=new AbortController();listJobs(c.signal).then(r=>setJobs(r.items)).catch(e=>{if(!c.signal.aborted)setNotice(message(e));});return()=>c.abort();},[]);
  useEffect(()=>{
    if(!polling)return;
    const c=new AbortController();let attempts=0;let timer:ReturnType<typeof setTimeout>;
    const poll=async()=>{try{const r=await listJobs(c.signal);if(c.signal.aborted)return;setJobs(r.items);if(!r.items.some(activeJob))return;if(++attempts>=30){setNotice("Polling paused after one minute. Refresh to continue checking active jobs.");return;}timer=setTimeout(poll,2000);}catch(e){if(!c.signal.aborted)setNotice(message(e));}};
    timer=setTimeout(poll,2000);return()=>{c.abort();clearTimeout(timer);};
  },[polling,pollRound]);
  async function refresh(){setBusy(true);try{setJobs((await listJobs()).items);setPollRound(n=>n+1);setNotice("Job history refreshed.");}catch(e){setNotice(message(e));}finally{setBusy(false);}}
  async function queue(){
    if(!chosen||!version||busy)return;setBusy(true);setNotice("");
    const fingerprint=`${chosen.id}:${version}`;
    if(pending.current?.fingerprint!==fingerprint)pending.current={fingerprint,key:crypto.randomUUID()};
    try{const job=await api<ValidationJob>("/jobs/dataset-validation",{dataset_id:chosen.id,version,idempotency_key:pending.current.key});pending.current=null;setDetail(job);setJobs((await listJobs()).items);setPollRound(n=>n+1);setNotice("Validation queued for that exact dataset version. No provider calls.");}catch(e){setNotice(message(e));}finally{setBusy(false);}
  }
  async function open(id:string){setBusy(true);setNotice("");try{setDetail(await api<ValidationJob>("/jobs/"+id));}catch(e){setNotice(message(e));}finally{setBusy(false);}}
  async function mutate(job:ValidationJob, action:"cancel"|"delete"){
    if(!window.confirm(action==="cancel"?"Cancel this queued read-only validation?":"Delete this terminal job record? Dataset and recordings will remain."))return;
    setBusy(true);try{await api(`/jobs/${job.id}/${action}`,{confirm:true});if(detail?.id===job.id)setDetail(null);setJobs((await listJobs()).items);setNotice(action==="cancel"?"Job cancelled.":"Job history removed.");}catch(e){setNotice(message(e));}finally{setBusy(false);}
  }
  return <Card className="space-y-4 p-5"><div className="flex flex-wrap gap-2 justify-between items-center"><div><h2 className="font-semibold">Durable dataset validation jobs</h2><p className="text-xs text-[#625A50]">Read-only technical checks against the exact recorded version. Jobs survive server restarts; no paid inference.</p></div><Button size="sm" variant="outline" disabled={busy} onClick={refresh}>Refresh jobs</Button></div>
    <div className="flex flex-wrap gap-2"><select aria-label="Dataset for validation" className="min-w-0 flex-1 rounded-lg border border-[#C8BCAB] bg-white px-3 py-2 text-sm" value={selected} onChange={e=>setSelected(e.target.value)} disabled={busy}><option value="">Choose private dataset</option>{datasets.map(d=><option key={d.id} value={d.id}>{d.name} · {d.version}</option>)}</select><Button onClick={queue} disabled={busy||!version}>Queue validation</Button></div>
    {notice&&<p role="status" className="text-sm text-[#75492F]">{notice}</p>}
    {!jobs.length&&<p className="text-sm text-[#625A50]">No validation jobs yet.</p>}
    <div className="max-h-80 overflow-auto space-y-2">{jobs.map(j=><div key={j.id} className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-[#D8CEC0] bg-white p-3"><div className="min-w-0"><div className="flex flex-wrap items-center gap-2"><span className="text-sm font-semibold">{datasets.find(d=>d.id===j.input.dataset_id)?.name||"Historical dataset"} · v{j.input.version}</span><Badge variant={j.state==="succeeded"?"pass":j.state==="failed"?"fail":"neutral"}>{j.state}</Badge></div><p className="text-xs text-[#625A50]">{j.attempts} attempts · {j.updated}{j.error?` · ${readable(j.error)}`:""}</p></div><div className="flex flex-wrap gap-2"><Button size="sm" variant="outline" disabled={busy} onClick={()=>open(j.id)}>View result</Button>{j.state==="queued"&&<Button size="sm" variant="outline" disabled={busy} onClick={()=>mutate(j,"cancel")}>Cancel</Button>}{!activeJob(j)&&<Button size="sm" variant="outline" disabled={busy} onClick={()=>mutate(j,"delete")}>Delete history</Button>}</div></div>)}</div>
    {detail&&<div className="space-y-2 rounded-lg border border-[#C8BCAB] p-3"><div className="flex flex-wrap gap-2 justify-between items-center"><h3 className="font-medium text-sm">Pinned job result · {detail.state}</h3><div className="flex gap-2"><Button size="sm" variant="outline" disabled={busy} onClick={()=>open(detail.id)}>Refresh result</Button>{detail.result&&<Button size="sm" variant="outline" onClick={()=>downloadJson(detail,`shruti-validation-${detail.id}.json`)}>Export result</Button>}</div></div>{detail.result?<><p className="text-sm">{detail.result.valid_integrity?"Byte-level integrity checks passed. Review metadata flags separately.":"Technical integrity issues found."}</p><p className="text-xs break-all">Manifest SHA-256: {detail.result.manifest_sha256}</p>{detail.result.issues.map((issue,i)=><p key={i} className="text-xs">{readable(issue.issue)}{issue.sample_id?` · ${issue.sample_id}`:""}</p>)}<details><summary className="cursor-pointer text-xs">Full private result</summary><pre className="max-h-72 overflow-auto whitespace-pre-wrap break-all text-xs">{JSON.stringify(detail.result,null,2)}</pre></details></>:<p className="text-sm text-[#625A50]">{detail.error?readable(detail.error):"No result recorded yet. Refresh after completion."}</p>}</div>}
  </Card>;
}
