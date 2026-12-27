"use client";

import { useCallback, useEffect, useState } from "react";
import { api } from "@/lib/api";
import { defaultAudioWorkspace } from "@/lib/audio-library";
import { type Story, route } from "@/lib/newsroom-api";
import styles from "./editorial.module.css";

const kinds=["person","organization","location","date","time","currency","percentage","statistic","measurement","quotation","acronym","technical_term","pronunciation","number","other"] as const;
const purposes=["claims","summary","narration","headlines","bulletin","pronunciation","ambiguity"] as const;
type Kind=typeof kinds[number];
type Purpose=typeof purposes[number];
type Candidate={kind:Kind;excerpt:string;normalized:string;unit:string|null;span:[number,number];pronunciation:string|null;ambiguity:string|null;source_document_id?:string|null;source_document_ids?:string[]};
type Review={decision:string;criticality:"critical"|"optional";version:number;note:string;preferred_pronunciation:string|null;effective:Candidate};
type Claim={id:string;segment_key:string;original:Candidate;review:Review|null;review_status:string;extraction_refs:{method:string}[]};
type Job={id:string;purpose:Purpose;segment_key:string;job_status:string;job_error:string|null;result_status:string;result_error:string|null;can_materialize:boolean;outcome_unknown:boolean};
type DraftVersion={version:number;checksum:string;text:string;evidence:{excerpt:string;span:[number,number]}[];warnings:string[];origin:string;approval:unknown};
type Draft={id:string;purpose:Purpose;segment_key:string;versions:DraftVersion[]};
type Result={claims:Claim[];jobs:Job[];drafts:Draft[];live_enabled_for_account:boolean;applied_claims:{claim:string;applied_key:string|null;review:Review}[]};
type Plan={checksum:string;model:string;prompt_characters:number;max_tokens:number;requests:number;remaining_local_request_slots:number;live_enabled_for_account:boolean};

function ClaimReview({claim,locked,onReview,selected,onSelect}:{claim:Claim;locked:boolean;onReview:(body:unknown)=>void;selected:boolean;onSelect:(value:boolean)=>void}){
  const effective=claim.review?.effective||claim.original;
  const [criticality,setCriticality]=useState<"critical"|"optional">(claim.review?.criticality||"critical");
  const [note,setNote]=useState(claim.review?.note||"");
  const [pronunciation,setPronunciation]=useState(claim.review?.preferred_pronunciation||effective.pronunciation||"");
  const [editing,setEditing]=useState(false);
  const [kind,setKind]=useState<Kind>(effective.kind);
  const [excerpt,setExcerpt]=useState(effective.excerpt);
  const [normal,setNormal]=useState(effective.normalized);
  const [unit,setUnit]=useState(effective.unit||"");
  const [start,setStart]=useState(String(effective.span[0]));
  const approved=claim.review?.decision==="accepted"||claim.review?.decision==="corrected";
  function submit(decision:string){
    onReview({decision,expected_review_version:claim.review?.version||0,criticality,note,preferred_pronunciation:pronunciation||null,
      correction:decision==="corrected"?{kind,excerpt,normalized:normal,unit:unit||null,start:start.trim()===""?null:Number(start)}:null});
  }
  return <article className={styles.correction}>
    <p className={styles.eyebrow}>{claim.segment_key} · {effective.kind.replaceAll("_"," ")} · {claim.review_status}</p>
    <p><strong>{effective.excerpt}</strong> → {effective.normalized}{effective.unit?" "+effective.unit:""}</p>
    <p className={styles.hint}>Source characters {effective.span[0]}–{effective.span[1]}. {claim.extraction_refs.map(r=>r.method).filter((x,i,a)=>a.indexOf(x)===i).join(", ")}. {effective.source_document_id?"Imported source document linked.":"Editorial source revision is the evidence."}</p>
    {effective.ambiguity&&<p className={styles.hint}>{effective.ambiguity}</p>}
    {claim.review?.decision==="corrected"&&<p className={styles.hint}>Original suggestion: {claim.original.excerpt} → {claim.original.normalized}</p>}
    <div className={styles.stack}>
      <label>Importance<select disabled={locked} value={criticality} onChange={e=>setCriticality(e.target.value as "critical"|"optional")}><option value="critical">Critical — required for narration</option><option value="optional">Optional — keep in review ledger</option></select></label>
      <label>Preferred pronunciation<input disabled={locked} value={pronunciation} maxLength={120} onChange={e=>setPronunciation(e.target.value)} placeholder="Optional editor preference"/></label>
      <label>Reviewer note<input disabled={locked} value={note} maxLength={500} onChange={e=>setNote(e.target.value)} placeholder="Required for rejection or correction"/></label>
      {editing&&<div className={styles.stack}>
        <label>Claim type<select value={kind} onChange={e=>setKind(e.target.value as Kind)}>{kinds.map(k=><option key={k}>{k}</option>)}</select></label>
        <label>Exact source excerpt<input value={excerpt} maxLength={250} onChange={e=>{setExcerpt(e.target.value);setStart("");}}/></label>
        <label>Starting character offset (optional for unique text)<input value={start} type="number" min={0} max={2500} onChange={e=>setStart(e.target.value)}/></label>
        <label>Normalized value<input value={normal} maxLength={250} onChange={e=>setNormal(e.target.value)}/></label>
        <label>Unit<input value={unit} maxLength={60} onChange={e=>setUnit(e.target.value)}/></label>
      </div>}
      <div className={styles.actions}>
        <button className={styles.secondary} disabled={locked||editing} onClick={()=>submit("accepted")}>Accept</button>
        <button className={styles.secondary} disabled={locked||!note.trim()} onClick={()=>submit("rejected")}>Reject</button>
        <button className={styles.secondary} disabled={locked} onClick={()=>setEditing(x=>!x)}>{editing?"Cancel correction":"Correct"}</button>
        {editing&&<button className={styles.primary} disabled={locked||!excerpt.trim()||!normal.trim()||!note.trim()} onClick={()=>submit("corrected")}>Save correction</button>}
      </div>
      {approved&&<label className={styles.check}><input type="checkbox" disabled={locked} checked={selected} onChange={e=>onSelect(e.target.checked)}/> Apply reviewed claim ({claim.review?.criticality})</label>}
    </div>
  </article>;
}

function DraftEditor({draft,locked,sourceApproved,onRun}:{draft:Draft;locked:boolean;sourceApproved:boolean;onRun:(path:string,body:unknown)=>void}){
  const current=draft.versions[0];
  const [text,setText]=useState(current.text);
  const [evidence,setEvidence]=useState(current.evidence.map(e=>e.excerpt).join("\n"));
  const [confirmed,setConfirmed]=useState(false);
  const unchanged=text===current.text&&evidence===current.evidence.map(e=>e.excerpt).join("\n");
  return <article className={styles.correction}>
    <p className={styles.eyebrow}>{draft.purpose.replaceAll("_"," ")} · {draft.segment_key} · revision {current.version}</p>
    <p className={styles.hint}>{current.approval?"Editorially approved exact draft":"Not approved; no publishing or automatic narration"} · {current.origin}</p>
    <div className={styles.stack}>
      <label>Draft content<textarea disabled={locked} rows={5} maxLength={2500} value={text} onChange={e=>{setText(e.target.value);setConfirmed(false);}}/></label>
      <label>Evidence excerpts (one exact source excerpt per line)<textarea disabled={locked} rows={3} maxLength={3000} value={evidence} onChange={e=>{setEvidence(e.target.value);setConfirmed(false);}}/></label>
      {current.warnings.map(w=><p key={w} className={styles.hint}>{w}</p>)}
      <button className={styles.secondary} disabled={locked||unchanged||!text.trim()||!evidence.trim()} onClick={()=>onRun("/drafts/"+draft.id+"/revise",{expected_version:current.version,text,evidence:evidence.split("\n").map(x=>x.trim()).filter(Boolean).map(excerpt=>({excerpt,start:current.evidence.find(e=>e.excerpt===excerpt)?.span[0]??null}))})}>Save as new draft revision</button>
      {!current.approval&&<><label className={styles.check}><input type="checkbox" disabled={locked||!unchanged||!sourceApproved} checked={confirmed} onChange={e=>setConfirmed(e.target.checked)}/> I checked every fact and qualifier against the approved source</label><button className={styles.primary} disabled={locked||!sourceApproved||!unchanged||!confirmed||current.warnings.length>0} onClick={()=>onRun("/drafts/"+draft.id+"/approve",{version:current.version,checksum:current.checksum,confirms_editorial_review:true})}>Approve exact editorial draft</button></>}
      {draft.versions.length>1&&<details><summary className={styles.hint}>Prior draft revisions ({draft.versions.length-1})</summary>{draft.versions.slice(1).map(v=><div key={v.version}><p className={styles.eyebrow}>Revision {v.version} · {v.origin}</p><p>{v.text}</p><p className={styles.hint}>{v.approval?"Approved historical version":"Historical draft"}</p></div>)}</details>}
    </div>
  </article>;
}

export function EditorialIntelligence({story,refresh,busy}:{story:Story;refresh:()=>Promise<void>;busy:boolean}){
  const base=route(story.id)+"/intelligence";
  const [result,setResult]=useState<Result|null>(null);
  const [viewVersion,setViewVersion]=useState(story.source.version);
  const [error,setError]=useState("");
  const [running,setRunning]=useState(false);
  const [segment,setSegment]=useState(story.source.payload.segments[0].key);
  const [purpose,setPurpose]=useState<Purpose>("claims");
  const [plan,setPlan]=useState<Plan|null>(null);
  const [consent,setConsent]=useState(false);
  const [selected,setSelected]=useState<string[]>([]);
  const [manual,setManual]=useState(false);
  const [kind,setKind]=useState<Kind>("other");
  const [excerpt,setExcerpt]=useState("");
  const [normalized,setNormalized]=useState("");
  const [unit,setUnit]=useState("");
  const historical=viewVersion!==story.source.version;
  const locked=busy||running||story.role==="reviewer"||Boolean(story.archived)||historical;
  const pin={source_version:story.source.version,source_checksum:story.source.checksum};
  const load=useCallback(async()=>setResult(await api<Result>(base+"?version="+viewVersion)),[base,viewVersion]);
  useEffect(()=>{let active=true;api<Result>(base+"?version="+viewVersion).then(r=>{if(active)setResult(r);}).catch(e=>{if(active)setError(e.message);});return()=>{active=false;};},[base,viewVersion]);
  async function run(task:()=>Promise<void>){if(locked)return;setRunning(true);setError("");try{await task();}catch(e){setError(e instanceof Error?e.message:"Request failed.");}finally{setRunning(false);}}
  function refreshView(){setError("");void load().catch(e=>setError(e.message));}
  const mutate=(path:string,body:unknown)=>void run(async()=>{await api(base+path,body);await load();});
  return <section className={styles.panel} aria-label="Editorial intelligence">
    <div className={styles.panelHead}><div><p className={styles.eyebrow}>Source revision {viewVersion}{historical?" · historical":""}</p><h2>Editorial intelligence</h2><p>Evidence-linked suggestions, not independent fact-checking.</p></div><button className={styles.secondary} disabled={busy||running} onClick={refreshView}>Refresh</button></div>
    {error&&<p role="alert" className={styles.warning}>{error}</p>}
    <label className={styles.stack}>Inspect source revision<select disabled={busy||running} value={viewVersion} onChange={e=>{setViewVersion(Number(e.target.value));setPlan(null);setConsent(false);setSelected([]);setResult(null);}}>{Array.from({length:story.source.version},(_,i)=>story.source.version-i).map(v=><option value={v} key={v}>Revision {v}{v===story.source.version?" (current)":""}</option>)}</select></label>
    {historical&&<p className={styles.hint}>Historical records are read-only; switch to the current revision to analyze or approve.</p>}
    {!historical&&<>
    <p className={styles.hint}>Local extraction is free. Provider reasoning requires an exact one-request plan and confirmed free-credit allowance.</p>
    <div className={styles.actions}><button className={styles.primary} disabled={locked} onClick={()=>mutate("/extract",pin)}>Find local claim candidates</button><button className={styles.secondary} disabled={locked} onClick={()=>setManual(v=>!v)}>{manual?"Close manual entry":"Add missing claim"}</button></div>
    <div className={styles.stack}>
      <label>Source segment<select disabled={locked} value={segment} onChange={e=>{setSegment(e.target.value);setPlan(null);setConsent(false);}}>{story.source.payload.segments.map(s=><option key={s.key} value={s.key}>{s.key}</option>)}</select></label>
      {manual&&<><label>Claim type<select value={kind} onChange={e=>setKind(e.target.value as Kind)}>{kinds.map(k=><option key={k}>{k}</option>)}</select></label><label>Exact source excerpt<input value={excerpt} maxLength={250} onChange={e=>setExcerpt(e.target.value)}/></label><label>Normalized value<input value={normalized} maxLength={250} onChange={e=>setNormalized(e.target.value)}/></label><label>Unit<input value={unit} maxLength={60} onChange={e=>setUnit(e.target.value)}/></label><button className={styles.secondary} disabled={locked||!excerpt.trim()||!normalized.trim()} onClick={()=>void run(async()=>{await api(base+"/claims",{...pin,segment_key:segment,candidate:{kind,excerpt,normalized,unit:unit||null}});setExcerpt("");setNormalized("");setUnit("");await load();})}>Save manual suggestion</button></>}
      <p className={styles.hint}>Selected source: {story.source.payload.segments.find(s=>s.key===segment)?.text}</p>
      <label>Reasoning task<select disabled={locked} value={purpose} onChange={e=>{setPurpose(e.target.value as Purpose);setPlan(null);setConsent(false);}}>{purposes.map(p=><option value={p} key={p}>{p.replaceAll("_"," ")}</option>)}</select></label>
      <button className={styles.secondary} disabled={locked} onClick={()=>void run(async()=>{setPlan(await api<Plan>(base+"/plan",{...pin,segment_key:segment,purpose}));setConsent(false);})}>Preview exact reasoning plan</button>
      {plan&&<><p className={styles.hint}>{plan.model} · {plan.requests} request · {plan.prompt_characters} prompt characters · maximum {plan.max_tokens} output tokens. {plan.remaining_local_request_slots} local request reservations available. This is not a credit estimate.</p><label className={styles.check}><input type="checkbox" disabled={locked||!plan.live_enabled_for_account} checked={consent} onChange={e=>setConsent(e.target.checked)}/> I am authorized to send the selected source to Sarvam and verified free credits, rate, and no billing liability</label><button className={styles.primary} disabled={locked||!consent||!plan.live_enabled_for_account||plan.remaining_local_request_slots<1} onClick={()=>void run(async()=>{const workspace=await defaultAudioWorkspace();await api(base+"/jobs",{...pin,segment_key:segment,purpose,plan_checksum:plan.checksum,workspace_id:workspace,permits_provider_processing:true,confirms_free_credits_and_no_billing:true});setPlan(null);setConsent(false);await load();})}>Queue one reviewed reasoning request</button>{!plan.live_enabled_for_account&&<p className={styles.hint}>Live provider calls disabled for this account.</p>}</>}
    </div>
    </>}
    {result?.jobs.map(j=><article className={styles.correction} key={j.id}><p>{j.segment_key} · {j.purpose} · {j.job_status} / {j.result_status}</p>{(j.job_error||j.result_error)&&<p className={styles.hint}>{j.job_error||j.result_error}{j.outcome_unknown?" · do not retry an uncertain charge":""}</p>}<div className={styles.actions}>{j.can_materialize&&j.job_status==="completed"&&j.result_status==="pending"&&<button className={styles.secondary} disabled={locked} onClick={()=>mutate("/jobs/"+j.id+"/materialize",{})}>Validate and save provider output</button>}{j.can_materialize&&["queued","running"].includes(j.job_status)&&<button className={styles.secondary} disabled={locked} onClick={()=>mutate("/jobs/"+j.id+"/cancel",{})}>Cancel request</button>}</div></article>)}
    <div className={styles.rule}/><h3>Reviewed source claims</h3>
    {!result?.claims.length&&<p className={styles.hint}>No saved suggestions for this revision.</p>}
    {result?.claims.map(c=><ClaimReview key={c.id+":"+c.review?.version} claim={c} locked={locked} selected={selected.includes(c.id)} onSelect={yes=>setSelected(old=>yes?[...new Set([...old,c.id])]:old.filter(x=>x!==c.id))} onReview={body=>mutate("/claims/"+c.id+"/review",body)}/>)}
    {result?.applied_claims.length? <details open><summary className={styles.hint}>{result.applied_claims.length} reviewed claims linked to this revision.</summary>{result.applied_claims.map(entry=><p key={entry.claim}>{entry.review.effective.excerpt} → {entry.review.effective.normalized} ({entry.applied_key?"critical source claim":"optional ledger entry"}){entry.review.preferred_pronunciation?" · Preferred pronunciation: "+entry.review.preferred_pronunciation:""}</p>)}</details>:null}
    {selected.length>0&&<button className={styles.primary} disabled={locked} onClick={()=>void run(async()=>{if(!window.confirm("Apply selected reviewed critical facts to source? A changed source requires fresh source approval and may invalidate editions."))return;const applied=await api<{source_changed:boolean}>(base+"/apply",{...pin,claim_ids:selected,confirms_editorial_review:true});setSelected([]);await refresh();if(!applied.source_changed)await load();})}>Apply {selected.length} reviewed claims</button>}
    <div className={styles.rule}/><h3>Versioned editorial drafts</h3>
    {!result?.drafts.length&&<p className={styles.hint}>No saved provider drafts.</p>}
    {result?.drafts.map(d=><DraftEditor key={d.id+":"+d.versions[0].version+":"+Boolean(d.versions[0].approval)} draft={d} locked={locked} sourceApproved={story.source.approved} onRun={mutate}/>)}
  </section>;
}
