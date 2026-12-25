"use client";

import React, { useState } from "react";
import { AppShell } from "@/components/app-shell";
import {
  Badge,
  Card,
  SectionHeader,
  StatusNotice,
} from "@/components/ui/primitives";

const ENDPOINTS = [
  {
    method: "POST",
    path: "/api/v1/anatomy/inspect",
    desc: "Upload WAV/MP3 and extract waveform, pitch (F0), energy, pauses, and candidate breath regions.",
    curl: `curl -X POST http://localhost:8000/api/v1/anatomy/inspect \\\n  -F "file=@sample.wav"`,
    python: `import httpx\n\nwith open("sample.wav", "rb") as f:\n    res = httpx.post("http://localhost:8000/api/v1/anatomy/inspect", files={"file": f})\nprint(res.json())`,
  },
  {
    method: "POST",
    path: "/api/v1/benchmarks/run",
    desc: "Queue a controlled benchmark (e.g. indian-speech-v1) against Sarvam Bulbul v4 Pro + Saaras.",
    curl: `curl -X POST http://localhost:8000/api/v1/benchmarks/run \\\n  -H "Content-Type: application/json" \\\n  -d '{"benchmark_slug":"indian-speech-v1","model":"bulbul-v4-pro","language":"hi-IN"}'`,
    python: `import httpx\n\nres = httpx.post(\n    "http://localhost:8000/api/v1/benchmarks/run",\n    json={"benchmark_slug": "indian-speech-v1", "model": "bulbul-v4-pro", "language": "hi-IN"},\n)\nprint(res.json())`,
  },
];

export default function ApiPlaygroundPage() {
  const [selected, setSelected] = useState(0);
  const [lang, setLang] = useState<"curl" | "python">("python");
  const ep = ENDPOINTS[selected];

  return (
    <AppShell>
      <div className="space-y-6">
        <SectionHeader
          eyebrow="Developer Resources"
          title="API Playground"
          description="Explore Shruti's FastAPI REST endpoints and copy ready-to-run client snippets."
        />

        <StatusNotice title="Backend Endpoint Target">
          Default local FastAPI target is <code>http://localhost:8000</code>, which
          we will build next.
        </StatusNotice>

        <div className="grid gap-5 lg:grid-cols-3">
          <div className="space-y-2">
            {ENDPOINTS.map((item, idx) => (
              <button
                key={item.path}
                onClick={() => setSelected(idx)}
                className={`w-full rounded-xl border p-3.5 text-left transition-colors cursor-pointer ${
                  selected === idx
                    ? "border-[#292923] bg-[#FAF7F2]"
                    : "border-[#DED5C5] bg-[#FFFFFF] hover:bg-[#FAF7F2]"
                }`}
              >
                <div className="flex items-center gap-2">
                  <Badge variant="gold">{item.method}</Badge>
                  <span className="font-mono-num text-xs font-semibold text-[#292923]">
                    {item.path}
                  </span>
                </div>
                <p className="mt-1.5 text-xs text-[#5C594F]">{item.desc}</p>
              </button>
            ))}
          </div>

          <Card className="p-5 space-y-4 lg:col-span-2">
            <div className="flex items-center justify-between">
              <span className="font-mono-num text-xs font-semibold text-[#292923]">
                {ep.method} {ep.path}
              </span>
              <div className="flex gap-1.5">
                {(["python", "curl"] as const).map((l) => (
                  <button
                    key={l}
                    onClick={() => setLang(l)}
                    className={`rounded-md px-2.5 py-1 text-xs font-medium cursor-pointer ${
                      lang === l
                        ? "bg-[#292923] text-[#F5F0E7]"
                        : "bg-[#EBE4D7] text-[#5C594F]"
                    }`}
                  >
                    {l === "python" ? "Python" : "cURL"}
                  </button>
                ))}
              </div>
            </div>

            <pre className="overflow-x-auto rounded-lg border border-[#DED5C5] bg-[#292923] p-4 font-mono-num text-xs text-[#F5F0E7]">
              {lang === "python" ? ep.python : ep.curl}
            </pre>
          </Card>
        </div>
      </div>
    </AppShell>
  );
}
