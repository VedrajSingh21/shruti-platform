"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { ArrowRight, AudioWaveform, Check, ChevronRight, Download, FileText, History, Languages, Mic, Plus, ShieldCheck, Upload, AlertCircle } from "lucide-react";
import { AttachedLibrary,LibraryPicker } from "@/components/library-picker";
import { defaultAudioWorkspace,uploadAudio,inspectLibrary,type LibraryAsset } from "@/lib/audio-library";
import { AppShell } from "@/components/app-shell";
import { downloadJson } from "@/lib/research-workspace";
import { api } from "@/lib/api";
import { LANGUAGES, type Language } from "@/lib/editorial";
import { type Story, type Segment, type Variant, type Asset, type Summary, type Source, type Correction, type ReleasePlan, type Proposal, route, readStories, readStory, readAsset, audioUrl, label, statusLabel, claimLines, parseClaims, cleanSegments, exampleInput, exampleScript } from "@/lib/newsroom-api";
import styles from "./editorial.module.css";

function State({status}:{status:string}) {
  const kind=(status==="Approved"||status==="Source confirmed")?"good":["Outdated","Discrepancy","Integrity problem"].includes(status)?"bad":["Needs review","Uncertain","Needs script review"].includes(status)?"warn":"neutral";
  return <span className={styles.state} data-kind={kind}>{status}</span>;
}
type Run = (task:()=>Promise<void>)=>Promise<void>;
function ImportPanel({onImport,onClose,busy}:{onImport:(title:string,text:string,language:Language)=>void;onClose:()=>void;busy:boolean}) {
  const [title,setTitle]=useState("");
  const [text,setText]=useState("");
  const [language,setLanguage]=useState<Language>("en-IN");
  const [authorized,setAuthorized]=useState(false);
  return <section className={styles.panel} aria-labelledby="import-title">
    <div className={styles.panelHead}><div><h2 id="import-title">Import an approved story</h2><p>Separate each independently reviewable segment with a new line.</p></div><button className={styles.secondary} onClick={onClose}>Cancel</button></div>
    <form className={styles.stack} onSubmit={e=>{e.preventDefault();if(title.trim()&&text.trim()&&authorized)onImport(title,text,language);}}>
      <label>Headline<input required maxLength={180} value={title} onChange={e=>setTitle(e.target.value)} placeholder="Story headline"/></label>
      <label>Original language<select value={language} onChange={e=>setLanguage(e.target.value as Language)}>{LANGUAGES.map(l=><option key={l.code} value={l.code}>{l.label}</option>)}</select></label>
      <label>Source text<textarea required rows={7} maxLength={12000} value={text} onChange={e=>setText(e.target.value)} placeholder="Paste authorized story text here…"/></label>
      <label className={styles.check}><input type="checkbox" required checked={authorized} onChange={e=>setAuthorized(e.target.checked)}/> I have permission to use this material and will review all language editions.</label>
      <button className={styles.primary} type="submit" disabled={busy||!title.trim()||!text.trim()||!authorized}>Create story <ArrowRight size={16}/></button>
    </form>
  </section>;
}

function SourceEditor({story,segment,run,refresh,busy}:{story:Story;segment:Segment;run:Run;refresh:()=>Promise<void>;busy:boolean}) {
  const source=story.source;
  const [facts,setFacts]=useState(claimLines(segment.claims));
  const [editing,setEditing]=useState(false);
  const [text,setText]=useState(segment.text);
  const [confirm,setConfirm]=useState(false);
  const [candidates,setCandidates]=useState<string[]|null>(null);
  const readonly=story.role==="reviewer";
  async function save(updated:Segment,reason:string){
    await api(route(story.id)+"/sources",{title:source.payload.title,expected_version:source.version,reason,rights_confirmed:true,segments:cleanSegments(source.payload.segments.map(s=>s.key===segment.key?updated:s))});
    await refresh();
  }
  return <section className={styles.panel}>
    <div className={styles.panelHead}><div><p className={styles.eyebrow}>SOURCE · {segment.key.toUpperCase()} / REV {source.version}</p><h2>Original reporting</h2></div><State status={source.approved?"Source confirmed":"Source unconfirmed"}/></div>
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
  const [draft,setDraft]=useState(variant?.payload.text||exampleScript(story,segment,language)||(story.source.payload.source_language===language?segment.text:""));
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
  const readonly=story.role==="reviewer";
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
  const canReview=approved&&Boolean(currentScreen)&&heard&&!busy;
  async function saveScript(){
    const normalized=Object.fromEntries(segment.claims.map(c=>[c.key,(bindings[c.key]||"").trim()]));
    await api(base+"/variants",{source_version:story.source.version,segment_key:segment.key,language,expected_previous_version:variant?.version||0,text:draft,bindings:normalized,delivery:{voice_label:voice,pace,style:"news_narration"}});
    await refresh();
  }
  async function attachLibrary(recording:LibraryAsset){
    if(!variant||!approved||!rights)throw Error("Approve the script and confirm recording rights first.");
    if(recording.declared_source==="human_reference"&&sourceKind==="synthetic_narration"||recording.declared_source==="ai_generated"&&sourceKind==="human_narration")throw Error("Recording source declaration does not match the selected narration origin.");
    const sample=await inspectLibrary(recording.id,language);
    await api(base+"/variants/"+variant.id+"/audio",{sample_id:sample.id,script_checksum:variant.checksum,source_kind:sourceKind,rights_confirmed:true,allow_story_members:true,generation_draft_id:sourceKind==="synthetic_narration"?generation||null:null});
    await api("/audio/"+recording.id+"/attach",{kind:"story",target_id:story.id,confirm_share:true});
    await refresh();
  }
  async function upload(file:File){
    if(!variant||!approved||!rights)throw Error("Approve the script and confirm recording rights first.");
    const wid=await defaultAudioWorkspace();
    const result=await uploadAudio([file],wid,sourceKind==="human_narration"?"human_reference":"ai_generated");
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
    <div className={styles.actions}><label>Voice preference<input disabled={readonly||busy} value={voice} maxLength={80} onChange={e=>{setVoice(e.target.value);setScriptConfirmed(false);}}/></label><label>Pace<input disabled={readonly||busy} type="number" min=".5" max="2" step=".1" value={pace} onChange={e=>{setPace(Number(e.target.value));setScriptConfirmed(false);}}/></label></div>
    <div className={styles.actions}><button className={styles.primary} disabled={readonly||busy||!story.source.approved||!draft.trim()||saved||!voice.trim()||pace<.5||pace>2||segment.claims.some(c=>!bindings[c.key]?.trim())} onClick={()=>void run(saveScript)}>Save script for rev {story.source.version}</button><Link href="/studio" target="_blank" rel="noreferrer" className={styles.secondary}><Mic size={15}/> Voice studio <ChevronRight size={15}/></Link></div>
    {variant&&saved&&!variant.script_approval&&<><p className={styles.hint}>{variant.payload.screen.results.map(r=>r.claim_key+": "+r.status.replaceAll("_"," ")).join(" · ")||"No typed claims; editorial review still required."}</p><label className={styles.check}><input type="checkbox" checked={scriptConfirmed} disabled={readonly||busy||variant.payload.screen.blocking} onChange={e=>setScriptConfirmed(e.target.checked)}/> I confirm this exact translation/script preserves all source claims and editorial meaning.</label><button className={styles.secondary} disabled={readonly||busy||!scriptConfirmed||variant.payload.screen.blocking} onClick={()=>void run(async()=>{await api(base+"/variants/"+variant.id+"/approve",{checksum:variant.checksum,confirms_translation_and_claim_fidelity:true});await refresh();})}>Approve script</button></>}
    <p className={styles.hint}>Translation and single-segment narration are not connected to a live provider yet. Prepare the exact script and attach authorized recordings.</p>
    {approved&&variant&&!readonly&&<button className={styles.secondary} disabled={busy} onClick={()=>void run(async()=>{const result=await api<{id:string}>(base+"/variants/"+variant.id+"/generation-draft",{script_checksum:variant.checksum,confirm_draft_only:true});setGeneration(result.id);})}>{generation?"Generation draft saved (no API call)":"Prepare narration draft"}</button>}
    <div className={styles.audioDesk}>
      <div className={styles.panelHead}><div><p className={styles.eyebrow}>RECORDING</p><h3>{asset?"Stored narration · "+asset.source_kind.replaceAll("_"," "):"No audio attached"}</h3></div><AudioWaveform size={23}/></div>
      {asset&&<><audio src={audioUrl(story.id,asset.id)} controls preload="none" className="w-full" aria-label="Stored narration" onPlay={()=>setHeard(false)}/><p className={styles.hash}>SHA-256 {asset.sha256}</p></>}
      {!readonly&&<><label>Recording origin<select value={sourceKind} onChange={e=>setSourceKind(e.target.value as Asset["source_kind"])} disabled={!approved||busy}><option value="synthetic_narration">Synthetic narration (AI)</option><option value="human_narration">Human narration</option></select></label>
      <label className={styles.check}><input type="checkbox" checked={rights} disabled={!approved||busy} onChange={e=>setRights(e.target.checked)}/> I have rights to store this recording and share it with authorized story members.</label>
      <label className={styles.upload}><Upload size={16}/> {busy?"Working…":asset?"Replace recording":"Attach recording"}<input aria-label="Attach narration recording" type="file" accept="audio/*,video/mp4,video/quicktime,video/webm,.flac,.m4a,.aac,.ogg" disabled={busy||!approved||!rights} onChange={e=>{const f=e.target.files?.[0];if(f)void run(()=>upload(f));e.currentTarget.value="";}}/></label><LibraryPicker label="Select library narration" disabled={busy||!approved||!rights} onSelect={recording=>run(()=>attachLibrary(recording))}/></>}
      {!approved&&<p className={styles.hint}>Confirm the source and approve the current script first. Choose or trim an audio library recording to 60 seconds.</p>}
    </div>
    {assetError&&<p role="alert" className={styles.warning}>{assetError}</p>}
    <label className={styles.stack}>Transcript (screening context)<textarea rows={2} maxLength={5000} value={transcript} disabled={!asset||!approved||busy} onChange={e=>{setTranscript(e.target.value);setHeard(false);}} placeholder="Paste an actual transcript; it is not a verified verdict."/></label>
    <label>Transcript origin<select value={provenance} disabled={!asset||!approved||busy} onChange={e=>{setProvenance(e.target.value as typeof provenance);setHeard(false);}}><option value="manual">Manual transcription</option><option value="imported_asr">Imported ASR</option></select></label>
    <button className={styles.secondary} disabled={busy||!asset||!approved||!transcript.trim()||Boolean(currentScreen)} onClick={()=>void run(screen)}>Screen transcript</button>
    {currentScreen&&<p className={styles.hint}>Screen: {currentScreen.result.status.replaceAll("_"," ")}. This is not a listening verdict.</p>}
    <div className={styles.rule}/>
    <h3>Human editorial review</h3>
    <p className={styles.hint}>The signed-in account records this decision. Independence from the audio producer is recorded separately.</p>
    <label className={styles.stack}>Review notes<textarea rows={2} value={notes} maxLength={1000} onChange={e=>setNotes(e.target.value)} placeholder="Describe what was heard, including any uncertainty."/></label>
    <label className={styles.check}><input type="checkbox" checked={heard} disabled={!approved||!currentScreen||busy} onChange={e=>setHeard(e.target.checked)}/> I listened to the actual recording and confirmed the approved script, every critical claim and overall editorial fidelity (or noted discrepancies below).</label>
    {asset?.source_kind==="synthetic_narration"&&<label className={styles.check}><input type="checkbox" checked={disclosure} onChange={e=>setDisclosure(e.target.checked)}/> I confirm synthetic narration must be disclosed in the release.</label>}
    <div className={styles.actions}><button disabled={!canReview||(asset?.source_kind==="synthetic_narration"&&!disclosure)||(currentScreen?.result.status==="suspected_discrepancy"&&!notes.trim())} onClick={()=>void run(()=>review("approved"))} className={styles.primary}><Check size={15}/> Approve audio</button><button disabled={!canReview||!notes.trim()} onClick={()=>void run(()=>review("needs_correction"))} className={styles.secondary}>Flag discrepancy</button><button disabled={!canReview||!notes.trim()} onClick={()=>void run(()=>review("unresolved"))} className={styles.secondary}>Uncertain</button></div>
    {asset?.review&&<p className={styles.hint}>Recorded decision: {asset.review.decision.replaceAll("_"," ")} · {new Date(asset.review.created).toLocaleString("en-IN")}</p>}
  </section>;
}

export function EditorialWorkspace() {
  const [story,setStory]=useState<Story|null>(null);
  const [stories,setStories]=useState<Summary[]>([]);
  const [importing,setImporting]=useState(false);
  const [selected,setSelected]=useState("s1");
  const [language,setLanguage]=useState<Language>("hi-IN");
  const [tab,setTab]=useState<"review"|"corrections"|"report">("review");
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState("");
  const [corrections,setCorrections]=useState<Correction[]>([]);
  const [sources,setSources]=useState<Source[]>([]);
  const [plan,setPlan]=useState<ReleasePlan|null>(null);
  const [proposals,setProposals]=useState<Record<string,Proposal[]>>({});
  const [release,setRelease]=useState("");
  const refresh=async()=>{if(story)setStory(await readStory(story.id));setPlan(null);setRelease("");};
  const run:Run=async task=>{if(busy)return;setBusy(true);setError("");try{await task();}catch(e){setError(e instanceof Error?e.message:"Request failed.");}finally{setBusy(false);}};
  useEffect(()=>{let active=true;readStories().then(r=>{if(active)setStories(r.items);}).catch(e=>{if(active)setError(e.message);});return()=>{active=false;};},[]);
  function open(next:Story){setStory(next);setSelected(next.source.payload.segments[0].key);setLanguage(next.target_languages.find(l=>l!==next.source.payload.source_language)||next.target_languages[0]);setTab("review");setImporting(false);setPlan(null);setRelease("");}
  async function create(input:unknown){const r=await api<{id:string}>("/newsroom/stories",input);open(await readStory(r.id));setStories((await readStories()).items);}
  async function displayCorrections(){if(!story)return;const [c,s]=await Promise.all([api<{items:Correction[]}>(route(story.id)+"/corrections"),api<Source[]>(route(story.id)+"/sources")]);setCorrections(c.items);setSources(s);setProposals({});setTab("corrections");}
  const segment=story?.source.payload.segments.find(s=>s.key===selected);
  const variant=story?.variants.find(v=>v.segment_key===selected&&v.language===language);
  const state=(key:string,lang:string)=>story?.language_status.find(e=>e.segment_key===key&&e.language===lang)?.state||"needs_script";
  const approved=story?.language_status.filter(s=>s.state==="approved").length||0;
  const stale=story?.language_status.filter(s=>s.state==="stale_source").length||0;
  const fictional=story?.source.payload.title===exampleInput().title;
  async function fictionalCorrection(){
    if(!story)return; const segments=story.source.payload.segments.map(s=>s.key==="s1"?{...s,text:"Jaipur will introduce 175 electric buses.",claims:s.claims.map(c=>c.key==="s1_count"?{...c,value:"175",excerpt:"175"}:c)}:s);
    await api(route(story.id)+"/sources",{title:story.source.payload.title,expected_version:story.source.version,reason:"Fictional demonstration: revised transport count",rights_confirmed:true,segments:cleanSegments(segments)});
    await refresh();await displayCorrections();
  }
  return <AppShell><div className={styles.workspace}>
    <header className={styles.masthead}><div><p className={styles.eyebrow}>EDITORIAL WORKSPACE</p><h1>Newsroom<span>.</span></h1><p>Prepare, inspect and review multilingual news audio.</p></div><div className={styles.actions}>{story&&<button className={styles.secondary} disabled={busy} onClick={()=>void run(async()=>{setStories((await readStories()).items);setStory(null);})}>Saved stories</button>}<button className={styles.secondary} disabled={busy} onClick={()=>void run(()=>create(exampleInput()))}>Load fictional example</button><button className={styles.primary} disabled={busy} onClick={()=>setImporting(true)}><Plus size={17}/> Import story</button></div></header>
    <div className={styles.sessionNote}><ShieldCheck size={17}/><span>Private newsroom · Server-saved revisions and recordings. No automatic AI calls or external publication. Use sample or authorized content.</span></div>
    {error&&<div role="alert" className={styles.warning}><AlertCircle size={17}/>{error} <button className={styles.secondary} disabled={busy} onClick={()=>void run(async()=>{if(story)await refresh();else setStories((await readStories()).items);})}>Refresh</button></div>}
    {importing&&<ImportPanel busy={busy} onImport={(title,text,source_language)=>void run(async()=>{const lines=text.split(/\n+/).map(s=>s.trim()).filter(Boolean);if(lines.length>20||lines.some(s=>s.length>2500))throw Error("Use up to 20 segments of 2,500 characters each.");await create({title,source_language,target_languages:LANGUAGES.map(l=>l.code),rights_confirmed:true,segments:lines.map((text,i)=>({key:"s"+(i+1),text,claims:[]}))});})} onClose={()=>setImporting(false)}/>}
    {!story?<section className={styles.empty}><div className={styles.emptyIcon}><FileText size={35}/></div><h2>Start with the source.</h2><p>Import a story or explore the fictional Jaipur bulletin. Prepare versions, review recordings and see how a correction affects each edition.</p><div className={styles.actions}><button disabled={busy} className={styles.primary} onClick={()=>void run(()=>create(exampleInput()))}>Open example <ArrowRight size={16}/></button><button disabled={busy} className={styles.secondary} onClick={()=>setImporting(true)}>Import your story</button><Link className={styles.secondary} href="/signin">Sign in</Link></div>{stories.length>0&&<div className={styles.stack}><h3>Saved stories</h3>{stories.map(s=><button key={s.id} disabled={busy} className={styles.secondary} onClick={()=>void run(async()=>open(await readStory(s.id)))}>{s.title} <ChevronRight size={15}/></button>)}</div>}</section>:<>
      <section className={styles.storyStrip}><div><p className={styles.eyebrow}>{fictional?"FICTIONAL DEMONSTRATION":"SAVED STORY"} · {story.role.toUpperCase()}</p><h2>{story.source.payload.title}</h2></div><div className={styles.metrics}><div><strong>{story.source.payload.segments.length}</strong><span>Source segments</span></div><div><strong>{approved}/{story.language_status.length}</strong><span>Audio approved</span></div><div><strong>{stale}</strong><span>Outdated editions</span></div></div></section>
      <AttachedLibrary key={story.id+":"+story.variants.map(v=>v.latest_asset_id).join(":")} kind="story" target={story.id}/>
      <nav className={styles.tabs} aria-label="Editorial views">{([{id:"review",label:"Story & audio",icon:Languages},{id:"corrections",label:"Corrections",icon:History},{id:"report",label:"Evidence",icon:ShieldCheck}] as const).map(({id,label,icon:Icon})=><button disabled={busy} key={id} aria-pressed={tab===id} onClick={()=>id==="corrections"?void run(displayCorrections):setTab(id)}><Icon size={17}/>{label}{id==="corrections"&&stale>0&&<span className={styles.count}>{stale}</span>}</button>)}</nav>
      {tab==="review"&&segment&&<div className={styles.reviewGrid}>
        <aside className={styles.segmentList}><h2>Story segments</h2>{story.source.payload.segments.map(s=><button disabled={busy} key={s.key} aria-pressed={selected===s.key} onClick={()=>setSelected(s.key)}><span>{s.key.toUpperCase()} · REV {story.source.version}</span><strong>{s.text}</strong><small>{story.source.approved?"Claims confirmed":"Needs source review"}</small></button>)}<Link href="/labs/anatomy" className={styles.textAction}><AudioWaveform size={16}/> Acoustic inspector <ChevronRight size={15}/></Link></aside>
        <div className={styles.editorColumn}><SourceEditor key={story.id+":"+segment.key+":"+story.source.version+":"+story.source.approved} story={story} segment={segment} run={run} refresh={refresh} busy={busy}/>
          <div className={styles.languageTabs} aria-label="Language editions">{LANGUAGES.filter(l=>story.target_languages.includes(l.code)).map(l=><button disabled={busy} key={l.code} aria-pressed={language===l.code} onClick={()=>setLanguage(l.code)}>{l.label}<span>{l.native}</span></button>)}</div>
          <EditionEditor key={[story.id,segment.key,language,story.source.version,variant?.id,variant?.latest_asset_id,Boolean(variant?.script_approval)].join(":")} story={story} segment={segment} language={language} variant={variant} state={state(segment.key,language)} run={run} refresh={refresh} busy={busy}/>
        </div>
        <aside className={styles.inspector}><div><p className={styles.eyebrow}>EDITION STATUS</p><h2>Source to speech</h2><p>{segment.key.toUpperCase()} · revision {story.source.version}</p></div>{story.target_languages.map(l=><button disabled={busy} key={l} onClick={()=>setLanguage(l)}><span>{label(l)}</span><State status={statusLabel(state(segment.key,l))}/></button>)}<div className={styles.darkRule}/><p className={styles.eyebrow}>RESEARCH TOOLS</p><Link href="/studio">Controlled generation <ChevronRight size={16}/></Link><Link href="/labs/anatomy">Voice anatomy <ChevronRight size={16}/></Link><Link href="/labs/comparison">Compare recordings <ChevronRight size={16}/></Link><Link href="/labs/stress">Stress testing <ChevronRight size={16}/></Link></aside>
      </div>}
      {tab==="corrections"&&<section className={styles.panel}><div className={styles.panelHead}><div><h2>Correction desk</h2><p>Changed source segments invalidate linked editions; unaffected exact recordings can be reused after source approval.</p></div>{fictional&&story.source.payload.segments[0].text.includes("150 electric buses")&&<button disabled={busy||story.role==="reviewer"} className={styles.primary} onClick={()=>void run(fictionalCorrection)}>Apply fictional 150 → 175 correction</button>}</div>
        {!corrections.length&&<p className={styles.hint}>No source corrections. Edit a source segment to see the affected editions here.</p>}
        {corrections.map(r=><article key={r.id} className={styles.correction}><p className={styles.eyebrow}>{r.segment_key.toUpperCase()} · REVISION {r.to_version}</p><p><del>{sources.find(s=>s.version===r.from_version)?.payload.segments.find(s=>s.key===r.segment_key)?.text||"—"}</del></p><p><strong>{sources.find(s=>s.version===r.to_version)?.payload.segments.find(s=>s.key===r.segment_key)?.text||"—"}</strong></p><div className={styles.actions}>{story.target_languages.map(l=><button key={l} className={styles.secondary} disabled={busy||!story.source.payload.segments.some(s=>s.key===r.segment_key)} onClick={()=>{setSelected(r.segment_key);setLanguage(l);setTab("review");}}>{label(l)} <State status={statusLabel(state(r.segment_key,l))}/></button>)}</div>{r.is_latest_revision&&story.source.approved&&<><button className={styles.secondary} disabled={busy} onClick={()=>void run(async()=>{const result=await api<{items:Proposal[]}>(route(story.id)+"/corrections/"+r.id+"/proposals");setProposals(old=>({...old,[r.id]:result.items}));})}>Inspect correction drafts</button>{proposals[r.id]?.map(p=><div className={styles.stack} key={p.language}><p className={styles.hint}>{label(p.language)} · {p.status.replaceAll("_"," ")} {p.reason||""}</p>{p.proposal&&p.approval_checksum&&<><p>{p.proposal.script.text}</p><button className={styles.secondary} disabled={busy||story.role==="reviewer"} onClick={()=>void run(async()=>{await api(route(story.id)+"/corrections/"+r.id+"/apply",{language:p.language,approval_checksum:p.approval_checksum,confirm_local_draft_only:true});await refresh();setSelected(r.segment_key);setLanguage(p.language);setTab("review");})}>Save exact correction draft (requires review)</button></>}</div>)}</>}</article>)}
      </section>}
      {tab==="report"&&<section className={styles.panel}><div className={styles.panelHead}><div><h2>Editorial evidence</h2><p>Export stored source revisions, hashes, decisions and correction history. Private release requires every edition&apos;s current approvals.</p></div><button disabled={busy} className={styles.primary} onClick={()=>void run(async()=>{const [detail,history,c]=await Promise.all([readStory(story.id),api(route(story.id)+"/sources"),api(route(story.id)+"/corrections")]);const assets=await Promise.all(detail.variants.filter(v=>v.latest_asset_id).map(v=>api(route(story.id)+"/assets/"+v.latest_asset_id)));downloadJson({scope:"Private editorial evidence; not independent fact-checking or publication.",detail,history,corrections:c,assets},"shruti-editorial-evidence.json");})}><Download size={16}/> Export JSON</button></div><div className={styles.tableWrap}><table><thead><tr><th>Segment</th><th>Language</th><th>Source revision</th><th>Review state</th><th>Recording</th></tr></thead><tbody>{story.language_status.map(e=><tr key={e.segment_key+e.language}><td>{e.segment_key.toUpperCase()}</td><td>{label(e.language)}</td><td>{story.variants.find(v=>v.id===e.variant_id)?.source_version||"—"}</td><td><State status={statusLabel(e.state)}/></td><td>{e.asset_id?"Stored":"—"}</td></tr>)}</tbody></table></div>
        {story.role!=="reviewer"&&<div className={styles.stack}><button className={styles.secondary} disabled={busy} onClick={()=>void run(async()=>{setPlan(await api<ReleasePlan>(route(story.id)+"/release-plan"));setRelease("");})}>Check private release readiness</button>{plan&&<p className={styles.hint}>{plan.ready?"All current editions verified; review and save a private versioned package.":plan.blockers.map(b=>[b.segment_key,b.language,statusLabel(b.state)].filter(Boolean).join(" · ")).join("; ")}</p>}{plan?.ready&&<button className={styles.primary} disabled={busy} onClick={()=>void run(async()=>{if(!window.confirm("Save this exact reviewed package privately? No external publication occurs."))return;const r=await api<{id:string}>(route(story.id)+"/releases",{approval_checksum:plan.approval_checksum,confirm:true});setRelease(r.id);setStory(await readStory(story.id));})}>Save private release</button>}{release&&<p className={styles.hint}>Private release saved.</p>}</div>}
        {story.releases.map(r=><div key={r.id} className={styles.actions}><State status={r.source_outdated?"Outdated":"Release saved"}/><a className={styles.secondary} href={"/api/v1"+route(story.id)+"/releases/"+r.id+"/export"}>Manifest rev {r.source_version}</a>{!r.source_outdated&&story.role!=="reviewer"&&story.target_languages.map(l=><a key={l} className={styles.secondary} href={"/api/v1"+route(story.id)+"/releases/"+r.id+"/audio/"+l}>{label(l)} WAV</a>)}</div>)}
      </section>}
    </>}
  </div></AppShell>;
}
