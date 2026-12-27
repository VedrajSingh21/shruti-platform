"""FFmpeg encodes verified private byte inputs; output formats are probed."""

from __future__ import annotations
import subprocess
from pathlib import Path
from fastapi import HTTPException

from ..audio_library import media as lib

MAX_FILE = 64 * 1024 * 1024
FORMATS = {
    "wav": ("wav", "pcm_s16le", "audio/wav"),
    "mp3": ("mp3", "libmp3lame", "audio/mpeg"),
    "flac": ("flac", "flac", "audio/flac"),
    "ogg": ("ogg", "libvorbis", "audio/ogg"),
    "m4a": ("mp4", "aac", "audio/mp4"),
}
CODECS = {"wav":"pcm_s16le", "mp3":"mp3", "flac":"flac", "ogg":"vorbis", "m4a":"aac"}

def limited(path):
    if not path.is_file() or not 0 < path.stat().st_size <= MAX_FILE:
        raise HTTPException(413, "Empty output or export exceeded the 64 MiB limit.")
    return path

def convert(settings, source: Path, output: Path, fmt, start_ms=None, end_ms=None):
    info = lib.probe(settings, source)
    if fmt == "original":
        return limited(source), info["ext"], info["mime"]
    muxer, encoder, mime = FORMATS[fmt]
    cmd = [settings.ffmpeg, "-nostdin", "-v", "error", "-xerror", "-max_alloc", "67108864", *lib.options(), "-threads","2","-i",str(source), "-map", f"0:{info['stream_index']}", "-vn","-sn","-dn","-map_metadata","-1"]
    if start_ms is not None:
        cmd += ["-ss", str(start_ms / 1000), "-t", str((end_ms-start_ms)/1000)]
    cmd += ["-c:a",encoder,"-f",muxer,"-threads","2","-fs",str(MAX_FILE+1),"-y",str(output)]
    if not lib.DECODE_SLOTS.acquire(False):
        raise HTTPException(429,"Media processing busy. Try again shortly.")
    try:
        lib.run(cmd, 90, stdout=subprocess.DEVNULL)
        checked = lib.probe(settings, limited(output))
    finally:
        lib.DECODE_SLOTS.release()
    if checked["mime"] != mime or checked["codec"] != CODECS[fmt] or output.stat().st_size >= MAX_FILE:
        raise HTTPException(422,"Encoded output did not match the selected format/size.")
    return output, fmt, mime

def concatenate(settings, inputs, output):
    # Each input is a locally materialized PCM WAV normalized to the same
    # stream settings, or we fail rather than exporting incompatible data.
    import wave
    total=0
    expected=None
    with wave.open(str(output),"wb") as out:
        for path in inputs:
            with wave.open(str(path),"rb") as stream:
                params=(stream.getnchannels(),stream.getsampwidth(), stream.getframerate(), stream.getcomptype())
                if expected is None:
                    expected=params
                    out.setnchannels(params[0]);out.setsampwidth(params[1]);out.setframerate(params[2])
                if expected!=params:
                    raise HTTPException(409,"Incompatible narration segments; use individual language files.")
                while data:=stream.readframes(65536):
                    total+=len(data)
                    if total>MAX_FILE-4096:
                        raise HTTPException(413,"Combined narration exceeds package limit.")
                    out.writeframesraw(data)
    return limited(output)
