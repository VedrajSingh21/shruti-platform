"use client";
import { useState } from "react";
import { AppShell } from "@/components/app-shell";
import { LibraryPicker } from "@/components/library-picker";
import { LibraryTranscription } from "@/components/library-provider-tools";
import { Card,SectionHeader } from "@/components/ui/primitives";
import { type LibraryAsset,audioURL } from "@/lib/audio-library";

export default function TranscriptionPage(){
  const [asset,setAsset]=useState<LibraryAsset|null>(null);
  return <AppShell><div className="space-y-5"><SectionHeader eyebrow="Voice AI" title="Transcription" description="Select real stored audio; create a provider transcript using the shared job system."/><Card className="p-5 space-y-3"><LibraryPicker label="Select audio for transcription" onSelect={setAsset}/>{asset&&<><audio src={audioURL(asset.id)} controls className="w-full"/><LibraryTranscription key={asset.id} asset={asset}/></>}</Card></div></AppShell>;
}
