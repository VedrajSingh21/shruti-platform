"use client";
import Link from "next/link";
import {useEffect,useState} from "react";
import {api} from "@/lib/api";
import {route,type Story} from "@/lib/newsroom-api";
import {withStoryContext,type StoryContext} from "@/lib/workflow-navigation";

type ProductionEdition={language:string;stale:boolean;segment_keys:string[];revision:{version:number}|null;approval:{version:number}|null;generations:{edition_version:number;status:string;assembled_asset:string|null;audio_checksum?:string;verifications:{id:string;transcript_checksum?:string}[];reviews:{decision:string;request:string;transcript_checksum:string;audio_checksum:string}[]}[]};
type ReleaseHistory={items:{source_version:number;languages:string[];id:string}[]};
type ProductionSnapshot={story:string;version:number;editions:ProductionEdition[];release:ReleaseHistory|null};
type Step={name:string;status:string;done:boolean;hint:string;action?:()=>void;href?:string};
export function WorkflowProgress({story,context,tab,busy,onSource,onProduction,onEvidence}:{story:Story;context:StoryContext;tab:string;busy:boolean;onSource:()=>void;onProduction:()=>void;onEvidence:()=>void}){
  const [snapshot,setSnapshot]=useState<ProductionSnapshot|null>(null),[error,setError]=useState(""),[revision,setRevision]=useState(0);
  useEffect(()=>{const c=new AbortController();const paths=[api<{items:ProductionEdition[]}>(route(story.id)+"/editions",undefined,c.signal),story.role==="owner"?api<ReleaseHistory>(route(story.id)+"/production-releases",undefined,c.signal):Promise.resolve(null)] as const;
    Promise.all(paths).then(([e,r])=>{if(!c.signal.aborted){setSnapshot({story:story.id,version:story.source.version,editions:e.items,release:r});setError("");}}).catch(e=>{if(!c.signal.aborted){setSnapshot(null);setError(e.message);}});return()=>c.abort();},[story.id,story.source.version,story.source.approved,story.role,tab,revision]);
  const current=snapshot?.story===story.id&&snapshot.version===story.source.version?snapshot:null;
  const keys=story.source.payload.segments.flatMap(s=>story.target_languages.map(l=>`${s.key}:${l}`));
  const scripts=new Set<string>(),audio=new Set<string>(),screen=new Set<string>(),approvals=new Set<string>();
  if(story.source.approved){
    for(const r of story.language_status){const k=r.segment_key+":"+r.language;if(!keys.includes(k))continue;
      if(["needs_audio","needs_transcript","needs_audio_review","approved","needs_correction","unresolved"].includes(r.state))scripts.add(k);
      if(r.asset_id&&["needs_transcript","needs_audio_review","approved","needs_correction","unresolved"].includes(r.state))audio.add(k);
      if(r.asset_id&&["needs_audio_review","approved","needs_correction","unresolved"].includes(r.state))screen.add(k);
      if(r.state==="approved"&&r.asset_id)approvals.add(k);
    }
    for(const e of current?.editions||[]){if(e.stale||!e.revision||e.approval?.version!==e.revision.version)continue;
      const covered=e.segment_keys.map(k=>k+":"+e.language).filter(k=>keys.includes(k));covered.forEach(k=>scripts.add(k));
      for(const g of e.generations){if(g.status!=="completed"||!g.assembled_asset||g.edition_version!==e.revision.version)continue;covered.forEach(k=>audio.add(k));const v=g.verifications[0];if(!v?.transcript_checksum)continue;covered.forEach(k=>screen.add(k));const r=g.reviews[0];if(r?.decision==="approved"&&r.request===v.id&&r.transcript_checksum===v.transcript_checksum&&r.audio_checksum===g.audio_checksum)covered.forEach(k=>approvals.add(k));}
    }
  }
  const full=(set:Set<string>)=>keys.length>0&&keys.every(k=>set.has(k));
  const total=keys.length, count=(set:Set<string>)=>`${set.size}/${total}`;
  const canExport=story.role==="owner"&&!story.archived;
  const release=current?.release?.items.some(r=>r.source_version===story.source.version&&story.target_languages.every(l=>r.languages.includes(l)))||story.releases.some(r=>!r.source_outdated&&r.source_version===story.source.version);
  const steps:Step[]=[
    {name:"Import",status:"Saved",done:true,hint:`${story.source.payload.segments.length} source segments`,action:onSource},
    {name:"Review source",status:story.source.approved?"Confirmed":"Needs review",done:story.source.approved,hint:`Exact source revision ${story.source.version}`,action:onSource},
    {name:"Translate",status:count(scripts)+" approved",done:full(scripts),hint:"Approve exact scripts or language editions",action:onProduction},
    {name:"Generate",status:count(audio)+" audio linked",done:full(audio),hint:"Generate actual narration or attach a permitted recording",action:onProduction},
    {name:"Verify",status:count(screen)+" screened",done:full(screen),hint:"Transcript screen is not a listening verdict",action:onSource},
    {name:"Refine",status:"If needed",done:false,hint:"Use selected recording; edits create new versions",href:withStoryContext("/refinement",context)},
    {name:"Approve",status:count(approvals)+" reviews",done:full(approvals),hint:"Review actual spoken evidence; release checks separately",action:onSource},
    {name:"Export",status:release?"Package saved":"Check readiness",done:Boolean(release),hint:release?"Saved for this source revision; re-check current evidence":"Private package only after current approvals",href:canExport?withStoryContext("/reports/production",context):undefined,action:canExport?undefined:onEvidence},
  ];
  const next=steps.find(s=>!s.done&&s.name!=="Refine");
  return <section aria-label="Story workflow progress" className="space-y-3 rounded-xl border border-[#D8CEC0] bg-[#FFFDFA] p-4">
    <div className="flex flex-wrap items-center justify-between gap-2"><div><h2 className="font-serif-editorial text-xl font-semibold">Source-to-release workflow</h2><p role="status" className="text-xs text-[#625A50]">{story.archived?"Archived story: review historical evidence only.":next?`Next: ${next.name}. ${next.hint}.`:"Package exists; check exact current release readiness before using it."} {!current&&!error&&"Checking production records…"}</p></div><button type="button" className="rounded-lg border border-[#9C8E7E] bg-[#FFFDFA] px-3 py-2 text-xs font-medium text-[#75492F]" onClick={()=>setRevision(r=>r+1)}>Refresh workflow</button></div>
    {error&&<p role="status" className="text-xs text-[#81521B]">Language production status unavailable. Showing current segment records only; refresh before relying on progress.</p>}
    <ol className="grid grid-cols-2 gap-2 sm:grid-cols-4 xl:grid-cols-8">{steps.map((step,i)=>{const cls="flex h-full min-w-0 flex-col gap-1 rounded-lg border p-2.5 text-left text-xs "+(step.done?"border-[#B8D0BD] bg-[#E4F1E8]":"border-[#D8CEC0] bg-[#F5F0E7]");const content=<><span className="font-semibold text-[#292923]">{i+1}. {step.name}</span><span className={step.done?"font-medium text-[#245C43]":"font-medium text-[#75492F]"}>{step.status}</span><span className="text-[#625A50]">{step.hint}</span></>;return <li key={step.name} className="min-w-0">{step.href?<Link className={cls+" hover:border-[#986443]"} href={step.href}>{content}</Link>:step.action?<button type="button" className={cls+" w-full hover:border-[#986443] disabled:opacity-65"} disabled={busy} onClick={step.action}>{content}</button>:<div className={cls}>{content}</div>}</li>})}</ol>
    <p className="text-xs text-[#625A50]">Counts refer to source segments × target languages, without double-counting saved segment and complete-language records. A saved screen or review is not proof of provider performance. The exact release plan remains authoritative.</p>
  </section>;
}
