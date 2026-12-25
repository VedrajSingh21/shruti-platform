"use client";

import React, { useEffect, useRef, useState } from "react";
import { motion, useMotionValue, useSpring, useTransform } from "framer-motion";
import gsap from "gsap";

const LAYERS = [
  {
    id: "semantic",
    zLabel: "Z +48px",
    title: "03 / Semantic & Pronunciation Layer",
    metric: "₹1,05,000 → INR 105000",
    detail: "Saaras STT signal + deterministic Indian-format check",
    accent: "#2D6A4F",
    bg: "bg-[#FFFFFF]/90",
    zOffset: 42,
  },
  {
    id: "breath",
    zLabel: "Z +16px",
    title: "02 / Breath & Pause Topology",
    metric: "265ms mean • ±3.8 dB SD",
    detail: "Silero VAD non-speech + spectral centroid candidates",
    accent: "#E4B343",
    bg: "bg-[#FAF7F2]/92",
    zOffset: 16,
  },
  {
    id: "waveform",
    zLabel: "Z -16px",
    title: "01 / Raw Acoustic Envelope",
    metric: "24,000 Hz • F0 142.6 Hz",
    detail: "Librosa / Parselmouth pitch contour & RMS energy",
    accent: "#986443",
    bg: "bg-[#F5F0E7]/95",
    zOffset: -12,
  },
];

export function AcousticPrism25D() {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const [activeLayer, setActiveLayer] = useState<string>("semantic");

  const mouseX = useMotionValue(0);
  const mouseY = useMotionValue(0);

  const rotateX = useSpring(useTransform(mouseY, [-0.5, 0.5], [14, -10]), {
    stiffness: 180,
    damping: 24,
  });
  const rotateY = useSpring(useTransform(mouseX, [-0.5, 0.5], [-16, 14]), {
    stiffness: 180,
    damping: 24,
  });

  useEffect(() => {
    const ctx = gsap.context(() => {
      gsap.to(".prism-pulse-bar", {
        scaleY: "random(0.35, 1)",
        duration: 0.9,
        repeat: -1,
        yoyo: true,
        stagger: { each: 0.08, from: "center" },
        ease: "sine.inOut",
      });
    }, containerRef);
    return () => ctx.revert();
  }, []);

  const handleMouseMove = (e: React.MouseEvent<HTMLDivElement>) => {
    const rect = e.currentTarget.getBoundingClientRect();
    const nx = (e.clientX - rect.left) / rect.width - 0.5;
    const ny = (e.clientY - rect.top) / rect.height - 0.5;
    mouseX.set(nx);
    mouseY.set(ny);
  };

  const handleMouseLeave = () => {
    mouseX.set(0);
    mouseY.set(0);
  };

  return (
    <div
      ref={containerRef}
      onMouseMove={handleMouseMove}
      onMouseLeave={handleMouseLeave}
      className="relative flex min-h-[340px] items-center justify-center rounded-2xl border border-[#292923]/10 bg-[#FAF7F2]/60 p-6 acoustic-grid overflow-hidden"
      style={{ perspective: "1100px" }}
    >
      <div className="absolute left-4 top-4 flex items-center gap-2">
        <span className="h-1.5 w-1.5 rounded-full bg-[#986443]" />
        <span className="font-mono-num text-[10px] uppercase tracking-[0.14em] text-[#858073]">
          2.5D Acoustic Stack • Move Cursor to Inspect
        </span>
      </div>

      <motion.div
        style={{
          rotateX,
          rotateY,
          transformStyle: "preserve-3d",
        }}
        initial={{ rotateX: 12, rotateY: -14 }}
        className="relative mt-6 h-56 w-full max-w-md"
      >
        {LAYERS.map((layer, index) => {
          const isFocused = activeLayer === layer.id;
          const baseTop = index * 34;
          const baseLeft = index * 14;
          return (
            <motion.button
              key={layer.id}
              type="button"
              onClick={() => setActiveLayer(layer.id)}
              onMouseEnter={() => setActiveLayer(layer.id)}
              animate={{
                translateZ: isFocused ? layer.zOffset + 22 : layer.zOffset,
                y: isFocused ? -6 : 0,
              }}
              transition={{ type: "spring", stiffness: 260, damping: 24 }}
              style={{
                top: `${baseTop}px`,
                left: `${baseLeft}px`,
                right: `${(2 - index) * 14}px`,
                transformStyle: "preserve-3d",
                zIndex: 30 - index,
              }}
              className={`absolute cursor-pointer rounded-xl border p-4 text-left shadow-[0_14px_30px_rgba(41,41,35,0.08)] backdrop-blur-sm transition-colors ${
                layer.bg
              } ${
                isFocused
                  ? "border-[#292923]/35"
                  : "border-[#292923]/12 hover:border-[#292923]/25"
              }`}
            >
              <div className="flex items-center justify-between gap-2">
                <span className="font-mono-num text-[10px] font-semibold uppercase tracking-wider text-[#986443]">
                  {layer.title}
                </span>
                <span className="font-mono-num text-[10px] text-[#858073]">
                  {layer.zLabel}
                </span>
              </div>

              <div className="mt-2 flex items-center justify-between gap-3">
                <div>
                  <p className="font-mono-num text-xs font-semibold text-[#292923]">
                    {layer.metric}
                  </p>
                  <p className="mt-0.5 text-[11px] text-[#5C594F]">
                    {layer.detail}
                  </p>
                </div>

                {/* Live GSAP harmonic bars */}
                <div className="flex h-7 items-end gap-1">
                  {[0.5, 0.9, 0.65, 1, 0.45, 0.8].map((h, bIdx) => (
                    <span
                      key={bIdx}
                      className="prism-pulse-bar w-1 rounded-full origin-bottom"
                      style={{
                        height: `${h * 24}px`,
                        backgroundColor: layer.accent,
                        opacity: isFocused ? 0.95 : 0.45,
                      }}
                    />
                  ))}
                </div>
              </div>
            </motion.button>
          );
        })}
      </motion.div>
    </div>
  );
}
