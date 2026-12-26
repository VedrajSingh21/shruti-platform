"use client";
import { useEffect,useRef,useState } from "react";
import Link from "next/link";
import { api } from "@/lib/api";
import { type LibraryAsset, audioURL,defaultAudioWorkspace } from "@/lib/audio-library";
import { Button,Card } from "@/components/ui/primitives";
import { LibraryPicker } from "./library-picker";
type Job={id:string;status:string;output_ref:string|null;error_code:string|null;provider_status:number|null;workspace_id:string;replay_blocked?:boolean;outcome_unknown?:boolean};
type Model={languages:string[];voices?:string[];max_characters?:number;voice_languages?:Record<string,string>};
type Capabilities={live_enabled_for_account:boolean;operations:Record<string,{models:Record<string,Model>}>};
const field="rounded-lg border border-[#C8BCAB] bg-[#FFFFFF] px-3 py-2 text-sm";
function useJob(scope:string){
  const [job,setJob]=useState<Job|null>(null),[notice,setNotice]=useState("");
  const key=useRef({fingerprint:"",id:"",job_id:""});
  // Preserve only opaque job/key IDs and a request digest across reloads, not
  // prompts, audio, credentials, or authorization data.
  const storageKey="shruti-library-job:"+scope;
  useEffect(()=>{let live=true;try{const previous=JSON.parse(sessionStorage.getItem(storageKey)||"null");if(previous&&typeof previous.id==="string"&&typeof previous.fingerprint==="string"){key.current=previous;if(previous.job_id)api<Job>("/jobs/"+previous.job_id).then(r=>{if(live)setJob(r);}).catch(()=>{});}}catch{}return()=>{live=false;};},[storageKey]);
  async function submit(workspace_id:string,input:unknown){
    const bytes=await crypto.subtle.digest("SHA-256",new TextEncoder().encode(JSON.stringify({workspace_id,input})));
    const fingerprint=Array.from(new Uint8Array(bytes),v=>v.toString(16).padStart(2,"0")).join("");
    if(key.current.fingerprint!==fingerprint)key.current={fingerprint,id:crypto.randomUUID(),job_id:""};
    try{sessionStorage.setItem(storageKey,JSON.stringify(key.current));}catch{}
    const result=await api<Job>("/jobs/submit",{workspace_id,idempotency_key:key.current.id,input,permits_provider_processing:true,confirms_free_credits_and_no_billing:true});
    key.current.job_id=result.id;
    try{sessionStorage.setItem(storageKey,JSON.stringify(key.current));}catch{}
    setJob(result);return result;
  }
  useEffect(()=>{if(!job||!["queued","running","cancellation_requested"].includes(job.status))return;const timer=setInterval(()=>api<Job>("/jobs/"+job.id).then(setJob).catch(e=>setNotice(e.message)),1500);return()=>clearInterval(timer);},[job]);
  function newRequest(){
    if(job?.replay_blocked)return;
    key.current={fingerprint:"",id:"",job_id:""};
    try{sessionStorage.removeItem(storageKey);}catch{}
    setJob(null);setNotice("");
  }
  return {job,notice,submit,newRequest,cancel:async()=>{if(job)setJob(await api<Job>("/jobs/"+job.id+"/cancel",{confirm:true}));}};

}
function useCaps(){const [caps,setCaps]=useState<Capabilities|null>(null);useEffect(()=>{let live=true;api<Capabilities>("/capabilities").then(c=>{if(live)setCaps(c);}).catch(()=>{});return()=>{live=false;};},[]);return caps;}
export function LibraryGeneration(){
  const caps=useCaps(),{job,notice,submit,cancel,newRequest}=useJob("generation");
  const [model,setModel]=useState("bulbul:v3"),[voice,setVoice]=useState("shubh"),[lang,setLang]=useState("hi-IN"),[text,setText]=useState(""),[consent,setConsent]=useState(false),[busy,setBusy]=useState(false),[message,setMessage]=useState(""),[asset,setAsset]=useState<LibraryAsset|null>(null);
  const models=caps?.operations.speech_generation.models||{},spec=models[model];
  const active=job&&["queued","running","cancellation_requested"].includes(job.status);
  async function run(task:()=>Promise<void>){setBusy(true);setMessage("");try{await task();}catch(e){setMessage(e instanceof Error?e.message:"Request failed.");}finally{setBusy(false);}}
  return <Card className="p-5 space-y-3"><h2 className="font-semibold text-sm">Generate into Audio Library</h2><p className="text-xs text-[#625A50]">Real Sarvam narration uses the shared job system; no sample audio is substituted. A completed output can be imported without another provider request.</p>
    {!caps?.live_enabled_for_account&&<p className="text-xs text-[#986443]">Live generation disabled: server configuration and verified free-credit gate are required.</p>}
    <textarea aria-label="Narration text for library generation" rows={3} className={field+" w-full"} value={text} maxLength={spec?.max_characters||2500} onChange={e=>setText(e.target.value)} placeholder="Enter authorized narration text"/>
    <div className="flex flex-wrap gap-2"><select aria-label="Generation model" className={field} value={model} onChange={e=>{setModel(e.target.value);const m=models[e.target.value];setLang(m.languages[0]);setVoice(m.voices?.[0]||"");}}>{Object.keys(models).map(m=><option key={m} value={m}>{m==="configured-preview"?"Configured private preview":m}</option>)}</select><select aria-label="Generation language" className={field} value={lang} onChange={e=>{setLang(e.target.value);if(spec?.voice_languages)setVoice(spec.voices?.find(v=>spec.voice_languages?.[v]===e.target.value)||"");}}>{spec?.languages.map(l=><option key={l} value={l}>{l}</option>)}</select><select aria-label="Generation voice" className={field} value={voice} onChange={e=>setVoice(e.target.value)}>{spec?.voices?.filter(v=>!spec.voice_languages||spec.voice_languages[v]===lang).map(v=><option key={v} value={v}>{v}</option>)}</select></div>
    <label className="flex items-start gap-2 text-xs"><input type="checkbox" checked={consent} onChange={e=>setConsent(e.target.checked)}/> I have permission to send this text to Sarvam, verified sufficient free credits and no billing liability.</label>
    <div className="flex gap-2 flex-wrap"><Button variant="primary" disabled={!caps?.live_enabled_for_account||!consent||!text.trim()||!voice||busy||Boolean(active)} onClick={()=>void run(async()=>{setAsset(null);const wid=await defaultAudioWorkspace();await submit(wid,{operation:"speech_generation",model,voice,text,language:lang,sample_rate:16000});})}>Queue real narration</Button>{active&&<Button variant="outline" disabled={busy} onClick={()=>void run(cancel)}>Cancel job</Button>}{job&&!active&&!job.replay_blocked&&<Button variant="outline" disabled={busy} onClick={()=>{if(window.confirm("Prepare a separate new request? This may consume new credits after you submit.")){newRequest();setConsent(false);setAsset(null);}}}>Prepare new request</Button>}{job?.status==="completed"&&job.output_ref&&<Button variant="outline" disabled={busy} onClick={()=>void run(async()=>{const a=await api<LibraryAsset>("/audio/import",{workspace_id:job.workspace_id,source:"provider",reference:job.output_ref,rights_confirmed:true});setAsset(a);setMessage("Actual generated recording saved in library.");})}>Save completed audio to library</Button>}</div>
    {job&&<p role="status" className="text-xs">Job {job.status.replaceAll("_"," ")} {job.error_code||""} {job.provider_status?"HTTP "+job.provider_status:""} {job.outcome_unknown?"Provider outcome uncertain; this input is blocked from repeat dispatch.":""}</p>}{asset&&<><audio src={audioURL(asset.id)} controls className="w-full"/><Link className="underline text-xs text-[#75492F]" href="/library">Open library</Link></>}
    <LibraryPicker label="Select existing recording in Studio" onSelect={a=>{setAsset(a);setMessage("Selected existing audio; no provider call.");}}/>
    {(message||notice)&&<p role="status" className="text-xs text-[#986443]">{message||notice}</p>}
  </Card>;
}
export function LibraryTranscription({asset}:{asset:LibraryAsset}){
  const caps=useCaps(),{job,notice,submit,cancel,newRequest}=useJob("transcript:"+asset.id);
  const [language,setLanguage]=useState("hi-IN"),[consent,setConsent]=useState(false),[busy,setBusy]=useState(false),[message,setMessage]=useState(""),[transcript,setTranscript]=useState("");
  const active=job&&["queued","running","cancellation_requested"].includes(job.status);
  async function run(task:()=>Promise<void>){setBusy(true);setMessage("");try{await task();}catch(e){setMessage(e instanceof Error?e.message:"Request failed.");}finally{setBusy(false);}}
  return <div className="space-y-2"><h3 className="font-semibold text-sm">Transcribe library recording</h3><p className="text-xs text-[#625A50]">Select a real stored recording (maximum 30 seconds for this adapter). Trim longer audio first. Returned text is a provider transcript, not human verification.</p>
    <select aria-label="Transcription language" value={language} onChange={e=>setLanguage(e.target.value)} className={field}>{(caps?.operations.speech_recognition.models["saaras:v4"].languages||["hi-IN","en-IN"]).map(l=><option key={l} value={l}>{l}</option>)}</select>
    <label className="flex gap-2 text-xs"><input type="checkbox" checked={consent} onChange={e=>setConsent(e.target.checked)}/> I consent to send the analysis copy, verified free credits and no billing liability.</label>
    <div className="flex gap-2 flex-wrap"><Button variant="outline" disabled={!consent||!caps?.live_enabled_for_account||asset.duration_ms>30000||busy||Boolean(active)} onClick={()=>void run(async()=>{const copy=await api<{asset_id:string;workspace_id:string}>("/audio/"+asset.id+"/shared",{});setTranscript("");await submit(copy.workspace_id,{operation:"speech_recognition",asset_id:copy.asset_id,language,mode:"verbatim"});})}>Queue real transcription</Button>{active&&<Button variant="outline" disabled={busy} onClick={()=>void run(cancel)}>Cancel job</Button>}{job&&!active&&!job.replay_blocked&&<Button variant="outline" disabled={busy} onClick={()=>{if(window.confirm("Prepare a separate new request? This may consume new credits after you submit.")){newRequest();setConsent(false);setTranscript("");}}}>Prepare new request</Button>}{job?.status==="completed"&&job.output_ref&&<Button variant="outline" disabled={busy} onClick={()=>void run(async()=>{const r=await fetch("/api/v1/assets/"+job.output_ref+"/download",{credentials:"same-origin"});if(!r.ok)throw Error("Transcript unavailable.");const result=await r.json();setTranscript(result.transcript||"");})}>Read saved transcript</Button>}</div>
    {!caps?.live_enabled_for_account&&<p className="text-xs text-[#986443]">Live provider access disabled until configured.</p>}{job&&<p role="status" className="text-xs">{job.status} {job.error_code||""} {job.outcome_unknown?"Uncertain provider outcome; repeat dispatch blocked.":""}</p>}{transcript&&<p className="rounded border p-3 whitespace-pre-wrap text-sm">{transcript}</p>}{(message||notice)&&<p role="status" className="text-xs text-[#986443]">{message||notice}</p>}
  </div>;
}
