"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { audioURL, defaultAudioWorkspace, duration, uploadAudio, type LibraryAsset } from "@/lib/audio-library";
import { LibraryPicker } from "@/components/library-picker";
import { LibraryMicrophone } from "@/components/library-microphone";
import { Button } from "@/components/ui/primitives";

type ProfileBase = { id: string; name: string; language: string; speaker_description: string; purpose: string; version: number };
type Reference = { id: string; asset_id: string; checksum: string; display_name: string; version: number; duration_ms: number; sample_rate: number; channels: number; consent_documentation: string; language: string; recording_purpose: string; quality_notes: string; pronunciation_preferences: string };
type Distribution = { count: number; p10: number | null; median: number | null; p90: number | null };
type FormatSuggestion = {model:string;language:string;sample_rate:number;reference_median_native_hz:number;reason:string};
type Analysis = { production_format_suggestions?:FormatSuggestion[]; id: string; version: number; stale?: boolean; reference_recordings?: number; total_duration_ms?: number; speaking_rate_coverage?: number; truncated_event_lists?: number; recording_distributions?: Record<string, Distribution>; pause_region_duration_ms?: Distribution; candidate_breath_region_duration_ms?: Distribution; candidate_breath_region_rms_dbfs?: Distribution; notes?: string };
type Preset = { id: string; version: number; name: string; style: string; model: string; language: string; voice: string; pace: number; pitch: number; loudness: number; sample_rate: number };
type Profile = ProfileBase & { references: Reference[]; analyses: Analysis[]; presets: Preset[]; versions: { version: number; checksum: string; created_at: string }[]; comparisons: { id: string; report_id: string }[] };
type TranscriptChoice = { id:string; asset_id:string; title:string; current_version:number; kind:string };
type Model = { languages: string[]; voices: string[]; voice_languages?: Record<string, string>; pace?: number[]; pitch?: number[]; loudness?: number[]; sample_rates?: number[] };
const field = "w-full rounded-xl border border-[#D8CEC0] bg-[#FFFDFA] px-3 py-2 text-sm text-[#292923]";
const panel = "space-y-4 rounded-2xl border border-[#D8CEC0] bg-[#FFFDFA] p-5";
const defaults = { name: "", language: "hi-IN", speaker_description: "", purpose: "" };
const show = (d: number | null | undefined) => d == null ? "Not measured" : String(d);

export function VoiceProfileWorkspace() {
  const [items, setItems] = useState<ProfileBase[]>([]);
  const [profile, setProfile] = useState<Profile | null>(null);
  const [draft, setDraft] = useState(defaults);
  const [busy, setBusy] = useState(false), [error, setError] = useState("");
  const [consent, setConsent] = useState(""), [confirmed, setConfirmed] = useState(false);
  const [quality, setQuality] = useState(""), [pronunciation, setPronunciation] = useState("");
  const [candidate, setCandidate] = useState<LibraryAsset | null>(null);
  const [transcriptId, setTranscriptId] = useState(""), [transcriptVersion, setTranscriptVersion] = useState("1");
  const [transcripts,setTranscripts]=useState<TranscriptChoice[]>([]);
  const [referenceLanguage,setReferenceLanguage]=useState("hi-IN"), [referencePurpose,setReferencePurpose]=useState("");
  const [compareAsset, setCompareAsset] = useState<LibraryAsset | null>(null);
  const [checkedRefs, setCheckedRefs] = useState<string[]>([]);
  const [models, setModels] = useState<Record<string, Model>>({});
  const [preset,setPreset] = useState({ name:"", style:"News bulletin", model:"", language:"", voice:"", pace:1, pitch:0, loudness:1, sample_rate:16000 });
  const [revokeReason,setRevokeReason] = useState("");
  async function refresh() { setItems((await api<{items:ProfileBase[]}>("/profiles/reference")).items); }
  useEffect(() => {
    const abort = new AbortController();
    api<{items:ProfileBase[]}>("/profiles/reference",undefined,abort.signal).then(r=>setItems(r.items)).catch(e=>{if(!abort.signal.aborted)setError(e.message);});
    api<{models:Record<string,Model>}>("/profiles/reference/models",undefined,abort.signal).then(r=>setModels(r.models)).catch(e=>{if(!abort.signal.aborted)setError(e.message);});
    const id=new URLSearchParams(window.location.search).get("profile");
    if(id&&/^[a-f0-9]{32}$/.test(id)) {
      api<Profile>("/profiles/"+id,undefined,abort.signal).then(p=>{
        if(abort.signal.aborted||!Array.isArray(p.references))return;
        setProfile(p);setDraft({name:p.name,language:p.language,speaker_description:p.speaker_description,purpose:p.purpose});
        setReferenceLanguage(p.language);setReferencePurpose(p.purpose);
      }).catch(e=>{if(!abort.signal.aborted)setError(e.message);});
    }
    return ()=>abort.abort();
  },[]);
  useEffect(()=>{
    if(!candidate)return;
    const abort=new AbortController();
    api<{items:TranscriptChoice[]}>("/transcripts?limit=100",undefined,abort.signal).then(r=>setTranscripts(r.items.filter(t=>t.asset_id===candidate.id&&["provider_original","human_corrected"].includes(t.kind)))).catch(e=>{if(!abort.signal.aborted)setError(e.message);});
    return ()=>abort.abort();
  },[candidate]);
  function selectCandidate(a:LibraryAsset){setCandidate(a);setTranscripts([]);setTranscriptId("");setTranscriptVersion("1");}
  async function action(work:()=>Promise<void>){setBusy(true);setError("");try{await work();}catch(e){setError(e instanceof Error?e.message:"Request failed.");}finally{setBusy(false);}}
  const choose = (p: Profile) => {setProfile(p);setDraft({name:p.name,language:p.language,speaker_description:p.speaker_description,purpose:p.purpose});setCandidate(null);setCheckedRefs([]);setCompareAsset(null);setConsent("");setConfirmed(false);setReferenceLanguage(p.language);setReferencePurpose(p.purpose);};
  async function saveReference() {
    if(!profile || !candidate || !confirmed) return;
    setProfile(await api<Profile>("/profiles/"+profile.id+"/references",{
      asset_id:candidate.id, language:referenceLanguage, consent_documentation:consent,
      recording_purpose:referencePurpose, quality_notes:quality, pronunciation_preferences:pronunciation, confirms_speaker_consent:true,
      transcript_id:transcriptId.trim()||null, transcript_version:transcriptId.trim()?Number(transcriptVersion):null,
    }));
    setCandidate(null);setConsent("");setConfirmed(false);setQuality("");setPronunciation("");setTranscriptId("");
  }
  async function upload(files:File[], recorded:boolean) {
    if(!confirmed || consent.trim().length<12) throw Error("Document speaker consent before recording or uploading.");
    const r=await uploadAudio(files,await defaultAudioWorkspace(),"human_reference",recorded);
    if(!r.items.length) throw Error(r.errors[0]?.detail||"No recording uploaded.");
    selectCandidate(r.items[0]);
  }
  const current = profile?.analyses.find(a=>a.version===profile.version&&!a.stale);
  const spec=models[preset.model];
  const voices=spec?.voices.filter(v=>!spec.voice_languages||spec.voice_languages[v]===preset.language)||[];
  return <div className="space-y-5 text-[#292923]">
    <section className={panel}>
      <div className="flex flex-wrap justify-between gap-3"><div><h1 className="text-2xl font-semibold">Voice reference profiles</h1><p className="text-sm text-[#75492F]">Private, consented recordings for measured newsroom production references. Not voice cloning.</p></div><Link href="/hub/profiles/legacy" className="underline text-sm">Legacy profiles</Link></div>
      <select className={field} aria-label="Select reference profile" value={profile?.id||""} onChange={e=>{const id=e.target.value;if(!id){setProfile(null);setDraft(defaults);return;}void action(async()=>choose(await api<Profile>("/profiles/"+id)));}}>
        <option value="">Create a new profile</option>{items.map(p=><option key={p.id} value={p.id}>{p.name} · v{p.version}</option>)}
      </select>
      <div className="grid gap-3 sm:grid-cols-2">
        {(["name","language","speaker_description","purpose"] as const).map((key,i)=><label key={key} className="text-sm space-y-1"><span>{["Profile name","Language code","Speaker description","Recording purpose"][i]}</span><input className={field} value={draft[key]} onChange={e=>setDraft({...draft,[key]:e.target.value})}/></label>)}
      </div>
      <Button variant="primary" disabled={busy||!Object.values(draft).every(v=>v.trim())} onClick={()=>void action(async()=>{const saved=profile?await api<Profile>("/profiles/"+profile.id,{...draft,expected_version:profile.version},undefined,"PATCH"):await api<Profile>("/profiles/reference",draft);choose(saved);await refresh();})}>{profile?"Save new profile version":"Create private profile"}</Button>
      {profile&&<Button variant="outline" disabled={busy} onClick={()=>void action(async()=>{if(!window.confirm("Archive profile? Historical private evidence remains, but new reference comparison and preset reuse stop."))return;const r=await fetch("/api/v1/profiles/"+profile.id,{method:"DELETE",headers:{"X-Shruti-Request":"1"}});if(!r.ok)throw Error("Archive failed.");setProfile(null);setDraft(defaults);await refresh();})}>Archive profile</Button>}
    </section>
    {error&&<p role="alert" className="rounded-xl bg-[#EFE8DC] p-3 text-sm">{error}</p>}
    {busy&&<p role="status">Working with your private recordings…</p>}
    {profile&&<>
      <section className={panel}>
        <h2 className="font-semibold">Authorized reference recordings · v{profile.version}</h2>
        <label className="block text-sm">Document speaker consent<textarea value={consent} onChange={e=>setConsent(e.target.value)} className={field} placeholder="Describe who granted consent, scope and how it was recorded." /></label>
        <label className="flex gap-2 text-sm"><input type="checkbox" checked={confirmed} onChange={e=>setConfirmed(e.target.checked)}/>I confirm the speaker explicitly authorized this recording for reference profiling.</label>
        <div className="grid gap-3 sm:grid-cols-2"><label className="block text-sm">Reference language<input className={field} value={referenceLanguage} onChange={e=>setReferenceLanguage(e.target.value)}/></label><label className="block text-sm">Reference recording purpose<input className={field} value={referencePurpose} onChange={e=>setReferencePurpose(e.target.value)}/></label></div>
        <label className="block text-sm">Recording quality notes<input className={field} value={quality} onChange={e=>setQuality(e.target.value)}/></label>
        <label className="block text-sm">Documented pronunciation preferences<textarea className={field} value={pronunciation} onChange={e=>setPronunciation(e.target.value)}/></label>
        <LibraryPicker label="Choose an authorized human reference" onSelect={a=>{if(a.declared_source!=="human_reference") throw Error("Choose a library recording declared as a human reference.");selectCandidate(a);}} disabled={busy}/>
        <label className="block text-sm">Upload your authorized speech<input type="file" accept="audio/*,video/mp4,video/quicktime" disabled={busy||!confirmed||consent.trim().length<12} onChange={e=>{const file=e.target.files?.[0];if(file)void action(()=>upload([file],false));}} className={field}/></label>
        <LibraryMicrophone disabled={busy||!confirmed||consent.trim().length<12} maxSeconds={60} maxBytes={16*1024*1024} onSave={f=>upload([f],true)}/>
        {candidate&&<div className="space-y-2 rounded-xl border p-3"><p>{candidate.display_name} · version {candidate.version} · {duration(candidate.duration_ms)}</p><audio controls src={audioURL(candidate.id)} className="w-full"/><label className="text-sm">Optional exact transcript (speaking rate)<select className={field} value={transcriptId} onChange={e=>{setTranscriptId(e.target.value);setTranscriptVersion(String(transcripts.find(t=>t.id===e.target.value)?.current_version||1));}}><option value="">No transcript — rate unavailable</option>{transcripts.map(t=><option key={t.id} value={t.id}>{t.title} · v{t.current_version}</option>)}</select></label><Button disabled={busy||!confirmed||consent.trim().length<12||!referenceLanguage.trim()||!referencePurpose.trim()} variant="primary" onClick={()=>void action(saveReference)}>Attach consented reference</Button></div>}
        {profile.references.length===0&&<p className="text-sm">No references yet. Add actual recordings to begin.</p>}
        {profile.references.map(r=><div key={r.id} className="space-y-2 rounded-xl border border-[#D8CEC0] p-3"><div className="flex flex-wrap justify-between"><strong>{r.display_name}</strong><span className="text-xs">v{r.version} · {duration(r.duration_ms)} · {r.sample_rate} Hz · {r.channels} ch</span></div><audio controls preload="none" className="w-full" src={audioURL(r.asset_id)}/><p className="break-all text-xs">SHA-256 {r.checksum}</p><p className="text-sm">Consent: {r.consent_documentation}</p>{r.quality_notes&&<p className="text-sm">Quality: {r.quality_notes}</p>}{r.pronunciation_preferences&&<p className="text-sm">Pronunciation: {r.pronunciation_preferences}</p>}<label className="flex gap-2 text-sm"><input type="checkbox" checked={checkedRefs.includes(r.id)} onChange={e=>setCheckedRefs(prev=>e.target.checked?[...prev,r.id]:prev.filter(x=>x!==r.id))}/>Use in comparison</label><Button variant="outline" disabled={busy||!revokeReason.trim()} onClick={()=>void action(async()=>{if(!window.confirm("Revoke consent for this reference?"))return;setProfile(await api<Profile>("/profiles/"+profile.id+"/references/"+r.id+"/revoke",{reason:revokeReason}));setCheckedRefs(x=>x.filter(y=>y!==r.id));setRevokeReason("");})}>Revoke reference consent</Button></div>)}
        {!!profile.references.length&&<label className="block text-sm">Reason for consent revocation<input className={field} value={revokeReason} onChange={e=>setRevokeReason(e.target.value)}/></label>}
      </section>
      <section className={panel}>
        <h2 className="font-semibold">Measured reference coverage</h2>
        <Button variant="primary" disabled={busy||!profile.references.length} onClick={()=>void action(async()=>{await api("/profiles/"+profile.id+"/analyze",{});setProfile(await api<Profile>("/profiles/"+profile.id));})}>Analyze actual recordings</Button>
        {!current&&<p className="text-sm">No analysis for this exact profile version.</p>}
        {current&&<><p className="text-sm">{current.reference_recordings} recordings · {duration(current.total_duration_ms||0)} total · {current.speaking_rate_coverage} with transcript-derived speaking rates.</p><div className="overflow-x-auto"><table className="w-full text-sm"><thead><tr><th className="text-left">Measurement</th><th>Count</th><th>P10</th><th>Median</th><th>P90</th></tr></thead><tbody>{Object.entries({...current.recording_distributions,pause_region_duration_ms:current.pause_region_duration_ms,candidate_breath_region_duration_ms:current.candidate_breath_region_duration_ms,candidate_breath_region_rms_dbfs:current.candidate_breath_region_rms_dbfs}).filter(([,v])=>v).map(([k,v])=><tr className="border-t border-[#D8CEC0]" key={k}><td className="py-2">{k.replaceAll("_"," ")}</td><td className="text-center">{v?.count}</td><td className="text-center">{show(v?.p10)}</td><td className="text-center">{show(v?.median)}</td><td className="text-center">{show(v?.p90)}</td></tr>)}</tbody></table></div><p className="text-xs">{current.notes}</p>{!!current.truncated_event_lists&&<p className="text-xs">Region distributions cover displayed events only ({current.truncated_event_lists} truncated lists).</p>}</>}
      </section>
      <section className={panel}><h2 className="font-semibold">Reusable production presets</h2><p className="text-sm">Choose confirmed provider settings. Reference measurements guide listening and style decisions, not voice cloning.</p>
        {current?.production_format_suggestions?.map(s=><p key={s.model} className="text-xs rounded-xl border border-[#D8CEC0] p-2">{s.model==="configured-preview"?"Configured private preview":s.model}: {s.sample_rate} Hz suggested from median native reference rate {s.reference_median_native_hz} Hz. {s.reason}</p>)}
        <div className="grid gap-3 sm:grid-cols-2"><label className="text-sm">Preset name<input className={field} value={preset.name} onChange={e=>setPreset({...preset,name:e.target.value})}/></label><label className="text-sm">Production style<input className={field} list="voice-styles" value={preset.style} onChange={e=>setPreset({...preset,style:e.target.value})}/><datalist id="voice-styles">{["News bulletin","Conversational explanation","Podcast","Formal journalism narration","Regional-language edition"].map(s=><option key={s} value={s}/>)}</datalist></label><label className="text-sm">Provider model<select className={field} value={preset.model} onChange={e=>{const model=e.target.value;const m=models[model];setPreset({...preset,model,language:m?.languages[0]||"",voice:m?.voices.find(v=>!m.voice_languages||m.voice_languages[v]===m.languages[0])||"",sample_rate:m?.sample_rates?.[0]||16000,pace:1,pitch:0,loudness:1});}}><option value="">Select supported model</option>{Object.keys(models).map(m=><option key={m} value={m}>{m==="configured-preview"?"Configured private preview":m}</option>)}</select></label><label className="text-sm">Language<select className={field} value={preset.language} onChange={e=>setPreset({...preset,language:e.target.value,voice:spec?.voices.find(v=>!spec.voice_languages||spec.voice_languages[v]===e.target.value)||""})}>{spec?.languages.map(l=><option key={l}>{l}</option>)}</select></label><label className="text-sm">Voice<select className={field} value={preset.voice} onChange={e=>setPreset({...preset,voice:e.target.value})}>{voices.map(v=><option key={v}>{v}</option>)}</select></label><label className="text-sm">Sample rate<select className={field} value={preset.sample_rate} onChange={e=>setPreset({...preset,sample_rate:Number(e.target.value)})}>{spec?.sample_rates?.map(v=><option key={v}>{v}</option>)}</select></label>{(["pace","pitch","loudness"] as const).filter(k=>spec?.[k]).map(k=><label key={k} className="text-sm">{k}<input type="number" className={field} min={spec?.[k]?.[0]} max={spec?.[k]?.[1]} step={0.1} value={preset[k]} onChange={e=>setPreset({...preset,[k]:Number(e.target.value)})}/></label>)}</div>
        <Button variant="primary" disabled={busy||!preset.name.trim()||!preset.voice} onClick={()=>void action(async()=>{await api("/profiles/"+profile.id+"/presets",preset);setProfile(await api<Profile>("/profiles/"+profile.id));})}>Save supported preset</Button>
        {profile.presets.map(p=><div key={p.id} className="rounded-xl border p-3 text-sm"><strong>{p.name}</strong> · {p.style} · {p.language} · {p.voice} {p.version===profile.version?<Link className="underline" href={"/studio?profile="+profile.id+"&preset="+p.id}>Apply in Voice Studio</Link>:<span> · Earlier version, create a fresh preset</span>}</div>)}
      </section>
      <section className={panel}><h2 className="font-semibold">Compare with reference audio</h2><p className="text-sm">Select one to three active recordings above, then choose new audio. No similarity score is inferred.</p><LibraryPicker label="Choose new recording" onSelect={setCompareAsset} disabled={busy}/>{compareAsset&&<audio controls src={audioURL(compareAsset.id)} className="w-full"/>}<Button variant="primary" disabled={busy||!compareAsset||checkedRefs.length<1||checkedRefs.length>3} onClick={()=>void action(async()=>{await api("/profiles/"+profile.id+"/compare",{asset_id:compareAsset?.id,reference_ids:checkedRefs});setProfile(await api<Profile>("/profiles/"+profile.id));})}>Create measurement comparison</Button>{profile.comparisons.map(c=><Link key={c.id} className="block underline text-sm" href={"/labs/comparison?report="+c.report_id}>Open saved comparison {c.report_id.slice(0,8)}</Link>)}</section>
      <section className={panel}><h2 className="font-semibold">Immutable profile version history</h2>{profile.versions.map(v=><p key={v.version} className="break-all text-xs">v{v.version} · {v.created_at} · SHA-256 {v.checksum}</p>)}</section>
    </>}
  </div>;
}
