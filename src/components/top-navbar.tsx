"use client";

import React, { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { AnimatePresence, motion } from "framer-motion";
import {
  Activity,
  ArrowRight,
  AudioWaveform,
  BookOpen,
  ChevronDown,
  Cpu,
  Database,
  FileBarChart,
  FlaskConical,
  GitCompare,
  LayoutDashboard,
  Menu,
  Mic,
  Repeat,
  ShieldAlert,
  Terminal,
  UserCheck,
  Waves,
  X,
} from "lucide-react";
import { MynaLogo } from "./myna-logo";
import { cn } from "@/lib/utils";

interface DropdownOption {
  label: string;
  description: string;
  href: string;
  icon: React.ComponentType<{ className?: string }>;
}

interface NavSection {
  id: string;
  label: string;
  matchPrefixes: string[];
  options: DropdownOption[];
}

const NAV_SECTIONS: NavSection[] = [
  {
    id: "anatomy",
    label: "Voice Anatomy",
    matchPrefixes: ["/labs/anatomy", "/labs/comparison", "/studio", "/dashboard"],
    options: [
      {
        label: "Voice Anatomy Inspector",
        description: "Waveforms, F0 pitch contour & candidate breath verification",
        href: "/labs/anatomy",
        icon: AudioWaveform,
      },
      {
        label: "Comparison Lab",
        description: "Side-by-side Human vs. Bulbul v4 Pro acoustic delta",
        href: "/labs/comparison",
        icon: GitCompare,
      },
      {
        label: "Voice Studio",
        description: "Controlled baseline & variant synthesis setup",
        href: "/studio",
        icon: Mic,
      },
      {
        label: "Developer Dashboard",
        description: "Active projects, recent runs & saved profiles",
        href: "/dashboard",
        icon: LayoutDashboard,
      },
    ],
  },
  {
    id: "stress",
    label: "Stress Lab",
    matchPrefixes: ["/labs/stress"],
    options: [
      {
        label: "Indian Speech Reliability",
        description: "Currency, dates, OTPs & code-mixed Hinglish checks",
        href: "/labs/stress#indian",
        icon: ShieldAlert,
      },
      {
        label: "Breath & Pause Variability",
        description: "Sentence-length sweep & punctuation pause behavior",
        href: "/labs/stress#breath",
        icon: Waves,
      },
      {
        label: "5x Repeat Confirmation",
        description: "Interleaved regression confirmation protocol",
        href: "/labs/stress#repeat",
        icon: Repeat,
      },
      {
        label: "Long-Form Consistency",
        description: "Windowed pitch drift & rhythm stability (>90s)",
        href: "/labs/stress#longform",
        icon: Activity,
      },
    ],
  },
  {
    id: "hub",
    label: "Hub",
    matchPrefixes: ["/hub"],
    options: [
      {
        label: "Dataset Repository",
        description: "Technical validation, checksums & consent metadata",
        href: "/hub/datasets",
        icon: Database,
      },
      {
        label: "Voice Profiles",
        description: "Reusable acoustic reference profiles (JSON export)",
        href: "/hub/profiles",
        icon: UserCheck,
      },
      {
        label: "Model Registry",
        description: "Sarvam Bulbul v4 Pro, Saaras, 105B & Silero VAD",
        href: "/hub/models",
        icon: Cpu,
      },
      {
        label: "Benchmarks & Experiments",
        description: "Reusable suites & pinned experiment records",
        href: "/hub/experiments",
        icon: FlaskConical,
      },
    ],
  },
  {
    id: "methodology",
    label: "Methodology",
    matchPrefixes: ["/docs", "/reports", "/api-playground"],
    options: [
      {
        label: "Research Methodology & CLI",
        description: "3-stage evaluation protocol & CLI command reference",
        href: "/docs",
        icon: BookOpen,
      },
      {
        label: "Reports Center",
        description: "Export reproducible JSON & Markdown evidence",
        href: "/reports",
        icon: FileBarChart,
      },
      {
        label: "API Playground",
        description: "FastAPI REST endpoints with Python & cURL snippets",
        href: "/api-playground",
        icon: Terminal,
      },
    ],
  },
];

export function TopNavbar({
  onOpenMobileSidebar,
  showSidebarTrigger = false,
  hideLogo = false,
}: {
  onOpenMobileSidebar?: () => void;
  showSidebarTrigger?: boolean;
  hideLogo?: boolean;
}) {
  const pathname = usePathname();
  const [hoveredId, setHoveredId] = useState<string | null>(null);
  const [openId, setOpenId] = useState<string | null>(null);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const navRef = useRef<HTMLDivElement | null>(null);

  // Close dropdown on route change or outside click
  useEffect(() => {
    setOpenId(null);
    setMobileMenuOpen(false);
  }, [pathname]);

  useEffect(() => {
    const handleClickOutside = (e: MouseEvent) => {
      if (navRef.current && !navRef.current.contains(e.target as Node)) {
        setOpenId(null);
      }
    };
    const handleEscape = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpenId(null);
    };
    document.addEventListener("mousedown", handleClickOutside);
    document.addEventListener("keydown", handleEscape);
    return () => {
      document.removeEventListener("mousedown", handleClickOutside);
      document.removeEventListener("keydown", handleEscape);
    };
  }, []);

  return (
    <header
      ref={navRef}
      className="sticky top-0 z-40 border-b border-[#292923]/10 bg-[#F5F0E7]/85 backdrop-blur-md"
    >
      <div className="mx-auto flex h-16 max-w-6xl items-center justify-between gap-4 px-4 sm:px-8">
        {/* Left: Brand or Mobile Sidebar Trigger */}
        <div className="flex items-center gap-3">
          {showSidebarTrigger && onOpenMobileSidebar && (
            <button
              onClick={onOpenMobileSidebar}
              className="inline-flex h-9 w-9 items-center justify-center rounded-lg border border-[#292923]/15 bg-[#FAF7F2] text-[#292923] lg:hidden cursor-pointer"
              aria-label="Open section menu"
            >
              <Menu className="h-4 w-4" />
            </button>
          )}
          {!hideLogo && (
            <Link
              href="/"
              className="group flex items-center gap-2.5 rounded-lg px-2 py-1.5 transition-colors hover:bg-[#292923]/[0.04]"
            >
              <MynaLogo size={30} />
              <div className="flex items-baseline gap-1.5">
                <span className="text-sm font-semibold tracking-tight text-[#292923]">
                  Shruti
                </span>
                <span className="text-xs text-[#986443]">श्रुति</span>
              </div>
            </Link>
          )}
        </div>

        {/* Center: Tactile Nav Items with Framer Motion Hover Pill + Click Dropdown */}
        <nav
          className="hidden items-center gap-1.5 md:flex"
          onMouseLeave={() => setHoveredId(null)}
          aria-label="Primary navigation"
        >
          {NAV_SECTIONS.map((sec) => {
            const isActive = sec.matchPrefixes.some(
              (p) => pathname === p || pathname.startsWith(`${p}/`)
            );
            const isOpen = openId === sec.id;
            const isHovered = hoveredId === sec.id;

            return (
              <div key={sec.id} className="relative">
                <button
                  type="button"
                  onMouseEnter={() => setHoveredId(sec.id)}
                  onClick={() => setOpenId(isOpen ? null : sec.id)}
                  aria-expanded={isOpen}
                  className={cn(
                    "relative inline-flex items-center gap-1.5 rounded-lg px-3.5 py-2 text-xs font-medium transition-colors cursor-pointer",
                    isActive || isOpen
                      ? "text-[#292923]"
                      : "text-[#5C594F] hover:text-[#292923]"
                  )}
                >
                  {/* Smooth gliding hover pill */}
                  {(isHovered || isOpen) && (
                    <motion.span
                      layoutId="top-nav-hover-pill"
                      transition={{ type: "spring", stiffness: 420, damping: 32 }}
                      className="absolute inset-0 -z-10 rounded-lg bg-[#292923]/[0.06]"
                    />
                  )}

                  {/* Active underline dot */}
                  {isActive && (
                    <span className="h-1.5 w-1.5 rounded-full bg-[#986443]" />
                  )}

                  <span>{sec.label}</span>
                  <ChevronDown
                    className={cn(
                      "h-3.5 w-3.5 text-[#858073] transition-transform duration-200",
                      isOpen && "rotate-180 text-[#292923]"
                    )}
                  />
                </button>

                {/* Dropdown Panel */}
                <AnimatePresence>
                  {isOpen && (
                    <motion.div
                      initial={{ opacity: 0, y: 8, scale: 0.98 }}
                      animate={{ opacity: 1, y: 0, scale: 1 }}
                      exit={{ opacity: 0, y: 6, scale: 0.98 }}
                      transition={{ duration: 0.16, ease: [0.22, 1, 0.36, 1] }}
                      className="absolute left-0 top-full mt-2 w-80 rounded-2xl border border-[#292923]/12 bg-[#FAF7F2] p-2 shadow-[0_18px_40px_rgba(41,41,35,0.12)]"
                    >
                      <div className="px-3 py-1.5">
                        <p className="font-mono-num text-[10px] font-semibold uppercase tracking-[0.14em] text-[#986443]">
                          {sec.label}
                        </p>
                      </div>
                      <div className="mt-1 space-y-1">
                        {sec.options.map((opt) => {
                          const Icon = opt.icon;
                          const optActive = pathname === opt.href.split("#")[0];
                          return (
                            <Link
                              key={opt.href}
                              href={opt.href}
                              onClick={() => setOpenId(null)}
                              className={cn(
                                "group flex items-start gap-3 rounded-xl px-3 py-2.5 transition-colors",
                                optActive
                                  ? "bg-[#292923]/[0.06]"
                                  : "hover:bg-[#FFFFFF]"
                              )}
                            >
                              <div className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-lg border border-[#292923]/10 bg-[#F5F0E7] text-[#986443] transition-colors group-hover:border-[#986443]/40">
                                <Icon className="h-3.5 w-3.5" />
                              </div>
                              <div className="min-w-0">
                                <p className="text-xs font-semibold text-[#292923]">
                                  {opt.label}
                                </p>
                                <p className="mt-0.5 text-[11px] leading-snug text-[#5C594F]">
                                  {opt.description}
                                </p>
                              </div>
                            </Link>
                          );
                        })}
                      </div>
                    </motion.div>
                  )}
                </AnimatePresence>
              </div>
            );
          })}
        </nav>

        {/* Right: Auth + Workspace CTA + Mobile Nav Toggle */}
        <div className="flex items-center gap-2">
          <Link
            href="/signin"
            className="hidden rounded-lg px-3 py-2 text-xs font-medium text-[#5C594F] transition-colors hover:bg-[#292923]/[0.05] hover:text-[#292923] sm:inline-flex"
          >
            Sign in
          </Link>
          <motion.div whileHover={{ scale: 1.02 }} whileTap={{ scale: 0.97 }}>
            <Link
              href="/signup"
              className="inline-flex items-center gap-1.5 rounded-lg bg-[#292923] px-3.5 py-2 text-xs font-medium text-[#F5F0E7] transition-colors hover:bg-[#3A3A32]"
            >
              <span>Get started</span>
              <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          </motion.div>

          <button
            type="button"
            onClick={() => setMobileMenuOpen(!mobileMenuOpen)}
            className="inline-flex h-9 w-9 items-center justify-center rounded-lg border border-[#292923]/15 bg-[#FAF7F2] text-[#292923] md:hidden cursor-pointer"
            aria-label="Toggle mobile menu"
          >
            {mobileMenuOpen ? <X className="h-4 w-4" /> : <Menu className="h-4 w-4" />}
          </button>
        </div>
      </div>

      {/* Mobile Expandable Menu */}
      <AnimatePresence>
        {mobileMenuOpen && (
          <motion.div
            initial={{ height: 0, opacity: 0 }}
            animate={{ height: "auto", opacity: 1 }}
            exit={{ height: 0, opacity: 0 }}
            transition={{ duration: 0.2 }}
            className="overflow-hidden border-t border-[#292923]/10 bg-[#FAF7F2] md:hidden"
          >
            <div className="space-y-4 px-4 py-4">
              {NAV_SECTIONS.map((sec) => (
                <div key={sec.id} className="space-y-1.5">
                  <p className="font-mono-num text-[10px] font-semibold uppercase tracking-[0.14em] text-[#986443]">
                    {sec.label}
                  </p>
                  <div className="grid grid-cols-1 gap-1">
                    {sec.options.map((opt) => (
                      <Link
                        key={opt.href}
                        href={opt.href}
                        onClick={() => setMobileMenuOpen(false)}
                        className="rounded-lg px-2.5 py-2 text-xs font-medium text-[#292923] hover:bg-[#292923]/[0.05]"
                      >
                        {opt.label}
                      </Link>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </header>
  );
}
