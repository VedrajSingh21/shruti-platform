"use client";

import { useEffect,useState } from "react";
import { api } from "@/lib/api";
import { type LibraryAsset } from "@/lib/audio-library";
import { Badge,Button,Card } from "@/components/ui/primitives";

type Job={
  id:string;workspace_id:string;operation:string;status:string;created:string;started:string|null;finished:string|null;
  progress:number;attempts:number;output_ref:string|null;provider_status:number|null;error_code:string|null;
  retry_after:number|null;outcome_unknown:boolean;replay_blocked:boolean
};
type Usage={summary:{operation:string;state:string;requests:number}[]};
const active=(j:Job)=>["queued","running","cancellation_requested"].includes(j.status);

export function ProviderJobHistory({onImported}:{onImported?:(asset:LibraryAsset)=>void}){
  const [items,setItems]=useState<Job[]>([]),[total,setTotal]=useState(0),[page,setPage]=useState(0);
  const [usage,setUsage]=useState<Usage|null>(null),[notice,setNotice]=useState(""),[busy,setBusy]=useState("");
  const [revision,setRevision]=useState(0),[enabled,setEnabled]=useState<boolean|null>(null);
  useEffect(()=>{
    const controller=new AbortController();
    Promise.all([
      api<{items:Job[];total:number}>("/jobs?shared_jobs=true&limit=25&offset="+page*25,undefined,controller.signal),
      api<Usage>("/usage?limit=1",undefined,controller.signal),
      api<{live_enabled_for_account:boolean}>("/capabilities",undefined,controller.signal)
    ]).then(([jobs,limits,caps])=>{setItems(jobs.items);setTotal(jobs.total);setUsage(limits);setEnabled(caps.live_enabled_for_account);setNotice("");})
      .catch(e=>{if(!controller.signal.aborted)setNotice(e.message);});
    return()=>controller.abort();
  },[page,revision]);
  const polling=items.some(active);
  useEffect(()=>{if(!polling)return;const id=setInterval(()=>setRevision(n=>n+1),4000);return()=>clearInterval(id);},[polling]);
  const stateCounts=usage?.summary.reduce<Record<string,number>>((result,row)=>({...result,[row.state]:(result[row.state]||0)+row.requests}),{})||{};
  async function action(j:Job,operation:()=>Promise<void>){setBusy(j.id);setNotice("");try{await operation();setRevision(n=>n+1);}catch(e){setNotice(e instanceof Error?e.message:"Job action failed.");}finally{setBusy("");}}
  return <Card className="p-4 space-y-3">
    <details open={items.length>0||undefined}>
      <summary className="cursor-pointer text-sm font-semibold text-[#292923]">Provider job history & usage</summary>
      <div className="mt-3 space-y-3">
        <p className="text-xs text-[#625A50]">Actual persisted job states and request reservations, not a provider invoice or verified credit balance.</p>
        {enabled===false&&<p className="text-xs text-[#986443]">Live execution is paused. Previously queued jobs remain stored; no new requests can be dispatched.</p>}
        <div className="flex flex-wrap gap-2">{Object.entries(stateCounts).map(([state,n])=><Badge key={state} variant="neutral">{state}: {n}</Badge>)}</div>
        <div className="flex gap-2 items-center"><Button variant="outline" size="sm" onClick={()=>setRevision(n=>n+1)}>Refresh jobs</Button><span className="text-xs text-[#625A50]">{total} saved jobs</span></div>
        {!items.length&&<p className="text-xs text-[#625A50]">There are no saved shared provider jobs.</p>}
        {items.map(j=><div key={j.id} className="rounded-lg border border-[#D8CEC0] p-3 space-y-2">
          <div className="flex flex-wrap items-center gap-2"><strong className="text-sm">{j.operation.replaceAll("_"," ")}</strong><Badge variant={j.status==="completed"?"pass":j.status==="failed"?"fail":"neutral"}>{j.status.replaceAll("_"," ")}</Badge></div>
          <p className="text-xs font-mono-num break-all">{j.id} · {new Date(j.created).toLocaleString()} · {j.progress}% · attempts {j.attempts}</p>
          {j.error_code&&<p className="text-xs text-[#986443]">{j.error_code.replaceAll("_"," ")} {j.provider_status?"(HTTP "+j.provider_status+")":""} {j.retry_after?"Retry-After "+j.retry_after+" seconds":""}</p>}
          {j.outcome_unknown&&<p role="status" className="text-xs text-[#986443]">The provider may have processed this request. Identical requests are blocked from redispatch pending reconciliation.</p>}
          <div className="flex flex-wrap gap-2">
            {active(j)&&j.status!=="cancellation_requested"&&<Button variant="outline" size="sm" disabled={!!busy} onClick={()=>void action(j,async()=>{if(window.confirm("Request cancellation? Already dispatched requests may still consume credits."))await api("/jobs/"+j.id+"/cancel",{confirm:true});})}>Cancel job</Button>}
            {j.status==="completed"&&j.output_ref&&<a href={"/api/v1/assets/"+j.output_ref+"/download"} className="text-xs underline text-[#75492F]">Download actual result</a>}
            {j.status==="completed"&&j.output_ref&&j.operation==="speech_generation"&&onImported&&<Button variant="outline" size="sm" disabled={!!busy} onClick={()=>void action(j,async()=>{if(!window.confirm("Confirm permission to store this generated recording privately."))return;const a=await api<LibraryAsset>("/audio/import",{workspace_id:j.workspace_id,source:"provider",reference:j.output_ref,rights_confirmed:true});onImported(a);})}>Import completed audio</Button>}
          </div>
        </div>)}
        <div className="flex gap-2"><Button variant="outline" size="sm" disabled={page===0} onClick={()=>setPage(n=>n-1)}>Previous</Button><Button variant="outline" size="sm" disabled={(page+1)*25>=total} onClick={()=>setPage(n=>n+1)}>Next</Button></div>
        {notice&&<p role="status" className="text-xs text-[#986443]">{notice}</p>}
      </div>
    </details>
  </Card>;
}
