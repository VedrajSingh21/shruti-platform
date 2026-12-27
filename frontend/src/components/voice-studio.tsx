"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { api } from "@/lib/api";
import { audioURL, defaultAudioWorkspace, duration, type LibraryAsset } from "@/lib/audio-library";
import { Button, Card } from "@/components/ui/primitives";
import { LibraryPicker } from "./library-picker";
import { readStory, readStories, type Story, type Summary } from "@/lib/newsroom-api";

type Spec = {languages:string[];voices:string[];voice_languages?:Record<string,string>;max_characters:number;sample_rates:number[];pace:number[];pitch:number[];loudness:number[];text_emotion_tags?:string[];text_sound_tags?:string[]};
type Caps = {models:Record<string,Spec>; live_enabled_for_account:boolean; max_requests_per_batch:number};
type Segment = {text:string; language:string;voice:string;pace:number;pitch:number;loudness:number};
type Draft = {title:string;model:string;sample_rate:number;segments:Segment[];glossary:{term:string;spoken:string}[]};
type Script = {id:string;workspace:string;current_version:number;revision:Draft&{version:number;checksum:string};versions:{version:number;checksum:string}[]};
type Listing = {id:string;title:string;current_version:number};
type JobPart = {ordinal:number;position:number;part:number; input:Segment&{model:string;sample_rate:number}; audio_asset:string|null;storage_error:string|null;job:{id:string;status:string;error_code:string|null;outcome_unknown:boolean;replay_blocked:boolean;receipt?:{warning_count?:number}|null}};
type Generation = {id:string;script_id:string;revision_id:string;parent:string|null;status:string;assembled_asset:string|null;assembly_error:string|null;completed_parts:number;failed_parts:number;parts:JobPart[]};
type ProfilePreset = {model:string;language:string;voice:string;pace:number;pitch:number;loudness:number;sample_rate:number};
type Plan = {parts:{position:number;part:number;input:Segment}[];requests:number;characters:number;remaining_local_request_slots:number};
const field="min-w-0 max-w-full rounded-lg border border-[#C8BCAB] bg-white px-3 py-2 text-sm";
const blank:Segment={text:"",language:"hi-IN",voice:"shubh",pace:1,pitch:0,loudness:1};
const empty:Draft={title:"",model:"bulbul:v3",sample_rate:16000,segments:[blank],glossary:[]};
const copyDraft=(r:Script["revision"]):Draft=>({title:r.title,model:r.model,sample_rate:r.sample_rate,segments:r.segments,glossary:r.glossary});
const voicesFor=(spec:Spec|undefined,lang:string)=>spec?.voices.filter(v=>!spec.voice_languages||spec.voice_languages[v]===lang)||[];

export function VoiceStudio(){
  const [caps,setCaps]=useState<Caps|null>(null),[draft,setDraft]=useState<Draft>(empty),[script,setScript]=useState<Script|null>(null);
  const [list,setList]=useState<Listing[]>([]),[history,setHistory]=useState<Generation[]>([]),[selected,setSelected]=useState<number[]>([]);
  const [consent,setConsent]=useState(false),[busy,setBusy]=useState(false),[saving,setSaving]=useState(false),[notice,setNotice]=useState(""),[saved,setSaved]=useState("");
  const [voiceBatch,setVoiceBatch]=useState<string[]>([]),[plan,setPlan]=useState<Plan|null>(null),[planFingerprint,setPlanFingerprint]=useState("");
  const [existing,setExisting]=useState<LibraryAsset|null>(null);
  const [historyPage,setHistoryPage]=useState(0);
  const [comparison,setComparison]=useState<string[]>([]);
  const [linkedPreset,setLinkedPreset]=useState<ProfilePreset|null>(null);
  const [linkedStory,setLinkedStory]=useState<{story:Story;variantId:string}|null>(null);
  const savingRef=useRef(false), lastSaved=useRef(""), scriptRef=useRef<Script|null>(null), keyRef=useRef({fingerprint:"",key:""});
  const spec=caps?.models[draft.model];
  const fingerprint=JSON.stringify({draft,selected,voiceBatch});
  const valid=Boolean(spec && spec.sample_rates.includes(draft.sample_rate) && draft.title.trim() && draft.segments.length && draft.segments.every(p=>p.text.trim()&&spec.languages.includes(p.language)&&voicesFor(spec,p.language).includes(p.voice)&&(["pace","pitch","loudness"] as const).every(k=>Number.isFinite(p[k])&&p[k]>=spec[k][0]&&p[k]<=spec[k][1])) && draft.glossary.every(x=>x.term.trim()&&x.spoken.trim()) && draft.segments.reduce((n,p)=>n+p.text.length,0)<=30000);
  const reload=useCallback(async()=>{
    const r=await api<{items:Listing[]}>("/studio/scripts");setList(r.items);
  },[]);
  const refreshHistory=useCallback(async()=>{
    const r=await api<{items:Generation[]}>("/studio/generations?limit=20&offset="+historyPage*20);setHistory(r.items);
  },[historyPage]);
  useEffect(()=>{void api<Caps>("/studio/models").then(setCaps).catch(e=>setNotice(e.message));const t=setTimeout(()=>{void reload().catch(e=>setNotice(e.message));void refreshHistory().catch(e=>setNotice(e.message));},0);return()=>clearTimeout(t);},[reload,refreshHistory]);
  useEffect(()=>{const q=new URLSearchParams(window.location.search),profile=q.get("profile"),preset=q.get("preset");if(!profile||!preset||! /^[a-f0-9]{32}$/.test(profile)||! /^[a-f0-9]{32}$/.test(preset))return;let active=true;
    api<ProfilePreset>("/profiles/"+profile+"/presets/"+preset).then(p=>{if(active)setLinkedPreset(p);}).catch(e=>{if(active)setNotice(e.message);});return()=>{active=false;};},[]);
  useEffect(()=>{const id=new URLSearchParams(window.location.search).get("script");if(!id||! /^[a-f0-9]{32}$/.test(id))return;let active=true;api<Script>("/studio/scripts/"+id).then(r=>{if(!active)return;scriptRef.current=r;setScript(r);const value=copyDraft(r.revision);lastSaved.current=JSON.stringify(value);setDraft(value);setSaved("Saved revision "+r.current_version);}).catch(e=>{if(active)setNotice(e.message);});return()=>{active=false;};},[]);
  useEffect(()=>{const q=new URLSearchParams(window.location.search),storyId=q.get("story"),variantId=q.get("variant");if(!storyId||!variantId||! /^[a-f0-9]{32}$/.test(storyId)||! /^[a-f0-9]{32}$/.test(variantId))return;let active=true;readStory(storyId).then(s=>{if(active)setLinkedStory({story:s,variantId});}).catch(e=>{if(active)setNotice(e.message);});return()=>{active=false;};},[]);
  const activeHistory=history.some(g=>g.status==="processing");
  useEffect(()=>{if(!activeHistory)return;const timer=setInterval(()=>void refreshHistory().catch(e=>setNotice(e.message)),2500);return()=>clearInterval(timer);},[refreshHistory,activeHistory]);

  const save=useCallback(async()=>{
    if(!valid)throw Error("Enter a title, non-empty paragraphs and supported settings.");
    const serialized=JSON.stringify(draft);
    if(scriptRef.current&&lastSaved.current===serialized)return scriptRef.current;
    if(savingRef.current)throw Error("Saving is in progress. Wait a moment.");
    savingRef.current=true;setSaving(true);
    try{
      const prior=scriptRef.current;
      const r=prior
        ?await api<Script>("/studio/scripts/"+prior.id,{...draft,expected_version:prior.current_version},undefined,"PATCH")
        :await api<Script>("/studio/scripts",{...draft,workspace_id:await defaultAudioWorkspace()});
      scriptRef.current=r;setScript(r);lastSaved.current=serialized;setSaved("Saved revision "+r.current_version);void reload().catch(()=>{});
      return r;
    }finally{savingRef.current=false;setSaving(false);}
  },[draft,valid,reload]);
  // On conflict stop until the user explicitly opens the latest revision.
  const [conflict,setConflict]=useState(false);
  const saveFailed=useCallback((e:unknown)=>{const msg=e instanceof Error?e.message:"Save failed.";setNotice(msg);if(msg.includes("edited elsewhere"))setConflict(true);},[]);
  useEffect(()=>{
    if(!valid||conflict||busy||saving||JSON.stringify(draft)===lastSaved.current)return;
    const timer=setTimeout(()=>void save().catch(e=>{saveFailed(e);setConflict(true);}),1000);
    return()=>clearTimeout(timer);
  },[valid,conflict,busy,saving,draft,save,saveFailed]);

  function applyProfilePreset(){
    if(!linkedPreset||!caps)return;
    const p=linkedPreset,m=caps.models[p.model];
    if(!m||!m.languages.includes(p.language)||!voicesFor(m,p.language).includes(p.voice)||!m.sample_rates.includes(p.sample_rate)||!(["pace","pitch","loudness"] as const).every(k=>Number.isFinite(p[k])&&p[k]>=m[k][0]&&p[k]<=m[k][1])){
      setNotice("This saved preset is no longer supported by the configured model.");return;
    }
    if(script&&!window.confirm("Apply these settings as a new revision of the current script? Its previous version stays unchanged."))return;
    setDraft(d=>({...d,model:p.model,sample_rate:p.sample_rate,segments:d.segments.map(seg=>({...seg,language:p.language,voice:p.voice,pace:p.pace,pitch:p.pitch,loudness:p.loudness}))}));
    setVoiceBatch([]);setSelected([]);setPlan(null);setConsent(false);setNotice("Provider-supported production settings applied. This is not a voice clone; no provider request was made.");setLinkedPreset(null);
  }
  async function importApprovedStory(){
    if(!linkedStory||!caps)return;
    const source=await readStory(linkedStory.story.id),variant=source.variants.find(v=>v.id===linkedStory.variantId);
    if(source.role==="reviewer"||source.archived||!source.source.approved||!variant?.script_approval||variant.stale)throw Error("Only an exact current approved narration may be copied to a private Studio draft.");
    const model=Object.keys(caps.models).find(m=>m===draft.model&&caps.models[m].languages.includes(variant.language)&&voicesFor(caps.models[m],variant.language).length)||Object.keys(caps.models).find(m=>caps.models[m].languages.includes(variant.language)&&voicesFor(caps.models[m],variant.language).length);
    if(!model)throw Error("No configured supported voice for this narration language.");
    const m=caps.models[model];const clamp=(n:number,bounds:number[])=>Math.max(bounds[0],Math.min(bounds[1],n));
    if(!window.confirm("Copy this exact approved source text into a separate private Studio draft? Existing newsroom approval stays on the original; no generation or editorial approval occurs."))return;
    if(draft.title&&JSON.stringify(draft)!==lastSaved.current&&!window.confirm("Discard your current unsaved Studio changes?"))return;
    const suffix=` · ${variant.segment_key} · source v${variant.source_version} · script v${variant.version}`;
    scriptRef.current=null;setScript(null);lastSaved.current="";setDraft({title:source.source.payload.title.slice(0,Math.max(0,120-suffix.length))+suffix,model,sample_rate:m.sample_rates[0],segments:[{text:variant.payload.text,language:variant.language,voice:voicesFor(m,variant.language)[0],pace:clamp(1,m.pace),pitch:clamp(0,m.pitch),loudness:clamp(1,m.loudness)}],glossary:[]});setConsent(false);setVoiceBatch([]);setSelected([]);setPlan(null);setConflict(false);setSaved("");setNotice(`Copied approved newsroom script SHA-256 ${variant.checksum} as a new Studio draft. No newsroom linkage or approval is created; review and attach actual audio separately.`);setLinkedStory(null);
  }
  function update(i:number,p:Partial<Segment>){setDraft(d=>({...d,segments:d.segments.map((s,j)=>j===i?{...s,...p}:s)}));setConsent(false);}
  function modelChange(model:string){
    const m=caps?.models[model];if(!m)return;
    setDraft(d=>({...d,model,sample_rate:m.sample_rates[0],segments:d.segments.map(s=>{const language=m.languages.includes(s.language)?s.language:m.languages[0];return {...s,language,voice:voicesFor(m,language)[0],pace:1,pitch:0,loudness:1};})}));setVoiceBatch([]);setConsent(false);
  }
  function importText(text:string){
    const paragraphs=text.split(/\r?\n\s*\r?\n/).map(t=>t.trim()).filter(Boolean);
    if(!paragraphs.length||paragraphs.length>100||text.length>30000)throw Error("Import 1–100 paragraphs, up to 30,000 characters.");
    setDraft(d=>({...d,segments:paragraphs.map(text=>({...d.segments[0],text}))}));setSelected([]);setConsent(false);
  }
  async function run(fn:()=>Promise<void>){
    setBusy(true);setNotice("");try{await fn();}catch(e){saveFailed(e);}finally{setBusy(false);}
  }
  function open(r:Script, historical=false){
    scriptRef.current=r;setScript(r);const value=copyDraft(r.revision);lastSaved.current=historical?"":JSON.stringify(value);setDraft(value);setSaved(historical?"Historical revision loaded; edits will be saved as a new revision.":"Saved revision "+r.current_version);setSelected([]);setVoiceBatch([]);setConsent(false);setConflict(false);
  }
  async function requestKey(tag:string){
    const bytes=await crypto.subtle.digest("SHA-256",new TextEncoder().encode(tag));
    const hash=Array.from(new Uint8Array(bytes),v=>v.toString(16).padStart(2,"0")).join("");
    if(keyRef.current.fingerprint!==hash){
      try{const prior=JSON.parse(sessionStorage.getItem("shruti-studio-request:"+hash)||"null");if(typeof prior==="string")keyRef.current={fingerprint:hash,key:prior};}catch{}
      if(keyRef.current.fingerprint!==hash)keyRef.current={fingerprint:hash,key:crypto.randomUUID()};
      try{sessionStorage.setItem("shruti-studio-request:"+hash,JSON.stringify(keyRef.current.key));}catch{}
    }
    return keyRef.current.key;
  }
  function clearKey(){
    try{sessionStorage.removeItem("shruti-studio-request:"+keyRef.current.fingerprint);}catch{}
    keyRef.current={fingerprint:"",key:""};
  }
  function planBody(s:Script){
    return {script_id:s.id,version:s.current_version,positions:selected.length?selected:null};
  }
  async function body(s:Script){
    return {...planBody(s),idempotency_key:await requestKey(fingerprint+":"+s.id+":"+s.current_version),permits_provider_processing:true,confirms_free_credits_and_no_billing:true};
  }
  const commonVoices=spec?.voices.filter(v=>draft.segments.filter((_,i)=>!selected.length||selected.includes(i)).every(p=>voicesFor(spec,p.language).includes(v)))||[];
  return <div className="space-y-5">
    {linkedStory&&<Card className="p-4 space-y-2"><h2 className="font-semibold text-sm">Copy approved newsroom script</h2><p className="text-xs break-words">{linkedStory.story.source.payload.title} · source v{linkedStory.story.source.version}. Only the exact current approved script is copied; this independent Studio draft has no editorial approval.</p><Button variant="outline" disabled={!caps||busy||saving} onClick={()=>void run(importApprovedStory)}>Copy approved text as new draft</Button></Card>}
    {linkedPreset&&<Card className="p-4 space-y-2"><h2 className="font-semibold text-sm">Saved voice-profile preset</h2><p className="text-xs">Verified server-side saved settings: {linkedPreset.model} · {linkedPreset.language} · {linkedPreset.voice} · pace {linkedPreset.pace}. Apply to the draft only; not a cloned voice.</p><Button variant="outline" disabled={!caps||busy||saving} onClick={applyProfilePreset}>Apply saved production preset</Button></Card>}
    <Card className="p-5 space-y-4">
      <div className="flex flex-wrap justify-between gap-2 items-center"><div><h2 className="font-semibold text-sm">Production script workspace</h2><p className="text-xs text-[#625A50]">Your scripts, revisions and real recordings are kept privately. Every paragraph can have its own language and supported speaker.</p></div><Button variant="outline" disabled={busy||saving} onClick={()=>{if(JSON.stringify(draft)!==lastSaved.current&&draft.title&&!window.confirm("Discard unsaved changes?"))return;scriptRef.current=null;setScript(null);lastSaved.current="";setDraft({...empty,segments:[{...blank}]});setSaved("");setSelected([]);setVoiceBatch([]);setConsent(false);setConflict(false);}}>New script</Button></div>
      <div className="flex flex-wrap gap-2"><select aria-label="Saved scripts" className={field} value={script?.id||""} disabled={busy||saving} onChange={e=>{const id=e.target.value;if(id){if(JSON.stringify(draft)!==lastSaved.current&&draft.title&&!window.confirm("Discard unsaved changes?"))return;void run(async()=>open(await api<Script>("/studio/scripts/"+id)));}}}><option value="">Open saved script</option>{list.map(s=><option key={s.id} value={s.id}>{s.title} · v{s.current_version}</option>)}</select>
      {script&&<select aria-label="Script revisions" className={field} disabled={busy||saving} value={script.revision.version} onChange={e=>void run(async()=>{const r=await api<Script>("/studio/scripts/"+script.id+"?version="+e.target.value);if(r.revision.version===r.current_version)open(r);else{setNotice("Historical revision preview: "+r.revision.title+" · "+r.revision.checksum.slice(0,12));if(window.confirm("Restore this exact historical revision as a new draft?"))open(r,true);}})}>{script.versions.map(v=><option key={v.version} value={v.version}>Revision {v.version}</option>)}</select>}
      <label className="min-w-0 max-w-full text-xs rounded-lg border border-[#C8BCAB] bg-white px-3 py-2">Import UTF-8 .txt<input aria-label="Import text script" type="file" accept=".txt,text/plain" disabled={busy||saving} className="block w-60 max-w-full" onChange={e=>{const f=e.target.files?.[0];if(f)void run(async()=>{if(f.size>120000)throw Error("Text file too large.");importText(new TextDecoder("utf-8",{fatal:true}).decode(await f.arrayBuffer()));});e.currentTarget.value="";}}/></label></div>
      <input aria-label="Script title" placeholder="Script title" className={field+" w-full"} value={draft.title} maxLength={120} onChange={e=>{setDraft(d=>({...d,title:e.target.value}));setConsent(false);}}/>
      <div className="flex flex-wrap gap-2"><label className="min-w-0 max-w-full text-xs">Model<select aria-label="Production model" value={draft.model} onChange={e=>modelChange(e.target.value)} className={field+" block"}>{Object.keys(caps?.models||{}).map(m=><option key={m} value={m}>{m==="configured-preview"?"Configured private preview":m}</option>)}</select></label><label className="min-w-0 max-w-full text-xs">WAV sample rate<select aria-label="Production sample rate" className={field+" block"} value={draft.sample_rate} onChange={e=>{setDraft(d=>({...d,sample_rate:Number(e.target.value)}));setConsent(false);}}>{spec?.sample_rates.map(x=><option key={x}>{x}</option>)}</select></label></div>
      {draft.segments.map((p,i)=><div key={i} className="rounded-lg border border-[#DED5C5] p-3 space-y-2">
        <div className="flex justify-between items-center"><label className="text-xs font-semibold"><input type="checkbox" checked={selected.includes(i)} onChange={e=>{setSelected(s=>e.target.checked?[...s,i]:s.filter(x=>x!==i));setConsent(false);}}/> Paragraph {i+1}</label><button type="button" className="text-xs underline" disabled={draft.segments.length===1} onClick={()=>{setDraft(d=>({...d,segments:d.segments.filter((_,j)=>i!==j)}));setSelected([]);setConsent(false);}}>Remove</button></div>
        {spec?.text_emotion_tags&&<p className="text-xs text-[#625A50]">Supported text tags: {spec.text_emotion_tags.map(t=>"<"+t+">").join(", ")}; {spec.text_sound_tags?.map(t=>"["+t+"]").join(", ")}. Use short tagged paragraphs; no invented emotion parameters.</p>}
        <textarea rows={4} aria-label={"Paragraph "+(i+1)} value={p.text} onChange={e=>update(i,{text:e.target.value})} className={field+" w-full"} placeholder="Write or paste narration text"/>
        {i===0&&draft.segments.length===1&&<button type="button" className="underline text-xs text-[#75492F]" onClick={()=>{try{importText(p.text);}catch(e){saveFailed(e);}}}>Split pasted text at blank lines</button>}
        <div className="flex flex-wrap gap-2"><label className="min-w-0 max-w-full text-xs">Language<select className={field+" block"} value={p.language} onChange={e=>update(i,{language:e.target.value,voice:voicesFor(spec,e.target.value)[0]||""})}>{spec?.languages.map(l=><option key={l}>{l}</option>)}</select></label><label className="min-w-0 max-w-full text-xs">Speaker<select className={field+" block"} value={p.voice} onChange={e=>update(i,{voice:e.target.value})}>{voicesFor(spec,p.language).map(v=><option key={v}>{v}</option>)}</select></label>
        {(["pace","pitch","loudness"] as const).filter(k=>spec&&spec[k][0]!==spec[k][1]).map(k=><label key={k} className="min-w-0 max-w-full text-xs capitalize">{k}<input type="number" className={field+" block w-24"} min={spec?.[k][0]} max={spec?.[k][1]} step=".05" value={p[k]} onChange={e=>update(i,{[k]:Number(e.target.value)})}/></label>)}</div>
      </div>)}
      <Button variant="outline" disabled={draft.segments.length>=100} onClick={()=>{setDraft(d=>({...d,segments:[...d.segments,{...d.segments[d.segments.length-1],text:""}]}));setConsent(false);}}>Add paragraph</Button>
      <div className="border-t border-[#DED5C5] pt-3 space-y-2"><h3 className="text-sm font-semibold">Pronunciation glossary</h3><p className="text-xs">Optional literal, case-sensitive script substitutions. Review the exact spoken text before generating; these are not provider dictionary controls.</p>{draft.glossary.map((g,i)=><div key={i} className="flex flex-wrap gap-2"><input aria-label={"Glossary term "+(i+1)} placeholder="Written term" value={g.term} className={field} onChange={e=>{setDraft(d=>({...d,glossary:d.glossary.map((x,j)=>j===i?{...x,term:e.target.value}:x)}));setConsent(false);}}/><input aria-label={"Glossary pronunciation "+(i+1)} placeholder="Spoken replacement" value={g.spoken} className={field} onChange={e=>{setDraft(d=>({...d,glossary:d.glossary.map((x,j)=>j===i?{...x,spoken:e.target.value}:x)}));setConsent(false);}}/><button className="underline text-xs" onClick={()=>{setDraft(d=>({...d,glossary:d.glossary.filter((_,j)=>j!==i)}));setConsent(false);}}>Remove</button></div>)}<Button variant="outline" disabled={draft.glossary.length>=100} onClick={()=>{setDraft(d=>({...d,glossary:[...d.glossary,{term:"",spoken:""}]}));setConsent(false);}}>Add glossary term</Button></div>
      <div className="flex flex-wrap gap-3 items-center"><Button variant="outline" disabled={!valid||busy||saving} onClick={()=>void run(async()=>{await save();setConflict(false);})}>Save revision</Button><span className="text-xs" role="status">{saving?"Saving…":saved||"Unsaved draft"}</span><span className="text-xs">{draft.segments.reduce((n,p)=>n+p.text.length,0)} / 30,000 characters</span></div>
    </Card>
    <Card className="p-5 space-y-3"><h2 className="font-semibold text-sm">Generate real narration</h2>
      <p className="text-xs">Generate {selected.length?selected.length+" selected paragraphs":"the entire script"} from its saved revision. Long paragraphs split at word boundaries, with no silent truncation.</p>
      <div className="space-y-1"><label className="text-xs font-semibold">Optional alternate voices (2–3 compatible voices)</label><div className="flex flex-wrap gap-2 max-h-32 overflow-auto">{commonVoices.map(v=><label className="text-xs" key={v}><input type="checkbox" checked={voiceBatch.includes(v)} disabled={voiceBatch.length>=3&&!voiceBatch.includes(v)} onChange={e=>{setVoiceBatch(x=>e.target.checked?[...x,v]:x.filter(y=>y!==v));setConsent(false);}}/> {v}</label>)}</div></div>
      <Button variant="outline" disabled={!valid||busy||saving||conflict||voiceBatch.length===1||voiceBatch.some(v=>!commonVoices.includes(v))} onClick={()=>void run(async()=>{const r=await save();const plans=await Promise.all((voiceBatch.length?voiceBatch:[null]).map(v=>api<Plan>("/studio/plan",{...planBody(r),voice_override:v})));const combined={parts:plans.flatMap(p=>p.parts),requests:plans.reduce((n,p)=>n+p.requests,0),characters:plans.reduce((n,p)=>n+p.characters,0),remaining_local_request_slots:plans[0].remaining_local_request_slots};setPlan(combined);setPlanFingerprint(fingerprint);setConsent(false);})}>Review exact generation plan</Button>
      {plan&&planFingerprint===fingerprint&&<div className="rounded-lg border p-3 space-y-2"><p className="text-xs font-semibold">{plan.requests} planned requests · {plan.characters} characters · {plan.remaining_local_request_slots} local request slots remaining (not credits)</p><div className="max-h-52 overflow-auto space-y-2">{plan.parts.map((p,i)=><p key={i} className="text-xs whitespace-pre-wrap [overflow-wrap:anywhere]"><strong>Paragraph {p.position+1}, part {p.part+1} · {p.input.voice} · {p.input.language}</strong><br/>{p.input.text}</p>)}</div></div>}
      {!caps?.live_enabled_for_account&&<p className="text-xs text-[#986443]">Live provider disabled. Configure the server with authorized credentials and verified free credits. No generated audio is substituted.</p>}
      <label className="flex items-start gap-2 text-xs"><input type="checkbox" checked={consent} onChange={e=>setConsent(e.target.checked)}/> I reviewed the exact plan, may send this text to Sarvam and verified sufficient free credits with no billing liability.</label>
      <Button variant="primary" disabled={!caps?.live_enabled_for_account||!valid||busy||saving||conflict||!consent||!plan||planFingerprint!==fingerprint||plan.requests>Math.min(caps.max_requests_per_batch,plan.remaining_local_request_slots)} onClick={()=>void run(async()=>{const r=await save();if(voiceBatch.length){await api("/studio/generate-batch",{...await body(r),voices:voiceBatch});}else await api("/studio/generate",await body(r));setNotice("Generation queued. Actual validated audio will appear in history.");setConsent(false);setPlan(null);clearKey();setHistoryPage(0);await refreshHistory();})}>Queue generation</Button>
    </Card>
    <Card className="p-5 space-y-3"><h2 className="font-semibold text-sm">Generation history</h2><p className="text-xs">Persisted attempts and output references. Completed paragraphs remain available even if another fails.</p>
      {!history.length&&<p className="text-xs">No generations yet.</p>}
      {history.map(g=><div className="rounded-lg border border-[#DED5C5] p-3 space-y-2" key={g.id}><div className="flex flex-wrap justify-between text-xs"><strong>{g.status.replaceAll("_"," ")} · {g.completed_parts}/{g.parts.length} audio parts</strong><span>{g.id.slice(0,8)}{g.parent?" · regenerated from "+g.parent.slice(0,8):""}</span></div>
        {g.assembled_asset&&<><Recording id={g.assembled_asset}/><label className="text-xs"><input type="checkbox" checked={comparison.includes(g.assembled_asset)} disabled={comparison.length>=2&&!comparison.includes(g.assembled_asset)} onChange={e=>setComparison(c=>e.target.checked?[...c,g.assembled_asset!]:c.filter(x=>x!==g.assembled_asset))}/> Select for comparison</label></>}
        {g.assembly_error&&<p className="text-xs text-[#986443]">Assembly failed; original completed parts remain below.</p>}
        {g.parts.map(p=><details key={p.ordinal} className="rounded border p-2 text-xs"><summary>Paragraph {p.position+1} / part {p.part+1} · {p.input.voice} · {p.job.status}</summary><p className="whitespace-pre-wrap [overflow-wrap:anywhere] my-2">{p.input.text}</p>{p.job.error_code&&<p>{p.job.error_code}{p.job.outcome_unknown?" · outcome unknown; replay blocked":""}</p>}{Boolean(p.job.receipt?.warning_count)&&<p>Provider returned {p.job.receipt?.warning_count} warning(s); listen and review before using.</p>}{p.storage_error&&<p>Local import failed; retained provider bytes can be imported again.</p>}{p.audio_asset&&<Recording id={p.audio_asset}/>}
          {["queued","running"].includes(p.job.status)&&<Button variant="outline" size="sm" disabled={busy} onClick={()=>void run(async()=>{if(window.confirm("Cancel this provider job? It may be shared by another generation; dispatched credits may still be used."))await api("/jobs/"+p.job.id+"/cancel",{confirm:true});await refreshHistory();})}>Cancel job</Button>}
          {!["queued","running","cancellation_requested"].includes(p.job.status)&&!p.job.replay_blocked&&caps?.live_enabled_for_account&&<Button variant="outline" size="sm" disabled={busy} onClick={()=>void run(async()=>{if(!window.confirm("Regenerate this entire paragraph using its exact saved settings? Earlier parts stay intact. Confirm permission and sufficient free credits with no billing liability."))return;const tag=g.id+":"+p.position;await api("/studio/regenerate-segment",{generation_id:g.id,positions:[p.position],idempotency_key:await requestKey(tag),permits_provider_processing:true,confirms_free_credits_and_no_billing:true});clearKey();await refreshHistory();})}>Regenerate paragraph</Button>}
        </details>)}
        {(g.assembly_error||g.parts.some(p=>p.storage_error))&&<Button variant="outline" disabled={busy} onClick={()=>void run(async()=>{await api("/studio/generations/"+g.id+"/retry-storage",{});await refreshHistory();})}>Retry local storage only</Button>}
      </div>)}
      <div className="flex flex-wrap gap-2"><Button variant="outline" size="sm" disabled={historyPage===0} onClick={()=>setHistoryPage(p=>p-1)}>Previous history</Button><Button variant="outline" size="sm" disabled={history.length<20} onClick={()=>setHistoryPage(p=>p+1)}>Next history</Button>{comparison.length===2&&<Link className="underline text-xs text-[#75492F]" href={"/labs/comparison?asset="+comparison[0]+"&assetB="+comparison[1]}>Compare selected versions in Comparison Lab</Link>}</div>
      <LibraryPicker label="Select existing recording in Studio" onSelect={setExisting}/>{existing&&<Recording id={existing.id}/>}
    </Card>
    {notice&&<p role="status" className="text-sm text-[#986443]">{notice}</p>}
  </div>;
}

function Recording({id}:{id:string}){
  const [stories,setStories]=useState<Summary[]>([]),[story,setStory]=useState(""),[notice,setNotice]=useState(""),[busy,setBusy]=useState(false);
  const [metadata,setMetadata]=useState<LibraryAsset|null>(null),[peaks,setPeaks]=useState<{min:number;max:number}[]>([]);
  async function inspect(){setBusy(true);try{const [m,p]=await Promise.all([api<LibraryAsset>("/audio/"+id),api<{peaks:{min:number;max:number}[]}>("/audio/"+id+"/waveform")]);setMetadata(m);setPeaks(p.peaks);}catch(e){setNotice(e instanceof Error?e.message:"Metadata unavailable.");}finally{setBusy(false);}}
  async function load(){setBusy(true);try{const r=await readStories();setStories(r.items.filter(s=>s.role==="editor"||s.role==="owner"));setNotice(r.items.length?"Choose an authorized story.":"No editable stories yet.");}catch(e){setNotice(e instanceof Error?e.message:"Unable to load stories.");}finally{setBusy(false);}}
  async function attach(){if(!story||!window.confirm("Attach this recording to the selected story as a private library reference? This is not an approved narration or release."))return;setBusy(true);try{await api("/audio/"+id+"/attach",{kind:"story",target_id:story,confirm_share:true});setNotice("Private story attachment saved; editorial review is still required.");}catch(e){setNotice(e instanceof Error?e.message:"Attachment failed.");}finally{setBusy(false);}}
  return <div className="space-y-2"><audio src={audioURL(id)+"?original=true"} controls preload="none" className="w-full max-w-lg" aria-label="Generated recording"/><Button variant="outline" size="sm" disabled={busy} onClick={()=>void inspect()}>Inspect waveform and metadata</Button>{metadata&&<><p className="text-xs break-all">{duration(metadata.duration_ms)} · {metadata.sample_rate} Hz · {metadata.channels} ch · SHA-256 {metadata.checksum}</p>{peaks.length>0&&<svg viewBox={"0 0 "+peaks.length+" 100"} preserveAspectRatio="none" role="img" aria-label="Measured waveform from actual audio samples" className="h-20 w-full rounded bg-[#EFE8DC]">{peaks.map((p,i)=><line key={i} x1={i} x2={i} y1={50-p.max*49} y2={50-p.min*49} stroke="#986443" strokeWidth="0.9"/>)}</svg>}</>}<div className="flex flex-wrap gap-3 text-xs text-[#75492F]"><a className="underline" href={audioURL(id,"download")}>Download actual audio</a><Link href={"/library?asset="+id} className="underline">Audio Library</Link><Link href={"/labs/anatomy?asset="+id} className="underline">Voice Anatomy</Link><Link href={"/labs/comparison?asset="+id} className="underline">Comparison Lab</Link><Link href={"/verification?asset="+id} className="underline">Speech Verification</Link><Link href={"/refinement?asset="+id} className="underline">Refinement Editor</Link><Link href="/dashboard" className="underline">Newsroom</Link><Link href={"/transcription?asset="+id} className="underline">Transcription</Link></div><div className="flex flex-wrap items-center gap-2 text-xs"><Button variant="outline" size="sm" disabled={busy} onClick={()=>void load()}>Choose story to attach</Button>{stories.length>0&&<><select aria-label="Attach to story" className={field} value={story} onChange={e=>setStory(e.target.value)}><option value="">Select story</option>{stories.map(s=><option key={s.id} value={s.id}>{s.title}</option>)}</select><Button variant="outline" size="sm" disabled={!story||busy} onClick={()=>void attach()}>Attach recording</Button></>}{notice&&<span role="status">{notice}</span>}</div></div>;
}
