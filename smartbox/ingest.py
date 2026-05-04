from __future__ import annotations
import re
from pathlib import Path
from dataclasses import dataclass

from .config import CHUNK_SIZE, CHUNK_OVERLAP


@dataclass
class Chunk:
    text: str
    filename: str
    page: int | None
    section: str
    chunk_index: int


def _split_text(text: str, size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP) -> list[str]:
    chunks, start = [], 0
    while start < len(text):
        end = start + size
        chunks.append(text[start:end].strip())
        start += size - overlap
    return [c for c in chunks if c]


def parse_pdf(path: Path) -> list[Chunk]:
    import fitz  # PyMuPDF

    doc = fitz.open(str(path))
    chunks: list[Chunk] = []
    filename = str(path.resolve())

    for page_num, page in enumerate(doc, start=1):
        blocks = page.get_text("dict")["blocks"]
        section = ""
        page_text_parts: list[str] = []

        for block in blocks:
            if block.get("type") != 0:
                continue
            for line in block.get("lines", []):
                for span in line.get("spans", []):
                    flags = span.get("flags", 0)
                    size = span.get("size", 0)
                    text = span["text"].strip()
                    if not text:
                        continue
                    is_bold = bool(flags & 2**4)
                    is_large = size >= 14
                    if (is_bold or is_large) and len(text) < 120:
                        section = text
                    else:
                        page_text_parts.append(text)

        page_text = " ".join(page_text_parts).strip()
        if not page_text:
            continue

        for i, chunk_text in enumerate(_split_text(page_text)):
            chunks.append(Chunk(
                text=chunk_text,
                filename=filename,
                page=page_num,
                section=section or f"Page {page_num}",
                chunk_index=i,
            ))

    doc.close()
    return chunks


def parse_docx(path: Path) -> list[Chunk]:
    from docx import Document

    doc = Document(str(path))
    chunks: list[Chunk] = []
    filename = str(path.resolve())
    current_heading = "Document"
    buffer: list[str] = []
    para_idx = 0

    def flush(heading: str, idx: int) -> None:
        text = " ".join(buffer).strip()
        if not text:
            return
        for i, chunk_text in enumerate(_split_text(text)):
            chunks.append(Chunk(
                text=chunk_text,
                filename=filename,
                page=None,
                section=heading,
                chunk_index=i,
            ))

    for para in doc.paragraphs:
        style = para.style.name.lower()
        text = para.text.strip()
        if not text:
            continue
        if "heading" in style:
            flush(current_heading, para_idx)
            buffer.clear()
            current_heading = text
            para_idx = 0
        else:
            buffer.append(text)
            para_idx += 1

    flush(current_heading, para_idx)
    return chunks


def parse_text(path: Path) -> list[Chunk]:
    content = path.read_text(encoding="utf-8", errors="replace")
    filename = str(path.resolve())
    chunks: list[Chunk] = []

    # Split on markdown headers or blank lines
    sections = re.split(r"(?m)^(#{1,3} .+)$|\n{2,}", content)
    current_section = "Document"
    buffer: list[str] = []

    def flush(section: str) -> None:
        text = " ".join(buffer).strip()
        if not text:
            return
        for i, chunk_text in enumerate(_split_text(text)):
            chunks.append(Chunk(
                text=chunk_text,
                filename=filename,
                page=None,
                section=section,
                chunk_index=i,
            ))

    for part in sections:
        if not part:
            continue
        if re.match(r"^#{1,3} ", part):
            flush(current_section)
            buffer.clear()
            current_section = part.lstrip("#").strip()
        else:
            buffer.append(part.strip())

    flush(current_section)
    return chunks


def ingest_file(path: Path) -> list[Chunk]:
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        return parse_pdf(path)
    elif suffix == ".docx":
        return parse_docx(path)
    elif suffix in (".txt", ".md"):
        return parse_text(path)
    else:
        raise ValueError(f"Unsupported file type: {suffix}")
