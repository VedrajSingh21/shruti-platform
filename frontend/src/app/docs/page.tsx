import Link from "next/link";
import { AppShell } from "@/components/app-shell";
import { Badge, Card, SectionHeader } from "@/components/ui/primitives";

const CLI_COMMANDS = [
  { cmd: "shruti inspect audio.wav", desc: "Extract pitch, pauses, candidate breaths, and quality checks." },
  { cmd: "shruti dataset validate ./dataset", desc: "Run integrity, checksum, transcript, and sample-rate checks." },
  { cmd: "shruti profile create ./recordings", desc: "Build a reusable acoustic reference profile JSON." },
  { cmd: "shruti benchmark run indian-speech-v1", desc: "Execute the 66-sentence Indian Speech Reliability suite." },
  { cmd: "shruti compare human.wav synthetic.wav", desc: "Compute side-by-side acoustic distributions." },
  { cmd: "shruti report export experiment-id", desc: "Export reproducible JSON/CSV/Markdown evidence." },
  { cmd: "shruti experiment reproduce experiment-id", desc: "Re-run a stored experiment with pinned metadata." },
];

export default function DocsPage() {
  return (
    <AppShell>
      <div className="space-y-6">
        <SectionHeader
          eyebrow="Documentation & Methodology"
          title="Newsroom workflow & research methodology"
          description="Prepare source-linked voice editions, review recordings, track corrections, and run reproducible speech experiments."
        />

        <Card className="p-5 space-y-3">
          <h2 className="font-serif-editorial text-2xl font-semibold">Editorial quickstart</h2>
          <ol className="list-decimal space-y-2 pl-5 text-sm text-[#625A50]">
            <li>Open the <Link className="underline text-[#75492F]" href="/dashboard">newsroom</Link> and load the fictional example or import an authorized story, one segment per line.</li>
            <li>Define critical source claims, confirm the exact source version, then save and explicitly approve each language script with its claim renderings.</li>
            <li>Attach an authorized PCM WAV recording, screen its actual transcript, listen and record a human verdict. An ASR mismatch is not a confirmed failure.</li>
            <li>Revise a source segment to mark all linked editions stale. Update each script and recording before reapproval.</li>
            <li>Export the evidence JSON or save an approved private release package. Story revisions and recordings are saved in the private backend.</li>
          </ol>
          <p className="text-xs text-[#625A50]">Automatic translation and single-segment synthesis await provider integration; narration drafts are local only. The existing controlled synthesis and research tools remain available separately.</p>
        </Card>

        <div className="grid gap-5 lg:grid-cols-2">
          <Card className="p-5 space-y-3">
            <Badge variant="myna">Research Methodology</Badge>
            <h2 className="text-base font-semibold text-[#292923]">
              Three-Stage Evaluation Protocol
            </h2>
            <div className="space-y-3 text-xs leading-relaxed text-[#5C594F]">
              <div className="rounded-lg border border-[#EBE4D7] bg-[#FFFFFF] p-3">
                <p className="font-semibold text-[#292923]">1. Baseline Screening</p>
                <p className="mt-1">
                  Fixed voice, fixed synthesis settings, explicit expected
                  semantic values, and manual listening review of flagged clips.
                </p>
              </div>
              <div className="rounded-lg border border-[#EBE4D7] bg-[#FFFFFF] p-3">
                <p className="font-semibold text-[#292923]">2. Reliability Screening (Up to 630 Clips)</p>
                <p className="mt-1">
                  Up to 30 base sentences × 7 representations × 3 voices. Only
                  applicable baseline-variant pairs are included in the denominator.
                </p>
              </div>
              <div className="rounded-lg border border-[#EBE4D7] bg-[#FFFFFF] p-3">
                <p className="font-semibold text-[#292923]">3. Repeat Confirmation (5x Interleaved)</p>
                <p className="mt-1">
                  Generate 5 new baseline + 5 new variant clips interleaved. Confirm an
                  operational regression only when baseline fails ≤ 1 time and variant
                  fails ≥ 3 times.
                </p>
              </div>
            </div>
          </Card>

          <Card className="p-5 space-y-3">
            <Badge variant="gold">Developer CLI (Planned)</Badge>
            <h2 className="text-base font-semibold text-[#292923]">
              Command-Line Interface Reference
            </h2>
            <div className="space-y-2">
              {CLI_COMMANDS.map((item) => (
                <div
                  key={item.cmd}
                  className="rounded-lg border border-[#EBE4D7] bg-[#FFFFFF] px-3 py-2"
                >
                  <code className="font-mono-num text-xs font-semibold text-[#986443]">
                    {item.cmd}
                  </code>
                  <p className="mt-0.5 text-xs text-[#5C594F]">{item.desc}</p>
                </div>
              ))}
            </div>
          </Card>
        </div>

        <Card className="p-5 space-y-2">
          <h2 className="text-base font-semibold text-[#292923]">
            Security, Privacy & Responsible AI Boundaries
          </h2>
          <ul className="grid gap-2 text-xs text-[#5C594F] sm:grid-cols-2">
            <li>• API keys remain strictly in backend environment variables—never in frontend code.</li>
            <li>• Raw audio is private by default and protected by server-side authorization.</li>
            <li>• Silence is never auto-classified as breathing without acoustic & human verification.</li>
            <li>• Sarvam Saaras transcripts are treated as automated signals, not unquestionable ground truth.</li>
            <li>• Voice profiles capture measurable acoustic distributions—never unauthorized cloning.</li>
            <li>• Measurable human vs AI differences are reported neutrally, not automatically flagged as defects.</li>
          </ul>
        </Card>
      </div>
    </AppShell>
  );
}
