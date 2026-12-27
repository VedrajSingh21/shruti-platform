"use client";

import Link from "next/link";
import React, { useEffect, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { CheckCircle2, Play, ShieldAlert } from "lucide-react";
import { LibraryPicker } from "@/components/library-picker";
import { inspectLibrary } from "@/lib/audio-library";
import HumanControl from "@/components/human-control";
import { AppShell } from "@/components/app-shell";
import {
  Badge,
  Button,
  Card,
  MetricTile,
  SectionHeader,
  StatusNotice,
} from "@/components/ui/primitives";
import { api,useCatalog,useWorkspace } from "@/lib/api";

type StressTab = "indian" | "breath" | "repeat" | "longform";

export default function VoiceStressLabPage() {
  const [tab, setTab] = useState<StressTab>("indian");
  const {data:catalog,error:catalogError}=useCatalog();
  const {data:workspace,error:workspaceError,refresh}=useWorkspace();
  const cases=catalog.cases;
  const [transcripts,setTranscripts]=useState<Record<string,string>>({});
  const [selected,setSelected]=useState<string[]>([]);

  const [runNotice, setRunNotice] = useState<string | null>(null);

  useEffect(() => {
    const syncHash = () => {
      const h = window.location.hash.replace("#", "") as StressTab;
      if (["indian", "breath", "repeat", "longform"].includes(h)) {
        setTab(h);
      }
    };
    syncHash();
    window.addEventListener("hashchange", syncHash);
    return () => window.removeEventListener("hashchange", syncHash);
  }, []);

  const runSuite=async()=>{try{const r=await api<{summary:string}>("/benchmarks/run",{benchmark_slug:"indian-speech-v1"});setRunNotice(r.summary);}catch(e){setRunNotice(e instanceof Error?e.message:"Unable to save.");}};
  const screenText=async(id:string)=>{if(!window.confirm("Confirm this is fictional text, not personal data or a verified speech result."))return;
    try{const r=await api<{screen:{status:string}}>("/benchmarks/screen",{case_id:id,transcript:transcripts[id]||"",fictional:true});setRunNotice("Written screen: "+r.screen.status+" (not speech evidence).");}
    catch(e){setRunNotice(e instanceof Error?e.message:"Screen failed.");}};
  const runLongform=async()=>{if(!window.confirm("Confirm selected recordings are contiguous chunks in the order you selected, with matching source and conditions."))return;try{const r=await api<{summary:string;longform:{duration_seconds:number;pitch_hz_per_minute:number|null}}>("/research/longform",{sample_ids:selected,contiguous_order_confirmed:true});setRunNotice(r.summary+" Duration "+r.longform.duration_seconds+"s; pitch drift "+(r.longform.pitch_hz_per_minute??"unresolved")+" Hz/min.");}catch(e){setRunNotice(e instanceof Error?e.message:"Long-form analysis failed.");}};
  const runSeries=async()=>{try{const r=await api<{summary:string}>("/stress",{sample_ids:selected});setRunNotice(r.summary);}catch(e){setRunNotice(e instanceof Error?e.message:"Series failed.");}};

  return (
    <AppShell>
      <div className="mb-4"><Link className="text-sm underline text-[#75492F]" href="/labs/beta">Open custom Beta Testing Lab</Link></div>
      <div className="space-y-6">
        <SectionHeader
          eyebrow="Pillar 03 • Controlled Testing"
          title="Voice Stress Lab"
          description="Prepare written benchmark drafts, inspect recordings for acoustic variability and open custom controlled tests in the Beta Testing Lab."
          actions={
            <Button
              variant="primary"
              size="sm"
              disabled={!cases.length||Boolean(workspaceError||catalogError)}
              onClick={runSuite}
            >
              <Play className="h-3.5 w-3.5" />
              Save benchmark draft (no synthesis)
            </Button>
          }
        />

        {(catalogError||workspaceError)&&<p role="alert" className="text-xs text-[#986443]">{catalogError||workspaceError}</p>}
        {runNotice && <StatusNotice title="Request result">{runNotice}</StatusNotice>}

        <Card className="p-4 space-y-2"><LibraryPicker label="Select library recording for Stress Lab" onSelect={async a=>{const r=await inspectLibrary(a.id);setSelected(p=>p.includes(r.id)?p:[...p,r.id]);refresh();}}/><p className="text-xs text-[#5C594F]">Select two or more saved recordings for acoustic variability analysis.</p><div className="flex flex-wrap gap-3 text-xs">{workspace.samples.map(a=><label key={a.id}><input type="checkbox" checked={selected.includes(a.id)} onChange={e=>setSelected(p=>e.target.checked?[...p,a.id]:p.filter(x=>x!==a.id))}/> {a.title}</label>)}</div><Button variant="outline" size="sm" disabled={selected.length<2} onClick={runSeries}>Analyze selected recordings</Button><Button variant="outline" size="sm" disabled={selected.length<2} onClick={runLongform}>Analyze ordered long-form chunks</Button></Card>
        <HumanControl samples={workspace.samples} cases={cases}/>
        {/* Mode Tabs */}
        <div className="flex flex-wrap gap-2 border-b border-[#292923]/10 pb-3">
          {[
            { id: "indian", label: "Indian Speech Reliability" },
            { id: "breath", label: "Breath & Pause Variability" },
            { id: "repeat", label: "5x Repeat Confirmation" },
            { id: "longform", label: "Long-Form Consistency" },
          ].map((item) => {
            const active = tab === item.id;
            return (
              <button
                key={item.id}
                onClick={() => setTab(item.id as StressTab)}
                className={`relative rounded-lg px-3.5 py-1.5 text-xs font-medium transition-colors cursor-pointer ${
                  active
                    ? "text-[#F5F0E7]"
                    : "bg-[#FAF7F2] text-[#5C594F] border border-[#292923]/10 hover:text-[#292923]"
                }`}
              >
                {active && (
                  <motion.span
                    layoutId="stress-tab"
                    transition={{ type: "spring", stiffness: 420, damping: 32 }}
                    className="absolute inset-0 -z-10 rounded-lg bg-[#292923]"
                  />
                )}
                {item.label}
              </button>
            );
          })}
        </div>

        <AnimatePresence mode="wait">
          <motion.div
            key={tab}
            initial={{ opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -6 }}
            transition={{ duration: 0.2 }}
          >

        {tab === "indian" && (
          <div className="space-y-5">
            <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
              <MetricTile
                label="Written protocol"
                value={catalogError?"Unavailable":cases.length?"Draft":"Loading…"}
                subtext="No measured speech findings"
                accent="myna"
              />
              <MetricTile
                label="Written test cases"
                value={`${cases.length}`}
                subtext="Fictional protocol inputs"
              />
              <MetricTile
                label="Provider results"
                value="Not evaluated here"
                subtext="Use Beta Testing Lab for actual recordings"
                accent="gold"
              />
              <MetricTile label="Listening results" value="See experiments" subtext="Human-reviewed stored evidence only"/>
            </div>

            <Card className="p-4">
              <div className="mb-3 flex items-center justify-between">
                <h2 className="text-sm font-semibold text-[#292923]">
                  Controlled Baseline vs Variant Cases
                </h2>
                <span className="text-xs text-[#7D796D]">
                  Written checks only; listening requires real clips.
                </span>
              </div>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b border-[#DED5C5] text-[#7D796D]">
                      <th className="py-2 pr-3 font-medium">ID</th>
                      <th className="py-2 pr-3 font-medium">Category</th>
                      <th className="py-2 pr-3 font-medium">Input & Expected</th>
                      <th className="py-2 pr-3 font-medium">Written transcript input</th>
                      <th className="py-2 pr-3 font-medium">Protocol state</th>
                      <th className="py-2 text-right font-medium">Written screening</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#EBE4D7]">
                    {cases.map((c) => (
                      <tr key={c.id} className="align-top">
                        <td className="font-mono-num py-3 pr-3 font-semibold text-[#986443]">
                          {c.id}
                        </td>
                        <td className="py-3 pr-3 text-[#5C594F]">{c.category}</td>
                        <td className="py-3 pr-3">
                          <p className="font-medium text-[#292923]">{c.inputText}</p>
                          <p className="font-mono-num mt-0.5 text-[11px] text-[#7D796D]">
                            Expected: {c.expectedSemantic}
                          </p>
                        </td>
                        <td className="py-3 pr-3 text-[#5C594F]">
                          <input aria-label={"Fictional transcript "+c.id} placeholder="Enter fictional transcript" value={transcripts[c.id]||""} onChange={e=>setTranscripts(p=>({...p,[c.id]:e.target.value}))} className="w-full rounded border border-[#DED5C5] p-2"/>
                        </td>
                        <td className="py-3 pr-3">
                          <Badge variant="neutral">Not evaluated</Badge>
                        </td>
                        <td className="py-3 text-right">
                          <Button
                            variant="secondary"
                            size="sm"
                            onClick={() => screenText(c.id)} disabled={!transcripts[c.id]?.trim()}
                          >
                            <CheckCircle2 className="h-3.5 w-3.5" />
                            Screen text
                          </Button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Card>
          </div>
        )}

        {tab === "breath" && (
          <Card className="p-5 space-y-3">
            <div className="flex items-center gap-2">
              <ShieldAlert className="h-4 w-4 text-[#986443]" />
              <h2 className="text-sm font-semibold text-[#292923]">
                Breath & Pause Variability Test Matrix
              </h2>
            </div>
            <p className="text-xs text-[#5C594F]">
              Proposed design: compare actual selected recordings above for pause duration and exploratory breath candidates. This panel is methodology, not results or a separate executable test.
            </p>
            <div className="grid gap-3 sm:grid-cols-3">
              {[
                {
                  title: "Sentence Length Sweep",
                  detail: "Compare 6-word vs 28-word prompts for breath insertion.",
                },
                {
                  title: "Punctuation Stress",
                  detail: "Measure pause duration across commas, full stops, and ellipses.",
                },
                {
                  title: "Repeated Breath Variance",
                  detail: "Check whether breath duration & RMS SD collapse across turns.",
                },
              ].map((card) => (
                <div
                  key={card.title}
                  className="rounded-lg border border-[#EBE4D7] bg-[#FFFFFF] p-3.5"
                >
                  <p className="text-xs font-semibold text-[#292923]">{card.title}</p>
                  <p className="mt-1 text-xs text-[#5C594F]">{card.detail}</p>
                </div>
              ))}
            </div>
          </Card>
        )}

        {tab === "repeat" && (
          <Card className="p-5 space-y-3">
            <h2 className="text-sm font-semibold text-[#292923]">
              5x Interleaved Repeat Confirmation Protocol
            </h2>
            <p className="text-xs text-[#5C594F]">
              For suspected pronunciation regressions, Shruti interleaves 5 new
              baseline recordings and 5 new variant recordings. An operational
              regression is confirmed only when baseline fails ≤ 1/5 and variant
              fails ≥ 3/5.
            </p>
            <Link href="/labs/beta" className="text-sm underline text-[#75492F]">Plan actual repeat trials in Beta Testing Lab</Link><div className="rounded-lg border border-[#EBE4D7] bg-[#FFFFFF] p-4 font-mono-num text-xs text-[#292923]">
              Protocol rule (not a finding): baseline_fails &lt;= 1 AND variant_fails &gt;= 3 →
              Confirmed Operational Regression (raw counts always reported)
            </div>
          </Card>
        )}

        {tab === "longform" && (
          <Card className="p-5 space-y-3">
            <h2 className="text-sm font-semibold text-[#292923]">
              Long-Form Voice Consistency (&gt;90s Passages)
            </h2>
            <p className="text-xs text-[#5C594F]">
              Use the ordered recording analysis above to measure per-chunk pitch and energy drift and pause patterns. Pronunciation stability requires separate transcript and listening evidence.
            </p>
          </Card>
        )}
          </motion.div>
        </AnimatePresence>
      </div>
    </AppShell>
  );
}
