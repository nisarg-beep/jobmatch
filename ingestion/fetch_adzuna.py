"""
Fetches live job postings from the Adzuna API and saves them as raw JSON.

Adzuna docs: https://developer.adzuna.com/overview
Free tier: sign up at https://developer.adzuna.com/ to get your app_id + app_key.
"""

import json
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

from config import ADZUNA_APP_ID, ADZUNA_APP_KEY

BASE_URL = "https://api.adzuna.com/v1/api/jobs/{country}/search/{page}"
RAW_DATA_DIR = Path("data/raw")


def fetch_adzuna_jobs(
    query: str,
    country: str = "us",
    results_per_page: int = 50,
    max_pages: int = 3,
) -> list[dict]:
    """
    Pulls job postings from Adzuna for a given search query.

    Args:
        query: search term, e.g. "python developer", "machine learning engineer"
        country: 2-letter country code Adzuna supports (us, gb, in, etc.)
        results_per_page: how many results per page (Adzuna max is 50)
        max_pages: how many pages to pull (each page = 1 API call)

    Returns:
        A list of normalized job posting dicts.
    """
    if not ADZUNA_APP_ID or not ADZUNA_APP_KEY:
        raise ValueError(
            "Missing ADZUNA_APP_ID / ADZUNA_APP_KEY. "
            "Add them to your .env file before running this script."
        )

    all_jobs = []

    for page in range(1, max_pages + 1):
        url = BASE_URL.format(country=country, page=page)
        params = {
            "app_id": ADZUNA_APP_ID,
            "app_key": ADZUNA_APP_KEY,
            "results_per_page": results_per_page,
            "what": query,
            "content-type": "application/json",
        }

        response = requests.get(url, params=params, timeout=15)

        if response.status_code != 200:
            print(f"[fetch_adzuna] Page {page} failed: {response.status_code} — {response.text[:200]}")
            break

        data = response.json()
        results = data.get("results", [])

        if not results:
            # No more results — stop paginating early
            break

        for job in results:
            all_jobs.append(_normalize_job(job))

        print(f"[fetch_adzuna] Page {page}: pulled {len(results)} postings")

        # Be polite to the API — small delay between pages
        time.sleep(0.5)

    return all_jobs


def _normalize_job(raw_job: dict) -> dict:
    """
    Converts Adzuna's raw job schema into a consistent internal format
    that matches what fetch_remoteok.py and fetch_themuse.py will also produce.
    This shared schema is what cleaner.py and chunker.py will expect downstream.
    """
    return {
        "source": "adzuna",
        "id": str(raw_job.get("id")),
        "title": raw_job.get("title"),
        "company": (raw_job.get("company") or {}).get("display_name"),
        "location": (raw_job.get("location") or {}).get("display_name"),
        "description": raw_job.get("description"),
        "salary_min": raw_job.get("salary_min"),
        "salary_max": raw_job.get("salary_max"),
        "url": raw_job.get("redirect_url"),
        "posted_at": raw_job.get("created"),
        "fetched_at": datetime.now(timezone.utc).isoformat(),
    }


def save_raw_jobs(jobs: list[dict], query: str) -> Path:
    """Saves fetched jobs to data/raw/ as a timestamped JSON file."""
    RAW_DATA_DIR.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    safe_query = query.replace(" ", "_")
    filepath = RAW_DATA_DIR / f"adzuna_{safe_query}_{timestamp}.json"

    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(jobs, f, indent=2)

    print(f"[fetch_adzuna] Saved {len(jobs)} jobs to {filepath}")
    return filepath


if __name__ == "__main__":
    # Quick manual test run — adjust the query to whatever role you're targeting
    query = "python developer"
    jobs = fetch_adzuna_jobs(query=query, country="us", max_pages=2)
    save_raw_jobs(jobs, query)