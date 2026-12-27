"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { Button, Card } from "@/components/ui/primitives";

type Slot = "A"|"B";
type Criterion="clarity"|"pronunciation"|"naturalness"|"listening_comfort"|"editorial_suitability";
const criteria:Criterion[]=["clarity","pronunciation","naturalness","listening_comfort","editorial_suitability"];
type Ratings=Record<Criterion,number>;
const empty=():Ratings=>({clarity:0,pronunciation:0,naturalness:0,listening_comfort:0,editorial_suitability:0});
const label=(s:string)=>s.replaceAll("_"," ");
const input="w-full rounded-lg border border-[#D8CEC0] bg-[#FFFDFA] p-2 text-sm";
type Source={asset_id:string;source_label:string;source_type:string;declared_source:string;asset_sha:string;playback_sha:string};
type Manifest={protocol:string;clips:Record<Slot,Source>;playback:string};
type Review={ratings:Record<Slot,Ratings>;preferred_clip:string;notes:string;saw_source_mapping_early:boolean;submitted_at:string};
type Revealed={review?:Review;revealed_manifest?:Manifest;review_checksum?:string;eligibility?:string};
type SessionItem=Revealed&{id:string;status:string;revoked:boolean;created:string;expires_at_unix:number;playback:string;manifest_commitment:string;scope:string};
type Invite={id:string;invitation_code:string;expires_at_unix:number};
type Study=Revealed&{id:string;submitted:boolean;clips:{slot:Slot;audio_url:string}[];scope:string;playback:string;manifest_commitment:string;served:Record<Slot,boolean>};
type ReportInput={asset_id:string;display_name:string};
type Preview={asset_id:string};

function Outcome({data}:{data:Revealed}) {
 if(!data.review||!data.revealed_manifest)return null;
 return <div className="space-y-2 border-t border-[#D8CEC0] pt-3">
  <p className="text-sm font-medium">Locked subjective listening report · {label(data.eligibility||"submitted")}</p>
  {data.review.saw_source_mapping_early&&<p className="text-xs text-[#986443]">Source mapping was known before judgment, so this observation is not eligible as masked-order evidence.</p>}
  <p className="text-xs">Preferred clip: {data.review.preferred_clip} · {data.review.submitted_at}</p>
  {(["A","B"] as const).map(slot=>{const item=data.revealed_manifest!.clips[slot];return <div key={slot} className="rounded border p-2 text-xs space-y-1">
   <strong>{slot} · {item.source_label}</strong><p>{label(item.declared_source)} · {label(item.source_type)}</p>
   <p className="break-all">Original SHA-256 {item.asset_sha}</p><p className="break-all">Playback SHA-256 {item.playback_sha}</p>
   <div className="flex flex-wrap gap-3">{criteria.map(k=><span key={k}>{label(k)}: {data.review!.ratings[slot][k]}/5</span>)}</div>
  </div>;})}
  <p className="text-sm whitespace-pre-wrap break-words">{data.review.notes}</p><p className="text-xs break-all">Locked review checksum {data.review_checksum}</p>
  <details><summary className="text-xs">Reveal exact committed source mapping</summary><pre className="text-xs whitespace-pre-wrap break-words">{JSON.stringify(data.revealed_manifest,null,2)}</pre></details>
  <p className="text-xs">One listener&apos;s preferences are not a universal naturalness score or statistical significance.</p>
 </div>;
}

export function BlindStudyPanel({reportId,inputs,previews}:{reportId:string;inputs:ReportInput[];previews:Preview[]}) {
 const [a,setA]=useState(inputs[0]?.asset_id||""),[b,setB]=useState(inputs[1]?.asset_id||""),[playback,setPlayback]=useState("analysis"),[rights,setRights]=useState(false);
 const [items,setItems]=useState<SessionItem[]>([]),[pending,setPending]=useState(false),[error,setError]=useState(""),[invite,setInvite]=useState<Invite|null>(null);
 const hasMatched=previews.some(p=>p.asset_id===a)&&previews.some(p=>p.asset_id===b);
 async function refresh(){setItems((await api<{items:SessionItem[]}>("/comparison/"+reportId+"/blind-sessions")).items);}
 useEffect(()=>{const c=new AbortController();api<{items:SessionItem[]}>("/comparison/"+reportId+"/blind-sessions",undefined,c.signal).then(x=>setItems(x.items)).catch(e=>{if(!c.signal.aborted)setError(e.message);});return()=>c.abort();},[reportId]);
 async function act(fn:()=>Promise<void>){setPending(true);setError("");try{await fn();}catch(e){setError(e instanceof Error?e.message:"Could not complete private listening operation.");}finally{setPending(false);}}
 return <Card className="p-4 space-y-3">
  <h3 className="font-semibold">Controlled naturalness listening · private A/B</h3>
  <p className="text-xs">Invite a separate signed-in listener to assess two exact recordings with randomized A/B labels. Source names, edit condition, transcript, metrics and original file labels are hidden until both ratings are locked. The listener may still recognize a voice or infer its origin.</p>
  <div className="grid sm:grid-cols-2 gap-2">
   <label className="text-xs">First candidate (not presentation order)<select className={input} value={a} onChange={e=>{setA(e.target.value);setPlayback("analysis");}}>{inputs.map(x=><option key={x.asset_id} value={x.asset_id}>{x.display_name}</option>)}</select></label>
   <label className="text-xs">Second candidate (not presentation order)<select className={input} value={b} onChange={e=>{setB(e.target.value);setPlayback("analysis");}}>{inputs.map(x=><option key={x.asset_id} value={x.asset_id}>{x.display_name}</option>)}</select></label>
  </div>
  <label className="text-xs block">Audition condition<select className={input} value={playback} onChange={e=>setPlayback(e.target.value)}><option value="analysis">Actual canonical mono analysis copies</option><option disabled={!hasMatched} value="loudness_matched">Real prepared loudness-matched copies</option></select></label>
  <label className="flex gap-2 text-xs"><input type="checkbox" checked={rights} onChange={e=>setRights(e.target.checked)}/> I have documented permission to share these exact two recordings privately with the intended listener, including the selected processed playback and post-review source mapping. No external publishing.</label>
  <div className="flex flex-wrap gap-2"><Button disabled={pending||!rights||!a||!b||a===b||(playback==="loudness_matched"&&!hasMatched)} onClick={()=>void act(async()=>{setInvite(await api<Invite>("/comparison/"+reportId+"/blind-sessions",{asset_ids:[a,b],playback,confirms_rights_to_share:true}));setRights(false);await refresh();})}>Create one-time private invitation</Button><Button variant="outline" disabled={pending} onClick={()=>void act(refresh)}>Refresh listening reports</Button></div>
  {invite&&<div className="rounded border p-3 space-y-2"><p className="text-xs">Manually share this private 24-hour code only with your consenting independent listener. They must sign into their own Shruti account and open Comparison Lab → Join a masked listening study.</p><p className="break-all text-sm font-mono" aria-label="Private listening invitation code">{invite.invitation_code}</p><Button variant="outline" onClick={()=>void act(async()=>{await navigator.clipboard.writeText(invite.invitation_code);})}>Copy code</Button><p className="text-xs">The code is shown once; do not publish it.</p></div>}
  {items.map(item=><details key={item.id} className="rounded border p-2 space-y-2"><summary className="text-xs">{item.status} · {item.created} · {label(item.playback)}</summary><p className="text-xs break-all">Commitment {item.manifest_commitment}</p>
   {!item.revoked&&["invited","claimed","submitted"].includes(item.status)&&<Button variant="outline" size="sm" disabled={pending} onClick={()=>{if(window.confirm("Revoke listener access to these two audio recordings? Submitted evidence remains retained."))void act(async()=>{await api("/comparison/"+reportId+"/blind-sessions/"+item.id+"/revoke",{});if(invite?.id===item.id)setInvite(null);await refresh();});}}>Revoke audio access</Button>}
   <Outcome data={item}/></details>)}
  {error&&<p role="alert" className="text-xs text-[#986443]">{error}</p>}
 </Card>;
}

export function BlindListeningWorkspace() {
 const [expanded,setExpanded]=useState(false),[code,setCode]=useState(""),[consent,setConsent]=useState(false),[study,setStudy]=useState<Study|null>(null);
 const [ratings,setRatings]=useState<Record<Slot,Ratings>>({A:empty(),B:empty()}),[preferred,setPreferred]=useState(""),[notes,setNotes]=useState(""),[heard,setHeard]=useState(false),[independent,setIndependent]=useState(false),[unblinded,setUnblinded]=useState("");
 const [pending,setPending]=useState(false),[error,setError]=useState("");
 async function act(fn:()=>Promise<void>){setPending(true);setError("");try{await fn();}catch(e){setError(e instanceof Error?e.message:"Listening session unavailable.");}finally{setPending(false);}}
 const ready=!!study&&!study.submitted&&heard&&independent&&unblinded!==""&&preferred&&notes.trim()&&(["A","B"] as const).every(s=>criteria.every(k=>ratings[s][k]>0));
 return <Card className="p-4 space-y-3">
  <Button variant="outline" onClick={()=>setExpanded(x=>!x)}>{expanded?"Hide masked study":"Join a masked listening study"}</Button>
  {expanded&&<>
   {!study&&<div className="space-y-2"><p className="text-xs">Use the code from the study owner in your own signed-in account. Do not open their comparison report or ask which recording was edited; judge actual listening first.</p><label className="text-xs block">Private invitation code<input className={input} autoComplete="off" type="password" value={code} onChange={e=>setCode(e.target.value)}/></label><label className="text-xs flex gap-2"><input type="checkbox" checked={consent} onChange={e=>setConsent(e.target.checked)}/> I consent to assess these private recordings, retain my signed-in listener feedback and keep audio confidential.</label><Button disabled={pending||!consent||code.trim().length<20} onClick={()=>void act(async()=>{setStudy(await api<Study>("/comparison/blind/claim",{code:code.trim(),accepts_private_audio:true}));setCode("");})}>Claim private listening study</Button></div>}
   {study&&<div className="space-y-3"><h2 className="font-semibold">{study.submitted?"Submitted listening study":"Listen and rate both anonymous recordings"}</h2><p className="text-xs">{study.scope}</p><p className="text-xs break-all">Order commitment: {study.manifest_commitment}</p>
    {!study.submitted&&<><div className="grid sm:grid-cols-2 gap-3">{study.clips.map(clip=><div className="space-y-2 rounded border p-2" key={clip.slot}><h3 className="font-medium">Clip {clip.slot}</h3><audio controls preload="none" aria-label={"Anonymous clip "+clip.slot} className="w-full" src={clip.audio_url}/>
     {criteria.map(k=><label className="block text-xs" key={k}>{label(k)} (1 poor · 5 excellent)<select aria-label={"Clip "+clip.slot+" "+label(k)} className={input} value={ratings[clip.slot][k]} onChange={e=>setRatings(old=>({...old,[clip.slot]:{...old[clip.slot],[k]:Number(e.target.value)}}))}><option value={0}>Not rated</option>{[1,2,3,4,5].map(n=><option key={n}>{n}</option>)}</select></label>)}</div>)}</div>
     <label className="text-xs block">Overall listening preference<select className={input} value={preferred} onChange={e=>setPreferred(e.target.value)}><option value="">Choose</option><option value="A">Clip A</option><option value="B">Clip B</option><option value="equal">Equal</option><option value="uncertain">Uncertain</option></select></label>
     <label className="text-xs block">Observation (breath-like regions, pauses, rhythm, pronunciation, artifacts, uncertainty)<textarea className={input+" min-h-20"} value={notes} maxLength={3000} onChange={e=>setNotes(e.target.value)}/></label>
     <label className="text-xs block">Did you see or learn the source mapping before judgment?<select className={input} value={unblinded} onChange={e=>setUnblinded(e.target.value)}><option value="">Choose honestly</option><option value="no">No known source mapping</option><option value="yes">Yes — report as unblinded</option></select></label>
     <label className="flex gap-2 text-xs"><input type="checkbox" checked={heard} onChange={e=>setHeard(e.target.checked)}/> I listened to both actual recordings.</label><label className="flex gap-2 text-xs"><input type="checkbox" checked={independent} onChange={e=>setIndependent(e.target.checked)}/> These judgments are my own independent observations.</label>
     <Button disabled={pending||!ready} onClick={()=>{if(window.confirm("Lock both judgments permanently, then reveal the exact source mapping?"))void act(async()=>setStudy(await api<Study>("/comparison/blind/"+study.id+"/submit",{ratings,preferred_clip:preferred,notes,confirms_actual_listening:true,attests_independence:true,saw_source_mapping_early:unblinded==="yes"})));}}>Lock ratings and reveal sources</Button></>}
    <Outcome data={study}/><Button variant="outline" size="sm" disabled={pending} onClick={()=>void act(async()=>setStudy(await api<Study>("/comparison/blind/"+study.id)))}>Refresh study</Button></div>}
  </>}{error&&<p role="alert" className="text-xs text-[#986443]">{error}</p>}
 </Card>;
}
