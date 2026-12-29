"use client";

import {useEffect,useState} from "react";
import Link from "next/link";
import {api} from "@/lib/api";
import {Button,Card} from "@/components/ui/primitives";

type Trial={id:string;state:"reserved"|"completed"|"failed"|"unknown";language:string;asset_id:string|null;transcript:string|null;failure_code:string|null;reserved_credits:number};
type Status={hosted:boolean;enabled:boolean;tts?:Trial|null;asr?:Trial|null;remaining_reserved_credits?:number;expires_at?:number};
const field="w-full rounded-lg border border-[#D8CEC0] bg-white p-3 text-sm";

export function HostedVoiceTrial(){
  const [status,setStatus]=useState<Status|null>(null),[text,setText]=useState(""),[language,setLanguage]=useState("hi-IN"),[consent,setConsent]=useState(false),[busy,setBusy]=useState(false),[error,setError]=useState("");
  async function reload(){setStatus(await api<Status>("/hosted-voice",undefined,AbortSignal.timeout(20_000)));}
  useEffect(()=>{let current=true;api<Status>("/hosted-voice").then(v=>{if(current)setStatus(v);}).catch(()=>{});return()=>{current=false;};},[]);
  if(!status?.hosted)return null;
  async function execute(operation:"generate"|"transcribe"){
    if(busy||!consent)return;setBusy(true);setError("");
    try{const result=await api<Trial>(`/hosted-voice/${operation}`,operation==="generate"?{text,language,permits_provider_processing:true}:{permits_provider_processing:true},AbortSignal.timeout(45_000));setStatus(old=>old?{...old,[operation==="generate"?"tts":"asr"]:result}:old);await reload();}
    catch(e){setError(e instanceof DOMException&&e.name==="TimeoutError"?"The provider response timed out. Refresh trial status; do not resubmit an unknown request.":e instanceof Error?e.message:"Trial request failed.");try{await reload();}catch{/* No retry of provider request. */}}
    finally{setBusy(false);}
  }
  const describe=(trial?:Trial|null)=>trial&&<p className="text-xs text-[#5C594F]" role="status">{trial.state==="completed"?"Completed — validated provider result.":trial.state==="reserved"?"Request reserved / processing. Refresh status rather than retrying.":trial.state==="unknown"?"Outcome unavailable. This reservation cannot be retried.":"Provider request failed. This reservation cannot be retried."}{trial.failure_code?` (${trial.failure_code.replaceAll("_"," ")})`:""}</p>;
  return <Card className="space-y-4 p-5">
    <div><p className="text-xs font-semibold uppercase tracking-wide text-[#986443]">Hosted voice trial</p><h2 className="text-xl font-semibold">Generate and hear a real recording</h2><p className="text-sm text-[#5C594F]">One short Sarvam Bulbul narration and one Saaras transcript per private preview workspace, while the shared trial budget lasts. No charge to visitors; wider production generation is unavailable on hosted access.</p></div>
    {!status.enabled&&<p role="status" className="text-sm text-[#75492F]">Live voice trial is currently unavailable. You can still upload, analyze and refine recordings.</p>}
    {status.enabled&&!status.tts&&<div className="space-y-3"><label className="block text-sm font-medium">Trial narration text<textarea className={field} rows={3} maxLength={120} value={text} onChange={e=>setText(e.target.value)} placeholder="Write one original, fictional or authorized sentence." disabled={busy}/></label><p className="text-xs text-[#5C594F]">{text.length}/120 characters</p><label className="block text-sm font-medium">Trial language<select className={field} value={language} onChange={e=>setLanguage(e.target.value)} disabled={busy}><option value="hi-IN">Hindi</option><option value="en-IN">English</option></select></label></div>}
    {status.enabled&&(!status.tts||status.tts.state==="completed"&&!status.asr)&&<label className="flex items-start gap-2 text-sm"><input type="checkbox" checked={consent} onChange={e=>setConsent(e.target.checked)}/> I authorize sending this non-sensitive narration text and its generated recording to Sarvam for speech generation and recognition. Results remain private in my workspace.</label>}
    {status.enabled&&!status.tts&&<Button disabled={busy||!consent||!text.trim()||(status.remaining_reserved_credits??0)<2} onClick={()=>void execute("generate")}>{busy?"Processing real request…":"Generate one short recording"}</Button>}
    {describe(status.tts)}
    {status.tts?.state==="completed"&&status.tts.asset_id&&<div className="space-y-2"><audio aria-label="Actual hosted Sarvam recording" className="w-full" controls src={`/api/v1/audio/${status.tts.asset_id}/stream`}/><div className="flex flex-wrap gap-4 text-sm text-[#75492F]"><a className="underline" href={`/api/v1/audio/${status.tts.asset_id}/download`}>Download provider audio</a><Link className="underline" href={`/labs/anatomy?asset=${status.tts.asset_id}`}>Inspect in Voice Anatomy</Link><Link className="underline" href="/library">Open Audio Library</Link><Link className="underline" href={`/verification?asset=${status.tts.asset_id}`}>Open Speech Verification</Link></div>
    {status.enabled&&!status.asr&&<Button disabled={busy||!consent||(status.remaining_reserved_credits??0)<1} onClick={()=>void execute("transcribe")}>{busy?"Processing real request…":"Transcribe this recording"}</Button>}</div>}
    {describe(status.asr)}
    {status.asr?.state==="completed"&&status.asr.transcript&&<div className="rounded-lg border border-[#D8CEC0] p-3"><h3 className="text-sm font-semibold">Actual Saaras transcript</h3><p className="mt-2 whitespace-pre-wrap text-sm">{status.asr.transcript}</p><p className="mt-2 text-xs text-[#5C594F]">ASR output is not proof of spoken accuracy. A person must review the actual recording before release.</p></div>}
    {status.enabled&&<p className="text-xs text-[#5C594F]">Shared trial reservation balance: {status.remaining_reserved_credits??0} of 20 credits. One request per operation; unknown/failed outcomes retain their reservation. Trial expires 8 January 2027 UTC.</p>}
    {error&&<p role="alert" className="text-sm text-[#A32E39]">{error}</p>}
    <button type="button" disabled={busy} className="text-xs text-[#75492F] underline" onClick={()=>void reload().catch(()=>setError("Unable to refresh status."))}>Refresh trial status</button>
  </Card>;
}
