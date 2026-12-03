from __future__ import annotations

import base64
import csv
import html
import io
import re
import zipfile
from html.parser import HTMLParser
from pathlib import PurePath
from typing import Any
from xml.etree import ElementTree


MAX_FILE_BYTES = 5_000_000
MAX_TEXT_CHARS = 2_000_000
ALLOWED_EXTENSIONS = {".txt", ".md", ".csv", ".html", ".htm", ".docx", ".pdf"}


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._ignored_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() in {"script", "style", "noscript"}:
            self._ignored_depth += 1
        elif tag.lower() in {"p", "br", "div", "li", "tr", "h1", "h2", "h3"}:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() in {"script", "style", "noscript"} and self._ignored_depth:
            self._ignored_depth -= 1
        elif tag.lower() in {"p", "div", "li", "tr"}:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self._ignored_depth:
            self.parts.append(data)


def decode_upload(payload: dict[str, Any]) -> tuple[str, str, str]:
    name = payload.get("name")
    encoded = payload.get("data")
    if not isinstance(name, str) or not name.strip() or len(name) > 255:
        raise ValueError("Choose a valid filename.")
    extension = PurePath(name).suffix.lower()
    if extension not in ALLOWED_EXTENSIONS:
        raise ValueError("Supported file types: TXT, Markdown, CSV, HTML, DOCX, and PDF.")
    if not isinstance(encoded, str) or len(encoded) > MAX_FILE_BYTES * 4 // 3 + 8:
        raise ValueError("File must be 5 MB or smaller.")
    try:
        raw = base64.b64decode(encoded, validate=True)
    except (ValueError, base64.binascii.Error) as exc:
        raise ValueError("The uploaded file data is invalid.") from exc
    if not raw or len(raw) > MAX_FILE_BYTES:
        raise ValueError("File must be between 1 byte and 5 MB.")

    media_type, text = _extract(extension, raw)
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    if not text:
        raise ValueError("No readable text was found in the document.")
    if len(text) > MAX_TEXT_CHARS:
        raise ValueError("Extracted text exceeds the 2 MB text limit.")
    return PurePath(name).name, media_type, text


def _extract(extension: str, raw: bytes) -> tuple[str, str]:
    if extension == ".pdf":
        try:
            from pypdf import PdfReader
        except ImportError as exc:
            raise ValueError("PDF support is unavailable; install the dependencies from requirements.txt.") from exc
        try:
            reader = PdfReader(io.BytesIO(raw), strict=True)
            if reader.is_encrypted:
                raise ValueError("Encrypted PDFs are not supported.")
            if len(reader.pages) > 500:
                raise ValueError("PDFs are limited to 500 pages.")
            return "application/pdf", "\n".join(page.extract_text() or "" for page in reader.pages)
        except ValueError:
            raise
        except Exception as exc:
            raise ValueError(f"Could not read the PDF: {exc}") from exc

    if extension == ".docx":
        if not zipfile.is_zipfile(io.BytesIO(raw)):
            raise ValueError("This is not a valid DOCX document.")
        try:
            with zipfile.ZipFile(io.BytesIO(raw)) as archive:
                if "word/document.xml" not in archive.namelist():
                    raise ValueError("This DOCX document has no readable text.")
                xml = ElementTree.fromstring(archive.read("word/document.xml"))
            paragraphs = []
            for paragraph in xml.iter("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}p"):
                paragraphs.append("".join(
                    node.text or ""
                    for node in paragraph.iter("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}t")
                ))
            return "application/vnd.openxmlformats-officedocument.wordprocessingml.document", "\n".join(paragraphs)
        except (zipfile.BadZipFile, ElementTree.ParseError, OSError) as exc:
            raise ValueError(f"Could not read the DOCX document: {exc}") from exc

    try:
        decoded = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError("Document must contain UTF-8 text.") from exc
    if extension == ".csv":
        rows = csv.reader(io.StringIO(decoded))
        text = "\n".join(" | ".join(cell.strip() for cell in row) for row in rows)
        return "text/csv", text
    if extension in {".html", ".htm"}:
        parser = _TextExtractor()
        parser.feed(decoded)
        parser.close()
        return "text/html", html.unescape("".join(parser.parts))
    return ("text/markdown" if extension == ".md" else "text/plain"), decoded
