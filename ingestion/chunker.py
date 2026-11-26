"""
Splits cleaned job postings into semantically meaningful chunks, ready for
embedding. Each chunk keeps metadata linking it back to the original posting
(id, source, title, company, url) so retrieval results can be traced and
displayed properly in the UI.

Strategy:
1. Try to split by common job-posting section headers (Requirements,
   Responsibilities, Qualifications, Skills, Benefits, etc.) using regex.
2. If no recognizable sections are found (many postings are just one big
   paragraph), fall back to LangChain's RecursiveCharacterTextSplitter for
   fixed-size chunking with overlap.
"""

import json
import re
from datetime import datetime, timezone
from pathlib import Path

from langchain.text_splitter import RecursiveCharacterTextSplitter
from langchain_core.documents import Document

PROCESSED_DATA_DIR = Path("data/processed")

# Common section headers found in job postings — matched case-insensitively,
# at the start of a line, optionally followed by a colon.
SECTION_HEADER_PATTERN = re.compile(
    r"(?im)^\s*(requirements?|responsibilities|qualifications|"
    r"skills(?:\s+required)?|what\s+you'?ll\s+do|what\s+we'?re\s+looking\s+for|"
    r"benefits|about\s+the\s+role|about\s+you|nice\s+to\s+have)\s*:?\s*$"
)

FALLBACK_SPLITTER = RecursiveCharacterTextSplitter(
    chunk_size=500,
    chunk_overlap=75,
    separators=["\n\n", "\n", ". ", " ", ""],
)


def split_into_sections(description: str) -> dict[str, str]:
    """
    Attempts to split a job description into labeled sections based on
    common headers. Returns a dict of {section_name: section_text}.
    If no headers are found, returns {"full_text": description}.
    """
    matches = list(SECTION_HEADER_PATTERN.finditer(description))

    if not matches:
        return {"full_text": description}

    sections = {}

    # Anything before the first header is the intro/overview
    intro = description[: matches[0].start()].strip()
    if intro:
        sections["overview"] = intro

    for i, match in enumerate(matches):
        section_name = match.group(1).strip().lower()
        start = match.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(description)
        section_text = description[start:end].strip()

        if section_text:
            sections[section_name] = section_text

    return sections


def chunk_job_posting(job: dict) -> list[Document]:
    """
    Converts a single cleaned job posting into one or more LangChain Documents,
    each carrying metadata back to the original posting.
    """
    description = job.get("description", "")
    sections = split_into_sections(description)

    documents = []

    for section_name, section_text in sections.items():
        # If a section is still long, run it through the fallback splitter
        # so no single chunk gets too large for the embedding model.
        if len(section_text) > 600:
            sub_chunks = FALLBACK_SPLITTER.split_text(section_text)
        else:
            sub_chunks = [section_text]

        for idx, chunk_text in enumerate(sub_chunks):
            if not chunk_text.strip():
                continue

            documents.append(
                Document(
                    page_content=chunk_text,
                    metadata={
                        "job_id": job.get("id"),
                        "source": job.get("source"),
                        "title": job.get("title"),
                        "company": job.get("company"),
                        "location": job.get("location"),
                        "url": job.get("url"),
                        "section": section_name,
                        "chunk_index": idx,
                        "salary_min": job.get("salary_min"),
                        "salary_max": job.get("salary_max"),
                    },
                )
            )

    return documents


def chunk_all_jobs(jobs: list[dict]) -> list[Document]:
    """Runs chunk_job_posting over a full list of cleaned job postings."""
    all_documents = []

    for job in jobs:
        all_documents.extend(chunk_job_posting(job))

    print(f"[chunker] Created {len(all_documents)} chunks from {len(jobs)} postings")
    return all_documents


def load_latest_cleaned_jobs() -> list[dict]:
    """Loads the most recently saved cleaned_jobs_*.json file from data/processed/."""
    files = sorted(PROCESSED_DATA_DIR.glob("cleaned_jobs_*.json"))

    if not files:
        raise FileNotFoundError(
            "No cleaned job files found in data/processed/. Run cleaner.py first."
        )

    latest_file = files[-1]
    with open(latest_file, "r", encoding="utf-8") as f:
        jobs = json.load(f)

    print(f"[chunker] Loaded {len(jobs)} cleaned postings from {latest_file}")
    return jobs


def save_chunks(documents: list[Document]) -> Path:
    """Saves chunked documents to data/processed/ as JSON (for inspection/debugging)."""
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    filepath = PROCESSED_DATA_DIR / f"chunks_{timestamp}.json"

    serializable = [
        {"page_content": doc.page_content, "metadata": doc.metadata}
        for doc in documents
    ]

    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(serializable, f, indent=2)

    print(f"[chunker] Saved {len(documents)} chunks to {filepath}")
    return filepath


if __name__ == "__main__":
    jobs = load_latest_cleaned_jobs()
    documents = chunk_all_jobs(jobs)
    save_chunks(documents)