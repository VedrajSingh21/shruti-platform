import Link from "next/link";
import type {LibraryAsset} from "@/lib/audio-library";

export function LibraryTranscription({asset}:{asset:LibraryAsset}){
  return <div className="space-y-2"><h3 className="font-semibold text-sm">Transcribe library recording</h3><p className="text-xs text-[#625A50]">Open this exact stored recording in the transcription workspace. No additional upload or provider call occurs until you review and submit a plan.</p><Link className="underline text-sm text-[#75492F]" href={"/transcription?asset="+asset.id}>Open Transcription & subtitles</Link></div>;
}
