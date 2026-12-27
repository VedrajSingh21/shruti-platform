"use client";

import React, { useState, useEffect } from "react";
import { api, useWorkspace } from "@/lib/api";
import type { AcousticAnalysisResult } from "@/lib/types";
import { AppShell } from "@/components/app-shell";
import {
  Badge,
  Button,
  Card,
  SectionHeader,
  StatusNotice,
} from "@/components/ui/primitives";
import { EMPTY_ACOUSTIC,inspectLibrary } from "@/lib/audio-library";
import { LibraryPicker } from "@/components/library-picker";

export default function ComparisonLabPage() {
  const [blindMode, setBlindMode] = useState(false);
  const [ratings, setRatings] = useState({
    naturalness: 0,
    pronunciation: 0,
    rhythm: 0,
    breathing: 0,
    pauses: 0,
  });
  const resetRatings=()=>setRatings({naturalness:0,pronunciation:0,rhythm:0,breathing:0,pauses:0});
  const [notes, setNotes] = useState("");
  const [savedToast, setSavedToast] = useState(false);

  const {data,error,refresh}=useWorkspace();
  const [left,setLeft]=useState(""),[right,setRight]=useState("");
  const [loadedHuman,setHuman]=useState<AcousticAnalysisResult>(EMPTY_ACOUSTIC),[loadedAi,setAi]=useState<AcousticAnalysisResult>(EMPTY_ACOUSTIC);
  const human=loadedHuman.id===left?loadedHuman:EMPTY_ACOUSTIC,ai=loadedAi.id===right?loadedAi:EMPTY_ACOUSTIC;
  const [notice,setNotice]=useState("");
  useEffect(()=>{
    const c=new AbortController();
    if(left)api<AcousticAnalysisResult>("/anatomy/samples/"+left,undefined,c.signal).then(setHuman).catch(e=>{if(!c.signal.aborted)setNotice(e.message);});
    if(right)api<AcousticAnalysisResult>("/anatomy/samples/"+right,undefined,c.signal).then(setAi).catch(e=>{if(!c.signal.aborted)setNotice(e.message);});
    return()=>c.abort();
  },[left,right]);
  const ready=!!left&&!!right&&left!==right&&human.id===left&&ai.id===right;
  const save=async()=>{
    if(!ready||Object.values(ratings).some(v=>!v)||!window.confirm("Confirm you listened to both real recordings and these are your own subjective observations."))return;
    try{await api("/comparison",{left_id:left,right_id:right,ratings,notes,listened:true});setSavedToast(true);setNotice("");}
    catch(e){setNotice(e instanceof Error?e.message:"Unable to save assessment.");}
  };
  const fmt=(v:number|null,unit:string)=>v===null?"—":v.toFixed(2)+unit;
  const row=(label:string,a:number|null,b:number|null,unit:string)=>({label,human:fmt(a,unit),ai:fmt(b,unit),delta:a===null||b===null?"—":fmt(b-a,unit)});
  const metricRows=[
    row("Duration",human.durationMs/1000,ai.durationMs/1000,"s"),
    row("Mean Pitch (F0)",human.metrics.pitchMeanHz,ai.metrics.pitchMeanHz," Hz"),
    row("Pitch Std Dev",human.metrics.pitchStdHz,ai.metrics.pitchStdHz," Hz"),
    row("Speaking Rate",human.metrics.speakingRateSps,ai.metrics.speakingRateSps," syl/s"),
    row("Mean Candidate Breath Duration",human.metrics.meanBreathMs,ai.metrics.meanBreathMs," ms"),
    row("Candidate Intensity SD",human.metrics.breathIntensityStdDb,ai.metrics.breathIntensityStdDb," dB"),
    row("Mean Pause Duration",human.metrics.meanPauseMs,ai.metrics.meanPauseMs," ms"),
  ];

  return (
    <AppShell>
      <div className="space-y-6">
        <SectionHeader
          eyebrow="Pillar 04 • Side-by-Side Evidence"
          title="Comparison Lab"
          description="Compare human reference speech against Sarvam’s latest TTS model outputs using normalized acoustic metrics and subjective listening notes."
          actions={
            <Button
              variant={blindMode ? "secondary" : "outline"}
              size="sm"
              onClick={() => setBlindMode(!blindMode)}
            >
              {blindMode ? "Labels Hidden (Preview)" : "Hide labels"}
            </Button>
          }
        />

        <StatusNotice title="Neutral Reporting Principle">
          A measurable difference between human and AI speech is reported as an
          acoustic observation—not automatically classified as a defect. Label hiding is not an independent blind experiment.
        </StatusNotice>

        <Card className="p-4 flex flex-wrap items-center gap-3 text-xs">
          <select aria-label="First saved recording" value={left} onChange={e=>{setLeft(e.target.value);setSavedToast(false);resetRatings();}} className="rounded-lg border border-[#C8BCAB] bg-[#FFFFFF] px-3 py-2"><option value="">Select recording A</option>{data.samples.map(a=><option key={a.id} value={a.id}>{a.title}</option>)}</select>
          <select aria-label="Second saved recording" value={right} onChange={e=>{setRight(e.target.value);setSavedToast(false);resetRatings();}} className="rounded-lg border border-[#C8BCAB] bg-[#FFFFFF] px-3 py-2"><option value="">Select recording B</option>{data.samples.map(a=><option key={a.id} value={a.id}>{a.title}</option>)}</select>
          <LibraryPicker label="Library recording A" onSelect={async a=>{const report=await inspectLibrary(a.id);setHuman(report);setLeft(report.id);setSavedToast(false);resetRatings();refresh();}}/>
          <LibraryPicker label="Library recording B" queryParam="assetB" onSelect={async a=>{const report=await inspectLibrary(a.id);setAi(report);setRight(report.id);setSavedToast(false);resetRatings();refresh();}}/>
          <span className="text-[#5C594F]">{ready?"Measured recordings":"Select two distinct actual recordings."}</span>
          {(notice||error)&&<p role="status" className="text-[#986443]">{notice||error}</p>}
        </Card>
        {!ready?<Card className="p-5"><p className="text-sm text-[#625A50]">Select two actual recordings to compare their measured waveforms and acoustic metrics.</p></Card>:<>
        {/* Side-by-Side Waveforms */}
        <div className="grid gap-4 lg:grid-cols-2">
          {[
            { label: blindMode ? "Sample A" : human.title, data: human, color: "#292923" },
            { label: blindMode ? "Sample B" : ai.title, data: ai, color: "#986443" },
          ].map((track) => (
            <Card key={track.label} className="p-4 space-y-3">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-semibold text-[#292923]">{track.label}</h2>
                <Badge variant={track.data.sourceType === "human_reference" ? "pass" : "gold"}>
                  {blindMode ? "Blind Sample" : track.data.language}
                </Badge>
              </div>
              <div className="rounded-lg border border-[#DED5C5] bg-[#FFFFFF] p-2 acoustic-grid">
                <svg viewBox="0 0 1000 100" className="h-24 w-full" preserveAspectRatio="none">
                  <line x1="0" y1="50" x2="1000" y2="50" stroke="#DED5C5" strokeWidth="1" />
                  {track.data.waveformPeaks.map((p, idx) => {
                    const x = (idx / track.data.waveformPeaks.length) * 1000;
                    const h = Math.max(4, p * 84);
                    return (
                      <rect
                        key={idx}
                        x={x}
                        y={50 - h / 2}
                        width={6}
                        height={h}
                        rx={1}
                        fill={track.color}
                        fillOpacity={0.85}
                      />
                    );
                  })}
                </svg>
              </div>
              {(track.data.id===left||track.data.id===right)&&<audio className="w-full" controls preload="none" src={"/api/v1/anatomy/samples/"+track.data.id+"/wav"}/>}
              <p className="text-xs text-[#5C594F]">{blindMode?"":track.data.transcript}</p>
            </Card>
          ))}
        </div>

        {/* Acoustic Comparison Table + Human Listening Lab */}
        <div className="grid gap-5 lg:grid-cols-3">
          <Card className="p-5 lg:col-span-2">
            <h2 className="mb-3 text-sm font-semibold text-[#292923]">
              Measured Acoustic Comparison
            </h2>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-[#DED5C5] text-[#7D796D]">
                    <th className="py-2 pr-3 font-medium">Metric</th>
                    <th className="py-2 pr-3 font-medium">
                      {blindMode ? "Sample A" : human.title}
                    </th>
                    <th className="py-2 pr-3 font-medium">
                      {blindMode ? "Sample B" : ai.title}
                    </th>
                    <th className="py-2 text-right font-medium">Delta</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#EBE4D7]">
                  {metricRows.map((row) => (
                    <tr key={row.label}>
                      <td className="py-2.5 pr-3 font-medium text-[#292923]">{row.label}</td>
                      <td className="font-mono-num py-2.5 pr-3 text-[#5C594F]">{row.human}</td>
                      <td className="font-mono-num py-2.5 pr-3 text-[#5C594F]">{row.ai}</td>
                      <td className="font-mono-num py-2.5 text-right font-medium text-[#986443]">
                        {row.delta}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>

          <Card className="p-5 space-y-4">
            <h2 className="text-sm font-semibold text-[#292923]">
              Human Listening Lab
            </h2>
            <div className="space-y-2.5 text-xs">
              {(
                [
                  ["naturalness", "Perceived Naturalness"],
                  ["pronunciation", "Pronunciation Clarity"],
                  ["rhythm", "Speaking Rhythm"],
                  ["breathing", "Audible Breathing"],
                  ["pauses", "Pause Appropriateness"],
                ] as const
              ).map(([key, label]) => (
                <div key={key}>
                  <div className="flex justify-between">
                    <span className="text-[#5C594F]">{label}</span>
                    <span className="font-mono-num font-semibold text-[#292923]">
                      {ratings[key]?`${ratings[key]}/5`:"Not rated"}
                    </span>
                  </div>
                  <select aria-label={label} value={ratings[key]} onChange={e=>setRatings(prev=>({...prev,[key]:Number(e.target.value)}))} className="w-full rounded border border-[#DED5C5] p-1">
                    <option value={0}>Not rated</option>{[1,2,3,4,5].map(n=><option key={n}>{n}</option>)}
                  </select>
                </div>
              ))}
            </div>

            <textarea
              rows={3}
              placeholder="Reviewer observation notes..."
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              className="w-full rounded-lg border border-[#C8BCAB] bg-[#FFFFFF] p-2.5 text-xs text-[#292923]"
            />

            <Button
              variant="primary"
              size="sm"
              className="w-full"
              onClick={save}
              disabled={!ready||Object.values(ratings).some(v=>!v)}
            >
              Save Listening Assessment
            </Button>
            {savedToast && (
              <p className="text-[11px] text-[#2D6A4F]">
                Assessment saved privately. Subjective ratings are not verified speech defects.
              </p>
            )}
          </Card>
        </div>
        </>}
      </div>
    </AppShell>
  );
}
