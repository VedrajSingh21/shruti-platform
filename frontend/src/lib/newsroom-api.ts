import { api } from "./api";
import { LANGUAGES, type Language } from "./editorial";

export type Claim = {key:string;kind:string;value:string;excerpt:string};
export type Segment = {key:string;text:string;claims:Claim[]};
export type Source = {version:number;checksum:string;approved:boolean;created:string;reason?:string;payload:{title:string;source_language:Language;segments:Segment[]}};
export type Variant = {id:string;segment_key:string;language:Language;version:number;source_version:number;checksum:string;stale:boolean;script_approval:unknown;latest_asset_id:string|null;payload:{text:string;bindings:Record<string,string>;screen:{blocking:boolean;results:{claim_key:string;status:string}[]};requested_delivery:{voice_label:string;pace:number;style:string}}};
export type Asset = {id:string;sha256:string;source_kind:"synthetic_narration"|"human_narration";modification_provenance?:{disclosure:string;versions:unknown[]}|null;screen:null|{id:string;transcript:string;provenance:"manual"|"imported_asr";result:{status:string}};review:null|{decision:string;reviewer:string;note:string;created:string;screen:string}};
export type EditionState = {segment_key:string;language:Language;state:string;asset_id:string|null;variant_id:string|null};
export type Story = {id:string;role:"owner"|"editor"|"reviewer";archived?:boolean;source:Source;target_languages:Language[];variants:Variant[];language_status:EditionState[];releases:{id:string;source_version:number;source_outdated:boolean}[]};
export type Summary = {id:string;title:string;role:string;archived?:boolean};
export type Correction = {id:string;segment_key:string;from_version:number;to_version:number;change_kind:string;current_language_states:Record<string,string>;is_latest_revision:boolean};
export type ReleasePlan = {ready:boolean;blockers:{state:string;segment_key?:string;language?:string}[];approval_checksum:string|null;manifest:unknown};
export type Proposal = {language:Language;status:string;approval_checksum?:string;reason?:string;proposal?:{script:{text:string}}};

const root = "/newsroom";
export const route = (id:string) => root+"/stories/"+id;
export const readStories = () => api<{items:Summary[];total:number}>(root+"/stories");
export const readStory = (id:string) => api<Story>(route(id));
export const readAsset = (id:string, aid:string) => api<Asset>(route(id)+"/assets/"+aid);
export const audioUrl = (id:string,aid:string) => "/api/v1"+route(id)+"/assets/"+aid+"/wav";
export const label = (lang:string) => LANGUAGES.find(l=>l.code===lang)?.label||lang;
export const statusLabel = (state:string) => ({
  approved:"Approved",stale_source:"Outdated",needs_source_approval:"Source unconfirmed",needs_script:"Needs script",needs_script_review:"Needs script review",
  needs_audio:"Needs audio",needs_transcript:"Needs review",needs_audio_review:"Needs review",needs_correction:"Discrepancy",unresolved:"Uncertain",
  evidence_integrity_problem:"Integrity problem",removed_from_current_source:"Removed"
}[state] || state);
export const claimLines = (claims:Claim[]) => claims.map(c=>[c.kind,c.value,c.excerpt].join(" | ")).join("\n");
const kinds = ["number","currency","date","time","name","location","organization","quote","qualification","other"];
export function parseClaims(lines:string, segment:Segment):Claim[]{
  const rows=lines.split("\n").filter(x=>x.trim());
  if(rows.length>20)throw Error("Use at most 20 claims per segment.");
  const used=new Set<string>();
  return rows.map((line,i)=>{
    const parts=line.split("|").map(x=>x.trim());
    if(parts.length!==3||!kinds.includes(parts[0])||!parts[1]||!parts[2])throw Error("Each claim needs kind | canonical value | exact source excerpt.");
    const [kind,value,excerpt]=parts;
    if(!segment.text.includes(excerpt))throw Error("Claim excerpt must appear in the source: "+excerpt);
    const old=segment.claims.find(c=>c.kind===kind&&c.excerpt===excerpt&&!used.has(c.key)) || segment.claims[i];
    let key=old&&!used.has(old.key)?old.key:segment.key+"_claim_"+(i+1);
    while(used.has(key)||segment.claims.some(c=>c.key===key&&c!==old))key+="_x";
    used.add(key);
    return {key,kind,value,excerpt};
  });
}
export const cleanSegments=(segments:Segment[])=>segments.map(s=>({key:s.key,text:s.text,claims:s.claims.map(c=>({key:c.key,kind:c.kind,value:c.value,excerpt:c.excerpt}))}));
