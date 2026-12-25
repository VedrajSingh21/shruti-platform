"use client";

import Link from "next/link";
import {
  Activity,
  AudioWaveform,
  Database,
  FlaskConical,
  Mic,
  UserCheck,
} from "lucide-react";
import { AppShell } from "@/components/app-shell";
import { WorkspaceLinks } from "@/components/workspace-links";
import {
  Badge,
  Card,
  MetricTile,
  SectionHeader,
  StatusNotice,
} from "@/components/ui/primitives";
import { useWorkspace,useCatalog } from "@/lib/api";

export default function DashboardPage() {
  const {data,error}=useWorkspace();
  const {data:catalog}=useCatalog();
  const {datasets:DATASETS,profiles:VOICE_PROFILES,experiments:EXPERIMENTS}=data;
  const BENCHMARKS=catalog.benchmarks;
  return (
    <AppShell>
      <div className="space-y-6">
        <SectionHeader
          eyebrow="Developer Workspace"
          title="Dashboard"
          description="Active projects, datasets, acoustic voice profiles, and reproducible experiments."
          actions={
            <>
              <Link
                href="/studio"
                className="inline-flex items-center gap-2 rounded-lg bg-[#292923] px-3.5 py-2 text-xs font-medium text-[#F5F0E7] hover:bg-[#3B3B33]"
              >
                <Mic className="h-3.5 w-3.5" />
                Open Voice Studio
              </Link>
              <Link
                href="/labs/anatomy"
                className="inline-flex items-center gap-2 rounded-lg border border-[#C8BCAB] bg-[#FAF7F2] px-3.5 py-2 text-xs font-medium text-[#292923] hover:bg-[#EBE4D7]"
              >
                <AudioWaveform className="h-3.5 w-3.5" />
                Inspect Audio
              </Link>
            </>
          }
        />

        <StatusNotice title="Private Workspace">{error || "Live local data. Drafts and automated observations are not verified speech research."}</StatusNotice>

        <WorkspaceLinks/>

        {/* Summary Metrics */}
        <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
          <MetricTile
            label="Active Datasets"
            value={`${DATASETS.length}`}
            subtext={`${data.samples.length} saved audio samples`}
            accent="myna"
          />
          <MetricTile
            label="Voice Profiles"
            value={`${VOICE_PROFILES.length}`}
            subtext="Measured references"
            accent="gold"
          />
          <MetricTile
            label="Benchmark Suites"
            value={`${BENCHMARKS.length}`}
            subtext="Active evaluation suites"
            accent="pass"
          />
          <MetricTile
            label="Experiments"
            value={`${EXPERIMENTS.length}`}
            subtext={`${EXPERIMENTS.filter(e=>e.verificationStatus!=="Verified").length} unverified records`}
          />
        </div>

        {/* Recent Experiments & Datasets */}
        <div className="grid gap-5 lg:grid-cols-2">
          <Card className="p-5">
            <div className="mb-3 flex items-center justify-between">
              <div className="flex items-center gap-2">
                <FlaskConical className="h-4 w-4 text-[#986443]" />
                <h2 className="text-sm font-semibold text-[#292923]">
                  Recent Experiments
                </h2>
              </div>
              <Link
                href="/hub/experiments"
                className="text-xs font-medium text-[#986443] hover:underline"
              >
                View all →
              </Link>
            </div>
            <div className="space-y-3">
              {EXPERIMENTS.map((exp) => (
                <div
                  key={exp.id}
                  className="rounded-lg border border-[#EBE4D7] bg-[#FFFFFF] p-3"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="text-xs font-semibold text-[#292923]">
                      {exp.title}
                    </span>
                    <Badge
                      variant={
                        exp.status === "Completed"
                          ? "pass"
                          : exp.status === "Needs Review"
                          ? "warn"
                          : "gold"
                      }
                    >
                      {exp.status}
                    </Badge>
                  </div>
                  <p className="mt-1 text-xs text-[#5C594F]">{exp.summary}</p>
                  <p className="font-mono-num mt-2 text-[11px] text-[#7D796D]">
                    {exp.model} • {exp.language} • {exp.timestamp}
                  </p>
                </div>
              ))}
            </div>
          </Card>

          <Card className="p-5">
            <div className="mb-3 flex items-center justify-between">
              <div className="flex items-center gap-2">
                <Database className="h-4 w-4 text-[#986443]" />
                <h2 className="text-sm font-semibold text-[#292923]">
                  Dataset Repository
                </h2>
              </div>
              <Link
                href="/hub/datasets"
                className="text-xs font-medium text-[#986443] hover:underline"
              >
                Manage →
              </Link>
            </div>
            <div className="space-y-3">
              {DATASETS.map((ds) => (
                <div
                  key={ds.id}
                  className="rounded-lg border border-[#EBE4D7] bg-[#FFFFFF] p-3"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono-num text-xs font-semibold text-[#292923]">
                      {ds.name}
                    </span>
                    <Badge variant={ds.visibility === "Private" ? "neutral" : "pass"}>
                      {ds.visibility}
                    </Badge>
                  </div>
                  <p className="mt-1 text-xs text-[#5C594F]">
                    {ds.category} • {ds.language} • {ds.samples} samples
                  </p>
                </div>
              ))}
            </div>
          </Card>
        </div>

        {/* Voice Profiles & Benchmarks */}
        <div className="grid gap-5 lg:grid-cols-2">
          <Card className="p-5">
            <div className="mb-3 flex items-center justify-between">
              <div className="flex items-center gap-2">
                <UserCheck className="h-4 w-4 text-[#986443]" />
                <h2 className="text-sm font-semibold text-[#292923]">
                  Saved Voice Profiles
                </h2>
              </div>
              <Link
                href="/hub/profiles"
                className="text-xs font-medium text-[#986443] hover:underline"
              >
                Open registry →
              </Link>
            </div>
            <div className="space-y-2.5">
              {VOICE_PROFILES.map((vp) => (
                <div
                  key={vp.id}
                  className="flex items-center justify-between rounded-lg border border-[#EBE4D7] bg-[#FFFFFF] px-3 py-2.5"
                >
                  <div>
                    <p className="text-xs font-semibold text-[#292923]">{vp.name}</p>
                    <p className="font-mono-num text-[11px] text-[#7D796D]">
                      F0 {vp.pitchMeanHz} Hz • Breath {vp.meanBreathMs} ms (SD{" "}
                      {vp.breathIntensityStdDb} dB)
                    </p>
                  </div>
                  <Badge variant={vp.sourceType === "Human Reference" ? "pass" : "gold"}>
                    {vp.sourceType}
                  </Badge>
                </div>
              ))}
            </div>
          </Card>

          <Card className="p-5">
            <div className="mb-3 flex items-center justify-between">
              <div className="flex items-center gap-2">
                <Activity className="h-4 w-4 text-[#986443]" />
                <h2 className="text-sm font-semibold text-[#292923]">
                  Benchmark Suites
                </h2>
              </div>
              <Link
                href="/hub/benchmarks"
                className="text-xs font-medium text-[#986443] hover:underline"
              >
                View all →
              </Link>
            </div>
            <div className="space-y-2.5">
              {BENCHMARKS.slice(0, 3).map((bm) => (
                <div
                  key={bm.id}
                  className="flex items-center justify-between rounded-lg border border-[#EBE4D7] bg-[#FFFFFF] px-3 py-2.5"
                >
                  <div>
                    <p className="text-xs font-semibold text-[#292923]">{bm.name}</p>
                    <p className="text-[11px] text-[#5C594F]">{bm.focus}</p>
                  </div>
                  <span className="font-mono-num text-xs font-medium text-[#986443]">
                    {bm.caseCount} cases
                  </span>
                </div>
              ))}
            </div>
          </Card>
        </div>
      </div>
    </AppShell>
  );
}
