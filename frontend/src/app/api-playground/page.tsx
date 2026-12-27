"use client";

import { useState } from "react";
import { AppShell } from "@/components/app-shell";
import { Badge, Button, Card, SectionHeader, StatusNotice } from "@/components/ui/primitives";
import { API_VERSION, OPERATIONS, bodySchema, examples, expandSchema, initialBody, isMultipart, options, prepare, resultLinks, type Input, type Operation, type Prepared } from "@/lib/developer-playground";

const field = "w-full rounded-lg border border-[#9C8E7E] bg-[#FFFDFA] p-2.5 text-sm text-[#292923] focus:outline-[#75492F]";
type ResponseView = {operation:Operation; path:string; body:unknown; status:number; statusText:string; requestId:string; elapsed:number};
function blankInput(op:Operation):Input {
  return {params:{},body:initialBody(op),upload:null,workspace:"",rights:false,source:"uploaded",providerConfirmed:false};
}

export default function ApiPlaygroundPage() {
  const [selected,setSelected]=useState(0);
  const [filter,setFilter]=useState("");
  const [input,setInput]=useState<Input>(()=>blankInput(OPERATIONS[0]));
  const [lang,setLang]=useState<"curl"|"python">("python");
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState("");
  const [copyStatus,setCopyStatus]=useState("");
  const [response,setResponse]=useState<ResponseView|null>(null);
  const op=OPERATIONS[selected];
  const schema=bodySchema(op);
  const multipart=isMultipart(op);
  const visible=OPERATIONS.map((item,idx)=>({item,idx})).filter(({item})=>
    (item.method+" "+item.path+" "+item.title).toLowerCase().includes(filter.toLowerCase()));
  let prepared:Prepared|null=null;
  let snippetReason="";
  try{prepared=prepare(op,input);}catch(e){snippetReason=e instanceof Error?e.message:"Complete the request.";}
  const snippets=prepared?examples(prepared):null;
  const links=response&&response.status>=200&&response.status<300?resultLinks(response.operation,response.body,response.path):[];

  function change(fields:Partial<Input>){
    setInput(prev=>({...prev,...fields,providerConfirmed:fields.providerConfirmed??false}));
    setCopyStatus("");
  }
  function select(idx:number){
    if(busy)return;
    setSelected(idx);setInput(blankInput(OPERATIONS[idx]));setError("");setResponse(null);setCopyStatus("");
  }
  async function send(){
    if(busy)return;
    setError("");setResponse(null);
    let req:Prepared;
    try{req=prepare(op,input);}catch(e){setError(e instanceof Error?e.message:"Invalid request.");return;}
    setBusy(true);
    const t=performance.now();
    try{
      const r=await fetch(req.path,options(req,AbortSignal.timeout(120000)));
      const mime=r.headers.get("content-type")||"";
      let body:unknown;
      // The curated operations return JSON. Never reinterpret unexpected binary
      // content as text or render it as active HTML; use authorized download links.
      if(!mime || mime.includes("json") || mime.startsWith("text/")){
        const raw=await r.text();
        body=raw;
        if(mime.includes("json")){
          try{body=JSON.parse(raw);}catch{body=raw;}
        }
      }else{
        await r.body?.cancel();
        body="Response is not a text preview ("+mime+"). Use the relevant private artifact download endpoint.";
      }
      setResponse({operation:op,path:req.path,body,status:r.status,statusText:r.statusText,
        requestId:r.headers.get("x-request-id")||"",elapsed:Math.round(performance.now()-t)});
    }catch{
      setError("No HTTP response was received. Check server readiness and operation status before retrying. A submitted job might still be running.");
    }finally{setBusy(false);setInput(prev=>({...prev,providerConfirmed:false}));}
  }
  async function copy(){
    if(!snippets)return;
    try{await navigator.clipboard.writeText(snippets[lang]);setCopyStatus("Copied.");}
    catch{setCopyStatus("Clipboard unavailable. Select and copy the snippet manually.");}
  }

  return (
    <AppShell>
      <div className="space-y-6">
        <SectionHeader eyebrow="Developer Resources" title="API Playground"
          description="Execute real Shruti REST operations using the current signed-in workspace. View the exact HTTP response and retrieve actual artifacts." />
        <StatusNotice title={"FastAPI contract v"+API_VERSION}>
          Requests use this application’s same-origin API, never an arbitrary host. Sign in for private data. Provider actions require a reviewed request plan and free-credit confirmation; local request limits are not a provider balance. An HTTP 202 means the request was accepted, not that the job has completed. Agent requests can prepare or inspect proposals; use the dedicated Editorial Agent for exact approvals and cancellations.
        </StatusNotice>
        <div className="grid gap-5 lg:grid-cols-3">
          <Card className="p-3 space-y-3 min-w-0 lg:self-start">
            <label className="block text-xs font-semibold">Find an endpoint
              <input className={field+" mt-1"} value={filter} onChange={e=>setFilter(e.target.value)} placeholder="Filter by path or operation" />
            </label>
            <div className="max-h-[66vh] space-y-2 overflow-y-auto">
              {visible.map(({item,idx})=>(
                <button type="button" disabled={busy} key={item.operationId} onClick={()=>select(idx)}
                  aria-pressed={selected===idx}
                  className={"w-full rounded-xl border p-3 text-left cursor-pointer disabled:cursor-not-allowed "+(selected===idx?"border-[#292923] bg-[#FAF7F2]":"border-[#DED5C5] bg-white hover:bg-[#FAF7F2]")}>
                  <div className="flex flex-wrap gap-2 items-center"><Badge variant={item.provider?"warn":"gold"}>{item.method}</Badge><span className="text-sm font-semibold">{item.title}</span></div>
                  <div className="text-[11px] font-mono-num mt-1 break-all">{item.path}</div>
                </button>
              ))}
              {!visible.length&&<p className="p-2 text-xs">No matching endpoints.</p>}
            </div>
          </Card>
          <div className="space-y-5 min-w-0 lg:col-span-2">
            <Card className="p-5 space-y-4 min-w-0">
              <div><h2 className="text-lg font-semibold">{op.title}</h2>
                <div className="flex flex-wrap items-center gap-2 mt-2"><Badge variant={op.provider?"warn":"gold"}>{op.method}</Badge><code className="text-xs break-all">{op.path}</code></div>
                <p className="text-sm text-[#625A50] mt-2">{op.description}</p>
                <p className="text-xs text-[#625A50] mt-1 break-all">OpenAPI operation ID: {op.operationId}</p>
              </div>
              <form className="space-y-4" onSubmit={e=>{e.preventDefault();void send();}}>
                <fieldset disabled={busy} className="space-y-4 min-w-0">
                  {op.parameters.length>0&&<div className="space-y-2"><h3 className="font-semibold text-sm">Path and query parameters</h3>
                    {op.parameters.map(p=><label key={p.in+p.name} className="block text-xs font-medium">{p.name} · {p.in}{p.required?" · required":" · optional"}
                      <input className={field+" mt-1"} value={input.params[p.name]||""} onChange={e=>change({params:{...input.params,[p.name]:e.target.value}})} placeholder={p.schema.default!==undefined?String(p.schema.default):undefined} required={p.required}/>
                    </label>)}
                  </div>}
                  {multipart&&<div className="space-y-3"><h3 className="font-semibold text-sm">Multipart upload</h3>
                    <label className="block text-xs font-medium">Workspace ID<input className={field+" mt-1"} value={input.workspace} onChange={e=>change({workspace:e.target.value})} required/></label>
                    <label className="block text-xs font-medium">Audio file<input className={field+" mt-1"} type="file" accept="audio/*,video/mp4,video/quicktime,.wav,.flac,.m4a,.ogg,.mp3,.aac,.webm,.mov" onChange={e=>change({upload:e.target.files?.[0]||null})} required/></label>
                    <label className="block text-xs font-medium">Declared source<select className={field+" mt-1"} value={input.source} onChange={e=>change({source:e.target.value})}>
                      <option value="uploaded">Uploaded recording</option><option value="human_reference">Human reference</option><option value="ai_generated">AI-generated recording</option>
                    </select></label>
                    <label className="flex items-start gap-2 text-sm"><input className="mt-1" type="checkbox" checked={input.rights} onChange={e=>change({rights:e.target.checked})} required/>I have the rights and required consent to upload this recording.</label>
                  </div>}
                  {schema&&!multipart&&<label className="block text-sm font-semibold">JSON request body
                    <textarea className={field+" mt-1 min-h-48 font-mono-num text-xs"} value={input.body} onChange={e=>change({body:e.target.value})} spellCheck={false} required />
                    <span className="block mt-1 text-xs font-normal text-[#625A50]">Blank values are editable structural fields, not sample records. Supply real IDs, text and supported settings from your workspace.</span>
                  </label>}
                  {(schema||op.parameters.length>0)&&<details className="rounded-lg border border-[#DED5C5] p-3">
                    <summary className="text-sm font-medium cursor-pointer">OpenAPI request schema and constraints</summary>
                    <pre className="mt-2 max-h-80 overflow-auto whitespace-pre-wrap break-all text-xs">{JSON.stringify({parameters:op.parameters.map(p=>({...p,schema:expandSchema(p.schema)})),body:schema?expandSchema(schema):null},null,2)}</pre>
                  </details>}
                  {op.provider&&<label className="flex items-start gap-2 rounded-lg border border-[#E4B343] bg-[#FCEDD0] p-3 text-sm">
                    <input className="mt-1" type="checkbox" checked={input.providerConfirmed} onChange={e=>change({providerConfirmed:e.target.checked})} required/>
                    <span>I reviewed the exact inputs and planned request count, authorize provider processing, verified sufficient free credits with no billing liability, and attest all required review fields truthfully. Do not retry an uncertain submission with a new key.</span>
                  </label>}
                  <div className="text-xs text-[#625A50]">Documented response codes: {Object.keys(op.responses).join(", ")}. Authentication, validation, throttling and provider failures may also return other HTTP errors.</div>
                  <Button type="submit" disabled={!prepared||busy}>{busy?"Waiting for server…":"Send request"}</Button>
                  {!prepared&&<p className="text-xs text-[#625A50]">{snippetReason}</p>}
                </fieldset>
              </form>
              {error&&<p role="alert" className="rounded-lg bg-[#FBE8E9] p-3 text-sm text-[#A32E39]">{error}</p>}
            </Card>
            <Card className="p-5 space-y-4 min-w-0">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h2 className="font-semibold">Client snippet</h2>
                <div className="flex gap-2">
                  {(["python","curl"] as const).map(l=><Button key={l} size="sm" variant={lang===l?"primary":"outline"} aria-pressed={lang===l} onClick={()=>{setLang(l);setCopyStatus("");}}>{l==="python"?"Python":"cURL"}</Button>)}
                  <Button size="sm" variant="outline" disabled={!snippets} onClick={()=>void copy()}>Copy</Button>
                </div>
              </div>
              <p className="text-xs text-[#625A50]">Set the exact configured origin and a securely obtained, private cookie jar in your local shell. No session token or provider key is displayed. Snippets reflect the prepared parameters and body, including attestations. Keep private data and credentials out of shared logs.</p>
              {snippets?<pre className="overflow-auto max-h-96 rounded-lg border border-[#DED5C5] bg-[#292923] p-4 font-mono-num text-xs text-[#F5F0E7]">{snippets[lang]}</pre>:<p className="text-sm">Complete the required request fields to generate a snippet.</p>}
              {copyStatus&&<p role="status" className="text-xs">{copyStatus}</p>}
            </Card>
            <Card className="p-5 space-y-4 min-w-0">
              <h2 className="font-semibold">Actual HTTP response</h2>
              {!response?<p className="text-sm text-[#625A50]">{busy?"Request in progress.":"No request result yet."}</p>:<>
                <div className="flex flex-wrap items-center gap-2"><Badge variant={response.status>=400?"fail":response.status===202?"warn":"info"}>HTTP {response.status} {response.statusText}</Badge><span className="font-mono-num text-xs">{response.elapsed} ms</span></div>
                {response.status===202&&<p className="text-sm text-[#81521B]">Accepted. Retrieve the operation status; do not treat this as completed provider output.</p>}
                <p className="text-xs break-all">{response.operation.method} {response.path} · Request ID: {response.requestId||"not returned"}</p>
                <pre className="overflow-auto max-h-[35rem] rounded-lg border border-[#DED5C5] bg-[#292923] p-4 font-mono-num text-xs text-[#F5F0E7]" data-testid="playground-response">{typeof response.body==="string"?response.body:JSON.stringify(response.body,null,2)}</pre>
                {links.length>0&&<div><h3 className="text-sm font-semibold mb-2">Returned resource and artifact IDs</h3><ul className="space-y-2">{links.map(x=><li key={x.url}><a className="text-xs underline break-all text-[#75492F]" href={x.url} target="_blank" rel="noreferrer">{x.label}</a></li>)}</ul></div>}
              </>}
            </Card>
          </div>
        </div>
      </div>
    </AppShell>
  );
}
