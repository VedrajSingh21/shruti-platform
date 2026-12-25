"use client";

import React, { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { motion } from "framer-motion";
import { ArrowRight, Eye, EyeOff } from "lucide-react";
import { MynaLogo } from "@/components/myna-logo";
import { Button } from "@/components/ui/primitives";

export default function SignUpPage() {
  const router = useRouter();
  const [name, setName] = useState("");
  const [org, setOrg] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [accepted, setAccepted] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    if (name.trim().length < 2) {
      setError("Please enter your full name.");
      return;
    }
    if (!email.trim() || !email.includes("@")) {
      setError("Please enter a valid email address.");
      return;
    }
    if (password.length < 8) {
      setError("Password must be at least 8 characters.");
      return;
    }
    if (!accepted) {
      setError("Please accept the developer workspace & data privacy terms.");
      return;
    }

    setLoading(true);
    try {
      localStorage.setItem(
        "shruti_user",
        JSON.stringify({
          name: name.trim(),
          org: org.trim() || "Independent Developer",
          email: email.trim(),
          createdAt: new Date().toISOString(),
        })
      );
    } catch {
      // ignore storage errors
    }
    setTimeout(() => {
      router.push("/dashboard");
    }, 350);
  };

  return (
    <div className="flex min-h-screen flex-col justify-between bg-[#F5F0E7] px-4 py-8 text-[#292923] sm:px-8">
      <div className="mx-auto flex w-full max-w-5xl items-center justify-between">
        <Link href="/" className="flex items-center gap-2.5">
          <MynaLogo size={30} />
          <span className="text-sm font-semibold tracking-tight">Shruti</span>
          <span className="text-xs text-[#986443]">श्रुति</span>
        </Link>
        <Link
          href="/signin"
          className="text-xs font-medium text-[#5C594F] hover:text-[#292923]"
        >
          Already registered? <span className="text-[#986443]">Sign in →</span>
        </Link>
      </div>

      <motion.div
        initial={{ opacity: 0, y: 12 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.3 }}
        className="mx-auto my-8 w-full max-w-md rounded-2xl border border-[#292923]/12 bg-[#FAF7F2] p-6 sm:p-8 shadow-[0_12px_32px_rgba(41,41,35,0.05)]"
      >
        <div className="space-y-1.5">
          <p className="font-mono-num text-[10px] font-semibold uppercase tracking-[0.14em] text-[#986443]">
            Create Developer Account
          </p>
          <h1 className="text-2xl font-semibold tracking-tight text-[#292923]">
            Start building with Shruti
          </h1>
          <p className="text-xs text-[#5C594F]">
            Built for AI engineers, voice developers, and speech researchers.
          </p>
        </div>

        <div className="mt-6 space-y-4">
          <Button
            type="button"
            variant="outline"
            className="w-full"
            onClick={() => {
              localStorage.setItem(
                "shruti_user",
                JSON.stringify({
                  name: "GitHub Developer",
                  email: "github-dev@shruti.local",
                })
              );
              router.push("/dashboard");
            }}
          >
            <svg viewBox="0 0 24 24" className="h-4 w-4 fill-current" aria-hidden="true">
              <path d="M12 .5C5.65.5.5 5.65.5 12c0 5.08 3.29 9.39 7.86 10.91.58.11.79-.25.79-.56 0-.28-.01-1.02-.02-2-3.2.69-3.87-1.54-3.87-1.54-.52-1.33-1.28-1.69-1.28-1.69-1.05-.72.08-.7.08-.7 1.16.08 1.77 1.19 1.77 1.19 1.03 1.77 2.71 1.26 3.37.96.1-.75.4-1.26.73-1.55-2.55-.29-5.23-1.28-5.23-5.68 0-1.25.45-2.28 1.19-3.08-.12-.29-.52-1.46.11-3.05 0 0 .97-.31 3.17 1.18a11.02 11.02 0 0 1 5.78 0c2.2-1.49 3.17-1.18 3.17-1.18.63 1.59.23 2.76.11 3.05.74.8 1.19 1.83 1.19 3.08 0 4.41-2.69 5.39-5.25 5.67.41.36.78 1.07.78 2.15 0 1.55-.01 2.8-.01 3.18 0 .31.21.68.8.56A11.51 11.51 0 0 0 23.5 12C23.5 5.65 18.35.5 12 .5Z" />
            </svg>
            Sign up with GitHub
          </Button>

          <div className="relative flex items-center py-1">
            <div className="flex-grow border-t border-[#292923]/10" />
            <span className="mx-3 font-mono-num text-[10px] uppercase tracking-wider text-[#858073]">
              or create with email
            </span>
            <div className="flex-grow border-t border-[#292923]/10" />
          </div>

          <form onSubmit={handleSubmit} className="space-y-3">
            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <label
                  htmlFor="signup-name"
                  className="mb-1 block text-xs font-medium text-[#292923]"
                >
                  Full Name
                </label>
                <input
                  id="signup-name"
                  type="text"
                  required
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="Aarav Sharma"
                  className="w-full rounded-lg border border-[#292923]/15 bg-[#FFFFFF] px-3 py-2 text-sm text-[#292923] placeholder:text-[#858073]/70 focus:border-[#986443] focus:outline-none"
                />
              </div>
              <div>
                <label
                  htmlFor="signup-org"
                  className="mb-1 block text-xs font-medium text-[#292923]"
                >
                  Team / Org (Optional)
                </label>
                <input
                  id="signup-org"
                  type="text"
                  value={org}
                  onChange={(e) => setOrg(e.target.value)}
                  placeholder="Voice Lab"
                  className="w-full rounded-lg border border-[#292923]/15 bg-[#FFFFFF] px-3 py-2 text-sm text-[#292923] placeholder:text-[#858073]/70 focus:border-[#986443] focus:outline-none"
                />
              </div>
            </div>

            <div>
              <label
                htmlFor="signup-email"
                className="mb-1 block text-xs font-medium text-[#292923]"
              >
                Email Address
              </label>
              <input
                id="signup-email"
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="you@company.com"
                className="w-full rounded-lg border border-[#292923]/15 bg-[#FFFFFF] px-3 py-2 text-sm text-[#292923] placeholder:text-[#858073]/70 focus:border-[#986443] focus:outline-none"
              />
            </div>

            <div>
              <label
                htmlFor="signup-password"
                className="mb-1 block text-xs font-medium text-[#292923]"
              >
                Password (min. 8 characters)
              </label>
              <div className="relative">
                <input
                  id="signup-password"
                  type={showPassword ? "text" : "password"}
                  required
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="••••••••"
                  className="w-full rounded-lg border border-[#292923]/15 bg-[#FFFFFF] px-3 py-2 pr-10 text-sm text-[#292923] placeholder:text-[#858073]/70 focus:border-[#986443] focus:outline-none"
                />
                <button
                  type="button"
                  onClick={() => setShowPassword(!showPassword)}
                  className="absolute right-2.5 top-1/2 -translate-y-1/2 text-[#858073] hover:text-[#292923] cursor-pointer"
                  aria-label={showPassword ? "Hide password" : "Show password"}
                >
                  {showPassword ? (
                    <EyeOff className="h-4 w-4" />
                  ) : (
                    <Eye className="h-4 w-4" />
                  )}
                </button>
              </div>
            </div>

            <label className="flex items-start gap-2 pt-1 text-[11px] text-[#5C594F] cursor-pointer">
              <input
                type="checkbox"
                checked={accepted}
                onChange={(e) => setAccepted(e.target.checked)}
                className="mt-0.5 accent-[#986443]"
              />
              <span>
                I confirm uploaded audio is private by default and I hold rights
                or consent for any voice recordings I analyze.
              </span>
            </label>

            {error && (
              <p className="rounded-lg bg-[#FAE9E6] px-3 py-2 text-xs text-[#B84A39]">
                {error}
              </p>
            )}

            <Button
              type="submit"
              variant="primary"
              className="w-full"
              disabled={loading}
            >
              {loading ? "Creating workspace..." : "Create account"}
              <ArrowRight className="h-3.5 w-3.5" />
            </Button>
          </form>
        </div>
      </motion.div>

      <p className="mx-auto text-center text-[11px] text-[#858073]">
        Shruti (श्रुति) — Listen deeper. Build better.
      </p>
    </div>
  );
}
