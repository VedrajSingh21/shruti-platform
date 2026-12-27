"use client";

import {useCallback,useEffect,useRef,useState} from "react";
import Link from "next/link";
import {api} from "@/lib/api";
import {audioURL,type LibraryAsset,duration} from "@/lib/audio-library";
import {readStoryContext,withStoryContext,type StoryContext} from "@/lib/workflow-navigation";
import {LibraryPicker} from "@/components/library-picker";
import {Button,Card} from "@/components/ui/primitives";

const OPERATIONS={
  trim:{label:"Trim to selection",parameter:null},
  split:{label:"Split at start marker",parameter:null},
  join:{label:"Join second recording",parameter:null},
  gain:{label:"Adjust selected gain",parameter:{name:"Gain (dB)",min:-36,max:24,step:0.5,initial:3}},
  loudness_normalize:{label:"Normalize whole recording",parameter:{name:"Target (LUFS)",min:-30,max:-12,step:1,initial:-20}},
  fade_in:{label:"Fade in selection",parameter:null},
  fade_out:{label:"Fade out selection",parameter:null},
  insert_silence:{label:"Insert controlled silence at start marker",parameter:{name:"Silence (ms)",min:10,max:30000,step:10,initial:250}},
  shorten_silence:{label:"Shorten quiet selected region",parameter:{name:"Remaining silence (ms)",min:0,max:30000,step:10,initial:100}},
  extend_pause:{label:"Extend quiet selected region",parameter:{name:"Additional pause (ms)",min:10,max:30000,step:10,initial:250}},
  speed:{label:"Whole recording speed (pitch-preserving)",parameter:{name:"Speed multiplier",min:0.5,max:2,step:0.05,initial:1.1}},
  time_stretch:{label:"Local time stretch (pitch-preserving)",parameter:{name:"Speed multiplier of selection",min:0.5,max:2,step:0.05,initial:0.9}},
  breath_duration:{label:"Candidate breath duration",parameter:{name:"Target duration (ms)",min:10,max:10000,step:10,initial:250}},
  breath_gain:{label:"Candidate breath intensity",parameter:{name:"Gain (dB)",min:-36,max:24,step:0.5,initial:-3}},
  replace_region:{label:"Replace with generated region",parameter:null}
} as const;
type Operation=keyof typeof OPERATIONS;
type Waveform={peaks:{min:number;max:number}[];duration_ms:number};
type EditHistory={operations:{id:string;operation:string;algorithm:string;created:string;inputs:{asset:string;checksum:string}[];outputs:{asset:string;checksum:string}[];params:Record<string,unknown>}[]};
type Version={id:string;version:number;parent:string|null;display_name:string;checksum:string;created:string};
type Preview={url:string;sha:string;duration:number;parts:number;part:0|1;rms:string;peak:string;fullScale:string};
const inputClass="rounded-lg border border-[#C8BCAB] bg-white px-3 py-2 text-sm w-full";
const localRegionOps:Operation[]=["trim","gain","fade_in","fade_out","shorten_silence","extend_pause","time_stretch","breath_duration","breath_gain","replace_region"];
const listeningOps:Operation[]=["shorten_silence","extend_pause","breath_duration","breath_gain"];
const wholeOps:Operation[]=["join","speed","loudness_normalize"];
function errorText(e:unknown){return e instanceof Error?e.message:"Request failed.";}

export function AudioRefinementWorkspace({assetId,startMs,endMs}:{assetId?:string;startMs?:number;endMs?:number}={}){
  const [context,setContext]=useState<StoryContext|null>(null);
  useEffect(()=>{const frame=requestAnimationFrame(()=>setContext(readStoryContext(new URLSearchParams(window.location.search))));return()=>cancelAnimationFrame(frame);},[]);
  const [asset,setAsset]=useState<LibraryAsset|null>(null);
  const [second,setSecond]=useState<LibraryAsset|null>(null);
  const [wave,setWave]=useState<Waveform|null>(null);
  const [history,setHistory]=useState<EditHistory|null>(null);
  const [versions,setVersions]=useState<Version[]>([]);
  const [op,setOp]=useState<Operation>("trim");
  const [start,setStart]=useState(0),[end,setEnd]=useState(0),[parameter,setParameter]=useState(0);
  const [crossfade,setCrossfade]=useState(10),[rights,setRights]=useState(false),[disclose,setDisclose]=useState(false),[listened,setListened]=useState(false);
  const [preview,setPreview]=useState<Preview|null>(null),[part,setPart]=useState<0|1>(0);
  const [busy,setBusy]=useState(false),[notice,setNotice]=useState("");
  const [outputs,setOutputs]=useState<LibraryAsset[]>([]);
  const ref=useRef<HTMLAudioElement>(null),regionEnd=useRef<number|null>(null);
  const blobRef=useRef<string|null>(null);
  const clearPreview=useCallback(()=>{if(blobRef.current)URL.revokeObjectURL(blobRef.current);blobRef.current=null;setPreview(null);},[]);
  useEffect(()=>()=>{if(blobRef.current)URL.revokeObjectURL(blobRef.current);},[]);
  const load=useCallback(async(a:LibraryAsset,initial=false)=>{
    const [w,h,v]=await Promise.all([api<Waveform>("/audio/"+a.id+"/waveform"),api<EditHistory>("/audio/"+a.id+"/edit-history"),api<{versions:Version[]}>("/audio/"+a.id+"/versions")]);
    setAsset(a);setWave(w);setHistory(h);setVersions(v.versions);
    setStart(initial&&typeof startMs==="number"?Math.max(0,Math.min(a.duration_ms,startMs)):0);
    setEnd(initial&&typeof endMs==="number"?Math.max(0,Math.min(a.duration_ms,endMs)):a.duration_ms);
    setSecond(null);setRights(false);setDisclose(false);setListened(false);setOutputs([]);clearPreview();setNotice("");
  },[clearPreview,startMs,endMs]);
  useEffect(()=>{
    const id=assetId||new URLSearchParams(window.location.search).get("asset");
    if(!id||!/^[a-f0-9]{32}$/.test(id))return;
    let active=true;
    api<LibraryAsset>("/audio/"+id).then(a=>{if(active)return load(a,true);}).catch(e=>{if(active)setNotice(errorText(e));});
    return()=>{active=false;};
  },[assetId,load]);
  const spec=OPERATIONS[op];
  const whole=wholeOps.includes(op),needsSecond=op==="join"||op==="replace_region";
  const validRegion=whole||op==="split"||op==="insert_silence"||end>start;
  const canEdit=Boolean(asset&&rights&&disclose&&validRegion&&(!needsSecond||second)&&(!listeningOps.includes(op)||listened));
  const invalidate=()=>{clearPreview();setOutputs([]);setListened(false);};
  function chooseOperation(next:Operation){
    setOp(next);setParameter(OPERATIONS[next].parameter?.initial||0);setPart(0);invalidate();
    if(wholeOps.includes(next)&&asset){setStart(0);setEnd(asset.duration_ms);}
  }
  function payload(){
    if(!asset)throw Error("Select a recording.");
    return {asset_id:asset.id,operation:op,start_ms:whole?0:start,end_ms:whole?null:localRegionOps.includes(op)?end:null,
      parameter:spec.parameter?parameter:null,crossfade_ms:crossfade,secondary_asset_id:needsSecond?second?.id:null,
      listened_to_region:listened,confirm_rights:rights,disclose_edit:disclose,preview_part:part};
  }
  async function run(fn:()=>Promise<void>){
    if(busy)return;setBusy(true);setNotice("");
    try{await fn();}catch(e){setNotice(errorText(e));}finally{setBusy(false);}
  }
  async function makePreview(){
    const r=await fetch("/api/v1/audio/edit/preview",{method:"POST",headers:{"Content-Type":"application/json","X-Shruti-Request":"1"},credentials:"same-origin",body:JSON.stringify(payload())});
    if(!r.ok){const error=await r.json();throw Error(typeof error.detail==="string"?error.detail:"Invalid edit settings.");}
    const sha=r.headers.get("X-Shruti-Preview-Checksum"),dur=Number(r.headers.get("X-Shruti-Preview-Duration-Ms"));
    if(!sha||!dur)throw Error("Server did not return a measured audio preview.");
    clearPreview();const url=URL.createObjectURL(await r.blob());blobRef.current=url;
    setPreview({url,sha,duration:dur,parts:Number(r.headers.get("X-Shruti-Preview-Parts"))||1,part,rms:r.headers.get("X-Shruti-Preview-Rms-Dbfs")||"Unavailable",peak:r.headers.get("X-Shruti-Preview-Peak-Dbfs")||"Unavailable",fullScale:r.headers.get("X-Shruti-Preview-Full-Scale-Samples")||"Unavailable"});
  }
  async function save(){
    if(!preview)throw Error("Preview the actual edit first.");
    const result=await api<{outputs:LibraryAsset[]}>("/audio/edit",{...payload(),preview_checksum:preview.sha});
    setOutputs(result.outputs);setNotice("Saved as new edited recording version(s). Original bytes are unchanged.");
    if(asset){setHistory(await api<EditHistory>("/audio/"+asset.id+"/edit-history"));setVersions((await api<{versions:Version[]}>("/audio/"+asset.id+"/versions")).versions);}
  }
  async function restore(id:string){
    if(!asset||!rights||!disclose)return;
    if(!window.confirm("Create a new edited version containing the selected historical bytes? Current and older recordings remain unchanged."))return;
    const r=await api<{outputs:LibraryAsset[]}>("/audio/"+asset.id+"/restore",{version_id:id,confirm_rights:true,disclose_edit:true});
    clearPreview();setOutputs(r.outputs);setHistory(await api<EditHistory>("/audio/"+asset.id+"/edit-history"));setVersions((await api<{versions:Version[]}>("/audio/"+asset.id+"/versions")).versions);
    setNotice("Exact historical bytes restored as a new version.");
  }
  function playRegion(){
    const audio=ref.current;if(!audio||!asset||end<=start)return;
    audio.currentTime=start/1000;regionEnd.current=end/1000;void audio.play().catch(e=>setNotice(errorText(e)));
  }
  const peaks=wave?.peaks||[];
  return <div className="space-y-5">
    <Card className="p-5"><h2 className="font-semibold text-lg">Choose an actual recording</h2>
      <p className="text-xs mt-1">All edits are processed server-side into new private files. Edited interview material must be disclosed; never represent a derivative as an original source.</p>
      <div className="mt-4"><LibraryPicker label="Recording to refine" onSelect={a=>run(()=>load(a))} disabled={busy}/></div>
    </Card>
    {asset&&<>
      <Card className="p-5 space-y-3"><h2 className="font-semibold">{asset.display_name} · version {asset.version}</h2>
        <p className="text-xs">Original {duration(asset.duration_ms)} · {asset.sample_rate} Hz · {asset.channels} channel(s) · checksum {asset.checksum.slice(0,12)}…</p>
        <audio className="w-full" controls src={audioURL(asset.id)+"?original=true"} ref={ref} aria-label="Original recording before editing" onTimeUpdate={()=>{const a=ref.current;if(a&&regionEnd.current!==null&&a.currentTime>=regionEnd.current){a.pause();regionEnd.current=null;}}} onEnded={()=>{regionEnd.current=null;}}/>
        {peaks.length>0&&<svg role="img" aria-label="Measured waveform and selected region" viewBox="0 0 600 105" className="w-full bg-[#F5F0E7] rounded-lg cursor-crosshair" onClick={e=>{const r=e.currentTarget.getBoundingClientRect();setStart(Math.min(end-1,Math.max(0,Math.round((e.clientX-r.left)/r.width*asset.duration_ms))));invalidate();}}>
          <rect x={start/asset.duration_ms*600} y="0" width={Math.max(0,(end-start)/asset.duration_ms*600)} height="105" fill="#E4B343" opacity=".28"/>
          {peaks.map((p,i)=><line key={i} x1={i*600/peaks.length} x2={i*600/peaks.length} y1={52.5-p.max*49} y2={52.5-p.min*49} stroke="#75492F" strokeWidth="1.2"/>)}
        </svg>}
        <div className="grid sm:grid-cols-2 gap-3">
          <label className="text-xs">Selection start (ms)<input className={inputClass} type="number" min="0" max={asset.duration_ms} value={start} disabled={whole||busy} onChange={e=>{setStart(Math.max(0,Math.min(asset.duration_ms,Math.round(Number(e.target.value)))));invalidate();}}/></label>
          <label className="text-xs">Selection end (ms)<input className={inputClass} type="number" min="1" max={asset.duration_ms} value={end} disabled={whole||busy} onChange={e=>{setEnd(Math.max(1,Math.min(asset.duration_ms,Math.round(Number(e.target.value)))));invalidate();}}/></label>
        </div>
        <div className="flex gap-2 flex-wrap"><Button variant="outline" size="sm" disabled={end<=start} onClick={playRegion}>Play selected region</Button><Button variant="outline" size="sm" onClick={()=>{setStart(0);setEnd(asset.duration_ms);invalidate();}}>Select whole recording</Button></div>
      </Card>
      <Card className="p-5 space-y-4"><h2 className="font-semibold">Non-destructive edit</h2>
        <label className="text-xs">Operation<select className={inputClass} value={op} disabled={busy} onChange={e=>chooseOperation(e.target.value as Operation)}>{Object.entries(OPERATIONS).map(([k,v])=><option key={k} value={k}>{v.label}</option>)}</select></label>
        {spec.parameter&&<label className="text-xs">{spec.parameter.name}<input className={inputClass} type="number" min={spec.parameter.min} max={spec.parameter.max} step={spec.parameter.step} value={parameter} disabled={busy} onChange={e=>{setParameter(Number(e.target.value));invalidate();}}/></label>}
        {needsSecond&&<><LibraryPicker label="Second recording" queryParam="secondary" disabled={busy} onSelect={a=>{setSecond(a);invalidate();}}/>{second&&<p className="text-xs">{second.display_name} · {duration(second.duration_ms)}{op==="replace_region"&&second.source_type!=="provider_generated"?" — select a provider-generated segment instead.":""}</p>}</>}
        <label className="text-xs">Boundary crossfade (ms)<input className={inputClass} type="number" min={0} max={1000} value={crossfade} disabled={busy} onChange={e=>{setCrossfade(Math.max(0,Math.min(1000,Math.round(Number(e.target.value)))));invalidate();}}/></label>
        <p className="text-xs">Candidate breath duration means elapsed time, not physiology. Gain controls intensity separately. Time-stretching preserves pitch approximately and may introduce artifacts; measured output duration is shown after processing.</p>
        {listeningOps.includes(op)&&<label className="flex gap-2 text-xs"><input type="checkbox" checked={listened} onChange={e=>{setListened(e.target.checked);clearPreview();}}/>I listened to this exact selected region; it is appropriate to edit.</label>}
        <label className="flex gap-2 text-xs"><input type="checkbox" checked={rights} onChange={e=>{setRights(e.target.checked);clearPreview();}}/>I have rights to edit the selected recording(s) and store results privately.</label>
        <label className="flex gap-2 text-xs"><input type="checkbox" checked={disclose} onChange={e=>{setDisclose(e.target.checked);clearPreview();}}/>Keep this result labeled as edited material rather than original journalistic evidence.</label>
        {op==="split"&&<label className="text-xs">Preview part<select className={inputClass} value={part} onChange={e=>{setPart(Number(e.target.value) as 0|1);clearPreview();}}><option value={0}>First split</option><option value={1}>Second split</option></select></label>}
        <div className="flex flex-wrap gap-2"><Button variant="outline" disabled={!canEdit||busy} onClick={()=>void run(makePreview)}>Preview actual processed audio</Button><Button variant="primary" disabled={!preview||!canEdit||busy} onClick={()=>void run(save)}>Save new version{op==="split"?"s":""}</Button></div>
        {preview&&<div className="space-y-2"><p className="text-xs">Unsaved actual preview · {preview.duration} ms · {preview.sha.slice(0,12)}…{preview.parts>1?" · split part "+(preview.part+1):""}</p><p className="text-xs">Actual PCM RMS: {preview.rms==="None"?"Silent":preview.rms+" dBFS"} · Peak: {preview.peak==="None"?"Silent":preview.peak+" dBFS"} · Full-scale samples: {preview.fullScale}</p><audio controls className="w-full" aria-label="Processed preview" src={preview.url}/><a className="underline text-xs" href={preview.url} download="shruti-edited-preview.wav">Download unsaved preview</a></div>}
      </Card>
      {outputs.length>0&&<Card className="p-5 space-y-3"><h2 className="font-semibold">Saved edited recordings</h2>{outputs.map(a=><div key={a.id} className="space-y-2 border rounded-lg p-3"><p className="text-xs font-semibold">{a.display_name} · v{a.version} · {a.duration_ms} ms</p><audio controls className="w-full" src={audioURL(a.id)+"?original=true"} aria-label="Saved edited recording"/><div className="flex flex-wrap gap-3 text-xs underline"><a href={audioURL(a.id,"download")}>Download processed file</a><Link href={withStoryContext("/labs/anatomy?asset="+a.id,context)}>Reanalyze in Anatomy</Link><Link href={withStoryContext("/labs/comparison?asset="+asset.id+"&assetB="+a.id,context)}>Compare before and after</Link><Link href={withStoryContext("/transcription?asset="+a.id,context)}>Transcribe edited audio</Link><Link href={withStoryContext("/verification?asset="+a.id,context)}>Verify speech</Link><button onClick={()=>void run(()=>load(a))}>Continue editing this version</button></div></div>)}</Card>}
      <Card className="p-5 space-y-3"><h2 className="font-semibold">Version history · undo/redo</h2><p className="text-xs">Restore any earlier or later retained version as a new derivative. No file or operation is overwritten.</p>
        {versions.map(v=><div className="flex flex-wrap justify-between items-center gap-2 text-xs border-b py-2" key={v.id}><span>v{v.version} · {v.display_name}</span><div className="flex gap-2"><a className="underline" href={audioURL(v.id,"download")}>Download</a><Button variant="outline" size="sm" disabled={busy||v.id===asset.id||!rights||!disclose} onClick={()=>void run(()=>restore(v.id))}>Restore version</Button></div></div>)}
        <h3 className="font-semibold text-sm">Audit operations</h3>{history?.operations.map(o=><div key={o.id} className="text-xs border rounded-lg p-2"><p>{o.operation.replaceAll("_"," ")} · {o.created}</p><p>{o.inputs.length} pinned input(s) → {o.outputs.length} recorded outputs · {o.algorithm}</p></div>)}
        <a className="underline text-xs" href={"/api/v1/audio/"+asset.id+"/edit-history/export"}>Export exact edit history</a>
      </Card>
    </>}
    {notice&&<p className="text-sm text-[#75492F]" role="status">{notice}</p>}
  </div>;
}
