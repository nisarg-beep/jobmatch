"""
Fetches live job postings from the RemoteOK public API and saves them as raw JSON.

RemoteOK API: https://remoteok.com/api
No API key required. Returns all currently listed remote jobs in one call
(no query param support server-side, so we filter client-side by keyword).
"""

import json
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

REMOTEOK_URL = "https://remoteok.com/api"
RAW_DATA_DIR = Path("data/raw")

# RemoteOK asks that you set a real User-Agent — requests without one are often blocked
HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; JobMatchAI/1.0; +https://example.com)"
}


def fetch_remoteok_jobs(keyword: str | None = None) -> list[dict]:
    """
    Pulls current remote job postings from RemoteOK.

    Args:
        keyword: optional keyword to filter postings by (checked against title,
                 position, description, and tags client-side, since RemoteOK's
                 API doesn't support server-side search queries).

    Returns:
        A list of normalized job posting dicts (same schema as fetch_adzuna.py).
    """
    response = requests.get(REMOTEOK_URL, headers=HEADERS, timeout=15)

    if response.status_code != 200:
        print(f"[fetch_remoteok] Request failed: {response.status_code} — {response.text[:200]}")
        return []

    data = response.json()

    # RemoteOK's first element is always a metadata/legal notice object, not a job — skip it
    raw_jobs = [item for item in data if isinstance(item, dict) and item.get("id")]

    if keyword:
        keyword_lower = keyword.lower()
        raw_jobs = [
            job for job in raw_jobs
            if keyword_lower in json.dumps(job).lower()
        ]

    jobs = [_normalize_job(job) for job in raw_jobs]

    print(f"[fetch_remoteok] Pulled {len(jobs)} postings" + (f" matching '{keyword}'" if keyword else ""))
    return jobs


def _normalize_job(raw_job: dict) -> dict:
    """
    Converts RemoteOK's raw job schema into the same internal format
    used by fetch_adzuna.py, so cleaner.py can merge sources without special-casing.
    """
    salary_min = raw_job.get("salary_min")
    salary_max = raw_job.get("salary_max")

    return {
        "source": "remoteok",
        "id": str(raw_job.get("id")),
        "title": raw_job.get("position") or raw_job.get("title"),
        "company": raw_job.get("company"),
        "location": raw_job.get("location") or "Remote",
        "description": raw_job.get("description"),
        "salary_min": salary_min,
        "salary_max": salary_max,
        "url": raw_job.get("url"),
        "posted_at": raw_job.get("date"),
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "tags": raw_job.get("tags", []),  # RemoteOK-specific bonus field: skill tags
    }


def save_raw_jobs(jobs: list[dict], keyword: str | None = None) -> Path:
    """Saves fetched jobs to data/raw/ as a timestamped JSON file."""
    RAW_DATA_DIR.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    label = keyword.replace(" ", "_") if keyword else "all"
    filepath = RAW_DATA_DIR / f"remoteok_{label}_{timestamp}.json"

    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(jobs, f, indent=2)

    print(f"[fetch_remoteok] Saved {len(jobs)} jobs to {filepath}")
    return filepath


if __name__ == "__main__":
    # Quick manual test run — adjust the keyword to whatever role you're targeting
    keyword = "python"
    jobs = fetch_remoteok_jobs(keyword=keyword)
    save_raw_jobs(jobs, keyword)
    time.sleep(1)  # polite pause if you're chaining this with other fetch scripts