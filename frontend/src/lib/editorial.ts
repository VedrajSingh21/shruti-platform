export const LANGUAGES = [
  { code: "hi-IN", label: "Hindi", native: "हिन्दी" },
  { code: "en-IN", label: "English", native: "English" },
  { code: "mr-IN", label: "Marathi", native: "मराठी" },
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
export function sampleStory(): Story {
  const story=makeStory("Jaipur municipal transport update","Jaipur will introduce 150 electric buses.\nThe project budget is ₹75 crore.\nThe first phase is scheduled for 4 March 2027.","en-IN",true);
  const translations:Record<string,Record<string,string>> = {
    "hi-IN":{"S1":"जयपुर में 150 इलेक्ट्रिक बसें शुरू की जाएँगी।","S2":"परियोजना का बजट 75 करोड़ रुपये है।","S3":"पहला चरण 4 मार्च 2027 को शुरू होना निर्धारित है।"},
    "mr-IN":{"S1":"जयपूरमध्ये 150 इलेक्ट्रिक बस सुरू करण्यात येणार आहेत.","S2":"प्रकल्पाचे अंदाजपत्रक 75 कोटी रुपये आहे.","S3":"पहिला टप्पा 4 मार्च 2027 रोजी सुरू होणार आहे."},
  };
  return {...story,segments:story.segments.map((s,i)=>({...s,facts:["150 electric buses","₹75 crore","4 March 2027"][i]})),editions:story.editions.map(e=>({...e,script:translations[e.language]?.[e.sourceId]??e.script}))};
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
