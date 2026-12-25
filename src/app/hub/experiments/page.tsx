"use client";

import { AppShell } from "@/components/app-shell";
import { Badge, Card, SectionHeader } from "@/components/ui/primitives";
import { useWorkspace } from "@/lib/api";

export default function ExperimentsPage() {
  const {data,error}=useWorkspace();
  const EXPERIMENTS=data.experiments;
  return (
    <AppShell>
      <div className="space-y-6">
        {error&&<p role="status" className="text-xs text-[#986443]">{error}</p>}
        <SectionHeader
          eyebrow="Pillar 02 • Shruti Hub"
          title="Experiment Repository"
          description="Reproducible experiment records pinned with model version, dataset version, benchmark version, checksum, and human verification status."
        />

        <div className="space-y-4">
          {EXPERIMENTS.map((exp) => (
            <Card key={exp.id} className="p-5 space-y-3">
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div>
                  <h2 className="text-sm font-semibold text-[#292923]">{exp.title}</h2>
                  <p className="font-mono-num text-[11px] text-[#986443]">
                    {exp.id} • {exp.pillar} • {exp.timestamp}
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <Badge variant={exp.status === "Needs Review" ? "warn" : "gold"}>
                    {exp.status}
                  </Badge>
                  <Badge variant="neutral">{exp.verificationStatus}</Badge>
                </div>
              </div>

              <p className="text-xs text-[#5C594F]">{exp.summary}</p>

              <div className="grid grid-cols-2 gap-3 border-t border-[#EBE4D7] pt-3 text-xs sm:grid-cols-4">
                <div>
                  <span className="text-[#7D796D]">Model</span>
                  <p className="font-mono-num font-medium text-[#292923]">{exp.model}</p>
                </div>
                <div>
                  <span className="text-[#7D796D]">Dataset Version</span>
                  <p className="font-mono-num font-medium text-[#292923]">{exp.datasetVersion}</p>
                </div>
                <div>
                  <span className="text-[#7D796D]">Benchmark</span>
                  <p className="font-mono-num font-medium text-[#292923]">{exp.benchmarkVersion}</p>
                </div>
                <div>
                  <span className="text-[#7D796D]">Checksum</span>
                  <p className="font-mono-num font-medium text-[#292923]">{exp.checksum}</p>
                </div>
              </div>
            </Card>
          ))}
        </div>
      </div>
    </AppShell>
  );
}
