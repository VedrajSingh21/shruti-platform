"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import { api } from "@/lib/api";

type Account = { id: string; name: string; email: string | null; github_id: string | null };
export function AccountControl(){
  const [sessionKind,setSessionKind]=useState<"temporary_guest"|"local"|"verified_account"|null>(null);
  const [account,setAccount]=useState<Account|null>(null),[busy,setBusy]=useState(false),[error,setError]=useState("");
  useEffect(()=>{const c=new AbortController();api<{user:Account|null;sessionKind?:"temporary_guest"|"local"|"verified_account"|null}>("/auth/session",undefined,c.signal).then(r=>{setAccount(r.user);setSessionKind(r.sessionKind??null);}).catch(()=>{});return()=>c.abort();},[]);
  const style="inline-flex h-8 items-center rounded-lg border border-[#9C8E7E] bg-[#FFFDFA] px-2.5 text-xs font-medium text-[#75492F] hover:bg-[#EFE8DC]";
  if(!account)return <Link href="/signin" className={style}>Account</Link>;
  async function signOut(){if(sessionKind==="temporary_guest"&&!window.confirm("Signing out ends access to this temporary workspace. Download your work first. Continue?"))return;setBusy(true);setError("");try{await api("/auth/logout",{});window.location.assign(new URL("/signin",window.location.origin).href);}catch(e){setError(e instanceof Error?e.message:"Could not sign out.");setBusy(false);}}
  return <details className="relative"><summary className={`${style} cursor-pointer list-none`}>Account</summary><div className="absolute right-0 top-10 z-50 w-56 space-y-2 rounded-lg border border-[#D8CEC0] bg-[#FFFDFA] p-3 shadow-md"><p className="text-sm font-semibold break-words">{account.name}</p><p className="text-xs text-[#625A50] break-all">{sessionKind==="temporary_guest"?"Temporary workspace · email not verified":sessionKind==="local"?account.email||"Local account":sessionKind==="verified_account"?account.email||"Verified provider account":account.email||"Workspace session"}</p><button type="button" disabled={busy} onClick={signOut} className="w-full rounded-lg border border-[#C8BCAB] px-3 py-2 text-left text-sm text-[#75492F] hover:bg-[#EFE8DC] disabled:opacity-50">{busy?"Signing out…":"Sign out"}</button>{error&&<p role="alert" className="text-xs text-[#A32E39]">{error}</p>}</div></details>;
}
