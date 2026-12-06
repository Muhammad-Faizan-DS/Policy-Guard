"""Bounded, location-preserving source parsing. Content is evidence, never code."""
from dataclasses import dataclass
from io import BytesIO
from pathlib import PurePosixPath
import zipfile
from xml.etree import ElementTree

PARSER_VERSION = "policyguard-text-v1"


class ParseFailure(Exception):
    def __init__(self, code):
        self.code = code
        super().__init__(code)


@dataclass(frozen=True)
class Section:
    location: dict
    text: str


def parse(data: bytes, extension: str, *, max_bytes=10*1024*1024, max_pages=30, max_chars=50000):
    if not data:
        raise ParseFailure("empty_file")
    if len(data) > max_bytes:
        raise ParseFailure("file_too_large")
    sections = []
    total = 0

    def add(location, text):
        nonlocal total
        if len(sections) >= 5000:
            raise ParseFailure("source_section_limit_exceeded")
        total += len(text) + 1
        if total > max_chars:
            raise ParseFailure("extracted_text_too_large")
        # Empty sections remain in the source-section inventory.
        sections.append(Section(location, text))

    try:
        if extension == ".txt":
            try:
                text = data.decode("utf-8-sig")
            except UnicodeDecodeError:
                raise ParseFailure("txt_requires_utf8") from None
            if "\x00" in text:
                raise ParseFailure("binary_text_rejected")
            if len(text) > max_chars:
                raise ParseFailure("extracted_text_too_large")
            for number, line in enumerate(text.splitlines(), 1):
                add({"kind": "txt", "line_start": number, "line_end": number}, line)
        elif extension == ".pdf":
            if not data.startswith(b"%PDF-"):
                raise ParseFailure("pdf_signature_mismatch")
            from pypdf import PdfReader, apply_configuration
            # Scoped limits avoid changing parser settings for unrelated callers.
            # The ingestion worker must additionally bound process execution time.
            with apply_configuration(zlib_maximum_output_length=20000000,
                    maximum_declared_stream_length=20000000,
                    stream_decoding_work_maximum_length=40000000):
                reader = PdfReader(BytesIO(data), strict=True)
                if reader.is_encrypted:
                    raise ParseFailure("encrypted_pdf_unsupported")
                if len(reader.pages) > max_pages:
                    raise ParseFailure("pdf_page_limit_exceeded")
                for number, page in enumerate(reader.pages, 1):
                    content = page.get_contents()
                    if content and len(content.get_data()) > 20000000:
                        raise ParseFailure("pdf_content_stream_too_large")
                    text = page.extract_text() or ""
                    add({"kind": "pdf", "page": number}, text)
                    # Do not silently label mixed scanned/text input fully parsed.
                    if not text.strip() and page.get("/Resources", {}).get("/XObject"):
                        raise ParseFailure("ocr_needed")
        elif extension == ".docx":
            if not data.startswith(b"PK\x03\x04"):
                raise ParseFailure("docx_signature_mismatch")
            with zipfile.ZipFile(BytesIO(data)) as archive:
                entries = archive.infolist()
                if len(entries) > 1000 or sum(item.file_size for item in entries) > 20*1024*1024:
                    raise ParseFailure("docx_expansion_limit_exceeded")
                for entry in entries:
                    path = PurePosixPath(entry.filename)
                    if path.is_absolute() or ".." in path.parts or "\\" in entry.filename:
                        raise ParseFailure("docx_invalid_member_path")
                    if entry.flag_bits & 1 or entry.file_size > max(1024*1024, entry.compress_size*100):
                        raise ParseFailure("docx_expansion_limit_exceeded")
                    if entry.filename.endswith((".xml", ".rels")):
                        xml = archive.read(entry)
                        if b"<!DOCTYPE" in xml.upper() or b"<!ENTITY" in xml.upper():
                            raise ParseFailure("docx_entities_rejected")
                        if entry.filename.startswith('word/') and entry.filename.endswith('.xml'):
                            root=ElementTree.fromstring(xml)
                            namespace='{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
                            unsupported={namespace+name for name in ('ins','del','moveFrom','moveTo','sdt','altChunk','txbxContent')}
                            if any(node.tag in unsupported for node in root.iter()):
                                raise ParseFailure('docx_complex_content_requires_review')
                            if entry.filename in {'word/footnotes.xml','word/endnotes.xml','word/comments.xml'} and any(
                                    (node.text or '').strip() for node in root.iter(namespace+'t')):
                                raise ParseFailure('docx_notes_require_review')
                    if "/embeddings/" in entry.filename or "vbaProject" in entry.filename:
                        raise ParseFailure("docx_embedded_content_unsupported")
                if "word/document.xml" not in archive.namelist():
                    raise ParseFailure("invalid_docx")
            from docx import Document
            from docx.table import Table
            document = Document(BytesIO(data))

            def walk(container, prefix):
                for ordinal, item in enumerate(container.iter_inner_content(), 1):
                    if isinstance(item, Table):
                        seen_cells = set()
                        for row_number, row in enumerate(item.rows, 1):
                            for cell_number, cell in enumerate(row.cells, 1):
                                if cell._tc in seen_cells:
                                    continue
                                seen_cells.add(cell._tc)
                                walk(cell, {**prefix, "table": ordinal, "row": row_number, "cell": cell_number,
                                    "path": prefix.get("path", "body")+f"/table-{ordinal}/row-{row_number}/cell-{cell_number}"})
                    else:
                        add({"kind": "docx", **prefix, "paragraph": ordinal}, item.text)
            walk(document, {"part": "body"})
            seen_stories = set()
            for ordinal, section in enumerate(document.sections, 1):
                for part in ("header", "footer", "first_page_header", "first_page_footer", "even_page_header", "even_page_footer"):
                    story = getattr(section, part)
                    if story.is_linked_to_previous or story.part.partname in seen_stories:
                        continue
                    seen_stories.add(story.part.partname)
                    walk(story, {"part": part, "section": ordinal})
        else:
            raise ParseFailure("unsupported_document_type")
    except ParseFailure:
        raise
    except Exception:
        raise ParseFailure("corrupt_document") from None
    if not any(section.text.strip() for section in sections):
        raise ParseFailure("ocr_needed" if extension == ".pdf" else "empty_document")
    return sections
