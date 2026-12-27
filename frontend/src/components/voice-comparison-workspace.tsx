"use client";

import {useEffect, useRef, useState} from "react";
import Link from "next/link";
import {api,useWorkspace} from "@/lib/api";
import {audioURL,defaultAudioWorkspace,duration,uploadAudio,type LibraryAsset} from "@/lib/audio-library";
import {LibraryPicker} from "@/components/library-picker";
import {LibraryMicrophone} from "@/components/library-microphone";
import {BlindListeningWorkspace,BlindStudyPanel} from "@/components/blind-listening-workspace";
import {Button,Card,SectionHeader,StatusNotice} from "@/components/ui/primitives";

const MODES=[
  ["ai_ai","AI voice vs AI voice"],["human_ai","Human vs AI"],["original_edited","Original vs edited"],
  ["baseline_variant","Baseline vs variant"],["before_after","Before vs after correction"],
  ["same_script","Same script, voices or models"],["language_editions","Different language editions"],["other","Other recording comparison"],
] as const;
type Mode=typeof MODES[number][0];
type TranscriptList={id:string;asset_id:string;title:string;current_version:number;kind:string};
type TranscriptVersion={version:number;kind:string;checksum:string};
type Selection={asset:LibraryAsset;profile?:string;transcriptId?:string;transcriptVersion?:number;versions?:TranscriptVersion[]};
type Entity={literal:string;kind:string;normalized:string|null;unit:string|null;left_context:string[];right_context:string[];span:number[]};
type Pair={a:string;b:string;acoustic:Record<string,{a:number|null;b:number|null;delta:number|null;unit:string}>;spectral_bands:Record<string,{a:number|null;b:number|null;delta:number|null;unit:string}>;transcript:{status:string;scope:string;truncated?:boolean;diff:{operation:string;a:string;b:string}[];alignment:{token:string;a_ms:number[];b_ms:number[]}[];entities?:{items:{a:Entity|null;b:Entity|null;status:string}[];truncated:boolean}}};
type Input={ordinal:number;asset_id:string;asset_checksum:string;analysis_audio_checksum:string;display_name:string;audio_version:number;declared_source:string;analysis_id:string;algorithm_version:string;summary:Record<string,unknown>;transcript:{id:string;version:number;language:string|null;kind:string;text:string;checksum:string}|null};
type Preview={id:string;asset_id:string;input_lufs:number;measured_lufs:number;gain_db:number;target_lufs:number};
type Rating={clarity:number;pronunciation:number;naturalness:number;listening_comfort:number;editorial_suitability:number};
type Event={id:string;created:string;reviewer:string;ordinal:number;kind:string;payload:Record<string,unknown>};
type Report={id:string;title:string;mode:Mode;inputs:Input[];pairs:Pair[];scope:string;processed_auditions:Preview[];annotations:Event[];reviews:Event[];history:{ordinal:number;kind:string;created:string}[];report_revision:number};
type ProfileSelection={id:string;items:{sample_id:string;title:string;sample_sha:string;library_asset:{id:string;display_name:string;version:number}|null}[]};
type Defaults={max_duration_seconds:number;max_file_bytes:number;max_upload_bytes?:number};
const label=(s:string)=>s.replaceAll("_"," ");
const secs=(ms:number)=>Math.round(ms)/1000;
const fmt=(n:number|null|undefined)=>n===null||n===undefined?"—":Number.isFinite(n)?n.toFixed(3):"—";
const ratingsKeys=["clarity","pronunciation","naturalness","listening_comfort","editorial_suitability"] as const;
const emptyRatings=()=>({clarity:0,pronunciation:0,naturalness:0,listening_comfort:0,editorial_suitability:0});

function RecordingChooser({index,selection,onChange,disabled}:{index:number;selection:Selection|null;onChange:(s:Selection|null)=>void;disabled:boolean}){
  const {data}=useWorkspace();
  const [referenceProfiles,setReferenceProfiles]=useState<{id:string;name:string}[]>([]);
  useEffect(()=>{let active=true;api<{items:{id:string;name:string}[]}>("/profiles/reference?limit=100").then(r=>{if(active)setReferenceProfiles(r.items);}).catch(()=>{});return()=>{active=false;};},[]);
  const profiles=[...referenceProfiles,...data.profiles.filter(p=>!referenceProfiles.some(r=>r.id===p.id))];
  const [rights,setRights]=useState(false),[error,setError]=useState(""),[busy,setBusy]=useState(false);
  const [transcriptData,setTranscriptData]=useState<{asset:string;items:TranscriptList[]}|null>(null);
  const assetId=selection?.asset.id;
  const transcripts=transcriptData?.asset===assetId?transcriptData?.items||[]:[];
  useEffect(()=>{if(!assetId)return;let active=true;api<{items:TranscriptList[]}>("/comparison/recordings/"+assetId+"/transcripts").then(r=>{if(active)setTranscriptData({asset:assetId,items:r.items});}).catch(e=>{if(active)setError(e.message);});return()=>{active=false;};},[assetId]);
  const [profile,setProfile]=useState(""),[samples,setSamples]=useState<ProfileSelection|null>(null),[sample,setSample]=useState("");
  const [limits,setLimits]=useState<Defaults>({max_duration_seconds:1200,max_file_bytes:64*1024*1024});
  const char=String.fromCharCode(65+index);
  useEffect(()=>{let active=true;api<Defaults>("/audio/capabilities").then(v=>{if(active)setLimits(v);}).catch(()=>{});return()=>{active=false;};},[]);
  useEffect(()=>{if(!profile)return;let active=true;api<ProfileSelection>("/comparison/profiles/"+profile+"/inputs").then(v=>{if(active)setSamples(v);}).catch(e=>{if(active)setError(e.message);});return()=>{active=false;};},[profile]);
  async function selectAsset(asset:LibraryAsset,profileId?:string){onChange({asset,profile:profileId});setError("");}
  async function upload(f:File,recorded=false){if(!rights)throw Error("Confirm recording permission first.");const w=await defaultAudioWorkspace(),r=await uploadAudio([f],w,recorded?"human_reference":"uploaded",recorded);if(!r.items.length)throw Error(r.errors.map(e=>e.detail).join("; ")||"No recording saved.");await selectAsset(r.items[0]);}
  async function chooseTranscript(id:string){if(!selection)return;if(!id){onChange({asset:selection.asset,profile:selection.profile});return;}setBusy(true);setError("");try{const r=await api<{versions:TranscriptVersion[]}>("/transcripts/"+id);const usable=r.versions.filter(v=>v.kind==="provider_original"||v.kind==="human_corrected");if(!usable.length)throw Error("No original or corrected transcript version.");onChange({...selection,transcriptId:id,transcriptVersion:usable[0].version,versions:usable});}catch(e){setError(e instanceof Error?e.message:"Transcript unavailable.");}finally{setBusy(false);}}
  return <Card className="p-4 space-y-3">
    <h3 className="text-sm font-semibold">Recording {char}</h3>
    <LibraryPicker label={"Library recording "+char} queryParam={index===0?"asset":index===1?"assetB":"asset"+char} disabled={disabled||busy} onSelect={a=>selectAsset(a)}/>
    <label className="flex gap-2 text-xs"><input type="checkbox" checked={rights} onChange={e=>setRights(e.target.checked)}/> I have permission to store and compare this recording.</label>
    <label className="text-xs block">Upload actual audio<input aria-label={"Upload recording "+char} className="block text-xs max-w-full" type="file" accept="audio/*,video/mp4,video/quicktime" disabled={disabled||busy||!rights} onChange={e=>{const f=e.target.files?.[0];if(f){setBusy(true);setError("");void upload(f).catch(x=>setError(x.message)).finally(()=>setBusy(false));}}}/></label>
    <LibraryMicrophone disabled={disabled||busy||!rights} maxSeconds={limits.max_duration_seconds||1200} maxBytes={limits.max_file_bytes||limits.max_upload_bytes||64*1024*1024} onSave={f=>upload(f,true)}/>
    <details className="text-xs space-y-2"><summary>Pick an actual Voice Profile recording</summary>
      <select className="block w-full border rounded p-2" aria-label={"Voice profile "+char} value={profile} onChange={e=>{setProfile(e.target.value);setSamples(null);setSample("");}}><option value="">Choose saved voice profile</option>{profiles.map(p=><option key={p.id} value={p.id}>{p.name}</option>)}</select>
      {samples&&<><select className="block border rounded p-2 max-w-full" aria-label={"Profile recording "+char} value={sample} onChange={e=>setSample(e.target.value)}><option value="">Choose exact recording</option>{samples.items.map(s=><option key={s.sample_id} value={s.sample_id}>{s.title} · {s.library_asset?"in library":"import actual legacy bytes"}</option>)}</select><Button variant="outline" size="sm" disabled={!sample||!rights||disabled||busy} onClick={async()=>{setBusy(true);setError("");try{const a=await api<LibraryAsset>("/comparison/profiles/"+profile+"/inputs",{sample_id:sample,workspace_id:await defaultAudioWorkspace(),rights_confirmed:true});await selectAsset(a,profile);}catch(e){setError(e instanceof Error?e.message:"Profile recording unavailable.");}finally{setBusy(false);}}}>Use exact profile recording</Button></>}
      <p>A profile average is not audio. Select a real stored recording from its references.</p>
    </details>
    {selection&&<div className="rounded-lg border p-3 space-y-2 text-xs">
      <p><strong>{selection.asset.display_name}</strong> · v{selection.asset.version} · {duration(selection.asset.duration_ms)}</p><audio controls preload="none" className="w-full" src={audioURL(selection.asset.id)} aria-label={"Selected recording "+char}/>
      <label>Exact transcript (optional)<select className="block w-full border rounded p-2" aria-label={"Transcript "+char} value={selection.transcriptId||""} disabled={busy||disabled} onChange={e=>void chooseTranscript(e.target.value)}><option value="">No transcript; rate and textual differences unavailable</option>{transcripts.filter(t=>t.asset_id===selection.asset.id).map(t=><option key={t.id} value={t.id}>{t.title} · {t.kind}</option>)}</select></label>
      {selection.versions&&<label>Transcript version<select className="block border rounded p-2" aria-label={"Transcript version "+char} value={selection.transcriptVersion||""} onChange={e=>onChange({...selection,transcriptVersion:Number(e.target.value)})}>{selection.versions.map(v=><option key={v.version} value={v.version}>v{v.version} · {v.kind}</option>)}</select></label>}
      {!transcripts.some(t=>t.asset_id===selection.asset.id)&&<Link className="underline" href={"/transcription?asset="+selection.asset.id}>Open Transcription (no automatic provider calls)</Link>}
      <button className="block underline" type="button" onClick={()=>onChange(null)} disabled={disabled}>Clear recording {char}</button>
    </div>}
    {error&&<p role="alert" className="text-xs text-[#986443]">{error}</p>}
  </Card>;
}

function Waveform({asset,span,onSeek}:{asset:Input;span:[number,number];onSeek:(t:number)=>void}){
  const [peaks,setPeaks]=useState<{min:number;max:number}[]>([]),[error,setError]=useState("");
  useEffect(()=>{let active=true;api<{peaks:{min:number;max:number}[];analysis_checksum:string}>("/audio/"+asset.asset_id+"/waveform").then(r=>{if(!active)return;if(r.analysis_checksum!==asset.analysis_audio_checksum)throw Error("Waveform source checksum mismatch.");setPeaks(r.peaks);}).catch(e=>{if(active)setError(e.message);});return()=>{active=false;};},[asset.asset_id,asset.analysis_audio_checksum]);
  const ms=Number(asset.summary.duration_ms);
  const visible=peaks.map((p,i)=>({p,t:(i+.5)*ms/peaks.length})).filter(x=>x.t>=span[0]&&x.t<=span[1]);
  const width=Math.max(1,span[1]-span[0]);
  return <div className="space-y-1">
    {peaks.length>0&&<svg role="img" aria-label="Waveform from actual analysis recording" viewBox="0 0 800 84" preserveAspectRatio="none" className="w-full h-20 bg-[#fff] border rounded" onClick={e=>{const r=e.currentTarget.getBoundingClientRect();onSeek(Math.max(0,Math.min(ms,span[0]+(e.clientX-r.x)/r.width*width)));}}><line x1="0" x2="800" y1="42" y2="42" stroke="#DED5C5"/>{visible.map(({p,t},i)=><line key={i} stroke="#986443" strokeWidth={1.4} x1={(t-span[0])/width*800} x2={(t-span[0])/width*800} y1={42-40*p.min} y2={42-40*p.max}/>)}</svg>}
    <p className="text-xs text-[#625A50]">{peaks.length? "Actual audio bins · "+secs(span[0])+"–"+secs(span[1])+" s":error?"Waveform unavailable":"Loading actual waveform…"}</p>{error&&<p role="alert" className="text-xs">{error}</p>}
  </div>;
}

function ReportView({report,onRefresh}:{report:Report;onRefresh:(r:Report)=>void}){
  const tracks=useRef<Record<string,HTMLAudioElement|null>>({});
  const [matched,setMatched]=useState(false),[loop,setLoop]=useState(false),[start,setStart]=useState(0),[end,setEnd]=useState(0),[position,setPosition]=useState(0),[zoom,setZoom]=useState(1),[notice,setNotice]=useState(""),[busy,setBusy]=useState(false);
  const [reviewed,setReviewed]=useState(false),[ratings,setRatings]=useState<Record<string,Rating>>({}),[preferred,setPreferred]=useState(""),[notes,setNotes]=useState("");
  const [annTrack,setAnnTrack]=useState(report.inputs[0].asset_id),[annStart,setAnnStart]=useState(0),[annEnd,setAnnEnd]=useState(0),[annText,setAnnText]=useState("");
  const [historical,setHistorical]=useState("");
  const min=Math.min(...report.inputs.map(t=>Number(t.summary.duration_ms))),max=Math.max(...report.inputs.map(t=>Number(t.summary.duration_ms)));
  const actualEnd=end||Math.min(min/1000,5);
  const spanWidth=max/zoom,spanStart=Math.max(0,Math.min(max-spanWidth,position*1000-spanWidth/2));
  const span:[number,number]=[spanStart,spanStart+spanWidth];
  const pauseAll=()=>Object.values(tracks.current).forEach(a=>a?.pause());
  function seekAll(time:number){Object.values(tracks.current).forEach(a=>{if(a&&Number.isFinite(a.duration))a.currentTime=Math.min(time,a.duration);});setPosition(time);}
  async function syncPlay(){setNotice("");try{seekAll(Math.min(position,min/1000));await Promise.all(Object.values(tracks.current).filter((a):a is HTMLAudioElement=>!!a).map(a=>a.play()));}catch(e){pauseAll();setNotice(e instanceof Error?e.message:"Synchronized playback unavailable.");}}
  async function switchTo(id:string){const playing=Object.values(tracks.current).find(a=>a&&!a.paused);const t=playing?.currentTime??position;pauseAll();const a=tracks.current[id];if(a){try{a.currentTime=Math.min(t,Number.isFinite(a.duration)?a.duration:t);await a.play();}catch(e){setNotice(e instanceof Error?e.message:"Playback unavailable.");}}}
  function loopTick(a:HTMLAudioElement){if(loop&&actualEnd>start&&a.currentTime>=actualEnd)a.currentTime=start;if(!a.paused)setPosition(a.currentTime);}
  async function run(fn:()=>Promise<Report>){setBusy(true);setNotice("");try{onRefresh(await fn());}catch(e){setNotice(e instanceof Error?e.message:"Request failed.");}finally{setBusy(false);}}
  return <div className="space-y-4">
    <Card className="p-4 space-y-3"><h2 className="font-semibold">{report.title}</h2><p className="text-xs text-[#625A50]">Report revision {report.report_revision} · {label(report.mode)}. {report.scope}</p>
      <div className="flex flex-wrap gap-2"><Button variant="outline" size="sm" onClick={()=>void syncPlay()}>Play all at same elapsed time</Button><Button variant="outline" size="sm" onClick={pauseAll}>Pause all</Button>{report.inputs.map((a,i)=><Button key={a.asset_id} variant="outline" size="sm" onClick={()=>void switchTo(a.asset_id)}>Switch to {String.fromCharCode(65+i)}</Button>)}</div>
      <p className="text-xs">Synchronized controls use elapsed recording time, not acoustic or semantic alignment.</p>
      <label className="block text-xs">Seek all recordings · {position.toFixed(2)} s<input aria-label="Seek all recordings" className="block w-full" type="range" step={.01} min={0} max={min/1000} value={Math.min(position,min/1000)} onChange={e=>seekAll(Number(e.target.value))}/></label>
      <div className="flex flex-wrap gap-3 text-xs items-end"><label>Timeline zoom <select className="border rounded p-2" value={zoom} onChange={e=>setZoom(Number(e.target.value))}>{[1,2,4,8,16].map(n=><option key={n} value={n}>{n}×</option>)}</select></label><label>Loop start (s)<input className="block w-24 border rounded p-1" type="number" step=".1" min={0} max={min/1000} value={start} onChange={e=>setStart(Number(e.target.value))}/></label><label>Loop end (s)<input className="block w-24 border rounded p-1" type="number" step=".1" min={0} max={min/1000} value={actualEnd} onChange={e=>setEnd(Number(e.target.value))}/></label><label><input type="checkbox" disabled={start<0||actualEnd<=start||actualEnd>min/1000} checked={loop} onChange={e=>{setLoop(e.target.checked);if(e.target.checked)seekAll(start);}}/> Loop selected time</label></div>
      {!!report.processed_auditions.length?<label className="flex gap-2 text-xs"><input type="checkbox" checked={matched} onChange={e=>{pauseAll();setMatched(e.target.checked);}}/> Listen to separately processed loudness-matched mono audition copies (not originals)</label>:<Button variant="outline" disabled={busy} onClick={()=>{if(window.confirm("Make separately labeled gain-only mono audition copies? Originals remain untouched. This local operation costs no provider credits."))void run(()=>api<Report>("/comparison/"+report.id+"/loudness-match",{confirms_processed_audition:true}));}}>Prepare local loudness-matched listening</Button>}
      <p className="text-xs">Original analysis copies are used for ordinary playback; native originals always remain downloadable. Processed audition loudness is remeasured; unavailable for silent or over-two-minute recordings.</p>
      {notice&&<p role="alert" className="text-xs text-[#986443]">{notice}</p>}
    </Card>
    <div className="grid gap-4 lg:grid-cols-2">{report.inputs.map((a,i)=>{const p=report.processed_auditions.find(x=>x.asset_id===a.asset_id);return <Card className="p-4 space-y-3" key={a.asset_id}><h3 className="font-semibold text-sm">{String.fromCharCode(65+i)} · {a.display_name}</h3><p className="text-xs">v{a.audio_version} · {label(a.declared_source)} · {duration(Number(a.summary.duration_ms))}</p><Waveform asset={a} span={span} onSeek={ms=>{const x=tracks.current[a.asset_id];if(x)x.currentTime=ms/1000;setPosition(ms/1000);}}/><audio controls preload="metadata" ref={e=>{tracks.current[a.asset_id]=e;}} key={matched?"matched":"normal"} src={matched&&p?"/api/v1/comparison/"+report.id+"/audition/"+p.id:audioURL(a.asset_id)} aria-label={"Comparison playback "+String.fromCharCode(65+i)} className="w-full" onTimeUpdate={e=>loopTick(e.currentTarget)}/>{matched&&p&&<p className="text-xs">Processed: {p.input_lufs} → {p.measured_lufs} LUFS · gain {p.gain_db} dB</p>}<div className="flex flex-wrap gap-2 text-xs"><a className="underline" href={audioURL(a.asset_id,"download")}>Original recording</a><Link className="underline" href={"/labs/anatomy?asset="+a.asset_id}>Inspect anatomy</Link><Link className="underline" href={"/refinement?asset="+a.asset_id}>Refine a new version</Link></div>{a.transcript&&<details><summary className="text-xs">Transcript v{a.transcript.version} · {a.transcript.language||"unknown language"}</summary><pre className="text-xs whitespace-pre-wrap max-h-44 overflow-auto">{a.transcript.text}</pre></details>}</Card>;})}</div>
    {report.pairs.map((pair,i)=><Card key={i} className="p-4 space-y-3"><h3 className="font-semibold">Measurements {String.fromCharCode(65+report.inputs.findIndex(a=>a.asset_id===pair.a))} vs {String.fromCharCode(65+report.inputs.findIndex(a=>a.asset_id===pair.b))}</h3><div className="overflow-x-auto"><table className="text-xs w-full"><thead><tr><th className="text-left">Measured feature</th><th>A</th><th>B</th><th>B − A</th><th>Unit</th></tr></thead><tbody>{Object.entries(pair.acoustic).map(([key,m])=><tr className="border-t" key={key}><td className="py-1">{label(key)}</td><td className="text-center">{fmt(m.a)}</td><td className="text-center">{fmt(m.b)}</td><td className="text-center">{fmt(m.delta)}</td><td>{m.unit}</td></tr>)}</tbody></table></div>
      <details><summary className="text-sm">Measured spectral-band summaries</summary><p className="text-xs">Band distribution, not speaker identity.</p><pre className="text-xs whitespace-pre-wrap">{JSON.stringify(pair.spectral_bands,null,2)}</pre></details>
      <h4 className="font-medium text-sm">Transcript & critical entity candidate differences</h4><p className="text-xs">{pair.transcript.scope}</p>{pair.transcript.diff.map((d,j)=><p className="border rounded p-2 text-xs" key={j}>{label(d.operation)}: {d.a||"—"} → {d.b||"—"}</p>)}
      {Boolean(pair.transcript.entities?.items?.length)&&pair.transcript.entities&&<div className="space-y-1 max-h-64 overflow-auto">{pair.transcript.entities.items.map((e,j)=><p className="border rounded p-2 text-xs" key={j}>{label(e.status)} · {e.a?.literal||"—"} ({e.a?.normalized||"uncertain"}) → {e.b?.literal||"—"} ({e.b?.normalized||"uncertain"})<br/>{e.a?.left_context.join(" ")} […] {e.a?.right_context.join(" ")}</p>)}</div>}
      {pair.transcript.truncated&&<p className="text-xs">Text comparison length limit reached; no incomplete transcript alignment is shown.</p>}
      {pair.transcript.alignment.length>0&&<details><summary className="text-sm">Verified equal-text word timestamp pairs ({pair.transcript.alignment.length})</summary><div className="max-h-56 overflow-auto space-y-1">{pair.transcript.alignment.map((w,j)=><button key={j} className="block text-xs underline" onClick={()=>{pauseAll();const a=tracks.current[pair.a],b=tracks.current[pair.b];if(a)a.currentTime=w.a_ms[0]/1000;if(b)b.currentTime=w.b_ms[0]/1000;}}>{w.token}: A {secs(w.a_ms[0])}–{secs(w.a_ms[1])}s / B {secs(w.b_ms[0])}–{secs(w.b_ms[1])}s</button>)}</div></details>}
    </Card>)}
    <Card className="p-4 space-y-2"><h3 className="font-semibold">Timestamped annotations</h3><label className="block text-xs">Recording<select className="ml-2 border rounded p-1" value={annTrack} onChange={e=>setAnnTrack(e.target.value)}>{report.inputs.map(t=><option key={t.asset_id} value={t.asset_id}>{t.display_name}</option>)}</select></label><div className="flex gap-2 text-xs"><label>Start (ms)<input className="block w-24 border rounded p-1" type="number" min={0} value={annStart} onChange={e=>setAnnStart(Number(e.target.value))}/></label><label>End (ms)<input className="block w-24 border rounded p-1" type="number" min={0} value={annEnd} onChange={e=>setAnnEnd(Number(e.target.value))}/></label></div><textarea className="border rounded p-2 w-full text-sm" placeholder="Observation about this exact region" value={annText} maxLength={1000} onChange={e=>setAnnText(e.target.value)}/><Button variant="outline" disabled={busy||!annText.trim()||annEnd<=annStart} onClick={()=>void run(async()=>{const r=await api<Report>("/comparison/"+report.id+"/annotations",{asset_id:annTrack,start_ms:annStart,end_ms:annEnd,text:annText});setAnnText("");return r;})}>Save annotation</Button>{report.annotations.map(e=><p key={e.id} className="text-xs">{String(e.payload.text)} · {String(e.payload.start_ms)}–{String(e.payload.end_ms)} ms <span className="text-[#625A50]">rev {e.ordinal}</span></p>)}</Card>
    <BlindStudyPanel key={report.id} reportId={report.id} inputs={report.inputs} previews={report.processed_auditions}/>
    <Card className="p-4 space-y-3"><h3 className="font-semibold">Subjective listening observations</h3><p className="text-xs">Rate only after actual listening. No automatic naturalness score or independent blinded trial claim is generated.</p>
      {report.inputs.map((a,i)=><div key={a.asset_id} className="border rounded p-3 space-y-1"><p className="text-sm font-medium">{String.fromCharCode(65+i)} · {a.display_name}</p><div className="flex flex-wrap gap-3">{ratingsKeys.map(k=><label className="text-xs" key={k}>{label(k)}<select className="block border rounded p-1" value={ratings[a.asset_id]?.[k]||0} onChange={e=>setRatings(old=>({...old,[a.asset_id]:{...(old[a.asset_id]||emptyRatings()),[k]:Number(e.target.value)}}))}><option value={0}>Not rated</option>{[1,2,3,4,5].map(n=><option key={n} value={n}>{n}</option>)}</select></label>)}</div></div>)}
      <label className="text-xs block">Preferred recording<select className="block border p-1 rounded" value={preferred} onChange={e=>setPreferred(e.target.value)}><option value="">No preference</option>{report.inputs.map(a=><option key={a.asset_id} value={a.asset_id}>{a.display_name}</option>)}</select></label><textarea value={notes} maxLength={2000} onChange={e=>setNotes(e.target.value)} placeholder="Listening notes (pronunciation, clarity, context)" className="w-full border rounded p-2 text-sm"/><label className="text-xs flex gap-2"><input type="checkbox" checked={reviewed} onChange={e=>setReviewed(e.target.checked)}/> I actually listened to every selected recording and these are my own observations.</label><Button variant="primary" disabled={busy||!reviewed||!report.inputs.every(a=>ratingsKeys.every(k=>ratings[a.asset_id]?.[k]>0))} onClick={()=>void run(async()=>{const r=await api<Report>("/comparison/"+report.id+"/review",{asset_ids:report.inputs.map(a=>a.asset_id),ratings,preferred_asset_id:preferred||null,notes,confirms_actual_listening:true});setReviewed(false);return r;})}>Save listening review</Button>
      {report.reviews.map(r=><details key={r.id}><summary className="text-xs">Review revision {r.ordinal} · {r.created}</summary><pre className="text-xs whitespace-pre-wrap">{JSON.stringify(r.payload,null,2)}</pre></details>)}
      <div className="flex items-center flex-wrap gap-2 text-xs"><a href={"/api/v1/comparison/"+report.id+"/export"} className="underline">Download current JSON report</a><label>Historical observation revision<select className="ml-2 border rounded p-1" value={historical} onChange={e=>setHistorical(e.target.value)}><option value="">Select revision</option><option value="0">Original measured report</option>{report.history.map(h=><option key={h.ordinal} value={h.ordinal}>{h.ordinal} · {h.kind}</option>)}</select></label>{historical!==""&&<a className="underline" href={"/api/v1/comparison/"+report.id+"/export?revision="+historical}>Download historical report</a>}</div>
    </Card>
  </div>;
}

export function VoiceComparisonWorkspace(){
  const [slots,setSlots]=useState<(Selection|null)[]>([null,null]),[mode,setMode]=useState<Mode>("other"),[title,setTitle]=useState("Voice comparison"),[same,setSame]=useState(false),[report,setReport]=useState<Report|null>(null);
  const [history,setHistory]=useState<{id:string;title:string;created:string;input_count:number}[]>([]),[busy,setBusy]=useState(false),[notice,setNotice]=useState("");
  useEffect(()=>{let active=true;api<{items:typeof history}>("/comparison").then(r=>{if(active)setHistory(r.items);}).catch(e=>{if(active)setNotice(e.message);});return()=>{active=false;};},[]);
  useEffect(()=>{const id=new URLSearchParams(window.location.search).get("report");if(!id||!/^[a-f0-9]{32}$/.test(id))return;let active=true;api<Report>("/comparison/"+id).then(r=>{if(active)setReport(r);}).catch(e=>{if(active)setNotice(e.message);});return()=>{active=false;};},[]);
  async function refreshHistory(){setHistory((await api<{items:typeof history}>("/comparison")).items);}
  const chosen=slots.filter((x):x is Selection=>!!x);const distinct=new Set(chosen.map(x=>x.asset.id)).size===chosen.length;
  return <div className="space-y-4">
    <SectionHeader eyebrow="Measured comparative listening" title="Comparison Lab" description="Compare two to four actual recordings with versioned acoustic analysis and your own listening observations."/>
    <BlindListeningWorkspace/>
    <StatusNotice title="Measured differences are observations">A discrepancy or breath candidate is not proof of AI origin, an error in speech, naturalness, or universal similarity. No live provider calls are made in this workspace; select existing transcripts.</StatusNotice>
    <Card className="p-4 space-y-3"><div className="flex flex-wrap gap-2 items-end"><label className="text-xs">Comparison title<input value={title} maxLength={120} onChange={e=>setTitle(e.target.value)} className="block border p-2 rounded"/></label><label className="text-xs">Mode<select aria-label="Comparison mode" className="block border p-2 rounded" value={mode} onChange={e=>{setMode(e.target.value as Mode);if(e.target.value==="language_editions")setSame(false);}}>{MODES.map(([m,t])=><option key={m} value={m}>{t}</option>)}</select></label><Button variant="outline" disabled={slots.length>=4||busy} onClick={()=>setSlots(s=>[...s,null])}>Add recording</Button><Button variant="outline" disabled={slots.length<=2||busy} onClick={()=>setSlots(s=>s.slice(0,-1))}>Remove last input</Button></div><label className="flex gap-2 text-xs"><input type="checkbox" checked={same} disabled={mode==="language_editions"} onChange={e=>setSame(e.target.checked)}/> I confirm these recordings follow the same script. Align only if saved transcripts have exactly equal normalized words and actual full word timings.</label></Card>
    <div className="grid gap-3 lg:grid-cols-2">{slots.map((s,i)=><RecordingChooser key={i} index={i} selection={s} onChange={a=>{setSlots(old=>old.map((x,n)=>n===i?a:x));setReport(null);}} disabled={busy}/>)}</div>
    {!distinct&&<p className="text-xs text-[#986443]">Choose distinct recordings.</p>}
    <div className="flex gap-2 flex-wrap"><Button variant="primary" disabled={busy||!distinct||chosen.length!==slots.length||!title.trim()} onClick={async()=>{setBusy(true);setNotice("");try{const r=await api<Report>("/comparison/run",{title,mode,same_text_confirmed:same,inputs:chosen.map(t=>({asset_id:t.asset.id,profile_id:t.profile||null,transcript_id:t.transcriptId||null,transcript_version:t.transcriptVersion||null}))});setReport(r);await refreshHistory();}catch(e){setNotice(e instanceof Error?e.message:"Comparison failed.");}finally{setBusy(false);}}}>{busy?"Measuring actual recordings…":"Compare and save measured report"}</Button><label className="text-xs">Saved reports <select className="border rounded p-2 max-w-full" aria-label="Saved comparison reports" value={report?.id||""} onChange={async e=>{if(!e.target.value)return;setBusy(true);setNotice("");try{setReport(await api<Report>("/comparison/"+e.target.value));}catch(x){setNotice(x instanceof Error?x.message:"Unable to open report.");}finally{setBusy(false);}}}><option value="">Open existing comparison</option>{history.map(h=><option key={h.id} value={h.id}>{h.title} · {h.input_count} recordings</option>)}</select></label></div>
    {notice&&<p role="alert" className="text-sm text-[#986443]">{notice}</p>}
    {report&&<ReportView key={report.id} report={report} onRefresh={setReport}/>}
    <Link href="/labs/comparison/legacy" className="text-xs underline">Open legacy research comparison view</Link>
  </div>;
}
