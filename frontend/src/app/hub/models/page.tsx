"use client";

import {useEffect,useState} from "react";
import {api} from "@/lib/api";
import Link from "next/link";
import { AppShell } from "@/components/app-shell";
import { Badge, Card, SectionHeader } from "@/components/ui/primitives";
import { useCatalog } from "@/lib/api";

export default function ModelsPage() {
  const {data,error}=useCatalog();
  const MODEL_REGISTRY=data.models;
  const [registry,setRegistry]=useState<{live_enabled_for_account:boolean;historical_access_observed:boolean;operations:Record<string,{models:Record<string,{languages?:string[];validated_successes:number}>}>;scope:string}|null>(null);
  const [registryError,setRegistryError]=useState("");
  useEffect(()=>{const c=new AbortController();api<NonNullable<typeof registry>>("/capabilities",undefined,c.signal).then(setRegistry).catch(e=>{if(!c.signal.aborted)setRegistryError(e.message);});return()=>c.abort();},[]);
  return (
    <AppShell>
      <div className="space-y-6">
        {error&&<p role="status" className="text-xs text-[#986443]">{error}</p>}
        <SectionHeader
          eyebrow="Pillar 02 • Shruti Hub"
          title="Model Registry"
          description="Documented adapters and local acoustic utilities; neither registry metadata nor configuration proves current provider access."
        />

        <Card className="p-5 space-y-2"><h2 className="font-semibold">Actual server capabilities</h2>{registryError&&<p role="status" className="text-xs">{registryError} <Link href="/signin" className="underline">Sign in for workspace capabilities.</Link></p>}{!registry&&!registryError&&<p className="text-xs">Loading server configuration…</p>}{registry&&<><p className="text-sm">{registry.live_enabled_for_account?"Live gate enabled for this account (access and budget not independently verified).":"Live provider calls disabled for this account."}</p><p className="text-xs">{registry.scope}</p>{Object.entries(registry.operations).map(([op,entry])=><div key={op} className="border-t py-2 text-xs"><strong>{op.replaceAll("_"," ")}</strong>{Object.entries(entry.models).map(([id,m])=><p key={id}>{id==="configured-preview"?"Configured private preview":id} · {m.validated_successes} saved completed provider jobs{m.languages?.length?" · "+m.languages.join(", "):""}</p>)}{!Object.keys(entry.models).length&&<p>No configured supported model.</p>}</div>)}</>}</Card>
        <div className="grid gap-5 md:grid-cols-2">
          {MODEL_REGISTRY.map((m) => (
            <Card key={m.id} className="p-5 space-y-3">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <h2 className="text-base font-semibold text-[#292923]">{m.name}</h2>
                  <p className="font-mono-num text-xs text-[#7D796D]">
                    {m.provider} • {m.version} • {m.category}
                  </p>
                </div>
                <Badge
                  variant={
                    m.status === "Primary Integration"
                      ? "gold"
                      : m.status === "Secondary Integration"
                      ? "myna"
                      : "neutral"
                  }
                >
                  {m.provider==="Sarvam AI"?"Documented adapter · access unverified":m.status}
                </Badge>
              </div>

              <div className="flex flex-wrap gap-1.5">
                {m.languages.map((lang) => (
                  <span
                    key={lang}
                    className="rounded border border-[#DED5C5] bg-[#FFFFFF] px-2 py-0.5 font-mono-num text-[11px] text-[#5C594F]"
                  >
                    {lang}
                  </span>
                ))}
              </div>

              <ul className="space-y-1 text-xs text-[#292923]">
                {m.capabilities.map((cap) => (
                  <li key={cap}>• {cap}</li>
                ))}
              </ul>

              <p className="border-t border-[#EBE4D7] pt-2.5 text-[11px] text-[#7D796D]">
                <strong className="text-[#5C594F]">Limitations:</strong> {m.limitations}
              </p>
            </Card>
          ))}
        </div>
      </div>
    </AppShell>
  );
}
