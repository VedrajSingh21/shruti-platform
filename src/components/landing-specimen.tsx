"use client";

import React, { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { AnimatePresence, motion } from "framer-motion";
import gsap from "gsap";
import { ArrowUpRight, Pause, Play } from "lucide-react";
import { SAMPLE_AI_ANALYSIS, SAMPLE_HUMAN_ANALYSIS } from "@/lib/mock-data";

export function LandingSpecimen() {
  const [mode, setMode] = useState<"human" | "ai">("human");
  const [hoverIdx, setHoverIdx] = useState<number | null>(null);
  const [isPlaying, setIsPlaying] = useState(false);
  const [playheadPct, setPlayheadPct] = useState(0);

  const svgRef = useRef<SVGSVGElement | null>(null);
  const rafRef = useRef<number | null>(null);
  const audioCtxRef = useRef<AudioContext | null>(null);

  const active = mode === "human" ? SAMPLE_HUMAN_ANALYSIS : SAMPLE_AI_ANALYSIS;

  // GSAP waveform morph animation on mount & mode switch
  useEffect(() => {
    if (!svgRef.current) return;
    const bars = svgRef.current.querySelectorAll(".wave-bar");
    gsap.fromTo(
      bars,
      { scaleY: 0.15, opacity: 0.35, transformOrigin: "50% 50%" },
      {
        scaleY: 1,
        opacity: 0.88,
        duration: 0.48,
        stagger: { each: 0.0035, from: "start" },
        ease: "power3.out",
      }
    );
  }, [mode]);

  useEffect(() => {
    return () => {
      if (rafRef.current) cancelAnimationFrame(rafRef.current);
      audioCtxRef.current?.close().catch(() => {});
    };
  }, []);

  const stopPlayback = () => {
    if (rafRef.current) cancelAnimationFrame(rafRef.current);
    setIsPlaying(false);
  };

  // Real Web Audio API subtle acoustic envelope preview synchronized with playhead
  const togglePlay = () => {
    if (isPlaying) {
      stopPlayback();
      return;
    }

    try {
      const ctx = audioCtxRef.current ?? new AudioContext();
      audioCtxRef.current = ctx;
      if (ctx.state === "suspended") ctx.resume();

      // Subtle low-volume formant-like acoustic pulse following the specimen's speech/pause/breath envelope
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = "sine";
      osc.frequency.setValueAtTime(
        active.metrics.pitchMeanHz ?? 0,
        ctx.currentTime
      );
      gain.gain.setValueAtTime(0.0001, ctx.currentTime);

      const durSec = active.durationMs / 1000;
      const stepSec = durSec / active.waveformPeaks.length;
      active.waveformPeaks.forEach((p, idx) => {
        const t = ctx.currentTime + idx * stepSec;
        const targetGain = p < 0.1 ? 0.0005 : p * 0.028;
        gain.gain.linearRampToValueAtTime(targetGain, t);
        if (idx % 6 === 0 && p >= 0.1) {
          const pitchShift =
            (active.metrics.pitchMeanHz ?? 0) +
            Math.sin(idx * 0.5) * (mode === "human" ? 18 : 8);
          osc.frequency.linearRampToValueAtTime(pitchShift, t);
        }
      });
      gain.gain.linearRampToValueAtTime(0.0001, ctx.currentTime + durSec);

      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start();
      osc.stop(ctx.currentTime + durSec);
    } catch {
      // Fallback to visual playhead if audio context blocked
    }

    setIsPlaying(true);
    const start = performance.now();
    const tick = () => {
      const elapsed = performance.now() - start;
      const pct = Math.min(100, (elapsed / active.durationMs) * 100);
      setPlayheadPct(pct);
      if (pct >= 100) {
        setIsPlaying(false);
        setPlayheadPct(0);
        return;
      }
      rafRef.current = requestAnimationFrame(tick);
    };
    rafRef.current = requestAnimationFrame(tick);
  };

  const hoveredTimeMs =
    hoverIdx !== null
      ? Math.round((hoverIdx / active.waveformPeaks.length) * active.durationMs)
      : null;

  const hoveredDb =
    hoverIdx !== null
      ? (20 * Math.log10(Math.max(0.01, active.waveformPeaks[hoverIdx]))).toFixed(1)
      : null;

  return (
    <div className="rounded-2xl border border-[#292923]/12 bg-[#FAF7F2] p-5 sm:p-6 shadow-[0_8px_30px_rgba(41,41,35,0.04)]">
      {/* Instrument Header */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2.5">
          <button
            onClick={togglePlay}
            className="inline-flex h-8 w-8 items-center justify-center rounded-full bg-[#292923] text-[#F5F0E7] transition-transform active:scale-95 hover:bg-[#3A3A32] cursor-pointer"
            aria-label={isPlaying ? "Stop acoustic preview" : "Play acoustic preview"}
          >
            {isPlaying ? (
              <Pause className="h-3.5 w-3.5" />
            ) : (
              <Play className="h-3.5 w-3.5 translate-x-[0.5px]" />
            )}
          </button>
          <div>
            <span className="font-mono-num block text-[10px] uppercase tracking-[0.14em] text-[#858073]">
              Illustration • not measured speech
            </span>
            <span className="text-xs font-medium text-[#292923]">
              {mode === "human" ? "Illustrative reference" : "Illustrative synthetic signal"}
            </span>
          </div>
        </div>

        {/* Framer Motion Spring Pill Switch */}
        <div className="relative inline-flex rounded-lg border border-[#292923]/12 bg-[#F5F0E7] p-0.5 text-xs">
          {(
            [
              { id: "human", label: "Reference illustration" },
              { id: "ai", label: "Synthetic illustration" },
            ] as const
          ).map((item) => {
            const activeTab = mode === item.id;
            return (
              <button
                key={item.id}
                onClick={() => {
                  stopPlayback();
                  setPlayheadPct(0);
                  setMode(item.id);
                }}
                className={`relative z-10 rounded-md px-3 py-1.5 font-medium transition-colors cursor-pointer ${
                  activeTab ? "text-[#F5F0E7]" : "text-[#5C594F] hover:text-[#292923]"
                }`}
              >
                {activeTab && (
                  <motion.span
                    layoutId="specimen-pill"
                    transition={{ type: "spring", stiffness: 420, damping: 32 }}
                    className={`absolute inset-0 -z-10 rounded-md ${
                      item.id === "human" ? "bg-[#292923]" : "bg-[#986443]"
                    }`}
                  />
                )}
                {item.label}
              </button>
            );
          })}
        </div>
      </div>

      {/* Utterance + Live Reticle Readout */}
      <div className="mt-4 flex flex-wrap items-baseline justify-between gap-2 border-b border-[#292923]/8 pb-3">
        <p className="text-sm font-medium text-[#292923]">
          “{active.transcript}”
        </p>
        <span className="font-mono-num text-[11px] text-[#858073]">
          {hoveredTimeMs !== null
            ? `${hoveredTimeMs} ms • ${hoveredDb} dBFS`
            : `${(active.durationMs / 1000).toFixed(2)}s • ${active.sampleRateHz} Hz`}
        </span>
      </div>

      {/* Tactile Waveform Canvas */}
      <div
        className="relative mt-4 rounded-xl border border-[#292923]/10 bg-[#FFFFFF]/85 px-3 pt-4 pb-2.5 acoustic-grid"
        onMouseLeave={() => setHoverIdx(null)}
      >
        <svg
          ref={svgRef}
          viewBox="0 0 1000 120"
          className="h-28 w-full select-none overflow-visible"
          preserveAspectRatio="none"
        >
          {/* Breath & Pause regions */}
          {active.regions.map((reg) => {
            if (reg.type === "speech") return null;
            const x = Number(((reg.startMs / active.durationMs) * 1000).toFixed(2));
            const w = Number(
              Math.max(
                8,
                ((reg.endMs - reg.startMs) / active.durationMs) * 1000
              ).toFixed(2)
            );
            const isBreath = reg.type === "candidate_breath";
            return (
              <rect
                key={reg.id}
                x={x}
                y={0}
                width={w}
                height={120}
                fill={
                  isBreath
                    ? "rgba(228, 179, 67, 0.25)"
                    : "rgba(152, 100, 67, 0.12)"
                }
              />
            );
          })}

          <line
            x1="0"
            y1="60"
            x2="1000"
            y2="60"
            stroke="rgba(41,41,35,0.1)"
            strokeWidth="1"
          />

          {active.waveformPeaks.map((peak, idx) => {
            const x = Number(((idx / active.waveformPeaks.length) * 1000).toFixed(2));
            const barW = Number(
              Math.max(2, 1000 / active.waveformPeaks.length - 3).toFixed(2)
            );
            const h = Number(Math.max(4, peak * 98).toFixed(2));
            const y = Number((60 - h / 2).toFixed(2));
            const isHovered = hoverIdx === idx;
            return (
              <rect
                key={idx}
                className="wave-bar"
                x={x}
                y={y}
                width={barW}
                height={h}
                rx={1.5}
                fill={
                  isHovered
                    ? "#E4B343"
                    : mode === "human"
                    ? "#292923"
                    : "#986443"
                }
                onMouseEnter={() => setHoverIdx(idx)}
              />
            );
          })}

          {/* Active Playhead */}
          {playheadPct > 0 && (
            <line
              x1={(playheadPct / 100) * 1000}
              y1={0}
              x2={(playheadPct / 100) * 1000}
              y2={120}
              stroke="#E4B343"
              strokeWidth="2.5"
            />
          )}
        </svg>

        {/* Coordinate Ruler */}
        <div className="mt-1.5 flex justify-between border-t border-[#292923]/8 pt-1.5 font-mono-num text-[10px] text-[#858073]">
          <span>0.0s</span>
          <span>{(active.durationMs * 0.25 / 1000).toFixed(1)}s</span>
          <span>{(active.durationMs * 0.5 / 1000).toFixed(1)}s</span>
          <span>{(active.durationMs * 0.75 / 1000).toFixed(1)}s</span>
          <span>{(active.durationMs / 1000).toFixed(1)}s</span>
        </div>

        <div className="mt-2.5 flex items-center justify-between text-[11px] text-[#858073]">
          <div className="flex items-center gap-4">
            <span className="inline-flex items-center gap-1.5">
              <span className="h-2 w-2 rounded-xs bg-[#E4B343]/70" />
              Candidate Breath
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="h-2 w-2 rounded-xs bg-[#986443]/35" />
              Pause
            </span>
          </div>
          <Link
            href="/labs/anatomy"
            className="inline-flex items-center gap-1 font-medium text-[#292923] hover:text-[#986443]"
          >
            Full Inspector
            <ArrowUpRight className="h-3 w-3" />
          </Link>
        </div>
      </div>

      {/* Animated Behavioral Metrics */}
      <AnimatePresence mode="wait">
        <motion.div
          key={mode}
          initial={{ opacity: 0, y: 6 }}
          animate={{ opacity: 1, y: 0 }}
          exit={{ opacity: 0, y: -6 }}
          transition={{ duration: 0.22 }}
          className="mt-4 grid grid-cols-3 gap-3 pt-1"
        >
          <div>
            <p className="text-[11px] text-[#858073]">Mean Breath</p>
            <p className="font-mono-num mt-0.5 text-base font-semibold text-[#292923]">
              {active.metrics.meanBreathMs} ms
            </p>
          </div>
          <div>
            <p className="text-[11px] text-[#858073]">Breath Intensity SD</p>
            <p className="font-mono-num mt-0.5 text-base font-semibold text-[#986443]">
              ±{active.metrics.breathIntensityStdDb} dB
            </p>
          </div>
          <div>
            <p className="text-[11px] text-[#858073]">Pitch Std Dev</p>
            <p className="font-mono-num mt-0.5 text-base font-semibold text-[#292923]">
              {active.metrics.pitchStdHz} Hz
            </p>
          </div>
        </motion.div>
      </AnimatePresence>
    </div>
  );
}
