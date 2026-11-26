"""
Merges raw job postings from all three sources (Adzuna, RemoteOK, The Muse),
deduplicates them, strips HTML, and writes a single clean dataset to
data/processed/ ready for chunking + embedding.
"""

import json
import re
from datetime import datetime, timezone
from pathlib import Path

RAW_DATA_DIR = Path("data/raw")
PROCESSED_DATA_DIR = Path("data/processed")

HTML_TAG_PATTERN = re.compile(r"<[^>]+>")
WHITESPACE_PATTERN = re.compile(r"\s+")


def load_all_raw_jobs() -> list[dict]:
    """Reads every JSON file in data/raw/ and combines them into one list."""
    all_jobs = []

    for filepath in RAW_DATA_DIR.glob("*.json"):
        with open(filepath, "r", encoding="utf-8") as f:
            try:
                jobs = json.load(f)
                all_jobs.extend(jobs)
            except json.JSONDecodeError:
                print(f"[cleaner] Skipping malformed file: {filepath}")
                continue

    print(f"[cleaner] Loaded {len(all_jobs)} raw postings from {RAW_DATA_DIR}")
    return all_jobs


def strip_html(text: str | None) -> str:
    """Removes HTML tags (e.g. from The Muse descriptions) and normalizes whitespace."""
    if not text:
        return ""

    no_tags = HTML_TAG_PATTERN.sub(" ", text)
    normalized = WHITESPACE_PATTERN.sub(" ", no_tags).strip()
    return normalized


def deduplicate_jobs(jobs: list[dict]) -> list[dict]:
    """
    Removes duplicate postings.

    Dedup key = (source, id) first — same source shouldn't post the same id twice.
    Then a looser cross-source dedup on (title, company) in lowercase, since the
    same job can legitimately appear on multiple platforms (e.g. Adzuna aggregates
    postings that also appear directly on RemoteOK).
    """
    seen_source_id = set()
    seen_title_company = set()
    deduped = []

    for job in jobs:
        source_id_key = (job.get("source"), job.get("id"))
        title_company_key = (
            (job.get("title") or "").strip().lower(),
            (job.get("company") or "").strip().lower(),
        )

        if source_id_key in seen_source_id:
            continue
        if title_company_key != ("", "") and title_company_key in seen_title_company:
            continue

        seen_source_id.add(source_id_key)
        seen_title_company.add(title_company_key)
        deduped.append(job)

    print(f"[cleaner] Deduplicated {len(jobs)} -> {len(deduped)} postings")
    return deduped


def clean_job(job: dict) -> dict:
    """Applies text cleaning to a single job posting."""
    cleaned = dict(job)  # shallow copy, don't mutate the original
    cleaned["description"] = strip_html(job.get("description"))
    cleaned["title"] = (job.get("title") or "").strip()
    cleaned["company"] = (job.get("company") or "Unknown").strip()
    cleaned["location"] = (job.get("location") or "Not specified").strip()
    return cleaned


def filter_incomplete_jobs(jobs: list[dict]) -> list[dict]:
    """Drops postings missing essential fields — no title or no description is unusable."""
    valid_jobs = [
        job for job in jobs
        if job.get("title") and job.get("description")
    ]
    dropped = len(jobs) - len(valid_jobs)
    if dropped:
        print(f"[cleaner] Dropped {dropped} postings missing title/description")
    return valid_jobs


def run_cleaning_pipeline() -> list[dict]:
    """Full pipeline: load -> dedupe -> clean -> filter -> save."""
    raw_jobs = load_all_raw_jobs()
    deduped = deduplicate_jobs(raw_jobs)
    cleaned = [clean_job(job) for job in deduped]
    valid = filter_incomplete_jobs(cleaned)

    save_processed_jobs(valid)
    return valid


def save_processed_jobs(jobs: list[dict]) -> Path:
    """Saves the cleaned dataset to data/processed/ as a single timestamped file."""
    PROCESSED_DATA_DIR.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    filepath = PROCESSED_DATA_DIR / f"cleaned_jobs_{timestamp}.json"

    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(jobs, f, indent=2)

    print(f"[cleaner] Saved {len(jobs)} cleaned postings to {filepath}")
    return filepath


if __name__ == "__main__":
    run_cleaning_pipeline()