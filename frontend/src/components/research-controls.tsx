"use client";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { Badge, Button, Card, StatusNotice } from "@/components/ui/primitives";

type Readiness={database:string;schema_version:number;oauth_configured:boolean;live_enabled_for_account:boolean;provider_configured:boolean;remaining_tts_reservations:number;remaining_asr_reservations:number;can_reserve_pair:boolean;note:string};
type Run={id:string;role:string;stage:string;sample_id:string|null;transcript:string|null;failure:string|null;automated_screen:{status:string}|null};
type Detail={record:{id:string;checksum:string;title:string;summary:string;execution_state?:string};draft:{baseline:string;variant:string;language:string;expression:string;pace:number;case_id?:string;script_screens?:Record<string,{status:string}>};runs:Run[];listening:{clips_saved:number;matched_outcome:string;reviewer_claimed:boolean;invitation_active:boolean;invitation_revoked:boolean;identical_clip_digests:boolean};confirmation:{root:string;repeat_count:number;baseline_failures:number;variant_failures:number;threshold_reached:boolean|null;counts:Record<string,number>;repeats:{experiment_id:string;index:number;matched_outcome:string}[]}};
type Trial={id:string;label:string;heard:string|null;judgment:string|null;script?:string;role?:string;expected?:{type:string;expected:string;target_role:string}[]};
type BlindReview={review_id:string;revealed:boolean;trials:Trial[];scope:string};
const input="w-full rounded-lg border border-[#C8BCAB] bg-[#FFFFFF] px-3 py-2 text-xs text-[#292923]";
const message=(e:unknown)=>e instanceof Error?e.message:"Request failed.";

export function ResearchControls({id,onNew}:{id:string;onNew:(id:string)=>void}){
  const [detail,setDetail]=useState<Detail|null>(null),[ready,setReady]=useState<Readiness|null>(null);
  const [notice,setNotice]=useState(""),[busy,setBusy]=useState(false),[reviewer,setReviewer]=useState(""),[reviewed,setReviewed]=useState(false),[credit,setCredit]=useState(false),[fictional,setFictional]=useState(false),[invite,setInvite]=useState("");
  // Poll only reads; a provider job can start only by the explicit execution button.
  useEffect(()=>{
    const controller=new AbortController();
    const load=async()=>{
      try{
        const [pair,r]=await Promise.all([api<Detail>("/research/pairs/"+id,undefined,controller.signal),api<Readiness>("/research/readiness",undefined,controller.signal)]);
        if(!controller.signal.aborted){setDetail(pair);setReady(r);}
      }catch(e){if(!controller.signal.aborted)setNotice(message(e));}
    };
    void load();return()=>controller.abort();
  },[id]);
  const active=!!detail?.runs.some(x=>["reserved","tts_started","tts_saved","asr_started"].includes(x.stage));
  useEffect(()=>{if(!active)return;const c=new AbortController();const timer=window.setInterval(()=>api<Detail>("/research/pairs/"+id,undefined,c.signal).then(setDetail).catch(e=>{if(!c.signal.aborted)setNotice(message(e));}),1500);return()=>{c.abort();window.clearInterval(timer);};},[active,id]);
  const reload=async()=>{const [d,r]=await Promise.all([api<Detail>("/research/pairs/"+id),api<Readiness>("/research/readiness")]);setDetail(d);setReady(r);};
  const execute=async()=>{
    if(!detail||!ready?.can_reserve_pair||!reviewer.trim()||!reviewed||!credit||!fictional)return;
    if(!window.confirm("Reserve two TTS and two ASR calls now? Only continue if the verified free balance covers both; no automatic retries."))return;
    setBusy(true);setNotice("");
    try{
      await api("/tts/execute",{experiment_id:id,exact_checksum:detail.record.checksum,independent_reviewer:reviewer,independent_review_confirmed:true,free_credit_confirmed:true,fictional_only:true});
      setNotice("Pair reserved. Refresh to inspect the persistent run state.");await reload();
    }catch(e){setNotice(message(e));}
    finally{setBusy(false);}
  };
  async function issueInvite(){
    if(!window.confirm("Confirm you have rights to share these two private clips with one independent consenting reviewer."))return;
    setBusy(true);try{const r=await api<{invitation_code:string}>("/research/pairs/"+id+"/invite",{rights_to_share:true,independent_listening:true});setInvite(r.invitation_code);setNotice("Invite created. Share this single-use code privately with the reviewer.");await reload();}catch(e){setNotice(message(e));}finally{setBusy(false);}
  }
  async function freshRepeat(){
    setBusy(true);try{const r=await api<{id:string}>("/research/pairs/"+detail?.confirmation.root+"/repeat",{});onNew(r.id);}catch(e){setNotice(message(e));}finally{setBusy(false);}
  }
  async function closeInterrupted(){
    if(!window.confirm("Close only an interrupted job? Reserved calls remain consumed and will not be retried."))return;
    try{await api("/tts/close-interrupted",{experiment_id:id,confirm:true});await reload();}catch(e){setNotice(message(e));}
  }
  return <Card className="p-5 space-y-4">
    <div className="flex flex-wrap items-center justify-between gap-2"><h2 className="text-sm font-semibold text-[#292923]">Controlled research • {detail?.record.title||"Loading pair"}</h2><Button variant="outline" size="sm" onClick={()=>reload().catch(e=>setNotice(message(e)))}>Refresh status</Button></div>
    {notice&&<StatusNotice title="Research status">{notice}</StatusNotice>}
    {ready&&<StatusNotice title="Server readiness">{ready.can_reserve_pair?"Configured for this owner; verify free credits before execution.":"Live provider calls are disabled, unconfigured or budget-limited for this account."} {ready.note}</StatusNotice>}
    {detail&&<>
      <div className="grid gap-3 md:grid-cols-2 text-xs">
        <div><span className="font-medium text-[#986443]">Exact baseline</span><p className="mt-1 whitespace-pre-wrap">{detail.draft.baseline}</p></div>
        <div><span className="font-medium text-[#986443]">Exact variant</span><p className="mt-1 whitespace-pre-wrap">{detail.draft.variant}</p></div>
      </div>
      <p className="text-xs text-[#5C594F] break-all">{detail.record.checksum} · {detail.draft.language} · {detail.draft.expression} · {detail.draft.pace}×</p>
      {detail.draft.case_id&&<p className="text-xs">Typed case {detail.draft.case_id} · Script checks: {Object.entries(detail.draft.script_screens||{}).map(([k,v])=>k+": "+v.status).join(" · ")} (not speech evidence)</p>}
      {!detail.runs.length&&<div className="space-y-2 border-t border-[#EBE4D7] pt-3 text-xs">
        <input className={input} placeholder="Independent fluent text reviewer" value={reviewer} onChange={e=>setReviewer(e.target.value)}/>
        <label className="block"><input type="checkbox" checked={reviewed} onChange={e=>setReviewed(e.target.checked)}/> Independent reviewer approved these exact scripts and settings.</label>
        <label className="block"><input type="checkbox" checked={fictional} onChange={e=>setFictional(e.target.checked)}/> Fictional, permitted inputs only.</label>
        <label className="block"><input type="checkbox" checked={credit} onChange={e=>setCredit(e.target.checked)}/> Verified sufficient free credits; no billing liability.</label>
        <Button variant="primary" size="sm" disabled={busy||!ready?.can_reserve_pair||!reviewer.trim()||!reviewed||!fictional||!credit} onClick={execute}>Execute one reviewed pair</Button>
      </div>}
      {detail.runs.length>0&&<div className="space-y-2 border-t border-[#EBE4D7] pt-3">
        {detail.runs.map(r=><div key={r.id} className="rounded-lg border border-[#EBE4D7] bg-[#FFFFFF] p-3 space-y-2 text-xs"><div className="flex items-center justify-between"><strong>{r.role}</strong><Badge variant="neutral">{r.stage}</Badge></div>{r.sample_id&&<audio className="w-full" controls preload="none" src={"/api/v1/anatomy/samples/"+r.sample_id+"/wav"}/>}<p>{r.transcript||r.failure||"No transcript saved."}</p>{r.automated_screen&&<p>Automated screen: {r.automated_screen.status}</p>}</div>)}
        {detail.runs.some(r=>["reserved","tts_started","tts_saved","asr_started"].includes(r.stage))&&<Button variant="outline" size="sm" onClick={closeInterrupted}>Close interrupted reservation</Button>}
      </div>}
      {detail.listening.clips_saved===2&&<div className="space-y-2 border-t border-[#EBE4D7] pt-3 text-xs"><p>Matched result: {detail.listening.matched_outcome}. Only a separate reviewer can record blind listening.</p>
        {!detail.listening.reviewer_claimed&&<Button variant="outline" size="sm" disabled={busy} onClick={issueInvite}>Create private listening invite</Button>}
        {invite&&<input aria-label="Private invitation code" readOnly className={input} value={invite}/>}
        {detail.listening.reviewer_claimed&&!detail.listening.invitation_revoked&&<div className="flex flex-wrap gap-2"><Button variant="outline" size="sm" onClick={async()=>{if(!window.confirm("Revoke the reviewer's future audio access? Recorded observations remain."))return;try{await api("/research/pairs/"+id+"/revoke-invite",{confirm:true});await reload();}catch(e){setNotice(message(e));}}}>Revoke reviewer access</Button>{!detail.listening.invitation_active&&<Button variant="outline" size="sm" onClick={async()=>{try{await api("/research/pairs/"+id+"/extend-invite",{confirm:true});await reload();}catch(e){setNotice(message(e));}}}>Extend reviewer access 24h</Button>}</div>}
      </div>}
      <div className="space-y-2 border-t border-[#EBE4D7] pt-3 text-xs"><p>Fresh confirmations: {detail.confirmation.repeat_count}/5 · baseline failures {detail.confirmation.baseline_failures} · variant failures {detail.confirmation.variant_failures}</p><p>Confirmation threshold: {detail.confirmation.threshold_reached===null?"Not yet evaluable":detail.confirmation.threshold_reached?"Reached (descriptive only)":"Not reached"}</p>
        {id===detail.confirmation.root&&detail.listening.matched_outcome==="B"&&detail.confirmation.repeat_count<5&&<Button variant="outline" size="sm" onClick={freshRepeat} disabled={busy}>Create one fresh confirmation draft</Button>}
        {detail.confirmation.repeats.map(r=><button key={r.experiment_id} className="block text-[#986443] hover:underline" onClick={()=>onNew(r.experiment_id)}>Repeat {r.index} · {r.matched_outcome}</button>)}
      </div>
    </>}
  </Card>;
}

export function BlindListeningControls(){
  const [code,setCode]=useState(""),[review,setReview]=useState<BlindReview|null>(null),[heard,setHeard]=useState<Record<string,string>>({}),[notice,setNotice]=useState(""),[busy,setBusy]=useState(false);
  async function load(id:string){setReview(await api<BlindReview>("/research/listening/"+id));}
  async function claim(){setBusy(true);try{const r=await api<{review_id:string}>("/research/listening/claim",{code});await load(r.review_id);setCode("");setNotice("");}catch(e){setNotice(message(e));}finally{setBusy(false);}}
  async function save(tid:string){
    if(!review||!heard[tid]?.trim()||!window.confirm("Confirm you listened to the clip and this is what you heard before reveal."))return;
    try{await api("/research/listening/"+review.review_id+"/"+tid+"/heard",{heard:heard[tid],listened:true});await load(review.review_id);setNotice("");}catch(e){setNotice(message(e));}
  }
  async function judge(tid:string,judgment:string){
    if(!review||!window.confirm("Confirm this independent listening judgment. It cannot be edited after submission."))return;
    try{await api("/research/listening/"+review.review_id+"/"+tid+"/judgment",{judgment,independent:true});await load(review.review_id);}catch(e){setNotice(message(e));}
  }
  return <Card className="p-5 space-y-3">
    <h2 className="text-sm font-semibold text-[#292923]">Independent listening review</h2>
    <p className="text-xs text-[#5C594F]">Sign in as the invited independent reviewer. Claim a private code, listen to both clips without the scripts or provider labels, then submit what you heard.</p>
    {!review&&<div className="flex items-center gap-2"><input aria-label="Private listening code" className={input} type="password" value={code} onChange={e=>setCode(e.target.value)} placeholder="Invitation code"/><Button variant="outline" size="sm" onClick={claim} disabled={busy||!code.trim()}>Claim review</Button></div>}
    {notice&&<p role="status" className="text-xs text-[#986443]">{notice}</p>}
    {review&&review.trials.map(t=><div key={t.id} className="rounded-lg border border-[#EBE4D7] bg-[#FFFFFF] p-3 space-y-2 text-xs">
      <strong>{t.label}</strong><audio className="w-full" controls preload="none" src={"/api/v1/research/listening/"+review.review_id+"/"+t.id+"/wav"}/>
      {t.heard!==null?<p>Locked statement: {t.heard}</p>:<><textarea aria-label={"What you heard in "+t.label} className={input} value={heard[t.id]||""} onChange={e=>setHeard(p=>({...p,[t.id]:e.target.value}))} rows={2}/><Button variant="outline" size="sm" onClick={()=>save(t.id)} disabled={!heard[t.id]?.trim()}>Lock heard text</Button></>}
      {review.revealed&&<><p>Revealed {t.role}: {t.script}</p><p>Expected: {t.expected?.map(a=>a.target_role+" = "+a.expected).join(" · ")||"No typed assertion"}</p>
      {t.judgment?<Badge variant="neutral">{t.judgment}</Badge>:<div className="flex flex-wrap gap-2">{(t.expected?.length?["human_verified_pass","human_confirmed_speech_failure","unresolved_evaluation"]:["unresolved_evaluation"]).map(j=><Button key={j} variant="outline" size="sm" onClick={()=>judge(t.id,j)}>{j.replaceAll("_"," ")}</Button>)}</div>}</>}
    </div>)}
  </Card>;
}
