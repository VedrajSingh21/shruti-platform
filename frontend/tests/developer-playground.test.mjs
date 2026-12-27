import {test} from "node:test";
import assert from "node:assert/strict";
import {OPERATIONS, bodySchema, examples, initialBody, options, prepare, resultLinks} from "../src/lib/developer-playground.ts";
const operation=(method,path)=>OPERATIONS.find(x=>x.method===method&&x.path==="/api/v1"+path);
const input={params:{},body:"{}",upload:null,workspace:"",rights:false,source:"uploaded",providerConfirmed:false};
const id="a".repeat(32);
test("Playground catalog and exact workspace-scoped encoded requests",()=>{
  assert.ok(OPERATIONS.length>=40);
  assert.ok(OPERATIONS.every(x=>/^\/api\/v1\//.test(x.path)&&["GET","POST"].includes(x.method)));
  let op=operation("GET","/studio/generations/{gid}");
  assert.throws(()=>prepare(op,{...input,params:{gid:"../../auth/logout"}}), /hexadecimal/);
  assert.throws(()=>prepare({...op,path:"https://example.invalid/"},input), /documented/);
  const req=prepare(op,{...input,params:{gid:id}});
  assert.equal(req.path,"/api/v1/studio/generations/"+id);
  assert.equal(options(req).credentials,"same-origin");
  assert.equal(options(req).redirect,"error");
  op=operation("GET","/studio/voices");
  const q=prepare(op,{...input,params:{model:"a&b=bad#fragment"}});
  assert.equal(q.path,"/api/v1/studio/voices?model=a%26b%3Dbad%23fragment");
});
test("Provider submissions require deliberate attestation and exact JSON",()=>{
  const op=operation("POST","/studio/generate");
  assert.equal(JSON.parse(initialBody(op)).permits_provider_processing,false);
  const body=JSON.stringify({script_id:id,version:2,idempotency_key:"test-fixed-123",permits_provider_processing:true,confirms_free_credits_and_no_billing:true});
  assert.throws(()=>prepare(op,{...input,body}),/Review the plan/);
  assert.throws(()=>prepare(op,{...input,providerConfirmed:true}),/attestation fields/);
  const req=prepare(op,{...input,body,providerConfirmed:true});
  const opts=options(req);
  assert.equal(opts.headers["X-Shruti-Request"],"1");
  assert.deepEqual(JSON.parse(opts.body),JSON.parse(body));
  assert.ok(bodySchema(op).required.includes("idempotency_key"));
  const snip=examples(req);
  assert.match(snip.curl,/--data-binary/);
  assert.match(snip.python,/json.loads/);
  assert.match(snip.python,/test-fixed-123/);
  assert.doesNotMatch(snip.python,/SARVAM_API_KEY/);
});
test("Multipart uses selected actual bytes, rights and matching example flags",()=>{
  const op=operation("POST","/audio/upload");
  const file=new File(["test bytes"],"test.wav",{type:"audio/wav"});
  const modified={...input,workspace:id,upload:file};
  assert.throws(()=>prepare(op,modified),/rights/);
  const req=prepare(op,{...modified,rights:true});
  const opts=options(req);
  assert.equal(opts.headers["Content-Type"],undefined);
  assert.equal(opts.body.get("file").size,file.size);
  assert.equal(opts.body.get("workspace_id"),id);
  assert.match(examples(req).curl,/--form-string 'rights_confirmed=true'/);
  assert.match(examples(req).python,/files=\{"file": audio\}/);
});
test("Only actual returned identifiers become resource links",()=>{
  const op=operation("GET","/studio/generations/{gid}");
  const audio="b".repeat(32), job="c".repeat(32);
  const links=resultLinks(op,{id,assembled_asset:audio,parts:[{audio_asset:"https://attacker.invalid/",job:{id:job}}]});
  assert.deepEqual(links.map(x=>x.url),[
    "/api/v1/studio/generations/"+id,
    "/api/v1/audio/"+audio,
    "/api/v1/audio/"+audio+"/download",
    "/api/v1/jobs/"+job,
  ]);
});

test("Agent requests create drafts and observe jobs, never bypass exact approvals",()=>{
  const op=operation("POST","/agent/sessions/{sid}/messages");
  assert.ok(op);
  assert.equal(op.provider,false);
  assert.equal(operation("POST","/agent/operations/{oid}/approve"),undefined);
  assert.equal(operation("POST","/agent/operations/{oid}/cancel"),undefined);
  assert.equal(operation("POST","/newsroom/stories/{sid}/production-releases"),undefined);
  const body=JSON.stringify({instruction:"Find audio assets",planner:"local",calls:[{tool:"find_audio_assets",arguments:{}}]});
  const req=prepare(op,{...input,params:{sid:id},body});
  assert.deepEqual(JSON.parse(options(req).body),JSON.parse(body));
  assert.equal(req.path,"/api/v1/agent/sessions/"+id+"/messages");
  const job="b".repeat(32), asset="c".repeat(32), oid="d".repeat(32);
  const links=resultLinks(op,{operations:[{id:oid,output:{job_ids:[job],artifacts:[
    {kind:"audio",id:asset,url:"https://untrusted.invalid"},
    {kind:"__proto__",id:asset,url:"https://untrusted.invalid"}
  ]}}]},req.path);
  assert.deepEqual(links.map(x=>x.url),[
    "/api/v1/jobs/"+job,
    "/api/v1/audio/"+asset,
    "/api/v1/audio/"+asset+"/download",
    "/api/v1/agent/sessions/"+id,
    "/api/v1/agent/sessions/"+id+"/operations",
    "/hub/editorial-agent",
  ]);
});

test("Edition jobs keep provider gates, export creation uses real OpenAPI fields",()=>{
  for(const path of ["/newsroom/editions/{eid}/generate","/newsroom/editions/{eid}/verify"]){
    const op=operation("POST",path);
    assert.equal(op.provider,true);
    assert.equal(JSON.parse(initialBody(op)).permits_provider_processing,false);
    assert.throws(()=>prepare(op,{...input,params:{eid:id}}),/Review the plan/);
    assert.throws(()=>prepare(op,{...input,params:{eid:id},providerConfirmed:true}),/attestation fields/);
  }
  const op=operation("POST","/exports");
  assert.ok(op);
  const body=JSON.stringify({kind:"audio",resource_id:id,format:"original"});
  const req=prepare(op,{...input,body});
  assert.equal(req.path,"/api/v1/exports");
  assert.deepEqual(JSON.parse(options(req).body),JSON.parse(body));
  const links=resultLinks(op,{id,download_url:"https://untrusted.invalid"});
  assert.deepEqual(links.map(x=>x.url),["/api/v1/exports/"+id,"/api/v1/exports/"+id+"/download"]);
  assert.ok(operation("GET","/reports"));
  assert.ok(operation("GET","/jobs"));
  assert.ok(operation("GET","/usage"));
  assert.ok(operation("POST","/newsroom/stories/{sid}/production-release-plan"));
});
