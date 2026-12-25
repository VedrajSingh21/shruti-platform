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
        "rounded-xl border border-[#D8CEC0] bg-[#FFFDFA]",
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
  variant?: "neutral" | "gold" | "myna" | "pass" | "warn" | "fail" | "info";
  className?: string;
}) {
  const variants: Record<string, string> = {
    neutral: "bg-[#EFE8DC] text-[#625A50] border-[#D8CEC0]",
    gold: "bg-[#FCEDD0] text-[#81521B] border-[#E4B343]/45",
    myna: "bg-[#EFE8DC] text-[#75492F] border-[#9C8E7E]/40",
    pass: "bg-[#E4F1E8] text-[#245C43] border-[#245C43]/25",
    warn: "bg-[#FCEDD0] text-[#81521B] border-[#81521B]/25",
    fail: "bg-[#FBE8E9] text-[#A32E39] border-[#A32E39]/25",
    info: "bg-[#E7F0F6] text-[#315C78] border-[#315C78]/25",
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
  variant?: "primary" | "secondary" | "gold" | "ghost" | "outline" | "danger";
  size?: "sm" | "md" | "lg";
}) {
  const variants: Record<string, string> = {
    primary:
      "bg-[#75492F] text-[#FFFFFF] border border-[#75492F] hover:bg-[#633D28] active:bg-[#50301F] disabled:bg-[#E9E4DC] disabled:text-[#716B64] disabled:border-[#D8CEC0]",
    secondary:
      "bg-[#FFFDFA] text-[#75492F] border border-[#9C8E7E] hover:bg-[#EFE8DC] active:bg-[#EAE1D2] disabled:bg-[#E9E4DC] disabled:text-[#716B64] disabled:border-[#D8CEC0]",
    outline:
      "bg-[#FFFDFA] text-[#75492F] border border-[#9C8E7E] hover:bg-[#EFE8DC] active:bg-[#EAE1D2] disabled:bg-[#E9E4DC] disabled:text-[#716B64] disabled:border-[#D8CEC0]",
    gold:
      "bg-[#E4B343] text-[#292923] border border-[#E4B343] hover:bg-[#D5A12F] active:bg-[#C58F24] disabled:bg-[#E9E4DC] disabled:text-[#716B64] disabled:border-[#D8CEC0]",
    ghost:
      "bg-transparent text-[#292923] border border-transparent hover:bg-[#EFE8DC] active:bg-[#EAE1D2] disabled:text-[#716B64]",
    danger:
      "bg-[#A32E39] text-[#FFFFFF] border border-[#A32E39] hover:bg-[#84232D] active:bg-[#681B23] disabled:bg-[#E9E4DC] disabled:text-[#716B64] disabled:border-[#D8CEC0]",
  };
  const sizes: Record<string, string> = {
    sm: "h-8 px-3 text-[13px]",
    md: "h-10 px-4 text-[14px]",
    lg: "h-12 px-5 text-[15px]",
  };

  return (
    <button
      className={cn(
        "inline-flex items-center justify-center gap-2 rounded-lg font-medium transition-colors cursor-pointer disabled:cursor-not-allowed",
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
    <div className="flex flex-col gap-4 border-b border-[#D8CEC0] pb-6 sm:flex-row sm:items-end sm:justify-between">
      <div className="space-y-1.5">
        {eyebrow && (
          <p className="font-mono-num text-[11px] font-medium uppercase tracking-[0.12em] text-[#75492F]">
            {eyebrow}
          </p>
        )}
        <h1 className="text-2xl font-semibold tracking-tight text-[#292923] sm:text-[30px]">
          {title}
        </h1>
        {description && (
          <p className="max-w-2xl text-[15px] leading-relaxed text-[#625A50]">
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
    myna: "bg-[#75492F]",
    pass: "bg-[#245C43]",
    fail: "bg-[#A32E39]",
  };
  return (
    <div className="rounded-xl border border-[#D8CEC0] bg-[#FFFDFA] px-4 py-3.5">
      <div className="flex items-center gap-1.5">
        {accent && <span className={cn("h-1.5 w-1.5 rounded-full", dotColor[accent])} />}
        <p className="text-[11px] font-medium tracking-wide text-[#70675C]">
          {label}
        </p>
      </div>
      <p className="font-mono-num mt-1.5 text-xl font-semibold tracking-tight text-[#292923]">
        {value}
      </p>
      {subtext && <p className="mt-0.5 text-[12px] text-[#625A50]">{subtext}</p>}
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
    <div className="flex items-start gap-2.5 rounded-xl border border-[#E4B343]/40 bg-[#FCEDD0]/55 px-4 py-3 text-xs text-[#81521B]">
      <span className="mt-1 h-1.5 w-1.5 shrink-0 rounded-full bg-[#E4B343]" />
      <div>
        <span className="font-semibold text-[#292923]">{title} — </span>
        <span>{children}</span>
      </div>
    </div>
  );
}
