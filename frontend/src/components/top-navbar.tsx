"use client";

import React, { useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { AnimatePresence, motion, useReducedMotion } from "framer-motion";
import { Menu, Search, X } from "lucide-react";
import { MynaLogo } from "./myna-logo";
import { cn } from "@/lib/utils";

const SEARCH_CATALOG = [
  { group: "Primary", label: "Newsroom", sub: "Import and review your source", href: "/dashboard" },
  { group: "Primary", label: "Voice Studio", sub: "Write and generate narration", href: "/studio" },
  { group: "Primary", label: "Audio Library", sub: "Upload, record, search and reuse actual audio", href: "/library" },
  { group: "Primary", label: "Speech Verification", sub: "Check approved claims against actual speech", href: "/verification" },
  { group: "Labs", label: "Audio Refinement", sub: "Edit selected regions and preserve versions", href: "/refinement" },
  { group: "Developer", label: "Reports and API", sub: "Export evidence and run authorized API requests", href: "/api-playground" },
  { group: "Labs", label: "Beta Testing Lab", sub: "Build and run approved controlled speech suites", href: "/labs/beta" },
  { group: "Newsroom", label: "Editorial Agent", sub: "Plan and execute scoped editorial operations", href: "/hub/editorial-agent" },
  { group: "Newsroom", label: "Production Exports", sub: "Private audio, evidence and release packages", href: "/reports/production" },
  { group: "Newsroom", label: "Editorial workspace", sub: "Source, language editions, review and corrections", href: "/dashboard" },
  {
    group: "Datasets",
    label: "Speech Atlas",
    sub: "Search owned recordings, datasets and private resources",
    href: "/hub/datasets",
  },
  {
    group: "Datasets",
    label: "Human Speech References",
    sub: "Create authorized, measured voice profiles",
    href: "/hub/profiles",
  },
  {
    group: "Datasets",
    label: "Breath & Pause Annotations",
    sub: "Inspect and annotate audio you select",
    href: "/labs/anatomy",
  },
  {
    group: "Benchmarks",
    label: "Indian Speech Reliability Suite",
    sub: "Open the existing fictional benchmark protocol",
    href: "/labs/stress",
  },
  {
    group: "Benchmarks",
    label: "Breath Variability Benchmark",
    sub: "Open the breath measurement tools",
    href: "/labs/stress#breath",
  },
  {
    group: "Benchmarks",
    label: "5x Repeat Confirmation",
    sub: "Interleaved regression confirmation protocol",
    href: "/labs/stress#repeat",
  },
  {
    group: "Models",
    label: "Sarvam Saaras STT",
    sub: "Automated speech transcription signal",
    href: "/hub/models",
  },
  {
    group: "Labs",
    label: "Voice Anatomy Inspector",
    sub: "Waveform, F0 pitch contour & breath verification",
    href: "/labs/anatomy",
  },
  {
    group: "Labs",
    label: "Comparison Lab",
    sub: "Side-by-side Human vs. Synthetic acoustic delta",
    href: "/labs/comparison",
  },
];

interface NavItem {
  id: string;
  label: string;
  href: string;
  matchPrefixes: string[];
}

const NAV_ITEMS:NavItem[]=[
  { id:"newsroom",label:"Newsroom",href:"/dashboard",matchPrefixes:["/dashboard"] },
  { id:"studio",label:"Voice Studio",href:"/studio",matchPrefixes:["/studio"] },
  { id:"audio",label:"Audio Library",href:"/library",matchPrefixes:["/library","/transcription"] },
  { id:"verify",label:"Verification",href:"/verification",matchPrefixes:["/verification"] },
  { id:"labs",label:"Advanced",href:"/labs/anatomy",matchPrefixes:["/labs","/hub","/refinement","/reports","/api-playground"] },
  { id:"docs",label:"Docs",href:"/docs",matchPrefixes:["/docs"] },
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
  const router = useRouter();
  const [hoveredId, setHoveredId] = useState<string | null>(null);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [searchOpen, setSearchOpen] = useState(false);
  const [searchQuery, setSearchQuery] = useState("");
  const searchInputRef = useRef<HTMLInputElement | null>(null);
  const searchDialogRef=useRef<HTMLDivElement>(null),searchTrigger=useRef<HTMLButtonElement>(null);
  const reduced=useReducedMotion();

  const searchItems = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    if (!q) return SEARCH_CATALOG.slice(0, 8);
    return SEARCH_CATALOG.filter(
      (it) =>
        it.label.toLowerCase().includes(q) ||
        it.sub.toLowerCase().includes(q) ||
        it.group.toLowerCase().includes(q)
    ).slice(0, 10);
  }, [searchQuery]);

  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setSearchOpen((prev) => !prev);
      }
      if (e.key === "Escape") {
        if(searchDialogRef.current)searchTrigger.current?.focus();setSearchOpen(false);setMobileMenuOpen(false);
      }
    };
    document.addEventListener("keydown", handleKeyDown);
    return () => document.removeEventListener("keydown", handleKeyDown);
  }, []);

  useEffect(() => {
    if (searchOpen) {
      const timer=setTimeout(() => searchInputRef.current?.focus(), 40);return()=>clearTimeout(timer);
    }
  }, [searchOpen]);

  return (
    <header className="sticky top-0 z-40 border-b border-[#D8CEC0] bg-[#F5F0E7]/92 backdrop-blur-md">
      <div className="mx-auto flex h-[68px] max-w-[1280px] items-center justify-between gap-4 px-4 sm:px-6 lg:px-12">
        {/* Left: Brand or Mobile Sidebar Trigger */}
        <div className="flex items-center gap-3">
          {showSidebarTrigger && onOpenMobileSidebar && (
            <button
              type="button"
              onClick={onOpenMobileSidebar}
              className="inline-flex h-9 w-9 items-center justify-center rounded-lg border border-[#D8CEC0] bg-[#FFFDFA] text-[#292923] lg:hidden cursor-pointer"
              aria-label="Open section menu"
            >
              <Menu className="h-4 w-4" />
            </button>
          )}
          {!hideLogo && (
            <Link
              href="/"
              className="group flex items-center gap-2.5 rounded-lg px-2 py-1.5 transition-colors hover:bg-[#EFE8DC]/70"
            >
              <MynaLogo size={30} />
              <span className="text-[19px] font-bold tracking-tight text-[#292923]">
                shruti.
              </span>
            </Link>
          )}
        </div>

        {/* Center: Clean Editorial Nav Links with Hover Pill + Active Underline */}
        <nav
          className="hidden items-center gap-1 lg:flex"
          onMouseLeave={() => setHoveredId(null)}
          aria-label="Primary navigation"
        >
          {NAV_ITEMS.map((item) => {
            const isActive =
              pathname === item.href ||
              item.matchPrefixes.some((p) => pathname.startsWith(p));
            const isHovered = hoveredId === item.id;

            return (
              <motion.div
                key={item.id}
                onMouseEnter={() => setHoveredId(item.id)}
                whileHover={reduced?undefined:{ y: -1 }}
                whileTap={reduced?undefined:{ scale: 0.97 }}
                transition={{ type: "spring", stiffness: 420, damping: 30 }}
                className="relative"
              >
                <Link
                  href={item.href}
                  aria-current={isActive?"page":undefined}
                  className={cn(
                    "relative inline-flex h-10 items-center rounded-lg px-3 py-2 text-[13px] font-medium transition-colors",
                    isActive
                      ? "text-[#75492F]"
                      : "text-[#625A50] hover:text-[#292923]"
                  )}
                >
                  {isHovered && (
                    <motion.span
                      layoutId="top-nav-hover-pill"
                      transition={{ type: "spring", stiffness: 420, damping: 32 }}
                      className="absolute inset-0 -z-10 rounded-lg bg-[#EFE8DC]"
                    />
                  )}
                  <span>{item.label}</span>
                  {isActive && (
                    <span className="absolute bottom-1 left-4 right-4 h-[2px] rounded-full bg-[#75492F]" />
                  )}
                </Link>
              </motion.div>
            );
          })}
        </nav>

        {/* Right: Search Icon + Sign in (GitHub) */}
        <div className="flex items-center gap-2.5">
          <motion.button
            type="button"
            ref={searchTrigger}
            aria-expanded={searchOpen}
            whileHover={reduced?undefined:{ y: -1 }}
            whileTap={reduced?undefined:{ scale: 0.96 }}
            onClick={() => setSearchOpen(true)}
            className="inline-flex h-9 w-9 items-center justify-center rounded-lg text-[#292923] transition-colors hover:bg-[#EFE8DC] cursor-pointer"
            aria-label="Search (Ctrl+K)"
            title="Search (⌘K)"
          >
            <Search className="h-[18px] w-[18px]" />
          </motion.button>

          <motion.div
            whileHover={reduced?undefined:{ y: -1 }}
            whileTap={reduced?undefined:{ scale: 0.97 }}
            className="hidden sm:block"
          >
            <Link
              href="/signin"
              className="inline-flex h-9 items-center gap-2 rounded-lg border border-[#9C8E7E] bg-[#FFFDFA] px-3.5 text-[13px] font-medium text-[#292923] transition-colors hover:bg-[#EFE8DC]"
            >
              <svg
                viewBox="0 0 24 24"
                className="h-4 w-4 fill-current text-[#292923]"
                aria-hidden="true"
              >
                <path d="M12 .5C5.65.5.5 5.65.5 12c0 5.08 3.29 9.39 7.86 10.91.58.11.79-.25.79-.56 0-.28-.01-1.02-.02-2-3.2.69-3.87-1.54-3.87-1.54-.52-1.33-1.28-1.69-1.28-1.69-1.05-.72.08-.7.08-.7 1.16.08 1.77 1.19 1.77 1.19 1.03 1.77 2.71 1.26 3.37.96.1-.75.4-1.26.73-1.55-2.55-.29-5.23-1.28-5.23-5.68 0-1.25.45-2.28 1.19-3.08-.12-.29-.52-1.46.11-3.05 0 0 .97-.31 3.17 1.18a11.02 11.02 0 0 1 5.78 0c2.2-1.49 3.17-1.18 3.17-1.18.63 1.59.23 2.76.11 3.05.74.8 1.19 1.83 1.19 3.08 0 4.41-2.69 5.39-5.25 5.67.41.36.78 1.07.78 2.15 0 1.55-.01 2.8-.01 3.18 0 .31.21.68.8.56A11.51 11.51 0 0 0 23.5 12C23.5 5.65 18.35.5 12 .5Z" />
              </svg>
              <span>Sign in</span>
            </Link>
          </motion.div>

          <button
            type="button"
            onClick={() => setMobileMenuOpen(!mobileMenuOpen)}
            className="inline-flex h-9 w-9 items-center justify-center rounded-lg border border-[#D8CEC0] bg-[#FFFDFA] text-[#292923] lg:hidden cursor-pointer"
            aria-label="Toggle mobile menu"
            aria-expanded={mobileMenuOpen}
          >
            {mobileMenuOpen ? <X className="h-4 w-4" /> : <Menu className="h-4 w-4" />}
          </button>
        </div>
      </div>

      {/* Mobile Menu */}
      <AnimatePresence>
        {mobileMenuOpen && (
          <motion.div
            initial={reduced?false:{ height: 0, opacity: 0 }}
            animate={{ height: "auto", opacity: 1 }}
            exit={{ height: 0, opacity: 0 }}
            transition={{ duration: reduced?0:0.2 }}
            className="overflow-hidden border-t border-[#D8CEC0] bg-[#FFFDFA] lg:hidden"
          >
            <div className="grid grid-cols-1 gap-1.5 px-4 py-3">
              {NAV_ITEMS.map((item) => (
                <Link
                  key={item.id}
                  href={item.href}
                  onClick={() => setMobileMenuOpen(false)}
                  className="rounded-lg px-3 py-2.5 text-sm font-medium text-[#292923] hover:bg-[#EFE8DC]"
                >
                  {item.label}
                </Link>
              ))}
              <Link
                href="/signin"
                onClick={() => setMobileMenuOpen(false)}
                className="mt-1 rounded-lg border border-[#9C8E7E] px-3 py-2.5 text-center text-sm font-medium text-[#292923]"
              >
                Sign in
              </Link>
            </div>
          </motion.div>
        )}
      </AnimatePresence>

      {/* Global Search Dialog (Ctrl/Cmd + K) */}
      <AnimatePresence>
        {searchOpen && (
          <div className="fixed inset-0 z-50 flex items-start justify-center px-4 pt-20">
            <motion.div
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              onClick={() => {setSearchOpen(false);searchTrigger.current?.focus();}}
              className="fixed inset-0 bg-[#292923]/35 backdrop-blur-[2px]"
            />
            <motion.div
              initial={reduced?false:{ opacity: 0, y: -10, scale: 0.98 }}
              animate={{ opacity: 1, y: 0, scale: 1 }}
              exit={{ opacity: 0, y: -8, scale: 0.98 }}
              transition={{ duration: reduced?0:0.16 }}
              className="relative z-10 w-full max-w-[640px] overflow-hidden rounded-2xl border border-[#D8CEC0] bg-[#FFFDFA] shadow-[0_8px_24px_rgba(41,41,35,0.12)]"
              role="dialog"
              ref={searchDialogRef}
              aria-modal="true"
              aria-label="Global resource search"
              onKeyDown={event=>{if(event.key!=="Tab")return;const elements=Array.from(searchDialogRef.current?.querySelectorAll<HTMLElement>("a[href],button,input")||[]);const first=elements[0],last=elements.at(-1);if(event.shiftKey&&document.activeElement===first){event.preventDefault();last?.focus();}else if(!event.shiftKey&&document.activeElement===last){event.preventDefault();first?.focus();}}}
            >
              <div className="flex items-center gap-3 border-b border-[#D8CEC0] px-4 py-3">
                <Search className="h-4 w-4 text-[#70675C]" />
                <input
                  ref={searchInputRef}
                  aria-label="Search available tools"
                  type="text"
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" && searchItems[0]) {
                      router.push(searchItems[0].href);
                      setSearchOpen(false);
                    }
                  }}
                  placeholder="Search newsroom, research, voice tools..."
                  className="w-full bg-transparent text-sm text-[#292923] placeholder:text-[#70675C] focus-visible:outline-[#75492F]"
                />
                <button
                  onClick={() => {setSearchOpen(false);searchTrigger.current?.focus();}}
                  aria-label="Close search"
                  className="rounded px-1.5 py-0.5 font-mono-num text-[10px] text-[#70675C] hover:bg-[#EFE8DC] cursor-pointer"
                >
                  ESC
                </button>
              </div>
              <div className="max-h-80 overflow-y-auto p-2">
                {searchItems.length === 0 ? (
                  <p className="px-3 py-6 text-center text-xs text-[#625A50]">
                    No matching resources. Try &ldquo;Hindi&rdquo;, &ldquo;Saaras&rdquo;, or &ldquo;Breath&rdquo;.
                  </p>
                ) : (
                  searchItems.map((item, idx) => (
                    <Link
                      key={`${item.group}-${item.label}-${idx}`}
                      href={item.href}
                      onClick={() => setSearchOpen(false)}
                      className="flex items-center justify-between rounded-xl px-3 py-2.5 text-xs transition-colors hover:bg-[#EFE8DC]"
                    >
                      <div>
                        <p className="font-semibold text-[#292923]">{item.label}</p>
                        <p className="text-[11px] text-[#625A50]">{item.sub}</p>
                      </div>
                      <span className="rounded-full bg-[#EFE8DC] px-2 py-0.5 font-mono-num text-[10px] text-[#75492F]">
                        {item.group}
                      </span>
                    </Link>
                  ))
                )}
              </div>
            </motion.div>
          </div>
        )}
      </AnimatePresence>
    </header>
  );
}
