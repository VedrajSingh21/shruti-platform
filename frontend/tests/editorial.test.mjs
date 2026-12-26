import { test } from "node:test";
import assert from "node:assert/strict";
import { sampleStory, revise, editionStatus, replaceScript, evidence } from "../src/lib/editorial.ts";
test("source revision invalidates only linked editions",()=>{
 const s=sampleStory(); const before=s.segments[1];
 const after=revise(s,"S1","Jaipur will introduce 175 electric buses.","2026-12-26T00:00:00Z");
 assert.equal(after.segments[0].revision,2);
 assert.equal(after.segments[0].facts,"");
 assert.equal(after.segments[0].confirmed,false);
 assert.equal(after.segments[1],before);
 assert.equal(after.editions.filter(e=>editionStatus(after.segments.find(x=>x.id===e.sourceId),e)==="Outdated").length,3);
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
 assert.equal(evidence(s).editions.length,9);
});
