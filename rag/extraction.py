"""Bounded extraction using the project's existing PDF/DOCX parsers."""
import io
from pathlib import PurePath
import unicodedata
import zipfile
from config import MAX_UPLOAD_BYTES, MAX_EXTRACTED_CHARS, MAX_DOCUMENT_PAGES
from domain.evidence import EvidenceError, SourceLocation

EXTRACTION_VERSION = "normalized-text-v1"


def validate_upload(content: bytes, filename: str, doc_type: str):
    if not filename or len(filename) > 180 or any(c in filename for c in '/\\:') or any(ord(c) < 32 for c in filename) or filename in {".", ".."}:
        raise EvidenceError("Use a plain filename without paths (maximum 180 characters)")
    suffix = PurePath(filename).suffix.lower()
    if {".pdf": "pdf", ".docx": "docx", ".txt": "txt", ".text": "txt"}.get(suffix) != doc_type:
        raise EvidenceError("Filename extension and supported document type must agree")
    if not content:
        raise EvidenceError("Uploaded file is empty")
    if len(content) > MAX_UPLOAD_BYTES:
        raise EvidenceError(f"Upload exceeds the {MAX_UPLOAD_BYTES // (1024 * 1024)} MB limit")
    if doc_type == "pdf" and not content.startswith(b"%PDF-"):
        raise EvidenceError("File does not have a PDF signature")
    if doc_type == "docx":
        try:
            with zipfile.ZipFile(io.BytesIO(content)) as archive:
                files = archive.infolist()
                if len(files) > 2000 or sum(f.file_size for f in files) > 40 * 1024 * 1024:
                    raise EvidenceError("DOCX archive exceeds extraction limits")
                if any(f.flag_bits & 1 or f.file_size > max(f.compress_size, 1) * 500 for f in files):
                    raise EvidenceError("Encrypted or excessively compressed DOCX archive")
                if not {"[Content_Types].xml", "word/document.xml"}.issubset(archive.namelist()):
                    raise EvidenceError("File is not a Word DOCX document")
        except zipfile.BadZipFile as exc:
            raise EvidenceError("Malformed DOCX archive") from exc


def normalize(text: str) -> str:
    return unicodedata.normalize("NFC", text.replace("\r\n", "\n").replace("\r", "\n")).strip()


def extract(content: bytes, filename: str, doc_type: str):
    validate_upload(content, filename, doc_type)
    blocks, warnings = [], []
    total = 0
    def add(text, location):
        nonlocal total
        text = normalize(text)
        total += len(text) + 2
        if total > MAX_EXTRACTED_CHARS:
            raise EvidenceError("Extracted text exceeds the character limit")
        if text:
            blocks.append((text, location))
    try:
        if doc_type == "txt":
            text = content.decode("utf-8-sig", errors="strict")
            if any(ord(c) < 32 and c not in '\n\r\t' for c in text):
                raise EvidenceError("TXT must contain UTF-8 text without binary control characters")
            add(text, SourceLocation(kind="text"))
        elif doc_type == "pdf":
            from PyPDF2 import PdfReader
            reader = PdfReader(io.BytesIO(content))
            if reader.is_encrypted:
                raise EvidenceError("Encrypted PDF is unsupported; supply an unencrypted copy")
            if len(reader.pages) > MAX_DOCUMENT_PAGES:
                raise EvidenceError("PDF exceeds the page limit")
            for number, page in enumerate(reader.pages, 1):
                text = page.extract_text() or ""
                if not text.strip():
                    warnings.append(f"Page {number} has no extractable text; OCR is not supported")
                add(text, SourceLocation(kind="pdf_page", page=number))
        else:
            from docx import Document
            from docx.text.paragraph import Paragraph
            from docx.table import Table
            doc = Document(io.BytesIO(content))
            paragraph_no = table_no = 0
            for element in doc.element.body:
                if element.tag.endswith('}p'):
                    paragraph_no += 1
                    add(Paragraph(element, doc).text, SourceLocation(kind="docx_paragraph", paragraph=paragraph_no))
                elif element.tag.endswith('}tbl'):
                    table_no += 1
                    for row_no, row in enumerate(Table(element, doc).rows, 1):
                        for col_no, cell in enumerate(row.cells, 1):
                            add(cell.text, SourceLocation(kind="docx_table_cell", table=table_no, row=row_no, column=col_no))
            warnings.append("DOCX locations are body paragraphs/table cells, not pages; headers, footers, text boxes and nested tables are not extracted")
    except EvidenceError:
        raise
    except (ImportError, ModuleNotFoundError):
        raise
    except Exception as exc:
        raise EvidenceError(f"Cannot extract {doc_type.upper()} text: invalid, corrupt or unsupported document") from exc
    if not blocks:
        raise EvidenceError("No extractable text; blank/scanned documents cannot be indexed (OCR unsupported)")
    return blocks, warnings
