export const LANGUAGES = [
  { code: "hi-IN", label: "Hindi", native: "हिन्दी" },
  { code: "en-IN", label: "English", native: "English" },
  { code: "mr-IN", label: "Marathi", native: "मराठी" },
  { code: "bn-IN", label: "Bengali", native: "বাংলা" },
  { code: "gu-IN", label: "Gujarati", native: "ગુજરાતી" },
  { code: "kn-IN", label: "Kannada", native: "ಕನ್ನಡ" },
  { code: "ml-IN", label: "Malayalam", native: "മലയാളം" },
  { code: "od-IN", label: "Odia", native: "ଓଡ଼ିଆ" },
  { code: "pa-IN", label: "Punjabi", native: "ਪੰਜਾਬੀ" },
  { code: "ta-IN", label: "Tamil", native: "தமிழ்" },
  { code: "te-IN", label: "Telugu", native: "తెలుగు" },
] as const;
export type Language = typeof LANGUAGES[number]["code"];
export type Verdict = "pending" | "match" | "mismatch" | "uncertain";
export type Source = { id: string; text: string; revision: number; facts: string; confirmed: boolean };
export type Edition = {
  sourceId: string; language: Language; script: string; sourceRevision: number;
  recording: File | null; hash: string; transcript: string; verdict: Verdict;
  reviewer: string; reviewedAt: string; notes: string;
};
export type Revision = { sourceId: string; previous: string; next: string; revision: number; at: string };
export type Story = { title: string; sourceLanguage: Language; fictional: boolean; segments: Source[]; editions: Edition[]; revisions: Revision[] };

export const emptyEdition = (source: Source, language: Language, script = ""): Edition => ({
  sourceId: source.id, language, script, sourceRevision: source.revision,
  recording: null, hash: "", transcript: "", verdict: "pending", reviewer: "", reviewedAt: "", notes: "",
});
export function makeStory(title: string, text: string, sourceLanguage: Language, fictional: boolean): Story {
  const segments = text.split(/\n+/).map(s=>s.trim()).filter(Boolean).map((text,index)=>({id:"S"+(index+1),text,revision:1,facts:"",confirmed:false}));
  return { title:title.trim(), sourceLanguage, fictional, segments, editions:segments.flatMap(s=>LANGUAGES.map(l=>emptyEdition(s,l.code,l.code===sourceLanguage?s.text:""))), revisions:[] };
}
export function revise(story:Story,id:string,text:string,at:string):Story {
  const previous=story.segments.find(s=>s.id===id);
  if(!previous || !text.trim() || previous.text===text.trim()) return story;
  const revision=previous.revision+1;
  return {...story,segments:story.segments.map(s=>s.id===id?{...s,text:text.trim(),revision,facts:"",confirmed:false}:s),
    revisions:[...story.revisions,{sourceId:id,previous:previous.text,next:text.trim(),revision,at}]};
}
export function clearReview(e:Edition):Edition {
  return {...e,verdict:"pending",reviewer:"",reviewedAt:"",notes:""};
}
export function editionStatus(source:Source,edition:Edition):"Outdated"|"Source unconfirmed"|"Needs script"|"Needs audio"|"Needs review"|"Approved"|"Discrepancy"|"Uncertain" {
  if(source.revision!==edition.sourceRevision)return "Outdated";
  if(!source.confirmed)return "Source unconfirmed";
  if(!edition.script.trim())return "Needs script";
  if(!edition.recording||!edition.hash)return "Needs audio";
  if(edition.verdict==="match"&&edition.reviewer.trim()&&edition.reviewedAt)return "Approved";
  if(edition.verdict==="mismatch")return "Discrepancy";
  if(edition.verdict==="uncertain")return "Uncertain";
  return "Needs review";
}
export function replaceScript(e:Edition,script:string,revision:number):Edition {
  if(e.script===script&&e.sourceRevision===revision)return e;
  return {...clearReview(e),script,sourceRevision:revision,recording:null,hash:"",transcript:""};
}
export function evidence(story:Story) {
  return { schema:"shruti-editorial-review-v1", exportedAt:new Date().toISOString(), scope:"Browser-session editorial record, not independent fact-checking or publication authorization", title:story.title, sourceLanguage:story.sourceLanguage, fictional:story.fictional,
    sources:story.segments, revisions:story.revisions,
    editions:story.editions.map(({recording,...e})=>({...e,recording:recording?{name:recording.name,size:recording.size,type:recording.type}:null,status:editionStatus(story.segments.find(s=>s.id===e.sourceId)!,{...e,recording})})) };
}
