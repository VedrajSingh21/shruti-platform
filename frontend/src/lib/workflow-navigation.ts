/** Only carry validated private resource IDs. Never allow an arbitrary redirect. */
export type StoryContext = {story:string;segment?:string;lang?:string;editorialTab?:"review"|"production"|"report"};
export function readStoryContext(params:URLSearchParams):StoryContext|null {
  const story=params.get("story");
  if(!story||!/^[a-f0-9]{32}$/.test(story))return null;
  const segment=params.get("segment"),lang=params.get("lang"),tab=params.get("editorialTab");
  return {story,segment:segment&&/^[a-zA-Z0-9_-]{1,64}$/.test(segment)?segment:undefined,lang:lang&&/^[a-z]{2,3}-[A-Z]{2}$/.test(lang)?lang:undefined,editorialTab:tab==="production"||tab==="report"?tab:"review"};
}
export function withStoryContext(path:string,context:StoryContext|null):string {
  if(!context||!path.startsWith("/")||path.startsWith("//"))return path;
  const [base,fragment]=path.split("#",2),[pathname,search]=base.split("?",2),params=new URLSearchParams(search||"");
  params.set("story",context.story);
  if(context.segment)params.set("segment",context.segment);
  if(context.lang)params.set("lang",context.lang);
  if(context.editorialTab)params.set("editorialTab",context.editorialTab);
  return pathname+"?"+params.toString()+(fragment?"#"+fragment:"");
}
export const storyReturn=(context:StoryContext)=>withStoryContext("/dashboard",context);
