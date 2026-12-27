"""Bounded, local PDF evidence renderer. Consumes only verified export payloads."""

from __future__ import annotations

import hashlib
import io
import json
import textwrap
from collections.abc import Iterator

from fastapi import HTTPException
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from ..db import digest, dumps

# Report pages are bounded independently of the 12 MiB evidence document limit.
# The exact UTF-8 evidence is always attached; a large report never silently loses data.
MAX_PAGES = 80
MAX_LINES = 52
WIDTH = 96
MAX_EVIDENCE_BYTES = 10 * 1024 * 1024

# Put evidence-critical material ahead of potentially large signal arrays.
PRIORITY = (
    "id", "story_id", "script_id", "source_version", "version", "status", "stale",
    "checksum", "source_checksum", "source_sha256", "asset_id", "audio_checksum",
    "title", "source", "revision", "script", "transcript", "configuration", "settings",
    "model", "generation", "findings", "measurements", "reviews", "correction_retest_runs",
    "corrections", "report", "actual_runs", "uncertainty", "scope", "limitations",
)
RANK = {key: i for i, key in enumerate(PRIORITY)}


def ordered_fields(value: object, prefix: str = "") -> Iterator[tuple[str, object]]:
    """Expose stored fields (including explicit empty and null values), not inferred claims."""
    if isinstance(value, dict) and value:
        for key in sorted(value, key=lambda k: (RANK.get(k, len(RANK)), k)):
            path = f"{prefix}.{key}" if prefix else key
            yield from ordered_fields(value[key], path)
    elif isinstance(value, list) and value:
        for i, child in enumerate(value):
            yield from ordered_fields(child, f"{prefix}[{i}]")
    else:
        yield prefix or "evidence", value


def printable(value: object) -> str:
    # Standard built-in fonts are portable in PDF viewers, but cannot shape
    # every Indic script. A reversible JSON Unicode escape is more honest
    # than a fallback glyph or incorrect shaping. Exact native-script UTF-8
    # text remains available in the attached evidence document.
    return json.dumps(value, ensure_ascii=True, allow_nan=False)


def body_lines(value: object) -> Iterator[str]:
    for path, field in ordered_fields(value):
        encoded_path = printable(path)[1:-1]
        line = f"{encoded_path}: {printable(field)}"
        yield from textwrap.wrap(
            line,
            width=WIDTH,
            subsequent_indent="    ",
            replace_whitespace=False,
            drop_whitespace=False,
            break_long_words=True,
            break_on_hyphens=False,
        ) or [""]


def text_op(text: str, x: int, y: int, size: int, font: str = "F1") -> str:
    # Hex strings make arbitrary stored content incapable of injecting PDF
    # operators, links, actions or markup.
    encoded = text.encode("ascii").hex()
    return f"BT /{font} {size} Tf 1 0 0 1 {x} {y} Tm <{encoded}> Tj ET\n"


def add_page(writer: PdfWriter, lines: list[str], page_no: int, total: int) -> None:
    page = writer.add_blank_page(width=612, height=792)
    name = NameObject
    page[name("/Resources")] = DictionaryObject({
        name("/Font"): DictionaryObject({
            name("/F1"): DictionaryObject({
                name("/Type"): name("/Font"),
                name("/Subtype"): name("/Type1"),
                name("/BaseFont"): name("/Courier"),
                name("/Encoding"): name("/WinAnsiEncoding"),
            }),
            name("/F2"): DictionaryObject({
                name("/Type"): name("/Font"),
                name("/Subtype"): name("/Type1"),
                name("/BaseFont"): name("/Helvetica-Bold"),
                name("/Encoding"): name("/WinAnsiEncoding"),
            }),
        }),
    })
    instructions = [
        "0.13 0.16 0.20 rg\n",
        text_op("SHRUTI / PRIVATE EVIDENCE REPORT", 42, 750, 15, "F2"),
        "0.75 0.72 0.68 RG 42 735 m 570 735 l S\n",
    ]
    for i, line in enumerate(lines):
        instructions.append(text_op(line, 42, 714 - i * 12, 8))
    instructions.extend([
        "0.75 0.72 0.68 RG 42 60 m 570 60 l S\n",
        text_op("Private artifact | Exact source data: evidence.json (embedded)", 42, 42, 8),
        text_op(f"{page_no}/{total}", 535, 42, 8),
    ])
    stream = DecodedStreamObject()
    stream.set_data("".join(instructions).encode("ascii"))
    page.replace_contents(stream.flate_encode())


def render(value: object, scope: str) -> bytes:
    # Use the same canonical checksum that the surrounding export stores.
    canonical = dumps(value)
    evidence = (json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode("utf-8")
    if not evidence or len(evidence) > MAX_EVIDENCE_BYTES:
        raise HTTPException(413, "Evidence exceeds the 10 MiB PDF attachment limit. Use a narrower resource or JSON export.")
    intro = [
        "Scope: stored evidence only.",
        *textwrap.wrap(scope, width=WIDTH),
        f"Canonical evidence SHA-256: {digest(canonical)}",
        f"Embedded JSON SHA-256: {hashlib.sha256(evidence).hexdigest()}",
        "Visible native-script characters use reversible JSON Unicode escapes.",
        "Open the embedded UTF-8 evidence.json file for exact multilingual text.",
        "Null values remain null; stored reviews are not independent truth.",
        "",
        "STORED EVIDENCE FIELDS",
        "",
    ]
    limit = MAX_PAGES * MAX_LINES
    lines = list(intro)
    truncated = False
    for line in body_lines(value):
        if len(lines) >= limit - 3:
            truncated = True
            break
        lines.append(line)
    if truncated:
        lines.extend([
            "",
            "VISIBLE FIELD LIMIT REACHED. Full evidence is preserved without omission",
            "in the embedded evidence.json file; use JSON export for the complete record.",
        ])
    else:
        lines.append("END OF STORED EVIDENCE")
    pages = [lines[i:i + MAX_LINES] for i in range(0, len(lines), MAX_LINES)]
    writer = PdfWriter()
    writer.add_metadata({
        "/Title": "Shruti private evidence report",
        "/Author": "Shruti",
        "/Subject": "Stored private evidence; not independent fact checking or external publication",
    })
    for i, page_lines in enumerate(pages, 1):
        add_page(writer, page_lines, i, len(pages))
    writer.add_attachment("evidence.json", evidence)
    writer.add_attachment("evidence.sha256", f"{hashlib.sha256(evidence).hexdigest()}  evidence.json\n".encode("ascii"))
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()
