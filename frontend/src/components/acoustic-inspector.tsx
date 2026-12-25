"use client";

import React, { useEffect, useMemo, useRef, useState } from "react";
import {
  CheckCircle2,
  Download,
  Mic,
  Pause,
  Play,
  Square,
  Upload,
  XCircle,
  ZoomIn,
  ZoomOut,
} from "lucide-react";
import type {
  AcousticAnalysisResult,
  VerificationStatus,
} from "@/lib/types";
import { api, useWorkspace, wavFromBuffer } from "@/lib/api";
import { formatDb, formatDurationMs, formatHz } from "@/lib/utils";
import { Badge, Button, Card, MetricTile } from "./ui/primitives";

export function AcousticInspector({
  initialAnalysis,
  alternateAnalysis,
}: {
  initialAnalysis: AcousticAnalysisResult;
  alternateAnalysis?: AcousticAnalysisResult;
}) {
  const {data:workspace,error:workspaceError,refresh}=useWorkspace();
  const [dataset,setDataset]=useState("");
  const [audioLanguage,setAudioLanguage]=useState("und"),[transcript,setTranscript]=useState("");
  const [sourceType,setSourceType]=useState<"uploaded"|"human_reference"|"ai_generated">("uploaded");
  const [serverError,setServerError]=useState("");
  const [uploading,setUploading]=useState(false);
  const [analysis, setAnalysis] =
    useState<AcousticAnalysisResult>(initialAnalysis);
  const [zoom, setZoom] = useState<1 | 2 | 4>(1);
  const [isPlaying, setIsPlaying] = useState(false);
  const [playheadMs, setPlayheadMs] = useState(0);
  const [isRecording, setIsRecording] = useState(false);
  const [audioBuffer, setAudioBuffer] = useState<AudioBuffer | null>(null);
  const [selectedRegionId, setSelectedRegionId] = useState<string | null>(null);

  const audioCtxRef = useRef<AudioContext | null>(null);
  const sourceRef = useRef<AudioBufferSourceNode | null>(null);
  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const recordingStream=useRef<MediaStream|null>(null);
  const recordingTimer=useRef<ReturnType<typeof setTimeout>|null>(null);
  const rafRef = useRef<number | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    return () => {
      if (rafRef.current) cancelAnimationFrame(rafRef.current);
      try{sourceRef.current?.stop();}catch{}
      if(recordingTimer.current)clearTimeout(recordingTimer.current);
      if(mediaRecorderRef.current?.state==="recording"){mediaRecorderRef.current.onstop=null;mediaRecorderRef.current.stop();}
      recordingStream.current?.getTracks().forEach(t=>t.stop());
    };
  }, []);

  const stopPlayback = () => {
    if (rafRef.current) cancelAnimationFrame(rafRef.current);
    try {
      sourceRef.current?.stop();
    } catch {
      // ignore if already stopped
    }
    sourceRef.current = null;
    setIsPlaying(false);
  };

  const playSegment = (startMs = 0, endMs?: number) => {
    stopPlayback();
    const targetEnd = endMs ?? analysis.durationMs;

    if (audioBuffer) {
      const ctx = audioCtxRef.current ?? new AudioContext();
      audioCtxRef.current = ctx;
      const src = ctx.createBufferSource();
      src.buffer = audioBuffer;
      src.connect(ctx.destination);
      const offsetSec = startMs / 1000;
      const durSec = Math.max(0.05, (targetEnd - startMs) / 1000);
      src.start(0, offsetSec, durSec);
      sourceRef.current = src;
      setIsPlaying(true);
      const startedAt = performance.now();
      const tick = () => {
        const elapsed = performance.now() - startedAt;
        const current = startMs + elapsed;
        if (current >= targetEnd) {
          setPlayheadMs(targetEnd);
          setIsPlaying(false);
          return;
        }
        setPlayheadMs(current);
        rafRef.current = requestAnimationFrame(tick);
      };
      rafRef.current = requestAnimationFrame(tick);
      src.onended = () => {
        setIsPlaying(false);
      };
      return;
    }

    setServerError("This illustration has no recorded audio. Select or upload a real recording.");
  };

  async function saveDecoded(decoded: AudioBuffer, title: string, original?: File) {
    if(!window.confirm("I have permission to store and analyze this recording privately in Shruti.")) return;
    setUploading(true);setServerError("");
    try {
      const form=new FormData();form.append("file",original || await wavFromBuffer(decoded),title.replace(/\.[^.]+$/,"")+".wav");
      form.append("rights_confirmed","true");
      if(dataset)form.append("dataset_id",dataset);
      form.append("source_type",sourceType);form.append("language",audioLanguage);form.append("transcript",transcript);
      const result=await api<AcousticAnalysisResult>("/anatomy/inspect",form);
      setAudioBuffer(decoded);setAnalysis(result);setPlayheadMs(0);setSelectedRegionId(null);refresh();
    }catch(e){setServerError(e instanceof Error?e.message:"Audio analysis failed.");}
    finally{setUploading(false);}
  }
  const handleFileUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file=e.target.files?.[0];e.target.value="";if(!file)return;
    stopPlayback();
    try {
      if(file.size>16*1024*1024)throw Error("Select audio no larger than 16 MiB.");
      const ctx=audioCtxRef.current??new AudioContext({sampleRate:16000});
      audioCtxRef.current=ctx;
      await saveDecoded(await ctx.decodeAudioData(await file.arrayBuffer()),file.name,/\.wav$/i.test(file.name)?file:undefined);
    }catch(e){setServerError(e instanceof Error?e.message:"Cannot decode audio.");}
  };
  const loadSaved=async(id:string)=>{
    if(!id)return;stopPlayback();setServerError("");
    try{
      const a=await api<AcousticAnalysisResult>("/anatomy/samples/"+id);
      const blob=await fetch("/api/v1/anatomy/samples/"+id+"/wav",{cache:"no-store"});
      if(!blob.ok)throw Error("Recording unavailable.");
      const ctx=audioCtxRef.current??new AudioContext();audioCtxRef.current=ctx;
      setAudioBuffer(await ctx.decodeAudioData(await blob.arrayBuffer()));setAnalysis(a);setAudioLanguage(a.language);setTranscript(a.transcript);setPlayheadMs(0);setSelectedRegionId(null);
    }catch(e){setServerError(e instanceof Error?e.message:"Recording unavailable.");}
  };
  const toggleRecording=async()=>{
    if(isRecording){mediaRecorderRef.current?.stop();return;}
    try{
      const stream=await navigator.mediaDevices.getUserMedia({audio:{channelCount:1},video:false});
      recordingStream.current=stream;const recorder=new MediaRecorder(stream);const chunks:BlobPart[]=[];
      recorder.ondataavailable=e=>{if(e.data.size)chunks.push(e.data);};
      recorder.onstop=async()=>{
        if(recordingTimer.current)clearTimeout(recordingTimer.current);
        stream.getTracks().forEach(t=>t.stop());setIsRecording(false);
        try{const ctx=audioCtxRef.current??new AudioContext({sampleRate:16000});audioCtxRef.current=ctx;
          await saveDecoded(await ctx.decodeAudioData(await new Blob(chunks,{type:recorder.mimeType}).arrayBuffer()),"Microphone recording");
        }catch(e){setServerError(e instanceof Error?e.message:"Recording decode failed.");}
      };
      mediaRecorderRef.current=recorder;recorder.start();setIsRecording(true);
      recordingTimer.current=setTimeout(()=>{if(recorder.state==="recording")recorder.stop();},59000);
    }catch{setServerError("Microphone access unavailable.");recordingStream.current?.getTracks().forEach(t=>t.stop());}
  };
  const updateVerification=async(regionId:string,status:VerificationStatus)=>{
    if(!audioBuffer||!window.confirm("Confirm you independently listened to this actual interval."))return;
    try{setAnalysis(await api<AcousticAnalysisResult>("/anatomy/samples/"+analysis.id+"/review",{region_id:regionId,status,listened:true}));}
    catch(e){setServerError(e instanceof Error?e.message:"Unable to record review.");}
  };

  const exportReport = (format: "json" | "csv") => {
    if(!audioBuffer){setServerError("Illustrations cannot be exported as research evidence.");return;}
    let content = "";
    let mime = "application/json";
    let ext = "json";
    if (format === "json") {
      content = JSON.stringify(analysis, null, 2);
    } else {
      mime = "text/csv";
      ext = "csv";
      const header = "region_id,type,start_ms,end_ms,duration_ms,rms_db,verification\n";
      const rows = analysis.regions
        .map(
          (r) =>
            `${r.id},${r.type},${r.startMs},${r.endMs},${r.endMs - r.startMs},${r.rmsDb},${r.verification}`
        )
        .join("\n");
      content = header + rows;
    }
    const blob = new Blob([content], { type: mime });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${analysis.id}-anatomy.${ext}`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const pitchPath = useMemo(() => {
    const pts = analysis.pitchContourHz;
    if (!pts.length) return "";
    const maxP = 240;
    const minP = 70;
    return pts
      .map((val, idx) => {
        const x = (idx / Math.max(1, pts.length - 1)) * 1000;
        const y =
          val <= 0
            ? 110
            : 110 - ((Math.min(maxP, Math.max(minP, val)) - minP) / (maxP - minP)) * 95;
        return `${idx === 0 ? "M" : "L"}${x.toFixed(1)},${y.toFixed(1)}`;
      })
      .join(" ");
  }, [analysis.pitchContourHz]);

  const energyPath = useMemo(() => {
    const pts = analysis.energyContourDb;
    if (!pts.length) return "";
    return pts
      .map((val, idx) => {
        const x = (idx / Math.max(1, pts.length - 1)) * 1000;
        const norm = (Math.min(0, Math.max(-72, val)) + 72) / 72;
        const y = 110 - norm * 95;
        return `${idx === 0 ? "M" : "L"}${x.toFixed(1)},${y.toFixed(1)}`;
      })
      .join(" ");
  }, [analysis.energyContourDb]);

  return (
    <div className="space-y-5">
      {/* Toolbar */}
      <Card className="p-4">
        <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
          <div className="space-y-1">
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="text-base font-semibold text-[#292923]">
                {analysis.title}
              </h2>
              <Badge variant={audioBuffer ? "pass" : "gold"}>
                {audioBuffer ? "Measured private audio" : "Illustration only"}
              </Badge>
            </div>
            <p className="font-mono-num text-xs text-[#5C594F]">
              {analysis.modelOrSpeaker} • {formatDurationMs(analysis.durationMs)} •{" "}
              {analysis.sampleRateHz} Hz • {analysis.channels}ch
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {alternateAnalysis && (
              <Button
                variant="outline"
                size="sm"
                onClick={() => {
                  stopPlayback();
                  setAudioBuffer(null);
                  setAnalysis(
                    analysis.id === initialAnalysis.id
                      ? alternateAnalysis
                      : initialAnalysis
                  );
                  setPlayheadMs(0);
                }}
              >
                Switch illustration to{" "}
                {analysis.id === initialAnalysis.id ? "AI Sample" : "Human Sample"}
              </Button>
            )}

            <input
              ref={fileInputRef}
              type="file"
              accept="audio/*"
              className="hidden"
              onChange={handleFileUpload}
            />
            <Button
              variant="outline"
              size="sm"
              disabled={uploading}
              onClick={() => fileInputRef.current?.click()}
            >
              <Upload className="h-3.5 w-3.5" />
              Upload WAV/MP3
            </Button>

            <Button
              variant={isRecording ? "secondary" : "outline"}
              size="sm"
              onClick={toggleRecording}
            >
              {isRecording ? (
                <>
                  <Square className="h-3.5 w-3.5" />
                  Stop Mic
                </>
              ) : (
                <>
                  <Mic className="h-3.5 w-3.5" />
                  Record Mic
                </>
              )}
            </Button>

            <Button
              variant="primary"
              size="sm"
              onClick={() => (isPlaying ? stopPlayback() : playSegment(0))}
            >
              {isPlaying ? (
                <>
                  <Pause className="h-3.5 w-3.5" />
                  Pause
                </>
              ) : (
                <>
                  <Play className="h-3.5 w-3.5" />
                  Play
                </>
              )}
            </Button>
          </div>
        </div>
        <div className="mt-3 flex flex-wrap items-center gap-2 text-xs">
          <select aria-label="Private dataset" value={dataset} onChange={e=>setDataset(e.target.value)} className="rounded-lg border border-[#C8BCAB] bg-[#FFFFFF] px-3 py-2"><option value="">Save without dataset</option>{workspace.datasets.map(d=><option key={d.id} value={d.id}>{d.name}</option>)}</select>
          <select aria-label="Recording source" value={sourceType} onChange={e=>setSourceType(e.target.value as typeof sourceType)} className="rounded-lg border border-[#C8BCAB] bg-[#FFFFFF] px-3 py-2"><option value="uploaded">Unknown source</option><option value="human_reference">Human reference</option><option value="ai_generated">AI-generated</option></select>
          <select aria-label="Saved recording" value={audioBuffer?analysis.id:""} onChange={e=>loadSaved(e.target.value)} className="rounded-lg border border-[#C8BCAB] bg-[#FFFFFF] px-3 py-2"><option value="">Select saved audio</option>{workspace.samples.map(a=><option key={a.id} value={a.id}>{a.title}</option>)}</select>
        </div>
        <div className="mt-2 flex flex-wrap items-center gap-2 text-xs"><input aria-label="Recording language" value={audioLanguage} onChange={e=>setAudioLanguage(e.target.value)} className="w-28 rounded-lg border border-[#C8BCAB] bg-[#FFFFFF] px-3 py-2"/><input aria-label="Optional recording transcript" value={transcript} onChange={e=>setTranscript(e.target.value)} placeholder="Optional transcript" className="min-w-0 flex-1 rounded-lg border border-[#C8BCAB] bg-[#FFFFFF] px-3 py-2"/>{audioBuffer&&<Button variant="outline" size="sm" onClick={async()=>{if(!window.confirm("Confirm the transcript and recording rights for private storage."))return;try{setAnalysis(await api<AcousticAnalysisResult>("/anatomy/samples/"+analysis.id+"/metadata",{transcript,language:audioLanguage,rights_confirmed:true}));refresh();}catch(e){setServerError(e instanceof Error?e.message:"Metadata failed.");}}}>Update recording metadata</Button>}</div>
        {(serverError||workspaceError||uploading)&&<p role="status" className="mt-2 text-xs text-[#986443]">{serverError||workspaceError||"Analyzing privately…"}</p>}
        {analysis.signalModel&&<p className="mt-2 text-xs text-[#5C594F]">Shruti Signal v1: {analysis.signalModel.evaluated_windows} evaluated windows · {Object.entries(analysis.signalModel.counts).map(([k,v])=>k.replaceAll("_"," ")+": "+v).join(" · ")}. Synthetic calibration only; not breath detection.</p>}
      </Card>

      {/* Key Acoustic Metrics */}
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
        <MetricTile
          label="Mean Pitch (F0)"
          value={formatHz(analysis.metrics.pitchMeanHz)}
          subtext={`SD ${analysis.metrics.pitchStdHz?.toFixed(1) ?? "—"} Hz`}
          accent="myna"
        />
        <MetricTile
          label="Candidate Breaths"
          value={`${analysis.metrics.candidateBreathCount}`}
          subtext={`Mean ${analysis.metrics.meanBreathMs ?? "—"} ms`}
          accent="gold"
        />
        <MetricTile
          label="Breath Intensity SD"
          value={formatDb(analysis.metrics.breathIntensityStdDb)}
          subtext="Variability indicator"
          accent="gold"
        />
        <MetricTile
          label="Pauses"
          value={`${analysis.metrics.pauseCount}`}
          subtext={`Mean ${analysis.metrics.meanPauseMs ?? "—"} ms`}
        />
        <MetricTile
          label="Speech : Silence"
          value={`${analysis.metrics.speechToSilenceRatio ?? "—"}:1`}
          subtext={`RMS ${formatDb(analysis.metrics.rmsDb)}`}
        />
        <MetricTile
          label="Clipping Events"
          value={`${analysis.metrics.clippingEvents}`}
          subtext={analysis.metrics.clippingEvents === 0 ? "Clean headroom" : "Check gain"}
          accent={analysis.metrics.clippingEvents === 0 ? "pass" : "fail"}
        />
      </div>

      {/* Waveform + Region Overlays */}
      <Card className="p-4">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap items-center gap-3 text-xs">
            <span className="font-semibold text-[#292923]">
              Interactive Waveform & Region Timeline
            </span>
            <span className="inline-flex items-center gap-1.5 text-[#5C594F]">
              <span className="h-2.5 w-2.5 rounded-sm bg-[#E4B343]/50 border border-[#E4B343]" />
              Candidate Breath
            </span>
            <span className="inline-flex items-center gap-1.5 text-[#5C594F]">
              <span className="h-2.5 w-2.5 rounded-sm bg-[#986443]/20 border border-[#986443]/50" />
              Pause
            </span>
            <span className="font-mono-num text-[#7D796D]">
              Playhead: {formatDurationMs(playheadMs)}
            </span>
          </div>

          <div className="flex items-center gap-1.5">
            <Button
              variant="ghost"
              size="sm"
              onClick={() => setZoom(zoom === 4 ? 2 : 1)}
              disabled={zoom === 1}
              aria-label="Zoom out"
            >
              <ZoomOut className="h-3.5 w-3.5" />
            </Button>
            <span className="font-mono-num text-xs text-[#5C594F]">{zoom}x</span>
            <Button
              variant="ghost"
              size="sm"
              onClick={() => setZoom(zoom === 1 ? 2 : 4)}
              disabled={zoom === 4}
              aria-label="Zoom in"
            >
              <ZoomIn className="h-3.5 w-3.5" />
            </Button>
          </div>
        </div>

        <div className="overflow-x-auto rounded-lg border border-[#DED5C5] bg-[#FFFFFF] acoustic-grid">
          <div style={{ width: `${zoom * 100}%`, minWidth: "100%" }}>
            <svg
              viewBox="0 0 1000 180"
              className="h-44 w-full select-none"
              preserveAspectRatio="none"
            >
              {/* Region highlights */}
              {analysis.regions.map((reg) => {
                if (reg.type === "speech") return null;
                const x = (reg.startMs / Math.max(1, analysis.durationMs)) * 1000;
                const w = Math.max(
                  4,
                  ((reg.endMs - reg.startMs) / Math.max(1, analysis.durationMs)) * 1000
                );
                const isBreath = reg.type === "candidate_breath";
                return (
                  <g
                    key={reg.id}
                    className="cursor-pointer"
                    onClick={() => {
                      setSelectedRegionId(reg.id);
                      playSegment(reg.startMs, reg.endMs);
                    }}
                  >
                    <rect
                      x={x}
                      y={0}
                      width={w}
                      height={180}
                      fill={
                        isBreath
                          ? "rgba(228, 179, 67, 0.25)"
                          : "rgba(152, 100, 67, 0.14)"
                      }
                      stroke={
                        selectedRegionId === reg.id
                          ? "#292923"
                          : isBreath
                          ? "#E4B343"
                          : "#986443"
                      }
                      strokeWidth={selectedRegionId === reg.id ? 2 : 0.75}
                    />
                  </g>
                );
              })}

              {/* Center line */}
              <line x1="0" y1="90" x2="1000" y2="90" stroke="#DED5C5" strokeWidth="1" />

              {/* Waveform bars */}
              {analysis.waveformPeaks.map((peak, idx) => {
                const x = (idx / analysis.waveformPeaks.length) * 1000;
                const barW = Math.max(2, 1000 / analysis.waveformPeaks.length - 2);
                const h = Math.max(4, peak * 150);
                return (
                  <rect
                    key={idx}
                    x={x}
                    y={90 - h / 2}
                    width={barW}
                    height={h}
                    rx={1}
                    fill="#292923"
                    fillOpacity={0.82}
                  />
                );
              })}

              {/* Playhead */}
              <line
                x1={(playheadMs / Math.max(1, analysis.durationMs)) * 1000}
                y1={0}
                x2={(playheadMs / Math.max(1, analysis.durationMs)) * 1000}
                y2={180}
                stroke="#986443"
                strokeWidth="2"
              />
            </svg>
          </div>
        </div>

        {/* Pitch & Energy Contours */}
        <div className="mt-4 grid gap-4 md:grid-cols-2">
          <div className="rounded-lg border border-[#DED5C5] bg-[#FFFFFF] p-3">
            <div className="mb-1.5 flex items-center justify-between text-xs">
              <span className="font-semibold text-[#292923]">Pitch Contour (F0)</span>
              <span className="font-mono-num text-[#7D796D]">
                {formatHz(analysis.metrics.pitchRangeHz[0])} –{" "}
                {formatHz(analysis.metrics.pitchRangeHz[1])}
              </span>
            </div>
            <svg viewBox="0 0 1000 120" className="h-24 w-full" preserveAspectRatio="none">
              <path
                d={pitchPath}
                fill="none"
                stroke="#986443"
                strokeWidth="2.5"
                strokeLinecap="round"
              />
            </svg>
          </div>

          <div className="rounded-lg border border-[#DED5C5] bg-[#FFFFFF] p-3">
            <div className="mb-1.5 flex items-center justify-between text-xs">
              <span className="font-semibold text-[#292923]">Energy Timeline (RMS)</span>
              <span className="font-mono-num text-[#7D796D]">
                Mean {formatDb(analysis.metrics.rmsDb)}
              </span>
            </div>
            <svg viewBox="0 0 1000 120" className="h-24 w-full" preserveAspectRatio="none">
              <path
                d={energyPath}
                fill="none"
                stroke="#E4B343"
                strokeWidth="2.5"
                strokeLinecap="round"
              />
            </svg>
          </div>
        </div>
      </Card>

      {/* Candidate Breath & Pause Verification Table */}
      <Card className="p-4">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="text-sm font-semibold text-[#292923]">
              Breath & Pause Candidates (Manual Verification)
            </h3>
            <p className="text-xs text-[#5C594F]">
              Click any row to play that segment. Silence is never auto-classified as breathing.
            </p>
          </div>
          <div className="flex items-center gap-2">
            <Button variant="outline" size="sm" onClick={() => exportReport("csv")}>
              <Download className="h-3.5 w-3.5" />
              Export CSV
            </Button>
            <Button variant="outline" size="sm" onClick={() => exportReport("json")}>
              <Download className="h-3.5 w-3.5" />
              Export JSON
            </Button>
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-[#DED5C5] text-[#7D796D]">
                <th className="py-2 pr-3 font-medium">Type</th>
                <th className="py-2 pr-3 font-medium">Window</th>
                <th className="py-2 pr-3 font-medium">Duration</th>
                <th className="py-2 pr-3 font-medium">RMS</th>
                <th className="py-2 pr-3 font-medium">Status</th>
                <th className="py-2 text-right font-medium">Verify</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#EBE4D7]">
              {analysis.regions
                .filter((r) => r.type !== "speech")
                .map((reg) => (
                  <tr
                    key={reg.id}
                    className="hover:bg-[#F5F0E7]/70 cursor-pointer"
                    onClick={() => {
                      setSelectedRegionId(reg.id);
                      playSegment(reg.startMs, reg.endMs);
                    }}
                  >
                    <td className="py-2.5 pr-3">
                      <Badge variant={reg.type === "candidate_breath" ? "gold" : "myna"}>
                        {reg.type === "candidate_breath" ? "Candidate Breath" : "Pause"}
                      </Badge>
                    </td>
                    <td className="font-mono-num py-2.5 pr-3 text-[#292923]">
                      {reg.startMs}–{reg.endMs} ms
                    </td>
                    <td className="font-mono-num py-2.5 pr-3 text-[#292923]">
                      {reg.endMs - reg.startMs} ms
                    </td>
                    <td className="font-mono-num py-2.5 pr-3 text-[#5C594F]">
                      {formatDb(reg.rmsDb)}
                    </td>
                    <td className="py-2.5 pr-3">
                      <Badge
                        variant={
                          reg.verification === "verified_breath" ||
                          reg.verification === "verified_pause"
                            ? "pass"
                            : reg.verification === "rejected_silence"
                            ? "fail"
                            : "neutral"
                        }
                      >
                        {reg.verification.replace("_", " ")}
                      </Badge>
                    </td>
                    <td
                      className="py-2.5 text-right"
                      onClick={(e) => e.stopPropagation()}
                    >
                      <div className="inline-flex items-center gap-1">
                        <button
                          onClick={() =>
                            updateVerification(
                              reg.id,
                              reg.type === "candidate_breath"
                                ? "verified_breath"
                                : "verified_pause"
                            )
                          }
                          className="rounded p-1 text-[#2D6A4F] hover:bg-[#E6F2EC]"
                          disabled={!audioBuffer}
                          title="Verify event"
                        >
                          <CheckCircle2 className="h-4 w-4" />
                        </button>
                        <button
                          onClick={() => updateVerification(reg.id, "rejected_silence")}
                          className="rounded p-1 text-[#B84A39] hover:bg-[#FAE9E6]"
                          disabled={!audioBuffer}
                          title="Reject as silence"
                        >
                          <XCircle className="h-4 w-4" />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
}
