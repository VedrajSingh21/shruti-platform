"use client";

import React, { useEffect, useRef } from "react";
import Link from "next/link";
import { motion } from "framer-motion";
import gsap from "gsap";
import { ScrollTrigger } from "gsap/ScrollTrigger";
import { ArrowRight, ArrowUpRight } from "lucide-react";
import { MynaLogo } from "@/components/myna-logo";
import { LandingSpecimen } from "@/components/landing-specimen";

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
      "66-sentence Indian-language reliability pilot, breath variability, and 5x repeat confirmation.",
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

export function LandingExperience() {
  const rootRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    const ctx = gsap.context(() => {
      // Hero entrance choreography
      gsap.from(".hero-stagger", {
        y: 22,
        opacity: 0,
        duration: 0.75,
        stagger: 0.09,
        ease: "power3.out",
      });

      // Scroll-triggered pillar rows
      gsap.from(".pillar-row", {
        y: 18,
        opacity: 0,
        duration: 0.55,
        stagger: 0.08,
        ease: "power2.out",
        scrollTrigger: {
          trigger: ".pillar-list",
          start: "top 82%",
          once: true,
        },
      });

      // Scroll-triggered evidence ledger
      gsap.from(".evidence-block", {
        y: 20,
        opacity: 0,
        duration: 0.65,
        stagger: 0.12,
        ease: "power2.out",
        scrollTrigger: {
          trigger: ".evidence-section",
          start: "top 82%",
          once: true,
        },
      });
    }, rootRef);

    return () => ctx.revert();
  }, []);

  return (
    <div ref={rootRef} className="min-h-screen bg-[#F5F0E7] text-[#292923]">
      {/* Minimal Top Navigation */}
      <header className="sticky top-0 z-30 border-b border-[#292923]/10 bg-[#F5F0E7]/85 backdrop-blur-md">
        <div className="mx-auto flex h-16 max-w-6xl items-center justify-between px-4 sm:px-8">
          <Link href="/" className="flex items-center gap-2.5">
            <MynaLogo size={30} />
            <span className="text-sm font-semibold tracking-tight">Shruti</span>
            <span className="text-xs text-[#986443]">श्रुति</span>
          </Link>

          <nav className="hidden items-center gap-7 text-xs font-medium text-[#5C594F] md:flex">
            <Link href="/labs/anatomy" className="hover:text-[#292923] transition-colors">
              Voice Anatomy
            </Link>
            <Link href="/labs/stress" className="hover:text-[#292923] transition-colors">
              Stress Lab
            </Link>
            <Link href="/hub/datasets" className="hover:text-[#292923] transition-colors">
              Hub
            </Link>
            <Link href="/docs" className="hover:text-[#292923] transition-colors">
              Methodology
            </Link>
          </nav>

          <motion.div whileHover={{ scale: 1.02 }} whileTap={{ scale: 0.97 }}>
            <Link
              href="/dashboard"
              className="inline-flex items-center gap-1.5 rounded-lg bg-[#292923] px-3.5 py-2 text-xs font-medium text-[#F5F0E7] transition-colors hover:bg-[#3A3A32]"
            >
              Open Workspace
              <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          </motion.div>
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-4 sm:px-8">
        {/* Hero */}
        <section className="grid gap-10 py-14 sm:py-20 lg:grid-cols-12 lg:items-center">
          <div className="space-y-6 lg:col-span-6">
            <p className="hero-stagger font-mono-num text-[11px] font-medium uppercase tracking-[0.14em] text-[#986443]">
              Sarvam AI Hackathon 2026 • Bulbul v4 Pro
            </p>

            <h1 className="hero-stagger text-4xl font-semibold tracking-[-0.035em] text-[#292923] sm:text-5xl sm:leading-[1.06]">
              AI knows how to speak.{" "}
              <span className="text-[#986443]">
                Shruti reveals how it behaves.
              </span>
            </h1>

            <p className="hero-stagger max-w-lg text-base leading-relaxed text-[#5C594F]">
              Listen deeper. Build better. Inspect breathing, pauses, pitch
              contours, and Indian-language pronunciation reliability with
              reproducible evidence instead of guesswork.
            </p>

            <div className="hero-stagger flex flex-wrap items-center gap-3 pt-1">
              <motion.div whileHover={{ y: -1 }} whileTap={{ scale: 0.98 }}>
                <Link
                  href="/labs/anatomy"
                  className="inline-flex items-center gap-2 rounded-lg bg-[#292923] px-5 py-2.5 text-sm font-medium text-[#F5F0E7] transition-colors hover:bg-[#3A3A32]"
                >
                  Launch Voice Anatomy
                  <ArrowRight className="h-4 w-4" />
                </Link>
              </motion.div>
              <motion.div whileHover={{ y: -1 }} whileTap={{ scale: 0.98 }}>
                <Link
                  href="/labs/stress"
                  className="inline-flex items-center gap-2 rounded-lg border border-[#292923]/15 bg-[#FAF7F2] px-4 py-2.5 text-sm font-medium text-[#292923] transition-colors hover:bg-[#FFFFFF]"
                >
                  66-Sentence Pilot
                </Link>
              </motion.div>
            </div>
          </div>

          <div className="hero-stagger lg:col-span-6">
            <LandingSpecimen />
          </div>
        </section>

        {/* Concrete Research Evidence (Replaces generic 3-column summary cards) */}
        <section className="evidence-section grid gap-8 border-t border-[#292923]/10 py-14 lg:grid-cols-12">
          <div className="evidence-block space-y-3 lg:col-span-5">
            <p className="font-mono-num text-[11px] uppercase tracking-[0.14em] text-[#986443]">
              Why Shruti Exists
            </p>
            <h2 className="text-2xl font-semibold tracking-tight text-[#292923]">
              Realistic audio still hides behavioral failures.
            </h2>
            <p className="text-sm leading-relaxed text-[#5C594F]">
              Conventional WER and subjective listening miss repetitive breath
              envelopes, unnatural clause pauses, and critical Indian-format
              pronunciation slips.
            </p>
            <div className="pt-2 grid grid-cols-3 gap-4 border-t border-[#292923]/10">
              <div>
                <p className="font-mono-num text-xl font-semibold text-[#292923]">66</p>
                <p className="text-[11px] text-[#858073]">Pilot sentences</p>
              </div>
              <div>
                <p className="font-mono-num text-xl font-semibold text-[#292923]">5x</p>
                <p className="text-[11px] text-[#858073]">Repeat confirm</p>
              </div>
              <div>
                <p className="font-mono-num text-xl font-semibold text-[#986443]">1</p>
                <p className="text-[11px] text-[#858073]">Variable/run</p>
              </div>
            </div>
          </div>

          <div className="evidence-block rounded-2xl border border-[#292923]/12 bg-[#FAF7F2] p-5 sm:p-6 lg:col-span-7">
            <div className="flex items-center justify-between border-b border-[#292923]/8 pb-3">
              <span className="font-mono-num text-[11px] uppercase tracking-[0.12em] text-[#858073]">
                Pilot Case ISR-01 / ISR-02 • Semantic Verification
              </span>
              <Link
                href="/labs/stress"
                className="text-xs font-medium text-[#986443] hover:underline"
              >
                Open Stress Lab →
              </Link>
            </div>

            <div className="mt-4 space-y-3 text-xs">
              <div className="rounded-xl border border-[#292923]/8 bg-[#FFFFFF]/80 p-3.5">
                <div className="flex items-center justify-between">
                  <span className="font-mono-num text-[11px] text-[#858073]">
                    Indian Currency (Lakhs)
                  </span>
                  <span className="font-mono-num text-[11px] font-medium text-[#2D6A4F]">
                    PASS • Verified
                  </span>
                </div>
                <p className="mt-1.5 text-sm font-medium text-[#292923]">
                  “आपकी किस्त ₹1,05,000 है।”
                </p>
                <p className="font-mono-num mt-1 text-[11px] text-[#5C594F]">
                  Expected: INR 105000 (“एक लाख पाँच हज़ार रुपये”)
                </p>
              </div>

              <div className="rounded-xl border border-[#B4690E]/25 bg-[#FBF0DC]/45 p-3.5">
                <div className="flex items-center justify-between">
                  <span className="font-mono-num text-[11px] text-[#858073]">
                    Synthetic OTP Pattern
                  </span>
                  <span className="font-mono-num text-[11px] font-medium text-[#B4690E]">
                    FLAGGED • Needs Listening Review
                  </span>
                </div>
                <p className="mt-1.5 text-sm font-medium text-[#292923]">
                  “आपका वन टाइम पासवर्ड 409281 है।”
                </p>
                <p className="font-mono-num mt-1 text-[11px] text-[#5C594F]">
                  Saaras Signal: “…चार लाख नौ हजार दो सौ इक्यासी…” (Expected digit-by-digit)
                </p>
              </div>
            </div>
          </div>
        </section>

        {/* Four Connected Pillars */}
        <section className="border-t border-[#292923]/10 py-14">
          <div className="mb-8 flex flex-col justify-between gap-2 sm:flex-row sm:items-end">
            <div>
              <p className="font-mono-num text-[11px] uppercase tracking-[0.14em] text-[#986443]">
                Platform Architecture
              </p>
              <h2 className="mt-1 text-2xl font-semibold tracking-tight text-[#292923]">
                Four connected pillars
              </h2>
            </div>
            <p className="text-xs text-[#5C594F]">
              Generate less blindly. Understand voices more deeply. Build with evidence.
            </p>
          </div>

          <div className="pillar-list divide-y divide-[#292923]/10 border-y border-[#292923]/10">
            {PILLARS.map((pillar) => (
              <Link
                key={pillar.num}
                href={pillar.href}
                className="pillar-row group grid items-center gap-3 py-5 transition-colors hover:bg-[#FAF7F2]/80 sm:grid-cols-12 sm:px-3"
              >
                <span className="font-mono-num text-xs font-medium text-[#986443] sm:col-span-1">
                  {pillar.num}
                </span>
                <span className="text-base font-semibold text-[#292923] sm:col-span-3">
                  {pillar.name}
                </span>
                <span className="font-mono-num text-xs text-[#858073] sm:col-span-2">
                  {pillar.role}
                </span>
                <span className="text-sm text-[#5C594F] sm:col-span-5">
                  {pillar.summary}
                </span>
                <span className="flex justify-end sm:col-span-1">
                  <ArrowUpRight className="h-4 w-4 text-[#858073] transition-transform group-hover:translate-x-0.5 group-hover:-translate-y-0.5 group-hover:text-[#292923]" />
                </span>
              </Link>
            ))}
          </div>
        </section>

        {/* Minimal Footer */}
        <footer className="flex flex-col items-start justify-between gap-3 py-8 text-xs text-[#858073] sm:flex-row sm:items-center">
          <div className="flex items-center gap-2">
            <MynaLogo size={22} />
            <span>Shruti (श्रुति) — Listen deeper. Build better.</span>
          </div>
          <div className="flex items-center gap-5">
            <Link href="/dashboard" className="hover:text-[#292923]">
              Dashboard
            </Link>
            <Link href="/reports" className="hover:text-[#292923]">
              Reports
            </Link>
            <Link href="/api-playground" className="hover:text-[#292923]">
              API
            </Link>
            <Link href="/docs" className="hover:text-[#292923]">
              Docs
            </Link>
          </div>
        </footer>
      </main>
    </div>
  );
}
