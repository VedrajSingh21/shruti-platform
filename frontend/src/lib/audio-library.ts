"use client";
import { api } from "./api";
import { useEffect, useState } from "react";
export type LibraryAsset = {
  id:string;workspace_id:string;filename:string;display_name:string;description:string;source_type:string;
  declared_source:"uploaded"|"human_reference"|"ai_generated";mime:string;codec:string;duration_ms:number;
  sample_rate:number;channels:number;bitrate:number|null;size:number;checksum:string;analysis_checksum:string;
  tags:string[];collection:string|null;version:number;parent:string|null;created:string;updated:string;
  links?:{kind:string;target:string}[];versions?:{id:string;version:number;display_name:string;checksum:string}[];
};
export type SharedWorkspace={id:string;name:string};
export type Collection={id:string;name:string;workspace:string};
export const audioURL=(id:string,action:"stream"|"download"="stream")=>"/api/v1/audio/"+id+"/"+action;
export async function defaultAudioWorkspace():Promise<string>{
  const get=()=>api<{items:SharedWorkspace[]}>("/workspaces?limit=100");
  const current=(await get()).items.find(w=>w.name==="Audio Library");
  if(current)return current.id;
  try{return (await api<SharedWorkspace>("/workspaces",{name:"Audio Library"})).id;}
  catch(e){const existing=(await get()).items.find(w=>w.name==="Audio Library");if(existing)return existing.id;throw e;}
}
export async function uploadAudio(files:File[],workspace:string,source:LibraryAsset["declared_source"],recorded=false){
  const form=new FormData();form.append("workspace_id",workspace);form.append("rights_confirmed","true");
  form.append("declared_source",source);if(recorded)form.append("file",files[0]);else{files.forEach(f=>form.append("files",f));}
  return api<{items:LibraryAsset[];errors:{filename:string;detail:string}[]}>("/audio/"+(recorded?"recordings":"upload"),form);
}
export const inspectLibrary=(id:string,language="und",transcript="",dataset_id:string|null=null)=>api<import("./types").AcousticAnalysisResult>("/audio/"+id+"/inspect",{language,transcript,dataset_id});
export function useLibrary(query="",workspace="",source="",collection="",tag="",page=0){
  const [items,setItems]=useState<LibraryAsset[]>([]),[error,setError]=useState(""),[revision,setRevision]=useState(0),[total,setTotal]=useState(0);
  useEffect(()=>{const c=new AbortController();const params=new URLSearchParams({limit:"100",offset:String(page*100),q:query});if(workspace)params.set("workspace_id",workspace);if(source)params.set("source_type",source);if(collection)params.set("collection",collection);if(tag)params.set("tag",tag);
    api<{items:LibraryAsset[];total:number}>("/audio?"+params,undefined,c.signal).then(d=>{setItems(d.items);setTotal(d.total);setError("");}).catch(e=>{if(!c.signal.aborted){setItems([]);setTotal(0);setError(e.message);}});
    return()=>c.abort();
  },[query,workspace,source,collection,tag,page,revision]);
  return {items,error,total,refresh:()=>setRevision(n=>n+1)};
}
export async function deleteLibrary(id:string){
  const r=await fetch("/api/v1/audio/"+id+"?confirm=true",{method:"DELETE",headers:{"X-Shruti-Request":"1"},credentials:"same-origin"});
  const result=await r.json();if(!r.ok)throw Error(result.detail||"Unable to delete.");return result;
}
export const readableSize=(bytes:number)=>bytes>=1024*1024?(bytes/(1024*1024)).toFixed(1)+" MiB":Math.ceil(bytes/1024)+" KiB";
export const duration=(ms:number)=>Math.floor(ms/60000)+":"+String(Math.floor(ms/1000)%60).padStart(2,"0");

// Empty UI state only. No waveform, metric or recording is represented as evidence.
export const EMPTY_ACOUSTIC:import("./types").AcousticAnalysisResult={
  id:"",title:"No recording selected",sourceType:"uploaded",modelOrSpeaker:"",language:"und",durationMs:0,sampleRateHz:0,channels:0,checksumSha256:"",
  metrics:{pitchMeanHz:null,pitchRangeHz:[null,null],pitchStdHz:null,speakingRateSps:null,speechToSilenceRatio:null,pauseCount:0,meanPauseMs:null,candidateBreathCount:0,meanBreathMs:null,breathIntensityStdDb:null,rmsDb:null,clippingEvents:0,snrEstimateDb:null},
  waveformPeaks:[],pitchContourHz:[],energyContourDb:[],regions:[],transcript:""
};
