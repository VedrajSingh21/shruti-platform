"use client";
import Link from "next/link";
import { useEffect,useState } from "react";
import { type LibraryAsset,useLibrary,duration,audioURL } from "@/lib/audio-library";
import { api } from "@/lib/api";
import { Button } from "@/components/ui/primitives";
export function LibraryPicker({label="Choose from Audio Library",onSelect,disabled=false,queryParam="asset"}:{label?:string;onSelect:(asset:LibraryAsset)=>void|Promise<void>;disabled?:boolean;queryParam?:string}){
  const [query,setQuery]=useState("");
  const {items,error,total,refresh}=useLibrary(query);
  const [id,setId]=useState(""),[busy,setBusy]=useState(false),[notice,setNotice]=useState("");
  const [linked,setLinked]=useState<LibraryAsset|null>(null);
  useEffect(()=>{const candidate=new URLSearchParams(window.location.search).get(queryParam);if(!candidate||! /^[a-f0-9]{32}$/.test(candidate))return;let active=true;api<LibraryAsset>("/audio/"+candidate).then(a=>{if(active){setLinked(a);setId(a.id);}}).catch(e=>{if(active)setNotice(e.message);});return()=>{active=false;};},[queryParam]);
  const choices=linked&&!items.some(x=>x.id===linked.id)?[linked,...items]:items;
  return <div className="flex flex-wrap items-center gap-2 text-xs">
    <input aria-label={label+" search"} value={query} onChange={e=>{setQuery(e.target.value);setId("");}} placeholder="Search library" disabled={disabled||busy} className="max-w-32 rounded-lg border border-[#C8BCAB] bg-white px-2 py-2"/>
    <select aria-label={label} value={id} onChange={e=>setId(e.target.value)} disabled={disabled||busy} className="min-w-0 max-w-full rounded-lg border border-[#C8BCAB] bg-[#FFFFFF] px-3 py-2 text-[#292923]"><option value="">{label}</option>{choices.map(a=><option key={a.id} value={a.id}>{a.display_name} · {duration(a.duration_ms)} · v{a.version}</option>)}</select>
    <Button variant="outline" size="sm" disabled={disabled||busy||!id} onClick={async()=>{const a=choices.find(x=>x.id===id);if(!a)return;setBusy(true);setNotice("");try{await onSelect(a);}catch(e){setNotice(e instanceof Error?e.message:"Unable to use recording.");}finally{setBusy(false);}}}>Use recording</Button>
    <button type="button" className="underline text-[#75492F]" onClick={refresh} disabled={busy}>Refresh library</button><Link href="/library" className="underline text-[#75492F]">Open library</Link>
    {total>items.length&&<span>Showing {items.length} of {total}; search in Library.</span>}
    {(notice||error)&&<span role="status" className="text-[#986443]">{notice||error}</span>}
  </div>;
}

/** Metadata attachments never imply editorial approval or change evidence. */
export function AttachedLibrary({kind,target,revision=0}:{kind:"story"|"experiment";target:string;revision?:number}){
  const [items,setItems]=useState<LibraryAsset[]>([]),[error,setError]=useState("");
  useEffect(()=>{let active=true;api<{items:LibraryAsset[]}>("/audio/links?kind="+kind+"&target_id="+target).then(r=>{if(active){setItems(r.items);setError("");}}).catch(e=>{if(active)setError(e.message);});return()=>{active=false;};},[kind,target,revision]);
  return <div className="space-y-1 text-xs">{items.length>0&&<p className="font-medium">Linked private library recordings</p>}{items.map(a=><div key={a.id} className="flex flex-wrap gap-2 items-center"><span>{a.display_name} · v{a.version}</span><audio controls preload="none" src={audioURL(a.id)} aria-label={"Linked "+a.display_name} className="max-w-full"/><a className="underline" href={audioURL(a.id,"download")}>Original</a></div>)}{error&&<p role="status">{error}</p>}</div>;
}
