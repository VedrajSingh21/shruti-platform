"use client";

import Link from "next/link";
import { ArrowRight, AudioWaveform, FileText, GitCompare, Languages, ShieldCheck, Headphones, BookOpen } from "lucide-react";
import { TopNavbar } from "@/components/top-navbar";
import { HeroBirdScene } from "@/components/hero-bird-scene";
import { WorkflowStart } from "@/components/workflow-start";
import { MynaLogo } from "@/components/myna-logo";

const stages = [
  { icon: FileText, title: "Start with the story", text: "Confirm the source, names, numbers and quotations before creating a voice edition." },
  { icon: Languages, title: "Create language editions", text: "Prepare narration scripts and work with the existing Sarvam voice studio." },
  { icon: Headphones, title: "Review what is heard", text: "Listen to each segment, inspect audio and record editorial decisions." },
  { icon: GitCompare, title: "Correct with confidence", text: "Identify affected language segments when the approved source changes." },
];

export function LandingExperience() {
  return <div className="min-h-screen bg-[#F5F0E7] text-[#292923]">
    <TopNavbar />
    <main>
      <section className="overflow-hidden border-b border-[#D8CEC0]">
        <div className="mx-auto grid max-w-[1440px] items-center px-6 py-12 lg:grid-cols-12 lg:px-14 lg:py-16">
          <div className="relative z-20 lg:col-span-6">
            <p className="mb-6 flex items-center gap-3 text-sm font-medium text-[#75492F]"><span className="h-5 w-[3px] bg-[#E4B343]"/>Voice AI for media &amp; journalism</p>
            <h1 className="font-serif-editorial text-[clamp(3rem,6.4vw,6rem)] font-semibold leading-[0.99] tracking-[-0.045em]">Every language.<br/>Every voice.<br/><span className="text-[#75492F]">The same facts.</span></h1>
            <p className="mt-6 max-w-lg text-[17px] leading-relaxed text-[#625A50]">Create multilingual news audio, review what is actually spoken, and keep every edition connected to the reporting behind it.</p>
            <div className="mt-8 flex flex-wrap gap-3">
              <Link href="/dashboard" className="inline-flex items-center gap-3 rounded-lg bg-[#75492F] px-5 py-3.5 font-medium text-white hover:bg-[#633D28]">Open newsroom <ArrowRight className="h-4 w-4"/></Link>
              <Link href="/labs/anatomy" className="inline-flex items-center gap-2 rounded-lg border border-[#9C8E7E] px-5 py-3.5 font-medium hover:bg-[#EFE8DC]">Inspect recordings <AudioWaveform className="h-4 w-4"/></Link>
            </div>
          </div>
          <div className="lg:col-span-6"><HeroBirdScene /></div>
        </div>
      </section>
      <div className="mx-auto max-w-[1440px] px-6 py-8 lg:px-14"><WorkflowStart/></div>
      <section id="workflow" className="border-b border-[#D8CEC0] bg-[#FFFDFA] scroll-mt-20">
        <div className="mx-auto max-w-[1440px] px-6 py-12 lg:px-14">
          <div className="mb-8 flex flex-wrap items-end justify-between gap-4">
            <div><h2 className="font-serif-editorial text-4xl font-semibold tracking-tight">From reporting to listening.</h2><p className="mt-2 text-[#625A50]">One story, a connected editorial workflow.</p></div>
            <Link href="/dashboard" className="flex items-center gap-2 text-sm font-semibold text-[#75492F] hover:underline">Try the workspace <ArrowRight className="h-4 w-4"/></Link>
          </div>
          <div className="grid gap-4 lg:grid-cols-2">
            <article className="rounded-xl border border-[#D8CEC0] bg-[#FFFDFA] p-6 space-y-4"><p className="text-xs font-semibold uppercase tracking-widest text-[#75492F]">Editorial correctness</p><h3 className="font-serif-editorial text-2xl font-semibold">Preserve what was reported.</h3><ol className="grid grid-cols-2 gap-3 text-sm text-[#625A50] sm:grid-cols-4">{stages.map(({icon:Icon,title,text})=><li key={title}><Icon aria-hidden="true" className="mb-3 h-6 w-6 text-[#986443]"/><strong className="block text-[#292923]">{title}</strong><p className="mt-1 text-xs">{text}</p></li>)}</ol><Link href="/dashboard" className="inline-flex gap-2 font-semibold text-[#75492F] underline">Open newsroom <ArrowRight className="h-4 w-4"/></Link></article>
            <article className="rounded-xl border border-[#D8CEC0] bg-[#FFFDFA] p-6 space-y-4"><p className="text-xs font-semibold uppercase tracking-widest text-[#75492F]">Acoustic production</p><h3 className="font-serif-editorial text-2xl font-semibold">Listen deeper to the recording.</h3><ol className="grid grid-cols-2 gap-3 text-sm text-[#625A50] sm:grid-cols-4">{[{icon:AudioWaveform,title:"Inspect",text:"Measure waveform, pitch, loudness and pause candidates."},{icon:GitCompare,title:"Compare",text:"Compare exact stored recordings, not generated scores."},{icon:Headphones,title:"Refine & listen",text:"Choose an interval, preview an actual edit and listen."},{icon:ShieldCheck,title:"Verify & save",text:"Retain versions, annotations and review evidence."}].map(({icon:Icon,title,text})=><li key={title}><Icon aria-hidden="true" className="mb-3 h-6 w-6 text-[#986443]"/><strong className="block text-[#292923]">{title}</strong><p className="mt-1 text-xs">{text}</p></li>)}</ol><Link href="/labs/anatomy" className="inline-flex gap-2 font-semibold text-[#75492F] underline">Open Voice Anatomy <ArrowRight className="h-4 w-4"/></Link></article>
          </div>
        </div>
      </section>
      <section className="bg-[#201F1B] text-[#F5F0E7]">
        <div className="mx-auto grid max-w-[1440px] gap-8 px-6 py-12 lg:grid-cols-2 lg:px-14">
          <div className="max-w-md">
            <ShieldCheck className="mb-5 h-8 w-8 text-[#E4B343]"/>
            <h2 className="font-serif-editorial text-4xl font-semibold leading-tight">A believable voice is not the same as verified speech.</h2>
            <p className="mt-4 leading-relaxed text-[#C5BDB0]">Keep the source, the recording and the human decision together. Automated transcripts are clues, not final verdicts.</p>
          </div>
          <div className="space-y-3 rounded-xl border border-[#48463E] p-5 sm:p-7">
            <div className="flex items-center justify-between gap-2"><span className="text-xs uppercase tracking-wider text-[#C5BDB0]">Editorial correction workflow</span><span className="rounded-full bg-[#E4B343]/15 px-2.5 py-1 text-xs text-[#E4B343]">Traceable review</span></div>
            <p className="font-serif-editorial text-2xl">When a source changes</p>
            <div className="flex items-center gap-4 border-y border-[#48463E] py-4"><span className="text-[#C5BDB0]">Prior source revision</span><ArrowRight className="h-4 w-4 text-[#E4B343]"/><span className="text-lg font-semibold text-[#E4B343]">New revision</span></div>
            {["Review changed source claims","Revise affected language scripts","Verify new audio before release"].map(step=><div key={step} className="flex items-center gap-3 border-b border-[#48463E] pb-2 text-sm"><AudioWaveform className="h-4 w-4 text-[#E4B343]"/><span className="flex-1">{step}</span></div>)}
            <p className="text-xs text-[#C5BDB0]">Process illustration only. Actual story, recordings and decisions appear in your private newsroom.</p>
          </div>
        </div>
      </section>
      <section className="mx-auto grid max-w-[1440px] gap-6 px-6 py-12 lg:grid-cols-2 lg:px-14">
        <div><h2 className="font-serif-editorial text-3xl font-semibold">Explore the science behind the voice.</h2><p className="mt-3 max-w-lg text-[#625A50]">Acoustic inspection and controlled speech experiments remain available for newsroom teams and researchers.</p></div>
        <div className="grid gap-3 sm:grid-cols-2">
          {[{icon:AudioWaveform,title:"Voice Anatomy",href:"/labs/anatomy"},{icon:BookOpen,title:"Research library",href:"/hub/datasets"}].map(({icon:Icon,title,href})=><Link key={href} href={href} className="flex items-center gap-3 rounded-xl border border-[#D8CEC0] bg-[#FFFDFA] p-5 font-semibold hover:border-[#986443]"><Icon className="h-5 w-5 text-[#986443]"/>{title}<ArrowRight className="ml-auto h-4 w-4"/></Link>)}
        </div>
      </section>
    </main>
    <footer className="border-t border-[#D8CEC0] bg-[#EFE8DC] px-6 py-8">
      <div className="mx-auto flex max-w-[1328px] flex-wrap items-center justify-between gap-5">
        <Link href="/" className="flex items-center gap-2 font-bold text-xl"><MynaLogo size={30}/>shruti.</Link>
        <nav aria-label="Footer" className="flex flex-wrap gap-6 text-sm text-[#625A50]"><Link href="/dashboard">Newsroom</Link><Link href="/docs">Documentation</Link><Link href="/hub/benchmarks">Benchmarks</Link><a href="https://github.com/VedrajSingh21/shruti-platform" target="_blank" rel="noreferrer">GitHub</a></nav>
        <p className="text-xs text-[#625A50]">Built for the Sarvam Year-End Hackathon.</p>
      </div>
    </footer>
  </div>;
}
