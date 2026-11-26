"""
Fetches live job postings from The Muse public API and saves them as raw JSON.

The Muse API docs: https://www.themuse.com/developers/api/v2
Free tier: works without a key for low request volume, but you can register
for an API key for higher rate limits (add it in .env if you have one).
"""

import json
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

BASE_URL = "https://www.themuse.com/api/public/jobs"
RAW_DATA_DIR = Path("data/raw")


def fetch_themuse_jobs(
    category: str = "Engineering",
    max_pages: int = 3,
    api_key: str | None = None,
) -> list[dict]:
    """
    Pulls job postings from The Muse for a given category.

    Args:
        category: job category as defined by The Muse, e.g. "Engineering",
                  "Data Science", "Product Management". See their docs for
                  the full list of valid category names.
        max_pages: how many pages to pull (each page = 1 API call, ~20 jobs/page)
        api_key: optional — only needed if you've registered for higher rate limits

    Returns:
        A list of normalized job posting dicts (same schema as fetch_adzuna.py
        and fetch_remoteok.py).
    """
    all_jobs = []

    for page in range(max_pages):
        params = {
            "category": category,
            "page": page,
        }
        if api_key:
            params["api_key"] = api_key

        response = requests.get(BASE_URL, params=params, timeout=15)

        if response.status_code != 200:
            print(f"[fetch_themuse] Page {page} failed: {response.status_code} — {response.text[:200]}")
            break

        data = response.json()
        results = data.get("results", [])

        if not results:
            break

        for job in results:
            all_jobs.append(_normalize_job(job))

        print(f"[fetch_themuse] Page {page}: pulled {len(results)} postings")

        time.sleep(0.5)

    return all_jobs


def _normalize_job(raw_job: dict) -> dict:
    """
    Converts The Muse's raw job schema into the same internal format
    used by fetch_adzuna.py and fetch_remoteok.py, so cleaner.py can
    merge all three sources without special-casing.
    """
    locations = raw_job.get("locations") or []
    location_str = ", ".join(loc.get("name", "") for loc in locations) or "Not specified"

    company = (raw_job.get("company") or {}).get("name")

    # The Muse nests the actual job description as HTML inside "contents"
    description = raw_job.get("contents")

    return {
        "source": "themuse",
        "id": str(raw_job.get("id")),
        "title": raw_job.get("name"),
        "company": company,
        "location": location_str,
        "description": description,
        "salary_min": None,   # The Muse doesn't provide salary data
        "salary_max": None,
        "url": raw_job.get("refs", {}).get("landing_page"),
        "posted_at": raw_job.get("publication_date"),
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "levels": [lvl.get("name") for lvl in raw_job.get("levels", [])],  # bonus: seniority info
    }


def save_raw_jobs(jobs: list[dict], category: str) -> Path:
    """Saves fetched jobs to data/raw/ as a timestamped JSON file."""
    RAW_DATA_DIR.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    safe_category = category.replace(" ", "_")
    filepath = RAW_DATA_DIR / f"themuse_{safe_category}_{timestamp}.json"

    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(jobs, f, indent=2)

    print(f"[fetch_themuse] Saved {len(jobs)} jobs to {filepath}")
    return filepath


if __name__ == "__main__":
    # Quick manual test run — adjust the category to whatever role you're targeting
    category = "Engineering"
    jobs = fetch_themuse_jobs(category=category, max_pages=2)
    save_raw_jobs(jobs, category)