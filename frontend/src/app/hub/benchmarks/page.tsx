"use client";

import Link from "next/link";
import { AppShell } from "@/components/app-shell";
import { Badge, Card, SectionHeader } from "@/components/ui/primitives";
import { useCatalog } from "@/lib/api";

export default function BenchmarksPage() {
  const {data,error}=useCatalog();
  const BENCHMARKS=data.benchmarks;
  return (
    <AppShell>
      <div className="space-y-6">
        {error&&<p role="status" className="text-xs text-[#986443]">{error}</p>}
        <SectionHeader
          eyebrow="Pillar 02 • Shruti Hub"
          title="Benchmark Repository"
          description="Reusable voice evaluation suites with explicit measurement methods and known limitations."
        />

        <div className="grid gap-4 md:grid-cols-2">
          {BENCHMARKS.map((bm) => (
            <Card key={bm.id} className="flex flex-col justify-between p-5 space-y-3">
              <div className="space-y-2">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <h2 className="text-sm font-semibold text-[#292923]">{bm.name}</h2>
                    <p className="font-mono-num text-[11px] text-[#986443]">
                      {bm.slug} • {bm.version}
                    </p>
                  </div>
                  <Badge variant="gold">{bm.caseCount} cases</Badge>
                </div>
                <p className="text-xs text-[#5C594F]">{bm.description}</p>
                <p className="text-[11px] text-[#7D796D]">
                  <strong className="text-[#5C594F]">Method:</strong>{" "}
                  {bm.measurementMethod}
                </p>
              </div>
              <div className="border-t border-[#EBE4D7] pt-3">
                <Link
                  href={bm.slug==="breath-variability-v1"||bm.slug==="pause-behavior-v1"?"/labs/stress#breath":bm.slug==="long-form-consistency-v1"?"/labs/stress#longform":bm.slug==="repeated-generation-v1"?"/labs/stress#repeat":"/labs/stress"}
                  className="text-xs font-medium text-[#986443] hover:underline"
                >
                  Open in Voice Stress Lab →
                </Link>
              </div>
            </Card>
          ))}
        </div>
      </div>
    </AppShell>
  );
}
