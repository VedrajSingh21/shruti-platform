import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export function formatDurationMs(ms: number): string {
  if (!Number.isFinite(ms) || ms < 0) return "0.00s";
  if (ms < 1000) return `${Math.round(ms)}ms`;
  const seconds = ms / 1000;
  if (seconds < 60) return `${seconds.toFixed(2)}s`;
  const mins = Math.floor(seconds / 60);
  const rem = (seconds % 60).toFixed(1).padStart(4, "0");
  return `${mins}m ${rem}s`;
}

export function formatHz(hz: number | null): string {
  return hz===null ? "—" : `${hz.toFixed(1)} Hz`;
}

export function formatDb(db: number | null): string {
  return db===null ? "—" : `${db.toFixed(1)} dB`;
}
