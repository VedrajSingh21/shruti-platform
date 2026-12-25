"use client";
import { useState } from "react";
import { api, type Sample } from "@/lib/api";
import type { DatasetItem } from "@/lib/types";
import { Button,Card,StatusNotice } from "@/components/ui/primitives";

type Manifest={dataset:{id:string;version:number};samples:{id:string;title:string;sha256:string;transcript_present:boolean;rights_attested:boolean}[];issues:{issue:string;sample_id:string|null}[];verification:string;valid_integrity?:boolean;manifest_sha256?:string;revisions?:{id:string;version:number;manifest_digest:string}[]};
function download(data:unknown,name:string){const url=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:"application/json"}));const a=document.createElement("a");a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);}
export default function DatasetTools({dataset,samples,onChange}:{dataset:DatasetItem;samples:Sample[];onChange:()=>void}){
  const [detail,setDetail]=useState<Manifest|null>(null),[open,setOpen]=useState(false),[picked,setPicked]=useState(""),[busy,setBusy]=useState(false),[notice,setNotice]=useState("");
  const err=(e:unknown)=>e instanceof Error?e.message:"Request failed.";
  async function refresh(){setDetail(await api<Manifest>("/datasets/"+dataset.id));}
  async function toggle(){if(open){setOpen(false);return;}setOpen(true);try{await refresh();}catch(e){setNotice(err(e));}}
  async function validate(){setBusy(true);try{const result=await api<Manifest>("/datasets/"+dataset.id+"/validate");setNotice(result.valid_integrity?"Actual PCM and SHA-256 integrity checked. Review technical flags separately.":"Integrity problems found; do not publish.");setDetail(result);}catch(e){setNotice(err(e));}finally{setBusy(false);}}
  async function snapshot(){if(!detail)return;setBusy(true);try{const r=await api("/datasets/"+dataset.id+"/snapshot",{version:detail.dataset.version,confirm:true});download(r,"shruti-manifest-"+dataset.id+".json");await refresh();setNotice("Immutable version snapshot saved and exported.");onChange();}catch(e){setNotice(err(e));}finally{setBusy(false);}}
  async function assign(sample_id:string,dataset_id:string|null){if(!window.confirm(dataset_id?"Assign the existing private recording to this dataset? It may move from another dataset.":"Detach this recording without deleting the audio?"))return;try{await api("/datasets/assign",{sample_id,dataset_id,confirm:true});await refresh();onChange();setNotice("Dataset membership updated.");}catch(e){setNotice(err(e));}}
  async function remove(){if(!window.confirm("Delete this empty dataset and its manifests?"))return;try{await api("/datasets/"+dataset.id+"/delete",{confirm:true});onChange();}catch(e){setNotice(err(e));}}
  return <div className="mt-3 border-t border-[#EBE4D7] pt-3 space-y-2">
    <div className="flex flex-wrap gap-2"><Button variant="outline" size="sm" onClick={toggle}>{open?"Close dataset tools":"Manage dataset"}</Button>{!dataset.samples&&<Button variant="outline" size="sm" onClick={remove}>Delete empty dataset</Button>}</div>
    {notice&&<p role="status" className="text-xs text-[#986443]">{notice}</p>}
    {open&&detail&&<Card className="p-3 space-y-3 text-xs">
      <p>{detail.samples.length} recordings · version {detail.dataset.version} · {detail.verification}</p>
      <div className="flex flex-wrap gap-2"><Button variant="outline" size="sm" disabled={busy} onClick={validate}>Validate actual WAVs</Button><Button variant="outline" size="sm" onClick={()=>download(detail,"shruti-dataset-"+dataset.id+".json")}>Export manifest</Button><Button variant="primary" size="sm" disabled={busy||!detail.samples.length} onClick={snapshot}>Freeze version</Button></div>
      <div className="flex gap-2"><select aria-label="Existing recording" value={picked} onChange={e=>setPicked(e.target.value)} className="min-w-0 flex-1 rounded-lg border border-[#C8BCAB] bg-white px-3 py-2"><option value="">Select existing private recording</option>{samples.filter(s=>!detail.samples.some(x=>x.id===s.id)).map(s=><option key={s.id} value={s.id}>{s.title}</option>)}</select><Button variant="outline" size="sm" disabled={!picked} onClick={()=>assign(picked,dataset.id)}>Assign</Button></div>
      {detail.samples.map(a=><div className="flex flex-wrap items-center justify-between gap-2 border-t border-[#EBE4D7] pt-2" key={a.id}><span>{a.title} · {a.transcript_present?"transcript present":"missing transcript"}</span><audio className="max-w-full" controls preload="none" src={"/api/v1/anatomy/samples/"+a.id+"/wav"} aria-label={"Private recording: "+a.title}/><Button variant="outline" size="sm" onClick={()=>assign(a.id,null)}>Detach</Button></div>)}
      {detail.issues.map((i,k)=><p className="text-[#986443]" key={k}>{i.issue.replaceAll("_"," ")}</p>)}
      {detail.revisions?.map(r=><div key={r.id}><Button variant="outline" size="sm" onClick={async()=>{try{download(await api("/datasets/"+dataset.id+"/snapshots/"+r.id),"shruti-version-"+r.version+".json");}catch(e){setNotice(err(e));}}}>Export immutable v{r.version}</Button></div>)}
      <StatusNotice title="Private technical validation">Checks do not establish speech correctness or independent consent. No data is published.</StatusNotice>
    </Card>}
  </div>;
}
