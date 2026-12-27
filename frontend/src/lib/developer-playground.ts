import generated from "./developer-schema.json" with { type: "json" };

export type Schema = {
  type?: string; title?: string; description?: string; $ref?: string;
  properties?: Record<string, Schema>; required?: string[]; items?: Schema;
  anyOf?: Schema[]; allOf?: Schema[]; enum?: unknown[]; const?: unknown;
  default?: unknown; format?: string; [key: string]: unknown;
};
type Parameter = {name: string; in: string; required?: boolean; schema: Schema};
export type Operation = {method: "GET"|"POST"; path: string; title: string; description: string;
  provider: boolean; result: string|null; operationId: string; parameters: Parameter[];
  requestBody: {content: Record<string,{schema:Schema}>; required?: boolean}|null;
  responses: Record<string,unknown>;
};
export const OPERATIONS = generated.operations as Operation[];
export const API_VERSION = generated.apiVersion;
const schemas = generated.components.schemas as Record<string,Schema>;
const ID = /^[a-f0-9]{32}$/;
export const isId = (x:unknown):x is string => typeof x==="string" && ID.test(x);

export function resolve(schema:Schema):Schema {
  return schema.$ref ? schemas[schema.$ref.split("/").pop()||""] || schema : schema;
}
export function bodySchema(op:Operation):Schema|null {
  const content = op.requestBody?.content;
  const definition = content?.["application/json"]?.schema ?? content?.["multipart/form-data"]?.schema;
  return definition ? resolve(definition) : null;
}
export function isMultipart(op:Operation) {
  return Boolean(op.requestBody?.content["multipart/form-data"]);
}
export function expandSchema(schema:Schema, depth=0):Schema {
  const s=resolve(schema);
  if(depth>12)return s;
  return {...s,
    ...(s.properties?{properties:Object.fromEntries(Object.entries(s.properties).map(([k,v])=>[k,expandSchema(v,depth+1)]))}:{}),
    ...(s.items?{items:expandSchema(s.items,depth+1)}:{}),
    ...(s.anyOf?{anyOf:s.anyOf.map(v=>expandSchema(v,depth+1))}:{}),
    ...(s.allOf?{allOf:s.allOf.map(v=>expandSchema(v,depth+1))}:{}),
  };
}
// Blank structural fields aren't sample content and must be edited by the user.
// In particular never default a required true attestation to true.
function blank(schema:Schema):unknown {
  const s=resolve(schema);
  if(s.const===true || s.type==="boolean")return false;
  if(s.type==="object" || s.properties)return Object.fromEntries((s.required||[]).map(k=>[k,blank(s.properties?.[k]||{})]));
  if(s.type==="array")return [];
  if(s.type==="integer"||s.type==="number")return null;
  if(s.anyOf)return blank(s.anyOf[0]);
  return "";
}
export function initialBody(op:Operation) {
  const schema=bodySchema(op);
  return schema && !isMultipart(op) ? JSON.stringify(blank(schema),null,2):"";
}
export type Input={params:Record<string,string>; body:string; upload:File|null; workspace:string; rights:boolean; source:string; providerConfirmed:boolean};
export type Prepared={method:"GET"|"POST"; path:string; bodyText:string|null; form:{workspace_id:string;rights_confirmed:string;declared_source:string}|null; file:File|null};
export function prepare(op:Operation,input:Input, checkApproval=true):Prepared {
  // Untrusted IDs may not introduce alternative endpoints, encoded paths or URLs.
  if(!OPERATIONS.includes(op))throw Error("Choose a documented operation from the Playground.");
  let path=op.path;
  const query=new URLSearchParams();
  for(const p of op.parameters) {
    const value=input.params[p.name]?.trim()||"";
    if(p.required&&!value)throw Error("Enter required parameter: "+p.name);
    if(p.in==="path"){
      if(!isId(value))throw Error(p.name+" must be a 32-character lowercase hexadecimal resource ID.");
      path=path.replace("{"+p.name+"}",value);
    }else if(value&&p.in==="query")query.set(p.name,value);
  }
  if(path.includes("{")||!path.startsWith("/api/v1/")||path.includes(".."))throw Error("Invalid operation path.");
  const tail=query.toString();
  if(tail)path+="?"+tail;
  if(op.provider&&checkApproval&&!input.providerConfirmed)throw Error("Review the plan and confirm authorized provider processing and free credits first.");
  const prepared:Prepared={method:op.method,path,bodyText:null,form:null,file:null};
  if(isMultipart(op)){
    if(!isId(input.workspace))throw Error("Enter a workspace ID from Workspaces.");
    if(!input.upload)throw Error("Choose an actual local audio file.");
    if(!input.rights)throw Error("Confirm your rights to upload this recording.");
    prepared.form={workspace_id:input.workspace,rights_confirmed:"true",declared_source:input.source};
    prepared.file=input.upload;
  }else if(op.requestBody){
    let body:unknown;
    try{body=JSON.parse(input.body);}catch{throw Error("Request body must be valid JSON.");}
    if(body===null||typeof body!=="object"||Array.isArray(body))throw Error("Request body must be a JSON object.");
    const record=body as Record<string,unknown>;
    // Backend revalidates all attested fields and limits. Client never injects them.
    if(op.provider&&checkApproval&&(record.permits_provider_processing!==true||record.confirms_free_credits_and_no_billing!==true))throw Error("Set the exact provider and free-credit attestation fields to true only after verifying them.");
    prepared.bodyText=JSON.stringify(body);
  }
  return prepared;
}
export function options(req:Prepared, signal?:AbortSignal):RequestInit {
  const headers:Record<string,string>={};
  let body:BodyInit|undefined;
  if(req.method==="POST")headers["X-Shruti-Request"]="1";
  if(req.bodyText!==null){headers["Content-Type"]="application/json";body=req.bodyText;}
  if(req.form&&req.file){
    const form=new FormData();
    for(const [key,value] of Object.entries(req.form))form.set(key,value);
    form.set("file",req.file);body=form;
  }
  return {method:req.method,headers,body,cache:"no-store",credentials:"same-origin",redirect:"error",signal};
}
const shellQuote=(value:string)=>"'"+value.replaceAll("'","'\"'\"'")+"'";
export function examples(req:Prepared) {
  const lines=["# Bash: set SHRUTI_ORIGIN to the exact configured application origin.",
    '# SHRUTI_COOKIE_JAR is a private authenticated curl-format cookie jar, never a provider key.',
    'curl --include --noproxy "*" --request '+req.method+' --cookie "$SHRUTI_COOKIE_JAR"'];
  const args=['"${SHRUTI_ORIGIN}'+req.path+'"'];
  if(req.method==="POST")args.push('--header "Origin: $SHRUTI_ORIGIN"','--header "X-Shruti-Request: 1"');
  if(req.bodyText!==null)args.push('--header "Content-Type: application/json"',"--data-binary "+shellQuote(req.bodyText));
  if(req.form){for(const [k,v] of Object.entries(req.form))args.push("--form-string "+shellQuote(k+"="+v));args.push('--form "file=@${SHRUTI_AUDIO_FILE}"');}
  const curl=lines.slice(0,2).join("\n")+"\n"+[lines[2],...args].join(" \\\n  ");
  const python=["import os, json, httpx","from http.cookiejar import MozillaCookieJar", "from urllib.parse import urlsplit",
    "",'origin = os.environ["SHRUTI_ORIGIN"].rstrip("/")',
    'jar = MozillaCookieJar(os.environ["SHRUTI_COOKIE_JAR"])',
    'jar.load(ignore_discard=True)',
    '# Python cookiejar uses localhost.local internally for host-only localhost cookies.',
    'if urlsplit(origin).hostname == "localhost":',
    '    for cookie in list(jar):',
    '        if cookie.domain == "localhost" and not cookie.domain_specified:',
    '            jar.clear(cookie.domain, cookie.path, cookie.name)',
    '            cookie.domain = "localhost.local"',
    '            jar.set_cookie(cookie)',
    "headers = "+(req.method==="POST"?'{"Origin": origin, "X-Shruti-Request": "1"}':"{}"),
    "with httpx.Client(cookies=jar, timeout=120, follow_redirects=False, trust_env=False) as client:"];
  if(req.form)python.push('    with open(os.environ["SHRUTI_AUDIO_FILE"], "rb") as audio:',
    '        response = client.request('+JSON.stringify(req.method)+', origin + '+JSON.stringify(req.path)+', headers=headers, data=json.loads('+JSON.stringify(JSON.stringify(req.form))+'), files={"file": audio})');
  else python.push('    response = client.request('+JSON.stringify(req.method)+', origin + '+JSON.stringify(req.path)+', headers=headers'+(req.bodyText!==null?', json=json.loads('+JSON.stringify(req.bodyText)+')':"")+")");
  python.push('    print(response.status_code, response.headers.get("x-request-id"))','    print(response.text)');
  return {curl,python:python.join("\n")};
}
export type ResultLink={label:string;url:string};
const roots:Record<string,string>={agent_session:"/agent/sessions/",dataset:"/hub/datasets/",job:"/jobs/",audio:"/audio/",script:"/studio/scripts/",generation:"/studio/generations/",transcription:"/transcription/jobs/",transcript:"/transcripts/",story:"/newsroom/stories/",edition:"/newsroom/editions/",analysis:"/anatomy/analyses/",comparison:"/comparison/",verification:"/verification/",suite:"/beta-lab/suites/",beta:"/beta-lab/runs/",export:"/exports/",release:"/releases/"};
export function resultLinks(op:Operation,value:unknown,requestPath?:string):ResultLink[]{
  const links:ResultLink[]=[];
  const add=(kind:string,id:unknown,suffix="",label=kind)=>{
    if(isId(id)&&Object.hasOwn(roots,kind)&&links.length<100){
      const url="/api/v1"+roots[kind]+id+suffix;
      if(!links.some(x=>x.url===url))links.push({label:label+" · "+id,url});
    }
  };
  // Build links from validated backend IDs and a fixed resource allowlist,
  // never from model-authored URLs or private provider response strings.
  const artifactKinds:Record<string,string>={language_edition:"edition",provider_job:"job",beta_run:"beta",release_plan:"story",verification_report:"verification"};
  const scan=(v:unknown,kind:string|null)=>{
    if(Array.isArray(v)){v.forEach(x=>scan(x,kind));return;}
    if(!v||typeof v!=="object")return;
    const r=v as Record<string,unknown>;
    if(kind&&isId(r.id)){
      add(kind,r.id);
      if(kind==="agent_session")add(kind,r.id,"/operations","Agent operation history");
      if(kind==="audio")add(kind,r.id,"/download","Download audio");
      if(kind==="comparison")add(kind,r.id,"/export","Comparison export");
      if(kind==="verification")add(kind,r.id,"/report","Verification report");
      if(kind==="export"||kind==="release")add(kind,r.id,"/download","Download artifact");
      if(kind==="beta"&&r.approved_at){add(kind,r.id,"/report","Beta report");add(kind,r.id,"/export","Beta evidence package");}
    }
    if(r.items)scan(r.items,kind);
    if(r.generations)scan(r.generations,"generation");
    for(const field of ["assembled_asset","audio_asset","asset_id"]){if(isId(r[field])){add("audio",r[field]);add("audio",r[field],"/download","Download audio");}}
    if(r.transcript_id)add("transcript",r.transcript_id);
    if(r.generation_id)add("generation",r.generation_id);
    if(r.job_id)add("job",r.job_id);
    if(r.job)scan(r.job,"job");
    if(r.artifact)scan(r.artifact,"export");
    if(kind==="agent_session"&&r.operations)scan(r.operations,"agent_plan");
    if(kind==="agent_plan"){
      if(r.operations)scan(r.operations,"agent_plan");
      if(Array.isArray(r.jobs))scan(r.jobs,"job");
      if(r.output&&typeof r.output==="object"){
        const output=r.output as Record<string,unknown>;
        if(Array.isArray(output.job_ids))output.job_ids.forEach(id=>add("job",id));
        if(Array.isArray(output.artifacts))output.artifacts.forEach(a=>{
          if(!a||typeof a!=="object")return;
          const artifact=a as Record<string,unknown>;
          if(typeof artifact.kind!=="string")return;
          const resource=Object.hasOwn(artifactKinds,artifact.kind)?artifactKinds[artifact.kind]:artifact.kind;
          if(Object.hasOwn(roots,resource))add(resource,artifact.id,artifact.kind==="verification_report"?"/report":"");
          if(resource==="audio")add("audio",artifact.id,"/download","Download audio");
        });
      }
    }
    if(r.parts)scan(r.parts,null);
    if(r.trials)scan(r.trials,null);
  };
  scan(value,op.result);
  if((op.result==="agent_session"||op.result==="agent_plan")&&value&&typeof value==="object"){
    const sid=requestPath?.match(/^\/api\/v1\/agent\/sessions\/([a-f0-9]{32})(?:\/|$)/)?.[1];
    if(sid){add("agent_session",sid);add("agent_session",sid,"/operations","Agent operation history");}
    links.push({label:"Open Editorial Agent to review and approve exact proposals",url:"/hub/editorial-agent"});
  }
  return links;
}
