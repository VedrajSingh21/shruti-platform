"use client";

import React, { useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { motion } from "framer-motion";
import {
  Activity,
  ArrowLeft,
  AudioWaveform,
  BookOpen,
  Cpu,
  Database,
  FileBarChart,
  FlaskConical,
  GitCompare,
  LayoutDashboard,
  Mic,
  ShieldAlert,
  Terminal,
  UserCheck,
  X,
} from "lucide-react";
import { MynaLogo } from "./myna-logo";
import { TopNavbar } from "./top-navbar";
import { cn } from "@/lib/utils";

interface NavItem {
  label: string;
  href: string;
  icon: React.ComponentType<{ className?: string }>;
}

type SectionKey = "labs" | "hub" | "methodology";

const SECTION_MENUS: Record<
  SectionKey,
  { title: string; subtitle: string; items: NavItem[] }
> = {
  labs: {
    title: "Engineering Labs",
    subtitle: "Inspect, stress-test & compare speech",
    items: [
      { label: "Dashboard", href: "/dashboard", icon: LayoutDashboard },
      { label: "Voice Anatomy", href: "/labs/anatomy", icon: AudioWaveform },
      { label: "Voice Stress Lab", href: "/labs/stress", icon: ShieldAlert },
      { label: "Comparison Lab", href: "/labs/comparison", icon: GitCompare },
      { label: "Voice Studio", href: "/studio", icon: Mic },
    ],
  },
  hub: {
    title: "Shruti Hub",
    subtitle: "Datasets, profiles, models & runs",
    items: [
      { label: "Datasets", href: "/hub/datasets", icon: Database },
      { label: "Voice Profiles", href: "/hub/profiles", icon: UserCheck },
      { label: "Models", href: "/hub/models", icon: Cpu },
      { label: "Benchmarks", href: "/hub/benchmarks", icon: Activity },
      { label: "Experiments", href: "/hub/experiments", icon: FlaskConical },
    ],
  },
  methodology: {
    title: "Methodology & API",
    subtitle: "Protocol, reports & REST reference",
    items: [
      { label: "Methodology", href: "/docs", icon: BookOpen },
      { label: "Reports Center", href: "/reports", icon: FileBarChart },
      { label: "API Playground", href: "/api-playground", icon: Terminal },
    ],
  },
};

function getSectionFromPath(pathname: string): SectionKey {
  if (pathname.startsWith("/hub")) return "hub";
  if (
    pathname.startsWith("/docs") ||
    pathname.startsWith("/reports") ||
    pathname.startsWith("/api-playground")
  ) {
    return "methodology";
  }
  return "labs";
}

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const [mobileOpen, setMobileOpen] = useState(false);

  const activeSection = getSectionFromPath(pathname);
  const menu = SECTION_MENUS[activeSection];

  const sidebarContent = (
    <div className="flex h-full flex-col justify-between bg-[#F5F0E7] px-3.5 py-5">
      <div className="space-y-6">
        <Link
          href="/"
          className="flex items-center gap-2.5 px-2"
          onClick={() => setMobileOpen(false)}
        >
          <MynaLogo size={30} />
          <div className="flex items-baseline gap-1.5">
            <span className="text-sm font-semibold tracking-tight text-[#292923]">
              Shruti
            </span>
            <span className="text-[11px] text-[#986443]">श्रुति</span>
          </div>
        </Link>

        <div className="space-y-3">
          <div className="px-2">
            <p className="font-mono-num text-[10px] font-semibold uppercase tracking-[0.14em] text-[#986443]">
              {menu.title}
            </p>
            <p className="mt-0.5 text-[11px] text-[#858073]">{menu.subtitle}</p>
          </div>

          <nav className="space-y-1" aria-label={menu.title}>
            {menu.items.map((item) => {
              const Icon = item.icon;
              const active =
                pathname === item.href || pathname.startsWith(`${item.href}/`);
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  onClick={() => setMobileOpen(false)}
                  className={cn(
                    "relative flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-[13px] transition-colors",
                    active
                      ? "font-medium text-[#292923]"
                      : "text-[#5C594F] hover:bg-[#292923]/[0.04] hover:text-[#292923]"
                  )}
                >
                  {active && (
                    <motion.span
                      layoutId="sidebar-active-pill"
                      transition={{ type: "spring", stiffness: 380, damping: 32 }}
                      className="absolute inset-0 -z-10 rounded-lg bg-[#292923]/[0.07]"
                    />
                  )}
                  <Icon
                    className={cn(
                      "h-3.5 w-3.5 shrink-0",
                      active ? "text-[#986443]" : "text-[#858073]"
                    )}
                  />
                  <span>{item.label}</span>
                </Link>
              );
            })}
          </nav>
        </div>
      </div>

      <div className="space-y-3 border-t border-[#292923]/10 px-2 pt-4">
        <Link
          href="/"
          className="inline-flex items-center gap-1.5 text-xs font-medium text-[#5C594F] hover:text-[#292923]"
        >
          <ArrowLeft className="h-3.5 w-3.5" />
          Back to Home
        </Link>
        <div>
          <p className="font-mono-num text-[10px] text-[#858073]">
            shruti-workspace
          </p>
          <p className="text-[11px] text-[#5C594F]">Sarvam’s latest TTS model • Voice AI</p>
        </div>
      </div>
    </div>
  );

  return (
    <div className="flex min-h-screen bg-[#F5F0E7] text-[#292923]">
      {/* Desktop Contextual Sidebar */}
      <aside className="hidden w-60 shrink-0 border-r border-[#292923]/10 lg:block">
        <div className="sticky top-0 h-screen overflow-y-auto">
          {sidebarContent}
        </div>
      </aside>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div
            className="fixed inset-0 bg-[#292923]/30 backdrop-blur-[2px]"
            onClick={() => setMobileOpen(false)}
          />
          <div className="relative z-10 w-64 border-r border-[#292923]/10 bg-[#F5F0E7]">
            <button
              onClick={() => setMobileOpen(false)}
              className="absolute right-3 top-4 rounded-md p-1 text-[#5C594F] hover:bg-[#292923]/5"
              aria-label="Close navigation"
            >
              <X className="h-4 w-4" />
            </button>
            {sidebarContent}
          </div>
        </div>
      )}

      {/* Main Content */}
      <div className="flex min-w-0 flex-1 flex-col">
        <TopNavbar
          hideLogo
          showSidebarTrigger
          onOpenMobileSidebar={() => setMobileOpen(true)}
        />

        <motion.main
          key={pathname}
          initial={{ opacity: 0, y: 8 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.28, ease: [0.22, 1, 0.36, 1] }}
          className="mx-auto w-full max-w-6xl flex-1 px-4 py-8 sm:px-8"
        >
          {children}
        </motion.main>
      </div>
    </div>
  );
}
