"""
Automates the full ingestion pipeline on a schedule, so job postings and
the retrieval indexes stay fresh without manually re-running each script.

This is what makes the project genuinely "real-time" rather than a one-time
batch job: postings are re-fetched, cleaned, and re-indexed automatically
every N hours.

Run this as a long-lived background process:
    python -m ingestion.scheduler

Uses APScheduler's BlockingScheduler, which keeps the process alive and
runs jobs on the defined interval until you stop it (Ctrl+C).
"""

import logging
from datetime import datetime, timezone

from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.executors.pool import ThreadPoolExecutor

from ingestion.fetch_adzuna import fetch_adzuna_jobs, save_raw_jobs as save_adzuna_jobs
from ingestion.fetch_remoteok import fetch_remoteok_jobs, save_raw_jobs as save_remoteok_jobs
from ingestion.fetch_themuse import fetch_themuse_jobs, save_raw_jobs as save_themuse_jobs
from ingestion.cleaner import run_cleaning_pipeline
from ingestion.build_index import run_full_index_build

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("scheduler")

# Search terms to pull for each source on every refresh cycle.
# Adjust these to match the roles you're personally targeting.
ADZUNA_QUERIES = ["python developer", "machine learning engineer", "backend engineer"]
REMOTEOK_KEYWORDS = ["python", "backend", "machine learning"]
THEMUSE_CATEGORIES = ["Engineering", "Data Science"]

# How often to refresh, in hours. 4 hours is a reasonable default for a
# portfolio demo — frequent enough to feel "live," not so frequent that
# you burn through free-tier API rate limits.
REFRESH_INTERVAL_HOURS = 4


def run_ingestion_cycle() -> None:
    """
    One full refresh cycle: fetch from all three sources, clean, chunk,
    and rebuild both retrieval indexes. This is the job APScheduler calls
    repeatedly on the defined interval.
    """
    start_time = datetime.now(timezone.utc)
    logger.info("=== Starting ingestion cycle ===")

    try:
        for query in ADZUNA_QUERIES:
            jobs = fetch_adzuna_jobs(query=query, country="us", max_pages=2)
            save_adzuna_jobs(jobs, query)
    except Exception as e:
        logger.error(f"Adzuna fetch failed: {e}")

    try:
        for keyword in REMOTEOK_KEYWORDS:
            jobs = fetch_remoteok_jobs(keyword=keyword)
            save_remoteok_jobs(jobs, keyword)
    except Exception as e:
        logger.error(f"RemoteOK fetch failed: {e}")

    try:
        for category in THEMUSE_CATEGORIES:
            jobs = fetch_themuse_jobs(category=category, max_pages=2)
            save_themuse_jobs(jobs, category)
    except Exception as e:
        logger.error(f"The Muse fetch failed: {e}")

    try:
        run_cleaning_pipeline()
    except Exception as e:
        logger.error(f"Cleaning pipeline failed: {e}")
        return  # no point rebuilding the index on a failed clean

    try:
        run_full_index_build(rebuild=True)
    except Exception as e:
        logger.error(f"Index build failed: {e}")
        return

    elapsed = (datetime.now(timezone.utc) - start_time).total_seconds()
    logger.info(f"=== Ingestion cycle complete in {elapsed:.1f}s ===")


def start_scheduler() -> None:
    """
    Starts the blocking scheduler — runs run_ingestion_cycle() once
    immediately on startup, then every REFRESH_INTERVAL_HOURS after that.
    """
    scheduler = BlockingScheduler(
        executors={"default": ThreadPoolExecutor(max_workers=1)}
    )

    scheduler.add_job(
        run_ingestion_cycle,
        trigger="interval",
        hours=REFRESH_INTERVAL_HOURS,
        next_run_time=datetime.now(timezone.utc),  # run once immediately on startup
        id="ingestion_cycle",
        max_instances=1,  # prevent overlapping runs if one cycle takes longer than expected
    )

    logger.info(f"Scheduler started — refreshing every {REFRESH_INTERVAL_HOURS} hours. "
                f"Press Ctrl+C to stop.")

    try:
        scheduler.start()
    except (KeyboardInterrupt, SystemExit):
        logger.info("Scheduler stopped.")


if __name__ == "__main__":
    start_scheduler()