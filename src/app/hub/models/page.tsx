"use client";

import { AppShell } from "@/components/app-shell";
import { Badge, Card, SectionHeader } from "@/components/ui/primitives";
import { useCatalog } from "@/lib/api";

export default function ModelsPage() {
  const {data,error}=useCatalog();
  const MODEL_REGISTRY=data.models;
  return (
    <AppShell>
      <div className="space-y-6">
        {error&&<p role="status" className="text-xs text-[#986443]">{error}</p>}
        <SectionHeader
          eyebrow="Pillar 02 • Shruti Hub"
          title="Model Registry"
          description="Centralized catalog of speech synthesis, transcription, LLM, and VAD models integrated into Shruti."
        />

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
                  {m.status}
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
