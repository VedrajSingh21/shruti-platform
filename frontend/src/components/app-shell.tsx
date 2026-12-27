"use client";

import React, { useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { motion } from "framer-motion";
import {
  AudioWaveform,
  Headphones,
  BookOpen,
  FileBarChart,
  FlaskConical,
  GitCompare,
  Layers,
  Menu,
  Mic,
  Newspaper,
  Search,
  Scissors,
  ShieldCheck,
  Share2,
  X,
} from "lucide-react";
import { MynaLogo } from "./myna-logo";
import { AccountControl } from "./account-control";
import { cn } from "@/lib/utils";

interface DockItem {
  label: string;
  href: string;
  icon: React.ComponentType<{ className?: string }>;
  matchPrefixes: string[];
}

const DOCK_ITEMS: DockItem[] = [
  { label: "Library", href: "/library", icon: Headphones, matchPrefixes: ["/library", "/transcription"] },
  { label: "Verify", href: "/verification", icon: ShieldCheck, matchPrefixes: ["/verification"] },
  { label: "Refine", href: "/refinement", icon: Scissors, matchPrefixes: ["/refinement"] },
  { label: "Newsroom", href: "/dashboard", icon: Newspaper, matchPrefixes: ["/dashboard", "/newsroom"] },
  {
    label: "Hub",
    href: "/hub/datasets",
    icon: Layers,
    matchPrefixes: ["/hub"],
  },
  {
    label: "Studio",
    href: "/studio",
    icon: Mic,
    matchPrefixes: ["/studio"],
  },
  {
    label: "Anatomy",
    href: "/labs/anatomy",
    icon: AudioWaveform,
    matchPrefixes: ["/labs/anatomy"],
  },
  {
    label: "Test",
    href: "/labs/stress",
    icon: FlaskConical,
    matchPrefixes: ["/labs/stress", "/labs/beta"],
  },
  {
    label: "Compare",
    href: "/labs/comparison",
    icon: GitCompare,
    matchPrefixes: ["/labs/comparison"],
  },
  {
    label: "Experiments",
    href: "/hub/experiments",
    icon: Share2,
    matchPrefixes: ["/hub/experiments"],
  },
];

const DOCK_BOTTOM: DockItem[] = [
  {
    label: "Reports",
    href: "/reports",
    icon: FileBarChart,
    matchPrefixes: ["/reports"],
  },
  {
    label: "Docs",
    href: "/docs",
    icon: BookOpen,
    matchPrefixes: ["/docs", "/api-playground"],
  },
];

function getHeaderContext(pathname: string) {
  if (pathname.startsWith("/verification") || pathname.startsWith("/refinement")) return {breadcrumb:"Speech tools",tabs:[{label:"Library",href:"/library"},{label:"Verification",href:"/verification"},{label:"Refinement",href:"/refinement"},{label:"Anatomy",href:"/labs/anatomy"},{label:"Compare",href:"/labs/comparison"}]};
  if (pathname.startsWith("/library") || pathname.startsWith("/transcription")) return {breadcrumb:"Audio Library",tabs:[{label:"Library",href:"/library"},{label:"Transcription",href:"/transcription"},{label:"Studio",href:"/studio"}]};
  if (pathname.startsWith("/dashboard") || pathname.startsWith("/newsroom")) {
    return { breadcrumb: "Newsroom", tabs: [{label:"Editorial desk",href:"/dashboard"},{label:"Voice studio",href:"/studio"},{label:"Research",href:"/hub/datasets"},{label:"Editorial agent",href:"/hub/editorial-agent"},{label:"Release packages",href:"/reports/production"}] };
  }
  if (pathname.startsWith("/hub")) {
    return {
      breadcrumb: "Hub",
      tabs: [
        { label: "Datasets", href: "/hub/datasets" },
        { label: "Benchmarks", href: "/hub/benchmarks" },
        { label: "Models", href: "/hub/models" },
        { label: "Profiles", href: "/hub/profiles" },
        { label: "Editorial agent", href: "/hub/editorial-agent" },
      ],
    };
  }
  if (pathname.startsWith("/labs") || pathname.startsWith("/studio") || pathname.startsWith("/dashboard")) {
    return {
      breadcrumb: "Engineering Labs",
      tabs: [
        { label: "Workspace", href: "/dashboard" },
        { label: "Anatomy", href: "/labs/anatomy" },
        { label: "Stress Lab", href: "/labs/stress" },
        { label: "Beta Lab", href: "/labs/beta" },
        { label: "Compare", href: "/labs/comparison" },
        { label: "Studio", href: "/studio" },
      ],
    };
  }
  return {
    breadcrumb: "Documentation & Reports",
    tabs: [
      { label: "Docs", href: "/docs" },
      { label: "Reports", href: "/reports" },
      { label: "Production exports", href: "/reports/production" },
      { label: "API Playground", href: "/api-playground" },
    ],
  };
}

export function AppShell({
  children,
  inspector,
}: {
  children: React.ReactNode;
  inspector?: React.ReactNode;
}) {
  const pathname = usePathname();
  const [mobileOpen, setMobileOpen] = useState(false);
  const ctx = getHeaderContext(pathname);

  const railContent = (
    <div className="flex min-h-full flex-col justify-between bg-[#201F1B] py-4 text-[#F5F0E7]">
      <div className="flex flex-col items-center gap-6">
        {/* Single Shruti Bird Mark (Dark variant) */}
        <Link
          href="/"
          className="flex h-11 w-11 items-center justify-center rounded-xl transition-colors hover:bg-[#2E2C26]"
          title="Shruti Home"
          onClick={() => setMobileOpen(false)}
        >
          <MynaLogo variant="dark" size={32} />
        </Link>

        {/* Primary Rail */}
        <nav className="flex w-full flex-col items-center gap-1 px-1.5" aria-label="Workspace dock">
          {DOCK_ITEMS.map((item) => {
            const Icon = item.icon;
            const active =
              item.href === "/hub/experiments"
                ? pathname.startsWith("/hub/experiments")
                : item.href === "/hub/datasets"
                ? pathname.startsWith("/hub") && !pathname.startsWith("/hub/experiments")
                : item.matchPrefixes.some((p) => pathname.startsWith(p));

            return (
              <Link
                key={item.href}
                href={item.href}
                onClick={() => setMobileOpen(false)}
                className={cn(
                  "relative flex w-full flex-col items-center gap-1 rounded-xl py-2.5 text-[11px] font-medium transition-colors",
                  active
                    ? "bg-[#2F2D27] text-[#E4B343]"
                    : "text-[#C5BDB0] hover:bg-[#2A2822] hover:text-[#F5F0E7]"
                )}
              >
                {active && (
                  <span className="absolute left-0 top-2.5 bottom-2.5 w-[3px] rounded-r-full bg-[#E4B343]" />
                )}
                <Icon className="h-[18px] w-[18px]" />
                <span>{item.label}</span>
              </Link>
            );
          })}
        </nav>
      </div>

      {/* Bottom Rail */}
      <div className="flex w-full flex-col items-center gap-1 border-t border-[#48463E]/50 px-1.5 pt-3">
        {DOCK_BOTTOM.map((item) => {
          const Icon = item.icon;
          const active = item.matchPrefixes.some((p) => pathname.startsWith(p));
          return (
            <Link
              key={item.href}
              href={item.href}
              onClick={() => setMobileOpen(false)}
              className={cn(
                "relative flex w-full flex-col items-center gap-1 rounded-xl py-2 text-[11px] font-medium transition-colors",
                active
                  ? "bg-[#2F2D27] text-[#E4B343]"
                  : "text-[#C5BDB0] hover:bg-[#2A2822] hover:text-[#F5F0E7]"
              )}
            >
              <Icon className="h-4 w-4" />
              <span>{item.label}</span>
            </Link>
          );
        })}
      </div>
    </div>
  );

  return (
    <div className="flex min-h-screen bg-[#F5F0E7] text-[#292923]">
      {/* Desktop Dark Navigation Dock (88px) */}
      <aside className="hidden w-[88px] shrink-0 lg:block">
        <div className="sticky top-0 h-screen overflow-y-auto">{railContent}</div>
      </aside>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div
            className="fixed inset-0 bg-[#201F1B]/45 backdrop-blur-[2px]"
            onClick={() => setMobileOpen(false)}
          />
          <div className="relative z-10 w-[96px] bg-[#201F1B]">
            <button
              onClick={() => setMobileOpen(false)}
              className="absolute -right-10 top-3 rounded-lg bg-[#201F1B] p-2 text-[#F5F0E7]"
              aria-label="Close dock"
            >
              <X className="h-4 w-4" />
            </button>
            <div className="h-full overflow-y-auto">{railContent}</div>
          </div>
        </div>
      )}

      {/* Main Content + Header + Optional Contextual Inspector */}
      <div className="flex min-w-0 flex-1 flex-col">
        {/* Global Horizontal Command Header */}
        <header className="sticky top-0 z-30 flex h-14 items-center justify-between gap-4 border-b border-[#D8CEC0] bg-[#F5F0E7]/95 px-4 backdrop-blur-md sm:px-6">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              className="inline-flex h-8 w-8 items-center justify-center rounded-lg border border-[#D8CEC0] bg-[#FFFDFA] text-[#292923] lg:hidden cursor-pointer"
              aria-label="Open dock"
            >
              <Menu className="h-4 w-4" />
            </button>
            <Link
              href="/"
              className="text-base font-bold tracking-tight text-[#292923]"
            >
              shruti.
            </Link>
            <span className="hidden text-xs text-[#70675C] sm:inline">
              Workspace <span className="mx-1">/</span>
              <span className="font-medium text-[#75492F]">{ctx.breadcrumb}</span>
            </span>
          </div>

          {/* Center Context Tabs */}
          <nav className="hidden items-center gap-1 xl:flex" aria-label="Section tabs">
            {ctx.tabs.map((tab) => {
              const active = pathname === tab.href;
              return (
                <Link
                  key={tab.href}
                  href={tab.href}
                  className={cn(
                    "relative px-3 py-1.5 text-[13px] font-medium transition-colors",
                    active
                      ? "text-[#292923]"
                      : "text-[#625A50] hover:text-[#292923]"
                  )}
                >
                  {tab.label}
                  {active && (
                    <span className="absolute bottom-0 left-3 right-3 h-[2px] rounded-full bg-[#75492F]" />
                  )}
                </Link>
              );
            })}
          </nav>

          {/* Right Controls */}
          <div className="flex items-center gap-2.5">
            <Link
              href="/hub/datasets"
              className="hidden items-center gap-2 rounded-lg border border-[#D8CEC0] bg-[#FFFDFA] px-3 py-1.5 text-xs text-[#70675C] hover:border-[#9C8E7E] sm:inline-flex"
            >
              <Search className="h-3.5 w-3.5" />
              <span>Search SHRUTI...</span>
            </Link>
            <a
              href="https://github.com/VedrajSingh21/shruti-platform"
              target="_blank"
              rel="noreferrer"
              className="inline-flex h-8 w-8 items-center justify-center rounded-lg border border-[#D8CEC0] bg-[#FFFDFA] text-[#292923] hover:bg-[#EFE8DC]"
              title="GitHub Repository"
            >
              <svg viewBox="0 0 24 24" className="h-4 w-4 fill-current" aria-hidden="true">
                <path d="M12 .5C5.65.5.5 5.65.5 12c0 5.08 3.29 9.39 7.86 10.91.58.11.79-.25.79-.56 0-.28-.01-1.02-.02-2-3.2.69-3.87-1.54-3.87-1.54-.52-1.33-1.28-1.69-1.28-1.69-1.05-.72.08-.7.08-.7 1.16.08 1.77 1.19 1.77 1.19 1.03 1.77 2.71 1.26 3.37.96.1-.75.4-1.26.73-1.55-2.55-.29-5.23-1.28-5.23-5.68 0-1.25.45-2.28 1.19-3.08-.12-.29-.52-1.46.11-3.05 0 0 .97-.31 3.17 1.18a11.02 11.02 0 0 1 5.78 0c2.2-1.49 3.17-1.18 3.17-1.18.63 1.59.23 2.76.11 3.05.74.8 1.19 1.83 1.19 3.08 0 4.41-2.69 5.39-5.25 5.67.41.36.78 1.07.78 2.15 0 1.55-.01 2.8-.01 3.18 0 .31.21.68.8.56A11.51 11.51 0 0 0 23.5 12C23.5 5.65 18.35.5 12 .5Z" />
              </svg>
            </a>
            <AccountControl/>
          </div>
        </header>

        {/* Body Split: Ivory Workspace + Optional Dark Contextual Inspector */}
        <div className="flex min-w-0 flex-1 flex-col xl:flex-row">
          <motion.main
            key={pathname}
            initial={{ opacity: 0, y: 6 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.22 }}
            className="min-w-0 flex-1 px-4 py-6 sm:px-8"
          >
            {children}
          </motion.main>

          {inspector && (
            <aside className="w-full shrink-0 border-t border-[#48463E] bg-[#201F1B] text-[#F5F0E7] xl:w-[360px] xl:border-l xl:border-t-0">
              <div className="sticky top-14 xl:h-[calc(100vh-3.5rem)] xl:overflow-y-auto">
                {inspector}
              </div>
            </aside>
          )}
        </div>
      </div>
    </div>
  );
}
