"use client";
import {useEffect,useState} from "react";
import {api,type Sample} from "@/lib/api";
import type {BenchmarkCase} from "@/lib/types";
import {Button,Card,StatusNotice} from "@/components/ui/primitives";

const input="w-full rounded-lg border border-[#C8BCAB] bg-[#FFFFFF] px-3 py-2 text-xs text-[#292923]";
type Summary={counts:Record<string,number>;scope:string};
type Ready={live_enabled_for_account:boolean;remaining_asr_reservations:number;note:string};
export default function HumanControl({samples,cases}:{samples:Sample[];cases:BenchmarkCase[]}){
  const [open,setOpen]=useState(false),[sample,setSample]=useState(""),[caseId,setCaseId]=useState(""),[text,setText]=useState(""),[truth,setTruth]=useState<"correct"|"incorrect">("correct"),[reviewer,setReviewer]=useState(""),[confirmed,setConfirmed]=useState(false),[consent,setConsent]=useState(false),[credit,setCredit]=useState(false),[fictional,setFictional]=useState(false),[summary,setSummary]=useState<Summary|null>(null),[ready,setReady]=useState<Ready|null>(null),[notice,setNotice]=useState(""),[busy,setBusy]=useState(false);
  const message=(e:unknown)=>e instanceof Error?e.message:"Request failed.";
  useEffect(()=>{if(!open)return;const c=new AbortController();Promise.all([api<Summary>("/research/controls",undefined,c.signal),api<Ready>("/research/readiness",undefined,c.signal)]).then(([a,b])=>{setSummary(a);setReady(b);}).catch(e=>{if(!c.signal.aborted)setNotice(message(e));});return()=>c.abort();},[open]);
  async function refresh(){const [s,r]=await Promise.all([api<Summary>("/research/controls"),api<Ready>("/research/readiness")]);setSummary(s);setReady(r);}
  async function run(){
    if(!window.confirm("Reserve one ASR call for this independently reviewed human recording? Confirm free credits, fictional content and permission to send the recording to the provider."))return;
    setBusy(true);try{const r=await api<{summary:string}>("/research/controls",{sample_id:sample,case_id:caseId,known_spoken_text:text,truth,independent_reviewer:reviewer,independent_review_confirmed:true,consent_to_provider:true,fictional_only:true,free_credit_confirmed:true});setNotice(r.summary);await refresh();}catch(e){setNotice(message(e));}finally{setBusy(false);}
  }
  return <Card className="p-4 space-y-3">
    <div className="flex items-center justify-between gap-3"><h2 className="text-sm font-semibold">ASR-only human controls</h2><Button variant="outline" size="sm" onClick={()=>setOpen(v=>!v)}>{open?"Close controls":"Open controls"}</Button></div>
    {open&&<><p className="text-xs text-[#5C594F]">Test the evaluator itself on actual independently reviewed correct or deliberately incorrect consenting human recordings; no TTS calls.</p>
      {ready&&<StatusNotice title="Free-credit gate">{ready.live_enabled_for_account?ready.remaining_asr_reservations+" reserved ASR slots remain.": "Live control execution is disabled for this account."} {ready.note}</StatusNotice>}
      <div className="grid gap-3 sm:grid-cols-2"><select aria-label="Human control recording" className={input} value={sample} onChange={e=>setSample(e.target.value)}><option value="">Select human reference</option>{samples.filter(s=>s.sourceType==="human_reference").map(s=><option key={s.id} value={s.id}>{s.title}</option>)}</select><select aria-label="Control benchmark case" className={input} value={caseId} onChange={e=>setCaseId(e.target.value)}><option value="">Select typed case</option>{cases.map(c=><option key={c.id} value={c.id}>{c.id} · {c.category}</option>)}</select>
      <select aria-label="Confirmed spoken ground truth" className={input} value={truth} onChange={e=>setTruth(e.target.value as typeof truth)}><option value="correct">Correct spoken value</option><option value="incorrect">Deliberately incorrect spoken value</option></select><input className={input} placeholder="Independent reviewer" value={reviewer} onChange={e=>setReviewer(e.target.value)}/></div>
      <textarea aria-label="Known spoken text" className={input} placeholder="Independently reviewed exact spoken text" value={text} onChange={e=>setText(e.target.value)} rows={2}/>
      <div className="space-y-2 text-xs"><label className="block"><input type="checkbox" checked={confirmed} onChange={e=>setConfirmed(e.target.checked)}/> Independently reviewed actual spoken ground truth.</label><label className="block"><input type="checkbox" checked={consent} onChange={e=>setConsent(e.target.checked)}/> Permission to send this consenting human recording to Sarvam.</label><label className="block"><input type="checkbox" checked={fictional} onChange={e=>setFictional(e.target.checked)}/> Fictional non-sensitive content.</label><label className="block"><input type="checkbox" checked={credit} onChange={e=>setCredit(e.target.checked)}/> Verified free balance and no billing liability.</label></div>
      <div className="flex flex-wrap gap-2"><Button variant="primary" size="sm" disabled={busy||!ready?.live_enabled_for_account||!ready.remaining_asr_reservations||!sample||!caseId||!text.trim()||!reviewer.trim()||!confirmed||!consent||!fictional||!credit} onClick={run}>Execute one ASR control</Button><Button variant="outline" size="sm" onClick={()=>refresh().catch(e=>setNotice(message(e)))}>Refresh control report</Button></div>
      {notice&&<p className="text-xs text-[#986443]" role="status">{notice}</p>}
      {summary&&<div className="space-y-1 text-xs text-[#5C594F]"><p>{Object.entries(summary.counts).map(([k,v])=>k.replaceAll("_"," ")+": "+v).join(" · ")}</p><p>{summary.scope}</p></div>}
    </>}
  </Card>;
}
