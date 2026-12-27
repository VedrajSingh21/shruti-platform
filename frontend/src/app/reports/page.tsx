"use client";

import React from "react";
import Link from "next/link";
import { Download } from "lucide-react";
import { AppShell } from "@/components/app-shell";
import {
  Badge,
  Button,
  Card,
  SectionHeader,
} from "@/components/ui/primitives";
import { api } from "@/lib/api";

export default function ReportsPage() {
  const [notice,setNotice]=React.useState("");
  const downloadFile = (content: string, filename: string, mime: string) => {
    const blob = new Blob([content], { type: mime });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    a.click();
    URL.revokeObjectURL(url);
  };

  const exportMarkdown = async () => {
    try{const report=await api<{generatedAt:string;scope:string;experiments:{title:string;summary:string;checksum:string}[];researchEvidence:{groups:{screening_id:string;screening:{matched_outcome:string};confirmation_count:number;baseline_failures:number;variant_failures:number;threshold_reached:boolean|null}[]};asrControls:{counts:Record<string,number>}}>("/reports");
      downloadFile("# Shruti private report\n\n"+report.scope+"\n\n"+report.generatedAt+"\n\n"+report.experiments.map(e=>"- "+e.title+": "+e.summary+" ("+e.checksum+")").join("\n")+"\n\n## Research outcomes\n"+report.researchEvidence.groups.map(g=>"- "+g.screening_id+": "+g.screening.matched_outcome+"; confirmations "+g.confirmation_count+"/5; baseline failures "+g.baseline_failures+"; variant failures "+g.variant_failures+"; threshold "+(g.threshold_reached??"not evaluable")).join("\n")+"\n\n## ASR control counts\n"+Object.entries(report.asrControls.counts).map(([k,v])=>"- "+k+": "+v).join("\n"),"shruti-report.md","text/markdown");
    }catch(e){setNotice(e instanceof Error?e.message:"Export failed.");}
  };
  const exportJson=async()=>{try{downloadFile(JSON.stringify(await api("/reports"),null,2),"shruti-report.json","application/json");}catch(e){setNotice(e instanceof Error?e.message:"Export failed.");}};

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

        <Link href="/reports/production" className="text-sm underline text-[#75492F]">Open private production & editorial release packages</Link>
        {notice&&<p role="status" className="text-xs text-[#986443]">{notice}</p>}
        <div className="grid gap-4 md:grid-cols-2">
          <Card className="p-5 space-y-2">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-semibold text-[#292923]">
                Indian Speech Reliability Summary
              </h2>
              <Badge variant="gold">Reliability Suite</Badge>
            </div>
            <p className="text-xs text-[#5C594F]">
              Includes raw baseline/variant counts, Saaras STT signals, and human
              verification status for currency, OTPs, dates, and code-mixed prompts.
            </p>
          </Card>

          <Card className="p-5 space-y-2">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-semibold text-[#292923]">
                Human vs synthetic Breath & Rhythm Report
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
