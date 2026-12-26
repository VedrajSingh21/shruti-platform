"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { ArrowRight, AudioWaveform, Check, ChevronRight, Download, FileText, History, Languages, Mic, Plus, ShieldCheck, Upload, AlertCircle } from "lucide-react";
import { AppShell } from "@/components/app-shell";
import { downloadJson } from "@/lib/research-workspace";
import { LANGUAGES, type Language, type Story, type Source, type Edition, type Verdict, makeStory, sampleStory, revise, editionStatus, replaceScript, clearReview, evidence } from "@/lib/editorial";
import styles from "./editorial.module.css";

function AudioPlayer({file}:{file:File}) {
  const player=useRef<HTMLAudioElement>(null);
  useEffect(()=>{const audio=player.current;if(!audio)return;const url=URL.createObjectURL(file);audio.src=url;return()=>{audio.removeAttribute("src");audio.load();URL.revokeObjectURL(url);};},[file]);
  return <audio ref={player} controls preload="metadata" className="w-full" aria-label="Uploaded narration"/>;
}
function State({status}:{status:string}) {
  const kind=(status==="Approved"||status==="Source confirmed")?"good":status==="Outdated"||status==="Discrepancy"?"bad":status==="Needs review"||status==="Uncertain"?"warn":"neutral";
  return <span className={styles.state} data-kind={kind}>{status}</span>;
}

function ImportPanel({onImport,onClose}:{onImport:(story:Story)=>void;onClose:()=>void}) {
  const [title,setTitle]=useState("");
  const [text,setText]=useState("");
  const [language,setLanguage]=useState<Language>("en-IN");
  const [authorized,setAuthorized]=useState(false);
  return <section className={styles.panel} aria-labelledby="import-title">
    <div className={styles.panelHead}><div><h2 id="import-title">Import an approved story</h2><p>Separate each independently reviewable segment with a new line.</p></div><button className={styles.secondary} onClick={onClose}>Cancel</button></div>
    <form className={styles.stack} onSubmit={e=>{e.preventDefault();if(title.trim()&&text.trim()&&authorized)onImport(makeStory(title,text,language,false));}}>
      <label>Headline<input required maxLength={180} value={title} onChange={e=>setTitle(e.target.value)} placeholder="Story headline"/></label>
      <label>Original language<select value={language} onChange={e=>setLanguage(e.target.value as Language)}>{LANGUAGES.map(l=><option key={l.code} value={l.code}>{l.label}</option>)}</select></label>
      <label>Source text<textarea required rows={7} maxLength={12000} value={text} onChange={e=>setText(e.target.value)} placeholder="Paste authorized story text here…"/></label>
      <label className={styles.check}><input type="checkbox" required checked={authorized} onChange={e=>setAuthorized(e.target.checked)}/> I have permission to use this material and will review all language editions.</label>
      <button className={styles.primary} type="submit" disabled={!title.trim()||!text.trim()||!authorized}>Create session <ArrowRight size={16}/></button>
    </form>
  </section>;
}

function SourceEditor({source,onConfirm,onRevise}:{source:Source;onConfirm:(facts:string)=>void;onRevise:(text:string)=>void}) {
  const [facts,setFacts]=useState(source.facts);
  const [editing,setEditing]=useState(false);
  const [text,setText]=useState(source.text);
  return <section className={styles.panel}>
    <div className={styles.panelHead}><div><p className={styles.eyebrow}>SOURCE · {source.id} / REV {source.revision}</p><h2>Original reporting</h2></div>{source.confirmed?<State status="Source confirmed"/>:<State status="Source unconfirmed"/>}</div>
    {editing?<div className={styles.stack}><label>Correct source text<textarea rows={4} value={text} maxLength={4000} onChange={e=>setText(e.target.value)}/></label><div className={styles.actions}><button className={styles.secondary} onClick={()=>setEditing(false)}>Cancel</button><button className={styles.primary} disabled={!text.trim()||text.trim()===source.text} onClick={()=>{onRevise(text);setEditing(false);}}>Apply source correction</button></div></div>:<><p className={styles.sourceText}>{source.text}</p><button className={styles.textAction} onClick={()=>{setText(source.text);setEditing(true);}}><History size={15}/> Edit source / correction</button></>}
    <div className={styles.rule}/>
    <label className={styles.stack}>Critical information<textarea rows={2} maxLength={2000} value={facts} onChange={e=>setFacts(e.target.value)} placeholder="Names, dates, amounts, qualifications…"/></label>
    <button className={styles.secondary} disabled={editing||!facts.trim()||(source.confirmed&&source.facts===facts)} onClick={()=>onConfirm(facts.trim())}><Check size={16}/> Confirm source claims</button>
    <p className={styles.hint}>Manual confirmation. This does not fact-check the underlying reporting.</p>
  </section>;
}

function EditionEditor({source,edition,onUpdate}:{source:Source;edition:Edition;onUpdate:(update:(old:Edition)=>Edition)=>void}) {
  const [draft,setDraft]=useState(edition.script);
  const [reviewer,setReviewer]=useState(edition.reviewer);
  const [notes,setNotes]=useState(edition.notes);
  const [heard,setHeard]=useState(false);
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState("");
  const status=editionStatus(source,edition);
  const saved=draft===edition.script&&edition.sourceRevision===source.revision;
  const canReview=saved&&source.confirmed&&Boolean(edition.recording&&edition.hash)&&heard&&reviewer.trim().length>=2;
  async function upload(file:File) {
    setError(""); if(!saved||!edition.script.trim())return;
    if(!file.type.startsWith("audio/")&&!/\.(wav|mp3|ogg|m4a|flac)$/i.test(file.name)){setError("Choose an audio file.");return;}
    if(file.size===0||file.size>16*1024*1024){setError("Choose a nonempty recording under 16 MiB.");return;}
    setBusy(true);
    try{
      const digest=await crypto.subtle.digest("SHA-256",await file.arrayBuffer());
      const hash=Array.from(new Uint8Array(digest),n=>n.toString(16).padStart(2,"0")).join("");
      onUpdate(old=>old.script===edition.script&&old.sourceRevision===edition.sourceRevision?{...clearReview(old),recording:file,hash,transcript:""}:old);
      setHeard(false);setNotes("");
    }catch{setError("Could not hash this recording. Use HTTPS or localhost and try again.");}finally{setBusy(false);}
  }
  function review(verdict:Verdict) {
    if(!canReview)return;
    onUpdate(old=>({...old,verdict,reviewer:reviewer.trim(),notes:notes.trim(),reviewedAt:new Date().toISOString()}));
  }
  return <section className={styles.panel}>
    <div className={styles.panelHead}><div><p className={styles.eyebrow}>{LANGUAGES.find(l=>l.code===edition.language)?.label} · SOURCE REV {edition.sourceRevision}</p><h2>Language edition</h2></div><State status={status}/></div>
    {status==="Outdated"&&<div className={styles.warning}><AlertCircle size={17}/> Source changed. Update the script and attach new audio before reviewing again. The old recording is still viewable until the script is updated.</div>}
    <label className={styles.stack}>Narration script<textarea value={draft} rows={4} maxLength={4000} onChange={e=>{setDraft(e.target.value);setHeard(false);}} placeholder="Enter an editor-reviewed translation or narration…"/></label>
    <div className={styles.actions}><button className={styles.primary} disabled={busy||!draft.trim()||saved} onClick={()=>{onUpdate(old=>replaceScript(old,draft,source.revision));setHeard(false);setNotes("");}}>Save script for rev {source.revision}</button><Link href="/studio" target="_blank" rel="noreferrer" className={styles.secondary}><Mic size={15}/> Voice studio <ChevronRight size={15}/></Link></div>
    <p className={styles.hint}>Automatic translation and single-segment narration are not connected here yet. Use the existing controlled generation studio or attach authorized recordings.</p>
    <div className={styles.audioDesk}>
      <div className={styles.panelHead}><div><p className={styles.eyebrow}>RECORDING</p><h3>{edition.recording?edition.recording.name:"No audio attached"}</h3></div><AudioWaveform size={23}/></div>
      {edition.recording&&<><AudioPlayer file={edition.recording}/><p className={styles.hash}>SHA-256 {edition.hash}</p></>}
      <label className={styles.upload}><Upload size={16}/> {busy?"Checking recording…":edition.recording?"Replace recording":"Attach recording"}<input aria-label="Attach narration recording" type="file" accept="audio/*,.wav,.mp3,.m4a,.flac,.ogg" disabled={busy||!saved||!edition.script.trim()} onChange={e=>{const f=e.target.files?.[0];if(f)void upload(f);e.currentTarget.value="";}}/></label>
      {!saved&&<p className={styles.hint}>Save the current script first.</p>}
    </div>
    {error&&<p role="alert" className={styles.warning}>{error}</p>}
    <label className={styles.stack}>Transcript (optional screening context)<textarea rows={2} value={edition.transcript} disabled={!edition.recording||!saved} onChange={e=>{const transcript=e.target.value;onUpdate(old=>({...clearReview(old),transcript}));setHeard(false);}} placeholder="Paste a transcript; it is not a verified verdict."/></label>
    <div className={styles.rule}/>
    <h3>Human editorial review</h3>
    <label className={styles.stack}>Reviewer name<input value={reviewer} onChange={e=>setReviewer(e.target.value)} placeholder="Name of the listener" maxLength={100}/></label>
    <label className={styles.stack}>Review notes<textarea rows={2} value={notes} onChange={e=>setNotes(e.target.value)} placeholder="Describe what was heard, including any uncertainty."/></label>
    <label className={styles.check}><input type="checkbox" checked={heard} disabled={!saved||!edition.recording||!source.confirmed} onChange={e=>setHeard(e.target.checked)}/> I listened to the actual recording and compared it with the approved source and script.</label>
    <div className={styles.actions}><button disabled={!canReview} onClick={()=>review("match")} className={styles.primary}><Check size={15}/> Approve audio</button><button disabled={!canReview} onClick={()=>review("mismatch")} className={styles.secondary}>Flag discrepancy</button><button disabled={!canReview} onClick={()=>review("uncertain")} className={styles.secondary}>Uncertain</button></div>
    {edition.reviewedAt&&<p className={styles.hint}>Recorded decision: {edition.verdict} · {edition.reviewer} · {new Date(edition.reviewedAt).toLocaleString("en-IN")}</p>}
  </section>;
}

export function EditorialWorkspace() {
  const [story,setStory]=useState<Story|null>(null);
  const [importing,setImporting]=useState(false);
  const [selected,setSelected]=useState("S1");
  const [language,setLanguage]=useState<Language>("hi-IN");
  const [tab,setTab]=useState<"review"|"corrections"|"report">("review");
  useEffect(()=>{if(!story)return;const warn=(event:BeforeUnloadEvent)=>{event.preventDefault();};window.addEventListener("beforeunload",warn);return()=>window.removeEventListener("beforeunload",warn);},[story]);
  function start(next:Story){setStory(next);setSelected(next.segments[0].id);setLanguage(next.sourceLanguage==="hi-IN"?"en-IN":"hi-IN");setTab("review");setImporting(false);}
  function replace(next:Story){if(story&&!window.confirm("Replace this session? Export the current report first if you need it."))return;start(next);}
  const source=story?.segments.find(s=>s.id===selected);
  const edition=story?.editions.find(e=>e.sourceId===selected&&e.language===language);
  const statuses=story?.editions.map(e=>editionStatus(story.segments.find(s=>s.id===e.sourceId)!,e))??[];
  const approved=statuses.filter(s=>s==="Approved").length;
  const stale=statuses.filter(s=>s==="Outdated").length;
  return <AppShell><div className={styles.workspace}>
    <header className={styles.masthead}><div><p className={styles.eyebrow}>EDITORIAL WORKSPACE</p><h1>Newsroom<span>.</span></h1><p>Prepare, inspect and review multilingual news audio.</p></div><div className={styles.actions}><button className={styles.secondary} onClick={()=>replace(sampleStory())}>Load fictional example</button><button className={styles.primary} onClick={()=>setImporting(true)}><Plus size={17}/> Import story</button></div></header>
    <div className={styles.sessionNote}><ShieldCheck size={17}/><span>Session prototype · No automatic AI calls. Drafts and recordings stay in this page; export before leaving. Use sample or authorized content.</span></div>
    {importing&&<ImportPanel onImport={replace} onClose={()=>setImporting(false)}/>}
    {!story?<section className={styles.empty}><div className={styles.emptyIcon}><FileText size={35}/></div><h2>Start with the source.</h2><p>Import a story or explore the fictional Jaipur bulletin. Prepare versions, review recordings and see how a correction affects each edition.</p><div className={styles.actions}><button className={styles.primary} onClick={()=>start(sampleStory())}>Open example <ArrowRight size={16}/></button><button className={styles.secondary} onClick={()=>setImporting(true)}>Import your story</button></div></section>:<>
      <section className={styles.storyStrip}><div><p className={styles.eyebrow}>{story.fictional?"FICTIONAL DEMONSTRATION":"CURRENT SESSION"}</p><h2>{story.title}</h2></div><div className={styles.metrics}><div><strong>{story.segments.length}</strong><span>Source segments</span></div><div><strong>{approved}/{statuses.length}</strong><span>Audio approved</span></div><div><strong>{stale}</strong><span>Outdated editions</span></div></div></section>
      <nav className={styles.tabs} aria-label="Editorial views">{([{id:"review",label:"Story & audio",icon:Languages},{id:"corrections",label:"Corrections",icon:History},{id:"report",label:"Evidence",icon:ShieldCheck}] as const).map(({id,label,icon:Icon})=><button key={id} aria-pressed={tab===id} onClick={()=>setTab(id)}><Icon size={17}/>{label}{id==="corrections"&&stale>0&&<span className={styles.count}>{stale}</span>}</button>)}</nav>
      {tab==="review"&&source&&edition&&<div className={styles.reviewGrid}>
        <aside className={styles.segmentList}><h2>Story segments</h2>{story.segments.map(s=><button key={s.id} aria-pressed={selected===s.id} onClick={()=>setSelected(s.id)}><span>{s.id} · REV {s.revision}</span><strong>{s.text}</strong>{s.confirmed?<small>Claims confirmed</small>:<small>Needs source review</small>}</button>)}<Link href="/labs/anatomy" className={styles.textAction}><AudioWaveform size={16}/> Acoustic inspector <ChevronRight size={15}/></Link></aside>
        <div className={styles.editorColumn}><SourceEditor key={source.id+":"+source.revision} source={source} onConfirm={facts=>setStory(old=>old?{...old,segments:old.segments.map(s=>s.id===source.id?{...s,confirmed:true,facts}:s),editions:old.editions.map(e=>e.sourceId===source.id&&source.facts!==facts?clearReview(e):e)}:old)} onRevise={text=>setStory(old=>old?revise(old,source.id,text,new Date().toISOString()):old)}/>
          <div className={styles.languageTabs} aria-label="Language editions">{LANGUAGES.map(l=><button key={l.code} aria-pressed={language===l.code} onClick={()=>setLanguage(l.code)}>{l.label}<span>{l.native}</span></button>)}</div>
          <EditionEditor key={source.id+":"+language+":"+source.revision} source={source} edition={edition} onUpdate={update=>setStory(old=>old?{...old,editions:old.editions.map(e=>e.sourceId===source.id&&e.language===language&&old.segments.find(s=>s.id===source.id)?.revision===source.revision?update(e):e)}:old)}/>
        </div>
        <aside className={styles.inspector}><div><p className={styles.eyebrow}>EDITION STATUS</p><h2>Source to speech</h2><p>{source.id} · revision {source.revision}</p></div>{LANGUAGES.map(l=>{const e=story.editions.find(e=>e.sourceId===source.id&&e.language===l.code)!;return <button key={l.code} onClick={()=>setLanguage(l.code)}><span>{l.label}</span><State status={editionStatus(source,e)}/></button>;})}<div className={styles.darkRule}/><p className={styles.eyebrow}>RESEARCH TOOLS</p><Link href="/studio">Controlled generation <ChevronRight size={16}/></Link><Link href="/labs/anatomy">Voice anatomy <ChevronRight size={16}/></Link><Link href="/labs/comparison">Compare recordings <ChevronRight size={16}/></Link><Link href="/labs/stress">Stress testing <ChevronRight size={16}/></Link></aside>
      </div>}
      {tab==="corrections"&&<section className={styles.panel}><div className={styles.panelHead}><div><h2>Correction desk</h2><p>Source revisions conservatively invalidate every language edition linked to the changed segment.</p></div>{story.fictional&&story.segments[0].text.includes("150 electric buses")&&<button className={styles.primary} onClick={()=>setStory(old=>old?revise(old,"S1","Jaipur will introduce 175 electric buses.",new Date().toISOString()):old)}>Apply fictional 150 → 175 correction</button>}</div>
        {!story.revisions.length&&<p className={styles.hint}>No source corrections in this session. Edit a source segment to see the affected editions here.</p>}
        {story.revisions.slice().reverse().map(r=><article key={r.sourceId+":"+r.revision} className={styles.correction}><p className={styles.eyebrow}>{r.sourceId} · REVISION {r.revision}</p><p><del>{r.previous}</del></p><p><strong>{r.next}</strong></p><div className={styles.actions}>{LANGUAGES.map(l=>{const e=story.editions.find(e=>e.sourceId===r.sourceId&&e.language===l.code)!;const s=story.segments.find(s=>s.id===r.sourceId)!;return <button key={l.code} className={styles.secondary} onClick={()=>{setSelected(r.sourceId);setLanguage(l.code);setTab("review");}}>{l.label} <State status={editionStatus(s,e)}/></button>;})}</div></article>)}
      </section>}
      {tab==="report"&&<section className={styles.panel}><div className={styles.panelHead}><div><h2>Editorial evidence</h2><p>Export source revisions, audio hashes, script versions and recorded decisions. Audio files are not embedded.</p></div><button className={styles.primary} onClick={()=>downloadJson(evidence(story),"shruti-editorial-evidence.json")}><Download size={16}/> Export JSON</button></div><div className={styles.tableWrap}><table><thead><tr><th>Segment</th><th>Language</th><th>Source revision</th><th>Review state</th><th>Reviewer</th></tr></thead><tbody>{story.editions.map(e=><tr key={e.sourceId+e.language}><td>{e.sourceId}</td><td>{LANGUAGES.find(l=>l.code===e.language)?.label}</td><td>{e.sourceRevision}</td><td><State status={editionStatus(story.segments.find(s=>s.id===e.sourceId)!,e)}/></td><td>{e.reviewer||"—"}</td></tr>)}</tbody></table></div></section>}
    </>}
  </div></AppShell>;
}
