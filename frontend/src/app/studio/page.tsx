"use client";

import React, { useState } from "react";
import Link from "next/link";
import { AudioWaveform, Play, Sparkles } from "lucide-react";
import { api,useCatalog } from "@/lib/api";
import { VoiceStudio } from "@/components/voice-studio";
import { AppShell } from "@/components/app-shell";
import {
  Badge,
  Button,
  Card,
  SectionHeader,
  StatusNotice,
} from "@/components/ui/primitives";

const PRESETS = [
  {
    label: "Indian Currency (Lakhs)",
    language: "hi-IN",
    baseline: "आपकी किस्त 105000 रुपये है।",
    variant: "आपकी किस्त ₹1,05,000 है।",
  },
  {
    label: "Synthetic amount pattern",
    language: "hi-IN",
    baseline: "कुल शुल्क दो सौ पचास रुपये है।",
    variant: "कुल शुल्क ₹250 है।",
  },
  {
    label: "Code-Mixed Hinglish",
    language: "hi-IN",
    baseline: "कृपया अपना पैन और आधार केवाईसी अपडेट करें।",
    variant: "कृपया अपना PAN और Aadhaar KYC अपडेट करें।",
  },
];

export default function VoiceStudioPage() {
  const [language, setLanguage] = useState("hi-IN");
  const [model, setModel] = useState("sarvam-latest");
  const [expression, setExpression] = useState("neutral");
  const [baselineText, setBaselineText] = useState(PRESETS[0].baseline);
  const [variantText, setVariantText] = useState(PRESETS[0].variant);
  const [pace, setPace] = useState(1.0);
  const {data:catalog}=useCatalog();
  const [caseId,setCaseId]=useState("");
  const [statusMessage, setStatusMessage] = useState<string | null>(null);

  const handleGeneratePreview = async () => {
    try {const result=await api<{id:string;checksum:string;summary:string}>("/tts/generate",{baseline:baselineText,variant:variantText,language,expression,pace,model,case_id:caseId||null});
      setStatusMessage(result.summary+" Pair ID: "+result.id+" | "+result.checksum);
    }catch(e){setStatusMessage(e instanceof Error?e.message:"Unable to queue pair.");}
  };

  return (
    <AppShell>
      <div className="space-y-6">
        <SectionHeader
          eyebrow="Voice Studio"
          title="Voice Studio · Speech Production"
          description="Write and preserve narration scripts, generate real speech, and reuse recordings across Shruti. Controlled speech research remains available below."
          actions={
            <Link
              href="/labs/anatomy"
              className="inline-flex items-center gap-2 rounded-lg border border-[#C8BCAB] bg-[#FAF7F2] px-3.5 py-2 text-xs font-medium text-[#292923] hover:bg-[#EBE4D7]"
            >
              <AudioWaveform className="h-3.5 w-3.5" />
              Open Voice Anatomy
            </Link>
          }
        />

        <VoiceStudio/>
        <StatusNotice title="API Key Safety">
          Production synthesis requires authorized server configuration and verified free credits. The controlled research drafts below remain separate and do not generate audio.
          Credentials are never stored or called from the browser.
        </StatusNotice>

        <div className="grid gap-5 lg:grid-cols-3">
          {/* Left: Prompt & Controlled Pair */}
          <Card className="p-5 space-y-4 lg:col-span-2">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-sm font-semibold text-[#292923]">
                Baseline vs Variant Input
              </h2>
              <div className="flex flex-wrap gap-1.5">
                {PRESETS.map((p) => (
                  <button
                    key={p.label}
                    onClick={() => {
                      setCaseId("");
                      setLanguage(p.language);
                      setBaselineText(p.baseline);
                      setVariantText(p.variant);
                    }}
                    className="rounded-md border border-[#DED5C5] bg-[#FFFFFF] px-2.5 py-1 text-[11px] font-medium text-[#5C594F] hover:border-[#986443] hover:text-[#292923]"
                  >
                    {p.label}
                  </button>
                ))}
              </div>
            </div>

            <div className="space-y-3">
              <label className="block text-xs font-medium text-[#292923]">Optional typed benchmark case<select aria-label="Typed benchmark case" value={caseId} onChange={e=>{const id=e.target.value;setCaseId(id);const c=catalog.cases.find(x=>x.id===id);if(c){setBaselineText(c.inputText);setVariantText(Object.values(c.variants||{})[0]||c.acceptedEquivalent);}}} className="w-full rounded-lg border border-[#C8BCAB] bg-[#FFFFFF] px-3 py-2 text-xs"><option value="">Custom pair (descriptive only)</option>{catalog.cases.map(c=><option key={c.id} value={c.id}>{c.id} · {c.category}</option>)}</select></label>
              <div>
                <label className="mb-1 block text-xs font-medium text-[#292923]">
                  Baseline Input (Explicit / Spelled Form)
                </label>
                <textarea
                  rows={3}
                  value={baselineText}
                  onChange={(e) => setBaselineText(e.target.value)}
                  className="w-full rounded-lg border border-[#C8BCAB] bg-[#FFFFFF] p-3 text-sm text-[#292923] focus:border-[#986443] focus:outline-none"
                />
              </div>

              <div>
                <label className="mb-1 block text-xs font-medium text-[#292923]">
                  Controlled Variant Input (Real-world Formatting)
                </label>
                <textarea
                  rows={3}
                  value={variantText}
                  onChange={(e) => setVariantText(e.target.value)}
                  className="w-full rounded-lg border border-[#C8BCAB] bg-[#FFFFFF] p-3 text-sm text-[#292923] focus:border-[#986443] focus:outline-none"
                />
              </div>
            </div>

            {statusMessage && (
              <div className="rounded-lg border border-[#2D6A4F]/30 bg-[#E6F2EC] p-3 text-xs text-[#1F4D39]">
                {statusMessage}
                <Link href="/hub/experiments" className="ml-2 underline">Open saved experiments →</Link>
              </div>
            )}

            <div className="flex flex-wrap items-center justify-between gap-3 border-t border-[#DED5C5] pt-4">
              <div className="flex items-center gap-2 text-xs text-[#5C594F]">
                <Badge variant="gold">Single-variable isolation</Badge>
                <span>Compare only 1 formatting change per run</span>
              </div>
              <Button variant="primary" onClick={handleGeneratePreview}>
                <Play className="h-3.5 w-3.5" />
                Save Generation Pair Draft
              </Button>
            </div>
          </Card>

          {/* Right: Model Settings */}
          <Card className="p-5 space-y-4">
            <div className="flex items-center gap-2">
              <Sparkles className="h-4 w-4 text-[#986443]" />
              <h2 className="text-sm font-semibold text-[#292923]">
                Synthesis Configuration
              </h2>
            </div>

            <div className="space-y-3 text-xs">
              <div>
                <label className="mb-1 block font-medium text-[#292923]">
                  Model
                </label>
                <select
                  value={model}
                  onChange={(e) => setModel(e.target.value)}
                  className="w-full rounded-lg border border-[#C8BCAB] bg-[#FFFFFF] px-3 py-2 text-xs text-[#292923]"
                >
                  <option value="sarvam-latest">Sarvam’s latest TTS model (Primary)</option>

                </select>
              </div>

              <div>
                <label className="mb-1 block font-medium text-[#292923]">
                  Language
                </label>
                <select
                  value={language}
                  onChange={(e) => setLanguage(e.target.value)}
                  className="w-full rounded-lg border border-[#C8BCAB] bg-[#FFFFFF] px-3 py-2 text-xs text-[#292923]"
                >
                  <option value="hi-IN">Hindi (hi-IN)</option>
                  <option value="en-IN">Indian English (en-IN)</option>
                  <option value="ta-IN">Tamil (ta-IN)</option>
                  <option value="te-IN">Telugu (te-IN)</option>
                  <option value="kn-IN">Kannada (kn-IN)</option>
                  <option value="bn-IN">Bengali (bn-IN)</option>
                  <option value="mr-IN">Marathi (mr-IN)</option>
                </select>
              </div>

              <div>
                <label className="mb-1 block font-medium text-[#292923]">
                  Expressive Condition
                </label>
                <select
                  value={expression}
                  onChange={(e) => setExpression(e.target.value)}
                  className="w-full rounded-lg border border-[#C8BCAB] bg-[#FFFFFF] px-3 py-2 text-xs text-[#292923]"
                >
                  <option value="neutral">Neutral</option>
                  <option value="calm">Calm</option>
                  <option value="happy">Happy</option>
                  <option value="serious">Serious</option>
                </select>
              </div>

              <div>
                <div className="mb-1 flex justify-between">
                  <label className="font-medium text-[#292923]">
                    Speaking Pace
                  </label>
                  <span className="font-mono-num text-[#986443]">
                    {pace.toFixed(2)}x
                  </span>
                </div>
                <input
                  type="range"
                  min={0.75}
                  max={1.35}
                  step={0.05}
                  value={pace}
                  onChange={(e) => setPace(Number(e.target.value))}
                  className="w-full accent-[#986443]"
                />
              </div>
            </div>

            <div className="rounded-lg border border-[#EBE4D7] bg-[#FFFFFF] p-3">
              <p className="font-mono-num text-[11px] font-semibold text-[#7D796D]">
                REQUEST PREVIEW
              </p>
              <pre className="font-mono-num mt-1.5 overflow-x-auto text-[11px] text-[#292923]">
{JSON.stringify(
  {
    model,
    language,
    expression,
    pace,
    outputs: ["baseline.wav", "variant.wav"],
  },
  null,
  2
)}
              </pre>
            </div>
          </Card>
        </div>
      </div>
    </AppShell>
  );
}
