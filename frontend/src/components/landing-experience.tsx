"use client";

import React, { useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { AnimatePresence, motion } from "framer-motion";
import gsap from "gsap";
import {
  ArrowRight,
  AudioWaveform,
  BarChart3,
  ExternalLink,
  FlaskConical,
  Mic,
  Pause,
  Search,
} from "lucide-react";
import { MynaLogo } from "@/components/myna-logo";
import { TopNavbar } from "@/components/top-navbar";
import { HeroBirdScene } from "@/components/hero-bird-scene";

type HubTab = "Datasets" | "Benchmarks" | "Models" | "Toolkits";

interface CollectionCard {
  id: string;
  tab: HubTab;
  title: string;
  description: string;
  language: string;
  speechType: "Human" | "Synthetic" | "Mixed";
  license: string;
  tagLeft: string;
  tagRight: string;
  href: string;
  icon: React.ComponentType<{ className?: string }>;
}

const COLLECTIONS: CollectionCard[] = [
  {
    id: "col_indian_reliability",
    tab: "Datasets",
    title: "Indian Speech Reliability",
    description:
      "Curated speech data for evaluating model reliability in Indian language scenarios.",
    language: "Hindi",
    speechType: "Mixed",
    license: "CC-BY-4.0",
    tagLeft: "Hindi",
    tagRight: "Benchmark",
    href: "/hub/datasets",
    icon: AudioWaveform,
  },
  {
    id: "col_human_refs",
    tab: "Datasets",
    title: "Human Speech References",
    description:
      "High-quality human speech references for analysis, modeling, and evaluation.",
    language: "Hindi",
    speechType: "Human",
    license: "Restricted Research",
    tagLeft: "Hindi",
    tagRight: "Reference",
    href: "/hub/profiles",
    icon: Mic,
  },
  {
    id: "col_breath_pause",
    tab: "Datasets",
    title: "Breath & Pause Annotations",
    description:
      "Annotated speech with breath and pause events for research and model development.",
    language: "Hindi",
    speechType: "Human",
    license: "Apache-2.0",
    tagLeft: "Hindi",
    tagRight: "Reference",
    href: "/labs/anatomy",
    icon: Pause,
  },
  {
    id: "col_bm_indian",
    tab: "Benchmarks",
    title: "Indian Speech Reliability Suite",
    description:
      "Controlled currency, date, OTP, and code-mixed Hinglish evaluation cases.",
    language: "Hindi",
    speechType: "Synthetic",
    license: "CC-BY-4.0",
    tagLeft: "hi-IN / en-IN",
    tagRight: "Benchmark",
    href: "/labs/stress",
    icon: FlaskConical,
  },
  {
    id: "col_bm_breath",
    tab: "Benchmarks",
    title: "Breath Variability Benchmark",
    description:
      "Measures breath duration distributions and intensity variance across utterance lengths.",
    language: "Hindi",
    speechType: "Mixed",
    license: "Apache-2.0",
    tagLeft: "Acoustic",
    tagRight: "Benchmark",
    href: "/labs/stress#breath",
    icon: AudioWaveform,
  },
  {
    id: "col_bm_repeat",
    tab: "Benchmarks",
    title: "5x Repeat Confirmation",
    description:
      "Interleaved baseline vs. variant runs to confirm operational regressions.",
    language: "Code-mixed",
    speechType: "Synthetic",
    license: "Apache-2.0",
    tagLeft: "Multilingual",
    tagRight: "Protocol",
    href: "/labs/stress#repeat",
    icon: BarChart3,
  },
  {
    id: "col_mod_saaras",
    tab: "Models",
    title: "Sarvam Saaras STT",
    description:
      "Automated multilingual speech transcription paired with human verification.",
    language: "Code-mixed",
    speechType: "Mixed",
    license: "API Adapter",
    tagLeft: "STT",
    tagRight: "Sarvam AI",
    href: "/hub/models",
    icon: Mic,
  },
  {
    id: "col_mod_silero",
    tab: "Models",
    title: "Silero VAD + DSP",
    description:
      "Speech/non-speech segmentation combined with F0 pitch and RMS energy extraction.",
    language: "All",
    speechType: "Mixed",
    license: "MIT",
    tagLeft: "DSP",
    tagRight: "Local",
    href: "/hub/models",
    icon: AudioWaveform,
  },
  {
    id: "col_tool_anatomy",
    tab: "Toolkits",
    title: "Voice Anatomy Inspector",
    description:
      "Browser-native PCM decoding, waveform zoom, and candidate breath verification.",
    language: "All",
    speechType: "Mixed",
    license: "MIT",
    tagLeft: "Web Audio",
    tagRight: "Toolkit",
    href: "/labs/anatomy",
    icon: AudioWaveform,
  },
];

export function LandingExperience() {
  const rootRef = useRef<HTMLDivElement | null>(null);
  const router = useRouter();

  const [hubQuery, setHubQuery] = useState("");
  const [activeTab, setActiveTab] = useState<HubTab>("Datasets");
  const [langFilter, setLangFilter] = useState("All");
  const [typeFilter, setTypeFilter] = useState("All");
  const [licenseFilter, setLicenseFilter] = useState("All");

  useEffect(() => {
    const ctx = gsap.context(() => {
      gsap.from(".hero-stagger", {
        y: 12,
        opacity: 0,
        duration: 0.45,
        stagger: 0.07,
        ease: "power3.out",
      });
    }, rootRef);

    return () => ctx.revert();
  }, []);

  const filteredCollections = useMemo(() => {
    const q = hubQuery.trim().toLowerCase();
    return COLLECTIONS.filter((c) => {
      if (c.tab !== activeTab) return false;
      if (langFilter !== "All" && c.language !== langFilter && c.language !== "All")
        return false;
      if (typeFilter !== "All" && c.speechType !== typeFilter) return false;
      if (licenseFilter !== "All" && c.license !== licenseFilter) return false;
      if (
        q &&
        !c.title.toLowerCase().includes(q) &&
        !c.description.toLowerCase().includes(q) &&
        !c.language.toLowerCase().includes(q)
      ) {
        return false;
      }
      return true;
    });
  }, [activeTab, hubQuery, langFilter, typeFilter, licenseFilter]);

  const handleHubSearch = (e: React.FormEvent) => {
    e.preventDefault();
    if (hubQuery.trim()) {
      router.push(`/hub/datasets?q=${encodeURIComponent(hubQuery.trim())}`);
    }
  };

  return (
    <div ref={rootRef} className="min-h-screen bg-[#F5F0E7] text-[#292923]">
      <TopNavbar />

      {/* HERO SECTION */}
      <section className="relative overflow-hidden border-b border-[#D8CEC0]">
        <div className="mx-auto grid max-w-[1280px] items-center gap-8 px-4 pt-10 pb-6 sm:px-6 lg:grid-cols-12 lg:px-12 lg:pt-12 lg:pb-8">
          {/* Left: 6 columns */}
          <div className="space-y-5 lg:col-span-6">
            <div className="hero-stagger flex items-center gap-2.5">
              <span className="h-4 w-[3px] rounded-full bg-[#E4B343]" />
              <span className="text-sm font-medium text-[#625A50]">
                Voice AI developer platform
              </span>
            </div>

            <h1 className="hero-stagger text-[42px] font-bold leading-[1.04] tracking-[-0.03em] text-[#292923] sm:text-[60px]">
              Listen deeper.
              <br />
              Build better.
            </h1>

            <p className="hero-stagger max-w-md text-[16px] leading-[1.55] text-[#625A50]">
              Explore speech datasets, analyze acoustic behavior, and benchmark
              voice models.
            </p>

            <div className="hero-stagger flex flex-wrap items-center gap-3 pt-2">
              <motion.div whileHover={{ y: -1 }} whileTap={{ scale: 0.98 }}>
                <Link
                  href="/hub/datasets"
                  className="inline-flex h-11 items-center gap-2 rounded-lg bg-[#75492F] px-5 text-[14px] font-medium text-[#FFFFFF] transition-colors hover:bg-[#633D28]"
                >
                  <span>Explore Hub</span>
                  <ArrowRight className="h-4 w-4" />
                </Link>
              </motion.div>

              <motion.div whileHover={{ y: -1 }} whileTap={{ scale: 0.98 }}>
                <Link
                  href="/dashboard"
                  className="inline-flex h-11 items-center gap-2 rounded-lg border border-[#9C8E7E] bg-[#FFFDFA] px-5 text-[14px] font-medium text-[#292923] transition-colors hover:bg-[#EFE8DC]"
                >
                  <span>Open Workspace</span>
                  <ExternalLink className="h-3.5 w-3.5 text-[#625A50]" />
                </Link>
              </motion.div>
            </div>
          </div>

          {/* Right: 6 columns — 6-Layer Transparent Myna & Continuous Branch Scene */}
          <div className="hero-stagger lg:col-span-6">
            <HeroBirdScene />
          </div>
        </div>
      </section>

      {/* EXPLORE THE VOICE RESEARCH HUB SECTION */}
      <section className="bg-[#FFFDFA] border-b border-[#D8CEC0]">
        <div className="mx-auto max-w-[1280px] px-4 py-10 sm:px-6 lg:px-12 lg:py-12">
          <h2 className="text-2xl font-bold tracking-tight text-[#292923] sm:text-[28px]">
            Explore the voice research hub
          </h2>

          {/* Search Row */}
          <form onSubmit={handleHubSearch} className="mt-4 flex items-center gap-3">
            <div className="relative flex-1">
              <Search className="pointer-events-none absolute left-4 top-1/2 h-4 w-4 -translate-y-1/2 text-[#70675C]" />
              <input
                type="text"
                value={hubQuery}
                onChange={(e) => setHubQuery(e.target.value)}
                placeholder="Search datasets, models, benchmarks..."
                className="h-12 w-full rounded-lg border border-[#D8CEC0] bg-[#FFFFFF] pl-11 pr-4 text-sm text-[#292923] placeholder:text-[#70675C] focus:border-[#75492F] focus:outline-none"
              />
            </div>
            <button
              type="submit"
              className="h-12 rounded-lg bg-[#75492F] px-6 text-sm font-medium text-[#FFFFFF] transition-colors hover:bg-[#633D28] cursor-pointer"
            >
              Search
            </button>
          </form>

          {/* Resource Tabs */}
          <div className="mt-5 flex items-center gap-6 border-b border-[#D8CEC0]">
            {(["Datasets", "Benchmarks", "Models", "Toolkits"] as HubTab[]).map(
              (tab) => {
                const active = activeTab === tab;
                return (
                  <button
                    key={tab}
                    type="button"
                    onClick={() => setActiveTab(tab)}
                    className={`relative pb-3 text-sm font-medium transition-colors cursor-pointer ${
                      active
                        ? "text-[#292923]"
                        : "text-[#625A50] hover:text-[#292923]"
                    }`}
                  >
                    {tab}
                    {active && (
                      <motion.span
                        layoutId="hub-tab-underline"
                        transition={{ type: "spring", stiffness: 420, damping: 32 }}
                        className="absolute bottom-0 left-0 right-0 h-[2px] bg-[#75492F]"
                      />
                    )}
                  </button>
                );
              }
            )}
          </div>

          {/* Filter Rail + Collections Grid */}
          <div className="mt-6 grid gap-8 lg:grid-cols-12">
            {/* Left Filter Rail (3 cols) */}
            <div className="space-y-4 lg:col-span-3">
              <div>
                <label className="mb-1.5 block text-xs font-semibold text-[#292923]">
                  Language
                </label>
                <select
                  value={langFilter}
                  onChange={(e) => setLangFilter(e.target.value)}
                  className="h-10 w-full rounded-lg border border-[#D8CEC0] bg-[#FFFFFF] px-3 text-xs text-[#292923] focus:border-[#75492F] focus:outline-none"
                >
                  <option value="All">All languages</option>
                  <option value="Hindi">Hindi</option>
                  <option value="Code-mixed">Code-mixed</option>
                </select>
              </div>

              <div>
                <label className="mb-1.5 block text-xs font-semibold text-[#292923]">
                  Speech type
                </label>
                <select
                  value={typeFilter}
                  onChange={(e) => setTypeFilter(e.target.value)}
                  className="h-10 w-full rounded-lg border border-[#D8CEC0] bg-[#FFFFFF] px-3 text-xs text-[#292923] focus:border-[#75492F] focus:outline-none"
                >
                  <option value="All">All speech types</option>
                  <option value="Human">Human</option>
                  <option value="Synthetic">Synthetic</option>
                  <option value="Mixed">Mixed</option>
                </select>
              </div>

              <div>
                <label className="mb-1.5 block text-xs font-semibold text-[#292923]">
                  License
                </label>
                <select
                  value={licenseFilter}
                  onChange={(e) => setLicenseFilter(e.target.value)}
                  className="h-10 w-full rounded-lg border border-[#D8CEC0] bg-[#FFFFFF] px-3 text-xs text-[#292923] focus:border-[#75492F] focus:outline-none"
                >
                  <option value="All">All licenses</option>
                  <option value="CC-BY-4.0">CC-BY-4.0</option>
                  <option value="Apache-2.0">Apache-2.0</option>
                  <option value="Restricted Research">Restricted Research</option>
                </select>
              </div>
            </div>

            {/* Right: Explore Collections (9 cols) */}
            <div className="lg:col-span-9">
              <div className="mb-3 flex items-center justify-between">
                <h3 className="text-sm font-semibold text-[#292923]">
                  Explore collections
                </h3>
                <Link
                  href="/hub/datasets"
                  className="text-xs font-medium text-[#75492F] hover:underline"
                >
                  View all →
                </Link>
              </div>

              <AnimatePresence mode="wait">
                <motion.div
                  key={`${activeTab}-${langFilter}-${typeFilter}-${licenseFilter}-${hubQuery}`}
                  initial={{ opacity: 0, y: 6 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, y: -4 }}
                  transition={{ duration: 0.18 }}
                  className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3"
                >
                  {filteredCollections.length === 0 ? (
                    <div className="col-span-full rounded-xl border border-[#D8CEC0] bg-[#F5F0E7]/50 p-6 text-center text-xs text-[#625A50]">
                      No matching collections.{" "}
                      <button
                        type="button"
                        onClick={() => {
                          setHubQuery("");
                          setLangFilter("All");
                          setTypeFilter("All");
                          setLicenseFilter("All");
                        }}
                        className="font-semibold text-[#75492F] underline cursor-pointer"
                      >
                        Clear filters
                      </button>
                    </div>
                  ) : (
                    filteredCollections.map((item) => {
                      const Icon = item.icon;
                      return (
                        <Link
                          key={item.id}
                          href={item.href}
                          className="group flex flex-col justify-between rounded-xl border border-[#D8CEC0] bg-[#FFFDFA] p-5 transition-all hover:-translate-y-0.5 hover:border-[#9C8E7E] hover:shadow-[0_4px_16px_rgba(41,41,35,0.06)]"
                        >
                          <div>
                            <div className="flex items-center gap-3">
                              <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-[#EFE8DC] text-[#75492F]">
                                <Icon className="h-4 w-4" />
                              </div>
                              <h4 className="text-[15px] font-semibold leading-snug text-[#292923]">
                                {item.title}
                              </h4>
                            </div>
                            <p className="mt-3 text-xs leading-relaxed text-[#625A50]">
                              {item.description}
                            </p>
                          </div>

                          <div className="mt-4 flex items-center justify-between pt-2">
                            <div className="flex items-center gap-1.5">
                              <span className="rounded-md bg-[#EFE8DC] px-2 py-0.5 text-[11px] font-medium text-[#625A50]">
                                {item.tagLeft}
                              </span>
                              <span className="rounded-md bg-[#FCEDD0] px-2 py-0.5 text-[11px] font-medium text-[#81521B]">
                                {item.tagRight}
                              </span>
                            </div>
                            <ArrowRight className="h-4 w-4 text-[#70675C] transition-transform group-hover:translate-x-0.5 group-hover:text-[#75492F]" />
                          </div>
                        </Link>
                      );
                    })
                  )}
                </motion.div>
              </AnimatePresence>
            </div>
          </div>
        </div>
      </section>

      {/* FROM DATASET TO EVIDENCE STRIP */}
      <section className="bg-[#F5F0E7]">
        <div className="mx-auto flex max-w-[1280px] flex-col gap-5 px-4 py-8 sm:px-6 lg:flex-row lg:items-center lg:justify-between lg:px-12">
          <div className="flex items-center gap-3">
            <span className="h-6 w-[3px] rounded-full bg-[#E4B343]" />
            <h2 className="text-xl font-bold tracking-tight text-[#292923]">
              From dataset to evidence
            </h2>
          </div>

          <div className="flex flex-wrap items-center gap-3 sm:gap-5">
            <Link
              href="/labs/anatomy"
              className="group inline-flex items-center gap-2.5 rounded-lg px-2 py-1.5 text-sm font-medium text-[#292923] transition-colors hover:bg-[#EFE8DC]"
            >
              <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-[#EFE8DC] text-[#75492F]">
                <AudioWaveform className="h-4 w-4" />
              </span>
              <span>Inspect speech</span>
            </Link>

            <ArrowRight className="h-4 w-4 text-[#9C8E7E]" />

            <Link
              href="/labs/stress"
              className="group inline-flex items-center gap-2.5 rounded-lg px-2 py-1.5 text-sm font-medium text-[#292923] transition-colors hover:bg-[#EFE8DC]"
            >
              <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-[#EFE8DC] text-[#75492F]">
                <FlaskConical className="h-4 w-4" />
              </span>
              <span>Run benchmarks</span>
            </Link>

            <ArrowRight className="h-4 w-4 text-[#9C8E7E]" />

            <Link
              href="/labs/comparison"
              className="group inline-flex items-center gap-2.5 rounded-lg px-2 py-1.5 text-sm font-medium text-[#292923] transition-colors hover:bg-[#EFE8DC]"
            >
              <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-[#EFE8DC] text-[#75492F]">
                <BarChart3 className="h-4 w-4" />
              </span>
              <span>Compare results</span>
            </Link>
          </div>
        </div>
      </section>

      {/* DEVELOPER INTEGRATION & FINAL CTA */}
      <section className="overflow-hidden border-t border-[#D8CEC0] bg-[#FFFDFA]">
        <div className="mx-auto grid max-w-[1280px] gap-10 px-4 py-14 sm:px-6 lg:grid-cols-12 lg:items-center lg:px-12">
          <div className="min-w-0 space-y-4 lg:col-span-5">
            <p className="font-mono-num text-[11px] font-semibold uppercase tracking-[0.12em] text-[#75492F]">
              Developer Infrastructure
            </p>
            <h2 className="text-2xl font-bold tracking-tight text-[#292923] sm:text-3xl">
              Start your next voice experiment.
            </h2>
            <p className="text-sm leading-relaxed text-[#625A50]">
              Connect private speech datasets to deterministic acoustic extraction,
              reusable voice profiles, and reproducible evaluation reports.
            </p>
            <div className="flex flex-wrap items-center gap-3 pt-2">
              <Link
                href="/dashboard"
                className="inline-flex h-11 items-center gap-2 rounded-lg bg-[#75492F] px-5 text-sm font-medium text-[#FFFFFF] transition-colors hover:bg-[#633D28]"
              >
                <span>Open Workspace</span>
                <ArrowRight className="h-4 w-4" />
              </Link>
              <Link
                href="/hub/benchmarks"
                className="inline-flex h-11 items-center rounded-lg border border-[#9C8E7E] bg-[#FFFDFA] px-5 text-sm font-medium text-[#75492F] transition-colors hover:bg-[#EFE8DC]"
              >
                Explore Benchmarks
              </Link>
            </div>
          </div>

          <div className="min-w-0 lg:col-span-7">
            <div className="overflow-hidden rounded-xl border border-[#48463E] bg-[#201F1B] text-[#F5F0E7]">
              <div className="flex items-center justify-between border-b border-[#48463E] px-4 py-2.5 text-[11px] text-[#C5BDB0]">
                <span className="font-mono-num">POST /api/v1/anatomy/inspect</span>
                <Link href="/api-playground" className="text-[#E4B343] hover:underline">
                  Open API Playground →
                </Link>
              </div>
              <pre className="overflow-x-auto p-4 font-mono-num text-xs leading-relaxed text-[#F5F0E7]">
{`import httpx

with open("sample.wav", "rb") as audio:
    res = httpx.post(
        "http://127.0.0.1:8000/api/v1/anatomy/inspect",
        files={"file": audio},
    )
print(res.json()["metrics"])`}
              </pre>
            </div>
          </div>
        </div>
      </section>

      {/* PUBLIC FOOTER */}
      <footer className="border-t border-[#D8CEC0] bg-[#F5F0E7]">
        <div className="mx-auto max-w-[1280px] px-4 py-12 sm:px-6 lg:px-12">
          <div className="grid gap-8 sm:grid-cols-2 lg:grid-cols-5">
            <div className="space-y-3 lg:col-span-2">
              <Link href="/" className="inline-flex items-center gap-2.5">
                <MynaLogo size={28} />
                <span className="text-lg font-bold tracking-tight text-[#292923]">
                  shruti.
                </span>
              </Link>
              <p className="max-w-xs text-xs leading-relaxed text-[#625A50]">
                Voice AI developer infrastructure for acoustic analysis, datasets,
                and reproducible speech experiments.
              </p>
              <p className="text-xs font-medium text-[#75492F]">
                Listen deeper. Build better.
              </p>
            </div>

            <div className="space-y-2 text-xs">
              <p className="font-semibold text-[#292923]">Explore</p>
              <ul className="space-y-1.5 text-[#625A50]">
                <li><Link href="/hub/datasets" className="hover:text-[#292923]">Datasets</Link></li>
                <li><Link href="/hub/models" className="hover:text-[#292923]">Models</Link></li>
                <li><Link href="/hub/benchmarks" className="hover:text-[#292923]">Benchmarks</Link></li>
                <li><Link href="/hub/profiles" className="hover:text-[#292923]">Voice Profiles</Link></li>
              </ul>
            </div>

            <div className="space-y-2 text-xs">
              <p className="font-semibold text-[#292923]">Engineering</p>
              <ul className="space-y-1.5 text-[#625A50]">
                <li><Link href="/labs/anatomy" className="hover:text-[#292923]">Voice Anatomy</Link></li>
                <li><Link href="/labs/stress" className="hover:text-[#292923]">Voice Stress Lab</Link></li>
                <li><Link href="/labs/comparison" className="hover:text-[#292923]">Comparison Lab</Link></li>
                <li><Link href="/studio" className="hover:text-[#292923]">Voice Studio</Link></li>
              </ul>
            </div>

            <div className="space-y-2 text-xs">
              <p className="font-semibold text-[#292923]">Developers</p>
              <ul className="space-y-1.5 text-[#625A50]">
                <li><Link href="/docs" className="hover:text-[#292923]">Documentation</Link></li>
                <li><Link href="/api-playground" className="hover:text-[#292923]">API Playground</Link></li>
                <li><Link href="/reports" className="hover:text-[#292923]">Reports Center</Link></li>
                <li>
                  <a
                    href="https://github.com/VedrajSingh21/shruti-platform"
                    target="_blank"
                    rel="noreferrer"
                    className="hover:text-[#292923]"
                  >
                    GitHub Repository
                  </a>
                </li>
              </ul>
            </div>
          </div>
        </div>
      </footer>
    </div>
  );
}
