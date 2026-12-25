"use client";

import React, { useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  Activity,
  AudioWaveform,
  BookOpen,
  Cpu,
  Database,
  FileBarChart,
  FlaskConical,
  GitCompare,
  LayoutDashboard,
  Menu,
  Mic,
  ShieldAlert,
  Terminal,
  UserCheck,
  X,
} from "lucide-react";
import { MynaLogo } from "./myna-logo";
import { cn } from "@/lib/utils";

interface NavItem {
  label: string;
  href: string;
  icon: React.ComponentType<{ className?: string }>;
}

interface NavGroup {
  title: string;
  items: NavItem[];
}

const NAV_GROUPS: NavGroup[] = [
  {
    title: "Workspace",
    items: [
      { label: "Dashboard", href: "/dashboard", icon: LayoutDashboard },
      { label: "Voice Studio", href: "/studio", icon: Mic },
    ],
  },
  {
    title: "Labs",
    items: [
      { label: "Voice Anatomy", href: "/labs/anatomy", icon: AudioWaveform },
      { label: "Voice Stress Lab", href: "/labs/stress", icon: ShieldAlert },
      { label: "Comparison Lab", href: "/labs/comparison", icon: GitCompare },
    ],
  },
  {
    title: "Hub",
    items: [
      { label: "Datasets", href: "/hub/datasets", icon: Database },
      { label: "Voice Profiles", href: "/hub/profiles", icon: UserCheck },
      { label: "Models", href: "/hub/models", icon: Cpu },
      { label: "Benchmarks", href: "/hub/benchmarks", icon: Activity },
      { label: "Experiments", href: "/hub/experiments", icon: FlaskConical },
    ],
  },
  {
    title: "Resources",
    items: [
      { label: "Reports", href: "/reports", icon: FileBarChart },
      { label: "API Playground", href: "/api-playground", icon: Terminal },
      { label: "Documentation", href: "/docs", icon: BookOpen },
    ],
  },
];

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const [mobileOpen, setMobileOpen] = useState(false);

  const sidebarContent = (
    <div className="flex h-full flex-col justify-between bg-[#F5F0E7] px-3 py-5">
      <div className="space-y-7">
        <Link
          href="/"
          className="flex items-center gap-2.5 px-2.5"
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

        <nav className="space-y-5" aria-label="Workspace navigation">
          {NAV_GROUPS.map((group) => (
            <div key={group.title} className="space-y-1">
              <p className="px-2.5 text-[10px] font-semibold uppercase tracking-[0.12em] text-[#858073]">
                {group.title}
              </p>
              <div className="space-y-0.5">
                {group.items.map((item) => {
                  const Icon = item.icon;
                  const active =
                    pathname === item.href ||
                    pathname.startsWith(`${item.href}/`);
                  return (
                    <Link
                      key={item.href}
                      href={item.href}
                      onClick={() => setMobileOpen(false)}
                      className={cn(
                        "flex items-center gap-2.5 rounded-lg px-2.5 py-1.5 text-[13px] transition-colors",
                        active
                          ? "bg-[#292923]/[0.07] font-medium text-[#292923]"
                          : "text-[#5C594F] hover:bg-[#292923]/[0.04] hover:text-[#292923]"
                      )}
                    >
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
              </div>
            </div>
          ))}
        </nav>
      </div>

      <div className="px-2.5 pt-4 border-t border-[#292923]/10">
        <p className="font-mono-num text-[10px] text-[#858073]">
          sarvam-pilot-2026
        </p>
        <p className="mt-0.5 text-[11px] text-[#5C594F]">
          Bulbul v4 Pro • Beta Track
        </p>
      </div>
    </div>
  );

  return (
    <div className="flex min-h-screen bg-[#F5F0E7] text-[#292923]">
      {/* Desktop Sidebar */}
      <aside className="hidden w-56 shrink-0 border-r border-[#292923]/10 lg:block">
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
          <div className="relative z-10 w-60 border-r border-[#292923]/10 bg-[#F5F0E7]">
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
        <header className="sticky top-0 z-30 flex h-13 items-center justify-between border-b border-[#292923]/10 bg-[#F5F0E7]/85 px-4 backdrop-blur-md sm:px-8">
          <div className="flex items-center gap-3">
            <button
              onClick={() => setMobileOpen(true)}
              className="rounded-lg border border-[#292923]/15 bg-[#FAF7F2] p-1.5 text-[#292923] lg:hidden"
              aria-label="Open navigation"
            >
              <Menu className="h-4 w-4" />
            </button>
            <span className="font-mono-num text-[11px] text-[#858073]">
              shruti / {pathname.replace(/^\//, "") || "workspace"}
            </span>
          </div>

          <div className="flex items-center gap-3">
            <span className="hidden items-center gap-1.5 text-[11px] text-[#5C594F] sm:inline-flex">
              <span className="h-1.5 w-1.5 rounded-full bg-[#E4B343]" />
              Frontend Workspace
            </span>
            <Link
              href="/labs/anatomy"
              className="rounded-lg bg-[#292923] px-3 py-1.5 text-xs font-medium text-[#F5F0E7] transition-colors hover:bg-[#3A3A32]"
            >
              Inspect Audio
            </Link>
          </div>
        </header>

        <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-8 sm:px-8">
          {children}
        </main>
      </div>
    </div>
  );
}
