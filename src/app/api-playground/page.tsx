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
  {method:"GET",path:"/api/v1/health",desc:"Check the running local FastAPI server.",curl:"curl http://localhost:8000/api/v1/health",python:'import httpx\nprint(httpx.get("http://localhost:8000/api/v1/health").json())'},
  {method:"GET",path:"/api/v1/catalog",desc:"Public benchmark and model catalog, without private data.",curl:"curl http://localhost:8000/api/v1/catalog",python:'import httpx\nprint(httpx.get("http://localhost:8000/api/v1/catalog").json())'},
  {method:"POST",path:"/api/v1/anatomy/inspect",desc:"Authenticated PCM WAV upload with rights attestation. Use the signed-in Studio; session cookies and exact origin are required.",curl:"# Use your own authenticated session and the exact configured origin.\n# Never paste a session cookie into a public terminal log.",python:"# Use the authenticated Voice Anatomy upload form.\n# Server-side WAV analysis never calls Sarvam."},
  {method:"POST",path:"/api/v1/benchmarks/run",desc:"Save a benchmark draft without provider calls.",curl:'# Signed-in API body: {"benchmark_slug":"indian-speech-v1"}',python:'# Browser-backed authenticated API; no provider requests.'},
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
          Default local FastAPI target is <code>http://localhost:8000</code>, served by the local backend. Private routes require an authenticated same-origin session.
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
