import { test } from "node:test";
import assert from "node:assert/strict";
import { LANGUAGES, makeStory, revise, editionStatus, replaceScript, evidence } from "../src/lib/editorial.ts";
function sampleStory() {
  const story=makeStory("Jaipur municipal transport update","Jaipur will introduce 150 electric buses.\nThe project budget is ₹75 crore.\nThe first phase is scheduled for 4 March 2027.","en-IN",true);
  const translations = {
    "hi-IN":{"S1":"जयपुर में 150 इलेक्ट्रिक बसें शुरू की जाएँगी।","S2":"परियोजना का बजट 75 करोड़ रुपये है।","S3":"पहला चरण 4 मार्च 2027 को शुरू होना निर्धारित है।"},
    "mr-IN":{"S1":"जयपूरमध्ये 150 इलेक्ट्रिक बस सुरू करण्यात येणार आहेत.","S2":"प्रकल्पाचे अंदाजपत्रक 75 कोटी रुपये आहे.","S3":"पहिला टप्पा 4 मार्च 2027 रोजी सुरू होणार आहे."},
  };
  return {...story,segments:story.segments.map((s,i)=>({...s,facts:["150 electric buses","₹75 crore","4 March 2027"][i]})),editions:story.editions.map(e=>({...e,script:translations[e.language]?.[e.sourceId]??e.script}))};
}

test("source revision invalidates only linked editions",()=>{
 const s=sampleStory(); const before=s.segments[1];
 const after=revise(s,"S1","Jaipur will introduce 175 electric buses.","2026-12-26T00:00:00Z");
 assert.equal(after.segments[0].revision,2);
 assert.equal(after.segments[0].facts,"");
 assert.equal(after.segments[0].confirmed,false);
 assert.equal(after.segments[1],before);
 assert.equal(after.editions.filter(e=>editionStatus(after.segments.find(x=>x.id===e.sourceId),e)==="Outdated").length,LANGUAGES.length);
 assert.equal(after.revisions.length,1);
});
test("script change drops stale media and review",()=>{
 const s=sampleStory(); const e={...s.editions[0],recording:new File(["audio"],"test.wav"),hash:"hash",verdict:"match",reviewer:"Editor",reviewedAt:"now"};
 const next=replaceScript(e,"Corrected script",2);
 assert.equal(next.recording,null); assert.equal(next.verdict,"pending"); assert.equal(next.hash,""); assert.equal(next.sourceRevision,2);
});
test("unconfirmed sources and missing audio are never approved",()=>{
 const s=sampleStory(); const e={...s.editions[0],verdict:"match",reviewer:"Editor",reviewedAt:"now"};
 assert.equal(editionStatus(s.segments[0],e),"Source unconfirmed");
 assert.equal(editionStatus({...s.segments[0],confirmed:true},e),"Needs audio");
 assert.equal(evidence(s).editions.length,3*LANGUAGES.length);
});
