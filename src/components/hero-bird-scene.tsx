"use client";

import React, { useEffect, useRef } from "react";
import gsap from "gsap";

const WAVE_BARS = [
  8, 12, 16, 11, 22, 30, 18, 42, 56, 28, 68, 46, 82, 58, 38, 88, 52, 74, 34,
  62, 84, 44, 68, 30, 50, 78, 42, 66, 90, 54, 72, 36, 58, 40, 76, 48, 28, 46,
  24, 34, 18, 26, 14, 20, 12, 15, 10, 12, 16, 24, 38, 28, 46, 32, 20, 14,
];

export function HeroBirdScene() {
  const sceneRef = useRef<HTMLDivElement | null>(null);
  const birdPivotRef = useRef<HTMLDivElement | null>(null);
  const eyelidRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    const el = sceneRef.current;
    if (!el) return;

    const reducedMotion = window.matchMedia(
      "(prefers-reduced-motion: reduce)"
    ).matches;
    if (reducedMotion) return;

    const ctx = gsap.context(() => {
      // Continuous subtle golden waveform animation behind the bird
      const waveTween = gsap.to(".hero-wave-bar", {
        scaleY: "random(0.65, 1.18)",
        duration: 1.35,
        repeat: -1,
        yoyo: true,
        stagger: { each: 0.035, from: "center" },
        ease: "sine.inOut",
        transformOrigin: "50% 50%",
      });

      // Natural listening state machine anchored at the bird's feet (49% 68%)
      // so the claws remain locked to the single branch
      const listenTl = gsap.timeline({ repeat: -1, repeatDelay: 1.8 });
      listenTl
        .to(birdPivotRef.current, {
          rotation: 0.35,
          duration: 1.8,
          ease: "sine.inOut",
        })
        .to(birdPivotRef.current, {
          rotation: -1.4,
          duration: 0.8,
          ease: "power2.out",
        })
        .to(birdPivotRef.current, {
          rotation: -1.2,
          duration: 1.5,
          ease: "none",
        })
        .to(birdPivotRef.current, {
          rotation: 0.9,
          duration: 0.9,
          ease: "power2.inOut",
        })
        .to(birdPivotRef.current, {
          rotation: 0,
          duration: 1.2,
          ease: "sine.inOut",
        });

      // Occasional natural eyelid blink
      const blinkTl = gsap.timeline({ repeat: -1, repeatDelay: 4.2 });
      blinkTl
        .to(eyelidRef.current, {
          scaleY: 1,
          duration: 0.07,
          ease: "power2.in",
        })
        .to(eyelidRef.current, {
          scaleY: 0,
          duration: 0.11,
          ease: "power2.out",
        })
        .to({}, { duration: 2.2 })
        .to(eyelidRef.current, {
          scaleY: 1,
          duration: 0.06,
          ease: "power2.in",
        })
        .to(eyelidRef.current, {
          scaleY: 0,
          duration: 0.1,
          ease: "power2.out",
        });

      // Pause animations when hero leaves viewport
      const observer = new IntersectionObserver(
        ([entry]) => {
          if (entry.isIntersecting) {
            waveTween.resume();
            listenTl.resume();
            blinkTl.resume();
          } else {
            waveTween.pause();
            listenTl.pause();
            blinkTl.pause();
          }
        },
        { threshold: 0.1 }
      );
      observer.observe(el);

      return () => observer.disconnect();
    }, sceneRef);

    return () => ctx.revert();
  }, []);

  return (
    <div
      ref={sceneRef}
      className="relative flex min-h-[260px] w-full items-center justify-end overflow-visible sm:min-h-[340px] lg:min-h-[390px]"
    >
      {/* Layer 2: Subtle dotted acoustic grid */}
      <div
        className="pointer-events-none absolute inset-0 opacity-45"
        style={{
          backgroundImage:
            "radial-gradient(rgba(152,100,67,0.28) 1px, transparent 1px)",
          backgroundSize: "18px 18px",
        }}
        aria-hidden="true"
      />

      {/* Layer 3: Continuous animated golden waveform behind the bird */}
      <svg
        viewBox="0 0 640 180"
        className="pointer-events-none absolute inset-x-0 top-[44%] z-10 h-40 w-full -translate-y-1/2 sm:h-44"
        preserveAspectRatio="none"
        aria-hidden="true"
      >
        {WAVE_BARS.map((h, idx) => {
          const x = Number(((idx / WAVE_BARS.length) * 630 + 6).toFixed(1));
          const y = Number((90 - h / 2).toFixed(1));
          const isGold = idx % 3 === 0;
          return (
            <rect
              key={idx}
              className="hero-wave-bar"
              x={x}
              y={y}
              width={2.2}
              height={h}
              rx={1.1}
              fill={isGold ? "#E4B343" : "#986443"}
              fillOpacity={isGold ? 0.58 : 0.36}
            />
          );
        })}
      </svg>

      {/* Layer 4 & 5: Single continuous realistic branch + Indian Myna perched naturally */}
      <div
        ref={birdPivotRef}
        className="relative z-20 w-[108%] max-w-none translate-x-[6%] origin-[100%_55%] select-none sm:w-[114%] sm:translate-x-[8%] lg:w-[118%] lg:translate-x-[10%]"
      >
        <div className="relative aspect-video w-full">
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img
            src="/brand/myna-perched.png"
            alt="Common Indian Myna perched naturally on a tree branch extending from the right"
            className="h-full w-full object-contain object-right pointer-events-none"
          />

          {/* Natural eyelid blink overlay positioned over the Myna's eye */}
          <div
            ref={eyelidRef}
            className="pointer-events-none absolute left-[43.6%] top-[23.3%] h-[2.6%] w-[2.1%] origin-top scale-y-0 rounded-full bg-[#242320]"
            aria-hidden="true"
          />
        </div>
      </div>
    </div>
  );
}
