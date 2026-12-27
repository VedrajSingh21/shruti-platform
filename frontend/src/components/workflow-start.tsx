import Link from "next/link";
import { ArrowRight, AudioWaveform, FileText, FlaskConical, Headphones, Mic, ShieldCheck } from "lucide-react";

export function WorkflowStart({onStory,disableStory=false}:{onStory?:()=>void;disableStory?:boolean}) {
  const actionClass="group flex min-w-0 flex-col gap-2 rounded-lg border border-[#D8CEC0] bg-[#FFFDFA] p-4 text-left hover:border-[#986443] hover:bg-[#F5F0E7] focus-visible:ring-2 focus-visible:ring-[#75492F]";
  const actions=[
    {title:"Generate narration",detail:"Write your script and select a real supported voice.",href:"/studio",icon:Mic},
    {title:"Upload a recording",detail:"Import or record private audio to reuse in any tool.",href:"/library#upload",icon:Headphones},
    {title:"Verify an existing recording",detail:"Check a generated recording against its approved meaning, or use newsroom source review.",href:"/verification",icon:ShieldCheck},
    {title:"Run a voice experiment",detail:"Build an exact baseline and controlled test variants.",href:"/labs/beta",icon:FlaskConical},
  ];
  const storyContent=<><FileText aria-hidden="true" className="h-5 w-5 text-[#986443]"/><span className="font-semibold">Start a news story</span><span className="text-xs text-[#625A50]">Import an original source, confirm facts and prepare language editions.</span><ArrowRight aria-hidden="true" className="mt-auto h-4 w-4 text-[#75492F]"/></>;
  return <section className="rounded-xl border border-[#D8CEC0] bg-[#EFE8DC] p-4 sm:p-5" aria-label="Start a workflow">
    <div className="mb-3 flex flex-wrap items-end justify-between gap-2"><div><h2 className="font-serif-editorial text-2xl font-semibold">What are you working on?</h2><p className="text-sm text-[#625A50]">Start with your own article, script or recording. Everything stays empty until you create it.</p></div><Link href="/labs/anatomy" className="inline-flex items-center gap-2 text-sm text-[#75492F] underline"><AudioWaveform aria-hidden="true" className="h-4 w-4"/> Inspect and refine audio</Link></div>
    <div className="grid gap-2 sm:grid-cols-2 xl:grid-cols-5">{onStory?<button type="button" className={actionClass+" disabled:opacity-50"} disabled={disableStory} onClick={onStory}>{storyContent}</button>:<Link href="/dashboard?start=story" className={actionClass}>{storyContent}</Link>}{actions.map(({title,detail,href,icon:Icon})=><Link key={href} href={href} className={actionClass}><Icon aria-hidden="true" className="h-5 w-5 text-[#986443]"/><span className="font-semibold">{title}</span><span className="text-xs text-[#625A50]">{detail}</span><ArrowRight aria-hidden="true" className="mt-auto h-4 w-4 text-[#75492F]"/></Link>)}</div>
  </section>;
}
