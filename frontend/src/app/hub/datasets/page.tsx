"use client";

import React, { useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import {
  ArrowRight,
  AudioWaveform,
  BarChart3,
  FlaskConical,
  Landmark,
  Layers,
  Mic,
  Pause,
  Play,
  Plus,
  Search,
  Wind,
} from "lucide-react";
import DatasetTools from "@/components/dataset-tools";
import { AppShell } from "@/components/app-shell";
import { WorkspaceLinks } from "@/components/workspace-links";
import { Button, Card } from "@/components/ui/primitives";
import { api, useWorkspace } from "@/lib/api";

interface AtlasResource {
  id: string;
  title: string;
  category: string;
  language: string;
  speechType: string;
  license: string;
  access: string;
  version: string;
  description: string;
  motif: "arch" | "mic" | "breath" | "script";
  peaks: number[];
  isBackend?: boolean;
}

const EXAMPLE_ATLAS_RESOURCES: AtlasResource[] = [
  {
    id: "ex_indian_reliability",
    title: "Indian Speech Reliability",
    category: "Benchmark",
    language: "Hindi",
    speechType: "Mixed",
    license: "Illustrative",
    access: "Illustration",
    version: "v1.0",
    description:
      "Illustrative category for Indian speech reliability and robustness studies.",
    motif: "arch",
    peaks: [
      0.2, 0.45, 0.7, 0.35, 0.8, 0.55, 0.2, 0.1, 0.6, 0.85, 0.5, 0.3, 0.75,
      0.9, 0.4, 0.15, 0.5, 0.7, 0.6, 0.3, 0.8, 0.45, 0.2, 0.6, 0.7, 0.35,
    ],
  },
  {
    id: "ex_human_refs",
    title: "Human Speech References",
    category: "Reference",
    language: "English, Hindi",
    speechType: "Human",
    license: "Illustrative",
    access: "Illustration",
    version: "v0.4",
    description:
      "Illustrative category for rights-attested human speech references.",
    motif: "mic",
    peaks: [
      0.15, 0.3, 0.55, 0.75, 0.6, 0.4, 0.25, 0.65, 0.8, 0.7, 0.35, 0.15, 0.5,
      0.85, 0.65, 0.45, 0.3, 0.6, 0.75, 0.55, 0.25, 0.4, 0.6, 0.45, 0.2, 0.15,
    ],
  },
  {
    id: "ex_breath_pause",
    title: "Breath & Pause Annotations",
    category: "Annotation",
    language: "Hindi, English",
    speechType: "Human",
    license: "Illustrative",
    access: "Illustration",
    version: "v0.9",
    description:
      "Illustrative category for independently reviewed breath and pause annotations.",
    motif: "breath",
    peaks: [
      0.1, 0.2, 0.6, 0.8, 0.4, 0.1, 0.08, 0.12, 0.7, 0.85, 0.55, 0.15, 0.1,
      0.65, 0.75, 0.45, 0.2, 0.08, 0.5, 0.7, 0.6, 0.35, 0.1, 0.3, 0.4, 0.2,
    ],
  },
  {
    id: "ex_codemixed",
    title: "Code-mixed Speech",
    category: "Corpus",
    language: "Hindi-English",
    speechType: "Mixed",
    license: "Illustrative",
    access: "Illustration",
    version: "v1.1",
    description:
      "Illustrative category for testing Hindi–English code-mixed speech.",
    motif: "script",
    peaks: [
      0.3, 0.6, 0.8, 0.5, 0.7, 0.85, 0.4, 0.2, 0.55, 0.75, 0.65, 0.3, 0.15,
      0.6, 0.8, 0.7, 0.45, 0.25, 0.5, 0.65, 0.4, 0.2, 0.55, 0.7, 0.4, 0.2,
    ],
  },
];

function MotifThumbnail({ motif }: { motif: AtlasResource["motif"] }) {
  if (motif === "script") {
    return (
      <div className="flex h-16 w-24 shrink-0 items-center justify-center rounded-lg border border-[#D8CEC0] bg-[#EFE8DC] font-serif-editorial text-xl font-semibold text-[#625A50]">
        अ / A
      </div>
    );
  }
  const Icon = motif === "arch" ? Landmark : motif === "mic" ? Mic : Wind;
  return (
    <div className="flex h-16 w-24 shrink-0 items-center justify-center rounded-lg border border-[#D8CEC0] bg-gradient-to-br from-[#EFE8DC] to-[#D8CEC0]/70 text-[#75492F]">
      <Icon className="h-6 w-6 opacity-80" />
    </div>
  );
}

export default function SpeechAtlasPage() {
  const { data, error, refresh } = useWorkspace();
  const [query, setQuery] = useState("");
  const [langFilter, setLangFilter] = useState("All");
  const [typeFilter, setTypeFilter] = useState("All");
  const [licenseFilter, setLicenseFilter] = useState("All");

  const [showCreate, setShowCreate] = useState(false);
  const [name, setName] = useState("");
  const [language, setLanguage] = useState("hi-IN");
  const [license, setLicense] = useState("");
  const [notice, setNotice] = useState("");

  const [inspectorTab, setInspectorTab] = useState<"listen" | "metadata" | "files">("listen");
  const [isPlaying, setIsPlaying] = useState(false);
  const audioCtxRef = useRef<AudioContext | null>(null);
  const oscillatorRef = useRef<OscillatorNode | null>(null);
  useEffect(()=>()=>{oscillatorRef.current?.stop();void audioCtxRef.current?.close();},[]);

  const create = async () => {
    try {
      await api("/datasets", { name, language, license });
      setShowCreate(false);
      setName("");
      setLicense("");
      setNotice("Private dataset created.");
      refresh();
    } catch (e) {
      setNotice(e instanceof Error ? e.message : "Unable to save.");
    }
  };

  const allResources: AtlasResource[] = useMemo(() => {
    const backendItems: AtlasResource[] = data.datasets.map((ds, idx) => ({
      id: ds.id,
      title: ds.name,
      category: ds.category || "Private Dataset",
      language: ds.language,
      speechType: "Private",
      license: ds.license || "Private",
      access: ds.visibility,
      version: ds.version,
      description: `${ds.samples} samples • ${ds.totalDurationSec}s • ${ds.format} ${ds.sampleRateHz} Hz`,
      motif: idx % 2 === 0 ? "mic" : "arch",
      peaks: EXAMPLE_ATLAS_RESOURCES[idx % EXAMPLE_ATLAS_RESOURCES.length].peaks,
      isBackend: true,
    }));
    return [...backendItems, ...EXAMPLE_ATLAS_RESOURCES];
  }, [data.datasets]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return allResources.filter((r) => {
      if (langFilter !== "All" && !r.language.toLowerCase().includes(langFilter.toLowerCase()) && !(langFilter === "Hindi" && r.language.toLowerCase().startsWith("hi-")) && !(langFilter === "English" && r.language.toLowerCase().startsWith("en-")))
        return false;
      if (typeFilter !== "All" && r.speechType.toLowerCase() !== typeFilter.toLowerCase())
        return false;
      if (licenseFilter !== "All" && r.license !== licenseFilter) return false;
      if (
        q &&
        !r.title.toLowerCase().includes(q) &&
        !r.description.toLowerCase().includes(q) &&
        !r.language.toLowerCase().includes(q)
      ) {
        return false;
      }
      return true;
    });
  }, [allResources, query, langFilter, typeFilter, licenseFilter]);

  const [selectedId, setSelectedId] = useState<string>(EXAMPLE_ATLAS_RESOURCES[0].id);
  const selected =
    filtered.find((r) => r.id === selectedId) ?? filtered[0] ?? EXAMPLE_ATLAS_RESOURCES[0];

  const togglePlayPreview = () => {
    if (selected.isBackend) return;
    if (isPlaying) {
      oscillatorRef.current?.stop();
      setIsPlaying(false);
      return;
    }
    try {
      const ctx = audioCtxRef.current ?? new AudioContext();
      audioCtxRef.current = ctx;
      if (ctx.state === "suspended") ctx.resume();
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = "sine";
      osc.frequency.setValueAtTime(144, ctx.currentTime);
      gain.gain.setValueAtTime(0.0001, ctx.currentTime);
      selected.peaks.forEach((p, idx) => {
        gain.gain.linearRampToValueAtTime(p * 0.025, ctx.currentTime + idx * 0.12);
      });
      gain.gain.linearRampToValueAtTime(0.0001, ctx.currentTime + 3.2);
      osc.connect(gain);
      gain.connect(ctx.destination);
      oscillatorRef.current = osc;
      osc.onended = () => {
        if (oscillatorRef.current === osc) { oscillatorRef.current = null; setIsPlaying(false); }
        osc.disconnect(); gain.disconnect();
      };
      osc.start();
      osc.stop(ctx.currentTime + 3.2);
      setIsPlaying(true);
    } catch {
      setIsPlaying(false);
      setNotice("Unable to play synthetic tone.");
    }
  };

  // Dark Contextual Inspector (Reference Image 2 Right Pane)
  const inspectorNode = (
    <div className="flex h-full flex-col justify-between p-6">
      <div className="space-y-5">
        <div>
          <h2 className="font-serif-editorial text-2xl font-semibold tracking-tight text-[#F5F0E7]">
            {selected.title}
          </h2>
          <p className="mt-0.5 text-xs text-[#C5BDB0]">
            {selected.isBackend ? "Private workspace dataset" : "Illustrative dataset category — no downloadable corpus"}
          </p>
        </div>

        {/* Inspector Tabs */}
        <div className="flex items-center gap-6 border-b border-[#48463E]">
          {(["listen", "metadata", "files"] as const).map((t) => (
            <button
              key={t}
              type="button"
              onClick={() => setInspectorTab(t)}
              className={`relative pb-2.5 text-xs font-medium capitalize transition-colors cursor-pointer ${
                inspectorTab === t ? "text-[#E4B343]" : "text-[#C5BDB0] hover:text-[#F5F0E7]"
              }`}
            >
              {t}
              {inspectorTab === t && (
                <span className="absolute bottom-0 left-0 right-0 h-[2px] bg-[#E4B343]" />
              )}
            </button>
          ))}
        </div>

        {inspectorTab === "listen" && (
          <div className="space-y-5">
            {/* Gold Playback + Golden Waveform */}
            <div className="flex items-center gap-3.5 pt-2">
              <button
                type="button"
                onClick={togglePlayPreview}
                disabled={selected.isBackend}
                title={selected.isBackend ? "Open Files to play actual recordings" : "Synthetic tone preview"}
                className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-[#E4B343] text-[#201F1B] transition-colors hover:bg-[#D5A12F] cursor-pointer"
                aria-label={isPlaying ? "Pause synthetic tone preview" : "Play synthetic tone preview"}
              >
                {isPlaying ? (
                  <Pause className="h-4 w-4" />
                ) : (
                  <Play className="h-4 w-4 translate-x-[1px]" />
                )}
              </button>

              <div className="flex-1">
                <svg viewBox="0 0 260 64" className="h-16 w-full" preserveAspectRatio="none">
                  <line x1="0" y1="32" x2="260" y2="32" stroke="#48463E" strokeWidth="1" />
                  {selected.peaks.map((p, idx) => {
                    const x = idx * 10 + 2;
                    const h = Math.max(4, p * 56);
                    return (
                      <rect
                        key={idx}
                        x={x}
                        y={Number((32 - h / 2).toFixed(1))}
                        width={4}
                        height={Number(h.toFixed(1))}
                        rx={1}
                        fill="#E4B343"
                        fillOpacity={isPlaying ? 0.95 : 0.8}
                      />
                    );
                  })}
                </svg>
                <div className="mt-1 flex justify-between border-t border-[#48463E] pt-1 font-mono-num text-[10px] text-[#C5BDB0]">
                  <span>0:00</span>
                  <span>{selected.isBackend?"Illustration":"0:03"}</span>
                </div>
              </div>
            </div>

            <p className="text-center font-serif-editorial text-xs italic text-[#C5BDB0]">
              {selected.isBackend?"Illustrative envelope only. Open Files to listen to actual recordings.":"Illustrative envelope and synthetic tone — not measured audio"}
            </p>

            {/* Metadata Table */}
            <div className="divide-y divide-[#48463E]/60 border-t border-[#48463E]/60 text-xs">
              <div className="flex justify-between py-2.5">
                <span className="text-[#C5BDB0]">Language</span>
                <span className="font-medium text-[#F5F0E7]">{selected.language}</span>
              </div>
              <div className="flex justify-between py-2.5">
                <span className="text-[#C5BDB0]">Type</span>
                <span className="font-medium text-[#F5F0E7]">{selected.category}</span>
              </div>
              <div className="flex justify-between py-2.5">
                <span className="text-[#C5BDB0]">Access</span>
                <span className="font-medium text-[#F5F0E7]">{selected.access}</span>
              </div>
              <div className="flex justify-between py-2.5">
                <span className="text-[#C5BDB0]">Version</span>
                <span className="font-mono-num font-medium text-[#F5F0E7]">
                  {selected.version}
                </span>
              </div>
            </div>
          </div>
        )}

        {inspectorTab === "metadata" && (
          <div className="space-y-3 text-xs text-[#C5BDB0]">
            <p>{selected.description}</p>
            <div className="rounded-lg border border-[#48463E] bg-[#292923] p-3 space-y-1.5">
              <p>
                <strong className="text-[#F5F0E7]">License:</strong> {selected.license}
              </p>
              <p>
                <strong className="text-[#F5F0E7]">Speech Type:</strong> {selected.speechType}
              </p>
            </div>
          </div>
        )}

        {inspectorTab === "files" && (
          <div className="space-y-3 text-xs text-[#C5BDB0]">
            <p>
              {selected.isBackend
                ? "Run technical integrity checks on uploaded WAV/MP3 files."
                : "Illustrative category, not an available curated collection. Upload your own permitted private recordings to inspect files."}
            </p>
            {selected.isBackend &&
              (() => {
                const dsObj = data.datasets.find((d) => d.id === selected.id);
                return dsObj ? (
                  <DatasetTools
                    dataset={dsObj}
                    samples={data.samples}
                    onChange={refresh}
                  />
                ) : null;
              })()}
          </div>
        )}
      </div>

      {/* Bottom Inspector Actions */}
      <div className="mt-6 grid grid-cols-2 gap-2.5 border-t border-[#48463E] pt-5">
        <Link
          href="/labs/stress"
          className="inline-flex h-10 items-center justify-center gap-1.5 rounded-lg bg-[#E4B343] px-3 text-xs font-semibold text-[#201F1B] transition-colors hover:bg-[#D5A12F]"
        >
          <span>Use in experiment</span>
          <ArrowRight className="h-3.5 w-3.5" />
        </Link>
        <Link
          href="/labs/anatomy"
          className="inline-flex h-10 items-center justify-center rounded-lg border border-[#48463E] bg-transparent px-3 text-xs font-medium text-[#F5F0E7] transition-colors hover:bg-[#2E2C26]"
        >
          View dataset
        </Link>
      </div>
    </div>
  );

  return (
    <AppShell inspector={inspectorNode}>
      <div className="flex h-full flex-col justify-between space-y-6">
        <div className="space-y-5">
          {/* Editorial Title Row */}
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div>
              <h1 className="font-serif-editorial text-4xl font-semibold tracking-tight text-[#292923]">
                Speech atlas
              </h1>
              <p className="mt-1 text-sm text-[#625A50]">
                Discover, inspect and reuse speech data.
              </p>
            </div>
            <Button
              variant="primary"
              size="md"
              onClick={() => setShowCreate(!showCreate)}
            >
              <Plus className="h-4 w-4" />
              New dataset
            </Button>
          </div>

          <WorkspaceLinks/>
          <p className="text-xs text-[#625A50]">Example dataset categories and waveforms are illustrations, not curated or measured audio. Select your actual recordings in Voice Anatomy to listen and inspect them.</p>
          {showCreate && (
            <Card className="p-4 space-y-3 border-[#75492F]/40">
              <h2 className="text-sm font-semibold text-[#292923]">
                Create Private Dataset
              </h2>
              <div className="grid gap-3 sm:grid-cols-3 text-xs">
                <input
                  type="text"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="Dataset slug (e.g. hi-bank-numbers-v1)"
                  className="rounded-lg border border-[#9C8E7E] bg-[#FFFFFF] px-3 py-2"
                />
                <input
                  type="text"
                  value={language}
                  onChange={(e) => setLanguage(e.target.value)}
                  placeholder="Language (e.g. hi-IN)"
                  className="rounded-lg border border-[#9C8E7E] bg-[#FFFFFF] px-3 py-2"
                />
                <input
                  type="text"
                  value={license}
                  onChange={(e) => setLicense(e.target.value)}
                  placeholder="License & Consent note"
                  className="rounded-lg border border-[#9C8E7E] bg-[#FFFFFF] px-3 py-2"
                />
              </div>
              <div className="flex items-center justify-between">
                <p className="text-[11px] text-[#625A50]">
                  Recordings are private by default and stored via the Shruti backend.
                </p>
                <Button variant="primary" size="sm" onClick={create}>
                  Save dataset
                </Button>
              </div>
            </Card>
          )}

          {(notice || error) && (
            <p role="status" className="text-xs text-[#75492F]">
              {notice || error}
            </p>
          )}

          {/* Search & Filters */}
          <div className="flex flex-wrap items-center gap-2.5">
            <div className="relative min-w-[220px] flex-1">
              <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#70675C]" />
              <input
                type="text"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Search datasets..."
                className="h-10 w-full rounded-lg border border-[#D8CEC0] bg-[#FFFDFA] pl-9 pr-3 text-xs text-[#292923] placeholder:text-[#70675C] focus:border-[#75492F] focus:outline-none"
              />
            </div>

            <select
              value={langFilter}
              onChange={(e) => setLangFilter(e.target.value)}
              className="h-10 rounded-lg border border-[#D8CEC0] bg-[#FFFDFA] px-3 text-xs text-[#292923]"
            >
              <option value="All">All languages</option>
              <option value="Hindi">Hindi</option>
              <option value="English">English</option>
            </select>

            <select
              value={typeFilter}
              onChange={(e) => setTypeFilter(e.target.value)}
              className="h-10 rounded-lg border border-[#D8CEC0] bg-[#FFFDFA] px-3 text-xs text-[#292923]"
            >
              <option value="All">Speech type</option>
              <option value="Human">Human</option>
              <option value="Mixed">Mixed</option>
              <option value="Private">Private</option>
            </select>

            <select
              value={licenseFilter}
              onChange={(e) => setLicenseFilter(e.target.value)}
              className="h-10 rounded-lg border border-[#D8CEC0] bg-[#FFFDFA] px-3 text-xs text-[#292923]"
            >
              <option value="All">License</option>
              {[...new Set(allResources.map(r=>r.license))].map(l=><option key={l} value={l}>{l}</option>)}
            </select>
          </div>

          <p className="font-serif-editorial text-xs font-medium text-[#75492F]">
            {data.datasets.length > 0 ? "Workspace & example resources" : "Example resources"}
          </p>

          {/* Horizontal Editorial Resource Rows */}
          <div className="space-y-3">
            {!filtered.length&&<Card className="p-4 text-sm text-[#625A50]">No matching datasets.</Card>}
            {filtered.map((item) => {
              const isSelected = selected.id === item.id;
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => {oscillatorRef.current?.stop();setIsPlaying(false);setSelectedId(item.id);}}
                  className={`flex w-full flex-col gap-4 rounded-xl border p-3.5 text-left transition-all sm:flex-row sm:items-center cursor-pointer ${
                    isSelected
                      ? "border-[#75492F] bg-[#FFFDFA] shadow-[0_2px_10px_rgba(117,73,47,0.08)]"
                      : "border-[#D8CEC0] bg-[#FFFDFA]/80 hover:border-[#9C8E7E] hover:bg-[#FFFDFA]"
                  }`}
                >
                  <MotifThumbnail motif={item.motif} />

                  <div className="min-w-0 flex-1">
                    <h3 className="font-serif-editorial text-base font-semibold text-[#292923]">
                      {item.title}
                    </h3>
                    <p className="text-[11px] font-medium text-[#70675C]">
                      {item.category} • {item.language}
                    </p>
                    <p className="mt-1 line-clamp-2 text-xs text-[#625A50]">
                      {item.description}
                    </p>
                  </div>

                  {/* Miniature Waveform + Spectrogram Strip */}
                  <div className="hidden w-40 shrink-0 space-y-1.5 sm:block">
                    <svg viewBox="0 0 160 28" className="h-7 w-full" preserveAspectRatio="none">
                      {item.peaks.slice(0, 20).map((p, i) => {
                        const h = Math.max(3, p * 24);
                        return (
                          <rect
                            key={i}
                            x={i * 8 + 1}
                            y={Number((14 - h / 2).toFixed(1))}
                            width={3}
                            height={Number(h.toFixed(1))}
                            rx={1}
                            fill="#75492F"
                            fillOpacity={0.75}
                          />
                        );
                      })}
                    </svg>
                    <div
                      className="h-5 w-full rounded border border-[#D8CEC0]"
                      style={{
                        background:
                          "linear-gradient(90deg, #292923 0%, #986443 22%, #E4B343 45%, #292923 64%, #986443 82%, #292923 100%)",
                      }}
                    />
                  </div>
                </button>
              );
            })}
          </div>
        </div>

        {/* Bottom Workflow Strip */}
        <div className="flex flex-wrap items-center gap-3 border-t border-[#D8CEC0] pt-4 text-xs">
          <span className="inline-flex items-center gap-1.5 rounded-lg border border-[#E4B343]/50 bg-[#FCEDD0] px-3 py-1.5 font-semibold text-[#292923]">
            <Layers className="h-3.5 w-3.5 text-[#75492F]" />
            Dataset
          </span>
          <ArrowRight className="h-3.5 w-3.5 text-[#9C8E7E]" />
          <Link
            href="/labs/anatomy"
            className="inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 font-medium text-[#625A50] hover:bg-[#EFE8DC] hover:text-[#292923]"
          >
            <AudioWaveform className="h-3.5 w-3.5" />
            Inspect
          </Link>
          <ArrowRight className="h-3.5 w-3.5 text-[#9C8E7E]" />
          <Link
            href="/labs/stress"
            className="inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 font-medium text-[#625A50] hover:bg-[#EFE8DC] hover:text-[#292923]"
          >
            <FlaskConical className="h-3.5 w-3.5" />
            Benchmark
          </Link>
          <ArrowRight className="h-3.5 w-3.5 text-[#9C8E7E]" />
          <Link
            href="/labs/comparison"
            className="inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 font-medium text-[#625A50] hover:bg-[#EFE8DC] hover:text-[#292923]"
          >
            <BarChart3 className="h-3.5 w-3.5" />
            Compare
          </Link>
        </div>
      </div>
    </AppShell>
  );
}
