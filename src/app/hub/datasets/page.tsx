"use client";

import React, { useState } from "react";
import { Plus, Search } from "lucide-react";
import DatasetTools from "@/components/dataset-tools";
import { AppShell } from "@/components/app-shell";
import {
  Badge,
  Button,
  Card,
  SectionHeader,
} from "@/components/ui/primitives";
import { api, useWorkspace } from "@/lib/api";

export default function DatasetsPage() {
  const [query, setQuery] = useState("");
  const [showCreate, setShowCreate] = useState(false);

  const {data,error,refresh}=useWorkspace();
  const [name,setName]=useState(""),[language,setLanguage]=useState("hi-IN"),[license,setLicense]=useState(""),[notice,setNotice]=useState("");
  const create=async()=>{try{await api("/datasets",{name,language,license});setShowCreate(false);setName("");setLicense("");setNotice("Private dataset created.");refresh();}catch(e){setNotice(e instanceof Error?e.message:"Unable to save.");}};
  const filtered = data.datasets.filter(
    (d) =>
      d.name.toLowerCase().includes(query.toLowerCase()) ||
      d.category.toLowerCase().includes(query.toLowerCase()) ||
      d.language.toLowerCase().includes(query.toLowerCase())
  );

  return (
    <AppShell>
      <div className="space-y-6">
        <SectionHeader
          eyebrow="Pillar 02 • Shruti Hub"
          title="Dataset Repository & Intelligence Engine"
          description="Manage private and approved public speech datasets with explicit technical validation checks—no arbitrary quality scores."
          actions={
            <Button
              variant="primary"
              size="sm"
              onClick={() => setShowCreate(!showCreate)}
            >
              <Plus className="h-3.5 w-3.5" />
              New Dataset
            </Button>
          }
        />

        {showCreate && (
          <Card className="p-4 space-y-3 border-[#986443]/40">
            <h2 className="text-sm font-semibold text-[#292923]">
              Create Private Dataset
            </h2>
            <div className="grid gap-3 sm:grid-cols-3 text-xs">
              <input
                type="text"
                value={name} onChange={e=>setName(e.target.value)}
                placeholder="Dataset slug (e.g. hi-bank-numbers-v1)"
                className="rounded-lg border border-[#C8BCAB] bg-[#FFFFFF] px-3 py-2"
              />
              <input
                type="text"
                value={language} onChange={e=>setLanguage(e.target.value)} placeholder="Language (e.g. hi-IN)"
                className="rounded-lg border border-[#C8BCAB] bg-[#FFFFFF] px-3 py-2"
              />
              <input
                type="text"
                value={license} onChange={e=>setLicense(e.target.value)} placeholder="License & Consent note"
                className="rounded-lg border border-[#C8BCAB] bg-[#FFFFFF] px-3 py-2"
              />
            </div>
            <p className="text-[11px] text-[#5C594F]">
              Recordings can be assigned to this dataset in Voice Anatomy. Only private storage is enabled.
            </p><Button variant="primary" size="sm" onClick={create}>Create dataset</Button>
          </Card>
        )}
        {(notice||error)&&<p role="status" className="text-xs text-[#986443]">{notice||error}</p>}

        <div className="flex items-center gap-2 rounded-lg border border-[#C8BCAB] bg-[#FAF7F2] px-3 py-2">
          <Search className="h-4 w-4 text-[#7D796D]" />
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Filter datasets by name, category, or language..."
            className="w-full bg-transparent text-xs text-[#292923] focus:outline-none"
          />
        </div>

        <div className="space-y-4">
          {!filtered.length&&<p className="text-xs text-[#5C594F]">No private datasets yet.</p>}
          {filtered.map((ds) => {
            const totalIssues =
              ds.validationIssues.missingTranscripts +
              ds.validationIssues.clippingFiles +
              ds.validationIssues.sampleRateMismatches +
              ds.validationIssues.duplicateChecksums;

            return (
              <Card key={ds.id} className="p-5">
                <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <h2 className="font-mono-num text-sm font-semibold text-[#292923]">
                        {ds.name}
                      </h2>
                      <Badge variant={ds.visibility === "Private" ? "neutral" : "pass"}>
                        {ds.visibility}
                      </Badge>
                      <Badge variant="myna">{ds.version}</Badge>
                    </div>
                    <p className="mt-1 text-xs text-[#5C594F]">
                      {ds.category} • {ds.language} • {ds.license}
                    </p>
                  </div>
                  <Badge variant={totalIssues === 0 ? "pass" : "warn"}>
                    {totalIssues === 0
                      ? ds.samples ? "Technical Checks Clean" : "Empty Dataset"
                      : `${totalIssues} Technical Flags`}
                  </Badge>
                </div>

                <div className="mt-4 grid grid-cols-2 gap-3 border-t border-[#EBE4D7] pt-3 text-xs sm:grid-cols-6">
                  <div>
                    <span className="text-[#7D796D]">Samples</span>
                    <p className="font-mono-num font-semibold">{ds.samples}</p>
                  </div>
                  <div>
                    <span className="text-[#7D796D]">Duration</span>
                    <p className="font-mono-num font-semibold">{ds.totalDurationSec}s</p>
                  </div>
                  <div>
                    <span className="text-[#7D796D]">Format</span>
                    <p className="font-mono-num font-semibold">
                      {ds.format} • {ds.sampleRateHz} Hz
                    </p>
                  </div>
                  <div>
                    <span className="text-[#7D796D]">Missing Transcripts</span>
                    <p className="font-mono-num font-semibold">
                      {ds.validationIssues.missingTranscripts}
                    </p>
                  </div>
                  <div>
                    <span className="text-[#7D796D]">Clipping Files</span>
                    <p className="font-mono-num font-semibold">
                      {ds.validationIssues.clippingFiles}
                    </p>
                  </div>
                  <div>
                    <span className="text-[#7D796D]">Duplicate Checksums</span>
                    <p className="font-mono-num font-semibold">
                      {ds.validationIssues.duplicateChecksums}
                    </p>
                  </div>
                </div>
                <DatasetTools dataset={ds} samples={data.samples} onChange={refresh}/>
              </Card>
            );
          })}
        </div>
      </div>
    </AppShell>
  );
}
