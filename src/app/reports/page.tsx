"use client";

import React from "react";
import { Download } from "lucide-react";
import { AppShell } from "@/components/app-shell";
import {
  Badge,
  Button,
  Card,
  SectionHeader,
} from "@/components/ui/primitives";
import {
  EXPERIMENTS,
  PILOT_CASES,
  SAMPLE_AI_ANALYSIS,
  SAMPLE_HUMAN_ANALYSIS,
} from "@/lib/mock-data";

export default function ReportsPage() {
  const downloadFile = (content: string, filename: string, mime: string) => {
    const blob = new Blob([content], { type: mime });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    a.click();
    URL.revokeObjectURL(url);
  };

  const exportMarkdown = () => {
    const md = `# Shruti Research Report — Pilot Baseline\n\nGenerated: ${new Date().toISOString()}\n\n## Experiments\n${EXPERIMENTS.map(
      (e) => `- **${e.title}** (${e.id}): ${e.summary}`
    ).join("\n")}\n\n## Pilot Reliability Cases\n${PILOT_CASES.map(
      (c) => `- **${c.id}** (${c.category}): \`${c.inputText}\` — Variant: ${c.variantStatus}`
    ).join("\n")}\n`;
    downloadFile(md, "shruti-pilot-report.md", "text/markdown");
  };

  const exportJson = () => {
    downloadFile(
      JSON.stringify(
        {
          generatedAt: new Date().toISOString(),
          experiments: EXPERIMENTS,
          pilotCases: PILOT_CASES,
          humanReference: SAMPLE_HUMAN_ANALYSIS.metrics,
          aiSample: SAMPLE_AI_ANALYSIS.metrics,
        },
        null,
        2
      ),
      "shruti-pilot-report.json",
      "application/json"
    );
  };

  return (
    <AppShell>
      <div className="space-y-6">
        <SectionHeader
          eyebrow="Developer Resources"
          title="Reports Center"
          description="Export reproducible acoustic analysis, benchmark, and comparison reports in JSON or Markdown."
          actions={
            <>
              <Button variant="outline" size="sm" onClick={exportMarkdown}>
                <Download className="h-3.5 w-3.5" />
                Export Markdown
              </Button>
              <Button variant="primary" size="sm" onClick={exportJson}>
                <Download className="h-3.5 w-3.5" />
                Export JSON
              </Button>
            </>
          }
        />

        <div className="grid gap-4 md:grid-cols-2">
          <Card className="p-5 space-y-2">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-semibold text-[#292923]">
                Indian Speech Reliability Pilot Summary
              </h2>
              <Badge variant="gold">66-Sentence Suite</Badge>
            </div>
            <p className="text-xs text-[#5C594F]">
              Includes raw baseline/variant counts, Saaras STT signals, and human
              verification status for currency, OTPs, dates, and code-mixed prompts.
            </p>
          </Card>

          <Card className="p-5 space-y-2">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-semibold text-[#292923]">
                Human vs Bulbul v4 Pro Breath & Rhythm Report
              </h2>
              <Badge variant="myna">Comparison Lab</Badge>
            </div>
            <p className="text-xs text-[#5C594F]">
              Documents pitch range, speaking rate, breath duration distribution,
              and breath intensity standard deviation with sample sizes and limitations.
            </p>
          </Card>
        </div>
      </div>
    </AppShell>
  );
}
