import Link from "next/link";
import {type StoryContext,withStoryContext} from "@/lib/workflow-navigation";

type Props={asset?:string;measured:boolean;region?:{start:number;end:number};saved:boolean;annotations:number;context:StoryContext|null};
export function AcousticWorkflowGuide({asset,measured,region,saved,annotations,context}:Props){
  const link=(base:string)=>withStoryContext(base+(asset?"?asset="+asset:""),context);
  const regionLink=asset&&region?withStoryContext(`/refinement?asset=${asset}&start=${region.start}&end=${region.end}`,context):link("/refinement");
  const steps=[
    {name:"Select recording",status:asset?"Selected":"Choose audio",done:Boolean(asset),href:"#choose-recording",detail:"Own or authorized recording"},
    {name:"Inspect",status:measured?"Measured":"Run analysis",done:measured,href:measured?"#acoustic-measurements":"#choose-recording",detail:"Actual signal measurements"},
    {name:"Compare",status:"Open lab",done:false,href:link("/labs/comparison"),detail:"Select second real version"},
    {name:"Identify region",status:region?`${region.start}–${region.end} ms`:"Select interval",done:Boolean(region),href:measured?"#acoustic-timeline":"#choose-recording",detail:"Exact audible segment"},
    {name:"Refine",status:"If needed",done:false,href:regionLink,detail:"Preserve original; preview edit"},
    {name:"Listen",status:"Listen yourself",done:false,href:measured?"#acoustic-timeline":"#choose-recording",detail:"No automatic listening score"},
    {name:"Verify",status:annotations?`${annotations} annotations`:"Review evidence",done:false,href:measured?"#acoustic-annotations":"#choose-recording",detail:"Human review, not model proof"},
    {name:"Save",status:saved?"Experiment saved":"Save experiment",done:saved,href:measured?"#acoustic-annotations":"#choose-recording",detail:"Keep exact measured evidence"},
  ];
  return <section aria-label="Acoustic workflow progress" className="space-y-3 rounded-xl border border-[#D8CEC0] bg-[#FFFDFA] p-4 sm:p-5">
    <h2 className="font-serif-editorial text-2xl font-semibold">Recording-to-evidence workflow</h2><p className="text-sm text-[#625A50]" role="status">{!asset?"Next: select or upload an actual recording below.":!measured?"Next: run local acoustic analysis.":!region?"Next: compare with another recording or identify a region in the measured timeline.":"Next: listen to the selected region, then refine if needed, record human observations or save the measurement."}</p>
    <ol className="grid grid-cols-2 gap-2 sm:grid-cols-4 xl:grid-cols-8">{steps.map((s,i)=><li className="min-w-0" key={s.name}><Link href={s.href} className={`flex h-full min-w-0 flex-col gap-1 rounded-lg border p-2.5 text-xs hover:border-[#986443] ${s.done?"border-[#B8D0BD] bg-[#E4F1E8]":"border-[#D8CEC0] bg-[#F5F0E7]"}`}><strong>{i+1}. {s.name}</strong><span className={s.done?"font-medium text-[#245C43]":"font-medium text-[#75492F]"}>{s.status}</span><span className="text-[#625A50]">{s.detail}</span></Link></li>)}</ol>
    <p className="text-xs text-[#625A50]">Comparison, refinement and speech verification remain separate saved evidence. This guide does not infer listening, editing, or release approval from visiting a tool.</p>
  </section>;
}
