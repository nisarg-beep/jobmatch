"""
Reranks the top candidates from hybrid_search.py using a local cross-encoder
model (BAAI/bge-reranker-base via sentence-transformers).

Recap of why this step exists: hybrid_search gives you a fast, rough top-50
using vector + keyword search, each scored independently against the query.
A cross-encoder instead reads the query and each candidate document TOGETHER,
as a single input, letting the model directly reason about how well they
actually match. This is slower (so it only runs on the top-50, not the full
dataset) but meaningfully more accurate — it's the step that turns "roughly
related" results into "the actually best" ones.

IMPORTANT: since each job posting is split into multiple chunks (overview,
requirements, skills, etc. — see chunker.py), the same job_id can appear
multiple times among the candidates. Without deduplication, one job could
occupy several slots in the final top-N that should go to different
postings. rerank() dedupes by job_id, keeping each job's highest-scoring
chunk, before truncating to top_n.
"""

from sentence_transformers import CrossEncoder

from config import RERANKER_MODEL

_reranker_model: CrossEncoder | None = None


def get_reranker_model() -> CrossEncoder:
    """
    Returns a cached CrossEncoder model instance. Loaded once and reused —
    loading the model from disk/HuggingFace on every call would be slow.
    """
    global _reranker_model

    if _reranker_model is None:
        print(f"[reranker] Loading local cross-encoder model: {RERANKER_MODEL} "
              f"(first run downloads it — may take a moment)")
        _reranker_model = CrossEncoder(RERANKER_MODEL)

    return _reranker_model


def rerank(query: str, documents: list, top_n: int = 10) -> list:
    """
    Reranks a list of LangChain Documents against the query using the
    local cross-encoder, deduplicates by job_id (keeping each job's best
    chunk), and returns the top_n best-matching UNIQUE jobs.

    Args:
        query: the user's search query
        documents: candidate Documents from hybrid_search.py (typically top-50)
        top_n: how many top unique jobs to keep after reranking

    Returns:
        A list of Documents, one per unique job_id, sorted best-to-worst,
        truncated to top_n.
    """
    if not documents:
        return []

    model = get_reranker_model()

    # CrossEncoder expects (query, document_text) pairs
    pairs = [(query, doc.page_content) for doc in documents]
    scores = model.predict(pairs)

    # Attach the score to each document's metadata before sorting/deduping,
    # so the score is visible downstream (e.g. displayed in the UI, or
    # logged for eval).
    scored_documents = []
    for doc, score in zip(documents, scores):
        doc.metadata["rerank_score"] = float(score)
        scored_documents.append(doc)

    scored_documents.sort(key=lambda d: d.metadata["rerank_score"], reverse=True)

    # Deduplicate by job_id — keep only the first (i.e. highest-scoring,
    # since the list is already sorted) chunk seen per job.
    seen_job_ids = set()
    deduped_documents = []

    for doc in scored_documents:
        job_id = doc.metadata.get("job_id")

        # Fall back to keeping documents with no job_id (shouldn't normally
        # happen, but don't silently drop them if it does).
        if job_id is not None:
            if job_id in seen_job_ids:
                continue
            seen_job_ids.add(job_id)

        deduped_documents.append(doc)

    return deduped_documents[:top_n]


if __name__ == "__main__":
    from retrieval.hybrid_search import hybrid_search

    sample_query = "remote senior python backend developer with Kubernetes"

    # Step 1: fast, rough retrieval (top 50 candidates)
    candidates = hybrid_search(sample_query, k=50)
    print(f"[reranker] Got {len(candidates)} candidates from hybrid search")

    # Step 2: careful reranking + dedup (top 10 final unique results)
    final_results = rerank(sample_query, candidates, top_n=10)

    print(f"[reranker] Top {len(final_results)} unique results after reranking:")
    for i, doc in enumerate(final_results, 1):
        print(f"{i}. {doc.metadata.get('title')} @ {doc.metadata.get('company')} "
              f"(score={doc.metadata['rerank_score']:.4f})")