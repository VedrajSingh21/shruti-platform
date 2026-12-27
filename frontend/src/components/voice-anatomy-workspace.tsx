"use client";
import Link from "next/link";
import { useCallback,useEffect,useRef,useState } from "react";
import { api } from "@/lib/api";
import { audioURL,defaultAudioWorkspace,uploadAudio,type LibraryAsset } from "@/lib/audio-library";
import { LibraryPicker } from "@/components/library-picker";

type Event={id:string;kind:string;start_ms:number;end_ms:number;duration_ms:number;rms_dbfs:number|null;spectral_centroid_hz:number|null};
type Pitch={time_ms:number;hz:number|null;periodicity:number|null};
type Energy={time_ms:number;rms_dbfs:number|null};
type Spectrogram={time_ms:number[];frequency_hz:number[];db:number[][];units:string;floor_db:number};
type Annotation={id:string;start_ms:number;end_ms:number;event_id:string|null;kind:string;note:string};
type Analysis={id:string;asset_id:string;asset_checksum:string;algorithm_version:string;payload_checksum:string;summary:Record<string,unknown>&{duration_ms:number};metadata:Record<string,unknown>;waveform:number[][];pitch:Pitch[];energy:Energy[];events:Event[];spectrogram:Spectrogram;mel_spectrogram:Spectrogram;annotations:Annotation[]};
type Stored={id:string;asset_id:string;status:string;created:string};
type Transcript={id:string;asset_id:string;current_version:number;revision?:{title:string};title?:string};
const button="px-3 py-2 border border-[#c9b9a8] rounded-lg text-sm bg-white hover:bg-[#f6eee3] disabled:opacity-50";
const field="rounded-lg border border-[#c9b9a8] bg-white p-2 text-sm min-w-0 max-w-full";
const panel="rounded-xl border border-[#d7cbbb] bg-[#fffdf9] p-4 md:p-6 space-y-3";
const label=(kind:string)=>({"detected_speech":"Voiced periodic candidate (not speech proof)","uncertain_non_speech":"Uncertain non-speech or unvoiced speech","candidate_breath":"Experimental breath candidate","silence":"Silence"}[kind]||kind);
const metricLabels:Record<string,string>={duration_ms:"Duration (ms)",integrated_lufs:"Integrated loudness (LUFS)",loudness_range_lu:"Loudness range (LU)",true_peak_dbtp:"True peak (dBTP)",peak_dbfs:"Sample peak (dBFS)",rms_dbfs:"RMS energy (dBFS)",clipping_sample_count:"Near-full-scale samples",clipping_fraction:"Near-full-scale sample fraction",pitch_median_hz:"Median voiced pitch (Hz)",pitch_p10_hz:"Pitch P10 (Hz)",pitch_p90_hz:"Pitch P90 (Hz)",pause_count:"Pauses ≥120 ms",pause_duration_ms:"Total paused ms",breath_candidate_count:"Candidate breaths",speaking_rate_wpm:"Transcript tokens/min (whole duration)",spectral_centroid_hz:"Spectral centroid (Hz)"};
function Plot({data,start,end,mode,zoomWave}:{data:Analysis;start:number;end:number;mode:"waveform"|"pitch"|"energy";zoomWave?:number[][]}){
 const span=Math.max(1,end-start),x=(t:number)=>(t-start)/span*900;
 const filtered=(t:number)=>t>=start&&t<=end;
 const pitch=data.pitch.filter(p=>filtered(p.time_ms));
 return <svg role="img" aria-label={"Measured "+mode} viewBox="0 0 900 180" className="w-full h-48 bg-[#f5eee4] rounded-lg border border-[#d6cabb]" preserveAspectRatio="none">
 {mode==="waveform"&&(zoomWave||data.waveform).filter(w=>filtered(w[0])).map((w,i)=><line key={i} x1={x(w[0])} x2={x(w[0])} y1={90-w[1]*82} y2={90-w[2]*82} stroke="#75492f" strokeWidth="1.2"/>)}
 {mode==="pitch"&&pitch.map((p,i)=>p.hz===null?null:<circle key={i} cx={x(p.time_ms)} cy={168-(p.hz-60)/440*152} r="1.8" fill="#986443"/>)}
 {mode==="energy"&&data.energy.filter(e=>filtered(e.time_ms)&&e.rms_dbfs!==null).map((e,i)=><circle key={i} cx={x(e.time_ms)} cy={168+(Math.max(-100,e.rms_dbfs!)+100)*-1.5} r="1.5" fill="#75492f"/>)}
 <line x1="0" x2="900" y1="90" y2="90" stroke="#b9a894" strokeDasharray="4 4" opacity=".4"/>
 </svg>;
}
function Heat({data,start,end}:{data:Spectrogram;start:number;end:number}){
 const canvas=useRef<HTMLCanvasElement>(null);
 useEffect(()=>{const el=canvas.current;if(!el)return; const c=el.getContext("2d");if(!c)return;const indices=data.time_ms.map((t,i)=>({t,i})).filter(x=>x.t>=start&&x.t<=end);const n=data.frequency_hz.length;el.width=Math.max(1,indices.length);el.height=Math.max(1,n); const image=c.createImageData(el.width,el.height);for(let x=0;x<indices.length;x++)for(let y=0;y<n;y++){const v=data.db[indices[x].i][n-y-1];const k=Math.max(0,Math.min(1,(v+100)/100)),i=(y*el.width+x)*4;image.data[i]=Math.round(34+205*k);image.data[i+1]=Math.round(32+130*k);image.data[i+2]=Math.round(29+32*k);image.data[i+3]=255;}c.putImageData(image,0,0)},[data,start,end]);
 return <div className="space-y-1"><canvas ref={canvas} role="img" aria-label="Measured spectral heatmap" className="w-full h-48 bg-[#201f1b] rounded-lg [image-rendering:pixelated]"/><p className="text-xs text-[#756656]">{data.frequency_hz[0]}–{data.frequency_hz.at(-1)} Hz • {data.units} • display floor -100 dB</p></div>;
}
export function VoiceAnatomyWorkspace(){
 const [zoomWave,setZoomWave]=useState<{key:string;points:number[][]}|null>(null);
 const [asset,setAsset]=useState<LibraryAsset|null>(null),[data,setData]=useState<Analysis|null>(null),[history,setHistory]=useState<Stored[]>([]),[transcripts,setTranscripts]=useState<Transcript[]>([]),[transcript,setTranscript]=useState(""),[version,setVersion]=useState(""),[busy,setBusy]=useState(false),[error,setError]=useState(""),[notice,setNotice]=useState(""),[rights,setRights]=useState(false),[file,setFile]=useState<File|null>(null),[start,setStart]=useState(0),[end,setEnd]=useState(0),[zoomStart,setZoomStart]=useState(0),[zoomEnd,setZoomEnd]=useState(0),[plot,setPlot]=useState<"waveform"|"pitch"|"energy"|"spectrogram"|"mel">("waveform"),[selected,setSelected]=useState<Event|null>(null),[note,setNote]=useState(""),[listened,setListened]=useState(false),[title,setTitle]=useState("Voice Anatomy experiment");
 const audio=useRef<HTMLAudioElement>(null), stopAt=useRef<number|null>(null);
 const loadHistory=useCallback(()=>api<{items:Stored[]}>("/anatomy/analyses").then(d=>setHistory(d.items)),[]);
 useEffect(()=>{loadHistory().catch(()=>{});api<{items:Transcript[]}>("/transcripts").then(r=>setTranscripts(r.items)).catch(()=>{});},[loadHistory]);
 const zoomKey=data?.id+":"+zoomStart+":"+zoomEnd;
 useEffect(()=>{if(!data||plot!=="waveform"||(zoomStart===0&&zoomEnd>=data.summary.duration_ms))return;const c=new AbortController();const timer=setTimeout(()=>{api<{waveform:number[][]}>("/anatomy/analyses/"+data.id+"/waveform?start_ms="+zoomStart+"&end_ms="+zoomEnd,undefined,c.signal).then(r=>setZoomWave({key:zoomKey,points:r.waveform})).catch(()=>{});},300);return()=>{clearTimeout(timer);c.abort()};},[data,plot,zoomStart,zoomEnd,zoomKey]);
 const run=async(fn:()=>Promise<void>)=>{setBusy(true);setError("");setNotice("");try{await fn()}catch(e){setError(e instanceof Error?e.message:"Failed")}finally{setBusy(false)}};
 function show(d:Analysis){setData(d);setStart(0);setEnd(Math.floor(d.summary.duration_ms));setZoomStart(0);setZoomEnd(Math.ceil(d.summary.duration_ms));setListened(false);setSelected(null);}
 function choose(a:LibraryAsset){setAsset(a);setData(null);setTranscript("");setVersion("");setListened(false);setSelected(null);}
 async function openHistory(id:string){const d=await api<Analysis>("/anatomy/analyses/"+id);const a=await api<LibraryAsset>("/audio/"+d.asset_id);choose(a);show(d);}
 async function measure(){if(!asset)return;let body:Record<string,unknown>={asset_id:asset.id};if(transcript){body={...body,transcript_id:transcript,transcript_version:Number(version)}};show(await api<Analysis>("/anatomy/analyze",body));await loadHistory();}
 async function play(){if(!audio.current)return;stopAt.current=end;audio.current.currentTime=start/1000;await audio.current.play()}
 function select(e:Event){setListened(false);setSelected(e);setStart(e.start_ms);setEnd(Math.floor(e.end_ms))}
 async function annotate(kind:string){if(!data)return;const body={start_ms:start,end_ms:end,kind,note:note.trim(),event_id:kind==="note"?null:selected?.id,listened_confirmed:kind==="note"?false:listened};await api("/anatomy/analyses/"+data.id+"/annotations",body);setData(await api<Analysis>("/anatomy/analyses/"+data.id));setNote("");setListened(false);setNotice("Saved human annotation separately from DSP evidence.")}
 const valid=data&&start>=0&&end>start&&end<=data.summary.duration_ms,selectedBreath=selected&&selected.kind==="candidate_breath"&&selected.start_ms===start&&Math.floor(selected.end_ms)===end;
 const candidates=transcripts.filter(t=>t.asset_id===asset?.id);
 return <div className="space-y-5">
  <section className={panel}><h2 className="text-xl font-semibold">Choose a real recording</h2><p className="text-sm">Measure actual private recordings without altering the original. Features use a canonical mono analysis copy and original-channel loudness. No provider credits are needed.</p>
  <LibraryPicker label="Choose recording to inspect" onSelect={choose} disabled={busy}/>
  <div className="flex flex-wrap gap-2 items-center"><input type="file" accept="audio/*,video/*" aria-label="Upload recording" onChange={e=>setFile(e.target.files?.[0]||null)} disabled={busy}/><label className="text-xs"><input type="checkbox" checked={rights} onChange={e=>setRights(e.target.checked)}/> I have permission to store and inspect this recording.</label><button className={button} disabled={!rights||!file||busy} onClick={()=>void run(async()=>{const wid=await defaultAudioWorkspace();const r=await uploadAudio([file!],wid,"uploaded");if(!r.items.length)throw Error(r.errors[0]?.detail||"Upload failed");choose(r.items[0]);})}>Upload to library</button></div>
  {asset&&<><p className="text-sm font-medium">Selected: {asset.display_name} • v{asset.version}</p><label className="text-sm">Optional actual transcript for speaking rate <select className={field} value={transcript} onChange={e=>{setTranscript(e.target.value);setVersion(String(candidates.find(c=>c.id===e.target.value)?.current_version||""))}}><option value="">No transcript: rate unavailable</option>{candidates.map(t=><option key={t.id} value={t.id}>{t.title||t.revision?.title||t.id}</option>)}</select></label>{transcript&&<label className="text-sm">Exact transcript version <input className={field} type="number" min="1" value={version} onChange={e=>setVersion(e.target.value)}/></label>}<button className={button} disabled={busy||!!transcript&&!Number(version)} onClick={()=>void run(measure)}>{busy?"Measuring…":"Analyze recording"}</button></>}
  <label className="block text-sm">Saved measurement history <select className={field} value="" disabled={busy} onChange={e=>{if(e.target.value)void run(()=>openHistory(e.target.value))}}><option value="">Open persisted analysis</option>{history.filter(h=>h.status==="completed").map(h=><option key={h.id} value={h.id}>{h.created} • {h.asset_id.slice(0,8)}</option>)}</select></label>
  {error&&<p role="alert" className="text-sm text-red-700">{error}</p>}{notice&&<p role="status" className="text-sm">{notice}</p>}</section>
  {data&&asset&&<>
   <section className={panel}><h2 className="text-xl font-semibold">Measured acoustic characteristics</h2><p className="text-xs break-all">Algorithm {data.algorithm_version} • recording SHA-256 {data.asset_checksum}</p>
   <div className="grid grid-cols-2 lg:grid-cols-4 gap-2">{Object.entries(metricLabels).map(([key,title])=><div className="border border-[#d7cbbb] p-3 rounded-md min-w-0" key={key}><span className="text-xs text-[#6d6053]">{title}</span><div className="font-semibold break-words">{data.summary[key]===null||data.summary[key]===undefined?"Unavailable":String(data.summary[key])}</div></div>)}</div>
   <p className="text-xs">{String(data.summary.loudness_standard)} • sample metrics: {String(data.summary.sample_metrics_scope)}. Near-full-scale samples indicate possible clipping, not proof. Pitch is withheld when periodicity is inadequate.</p>
   <p className="text-xs">Original: {String(data.metadata.sample_rate)} Hz, {String(data.metadata.channels)} channel(s), {String(data.metadata.mime)}. Frequency, waveform and pitch use 16 kHz mono derived analysis. Speech/breath candidates are exploratory, never evidence of AI generation.</p>
   </section>
   <section className={panel}><h2 className="text-xl font-semibold">Timeline and selected region</h2>
   <div className="flex flex-wrap gap-2">{(["waveform","pitch","energy","spectrogram","mel"] as const).map(p=><button key={p} className={button+" "+(plot===p?"!bg-[#e7d3b6]":"")} onClick={()=>setPlot(p)}>{p==="mel"?"Mel spectrogram":p}</button>)}</div>
   {plot==="spectrogram"||plot==="mel"?<Heat data={plot==="mel"?data.mel_spectrogram:data.spectrogram} start={zoomStart} end={zoomEnd}/>:<Plot data={data} start={zoomStart} end={zoomEnd} mode={plot} zoomWave={zoomWave?.key===zoomKey?zoomWave.points:undefined}/>}
   <p className="text-xs">Visible interval {zoomStart}–{zoomEnd} ms • pitch 60–500 Hz, RMS −100–0 dBFS display</p>
   <div className="flex flex-wrap gap-2 items-center"><label>Zoom from <input type="number" min="0" step="1" max={zoomEnd-1} value={zoomStart} onChange={e=>setZoomStart(Math.max(0,Math.min(zoomEnd-1,Number(e.target.value))))} className={field+" w-24"}/></label><label>to <input type="number" min={zoomStart+1} max={Math.ceil(data.summary.duration_ms)} value={zoomEnd} onChange={e=>setZoomEnd(Math.max(zoomStart+1,Math.min(Math.ceil(data.summary.duration_ms),Number(e.target.value))))} className={field+" w-24"}/></label><button className={button} disabled={!valid} onClick={()=>{setZoomStart(start);setZoomEnd(end)}}>Zoom to selection</button><button className={button} onClick={()=>{setZoomStart(0);setZoomEnd(Math.ceil(data.summary.duration_ms))}}>Reset zoom</button></div>
   <audio ref={audio} controls preload="metadata" src={audioURL(asset.id)} className="w-full" aria-label="Actual analysis recording" onTimeUpdate={()=>{if(audio.current&&stopAt.current!==null&&audio.current.currentTime*1000>=stopAt.current){audio.current.pause();stopAt.current=null;}}} onEnded={()=>stopAt.current=null}/>
   <div className="flex flex-wrap items-center gap-2"><label>Start (ms) <input type="number" min="0" value={start} onChange={e=>{setStart(Number(e.target.value));setSelected(null)}} className={field+" w-24"}/></label><label>End (ms) <input type="number" min="1" value={end} onChange={e=>{setEnd(Number(e.target.value));setSelected(null)}} className={field+" w-24"}/></label><button className={button} disabled={!valid} onClick={()=>void run(play)}>Play selected region</button>{valid&&<><a className={button} href={"/api/v1/anatomy/analyses/"+data.id+"/region?start_ms="+start+"&end_ms="+end}>Export region (analysis WAV)</a><Link className={button} href={"/refinement?asset="+asset.id+"&start="+start+"&end="+end}>Send to refinement</Link><Link href={"/labs/comparison?asset="+asset.id} className={button}>Compare recording</Link></>}</div>
   <p className="text-xs">Region export is derived 16 kHz mono WAV (max 120 seconds). Original bytes stay in Audio Library.</p>
   </section>
   <section className={panel}><h2 className="text-xl font-semibold">Measured events and human annotations</h2><p className="text-xs">Human decisions are stored separately. Listen to a candidate before confirming or rejecting it. These labels are not proof of physiological breathing or generated audio.</p>
   <div className="max-h-80 overflow-y-auto space-y-2">{data.events.map(e=><button className={button+" w-full text-left "+(selected?.id===e.id?"!bg-[#e7d3b6]":"")} key={e.id} onClick={()=>select(e)}>{label(e.kind)} • {e.start_ms}–{e.end_ms} ms • {e.rms_dbfs??"—"} dBFS • centroid {e.spectral_centroid_hz??"—"} Hz</button>)}{!data.events.length&&<p>No measurable temporal regions.</p>}</div>
   <textarea className={field+" w-full"} placeholder="Human observation for exact selected region" value={note} onChange={e=>setNote(e.target.value)} maxLength={1200}/>
   {selectedBreath&&<label className="text-sm"><input type="checkbox" checked={listened} onChange={e=>setListened(e.target.checked)}/> I listened to this exact candidate before my human decision.</label>}
   <div className="flex flex-wrap gap-2"><button className={button} disabled={busy||!valid||!note.trim()} onClick={()=>void run(()=>annotate("note"))}>Save annotation</button><button className={button} disabled={busy||!selectedBreath||!listened||!note.trim()} onClick={()=>void run(()=>annotate("breath_confirmed"))}>Confirm breath (human)</button><button className={button} disabled={busy||!selectedBreath||!listened||!note.trim()} onClick={()=>void run(()=>annotate("breath_rejected"))}>Reject breath (human)</button></div>
   {data.annotations.map(a=><p key={a.id} className="text-xs border-t border-[#d6cabb] pt-2">{a.kind} • {a.start_ms}–{a.end_ms} ms • {a.note}</p>)}
   <div className="flex flex-wrap gap-2"><input className={field} value={title} onChange={e=>setTitle(e.target.value)} aria-label="Experiment title" maxLength={100}/><button className={button} disabled={!title.trim()||busy} onClick={()=>void run(async()=>{const e=await api<{id:string}>("/anatomy/analyses/"+data.id+"/experiment",{title});setNotice("Saved private measurement experiment "+e.id)})}>Save analysis as experiment</button></div>
   {notice&&<p className="text-sm">{notice}</p>}{error&&<p role="alert" className="text-sm text-red-700">{error}</p>}</section>
  </>}
 </div>;
}
