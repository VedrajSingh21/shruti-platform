"use client";
import { useEffect,useRef,useState } from "react";
import { Button } from "@/components/ui/primitives";

export function LibraryMicrophone({onSave,disabled,maxSeconds,maxBytes}:{onSave:(file:File)=>Promise<void>;disabled:boolean;maxSeconds:number;maxBytes:number}){
  const recorder=useRef<MediaRecorder|null>(null),stream=useRef<MediaStream|null>(null),timer=useRef<ReturnType<typeof setTimeout>|null>(null),discard=useRef(false),mounted=useRef(true),sequence=useRef(0);
  const [state,setState]=useState<"idle"|"requesting"|"recording"|"preview"|"saving">("idle");
  const [preview,setPreview]=useState<{file:File;url:string}|null>(null),[error,setError]=useState("");
  useEffect(()=>{mounted.current=true;const invalidateRecording=()=>{sequence.current++;};return()=>{mounted.current=false;discard.current=true;invalidateRecording();if(timer.current)clearTimeout(timer.current);if(recorder.current?.state==="recording")recorder.current.stop();stream.current?.getTracks().forEach(t=>t.stop());};},[]);
  useEffect(()=>()=>{if(preview)URL.revokeObjectURL(preview.url);},[preview]);
  async function start(){
    setError("");setPreview(null);setState("requesting");discard.current=false;const token=++sequence.current;
    try{
      if(!navigator.mediaDevices?.getUserMedia||typeof MediaRecorder==="undefined")throw Error("Microphone recording is unavailable in this browser. Use HTTPS or localhost.");
      const tracks=await navigator.mediaDevices.getUserMedia({audio:true,video:false});
      if(!mounted.current||discard.current||sequence.current!==token){tracks.getTracks().forEach(t=>t.stop());return;}
      stream.current=tracks;
      const rec=new MediaRecorder(tracks),chunks:Blob[]=[];let size=0,failed=false;
      recorder.current=rec;
      rec.ondataavailable=e=>{if(sequence.current!==token)return;if(e.data.size){size+=e.data.size;if(size>maxBytes){failed=true;setError("Recording exceeds the upload limit.");if(rec.state==="recording")rec.stop();}else chunks.push(e.data);}};
      rec.onerror=()=>{if(sequence.current!==token)return;failed=true;setError("Microphone recording failed.");if(rec.state==="recording")rec.stop();};
      rec.onstop=()=>{tracks.getTracks().forEach(t=>t.stop());if(sequence.current!==token)return;if(timer.current)clearTimeout(timer.current);stream.current=null;recorder.current=null;
        if(!mounted.current)return;
        if(discard.current||failed||!size){setState("idle");if(!discard.current&&!failed)setError("No audio was recorded.");return;}
        const mime=rec.mimeType||chunks[0]?.type||"application/octet-stream";
        const ext=mime.includes("mp4")?"m4a":mime.includes("ogg")?"ogg":mime.includes("wav")?"wav":"webm";
        const file=new File(chunks,"microphone-"+Date.now()+"."+ext,{type:mime});
        setPreview({file,url:URL.createObjectURL(file)});setState("preview");
      };
      rec.start(500);setState("recording");
      timer.current=setTimeout(()=>{if(rec.state==="recording")rec.stop();},Math.max(1,maxSeconds-1)*1000);
    }catch(e){stream.current?.getTracks().forEach(t=>t.stop());if(mounted.current&&sequence.current===token){setState("idle");setError(e instanceof Error?e.message:"Microphone permission unavailable.");}}
  }
  function cancel(){discard.current=true;sequence.current++;if(timer.current)clearTimeout(timer.current);if(recorder.current?.state==="recording")recorder.current.stop();stream.current?.getTracks().forEach(t=>t.stop());stream.current=null;recorder.current=null;setPreview(null);setState("idle");}
  return <div className="space-y-2">
    <div className="flex flex-wrap gap-2">
      {state==="idle"&&<Button variant="outline" disabled={disabled} onClick={()=>void start()}>Record microphone</Button>}
      {state==="requesting"&&<p role="status">Waiting for microphone permission…</p>}
      {state==="recording"&&<><Button variant="primary" onClick={()=>recorder.current?.stop()}>Stop recording</Button><span role="status" className="text-[#986443]">Recording actual microphone audio</span></>}
      {(state==="recording"||state==="requesting"||state==="preview")&&<Button variant="outline" onClick={cancel}>Cancel recording</Button>}
      {state==="preview"&&<Button variant="outline" onClick={()=>void start()} disabled={disabled}>Retry recording</Button>}
    </div>
    {preview&&<><audio controls src={preview.url} className="w-full" aria-label="Microphone preview"/><Button variant="primary" disabled={disabled||state==="saving"} onClick={async()=>{setState("saving");setError("");try{await onSave(preview.file);setPreview(null);setState("idle");}catch(e){setError(e instanceof Error?e.message:"Save failed.");setState("preview");}}}>{state==="saving"?"Saving…":"Save actual recording"}</Button></>}
    {error&&<p role="alert" className="text-[#986443]">{error}</p>}
  </div>;
}
