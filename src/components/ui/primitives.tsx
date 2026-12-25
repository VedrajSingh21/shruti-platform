import React from "react";
import { cn } from "@/lib/utils";

export function Card({
  children,
  className,
}: {
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <div
      className={cn(
        "rounded-xl border border-[#292923]/10 bg-[#FAF7F2]/90",
        className
      )}
    >
      {children}
    </div>
  );
}

export function Badge({
  children,
  variant = "neutral",
  className,
}: {
  children: React.ReactNode;
  variant?: "neutral" | "gold" | "myna" | "pass" | "warn" | "fail";
  className?: string;
}) {
  const variants: Record<string, string> = {
    neutral: "bg-[#292923]/[0.05] text-[#5C594F] border-transparent",
    gold: "bg-[#E4B343]/20 text-[#6E4D08] border-[#E4B343]/30",
    myna: "bg-[#986443]/10 text-[#7F5134] border-[#986443]/20",
    pass: "bg-[#2D6A4F]/10 text-[#2D6A4F] border-[#2D6A4F]/20",
    warn: "bg-[#B4690E]/10 text-[#B4690E] border-[#B4690E]/20",
    fail: "bg-[#B84A39]/10 text-[#B84A39] border-[#B84A39]/20",
  };
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-[11px] font-medium tracking-tight",
        variants[variant],
        className
      )}
    >
      {children}
    </span>
  );
}

export function Button({
  children,
  variant = "primary",
  size = "md",
  className,
  ...props
}: React.ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: "primary" | "secondary" | "ghost" | "outline";
  size?: "sm" | "md";
}) {
  const variants: Record<string, string> = {
    primary:
      "bg-[#292923] text-[#F5F0E7] hover:bg-[#3A3A32] disabled:opacity-45",
    secondary:
      "bg-[#986443] text-[#FAF7F2] hover:bg-[#7F5134] disabled:opacity-45",
    outline:
      "border border-[#292923]/15 bg-[#FFFFFF]/70 text-[#292923] hover:bg-[#FFFFFF] hover:border-[#292923]/30 disabled:opacity-45",
    ghost:
      "text-[#5C594F] hover:bg-[#292923]/[0.05] hover:text-[#292923] disabled:opacity-45",
  };
  const sizes: Record<string, string> = {
    sm: "h-8 px-3 text-xs",
    md: "h-9 px-4 text-sm",
  };

  return (
    <button
      className={cn(
        "inline-flex items-center justify-center gap-2 rounded-lg font-medium transition-all cursor-pointer disabled:cursor-not-allowed",
        variants[variant],
        sizes[size],
        className
      )}
      {...props}
    >
      {children}
    </button>
  );
}

export function SectionHeader({
  eyebrow,
  title,
  description,
  actions,
}: {
  eyebrow?: string;
  title: string;
  description?: string;
  actions?: React.ReactNode;
}) {
  return (
    <div className="flex flex-col gap-4 border-b border-[#292923]/10 pb-6 sm:flex-row sm:items-end sm:justify-between">
      <div className="space-y-1.5">
        {eyebrow && (
          <p className="font-mono-num text-[11px] font-medium uppercase tracking-[0.12em] text-[#986443]">
            {eyebrow}
          </p>
        )}
        <h1 className="text-2xl font-semibold tracking-tight text-[#292923] sm:text-[26px]">
          {title}
        </h1>
        {description && (
          <p className="max-w-2xl text-sm leading-relaxed text-[#5C594F]">
            {description}
          </p>
        )}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}

export function MetricTile({
  label,
  value,
  subtext,
  accent,
}: {
  label: string;
  value: string;
  subtext?: string;
  accent?: "gold" | "myna" | "pass" | "fail";
}) {
  const dotColor: Record<string, string> = {
    gold: "bg-[#E4B343]",
    myna: "bg-[#986443]",
    pass: "bg-[#2D6A4F]",
    fail: "bg-[#B84A39]",
  };
  return (
    <div className="rounded-xl border border-[#292923]/10 bg-[#FFFFFF]/75 px-4 py-3.5">
      <div className="flex items-center gap-1.5">
        {accent && <span className={cn("h-1.5 w-1.5 rounded-full", dotColor[accent])} />}
        <p className="text-[11px] font-medium tracking-wide text-[#858073]">
          {label}
        </p>
      </div>
      <p className="font-mono-num mt-1.5 text-xl font-semibold tracking-tight text-[#292923]">
        {value}
      </p>
      {subtext && <p className="mt-0.5 text-[11px] text-[#5C594F]">{subtext}</p>}
    </div>
  );
}

export function StatusNotice({
  title,
  children,
}: {
  title: string;
  children: React.ReactNode;
}) {
  return (
    <div className="flex items-start gap-2.5 rounded-xl border border-[#E4B343]/35 bg-[#F8ECD0]/40 px-4 py-3 text-xs text-[#5C491D]">
      <span className="mt-1 h-1.5 w-1.5 shrink-0 rounded-full bg-[#E4B343]" />
      <div>
        <span className="font-semibold text-[#292923]">{title} — </span>
        <span>{children}</span>
      </div>
    </div>
  );
}
