"use client";

import React, { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { motion } from "framer-motion";
import { ArrowRight, Eye, EyeOff } from "lucide-react";
import { MynaLogo } from "@/components/myna-logo";
import { api } from "@/lib/api";
import { Button } from "@/components/ui/primitives";

export default function SignInPage() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [otpRequired, setOtpRequired] = useState(false);
  const [resetStage, setResetStage] = useState<"request" | "verify" | null>(null);
  const [confirmPassword, setConfirmPassword] = useState("");
  const [notice, setNotice] = useState<string | null>(null);
  const [code, setCode] = useState("");
  const [loading, setLoading] = useState(false);
  const [newsroomName, setNewsroomName] = useState("");
  const [previewRole, setPreviewRole] = useState("");
  const [guestCode, setGuestCode] = useState("");
  const [guestConsent, setGuestConsent] = useState(false);
  const [sessionError, setSessionError] = useState(false);
  const [sessionAttempt, retrySession] = useState(0);
  const [methods, setMethods] = useState<{emailConfigured:boolean;googleConfigured:boolean;githubConfigured:boolean;emailVerificationRequired:boolean;hostedGuestConfigured?:boolean;hostedPublicPreview?:boolean;user?:{id:string}|null} | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault(); setLoading(true); setError(null); setNotice(null);
    try {
      if (resetStage === "request") {
        await api("/auth/password-reset/start", {email});
        setResetStage("verify"); setCode(""); setPassword(""); setConfirmPassword("");
      } else if (resetStage === "verify") {
        if (password !== confirmPassword) throw Error("The new passwords do not match.");
        await api("/auth/password-reset/complete", {code,password});
        setResetStage(null); setOtpRequired(false); setCode(""); setPassword(""); setConfirmPassword("");
        setNotice("Password reset. Previous sessions were revoked. Sign in again.");
      } else if (otpRequired) { await api("/auth/otp/verify", {code}); router.push("/dashboard"); }
      else {
        const result = await api<{otpRequired?:boolean}>("/auth/login",{email,password});
        if (result.otpRequired) { setOtpRequired(true); setPassword(""); }
        else router.push("/dashboard");
      }
    }
    catch(e){setError(e instanceof Error?e.message:"Sign-in failed.");}
    finally{setLoading(false);}
  };
  const cancelChallenge = async () => {
    setLoading(true); setError(null); setNotice(null);
    try {
      await api("/auth/otp/cancel", {});
      setOtpRequired(false); setResetStage(null); setCode(""); setPassword(""); setConfirmPassword("");
    } catch (e) { setError(e instanceof Error ? e.message : "Unable to cancel the code."); }
    finally { setLoading(false); }
  };
  const openProvider = (provider: "github" | "google") => window.location.assign(new URL("/api/v1/auth/" + provider, window.location.origin).href);
  React.useEffect(() => {
    const controller = new AbortController();
    const auth = new URLSearchParams(window.location.search).get("auth");
    api<{emailConfigured:boolean;googleConfigured:boolean;githubConfigured:boolean;emailVerificationRequired:boolean;hostedGuestConfigured?:boolean;hostedPublicPreview?:boolean;user?:{id:string}|null;otpPending?:string}>("/auth/session", undefined, controller.signal)
      .then(s => {
        setMethods(s);
        if (s.otpPending === "password_reset" && s.emailVerificationRequired) setResetStage("verify");
        else if (s.otpPending && s.otpPending !== "register" && s.otpPending !== "password_reset") setOtpRequired(true);
        else if (auth) setError(auth.includes("unconfigured") ? "This sign-in provider is not configured." : "Sign-in was canceled or failed. Please try again.");
      })
      .catch(() => { if (!controller.signal.aborted) setSessionError(true); });
    return () => controller.abort();
  }, [sessionAttempt]);

  return (
    <div className="flex min-h-screen flex-col justify-between bg-[#F5F0E7] px-4 py-8 text-[#292923] sm:px-8">
      <div className="mx-auto flex w-full max-w-5xl items-center justify-between">
        <Link href="/" className="flex items-center gap-2.5">
          <MynaLogo size={30} />
          <span className="text-sm font-semibold tracking-tight">Shruti</span>
          <span className="text-xs text-[#986443]">श्रुति</span>
        </Link>
        {methods && !methods.hostedPublicPreview && methods.emailConfigured && <Link
          href="/signup"
          className="text-xs font-medium text-[#5C594F] hover:text-[#292923]"
        >
          Need an account? <span className="text-[#986443]">Sign up →</span>
        </Link>}
      </div>

      <motion.div
        initial={{ opacity: 0, y: 12 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.3 }}
        className="mx-auto my-10 w-full max-w-md rounded-2xl border border-[#292923]/12 bg-[#FAF7F2] p-6 sm:p-8 shadow-[0_12px_32px_rgba(41,41,35,0.05)]"
      >
        <div className="space-y-1.5">
          <p className="font-mono-num text-[10px] font-semibold uppercase tracking-[0.14em] text-[#986443]">
            {!methods ? "Workspace access" : methods.hostedPublicPreview ? "Newsroom workspace" : "Developer Access"}
          </p>
          <h1 className="text-2xl font-semibold tracking-tight text-[#292923]">
            {methods?.hostedPublicPreview ? "Explore Shruti" : resetStage ? "Reset your password" : "Sign in to Shruti"}
          </h1>
          <p className="text-xs text-[#5C594F]">
            {methods?.hostedPublicPreview ? "Open your newsroom workspace. No password or access code needed." : "Access your voice datasets, acoustic profiles, and evaluation workspace."}
          </p>
        </div>

        {notice && <p role="status" className="mt-4 rounded-lg border border-[#D8CEC0] bg-white p-3 text-sm text-[#476148]">{notice}</p>}
        {!methods ? (
          <div className="mt-6 space-y-3 rounded-lg border border-[#D8CEC0] bg-white p-4">
            {sessionError ? <>
              <p role="alert" className="text-sm text-[#A32E39]">Workspace access is temporarily unavailable. Your information has not been submitted.</p>
              <Button type="button" variant="outline" className="w-full" onClick={()=>{setSessionError(false);retrySession(n=>n+1);}}>Try again</Button>
            </> : <p role="status" className="text-sm text-[#625A50]">Checking available workspace access…</p>}
          </div>
        ) : methods.hostedPublicPreview ? (
          <div className="mt-6 space-y-4">
            <div className="rounded-lg border border-[#D8CEC0] bg-white p-3 text-xs text-[#5C594F]">
              Private workspace for 24 hours in this browser. Save and download audio, scripts and reports before the session expires. Clearing browser cookies or signing out can make the workspace inaccessible; email cannot restore it. Email is collected for onboarding, not verified. Use authorized, non-sensitive materials.
            </div>
            {methods.user ? <div className="space-y-3">
              <Link href="/dashboard" className="block rounded-lg bg-[#75492F] p-3 text-center text-sm font-medium text-white">Continue to your workspace</Link>
              <button type="button" className="block w-full text-center text-xs text-[#75492F] underline" disabled={loading} onClick={async()=>{
                if(!window.confirm("Delete only the onboarding email, newsroom and role recorded for this session? Your workspace is not deleted.")) return;
                setLoading(true); setError(null); setNotice(null);
                try {const response=await fetch("/api/v1/auth/preview/onboarding",{method:"DELETE",cache:"no-store",credentials:"same-origin",headers:{"X-Shruti-Request":"1"}}); if(!response.ok)throw Error("Unable to remove onboarding details.");setNotice("Your submitted onboarding details were removed. Your workspace remains available.");}
                catch(e){setError(e instanceof Error ? e.message : "Unable to remove details.");}
                finally{setLoading(false);}
              }}>Remove my submitted onboarding details</button>
              {error && <p role="alert" className="text-sm text-[#A32E39]">{error}</p>}
            </div> : (
              <form className="space-y-4" onSubmit={async e=>{
                e.preventDefault(); setLoading(true); setError(null);
                try { await api("/auth/preview",{email,newsroom_name:newsroomName,role:previewRole,consent:guestConsent}); setEmail(""); router.push("/dashboard"); }
                catch(e){setError(e instanceof Error ? e.message : "Unable to open preview.");}
                finally{setLoading(false);}
              }}>
                <label htmlFor="preview-email" className="block text-sm font-medium">Email address (required)</label>
                <input id="preview-email" type="email" required autoComplete="email" maxLength={254} value={email} onChange={e=>setEmail(e.target.value)} placeholder="you@newsroom.com" className="w-full rounded-lg border border-[#D8CEC0] bg-white px-3 py-2 text-sm"/>
                <p className="text-xs text-[#5C594F]">Private onboarding only — not used to sign in, contact you, or recover your workspace.</p>
                <label htmlFor="preview-newsroom" className="block text-sm font-medium">Newsroom / organization name (required)</label>
                <input id="preview-newsroom" required minLength={2} maxLength={80} value={newsroomName} onChange={e=>setNewsroomName(e.target.value)} placeholder="Your newsroom or organization" className="w-full rounded-lg border border-[#D8CEC0] bg-white px-3 py-2 text-sm"/>
                <p className="text-xs text-[#5C594F]">Do not enter confidential organization details.</p>
                <label htmlFor="preview-role" className="block text-sm font-medium">Your role (required)</label>
                <select id="preview-role" required value={previewRole} onChange={e=>setPreviewRole(e.target.value)} className="w-full rounded-lg border border-[#D8CEC0] bg-white px-3 py-2 text-sm">
                  <option value="">Select a role</option><option value="editor">Editor</option><option value="reporter">Reporter</option><option value="producer">Producer</option><option value="reviewer">Reviewer</option><option value="researcher">Researcher</option><option value="other">Other</option>
                </select>
                <label className="flex gap-2 text-xs"><input type="checkbox" required checked={guestConsent} onChange={e=>setGuestConsent(e.target.checked)}/> I consent to private storage of my email, newsroom name and role for preview operation. This metadata is removed after 30 days by active-service cleanup or upon my request during the session. I understand email is unverified, no messages are sent, and I will use only permitted non-sensitive materials.</label>
                {error && <p role="alert" className="rounded-lg bg-[#FAE9E6] p-3 text-xs text-[#A32E39]">{error}</p>}
                <Button type="submit" className="w-full" disabled={loading || !guestConsent || !email.trim() || newsroomName.trim().length < 2 || !previewRole}>{loading ? "Opening your workspace..." : "Open workspace"}</Button>
              </form>
            )}
            <Link href="/" className="block text-center text-xs text-[#75492F] underline">Back to Shruti</Link>
          </div>
        ) : resetStage ? (
          <form onSubmit={handleSubmit} className="mt-6 space-y-4">
            {resetStage === "request" ? <>
              <p className="text-sm">Recovery is available for verified Shruti email accounts. Google and GitHub accounts recover directly through their providers.</p>
              <label htmlFor="reset-email" className="block text-sm font-medium">Account email</label>
              <input id="reset-email" type="email" autoComplete="email" required value={email} onChange={e=>setEmail(e.target.value)} className="w-full rounded-lg border border-[#292923]/15 bg-white px-3 py-2 text-sm focus:border-[#986443] focus:outline-none" />
              <Button type="submit" className="w-full" disabled={loading || !methods?.emailVerificationRequired}>{loading ? "Requesting..." : "Request reset code"}</Button>
            </> : <>
              <p className="text-sm">If an eligible verified account exists and delivery succeeded, a six-digit password reset code was sent. It expires after 10 minutes. Return to this browser to enter it.</p>
              <label htmlFor="reset-code" className="block text-sm font-medium">Password reset code</label>
              <input id="reset-code" inputMode="numeric" autoComplete="one-time-code" pattern="[0-9]{6}" maxLength={6} required value={code} onChange={e=>setCode(e.target.value)} className="w-full rounded-lg border border-[#292923]/15 bg-white px-3 py-3 text-lg tracking-widest focus:border-[#986443] focus:outline-none" />
              <label htmlFor="new-password" className="block text-sm font-medium">New password (at least 6 characters)</label>
              <input id="new-password" type="password" autoComplete="new-password" required minLength={6} value={password} onChange={e=>setPassword(e.target.value)} className="w-full rounded-lg border border-[#292923]/15 bg-white px-3 py-2 text-sm focus:border-[#986443] focus:outline-none" />
              <label htmlFor="confirm-new-password" className="block text-sm font-medium">Confirm new password</label>
              <input id="confirm-new-password" type="password" autoComplete="new-password" required minLength={6} value={confirmPassword} onChange={e=>setConfirmPassword(e.target.value)} className="w-full rounded-lg border border-[#292923]/15 bg-white px-3 py-2 text-sm focus:border-[#986443] focus:outline-none" />
              <Button type="submit" className="w-full" disabled={loading || !methods?.emailVerificationRequired}>{loading ? "Resetting..." : "Reset password"}</Button>
              <button type="button" disabled={loading} className="block text-sm underline text-[#75492F]" onClick={async()=>{setLoading(true);setError(null);try{await api("/auth/otp/cancel",{});setResetStage("request");setCode("");setPassword("");setConfirmPassword("");}catch(e){setError(e instanceof Error?e.message:"Unable to restart password reset.");}finally{setLoading(false);}}}>Request a new code</button>
            </>}
            {error && <p role="alert" className="text-sm text-[#A32E39]">{error}</p>}
            <button type="button" disabled={loading} className="text-sm underline text-[#75492F]" onClick={cancelChallenge}>Back to sign in</button>
          </form>
        ) : otpRequired ? (
          <form onSubmit={handleSubmit} className="mt-6 space-y-4">
            <p className="text-sm">Enter the six-digit code sent to your verified email. It expires in 10 minutes.</p>
            <label htmlFor="signin-otp" className="block text-sm font-medium">Verification code</label>
            <input id="signin-otp" inputMode="numeric" autoComplete="one-time-code" pattern="[0-9]{6}" maxLength={6} required value={code} onChange={e=>setCode(e.target.value)} className="w-full rounded-lg border border-[#292923]/15 bg-white px-3 py-3 text-lg tracking-widest focus:border-[#986443] focus:outline-none" />
            {error && <p role="alert" className="text-sm text-[#A32E39]">{error}</p>}
            <Button type="submit" variant="primary" className="w-full" disabled={loading}>{loading ? "Verifying..." : "Verify and sign in"}</Button>
            <button type="button" className="text-sm underline text-[#75492F]" disabled={loading} onClick={cancelChallenge}>Start again / request a new code</button>
          </form>
        ) : <div className="mt-6 space-y-4">
          {methods?.hostedGuestConfigured && <form className="space-y-3 rounded-lg border border-[#D8CEC0] bg-white p-4" onSubmit={async e => {
            e.preventDefault(); setLoading(true); setError(null);
            try {await api("/auth/guest", {code:guestCode, consent:guestConsent}); setGuestCode(""); router.push("/dashboard");}
            catch(e){setError(e instanceof Error ? e.message : "Unable to open judging workspace.");}
            finally{setLoading(false);}
          }}>
            <h2 className="font-semibold">Hackathon judging workspace</h2>
            <p className="text-xs text-[#5C594F]">Use the judging access code to create an isolated guest workspace. Use only fictional or authorized materials. Live paid providers are disabled.</p>
            <label htmlFor="guest-code" className="block text-sm font-medium">Judging access code</label>
            <input id="guest-code" type="password" required maxLength={128} value={guestCode} onChange={e=>setGuestCode(e.target.value)} className="w-full rounded border border-[#D8CEC0] p-2 text-sm" />
            <label className="flex gap-2 text-xs"><input type="checkbox" required checked={guestConsent} onChange={e=>setGuestConsent(e.target.checked)}/> I will only use permitted material and understand this is a temporary judging workspace.</label>
            <Button type="submit" className="w-full" disabled={loading || !guestConsent || !guestCode}>Launch judging workspace</Button>
          </form>}
          <Button
            type="button"
            variant="outline"
            className="w-full"
            onClick={() => openProvider("github")}
            disabled={loading || !methods?.githubConfigured}
          >
            <svg viewBox="0 0 24 24" className="h-4 w-4 fill-current" aria-hidden="true">
              <path d="M12 .5C5.65.5.5 5.65.5 12c0 5.08 3.29 9.39 7.86 10.91.58.11.79-.25.79-.56 0-.28-.01-1.02-.02-2-3.2.69-3.87-1.54-3.87-1.54-.52-1.33-1.28-1.69-1.28-1.69-1.05-.72.08-.7.08-.7 1.16.08 1.77 1.19 1.77 1.19 1.03 1.77 2.71 1.26 3.37.96.1-.75.4-1.26.73-1.55-2.55-.29-5.23-1.28-5.23-5.68 0-1.25.45-2.28 1.19-3.08-.12-.29-.52-1.46.11-3.05 0 0 .97-.31 3.17 1.18a11.02 11.02 0 0 1 5.78 0c2.2-1.49 3.17-1.18 3.17-1.18.63 1.59.23 2.76.11 3.05.74.8 1.19 1.83 1.19 3.08 0 4.41-2.69 5.39-5.25 5.67.41.36.78 1.07.78 2.15 0 1.55-.01 2.8-.01 3.18 0 .31.21.68.8.56A11.51 11.51 0 0 0 23.5 12C23.5 5.65 18.35.5 12 .5Z" />
            </svg>
            Continue with GitHub
          </Button>

          <Button type="button" variant="outline" className="w-full"
            onClick={() => openProvider("google")} disabled={loading || !methods?.googleConfigured}>
            <span className="font-bold text-[#4285F4]" aria-hidden="true">G</span>
            Continue with Google
          </Button>
          {methods && (!methods.googleConfigured || !methods.githubConfigured) && (
            <p className="text-xs text-[#625A50]">Unavailable providers require server configuration.</p>
          )}
          <div className="relative flex items-center py-1">
            <div className="flex-grow border-t border-[#292923]/10" />
            <span className="mx-3 font-mono-num text-[10px] uppercase tracking-wider text-[#858073]">
              or email
            </span>
            <div className="flex-grow border-t border-[#292923]/10" />
          </div>

          {methods && !methods.emailConfigured && <p className="text-xs text-[#625A50]">Email sign-in is not configured.</p>}
          <form onSubmit={handleSubmit} className="space-y-3.5">
            <div>
              <label
                htmlFor="signin-email"
                className="mb-1 block text-xs font-medium text-[#292923]"
              >
                Work or Developer Email
              </label>
              <input
                id="signin-email"
                type="email"
                autoComplete="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="you@company.com"
                className="w-full rounded-lg border border-[#292923]/15 bg-[#FFFFFF] px-3 py-2 text-sm text-[#292923] placeholder:text-[#858073]/70 focus:border-[#986443] focus:outline-none"
              />
            </div>

            <div>
              <label
                htmlFor="signin-password"
                className="mb-1 block text-xs font-medium text-[#292923]"
              >
                Password
              </label>
              <div className="relative">
                <input
                  id="signin-password"
                  type={showPassword ? "text" : "password"}
                  autoComplete="current-password"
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

            {methods?.emailVerificationRequired && <button type="button" className="text-sm text-[#75492F] underline" disabled={loading} onClick={()=>{setResetStage("request");setPassword("");setCode("");setError(null);setNotice(null);}}>Forgot password?</button>}

            {error && (
              <p role="alert" className="rounded-lg bg-[#FAE9E6] px-3 py-2 text-xs text-[#B84A39]">
                {error}
              </p>
            )}

            <Button
              type="submit"
              variant="primary"
              className="w-full"
              disabled={loading || !methods?.emailConfigured}
            >
              {loading ? "Signing in..." : "Sign in"}
              <ArrowRight className="h-3.5 w-3.5" />
            </Button>
          </form>
        </div>}

        <p className="mt-5 text-center text-[11px] text-[#858073]">
          {!methods ? "No credentials are needed while checking access." : methods.hostedPublicPreview ? "Preview workspaces are isolated. Download your outputs before the session expires." : "Use an available sign-in method. Your workspace stays private."}
        </p>
      </motion.div>

      <p className="mx-auto text-center text-[11px] text-[#858073]">
        Shruti (श्रुति) — Voice AI Engineering Infrastructure
      </p>
    </div>
  );
}
