"use client";
import { useEffect, useState } from "react";
import type { AcousticAnalysisResult, BenchmarkCase, BenchmarkSuite, DatasetItem, ExperimentRecord, ModelCard, VoiceProfile } from "./types";

export type Sample = Pick<AcousticAnalysisResult,"id"|"title"|"sourceType"|"language"|"durationMs"|"checksumSha256">;
export type Workspace = {
  datasets:DatasetItem[]; profiles:VoiceProfile[]; experiments:ExperimentRecord[];
  samples:Sample[]; benchmarks:BenchmarkSuite[]; models:ModelCard[]; cases:BenchmarkCase[];
};
export const EMPTY_WORKSPACE:Workspace={datasets:[],profiles:[],experiments:[],samples:[],benchmarks:[],models:[],cases:[]};

export async function api<T>(path:string, body?:unknown, signal?:AbortSignal, method:"POST"|"PATCH"="POST"):Promise<T>{
  const headers = new Headers();
  const options:RequestInit={cache:"no-store",credentials:"same-origin",signal};
  if(body!==undefined){
    options.method=method;
    headers.set("X-Shruti-Request","1");
    if(body instanceof FormData) options.body=body;
    else {headers.set("Content-Type","application/json");options.body=JSON.stringify(body);}
  }
  options.headers=headers;
  const r=await fetch("/api/v1"+path,options);
  let result:unknown;
  try{result=await r.json();}catch{throw Error(`Server returned a non-JSON response (HTTP ${r.status}). Check the Shruti backend connection.`);}
  if(!r.ok){
    const detail=result&&typeof result==="object"&&"detail" in result?result.detail:undefined;
    const errors=Array.isArray(detail)?detail.map(d=>d&&typeof d==="object"&&typeof d.msg==="string"?d.msg:"").filter(Boolean).join("; "):"";
    throw Error(typeof detail==="string"?detail:errors||`Request failed (HTTP ${r.status}).`);
  }
  return result as T;
}
export function useWorkspace(){
  const [data,setData]=useState(EMPTY_WORKSPACE);
  const [error,setError]=useState("");
  const [revision,setRevision]=useState(0);
  useEffect(()=>{
    const controller=new AbortController();
    api<Workspace>("/workspace",undefined,controller.signal).then(d=>{setData(d);setError("");}).catch(e=>{if(!controller.signal.aborted){setData(EMPTY_WORKSPACE);setError(e.message);}});
    return ()=>controller.abort();
  },[revision]);
  return {data,error,refresh:()=>setRevision(v=>v+1)};
}
export function useCatalog(){
  const [data,setData]=useState<Pick<Workspace,"benchmarks"|"models"|"cases">>({benchmarks:[],models:[],cases:[]});
  const [error,setError]=useState("");
  useEffect(()=>{const c=new AbortController();api<typeof data>("/catalog",undefined,c.signal).then(setData).catch(e=>{if(!c.signal.aborted)setError(e.message);});return()=>c.abort();},[]);
  return {data,error};
}
export async function wavFromBuffer(buffer:AudioBuffer):Promise<Blob>{
  if(buffer.duration<=0||buffer.duration>60||buffer.sampleRate<8000||buffer.sampleRate>48000||buffer.numberOfChannels>2)throw Error("Choose mono/stereo audio up to 60 seconds, 8–48kHz.");
  const n=buffer.length,ch=buffer.numberOfChannels,size=n*ch*2;
  if(size+44>16*1024*1024)throw Error("Audio exceeds the 16 MiB PCM limit.");
  const arr=new ArrayBuffer(size+44),v=new DataView(arr);
  const text=(offset:number,s:string)=>[...s].forEach((c,i)=>v.setUint8(offset+i,c.charCodeAt(0)));
  text(0,"RIFF");v.setUint32(4,size+36,true);text(8,"WAVE");text(12,"fmt ");v.setUint32(16,16,true);
  v.setUint16(20,1,true);v.setUint16(22,ch,true);v.setUint32(24,buffer.sampleRate,true);v.setUint32(28,buffer.sampleRate*ch*2,true);v.setUint16(32,ch*2,true);v.setUint16(34,16,true);
  text(36,"data");v.setUint32(40,size,true);
  const tracks=Array.from({length:ch},(_,i)=>buffer.getChannelData(i));
  for(let i=0;i<n;i++)for(let c=0;c<ch;c++){const x=Math.max(-1,Math.min(1,tracks[c][i]));v.setInt16(44+(i*ch+c)*2,Math.round(x*(x<0?32768:32767)),true);}
  return new Blob([arr],{type:"audio/wav"});
}
