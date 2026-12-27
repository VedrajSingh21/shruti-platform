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
