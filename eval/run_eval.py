"""
Measures retrieval quality — this is the file that produces your actual
resume metric (e.g. "improved precision@10 from X% to Y%").

Compares two pipelines against a hand-labeled set of (query, relevant job
IDs) pairs:
  1. BASELINE  — plain vector similarity search only
  2. FULL      — hybrid search (vector + BM25) + cross-encoder reranking

Usage:
    # Step 1: build your labeled test set (run this first, repeatedly,
    # for each query you want to add to eval/labeled_set.json)
    python -m eval.run_eval --label "remote senior python backend developer"

    # Step 2: once labeled_set.json has entries, run the actual evaluation
    python -m eval.run_eval
"""

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

from retrieval.vector_store import similarity_search
from retrieval.hybrid_search import hybrid_search
from retrieval.reranker import rerank

EVAL_DIR = Path(__file__).parent
LABELED_SET_PATH = EVAL_DIR / "labeled_set.json"
RESULTS_DIR = EVAL_DIR / "results"

TOP_K = 10  # the "@10" in precision@10 / recall@10


# ---------------------------------------------------------------------------
# Step 1: helper to build the labeled test set from your own real data
# ---------------------------------------------------------------------------

def label_query_interactively(query: str) -> None:
    """
    Runs the full pipeline for a query, prints the top candidates with
    their job_id, and lets you mark which ones are actually relevant.
    The result is appended to labeled_set.json.

    Do this for ~15-20 different realistic queries to build a solid eval set.
    """
    candidates = hybrid_search(query, k=50)
    top_results = rerank(query, candidates, top_n=20)

    print(f"\nTop 20 candidates for: '{query}'\n")
    for i, doc in enumerate(top_results, 1):
        print(f"{i:2d}. [{doc.metadata.get('job_id')}] "
              f"{doc.metadata.get('title')} @ {doc.metadata.get('company')}")

    print("\nEnter the numbers of the results that are ACTUALLY relevant to "
          "this query, comma-separated (e.g. 1,3,4). Leave blank if none.")
    raw_input = input("Relevant result numbers: ").strip()

    if not raw_input:
        relevant_job_ids = []
    else:
        indices = [int(x.strip()) for x in raw_input.split(",") if x.strip()]
        relevant_job_ids = [
            top_results[i - 1].metadata.get("job_id")
            for i in indices
            if 1 <= i <= len(top_results)
        ]

    entry = {"query": query, "relevant_job_ids": relevant_job_ids}

    labeled_set = _load_labeled_set()
    labeled_set.append(entry)
    _save_labeled_set(labeled_set)

    print(f"\nSaved: {len(relevant_job_ids)} relevant job(s) for '{query}' "
          f"-> {LABELED_SET_PATH}")


def _load_labeled_set() -> list[dict]:
    if not LABELED_SET_PATH.exists():
        return []
    with open(LABELED_SET_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def _save_labeled_set(labeled_set: list[dict]) -> None:
    with open(LABELED_SET_PATH, "w", encoding="utf-8") as f:
        json.dump(labeled_set, f, indent=2)


# ---------------------------------------------------------------------------
# Step 2: the actual evaluation — precision@k and recall@k
# ---------------------------------------------------------------------------

def precision_at_k(retrieved_ids: list[str], relevant_ids: set[str], k: int) -> float:
    """Of the top-k retrieved results, what fraction are actually relevant?"""
    top_k = retrieved_ids[:k]
    if not top_k:
        return 0.0
    hits = sum(1 for job_id in top_k if job_id in relevant_ids)
    return hits / len(top_k)


def recall_at_k(retrieved_ids: list[str], relevant_ids: set[str], k: int) -> float:
    """Of all the actually relevant results, what fraction did we find in the top-k?"""
    if not relevant_ids:
        return 0.0
    top_k = retrieved_ids[:k]
    hits = sum(1 for job_id in top_k if job_id in relevant_ids)
    return hits / len(relevant_ids)


def run_baseline_pipeline(query: str, k: int) -> list[str]:
    """
    Plain vector similarity search only — no BM25, no reranking.

    Pulls more than k candidates first (k * 5), then deduplicates by
    job_id (since a single job posting can produce multiple chunks —
    see chunker.py), keeping the first (highest-similarity) occurrence
    of each job, before truncating to the final k. This matches how
    run_full_pipeline already dedupes via reranker.py, so both pipelines
    are compared fairly — without this, a job with several matching
    chunks could unfairly inflate baseline's precision/recall by
    occupying multiple slots in its own top-k.
    """
    raw_results = similarity_search(query, k=k * 5)

    seen_job_ids = set()
    deduped_ids = []

    for doc in raw_results:
        job_id = doc.metadata.get("job_id")
        if job_id in seen_job_ids:
            continue
        seen_job_ids.add(job_id)
        deduped_ids.append(job_id)

    return deduped_ids[:k]


def run_full_pipeline(query: str, k: int) -> list[str]:
    """Hybrid search (vector + BM25) followed by cross-encoder reranking."""
    candidates = hybrid_search(query, k=50)
    top_results = rerank(query, candidates, top_n=k)
    return [doc.metadata.get("job_id") for doc in top_results]


def evaluate_pipeline(pipeline_fn, labeled_set: list[dict], k: int) -> dict:
    """Runs a retrieval pipeline over every labeled query and averages the scores."""
    precisions, recalls = [], []

    for entry in labeled_set:
        query = entry["query"]
        relevant_ids = set(entry["relevant_job_ids"])

        retrieved_ids = pipeline_fn(query, k)

        precisions.append(precision_at_k(retrieved_ids, relevant_ids, k))
        recalls.append(recall_at_k(retrieved_ids, relevant_ids, k))

    return {
        "precision_at_k": sum(precisions) / len(precisions) if precisions else 0.0,
        "recall_at_k": sum(recalls) / len(recalls) if recalls else 0.0,
        "num_queries": len(labeled_set),
    }


def run_full_evaluation(k: int = TOP_K) -> None:
    labeled_set = _load_labeled_set()

    if not labeled_set:
        print(f"No labeled queries found in {LABELED_SET_PATH}. "
              f"Run with --label \"your query\" first to build the eval set.")
        return

    print(f"Evaluating over {len(labeled_set)} labeled queries (k={k})...\n")

    baseline_results = evaluate_pipeline(run_baseline_pipeline, labeled_set, k)
    full_results = evaluate_pipeline(run_full_pipeline, labeled_set, k)

    print("=" * 60)
    print(f"{'Metric':<20}{'Baseline (vector only)':<25}{'Full (hybrid+rerank)'}")
    print("=" * 60)
    print(f"{'Precision@' + str(k):<20}"
          f"{baseline_results['precision_at_k']:.1%}".ljust(45)
          + f"{full_results['precision_at_k']:.1%}")
    print(f"{'Recall@' + str(k):<20}"
          f"{baseline_results['recall_at_k']:.1%}".ljust(45)
          + f"{full_results['recall_at_k']:.1%}")
    print("=" * 60)

    improvement = (
        (full_results["precision_at_k"] - baseline_results["precision_at_k"])
        / baseline_results["precision_at_k"] * 100
        if baseline_results["precision_at_k"] > 0 else 0.0
    )
    print(f"\nPrecision@{k} improved by {improvement:.1f}% relative to baseline vector search.")

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    results_path = RESULTS_DIR / f"eval_results_{timestamp}.json"

    with open(results_path, "w", encoding="utf-8") as f:
        json.dump({
            "k": k,
            "num_queries": len(labeled_set),
            "baseline": baseline_results,
            "full_pipeline": full_results,
            "precision_improvement_pct": improvement,
        }, f, indent=2)

    print(f"\nFull results saved to {results_path}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--label", type=str, help="Add a labeled query interactively")
    parser.add_argument("--k", type=int, default=TOP_K, help="Cutoff for precision@k / recall@k")
    args = parser.parse_args()

    if args.label:
        label_query_interactively(args.label)
    else:
        run_full_evaluation(k=args.k)