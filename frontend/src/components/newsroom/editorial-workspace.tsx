"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { AudioWaveform, Check, ChevronRight, Download, FileText, History, Languages, Mic, Plus, ShieldCheck, Upload, AlertCircle } from "lucide-react";
import { AttachedLibrary,LibraryPicker } from "@/components/library-picker";
import { defaultAudioWorkspace,uploadAudio,inspectLibrary,type LibraryAsset } from "@/lib/audio-library";
import { AppShell } from "@/components/app-shell";
import { downloadJson } from "@/lib/research-workspace";
import { api } from "@/lib/api";
import { LANGUAGES, type Language } from "@/lib/editorial";
import { type Story, type Segment, type Variant, type Asset, type Summary, type Source, type Correction, type ReleasePlan, type Proposal, route, readStories, readStory, readAsset, audioUrl, label, statusLabel, claimLines, parseClaims, cleanSegments } from "@/lib/newsroom-api";
import styles from "./editorial.module.css";
import { StoryImportTools, StorySourceTools } from "./story-import-tools";
import { EditorialIntelligence } from "./editorial-intelligence";
import { WorkflowStart } from "@/components/workflow-start";
import { WorkflowProgress } from "./workflow-progress";
import {readStoryContext,withStoryContext} from "@/lib/workflow-navigation";
import { MultilingualProduction } from "./multilingual-production";
import { StoryReviewClaim, StoryReviewSharing } from "./story-sharing";

function State({status}:{status:string}) {
  const kind=(status==="Approved"||status==="Source confirmed")?"good":["Outdated","Discrepancy","Integrity problem"].includes(status)?"bad":["Needs review","Uncertain","Needs script review"].includes(status)?"warn":"neutral";
  return <span className={styles.state} data-kind={kind}>{status}</span>;
}
type Run = (task:()=>Promise<void>)=>Promise<void>;
function SourceEditor({story,segment,run,refresh,busy}:{story:Story;segment:Segment;run:Run;refresh:(next?:Story)=>Promise<void>;busy:boolean}) {
  const source=story.source;
  const [facts,setFacts]=useState(claimLines(segment.claims));
  const [editing,setEditing]=useState(false);
  const [text,setText]=useState(segment.text);
  const [confirm,setConfirm]=useState(false);
  const [candidates,setCandidates]=useState<string[]|null>(null);
  const [saving,setSaving]=useState(false);
  const [saveError,setSaveError]=useState("");
  const readonly=story.role==="reviewer"||Boolean(story.archived);
  async function save(updated:Segment,reason:string){
    const body={title:source.payload.title,expected_version:source.version,reason,rights_confirmed:true,segments:cleanSegments(source.payload.segments.map(s=>s.key===segment.key?updated:s))};
    setSaving(true);setSaveError("");
    try {
      const result=await api<{story?:Story}>(route(story.id)+"/sources",body,AbortSignal.timeout(45_000));
      await refresh(result.story);
    } catch(error) {
      // A transport timeout does not prove a write failed. Reconcile using a
      // read-only request; never auto-repeat a potentially committed edit.
      if(error instanceof DOMException && (error.name==="TimeoutError"||error.name==="AbortError")){
        try {
          const current=await api<Story>(route(story.id),undefined,AbortSignal.timeout(15_000));
          if(current.source.version===source.version+1 && current.source.payload.title===body.title && JSON.stringify(cleanSegments(current.source.payload.segments))===JSON.stringify(body.segments)) {await refresh(current);return;}
        } catch { /* No verified current revision; user can refresh safely. */ }
        setSaveError("The save response timed out. Refresh the story to check the current revision before trying again.");
      } else {
        setSaveError(error instanceof Error?error.message:"Unable to save the source revision. Refresh before retrying.");
      }
    } finally {setSaving(false);}
  }
  return <section className={styles.panel}>
    <div className={styles.panelHead}><div><p className={styles.eyebrow}>SOURCE · {segment.key.toUpperCase()} / REV {source.version}</p><h2>Original reporting</h2></div><State status={source.approved?"Source confirmed":"Source unconfirmed"}/></div>
    {source.reason==="Editorial source correction"&&<p role="status" className={styles.hint}>Source correction saved as revision {source.version}. Review the revised source and claims before preparing new editions.</p>}
    {saving&&<p role="status" className={styles.hint}>Saving source revision…</p>}
    {saveError&&<div role="alert" className={styles.warning}>{saveError}<button disabled={busy} className={styles.secondary} onClick={()=>void run(async()=>{await refresh();setSaveError("");})}>Refresh current source</button></div>}
    {editing?<div className={styles.stack}><label>Correct source text<textarea rows={4} value={text} maxLength={2500} onChange={e=>setText(e.target.value)}/></label><div className={styles.actions}><button className={styles.secondary} onClick={()=>{setEditing(false);setFacts(claimLines(segment.claims));}}>Cancel</button><button className={styles.primary} disabled={busy||!text.trim()||text.trim()===segment.text} onClick={()=>void run(()=>save({...segment,text:text.trim(),claims:parseClaims(facts,{...segment,text:text.trim()})},"Editorial source correction"))}>Apply source correction</button></div></div>:<><p className={styles.sourceText}>{segment.text}</p><button disabled={readonly||busy} className={styles.textAction} onClick={()=>{setText(segment.text);setEditing(true);}}><History size={15}/> Edit source / correction</button></>}
    <div className={styles.rule}/>
    <label className={styles.stack}>Critical information<textarea rows={3} maxLength={5000} value={facts} disabled={readonly||busy} onChange={e=>{setFacts(e.target.value);setConfirm(false);}} placeholder="number | 150 | 150"/></label>
    <p className={styles.hint}>One claim per line: kind | canonical value | exact source excerpt. Kinds: number, currency, date, time, name, location, organization, quote, qualification, other. Use base numeric units (e.g. 750000000 for ₹75 crore). Check names, units, dates and qualifications too. {editing&&"Update these claim lines to match the corrected text before applying the correction."}</p>
    <button className={styles.secondary} disabled={readonly||busy||editing} onClick={()=>void run(async()=>{const r=await api<{candidates:{excerpt:string}[]}>("/newsroom/claim-candidates",{text:segment.text});setCandidates(r.candidates.map(c=>c.excerpt));})}>Find numeric candidates</button>
    {candidates&&<p className={styles.hint}>Possible numeric excerpts (not confirmed claims): {candidates.join(" · ")||"None found"}</p>}
    <button className={styles.secondary} disabled={readonly||busy||editing||facts===claimLines(segment.claims)} onClick={()=>void run(()=>save({...segment,claims:parseClaims(facts,segment)},"Updated editor-defined source claims"))}><Check size={16}/> Save source claims</button>
    {!source.approved&&<><label className={styles.check}><input type="checkbox" checked={confirm} disabled={readonly||busy||facts!==claimLines(segment.claims)} onChange={e=>setConfirm(e.target.checked)}/> I reviewed all {source.payload.segments.length} source segments and their critical claims, including any segment with no claims.</label><button className={styles.primary} disabled={readonly||busy||!confirm||editing||facts!==claimLines(segment.claims)} onClick={()=>void run(async()=>{await api(route(story.id)+"/sources/approve",{version:source.version,checksum:source.checksum,confirms_approved_source_and_claims:true});await refresh();})}><Check size={16}/> Confirm source claims</button></>}
    <p className={styles.hint}>Confirmation applies to the entire version. This does not fact-check the underlying reporting.</p>
  </section>;
}

function EditionEditor({story,segment,language,variant,state,run,refresh,busy}:{story:Story;segment:Segment;language:Language;variant?:Variant;state:string;run:Run;refresh:()=>Promise<void>;busy:boolean}) {
  const [draft,setDraft]=useState(variant?.payload.text||(story.source.payload.source_language===language?segment.text:""));
  const [bindings,setBindings]=useState<Record<string,string>>(variant?.payload.bindings||{});
  const [asset,setAsset]=useState<Asset|null>(null);
  const [assetError,setAssetError]=useState("");
  const [scriptConfirmed,setScriptConfirmed]=useState(false);
  const [rights,setRights]=useState(false);
  const [sourceKind,setSourceKind]=useState<Asset["source_kind"]>("synthetic_narration");
  const [transcript,setTranscript]=useState("");
  const [provenance,setProvenance]=useState<"manual"|"imported_asr">("manual");
  const [notes,setNotes]=useState("");
  const [heard,setHeard]=useState(false);
  const [disclosure,setDisclosure]=useState(false);
  const [generation,setGeneration]=useState("");
  const [voice,setVoice]=useState(variant?.payload.requested_delivery.voice_label||"Unconfigured voice");
  const [pace,setPace]=useState(variant?.payload.requested_delivery.pace||1);
  const readonly=story.role==="reviewer"||Boolean(story.archived);
  const saved=Boolean(variant&&!variant.stale&&variant.payload.text===draft&&Object.keys(bindings).length===Object.keys(variant.payload.bindings).length&&Object.entries(bindings).every(([k,v])=>variant.payload.bindings[k]===v)&&voice===variant.payload.requested_delivery.voice_label&&pace===variant.payload.requested_delivery.pace);
  const approved=Boolean(saved&&variant?.script_approval&&story.source.approved);
  useEffect(()=>{
    if(!variant?.latest_asset_id)return;
    let active=true;
    readAsset(story.id,variant.latest_asset_id).then(a=>{if(active){setAsset(a);setTranscript(a.screen?.transcript||"");setProvenance(a.screen?.provenance||"manual");setNotes(a.review?.note||"");}}).catch(e=>{if(active)setAssetError(e.message);});
    return()=>{active=false;};
  },[story.id,variant?.latest_asset_id]);
  const base=route(story.id);
  const currentScreen=asset?.screen&&asset.screen.transcript===transcript&&asset.screen.provenance===provenance?asset.screen:null;
  const canReview=approved&&Boolean(currentScreen)&&heard&&!busy&&!story.archived;
  async function saveScript(){
    const normalized=Object.fromEntries(segment.claims.map(c=>[c.key,(bindings[c.key]||"").trim()]));
    await api(base+"/variants",{source_version:story.source.version,segment_key:segment.key,language,expected_previous_version:variant?.version||0,text:draft,bindings:normalized,delivery:{voice_label:voice,pace,style:"news_narration"}});
    await refresh();
  }
  async function attachLibrary(recording:LibraryAsset){
    if(!variant||!approved||!rights)throw Error("Approve the script and confirm recording rights first.");
    if(recording.declared_source==="human_reference"&&sourceKind==="synthetic_narration"||recording.declared_source==="ai_generated"&&sourceKind==="human_narration")throw Error("Recording source declaration does not match the selected narration origin.");
    const processed=recording.source_type==="processed";if(processed&&!window.confirm("Disclose that this recording is a processed version, not original interview evidence?"))return;
    const sample=await inspectLibrary(recording.id,language);
    await api(base+"/variants/"+variant.id+"/audio",{sample_id:sample.id,script_checksum:variant.checksum,source_kind:sourceKind,rights_confirmed:true,allow_story_members:true,confirms_modification_disclosure:processed,generation_draft_id:sourceKind==="synthetic_narration"?generation||null:null});
    await api("/audio/"+recording.id+"/attach",{kind:"story",target_id:story.id,confirm_share:true});
    await refresh();
  }
  async function upload(file:File){
    if(!variant||!approved||!rights)throw Error("Approve the script and confirm recording rights first.");
    const wid=await defaultAudioWorkspace();
    const result=await uploadAudio([file],wid,sourceKind==="human_narration"?"human_reference":"ai_generated");
    if(!result.items.length)throw Error(result.errors.map(e=>e.detail).join("; ")||"No recording saved.");
    await attachLibrary(result.items[0]);
  }
  async function screen(){
    if(!asset)return;
    const next=await api<NonNullable<Asset["screen"]>>(base+"/assets/"+asset.id+"/screen",{transcript,provenance,audio_digest:asset.sha256});
    setAsset({...asset,screen:next});setHeard(false);await refresh();
  }
  async function review(decision:string){
    if(!variant||!asset||!currentScreen)return;
    const next=await api<Asset["review"]>(base+"/assets/"+asset.id+"/review",{screen_id:currentScreen.id,script_checksum:variant.checksum,audio_digest:asset.sha256,decision,listened:true,confirmed_claim_keys:decision==="approved"?segment.claims.map(c=>c.key):[],editorial_fidelity_confirmed:decision==="approved",disclosure_confirmed:disclosure,note:notes});
    setAsset({...asset,review:next});await refresh();
  }
  return <section className={styles.panel}>
    <div className={styles.panelHead}><div><p className={styles.eyebrow}>{label(language)} · SOURCE REV {variant?.source_version||story.source.version}</p><h2>Language edition</h2></div><State status={statusLabel(state)}/></div>
    {variant?.stale&&<div className={styles.warning}><AlertCircle size={17}/> Source changed. Update the script and attach new audio before reviewing again. The old recording remains available as history.</div>}
    <label className={styles.stack}>Narration script<textarea value={draft} rows={4} disabled={readonly||busy} maxLength={2500} onChange={e=>{setDraft(e.target.value);setScriptConfirmed(false);setHeard(false);}} placeholder="Enter an editor-reviewed translation or narration…"/></label>
    {segment.claims.map(c=><label key={c.key}>Claim rendering · {c.excerpt} ({c.value})<input maxLength={250} disabled={readonly||busy} value={bindings[c.key]||""} onChange={e=>{setBindings(old=>({...old,[c.key]:e.target.value}));setScriptConfirmed(false);}} placeholder="Exact corresponding words or numbers in narration"/></label>)}
    <div className={styles.actions}><label>Voice label (editorial preference, not a provider setting)<input disabled={readonly||busy} value={voice} maxLength={80} onChange={e=>{setVoice(e.target.value);setScriptConfirmed(false);}}/></label><label>Requested pace (editorial note)<input disabled={readonly||busy} type="number" min=".5" max="2" step=".1" value={pace} onChange={e=>{setPace(Number(e.target.value));setScriptConfirmed(false);}}/></label></div>
    <div className={styles.actions}><button className={styles.primary} disabled={readonly||busy||!story.source.approved||!draft.trim()||saved||!voice.trim()||pace<.5||pace>2||segment.claims.some(c=>!bindings[c.key]?.trim())} onClick={()=>void run(saveScript)}>Save script for rev {story.source.version}</button><Link href={withStoryContext(approved&&variant?"/studio?variant="+variant.id:"/studio",{story:story.id,segment:segment.key,lang:language,editorialTab:"review"})} className={styles.secondary}><Mic size={15}/> {approved&&variant?"Open approved script in Studio":"Voice studio"} <ChevronRight size={15}/></Link></div>
    {variant&&<Link href={withStoryContext("/verification?variant="+variant.id,{story:story.id,segment:segment.key,lang:language,editorialTab:"review"})} className={styles.secondary}>Open evidence-linked verification</Link>}
    {variant&&saved&&!variant.script_approval&&<><p className={styles.hint}>{variant.payload.screen.results.map(r=>r.claim_key+": "+r.status.replaceAll("_"," ")).join(" · ")||"No typed claims; editorial review still required."}</p><label className={styles.check}><input type="checkbox" checked={scriptConfirmed} disabled={readonly||busy||variant.payload.screen.blocking} onChange={e=>setScriptConfirmed(e.target.checked)}/> I confirm this exact translation/script preserves all source claims and editorial meaning.</label><button className={styles.secondary} disabled={readonly||busy||!scriptConfirmed||variant.payload.screen.blocking} onClick={()=>void run(async()=>{await api(base+"/variants/"+variant.id+"/approve",{checksum:variant.checksum,confirms_translation_and_claim_fidelity:true});await refresh();})}>Approve script</button></>}
    <p className={styles.hint}>Use Language production to generate actual reviewed editions, or attach an authorized recording to this exact segment.</p>
    {approved&&variant&&!readonly&&<button className={styles.secondary} disabled={busy} onClick={()=>void run(async()=>{const result=await api<{id:string}>(base+"/variants/"+variant.id+"/generation-draft",{script_checksum:variant.checksum,confirm_draft_only:true});setGeneration(result.id);})}>{generation?"Generation draft saved (no API call)":"Prepare narration draft"}</button>}
    <div className={styles.audioDesk}>
      <div className={styles.panelHead}><div><p className={styles.eyebrow}>RECORDING</p><h3>{asset?"Stored narration · "+asset.source_kind.replaceAll("_"," "):"No audio attached"}</h3></div><AudioWaveform size={23}/></div>
      {asset&&<><audio src={audioUrl(story.id,asset.id)} controls preload="none" className="w-full" aria-label="Stored narration" onPlay={()=>setHeard(false)}/><p className={styles.hash}>SHA-256 {asset.sha256}</p>{asset.modification_provenance&&<p className={styles.warning}>{asset.modification_provenance.disclosure}</p>}</>}
      {!readonly&&<><label>Recording origin<select value={sourceKind} onChange={e=>setSourceKind(e.target.value as Asset["source_kind"])} disabled={!approved||busy}><option value="synthetic_narration">Synthetic narration (AI)</option><option value="human_narration">Human narration</option></select></label>
      <label className={styles.check}><input type="checkbox" checked={rights} disabled={!approved||busy} onChange={e=>setRights(e.target.checked)}/> I have rights to store this recording and share it with authorized story members.</label>
      <label className={styles.upload}><Upload size={16}/> {busy?"Working…":asset?"Replace recording":"Attach recording"}<input aria-label="Attach narration recording" type="file" accept="audio/*,video/mp4,video/quicktime,video/webm,.flac,.m4a,.aac,.ogg" disabled={busy||!approved||!rights} onChange={e=>{const f=e.target.files?.[0];if(f)void run(()=>upload(f));e.currentTarget.value="";}}/></label><LibraryPicker label="Select library narration" disabled={busy||!approved||!rights} onSelect={recording=>run(()=>attachLibrary(recording))}/></>}
      {!approved&&<p className={styles.hint}>Confirm the source and approve the current script first. Choose or trim an audio library recording to 60 seconds.</p>}
    </div>
    {assetError&&<p role="alert" className={styles.warning}>{assetError}</p>}
    <label className={styles.stack}>Transcript (screening context)<textarea rows={2} maxLength={5000} value={transcript} disabled={Boolean(story.archived)||!asset||!approved||busy} onChange={e=>{setTranscript(e.target.value);setHeard(false);}} placeholder="Paste an actual transcript; it is not a verified verdict."/></label>
    <label>Transcript origin<select value={provenance} disabled={Boolean(story.archived)||!asset||!approved||busy} onChange={e=>{setProvenance(e.target.value as typeof provenance);setHeard(false);}}><option value="manual">Manual transcription</option><option value="imported_asr">Imported ASR</option></select></label>
    <button className={styles.secondary} disabled={Boolean(story.archived)||busy||!asset||!approved||!transcript.trim()||Boolean(currentScreen)} onClick={()=>void run(screen)}>Screen transcript</button>
    {currentScreen&&<p className={styles.hint}>Screen: {currentScreen.result.status.replaceAll("_"," ")}. This is not a listening verdict.</p>}
    <div className={styles.rule}/>
    <h3>Human editorial review</h3>
    <p className={styles.hint}>The signed-in account records this decision. Independence from the audio producer is recorded separately.</p>
    <label className={styles.stack}>Review notes<textarea rows={2} value={notes} maxLength={1000} onChange={e=>setNotes(e.target.value)} placeholder="Describe what was heard, including any uncertainty."/></label>
    <label className={styles.check}><input type="checkbox" checked={heard} disabled={!approved||!currentScreen||busy} onChange={e=>setHeard(e.target.checked)}/> I listened to the actual recording and confirmed the approved script, every critical claim and overall editorial fidelity (or noted discrepancies below).</label>
    {(asset?.source_kind==="synthetic_narration"||asset?.modification_provenance)&&<label className={styles.check}><input type="checkbox" checked={disclosure} onChange={e=>setDisclosure(e.target.checked)}/> I confirm AI-generated narration or audio modifications must be disclosed in the release.</label>}
    <div className={styles.actions}><button disabled={!canReview||((asset?.source_kind==="synthetic_narration"||asset?.modification_provenance)&&!disclosure)||(currentScreen?.result.status==="suspected_discrepancy"&&!notes.trim())} onClick={()=>void run(()=>review("approved"))} className={styles.primary}><Check size={15}/> Approve audio</button><button disabled={!canReview||!notes.trim()} onClick={()=>void run(()=>review("needs_correction"))} className={styles.secondary}>Flag discrepancy</button><button disabled={!canReview||!notes.trim()} onClick={()=>void run(()=>review("unresolved"))} className={styles.secondary}>Uncertain</button></div>
    {asset?.review&&<p className={styles.hint}>Recorded decision: {asset.review.decision.replaceAll("_"," ")} · {new Date(asset.review.created).toLocaleString("en-IN")}</p>}
  </section>;
}

export function EditorialWorkspace() {
  const [story,setStory]=useState<Story|null>(null);
  const [stories,setStories]=useState<Summary[]>([]);
  const [importing,setImporting]=useState(false);
  const [selected,setSelected]=useState("s1");
  const [language,setLanguage]=useState<Language>("hi-IN");
  const [tab,setTab]=useState<"review"|"sources"|"intelligence"|"production"|"corrections"|"report">("review");
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState("");
  const [corrections,setCorrections]=useState<Correction[]>([]);
  const [sources,setSources]=useState<Source[]>([]);
  const [plan,setPlan]=useState<ReleasePlan|null>(null);
  const [proposals,setProposals]=useState<Record<string,Proposal[]>>({});
  const [release,setRelease]=useState("");
  const refresh=async(snapshot?:Story)=>{
    if(story){const next=snapshot??await readStory(story.id);setStory(next);
      if(!next.source.payload.segments.some(s=>s.key===selected))setSelected(next.source.payload.segments[0].key);
      if(!next.target_languages.includes(language))setLanguage(next.target_languages[0]);}
    setPlan(null);setRelease("");
  };
  const run:Run=async task=>{if(busy)return;setBusy(true);setError("");try{await task();}catch(e){setError(e instanceof Error?e.message:"Request failed.");}finally{setBusy(false);}};
  useEffect(()=>{let active=true;readStories().then(r=>{if(active)setStories(r.items);}).catch(e=>{if(active)setError(e.message);});return()=>{active=false;};},[]);
  useEffect(()=>{const q=new URLSearchParams(window.location.search),context=readStoryContext(q),id=context?.story;if(!id){if(q.get("start")==="story"){const frame=requestAnimationFrame(()=>setImporting(true));return()=>cancelAnimationFrame(frame);}return;}let active=true;
    readStory(id).then(next=>{if(!active)return;setStory(next);setSelected(next.source.payload.segments.find(s=>s.key===context?.segment)?.key||next.source.payload.segments[0].key);setLanguage(next.target_languages.find(l=>l===context?.lang)||next.target_languages.find(l=>l!==next.source.payload.source_language)||next.target_languages[0]);setTab(context?.editorialTab==="production"||q.get("tab")==="production"?"production":context?.editorialTab==="report"?"report":q.get("editorialTab")==="review"?"review":next.role==="reviewer"?"production":"review");setImporting(false);setPlan(null);setRelease("");}).catch(e=>{if(active)setError(e.message);});return()=>{active=false;};},[]);
  function open(next:Story){setStory(next);setSelected(next.source.payload.segments[0].key);setLanguage(next.target_languages.find(l=>l!==next.source.payload.source_language)||next.target_languages[0]);setTab(next.role==="reviewer"?"production":"review");setImporting(false);setPlan(null);setRelease("");}
  async function openImported(id:string){open(await readStory(id));setStories((await readStories()).items);}
  async function displayCorrections(){if(!story)return;const [c,s]=await Promise.all([api<{items:Correction[]}>(route(story.id)+"/corrections"),api<Source[]>(route(story.id)+"/sources")]);setCorrections(c.items);setSources(s);setProposals({});setTab("corrections");}
  const segment=story?.source.payload.segments.find(s=>s.key===selected);
  const variant=story?.variants.find(v=>v.segment_key===selected&&v.language===language);
  const state=(key:string,lang:string)=>story?.language_status.find(e=>e.segment_key===key&&e.language===lang)?.state||"needs_script";
  const context=story?{story:story.id,segment:selected,lang:language,editorialTab:(tab==="production"?"production":tab==="report"?"report":"review") as "production"|"report"|"review"}:null;
  const toolHref=(path:string)=>withStoryContext(path,context);
  const approved=story?.language_status.filter(s=>s.state==="approved").length||0;
  const stale=story?.language_status.filter(s=>s.state==="stale_source").length||0;
  return <AppShell><div className={styles.workspace}>
    <header className={styles.masthead}><div><p className={styles.eyebrow}>EDITORIAL WORKSPACE</p><h1>Newsroom<span>.</span></h1><p>Prepare, inspect and review multilingual news audio.</p></div><div className={styles.actions}>{story&&<button className={styles.secondary} disabled={busy} onClick={()=>void run(async()=>{setStories((await readStories()).items);setStory(null);window.history.replaceState(null,"","/dashboard");})}>Saved stories</button>}<button className={styles.primary} disabled={busy} onClick={()=>setImporting(true)}><Plus size={17}/> Import story</button></div></header>
    <div className={styles.sessionNote}><ShieldCheck size={17}/><span>Private newsroom · Server-saved revisions and recordings. Explicitly authorized provider calls only; no external publication. Use authorized content.</span></div>
    {error&&<div role="alert" className={styles.warning}><AlertCircle size={17}/>{error} <button className={styles.secondary} disabled={busy} onClick={()=>void run(async()=>{if(story)await refresh();else setStories((await readStories()).items);})}>Refresh</button></div>}
    {importing&&<StoryImportTools busy={busy} onClose={()=>setImporting(false)} onCreated={id=>run(()=>openImported(id))}/>}
    {!story?<><StoryReviewClaim busy={busy} onClaimed={openImported}/><WorkflowStart onStory={()=>setImporting(true)} disableStory={busy}/><section className={styles.empty}><div className={styles.emptyIcon}><FileText size={35}/></div><h2>Start with the source.</h2><p>Import authorized reporting, prepare language editions, review recordings and see how revisions affect each edition.</p><div className={styles.actions}><button disabled={busy} className={styles.secondary} onClick={()=>setImporting(true)}>Import your story</button><Link className={styles.secondary} href="/signin">Sign in</Link></div>{stories.length>0&&<div className={styles.stack}><h3>Saved stories</h3>{stories.map(s=><button key={s.id} disabled={busy} className={styles.secondary} onClick={()=>void run(async()=>open(await readStory(s.id)))}>{s.title} <ChevronRight size={15}/></button>)}</div>}</section></>:<>
      <section className={styles.storyStrip}><div><p className={styles.eyebrow}>{story.archived?"ARCHIVED STORY":"SAVED STORY"} · {story.role.toUpperCase()}</p><h2>{story.source.payload.title}</h2></div><div className={styles.metrics}><div><strong>{story.source.payload.segments.length}</strong><span>Source segments</span></div><div><strong>{approved}/{story.language_status.length}</strong><span>Audio approved</span></div><div><strong>{stale}</strong><span>Outdated editions</span></div></div></section>
      {context&&<WorkflowProgress story={story} context={context} tab={tab} busy={busy} onSource={()=>setTab("review")} onProduction={()=>setTab("production")} onEvidence={()=>setTab("report")}/>}
      {story.role==="owner"&&<StoryReviewSharing key={story.id} storyId={story.id} archived={Boolean(story.archived)}/>}
      {story.role==="owner"&&<div className={styles.actions}><Link className={styles.secondary} href={toolHref("/hub/editorial-agent")}>Editorial agent</Link><Link className={styles.secondary} href={toolHref("/reports/production")}>Production export & release</Link></div>}
      <AttachedLibrary key={story.id+":"+story.variants.map(v=>v.latest_asset_id).join(":")} kind="story" target={story.id}/>
      <nav className={styles.tabs} aria-label="Editorial views">{([{id:"review",label:"Story & audio",icon:Languages},{id:"sources",label:"Sources",icon:FileText},{id:"intelligence",label:"Intelligence",icon:ShieldCheck},{id:"production",label:"Language production",icon:AudioWaveform},{id:"corrections",label:"Corrections",icon:History},{id:"report",label:"Evidence",icon:ShieldCheck}] as const).map(({id,label,icon:Icon})=><button disabled={busy} key={id} aria-pressed={tab===id} onClick={()=>id==="corrections"?void run(displayCorrections):setTab(id)}><Icon size={17}/>{label}{id==="corrections"&&stale>0&&<span className={styles.count}>{stale}</span>}</button>)}</nav>
      {tab==="sources"&&<StorySourceTools key={story.id+":"+story.source.version} storyId={story.id} version={story.source.version} readonly={story.role==="reviewer"} owner={story.role==="owner"} onChanged={refresh}/>}
      {tab==="intelligence"&&<EditorialIntelligence key={story.id+":"+story.source.version} story={story} refresh={refresh} busy={busy}/>}
      {tab==="production"&&<MultilingualProduction key={story.id+":"+story.source.version} storyId={story.id} sourceVersion={story.source.version} readonly={story.role!=="owner"||Boolean(story.archived)} onChanged={refresh}/>}
      {tab==="review"&&segment&&<div className={styles.reviewGrid}>
        <aside className={styles.segmentList}><h2>Story segments</h2>{story.source.payload.segments.map(s=><button disabled={busy} key={s.key} aria-pressed={selected===s.key} onClick={()=>setSelected(s.key)}><span>{s.key.toUpperCase()} · REV {story.source.version}</span><strong>{s.text}</strong><small>{story.source.approved?"Claims confirmed":"Needs source review"}</small></button>)}<Link href={toolHref("/labs/anatomy")} className={styles.textAction}><AudioWaveform size={16}/> Acoustic inspector <ChevronRight size={15}/></Link></aside>
        <div className={styles.editorColumn}><SourceEditor key={story.id+":"+segment.key+":"+story.source.version+":"+story.source.approved} story={story} segment={segment} run={run} refresh={refresh} busy={busy}/>
          <div className={styles.languageTabs} aria-label="Language editions">{LANGUAGES.filter(l=>story.target_languages.includes(l.code)).map(l=><button disabled={busy} key={l.code} aria-pressed={language===l.code} onClick={()=>setLanguage(l.code)}>{l.label}<span>{l.native}</span></button>)}</div>
          <EditionEditor key={[story.id,segment.key,language,story.source.version,variant?.id,variant?.latest_asset_id,Boolean(variant?.script_approval)].join(":")} story={story} segment={segment} language={language} variant={variant} state={state(segment.key,language)} run={run} refresh={refresh} busy={busy}/>
        </div>
        <aside className={styles.inspector}><div><p className={styles.eyebrow}>EDITION STATUS</p><h2>Source to speech</h2><p>{segment.key.toUpperCase()} · revision {story.source.version}</p></div>{story.target_languages.map(l=><button disabled={busy} key={l} onClick={()=>setLanguage(l)}><span>{label(l)}</span><State status={statusLabel(state(segment.key,l))}/></button>)}<div className={styles.darkRule}/><p className={styles.eyebrow}>RESEARCH TOOLS</p><Link href={toolHref("/labs/beta")}>Controlled generation <ChevronRight size={16}/></Link><Link href={toolHref("/labs/anatomy")}>Voice anatomy <ChevronRight size={16}/></Link><Link href={toolHref("/labs/comparison")}>Compare recordings <ChevronRight size={16}/></Link><Link href={toolHref("/labs/stress")}>Stress testing <ChevronRight size={16}/></Link></aside>
      </div>}
      {tab==="corrections"&&<section className={styles.panel}><div className={styles.panelHead}><div><h2>Correction desk</h2><p>Changed source segments invalidate linked editions; unaffected exact recordings can be reused after source approval.</p></div></div>
        {!corrections.length&&<p className={styles.hint}>No source corrections. Edit a source segment to see the affected editions here.</p>}
        {corrections.map(r=><article key={r.id} className={styles.correction}><p className={styles.eyebrow}>{r.segment_key.toUpperCase()} · REVISION {r.to_version}</p><p><del>{sources.find(s=>s.version===r.from_version)?.payload.segments.find(s=>s.key===r.segment_key)?.text||"—"}</del></p><p><strong>{sources.find(s=>s.version===r.to_version)?.payload.segments.find(s=>s.key===r.segment_key)?.text||"—"}</strong></p><div className={styles.actions}>{story.target_languages.map(l=><button key={l} className={styles.secondary} disabled={busy||!story.source.payload.segments.some(s=>s.key===r.segment_key)} onClick={()=>{setSelected(r.segment_key);setLanguage(l);setTab("review");}}>{label(l)} <State status={statusLabel(state(r.segment_key,l))}/></button>)}</div>{r.is_latest_revision&&story.source.approved&&<><button className={styles.secondary} disabled={busy} onClick={()=>void run(async()=>{const result=await api<{items:Proposal[]}>(route(story.id)+"/corrections/"+r.id+"/proposals");setProposals(old=>({...old,[r.id]:result.items}));})}>Inspect correction drafts</button>{proposals[r.id]?.map(p=><div className={styles.stack} key={p.language}><p className={styles.hint}>{label(p.language)} · {p.status.replaceAll("_"," ")} {p.reason||""}</p>{p.proposal&&p.approval_checksum&&<><p>{p.proposal.script.text}</p><button className={styles.secondary} disabled={busy||story.role==="reviewer"||story.archived} onClick={()=>void run(async()=>{await api(route(story.id)+"/corrections/"+r.id+"/apply",{language:p.language,approval_checksum:p.approval_checksum,confirm_local_draft_only:true});await refresh();setSelected(r.segment_key);setLanguage(p.language);setTab("review");})}>Save exact correction draft (requires review)</button></>}</div>)}</>}</article>)}
      </section>}
      {tab==="report"&&<section className={styles.panel}><div className={styles.panelHead}><div><h2>Editorial evidence</h2><p>Export stored source revisions, hashes, decisions and correction history. Private release requires every edition&apos;s current approvals.</p></div><button disabled={busy} className={styles.primary} onClick={()=>void run(async()=>{const [detail,history,c]=await Promise.all([readStory(story.id),api(route(story.id)+"/sources"),api(route(story.id)+"/corrections")]);const assets=await Promise.all(detail.variants.filter(v=>v.latest_asset_id).map(v=>api(route(story.id)+"/assets/"+v.latest_asset_id)));downloadJson({scope:"Private editorial evidence; not independent fact-checking or publication.",detail,history,corrections:c,assets},"shruti-editorial-evidence.json");})}><Download size={16}/> Export JSON</button></div><div className={styles.tableWrap}><table><thead><tr><th>Segment</th><th>Language</th><th>Source revision</th><th>Review state</th><th>Recording</th></tr></thead><tbody>{story.language_status.map(e=><tr key={e.segment_key+e.language}><td>{e.segment_key.toUpperCase()}</td><td>{label(e.language)}</td><td>{story.variants.find(v=>v.id===e.variant_id)?.source_version||"—"}</td><td><State status={statusLabel(e.state)}/></td><td>{e.asset_id?"Stored":"—"}</td></tr>)}</tbody></table></div>
        {story.role!=="reviewer"&&!story.archived&&<div className={styles.stack}><button className={styles.secondary} disabled={busy} onClick={()=>void run(async()=>{setPlan(await api<ReleasePlan>(route(story.id)+"/release-plan"));setRelease("");})}>Check private release readiness</button>{plan&&<p className={styles.hint}>{plan.ready?"All current editions verified; review and save a private versioned package.":plan.blockers.map(b=>[b.segment_key,b.language,statusLabel(b.state)].filter(Boolean).join(" · ")).join("; ")}</p>}{plan?.ready&&<button className={styles.primary} disabled={busy} onClick={()=>void run(async()=>{if(!window.confirm("Save this exact reviewed package privately? No external publication occurs."))return;const r=await api<{id:string}>(route(story.id)+"/releases",{approval_checksum:plan.approval_checksum,confirm:true});setRelease(r.id);setStory(await readStory(story.id));})}>Save private release</button>}{release&&<p className={styles.hint}>Private release saved.</p>}</div>}
        {story.releases.map(r=><div key={r.id} className={styles.actions}><State status={r.source_outdated?"Outdated":"Release saved"}/><a className={styles.secondary} href={"/api/v1"+route(story.id)+"/releases/"+r.id+"/export"}>Manifest rev {r.source_version}</a>{!r.source_outdated&&story.role!=="reviewer"&&story.target_languages.map(l=><a key={l} className={styles.secondary} href={"/api/v1"+route(story.id)+"/releases/"+r.id+"/audio/"+l}>{label(l)} WAV</a>)}</div>)}
      </section>}
    </>}
  </div></AppShell>;
}
