"use client";

import React, { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { motion } from "framer-motion";
import gsap from "gsap";
import { ScrollTrigger } from "gsap/ScrollTrigger";
import { ArrowRight, ArrowUpRight, Search } from "lucide-react";
import { MynaLogo } from "@/components/myna-logo";
import { TopNavbar } from "@/components/top-navbar";
import { LandingSpecimen } from "@/components/landing-specimen";
import { AcousticPrism25D } from "@/components/acoustic-prism-25d";

gsap.registerPlugin(ScrollTrigger);

const PILLARS = [
  {
    num: "01",
    name: "Voice Anatomy",
    role: "Acoustic Inspection",
    summary:
      "Waveforms, pitch contours, pause distributions, and candidate breath verification.",
    href: "/labs/anatomy",
  },
  {
    num: "02",
    name: "Shruti Hub",
    role: "Datasets & Profiles",
    summary:
      "Technical dataset validation, reusable behavioral voice profiles, and experiment records.",
    href: "/hub/datasets",
  },
  {
    num: "03",
    name: "Voice Stress Lab",
    role: "Controlled Testing",
    summary:
      "Controlled Indian-language reliability, breath variability, and 5x repeat confirmation.",
    href: "/labs/stress",
  },
  {
    num: "04",
    name: "Comparison Lab",
    role: "Human vs. AI Evidence",
    summary:
      "Side-by-side acoustic distributions and blind-ready human listening assessments.",
    href: "/labs/comparison",
  },
];

const WORKFLOW_STEPS = [
  { step: "01", label: "Select data", href: "/hub/datasets" },
  { step: "02", label: "Inspect speech", href: "/labs/anatomy" },
  { step: "03", label: "Benchmark", href: "/labs/stress" },
  { step: "04", label: "Compare", href: "/labs/comparison" },
  { step: "05", label: "Export", href: "/reports" },
];

export function LandingExperience() {
  const rootRef = useRef<HTMLDivElement | null>(null);
  const router = useRouter();
  const [hubQuery, setHubQuery] = useState("");

  useEffect(() => {
    const ctx = gsap.context(() => {
      gsap.from(".hero-stagger", {
        y: 16,
        opacity: 0,
        duration: 0.45,
        stagger: 0.07,
        ease: "power3.out",
      });

      gsap.from(".hero-rule", {
        scaleX: 0,
        transformOrigin: "left center",
        duration: 0.7,
        delay: 0.15,
        ease: "power3.out",
      });

      gsap.from(".pillar-row", {
        y: 12,
        opacity: 0,
        duration: 0.35,
        stagger: 0.06,
        ease: "power2.out",
        scrollTrigger: {
          trigger: ".pillar-list",
          start: "top 86%",
          once: true,
        },
      });
    }, rootRef);

    return () => ctx.revert();
  }, []);

  const handleHubSearch = (e: React.FormEvent) => {
    e.preventDefault();
    const q = hubQuery.trim();
    router.push(q ? `/hub/datasets?q=${encodeURIComponent(q)}` : "/hub/datasets");
  };

  return (
    <div ref={rootRef} className="min-h-screen bg-[#F5F0E7] text-[#292923]">
      <TopNavbar />

      <main className="mx-auto max-w-[1280px] px-4 sm:px-6 lg:px-12">
        {/* Hero: 7 columns copy + 5 columns interactive specimen */}
        <section className="grid gap-10 py-14 sm:py-18 lg:grid-cols-12 lg:items-center">
          <div className="space-y-5 lg:col-span-6">
            <p className="hero-stagger font-mono-num text-[11px] font-medium uppercase tracking-[0.14em] text-[#75492F]">
              Voice AI developer platform
            </p>

            <h1 className="hero-stagger text-[40px] font-semibold leading-[1.05] tracking-[-0.03em] text-[#292923] sm:text-[56px]">
              Listen deeper.{" "}
              <span className="text-[#986443]">Build better.</span>
            </h1>

            <div className="hero-rule h-px w-20 bg-[#986443]/45" />

            <p className="hero-stagger max-w-lg text-[15px] leading-[1.6] text-[#625A50]">
              Explore speech datasets, investigate acoustic behavior, and
              benchmark voice models with reproducible evidence.
            </p>

            <div className="hero-stagger flex flex-wrap items-center gap-3 pt-1">
              <motion.div whileHover={{ y: -1 }} whileTap={{ scale: 0.98 }}>
                <Link
                  href="/hub/datasets"
                  className="inline-flex h-12 items-center gap-2 rounded-lg bg-[#75492F] px-5 text-[15px] font-medium text-[#FFFFFF] transition-colors hover:bg-[#633D28]"
                >
                  Explore Hub
                  <ArrowRight className="h-4 w-4" />
                </Link>
              </motion.div>
              <motion.div whileHover={{ y: -1 }} whileTap={{ scale: 0.98 }}>
                <Link
                  href="/dashboard"
                  className="inline-flex h-12 items-center gap-2 rounded-lg border border-[#9C8E7E] bg-[#FFFDFA] px-5 text-[15px] font-medium text-[#75492F] transition-colors hover:bg-[#EFE8DC]"
                >
                  Open Workspace
                </Link>
              </motion.div>
            </div>
          </div>

          <div className="hero-stagger lg:col-span-6">
            <LandingSpecimen />
          </div>
        </section>

        {/* Hub Discovery Card (Section 6.1) */}
        <section className="pb-14">
          <div className="rounded-xl border border-[#D8CEC0] bg-[#FFFDFA] p-5 sm:p-7">
            <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
              <div>
                <h2 className="text-lg font-semibold text-[#292923]">
                  Explore the voice research hub
                </h2>
                <p className="mt-0.5 text-xs text-[#625A50]">
                  Search speech datasets, benchmark suites, acoustic voice profiles, and models.
                </p>
              </div>
              <form
                onSubmit={handleHubSearch}
                className="flex w-full max-w-xl items-center gap-2"
              >
                <div className="relative flex-1">
                  <Search className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-[#70675C]" />
                  <input
                    type="text"
                    value={hubQuery}
                    onChange={(e) => setHubQuery(e.target.value)}
                    placeholder="Search Hindi, code-mixed, breath annotations, Saaras..."
                    className="h-12 w-full rounded-lg border border-[#9C8E7E] bg-[#FFFDFA] pl-10 pr-4 text-sm text-[#292923] placeholder:text-[#70675C] focus:outline-none"
                  />
                </div>
                <button
                  type="submit"
                  className="h-12 rounded-lg bg-[#75492F] px-5 text-sm font-medium text-[#FFFFFF] transition-colors hover:bg-[#633D28] cursor-pointer"
                >
                  Search
                </button>
              </form>
            </div>

            <div className="mt-4 flex flex-wrap items-center gap-2 border-t border-[#D8CEC0] pt-4 text-xs">
              <span className="text-[#70675C]">Browse:</span>
              {[
                { label: "Datasets", href: "/hub/datasets" },
                { label: "Benchmarks", href: "/hub/benchmarks" },
                { label: "Models", href: "/hub/models" },
                { label: "Voice Profiles", href: "/hub/profiles" },
              ].map((chip) => (
                <Link
                  key={chip.href}
                  href={chip.href}
                  className="rounded-full border border-[#D8CEC0] bg-[#EFE8DC]/70 px-3 py-1 font-medium text-[#292923] transition-colors hover:bg-[#EAE1D2]"
                >
                  {chip.label}
                </Link>
              ))}
            </div>
          </div>
        </section>

        {/* 2.5D Acoustic Stack + Workflow */}
        <section className="grid gap-10 border-t border-[#D8CEC0] py-14 lg:grid-cols-12 lg:items-center">
          <div className="lg:col-span-6">
            <AcousticPrism25D />
          </div>

          <div className="space-y-6 lg:col-span-6">
            <div className="space-y-2">
              <p className="font-mono-num text-[11px] uppercase tracking-[0.14em] text-[#75492F]">
                From dataset to evidence
              </p>
              <h2 className="text-2xl font-semibold tracking-tight text-[#292923] sm:text-3xl">
                Realistic audio still hides behavioral failures.
              </h2>
              <p className="text-[15px] leading-relaxed text-[#625A50]">
                Conventional transcription accuracy and subjective listening miss
                repetitive breath envelopes, unnatural clause pauses, and
                Indian-format pronunciation slips.
              </p>
            </div>

            {/* Workflow Sequence */}
            <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-5">
              {WORKFLOW_STEPS.map((item) => (
                <Link
                  key={item.step}
                  href={item.href}
                  className="rounded-xl border border-[#D8CEC0] bg-[#FFFDFA] p-3 transition-colors hover:border-[#9C8E7E] hover:bg-[#EFE8DC]/50"
                >
                  <span className="font-mono-num text-[10px] font-semibold text-[#75492F]">
                    {item.step}
                  </span>
                  <p className="mt-1 text-xs font-semibold text-[#292923]">
                    {item.label}
                  </p>
                </Link>
              ))}
            </div>

            <div className="grid grid-cols-3 gap-4 border-t border-[#D8CEC0] pt-4">
              <div>
                <p className="font-mono-num text-xl font-semibold text-[#292923]">11+</p>
                <p className="text-[11px] text-[#70675C]">Indian languages</p>
              </div>
              <div>
                <p className="font-mono-num text-xl font-semibold text-[#292923]">5x</p>
                <p className="text-[11px] text-[#70675C]">Repeat confirm</p>
              </div>
              <div>
                <p className="font-mono-num text-xl font-semibold text-[#75492F]">1</p>
                <p className="text-[11px] text-[#70675C]">Variable/run</p>
              </div>
            </div>
          </div>
        </section>

        {/* Four Connected Pillars */}
        <section className="border-t border-[#D8CEC0] py-14">
          <div className="mb-8 flex flex-col justify-between gap-2 sm:flex-row sm:items-end">
            <div>
              <p className="font-mono-num text-[11px] uppercase tracking-[0.14em] text-[#75492F]">
                Platform Architecture
              </p>
              <h2 className="mt-1 text-2xl font-semibold tracking-tight text-[#292923]">
                Four connected capabilities
              </h2>
            </div>
            <p className="text-xs text-[#625A50]">
              Generate less blindly. Understand voices more deeply. Build with evidence.
            </p>
          </div>

          <div className="pillar-list divide-y divide-[#D8CEC0] border-y border-[#D8CEC0]">
            {PILLARS.map((pillar) => (
              <Link
                key={pillar.num}
                href={pillar.href}
                className="pillar-row group grid items-center gap-3 py-5 transition-colors hover:bg-[#FFFDFA] sm:grid-cols-12 sm:px-3"
              >
                <span className="font-mono-num text-xs font-medium text-[#75492F] sm:col-span-1">
                  {pillar.num}
                </span>
                <span className="text-base font-semibold text-[#292923] sm:col-span-3">
                  {pillar.name}
                </span>
                <span className="font-mono-num text-xs text-[#70675C] sm:col-span-2">
                  {pillar.role}
                </span>
                <span className="text-sm text-[#625A50] sm:col-span-5">
                  {pillar.summary}
                </span>
                <span className="flex justify-end sm:col-span-1">
                  <ArrowUpRight className="h-4 w-4 text-[#70675C] transition-transform group-hover:translate-x-0.5 group-hover:-translate-y-0.5 group-hover:text-[#75492F]" />
                </span>
              </Link>
            ))}
          </div>
        </section>

        {/* Minimal Footer */}
        <footer className="flex flex-col items-start justify-between gap-3 py-8 text-xs text-[#70675C] sm:flex-row sm:items-center">
          <div className="flex items-center gap-2">
            <MynaLogo size={22} />
            <span>Shruti (श्रुति) — Listen deeper. Build better.</span>
          </div>
          <div className="flex items-center gap-5">
            <Link href="/hub/datasets" className="hover:text-[#292923]">
              Hub
            </Link>
            <Link href="/labs/anatomy" className="hover:text-[#292923]">
              Voice Anatomy
            </Link>
            <Link href="/docs" className="hover:text-[#292923]">
              Docs
            </Link>
            <Link href="/signin" className="hover:text-[#292923]">
              Sign in
            </Link>
          </div>
        </footer>
      </main>
    </div>
  );
}
