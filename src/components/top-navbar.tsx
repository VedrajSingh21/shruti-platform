"use client";

import React, { useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { AnimatePresence, motion } from "framer-motion";
import {
  Activity,
  ArrowRight,
  AudioWaveform,
  BookOpen,
  Database,
  Menu,
  Search,
  ShieldAlert,
  X,
} from "lucide-react";
import { MynaLogo } from "./myna-logo";
import { cn } from "@/lib/utils";
import { api, useCatalog, useWorkspace } from "@/lib/api";

interface NavItem {
  id: string;
  label: string;
  href: string;
  icon: React.ComponentType<{ className?: string }>;
  matchPrefixes: string[];
}

const NAV_ITEMS: NavItem[] = [
  {
    id: "anatomy",
    label: "Voice Anatomy",
    href: "/labs/anatomy",
    icon: AudioWaveform,
    matchPrefixes: ["/labs/anatomy", "/labs/comparison", "/studio", "/dashboard"],
  },
  {
    id: "stress",
    label: "Stress Lab",
    href: "/labs/stress",
    icon: ShieldAlert,
    matchPrefixes: ["/labs/stress"],
  },
  {
    id: "hub",
    label: "Hub",
    href: "/hub/datasets",
    icon: Database,
    matchPrefixes: ["/hub"],
  },
  {
    id: "methodology",
    label: "Methodology",
    href: "/docs",
    icon: BookOpen,
    matchPrefixes: ["/docs", "/reports", "/api-playground"],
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
  const router = useRouter();
  const [hoveredId, setHoveredId] = useState<string | null>(null);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [searchOpen, setSearchOpen] = useState(false);
  const [searchQuery, setSearchQuery] = useState("");
  const {data}=useWorkspace();
  const {data:catalog}=useCatalog();
  const {datasets:DATASETS,profiles:VOICE_PROFILES}=data;
  const {benchmarks:BENCHMARKS,models:MODEL_REGISTRY}=catalog;
  const [user,setUser]=useState<{name:string}|null>(null);
  useEffect(()=>{const c=new AbortController();api<{user:{name:string}|null}>("/auth/session",undefined,c.signal).then(r=>setUser(r.user)).catch(()=>{});return()=>c.abort();},[pathname]);
  async function logout(){try{await api("/auth/logout",{});setUser(null);window.location.assign(new URL("/signin",window.location.origin).href);}catch{window.alert("Unable to sign out. Try again.");}}
  const searchInputRef = useRef<HTMLInputElement | null>(null);

  const searchItems = useMemo(() => {
    const items = [
      ...DATASETS.map((d) => ({
        group: "Datasets",
        label: d.name,
        sub: `${d.language} • ${d.samples} samples`,
        href: "/hub/datasets",
      })),
      ...BENCHMARKS.map((b) => ({
        group: "Benchmarks",
        label: b.name,
        sub: b.focus,
        href: "/hub/benchmarks",
      })),
      ...MODEL_REGISTRY.map((m) => ({
        group: "Models",
        label: m.name,
        sub: `${m.provider} • ${m.category}`,
        href: "/hub/models",
      })),
      ...VOICE_PROFILES.map((v) => ({
        group: "Profiles",
        label: v.name,
        sub: `${v.language} • ${v.pitchMeanHz} Hz`,
        href: "/hub/profiles",
      })),
    ];
    const q = searchQuery.trim().toLowerCase();
    if (!q) return items.slice(0, 8);
    return items
      .filter(
        (it) =>
          it.label.toLowerCase().includes(q) ||
          it.sub.toLowerCase().includes(q) ||
          it.group.toLowerCase().includes(q)
      )
      .slice(0, 10);
  }, [searchQuery,DATASETS,VOICE_PROFILES,BENCHMARKS,MODEL_REGISTRY]);

  useEffect(() => {
    const timer=window.setTimeout(()=>{setMobileMenuOpen(false);setSearchOpen(false);},0);
    return ()=>window.clearTimeout(timer);
  }, [pathname]);

  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setSearchOpen((prev) => !prev);
      }
      if (e.key === "Escape") {
        setSearchOpen(false);
      }
    };
    document.addEventListener("keydown", handleKeyDown);
    return () => document.removeEventListener("keydown", handleKeyDown);
  }, []);

  useEffect(() => {
    if (searchOpen) {
      setTimeout(() => searchInputRef.current?.focus(), 40);
    }
  }, [searchOpen]);

  return (
    <header className="sticky top-0 z-40 border-b border-[#D8CEC0] bg-[#F5F0E7]/90 backdrop-blur-md">
      <div className="mx-auto flex h-16 max-w-[1280px] items-center justify-between gap-4 px-4 sm:px-6 lg:px-8">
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
              className="group flex items-center gap-2.5 rounded-lg px-2 py-1.5 transition-colors hover:bg-[#EFE8DC]"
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

        {/* Center: Button-style Nav Links with Framer Motion Hover Pill + Lift */}
        <nav
          className="hidden items-center gap-2 md:flex"
          onMouseLeave={() => setHoveredId(null)}
          aria-label="Primary navigation"
        >
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const isActive = item.matchPrefixes.some(
              (p) => pathname === p || pathname.startsWith(`${p}/`)
            );
            const isHovered = hoveredId === item.id;

            return (
              <motion.div
                key={item.id}
                onMouseEnter={() => setHoveredId(item.id)}
                whileHover={{ y: -1 }}
                whileTap={{ scale: 0.97 }}
                transition={{ type: "spring", stiffness: 450, damping: 30 }}
                className="relative"
              >
                <Link
                  href={item.href}
                  className={cn(
                    "relative inline-flex h-9 items-center gap-2 rounded-lg border px-3.5 py-2 text-[13px] font-medium transition-colors",
                    isActive
                      ? "border-[#9C8E7E] bg-[#EFE8DC] text-[#75492F]"
                      : "border-transparent bg-transparent text-[#625A50] hover:text-[#292923]"
                  )}
                >
                  {isHovered && !isActive && (
                    <motion.span
                      layoutId="top-nav-hover-pill"
                      transition={{ type: "spring", stiffness: 420, damping: 32 }}
                      className="absolute inset-0 -z-10 rounded-lg border border-[#D8CEC0] bg-[#FFFDFA] shadow-[0_2px_8px_rgba(41,41,35,0.06)]"
                    />
                  )}
                  <Icon
                    className={cn(
                      "h-3.5 w-3.5 transition-colors",
                      isActive || isHovered ? "text-[#75492F]" : "text-[#70675C]"
                    )}
                  />
                  <span>{item.label}</span>
                </Link>
              </motion.div>
            );
          })}
        </nav>

        {/* Right: Search + Auth + Mobile Nav Toggle */}
        <div className="flex items-center gap-2">
          <motion.button
            type="button"
            whileHover={{ y: -1 }}
            whileTap={{ scale: 0.97 }}
            onClick={() => setSearchOpen(true)}
            className="inline-flex h-9 items-center gap-2 rounded-lg border border-[#D8CEC0] bg-[#FFFDFA] px-2.5 text-xs text-[#625A50] transition-colors hover:bg-[#EFE8DC] hover:text-[#292923] cursor-pointer"
            aria-label="Open global search"
          >
            <Search className="h-3.5 w-3.5" />
            <span className="hidden lg:inline">Search</span>
            <kbd className="hidden rounded border border-[#D8CEC0] bg-[#F5F0E7] px-1.5 py-0.5 font-mono-num text-[10px] text-[#70675C] lg:inline">
              ⌘K
            </kbd>
          </motion.button>

          <motion.div
            whileHover={{ y: -1 }}
            whileTap={{ scale: 0.97 }}
            className="hidden sm:block"
          >
            <Link
              href={user?"/dashboard":"/signin"}
              className="inline-flex h-9 items-center rounded-lg border border-[#9C8E7E] bg-[#FFFDFA] px-3.5 text-xs font-medium text-[#75492F] transition-colors hover:bg-[#EFE8DC]"
            >
              {user?"Workspace":"Sign in"}
            </Link>
          </motion.div>

          <motion.div whileHover={{ y: -1 }} whileTap={{ scale: 0.97 }}>
            <Link
              href={user?"/signin":"/signup"}
              onClick={e=>{if(user){e.preventDefault();void logout();}}}
              className="inline-flex h-9 items-center gap-1.5 rounded-lg bg-[#75492F] px-3.5 text-xs font-medium text-[#FFFFFF] transition-colors hover:bg-[#633D28]"
            >
              <span>{user?"Sign out":"Get started"}</span>
              <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          </motion.div>

          <button
            type="button"
            onClick={() => setMobileMenuOpen(!mobileMenuOpen)}
            className="inline-flex h-9 w-9 items-center justify-center rounded-lg border border-[#D8CEC0] bg-[#FFFDFA] text-[#292923] md:hidden cursor-pointer"
            aria-label="Toggle mobile menu"
          >
            {mobileMenuOpen ? <X className="h-4 w-4" /> : <Menu className="h-4 w-4" />}
          </button>
        </div>
      </div>

      {/* Mobile Menu */}
      <AnimatePresence>
        {mobileMenuOpen && (
          <motion.div
            initial={{ height: 0, opacity: 0 }}
            animate={{ height: "auto", opacity: 1 }}
            exit={{ height: 0, opacity: 0 }}
            transition={{ duration: 0.2 }}
            className="overflow-hidden border-t border-[#D8CEC0] bg-[#FFFDFA] md:hidden"
          >
            <div className="grid grid-cols-1 gap-1.5 px-4 py-3">
              {NAV_ITEMS.map((item) => {
                const Icon = item.icon;
                return (
                  <Link
                    key={item.id}
                    href={item.href}
                    onClick={() => setMobileMenuOpen(false)}
                    className="flex items-center gap-2.5 rounded-lg px-3 py-2.5 text-xs font-medium text-[#292923] hover:bg-[#EFE8DC]"
                  >
                    <Icon className="h-4 w-4 text-[#75492F]" />
                    <span>{item.label}</span>
                  </Link>
                );
              })}
              <Link
                href="/signin"
                onClick={e => {setMobileMenuOpen(false);if(user){e.preventDefault();void logout();}}}
                className="mt-1 flex items-center gap-2.5 rounded-lg border border-[#9C8E7E] px-3 py-2.5 text-xs font-medium text-[#75492F]"
              >
                <Activity className="h-4 w-4" />
                <span>{user?"Sign out":"Sign in"}</span>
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
              onClick={() => setSearchOpen(false)}
              className="fixed inset-0 bg-[#292923]/35 backdrop-blur-[2px]"
            />
            <motion.div
              initial={{ opacity: 0, y: -10, scale: 0.98 }}
              animate={{ opacity: 1, y: 0, scale: 1 }}
              exit={{ opacity: 0, y: -8, scale: 0.98 }}
              transition={{ duration: 0.16 }}
              className="relative z-10 w-full max-w-[640px] overflow-hidden rounded-2xl border border-[#D8CEC0] bg-[#FFFDFA] shadow-[0_8px_24px_rgba(41,41,35,0.12)]"
              role="dialog"
              aria-label="Global resource search"
            >
              <div className="flex items-center gap-3 border-b border-[#D8CEC0] px-4 py-3">
                <Search className="h-4 w-4 text-[#70675C]" />
                <input
                  ref={searchInputRef}
                  type="text"
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" && searchItems[0]) {
                      router.push(searchItems[0].href);
                      setSearchOpen(false);
                    }
                  }}
                  placeholder="Search datasets, benchmarks, models, or voice profiles..."
                  className="w-full bg-transparent text-sm text-[#292923] placeholder:text-[#70675C] focus:outline-none"
                />
                <button
                  onClick={() => setSearchOpen(false)}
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
