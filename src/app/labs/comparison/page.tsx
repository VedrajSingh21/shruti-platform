"use client";

import React, { useState } from "react";
import { AppShell } from "@/components/app-shell";
import {
  Badge,
  Button,
  Card,
  SectionHeader,
  StatusNotice,
} from "@/components/ui/primitives";
import {
  SAMPLE_AI_ANALYSIS,
  SAMPLE_HUMAN_ANALYSIS,
} from "@/lib/mock-data";

export default function ComparisonLabPage() {
  const [blindMode, setBlindMode] = useState(false);
  const [ratings, setRatings] = useState({
    naturalness: 4,
    pronunciation: 4,
    rhythm: 3,
    breathing: 3,
    pauses: 4,
  });
  const [notes, setNotes] = useState("");
  const [savedToast, setSavedToast] = useState(false);

  const human = SAMPLE_HUMAN_ANALYSIS;
  const ai = SAMPLE_AI_ANALYSIS;

  const metricRows = [
    {
      label: "Duration",
      human: `${(human.durationMs / 1000).toFixed(2)}s`,
      ai: `${(ai.durationMs / 1000).toFixed(2)}s`,
      delta: `${((ai.durationMs - human.durationMs) / 1000).toFixed(2)}s`,
    },
    {
      label: "Mean Pitch (F0)",
      human: `${human.metrics.pitchMeanHz} Hz`,
      ai: `${ai.metrics.pitchMeanHz} Hz`,
      delta: `+${(ai.metrics.pitchMeanHz - human.metrics.pitchMeanHz).toFixed(1)} Hz`,
    },
    {
      label: "Pitch Std Dev",
      human: `${human.metrics.pitchStdHz} Hz`,
      ai: `${ai.metrics.pitchStdHz} Hz`,
      delta: `${(ai.metrics.pitchStdHz - human.metrics.pitchStdHz).toFixed(1)} Hz`,
    },
    {
      label: "Speaking Rate",
      human: `${human.metrics.speakingRateSps} syl/s`,
      ai: `${ai.metrics.speakingRateSps} syl/s`,
      delta: `+${(ai.metrics.speakingRateSps - human.metrics.speakingRateSps).toFixed(1)}`,
    },
    {
      label: "Mean Breath Duration",
      human: `${human.metrics.meanBreathMs} ms`,
      ai: `${ai.metrics.meanBreathMs} ms`,
      delta: `${ai.metrics.meanBreathMs - human.metrics.meanBreathMs} ms`,
    },
    {
      label: "Breath Intensity SD",
      human: `${human.metrics.breathIntensityStdDb} dB`,
      ai: `${ai.metrics.breathIntensityStdDb} dB`,
      delta: `${(ai.metrics.breathIntensityStdDb - human.metrics.breathIntensityStdDb).toFixed(1)} dB`,
    },
    {
      label: "Mean Pause Duration",
      human: `${human.metrics.meanPauseMs} ms`,
      ai: `${ai.metrics.meanPauseMs} ms`,
      delta: `${ai.metrics.meanPauseMs - human.metrics.meanPauseMs} ms`,
    },
  ];

  return (
    <AppShell>
      <div className="space-y-6">
        <SectionHeader
          eyebrow="Pillar 04 • Side-by-Side Evidence"
          title="Comparison Lab"
          description="Compare human reference speech against Bulbul v4 Pro outputs using normalized acoustic metrics and blind-ready human listening notes."
          actions={
            <Button
              variant={blindMode ? "secondary" : "outline"}
              size="sm"
              onClick={() => setBlindMode(!blindMode)}
            >
              {blindMode ? "Blind Mode: ON (Identities Hidden)" : "Enable Blind Mode"}
            </Button>
          }
        />

        <StatusNotice title="Neutral Reporting Principle">
          A measurable difference between human and AI speech is reported as an
          acoustic observation—not automatically classified as a defect.
        </StatusNotice>

        {/* Side-by-Side Waveforms */}
        <div className="grid gap-4 lg:grid-cols-2">
          {[
            { label: blindMode ? "Sample A" : "Human Reference R-04", data: human, color: "#292923" },
            { label: blindMode ? "Sample B" : "Sarvam Bulbul v4 Pro", data: ai, color: "#986443" },
          ].map((track) => (
            <Card key={track.label} className="p-4 space-y-3">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-semibold text-[#292923]">{track.label}</h2>
                <Badge variant={track.data.sourceType === "human_reference" ? "pass" : "gold"}>
                  {blindMode ? "Blind Sample" : track.data.language}
                </Badge>
              </div>
              <div className="rounded-lg border border-[#DED5C5] bg-[#FFFFFF] p-2 acoustic-grid">
                <svg viewBox="0 0 1000 100" className="h-24 w-full" preserveAspectRatio="none">
                  <line x1="0" y1="50" x2="1000" y2="50" stroke="#DED5C5" strokeWidth="1" />
                  {track.data.waveformPeaks.map((p, idx) => {
                    const x = (idx / track.data.waveformPeaks.length) * 1000;
                    const h = Math.max(4, p * 84);
                    return (
                      <rect
                        key={idx}
                        x={x}
                        y={50 - h / 2}
                        width={6}
                        height={h}
                        rx={1}
                        fill={track.color}
                        fillOpacity={0.85}
                      />
                    );
                  })}
                </svg>
              </div>
              <p className="text-xs text-[#5C594F]">{track.data.transcript}</p>
            </Card>
          ))}
        </div>

        {/* Acoustic Comparison Table + Human Listening Lab */}
        <div className="grid gap-5 lg:grid-cols-3">
          <Card className="p-5 lg:col-span-2">
            <h2 className="mb-3 text-sm font-semibold text-[#292923]">
              Measured Acoustic Comparison
            </h2>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-[#DED5C5] text-[#7D796D]">
                    <th className="py-2 pr-3 font-medium">Metric</th>
                    <th className="py-2 pr-3 font-medium">
                      {blindMode ? "Sample A" : "Human R-04"}
                    </th>
                    <th className="py-2 pr-3 font-medium">
                      {blindMode ? "Sample B" : "Bulbul v4 Pro"}
                    </th>
                    <th className="py-2 text-right font-medium">Delta</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#EBE4D7]">
                  {metricRows.map((row) => (
                    <tr key={row.label}>
                      <td className="py-2.5 pr-3 font-medium text-[#292923]">{row.label}</td>
                      <td className="font-mono-num py-2.5 pr-3 text-[#5C594F]">{row.human}</td>
                      <td className="font-mono-num py-2.5 pr-3 text-[#5C594F]">{row.ai}</td>
                      <td className="font-mono-num py-2.5 text-right font-medium text-[#986443]">
                        {row.delta}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>

          <Card className="p-5 space-y-4">
            <h2 className="text-sm font-semibold text-[#292923]">
              Human Listening Lab
            </h2>
            <div className="space-y-2.5 text-xs">
              {(
                [
                  ["naturalness", "Perceived Naturalness"],
                  ["pronunciation", "Pronunciation Clarity"],
                  ["rhythm", "Speaking Rhythm"],
                  ["breathing", "Audible Breathing"],
                  ["pauses", "Pause Appropriateness"],
                ] as const
              ).map(([key, label]) => (
                <div key={key}>
                  <div className="flex justify-between">
                    <span className="text-[#5C594F]">{label}</span>
                    <span className="font-mono-num font-semibold text-[#292923]">
                      {ratings[key]}/5
                    </span>
                  </div>
                  <input
                    type="range"
                    min={1}
                    max={5}
                    value={ratings[key]}
                    onChange={(e) =>
                      setRatings((prev) => ({ ...prev, [key]: Number(e.target.value) }))
                    }
                    className="w-full accent-[#986443]"
                  />
                </div>
              ))}
            </div>

            <textarea
              rows={3}
              placeholder="Reviewer observation notes..."
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              className="w-full rounded-lg border border-[#C8BCAB] bg-[#FFFFFF] p-2.5 text-xs text-[#292923]"
            />

            <Button
              variant="primary"
              size="sm"
              className="w-full"
              onClick={() => setSavedToast(true)}
            >
              Save Listening Assessment
            </Button>
            {savedToast && (
              <p className="text-[11px] text-[#2D6A4F]">
                Assessment recorded in local session state.
              </p>
            )}
          </Card>
        </div>
      </div>
    </AppShell>
  );
}
