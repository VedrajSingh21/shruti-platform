"use client";
import { AppShell } from "@/components/app-shell";
import { SectionHeader } from "@/components/ui/primitives";
import { TranscriptionWorkspace } from "@/components/transcription-workspace";

export default function TranscriptionPage(){
  return <AppShell><div className="space-y-5"><SectionHeader eyebrow="Voice AI" title="Transcription & subtitles" description="Turn actual recordings into preserved Saaras transcripts, review real timing data and export edited captions."/><TranscriptionWorkspace/></div></AppShell>;
}
