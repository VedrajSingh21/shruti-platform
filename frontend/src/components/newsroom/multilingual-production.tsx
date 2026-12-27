"use client";

import { useCallback, useEffect, useState } from "react";
import { api } from "@/lib/api";
import { withStoryContext } from "@/lib/workflow-navigation";
import { readStory, route, label, type Story } from "@/lib/newsroom-api";
import styles from "./editorial.module.css";

type Model={languages:string[];voices?:string[];voice_languages?:Record<string,string>;sample_rates?:number[]};
type Caps={translation:Record<string,Model>;speech_generation:Record<string,Model>;live_enabled_for_account:boolean};
type Segment={segment_key:string;text:string;bindings:Record<string,string>};
type Term={source:string;target:string};
type Revision={version:number;checksum:string;payload:{segments:Segment[];glossary:Term[]}};
type Job={id:string;status:string;error_code:string|null;outcome_unknown:boolean};
type Verification={id:string;status:string;transcript?:string;transcript_checksum?:string;speech_screen?:{status:string}};
type Generation={id:string;status:string;edition_version:number;assembled_asset:string|null;audio_checksum?:string;duration_ms?:number;completed_parts:number;failed_parts:number;parts:{ordinal:number;position:number;part:number;audio_asset:string|null;job:Job}[];verifications:Verification[];reviews:{decision:string;note:string}[]};
type Edition={id:string;story_id:string;language:string;source_version:number;source_checksum:string;source_version_label?:string;stale:boolean;translation_status:string;parts:{ordinal:number;segment_key:string;source_text:string;translated_text:string|null;status:string;job:Job|null}[];revision:Revision|null;versions:{version:number;origin:string;checksum:string}[];approval:{version:number}|null;warnings:{kind:string;segment_key:string;blocking:boolean}[];generations:Generation[]};
type Plan={requests:number;characters:number;remaining_local_request_slots:number};
type Risk={job:Job;edition_version:number;segment_key:string;suggestions?:{source_excerpt:string;translation_excerpt:string;risk:string}[];result_error?:string};
const prefix="/newsroom";
const editionURL=(id:string)=>prefix+"/editions/"+id;
const consent=(key:string)=>({idempotency_key:key,permits_provider_processing:true,confirms_free_credits_and_no_billing:true});
async function keyFor(scope:string,data:unknown){
  const bytes=await crypto.subtle.digest("SHA-256",new TextEncoder().encode(JSON.stringify(data)));
  const hash=Array.from(new Uint8Array(bytes),x=>x.toString(16).padStart(2,"0")).join("");
  const slot="shruti-editions:"+scope+":"+hash;
  let key="";try{key=sessionStorage.getItem(slot)||"";}catch{}
  if(!key){key=crypto.randomUUID();try{sessionStorage.setItem(slot,key);}catch{}}
  return key;
}
function displayStatus(value:string){return value.replaceAll("_"," ");}
function parseGlossary(text:string){return text.split("\n").filter(x=>x.trim()).map(line=>{
  const p=line.split("|").map(x=>x.trim());if(p.length!==2||!p[0]||!p[1])throw Error("Glossary requires source term | target term on each line.");return {source:p[0],target:p[1]};
});}

export function MultilingualProduction({storyId,sourceVersion,readonly,onChanged}:{storyId:string;sourceVersion:number;readonly?:boolean;onChanged:()=>void|Promise<void>}){
  const [story,setStory]=useState<Story|null>(null);
  const [caps,setCaps]=useState<Caps|null>(null);
  const [items,setItems]=useState<Edition[]>([]);
  const [langs,setLangs]=useState<string[]>([]),[selected,setSelected]=useState<string[]>([]);
  const [model,setModel]=useState("sarvam-translate:v1"),[glossaries,setGlossaries]=useState<Record<string,string>>({});
  const [plan,setPlan]=useState<Plan|null>(null),[planned,setPlanned]=useState(""),[confirmed,setConfirmed]=useState(false);
  const [busy,setBusy]=useState(false),[message,setMessage]=useState("");
  const base=route(storyId);
  const refresh=useCallback(async()=>{const s=await readStory(storyId);const [c,e]=await Promise.all([s.role==="reviewer"?Promise.resolve(null):api<Caps>(prefix+"/edition-capabilities"),api<{items:Edition[]}>(base+"/editions")]);setStory(s);setCaps(c);setItems(e.items);},[storyId,base]);
  useEffect(()=>{const t=setTimeout(()=>void refresh().catch(e=>setMessage(e.message)),0);return()=>clearTimeout(t);},[refresh,sourceVersion]);
  const pending=items.some(e=>e.translation_status==="processing"||e.generations.some(g=>g.status==="processing"||g.verifications.some(v=>v.status==="processing")));
  useEffect(()=>{if(!pending)return;const timer=setInterval(()=>void refresh().catch(e=>setMessage(e.message)),3500);return()=>clearInterval(timer);},[pending,refresh]);
  async function run(fn:()=>Promise<void>){setBusy(true);setMessage("");try{await fn();await refresh();}catch(e){setMessage(e instanceof Error?e.message:"Request failed.");}finally{setBusy(false);}}
  const body={source_version:sourceVersion,source_checksum:story?.source.checksum||"",languages:langs,segment_keys:selected.length?selected:null,model,glossary:Object.fromEntries(langs.map(l=>[l,glossaries[l]||""]))};
  const fingerprint=JSON.stringify(body);
  function translationBody(){return {...body,glossary:Object.fromEntries(langs.map(l=>[l,parseGlossary(glossaries[l]||"")]))};}
  const available=(story?.target_languages||[]).filter(l=>caps?.translation[model]?.languages.includes(l));
  return <div className={styles.stack}>
    {story?.role==="reviewer"?<section className={styles.panel}><div className={styles.panelHead}><div><p className={styles.eyebrow}>INDEPENDENT REVIEW · SOURCE V{sourceVersion}</p><h2>Review current language narration</h2><p>Read the approved source and exact language script, then listen to the recording yourself. Report what you actually heard, including quantities, pronunciation, discrepancies or uncertainty. The transcript screen is supporting evidence, not a verdict.</p></div><button disabled={busy} className={styles.secondary} onClick={()=>void run(async()=>{})}>Refresh review evidence</button></div></section>:<section className={styles.panel}>
      <div className={styles.panelHead}><div><p className={styles.eyebrow}>MULTILINGUAL PRODUCTION · SOURCE V{sourceVersion}</p><h2>Plan language editions</h2><p>Translate aligned source segments, review facts, generate real regional-language narration, and screen actual speech. No provider call runs automatically.</p></div><button className={styles.secondary} disabled={busy} onClick={()=>void run(async()=>{})}>Refresh</button></div>
      {!story?.source.approved&&<p className={styles.warning}>Approve the exact current source before production.</p>}
      <label>Translation model<select value={model} disabled={readonly||busy} onChange={e=>{setModel(e.target.value);setLangs([]);setConfirmed(false);}}>{Object.keys(caps?.translation||{}).map(m=><option key={m}>{m}</option>)}</select></label>
      <div className={styles.actions}>{available.map(l=><label key={l} className={styles.check}><input type="checkbox" checked={langs.includes(l)} disabled={readonly||busy} onChange={e=>{setLangs(prev=>e.target.checked?[...prev,l]:prev.filter(x=>x!==l));setConfirmed(false);}}/>{label(l)}{l===story?.source.payload.source_language?" (copy source)":""}</label>)}</div>
      <p className={styles.hint}>Languages not listed are not supported by this story/model combination. Translation availability is separate from speech availability.</p>
      <h3>Source segments</h3><p className={styles.hint}>Leave every segment unchecked to use the full article.</p>
      {(story?.source.payload.segments||[]).map(s=><label key={s.key} className={styles.check}><input type="checkbox" checked={selected.includes(s.key)} disabled={readonly||busy} onChange={e=>{setSelected(prev=>e.target.checked?[...prev,s.key]:prev.filter(x=>x!==s.key));setConfirmed(false);}}/>{s.key}: {s.text.slice(0,120)}</label>)}
      {langs.map(l=><label key={l}>{label(l)} terminology glossary (source | target, one per line)<textarea rows={2} disabled={readonly||busy} value={glossaries[l]||""} onChange={e=>{setGlossaries(p=>({...p,[l]:e.target.value}));setConfirmed(false);}}/></label>)}
      <button className={styles.secondary} disabled={readonly||busy||!langs.length||!story?.source.approved} onClick={()=>void run(async()=>{const p=await api<Plan>(base+"/translation-plan",translationBody());setPlan(p);setPlanned(fingerprint);setConfirmed(false);})}>Review exact translation plan</button>
      {plan&&planned===fingerprint&&<><p className={styles.hint}>{plan.requests} provider requests · {plan.characters} characters · {plan.remaining_local_request_slots} local slots. This is not a monetary estimate or provider credit balance.</p>{plan.requests>0&&!caps?.live_enabled_for_account&&<p className={styles.warning}>Live provider unavailable for this account.</p>}<label className={styles.check}><input type="checkbox" disabled={readonly||busy} checked={confirmed} onChange={e=>setConfirmed(e.target.checked)}/>I reviewed the inputs, have permission to send them, confirmed the actual free-credit balance and no billing liability.</label><button className={styles.primary} disabled={readonly||busy||!confirmed||plan.requests>plan.remaining_local_request_slots||(plan.requests>0&&!caps?.live_enabled_for_account)} onClick={()=>void run(async()=>{const data=translationBody();await api(base+"/translate",{...data,...consent(await keyFor(storyId,data))});setConfirmed(false);setPlan(null);setMessage("Edition requests saved. Successful language outputs remain independent.");})}>Create language editions</button></>}
    </section>}
    {message&&<p className={styles.warning} role="status">{message}</p>}
    {items.length===0&&<p className={styles.hint}>{story?.role==="reviewer"?"No language editions are available for review yet.":"No editions yet. Import and approve a story, then plan its language editions."}</p>}
    {items.map(e=><EditionCard key={e.id+":"+(e.revision?.version||0)} entry={e} story={story} caps={caps} readonly={readonly||busy||e.stale} refresh={refresh} onChanged={onChanged}/>)}
  </div>;
}

function EditionCard({entry:e,story,caps,readonly,refresh,onChanged}:{entry:Edition;story:Story|null;caps:Caps|null;readonly?:boolean;refresh:()=>Promise<void>;onChanged:()=>void|Promise<void>}){
  const [parts,setParts]=useState<Segment[]>(e.revision?.payload.segments||[]);
  const [terms,setTerms]=useState((e.revision?.payload.glossary||[]).map(x=>x.source+" | "+x.target).join("\n"));
  const [busy,setBusy]=useState(false),[msg,setMsg]=useState("");
  const [review,setReview]=useState(false);
  const [model,setModel]=useState("bulbul:v3"),[voice,setVoice]=useState(""),[pace,setPace]=useState(1);
  const [voicePlan,setVoicePlan]=useState<Plan|null>(null),[voiceKey,setVoiceKey]=useState(""),[confirm,setConfirm]=useState(false);
  const [risk,setRisk]=useState<Risk[]>([]),[riskSegment,setRiskSegment]=useState(parts[0]?.segment_key||"");
  const endpoint=editionURL(e.id);
  const draftChanged=JSON.stringify(parts)!==JSON.stringify(e.revision?.payload.segments||[])||terms!==(e.revision?.payload.glossary||[]).map(x=>x.source+" | "+x.target).join("\n");
  const modelOptions=Object.entries(caps?.speech_generation||{}).filter(([,m])=>m.languages.includes(e.language));
  const availableVoices=(caps?.speech_generation[model]?.voices||[]).filter(v=>!caps?.speech_generation[model]?.voice_languages||caps.speech_generation[model].voice_languages?.[v]===e.language);
  const chosen=availableVoices.includes(voice)?voice:availableVoices[0]||"";
  const params={version:e.revision?.version||0,checksum:e.revision?.checksum||"",model,voice:chosen,pace,pitch:0,loudness:1,sample_rate:16000};
  const currentVoiceKey=JSON.stringify(params);
  async function run(fn:()=>Promise<void>){setBusy(true);setMsg("");try{await fn();await refresh();}catch(err){setMsg(err instanceof Error?err.message:"Request failed.");}finally{setBusy(false);}}
  function patch(i:number,value:Partial<Segment>){setParts(p=>p.map((x,j)=>i===j?{...x,...value}:x));setReview(false);setConfirm(false);}
  if(story?.role==="reviewer"){
    const eligible=!story.archived&&!e.stale&&story.source.approved&&e.revision&&e.approval?.version===e.revision.version;
    return <section className={styles.panel}>
      <div className={styles.panelHead}><div><p className={styles.eyebrow}>INDEPENDENT LISTENING · EDITION REV {e.revision?.version||"PENDING"}</p><h2>{label(e.language)}</h2><p>Source revision {e.source_version} · {displayStatus(e.translation_status)}</p></div><span className={styles.state}>{eligible?"Script approved":"Not eligible for review"}</span></div>
      {eligible&&<>{e.revision?.payload.segments.map(p=>{const source=story.source.payload.segments.find(s=>s.key===p.segment_key);return <div key={p.segment_key} className={styles.correction}>
        <h3>Source segment {p.segment_key}</h3><p className={styles.sourceText}>{source?.text}</p>
        <h3>Critical information to check by listening</h3>
        {source?.claims.length?source.claims.map(c=><p key={c.key}>{c.kind}: {c.excerpt} ({c.value}) → {p.bindings[c.key]||"Unspecified"}</p>):<p className={styles.hint}>No typed claims in this segment; assess the whole script for fidelity.</p>}
        <h3>Exact approved narration script</h3><p className="whitespace-pre-wrap break-words">{p.text}</p>
      </div>;})}</>}
      {!eligible||!e.generations.length?<p className={styles.hint}>A current approved language edition, completed narration and actual validated provider transcript are required before recording an independent review.</p>:e.generations.map(g=><GenerationCard key={[g.id,g.audio_checksum,g.verifications[0]?.id,g.verifications[0]?.transcript_checksum].join(":")} generation={g} edition={e} owner={false} canReview={!busy&&g.edition_version===e.revision?.version&&g.status==="completed"&&g.verifications[0]?.status==="completed"} disabled live={false} run={run}/>)}
      {msg&&<p role="status" className={styles.warning}>{msg}</p>}
    </section>;
  }
  return <section className={styles.panel}>
    <div className={styles.panelHead}><div><p className={styles.eyebrow}>EDITION · REVISION {e.revision?.version||"PENDING"}</p><h2>{label(e.language)}</h2><p>Source v{e.source_version} · {displayStatus(e.translation_status)}</p></div><span className={styles.state} data-kind={e.stale?"bad":undefined}>{e.stale?"Stale":e.approval?"Script approved":"Draft"}</span></div>
    {e.parts.map(p=><details key={p.ordinal} className={styles.correction}><summary>{p.segment_key} · part {p.ordinal+1} · {displayStatus(p.status)}</summary><p className={styles.hint}>{p.source_text}</p><p className="whitespace-pre-wrap">{p.translated_text||"No validated translation returned."}</p>{p.job?.error_code&&<p className={styles.warning}>{p.job.error_code}{p.job.outcome_unknown?" (uncertain dispatch; do not retry blindly)":""}</p>}</details>)}
    {e.translation_status==="ready_for_materialization"&&<button className={styles.primary} disabled={readonly||busy} onClick={()=>void run(async()=>{await api(endpoint+"/materialize",{});})}>Save returned translation as a draft</button>}
    {e.revision&&<>
      <p className={styles.hint}>History: {e.versions.map(v=>"v"+v.version+" "+displayStatus(v.origin)).join(" · ")}. Provider text remains in the immutable source-aligned parts above.</p>
      {parts.map((p,i)=><div key={p.segment_key} className={styles.stack}><label>Translation / narration draft · {p.segment_key}<textarea rows={3} value={p.text} disabled={readonly||busy} onChange={event=>patch(i,{text:event.target.value})}/></label>{(story?.source.payload.segments.find(s=>s.key===p.segment_key)?.claims||[]).map(c=><label key={c.key}>Claim {c.kind} · {c.excerpt} → enter exact translated rendering<input value={p.bindings[c.key]||""} disabled={readonly||busy} onChange={event=>{const b={...p.bindings};if(event.target.value)b[c.key]=event.target.value;else delete b[c.key];patch(i,{bindings:b});}}/></label>)}</div>)}
      <label>Terminology glossary<textarea rows={2} disabled={readonly||busy} value={terms} onChange={event=>{setTerms(event.target.value);setReview(false);}}/></label>
      {e.warnings.map((w,i)=><p className={w.blocking?styles.warning:styles.hint} key={i}>{w.segment_key}: {displayStatus(w.kind)}{w.blocking?" — resolve before approval": " — human review required"}</p>)}
      <button className={styles.secondary} disabled={readonly||busy||!draftChanged} onClick={()=>void run(async()=>{await api(endpoint,{expected_version:e.revision!.version,segments:parts,glossary:parseGlossary(terms)},undefined,"PATCH");})}>Save translation revision</button>
      {!e.approval&&<><label className={styles.check}><input type="checkbox" disabled={readonly||busy||draftChanged} checked={review} onChange={event=>setReview(event.target.checked)}/>I reviewed this exact language draft, names, numbers, terminology, units and all claim renderings for fidelity to the source.</label><button className={styles.primary} disabled={readonly||busy||!review||draftChanged||e.warnings.some(w=>w.blocking)} onClick={()=>void run(async()=>{await api(endpoint+"/approve",{version:e.revision!.version,checksum:e.revision!.checksum,confirms_translation_and_claim_fidelity:true});await onChanged();})}>Approve exact language edition</button></>}
      <details className={styles.correction}><summary>Optional semantic risk draft (uses one real 105B request)</summary><label>Source segment<select value={riskSegment} disabled={readonly||busy} onChange={event=>setRiskSegment(event.target.value)}>{parts.map(s=><option key={s.segment_key}>{s.segment_key}</option>)}</select></label><button className={styles.secondary} disabled={readonly||busy||draftChanged||!caps?.live_enabled_for_account} onClick={()=>void run(async()=>{if(!window.confirm("Send this authorized source and draft segment to the provider? Confirm free credits and no billing liability for this one request."))return;const body={version:e.revision!.version,checksum:e.revision!.checksum,segment_key:riskSegment};await api(endpoint+"/risk-draft",{...body,...consent(await keyFor(e.id+"-risk",body))});setRisk((await api<{items:Risk[]}>(endpoint+"/risk-drafts")).items);})}>Request risk suggestions</button><button className={styles.secondary} onClick={()=>void run(async()=>setRisk((await api<{items:Risk[]}>(endpoint+"/risk-drafts")).items))}>Refresh risk drafts</button>{risk.map(r=><div key={r.job.id}><p>{r.segment_key} · v{r.edition_version} · {r.job.status}</p>{r.result_error&&<p className={styles.warning}>{r.result_error}</p>}{r.suggestions?.map((s,i)=><p key={i}>{s.source_excerpt} → {s.translation_excerpt}: {s.risk}</p>)}</div>)}<p className={styles.hint}>Suggestions are never factual proof or auto-approval.</p></details>
      {e.approval&&<div className={styles.stack}><h3>Generate or regenerate actual narration</h3><label>Speech model<select value={model} disabled={readonly||busy||!modelOptions.length} onChange={event=>{setModel(event.target.value);setVoice("");setConfirm(false);}}>{modelOptions.map(([m])=><option key={m}>{m}</option>)}</select></label><label>Voice<select value={chosen} disabled={readonly||busy||!availableVoices.length} onChange={event=>{setVoice(event.target.value);setConfirm(false);}}>{availableVoices.map(v=><option key={v}>{v}</option>)}</select></label><label>Pace<input type="number" min=".5" max="2" step=".1" value={pace} disabled={readonly||busy} onChange={event=>{setPace(Number(event.target.value));setConfirm(false);}}/></label><button className={styles.secondary} disabled={readonly||busy||draftChanged||!chosen} onClick={()=>void run(async()=>{setVoicePlan(await api<Plan>(endpoint+"/generation-plan",params));setVoiceKey(currentVoiceKey);setConfirm(false);})}>Review narration plan</button>
      {voicePlan&&voiceKey===currentVoiceKey&&<><p className={styles.hint}>{voicePlan.requests} requests · {voicePlan.characters} characters · {voicePlan.remaining_local_request_slots} local slots (not verified costs).</p><label className={styles.check}><input type="checkbox" checked={confirm} disabled={readonly||busy} onChange={event=>setConfirm(event.target.checked)}/>I verified permission, sufficient free credits and no billing liability for this exact narration.</label><button className={styles.primary} disabled={readonly||busy||!confirm||draftChanged||!caps?.live_enabled_for_account||voicePlan.requests>voicePlan.remaining_local_request_slots} onClick={()=>void run(async()=>{const same=e.generations.some(g=>g.edition_version===e.revision!.version);if(same&&!window.confirm("Start a new narration attempt? Existing recordings are retained. This may consume credits."))return;await api(endpoint+"/generate",{...params,...consent(same?crypto.randomUUID():await keyFor(e.id+"-generation",params))});setConfirm(false);setVoicePlan(null);})}>{e.generations.length?"Generate another version":"Generate narration"}</button></>}</div>}
    </>}
    {story?.role==="owner"&&e.generations.length>0&&<p className={styles.hint}>For release, invite a separate Reviewer in this story&apos;s sharing controls. Owners cannot approve their own generated narration.</p>}
    {e.generations.map(g=><GenerationCard key={g.id} generation={g} edition={e} owner={story?.role==="owner"} canReview={story?.role==="reviewer"&&!story.archived&&!e.stale&&!busy&&g.edition_version===e.revision?.version} disabled={readonly||busy||g.edition_version!==e.revision?.version} live={Boolean(caps?.live_enabled_for_account)} run={run}/>)}
    {story?.role==="owner"&&<a className={styles.secondary} href={"/api/v1"+endpoint+"/export"}>Export edition evidence (JSON)</a>}
    {msg&&<p role="status" className={styles.warning}>{msg}</p>}
  </section>;
}

function GenerationCard({generation:g,edition:e,owner,canReview,disabled,live,run}:{generation:Generation;edition:Edition;owner:boolean;canReview:boolean;disabled?:boolean;live:boolean;run:(fn:()=>Promise<void>)=>Promise<void>}){
  const [playbackStarted,setPlaybackStarted]=useState(false),[reviewed,setReviewed]=useState(false),[note,setNote]=useState(""),[decision,setDecision]=useState("");
  const v=g.verifications[0];
  return <div className={styles.correction}><p><strong>Narration · edition v{g.edition_version}</strong> · {displayStatus(g.status)} ({g.completed_parts} completed / {g.failed_parts} failed)</p>
    {g.assembled_asset&&<><audio aria-label={owner?"Generated narration":"Exact review narration"} onPlay={()=>setPlaybackStarted(true)} controls preload="none" className="max-w-full" src={owner?"/api/v1/audio/"+g.assembled_asset+"/stream?original=true":"/api/v1"+editionURL(e.id)+"/generations/"+g.id+"/review-audio"}/>{owner&&<><a className={styles.secondary} href={"/api/v1"+editionURL(e.id)+"/generations/"+g.id+"/download"}>Download exact narration</a><a className={styles.secondary} href={withStoryContext("/library?asset="+g.assembled_asset,{story:e.story_id,lang:e.language,editorialTab:"production"})}>Open in Audio Library</a><a className={styles.secondary} href={withStoryContext("/labs/anatomy?asset="+g.assembled_asset,{story:e.story_id,lang:e.language,editorialTab:"production"})}>Inspect Anatomy</a><a className={styles.secondary} href={withStoryContext("/labs/comparison?asset="+g.assembled_asset,{story:e.story_id,lang:e.language,editorialTab:"production"})}>Compare audio</a><a className={styles.secondary} href={withStoryContext("/refinement?asset="+g.assembled_asset,{story:e.story_id,lang:e.language,editorialTab:"production"})}>Refine a new version</a>
      <button className={styles.secondary} disabled={disabled||!live||Boolean(v)} onClick={()=>void run(async()=>{const p=await api<{requests:number;duration_ms:number;remaining_local_request_slots:number}>(editionURL(e.id)+"/verification-plan",{generation_id:g.id});if(p.requests>p.remaining_local_request_slots)throw Error("Local request limit reached.");if(!window.confirm("Transcribe this exact "+(p.duration_ms/1000).toFixed(1)+" second audio in "+p.requests+" Saaras request(s)? Confirm actual sufficient free credits and no billing liability."))return;await api(editionURL(e.id)+"/verify",{generation_id:g.id,...consent(await keyFor(g.id,"verify"))});})}>Transcribe and screen speech</button></>}
    </>}
    {g.parts.some(p=>p.audio_asset)&&<details className={styles.stack}><summary>Real generated segment assets for the original review workflow</summary>{g.parts.filter(p=>p.audio_asset).map(p=><div className={styles.actions} key={p.ordinal}><span className={styles.hint}>Source segment {p.position+1} · part {p.part+1}</span><a className={styles.secondary} href={withStoryContext("/library?asset="+p.audio_asset,{story:e.story_id,lang:e.language,editorialTab:"production"})}>Open this actual recording</a><a className={styles.secondary} href={"/api/v1/audio/"+p.audio_asset+"/download"}>Download part</a></div>)}<p className={styles.hint}>For a single-part segment, use the corresponding approved newsroom script and choose its exact recording from Audio Library in the Review tab. Multipart segments need normal assembly before a complete segment review. Do not attach the full article audio to an individual segment.</p></details>}
    {v&&<><p>{displayStatus(v.status)} {v.speech_screen&&"· "+displayStatus(v.speech_screen.status)}</p>{v.transcript&&<p className="whitespace-pre-wrap">{v.transcript}</p>}{v.transcript_checksum&&g.audio_checksum&&canReview&&<><p className={styles.hash}>Exact audio SHA-256 {g.audio_checksum}<br/>Transcript SHA-256 {v.transcript_checksum}</p><label className={styles.check}><input type="checkbox" checked={reviewed} disabled={!playbackStarted} onChange={event=>setReviewed(event.target.checked)}/>I listened to the exact recording and reviewed pronunciation and source fidelity.</label><label>Editorial listening decision<select value={decision} onChange={event=>setDecision(event.target.value)}><option value="">Choose your own decision</option><option value="approved">Approved</option><option value="needs_correction">Needs correction</option><option value="unresolved">Unresolved</option></select></label><label>Review note<textarea rows={3} maxLength={1000} value={note} placeholder="What did you hear? Note the spoken quantities, important facts, pronunciation, any discrepancy or uncertainty." onChange={event=>setNote(event.target.value)}/></label><button className={styles.primary} disabled={!reviewed||!decision||!note.trim()} onClick={()=>void run(async()=>{await api(editionURL(e.id)+"/listen-review",{generation_id:g.id,verification_id:v.id,transcript_checksum:v.transcript_checksum,audio_checksum:g.audio_checksum,decision,note,confirms_listened_to_exact_audio:true,confirms_claim_and_pronunciation_review:true});setReviewed(false);setNote("");setDecision("");setPlaybackStarted(false);})}>Record independent language review</button></>}</>}
    {g.reviews.map((r,i)=><p key={i}>{displayStatus(r.decision)}: {r.note}</p>)}
    <p className={styles.hint}>This is a private edition export, not public release. Automatic speech screens and independent listening attestations are separate evidence. Opening bytes is not proof of listening.</p>
  </div>;
}
