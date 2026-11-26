"""
Extracts raw text from an uploaded resume file (PDF or DOCX).

This is purely text extraction — turning "a bunch of bytes on disk" into
"a plain text string." The actual structured understanding (skills, years
of experience, etc.) happens later, via agent/tools.py's parse_resume_text
tool, which sends this raw text to Gemini.
"""

from pathlib import Path

import fitz  # PyMuPDF
import docx  # python-docx


SUPPORTED_EXTENSIONS = {".pdf", ".docx"}


def extract_text_from_pdf(file_path: str | Path) -> str:
    """
    Extracts all text from a PDF resume using PyMuPDF (fitz).
    PyMuPDF is fast and handles most standard resume layouts well,
    including multi-column formats better than many alternatives.
    """
    text_parts = []

    with fitz.open(file_path) as doc:
        for page in doc:
            text_parts.append(page.get_text())

    return "\n".join(text_parts).strip()


def extract_text_from_docx(file_path: str | Path) -> str:
    """Extracts all text from a DOCX resume using python-docx."""
    document = docx.Document(file_path)

    text_parts = [paragraph.text for paragraph in document.paragraphs if paragraph.text.strip()]

    # Resumes sometimes put content in tables (e.g. skills laid out in a grid) —
    # walk through any tables too so that content isn't silently dropped.
    for table in document.tables:
        for row in table.rows:
            for cell in row.cells:
                if cell.text.strip():
                    text_parts.append(cell.text.strip())

    return "\n".join(text_parts).strip()


def extract_resume_text(file_path: str | Path) -> str:
    """
    Main entry point — detects file type by extension and routes to the
    correct extractor. Raises a clear error for unsupported formats rather
    than failing silently or with a confusing library-level exception.
    """
    path = Path(file_path)
    extension = path.suffix.lower()

    if extension not in SUPPORTED_EXTENSIONS:
        raise ValueError(
            f"Unsupported resume format: '{extension}'. "
            f"Supported formats: {', '.join(SUPPORTED_EXTENSIONS)}"
        )

    if not path.exists():
        raise FileNotFoundError(f"Resume file not found: {path}")

    if extension == ".pdf":
        text = extract_text_from_pdf(path)
    else:  # .docx
        text = extract_text_from_docx(path)

    if not text.strip():
        raise ValueError(
            f"No extractable text found in '{path.name}'. "
            f"The file may be a scanned image rather than selectable text."
        )

    print(f"[parser] Extracted {len(text)} characters from {path.name}")
    return text


if __name__ == "__main__":
    # Quick manual test — point this at a real resume file to try it out
    import sys

    if len(sys.argv) < 2:
        print("Usage: python -m resume_parser.parser <path_to_resume.pdf_or_docx>")
    else:
        text = extract_resume_text(sys.argv[1])
        print("\n--- Extracted text (first 500 chars) ---")
        print(text[:500])