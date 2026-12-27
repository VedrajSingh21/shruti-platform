"""Bounded local extraction. No macros, remote resources, shell input or HTML rendering."""

import io
import re
import zipfile
from html.parser import HTMLParser
from xml.etree import ElementTree

MAX_BYTES = 8 * 1024 * 1024
MAX_TEXT = 160_000
MAX_SECTIONS = 500
WORD_NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


class InvalidDocument(ValueError):
    pass


def result(sections, warnings=None, *, empty="unreadable"):
    warnings = list(warnings or [])
    if len(sections) > MAX_SECTIONS or sum(len(s["text"]) for s in sections) > MAX_TEXT:
        raise InvalidDocument("Extracted text exceeds the local extraction limit.")
    text = "\n\n".join(s["text"] for s in sections if s["text"].strip())
    return {
        "status": ("partial" if warnings else "extracted") if text.strip() else empty,
        "text": text,
        "sections": sections,
        "warnings": warnings
        if warnings or text.strip()
        else ["No readable text found."],
    }


def clean_text(text):
    if "\x00" in text or any(ord(c) < 32 and c not in "\r\n\t\f" for c in text):
        raise InvalidDocument("Not a supported text document.")
    return text.replace("\r\n", "\n").replace("\r", "\n")


def local_text(raw):
    try:
        return clean_text(raw.decode("utf-8-sig"))
    except UnicodeDecodeError as exc:
        raise InvalidDocument("Text files must be valid UTF-8.") from exc


def plain(raw, kind):
    text = local_text(raw)
    if kind == "markdown":
        sections = []
        heading = None
        buff = []
        for line in text.splitlines():
            if re.match(r"^#{1,6}\s", line):
                if buff:
                    sections.append({"section": heading, "text": "\n".join(buff)})
                heading, buff = line, [line]
            else:
                buff.append(line)
        if buff:
            sections.append({"section": heading, "text": "\n".join(buff)})
        return result(sections)
    return result([{"section": "Text", "text": text}])


def docx(raw):
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            files = z.infolist()
            names = [f.filename for f in files]
            if (
                len(files) > 250
                or len(set(names)) != len(names)
                or sum(f.file_size for f in files) > 24 * 1024 * 1024
            ):
                raise InvalidDocument("DOCX archive exceeds safe expansion limits.")
            if any(
                f.flag_bits & 1
                or f.filename.startswith(("/", "\\"))
                or ".." in f.filename.replace("\\", "/").split("/")
                or "vbaproject" in f.filename.casefold()
                or "embeddings/" in f.filename.casefold()
                or f.file_size > 8 * 1024 * 1024
                for f in files
            ):
                raise InvalidDocument(
                    "Encrypted, active or oversized DOCX is not supported."
                )
            if "[Content_Types].xml" not in names or "word/document.xml" not in names:
                raise InvalidDocument("This is not a DOCX document.")
            xml = z.read("word/document.xml")
            if b"\x00" in xml or re.search(
                rb"<!\s*(DOCTYPE|ENTITY)", xml, re.IGNORECASE
            ):
                raise InvalidDocument("DTD/entity declarations are not allowed.")
            root = ElementTree.fromstring(xml)
            if root.tag != WORD_NS + "document":
                raise InvalidDocument("Invalid DOCX main document.")
            sections = []
            parts = []
            heading = None
            for node in root.iter(WORD_NS + "p"):
                p = "".join(x.text or "" for x in node.iter(WORD_NS + "t"))
                tag = node.find("./" + WORD_NS + "pPr/" + WORD_NS + "pStyle")
                if (
                    tag is not None
                    and str(tag.get(WORD_NS + "val", ""))
                    .casefold()
                    .startswith("heading")
                    and parts
                ):
                    sections.append({"section": heading, "text": "\n".join(parts)})
                    parts = []
                if tag is not None and str(
                    tag.get(WORD_NS + "val", "")
                ).casefold().startswith("heading"):
                    heading = p
                parts.append(p)
            if parts:
                sections.append({"section": heading, "text": "\n".join(parts)})
            return result(
                sections,
                [
                    "DOCX text only; embedded media, headers and footers are not extracted."
                ]
                if any(
                    n.startswith(("word/media/", "word/header", "word/footer"))
                    for n in names
                )
                else [],
            )
    except (
        zipfile.BadZipFile,
        ElementTree.ParseError,
        UnicodeError,
        OSError,
        RuntimeError,
    ) as exc:
        raise InvalidDocument("Unable to parse the DOCX document.") from exc


def pdf(raw):
    if not raw.startswith(b"%PDF-") or b"%%EOF" not in raw[-2048:]:
        raise InvalidDocument("Invalid or truncated PDF.")
    if any(
        token in raw
        for token in (
            b"/JavaScript",
            b"/JS",
            b"/Launch",
            b"/EmbeddedFile",
            b"/OpenAction",
            b"/Encrypt",
        )
    ):
        raise InvalidDocument("Active or encrypted PDF is not supported.")
    try:
        from pypdf import PdfReader, filters

        # Decompression is constrained in the isolated parser process.
        for name in (
            "MAX_DECLARED_STREAM_LENGTH",
            "MAX_ARRAY_BASED_STREAM_OUTPUT_LENGTH",
            "JBIG2_MAX_OUTPUT_LENGTH",
            "LZW_MAX_OUTPUT_LENGTH",
            "RUN_LENGTH_MAX_OUTPUT_LENGTH",
            "ZLIB_MAX_OUTPUT_LENGTH",
            "FLATE_MAX_BUFFER_SIZE",
        ):
            if hasattr(filters, name):
                setattr(filters, name, min(getattr(filters, name), 8 * 1024 * 1024))
    except ImportError as exc:
        raise InvalidDocument(
            "PDF extraction requires the installed pypdf dependency."
        ) from exc
    warnings, sections = [], []
    try:
        reader = PdfReader(io.BytesIO(raw), strict=True)
        if reader.is_encrypted or len(reader.pages) > 100:
            raise InvalidDocument("PDF is encrypted or exceeds the 100 page limit.")
        for i, page in enumerate(reader.pages, 1):
            try:
                if page.get("/AA") or page.get("/Annots"):
                    # The parser never executes actions; mention potentially hidden annotations.
                    warnings.append(f"Page {i}: interactive annotations not extracted.")
                text = clean_text(page.extract_text() or "")
                if not text.strip():
                    warnings.append(f"Page {i}: no readable text; OCR may be required.")
                sections.append({"page": i, "text": text})
            except (MemoryError, RecursionError):
                raise InvalidDocument("PDF exceeded safe parsing limits.")
            except Exception:  # noqa: BLE001 - untrusted parser errors become explicit unreadable status
                warnings.append(f"Page {i}: text extraction failed.")
                sections.append({"page": i, "text": ""})
            if sum(len(s["text"]) for s in sections) > MAX_TEXT:
                raise InvalidDocument("PDF exceeds the extracted-text limit.")
    except InvalidDocument:
        raise
    except Exception:  # noqa: BLE001 - untrusted parser errors become explicit unreadable status
        # Extraction failure is distinct from a readable document.
        return result(
            [], ["PDF parser reported an unreadable document."], empty="unreadable"
        )
    return result(sections, warnings, empty="needs_ocr")


class ArticleHTML(HTMLParser):
    HIDDEN = frozenset(
        {
            "script",
            "style",
            "nav",
            "footer",
            "header",
            "aside",
            "noscript",
            "template",
            "form",
            "iframe",
            "svg",
            "button",
        }
    )
    BLOCK = frozenset({"p", "h1", "h2", "h3", "h4", "li", "blockquote"})
    VOID = frozenset(
        {
            "br",
            "hr",
            "img",
            "meta",
            "link",
            "input",
            "source",
            "wbr",
            "area",
            "base",
            "param",
            "col",
            "embed",
        }
    )

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack = []
        self.blocked = False
        self.sections = []
        self.primary = []
        self.in_block = None
        self.parts = []
        self.title = []

    def handle_starttag(self, tag, attrs):
        attrs = {k.lower(): (v or "") for k, v in attrs}
        marker = " ".join(
            [attrs.get("id", ""), attrs.get("class", ""), attrs.get("data-testid", "")]
        ).casefold()
        if re.search(
            r"\b(?:paywall|subscriber-only|subscription-required|premium-only|login-wall|metered-wall)\b",
            marker,
        ) or attrs.get("data-paywall", "").casefold() in {"true", "1"}:
            self.blocked = True
        styled = re.sub(r"\s+", "", attrs.get("style", "")).casefold()
        hidden = (
            tag in self.HIDDEN
            or "hidden" in attrs
            or attrs.get("aria-hidden", "").casefold() == "true"
            or "inert" in attrs
            or "display:none" in styled
            or "visibility:hidden" in styled
            or bool(
                re.search(
                    r"(?:^|\s)(?:hidden|sr-only|visually-hidden|d-none)(?:\s|$)",
                    attrs.get("class", "").casefold(),
                )
            )
        )
        if tag in self.VOID:
            if (
                tag == "br"
                and self.in_block
                and not hidden
                and not any(t[1] for t in self.stack)
            ):
                self.parts.append("\n")
            return
        if tag in self.BLOCK and self.in_block:
            self.finish()
        if len(self.stack) > 150:
            raise InvalidDocument("HTML nesting exceeds the local limit.")
        self.stack.append((tag, hidden))
        if tag in self.BLOCK and not any(t[1] for t in self.stack):
            self.in_block = tag
            self.parts = []

    def handle_endtag(self, tag):
        if self.in_block == tag:
            self.finish()
        names = [t[0] for t in self.stack]
        if tag in names:
            # Tolerate ordinary imperfect HTML without reading hidden elements.
            index = len(names) - 1 - names[::-1].index(tag)
            del self.stack[index:]

    def handle_data(self, data):
        if any(t[0] == "title" for t in self.stack):
            self.title.append(data)
        if self.in_block and not any(t[1] for t in self.stack):
            self.parts.append(data)

    def finish(self):
        if self.in_block:
            text = " ".join(" ".join(self.parts).split())
            if text and len(self.sections) <= MAX_SECTIONS:
                x = {"section": self.in_block, "text": text}
                self.sections.append(x)
                if any(t[0] in {"article", "main"} for t in self.stack):
                    self.primary.append(x)
        self.in_block = None
        self.parts = []


def article_html(raw, encoding="utf-8"):
    try:
        text = raw.decode(encoding, errors="strict")
    except (UnicodeError, LookupError) as exc:
        raise InvalidDocument("Article encoding is unsupported.") from exc
    # Conservative access-control metadata check before text extraction. Reject
    # pages that declare inaccessible content, even if HTML contains its bytes.
    if re.search(
        r"""isAccessibleForFree[\s"']*[:=][\s"']*false""", text, re.IGNORECASE
    ):
        return result(
            [], ["Article declares restricted access; no source text extracted."]
        )
    parser = ArticleHTML()
    parser.feed(text)
    parser.close()
    parser.finish()
    sections = parser.primary or parser.sections
    rendered = " ".join(s["text"] for s in sections).casefold()
    if (
        parser.blocked
        or not sections
        or re.search(
            r"\b(?:subscribe to continue reading|sign in to continue reading|enable javascript to continue|article is for subscribers only|access denied|captcha|unlock this article|log in to read|subscriber exclusive|please subscribe)\b",
            rendered,
        )
    ):
        return result(
            [],
            [
                "No accessible public article text; authentication or reader interaction may be required."
            ],
        )
    return result(
        sections,
        [
            "Extracted visible static article elements only; editor must confirm completeness and attribution."
        ],
    )


def extract(raw, kind):
    if not 0 < len(raw) <= MAX_BYTES:
        raise InvalidDocument("Document size is outside the local limit.")
    if kind in {"txt", "markdown"}:
        return plain(raw, kind)
    if kind == "docx":
        return docx(raw)
    if kind == "pdf":
        return pdf(raw)
    raise InvalidDocument("Unsupported document.")
