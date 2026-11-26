"""
Combines vector search (semantic) and BM25 search (keyword) into a single
hybrid retriever using Reciprocal Rank Fusion (RRF).

RRF works like this: instead of trying to compare two different scoring
scales directly (cosine similarity vs BM25 score — not comparable numbers),
each retriever just ranks its results 1st, 2nd, 3rd, etc. RRF then combines
the *ranks* using the formula:

    score(doc) = sum over each retriever of  1 / (k + rank_in_that_retriever)

where k is a small constant (60 is the standard default from the original
RRF paper) that dampens the impact of very low ranks. A document that shows
up near the top of BOTH retrievers ends up with the highest fused score.

"""

from langchain_classic.retrievers import EnsembleRetriever

from retrieval.vector_store import get_vector_store
from retrieval.bm25_index import get_bm25_retriever

_hybrid_retriever: EnsembleRetriever | None = None


def get_hybrid_retriever(
    k: int = 50,
    vector_weight: float = 0.5,
    bm25_weight: float = 0.5,
) -> EnsembleRetriever:
    """
    Builds (or returns cached) EnsembleRetriever combining vector search
    and BM25 search via Reciprocal Rank Fusion.

    Args:
        k: how many results each underlying retriever should consider
        vector_weight: relative weight given to the semantic retriever
        bm25_weight: relative weight given to the keyword retriever
                     (vector_weight + bm25_weight should sum to 1.0)
    """
    global _hybrid_retriever

    if _hybrid_retriever is not None:
        return _hybrid_retriever

    vector_store = get_vector_store()
    vector_retriever = vector_store.as_retriever(search_kwargs={"k": k})

    bm25_retriever = get_bm25_retriever(k=k)

    _hybrid_retriever = EnsembleRetriever(
        retrievers=[vector_retriever, bm25_retriever],
        weights=[vector_weight, bm25_weight],
    )

    print(f"[hybrid_search] Built hybrid retriever "
          f"(vector_weight={vector_weight}, bm25_weight={bm25_weight}, k={k})")

    return _hybrid_retriever


def hybrid_search(query: str, k: int = 50) -> list:
    """
    Runs the fused hybrid search and returns the top-k combined results.
    This is the function that feeds into reranker.py next — these results
    are the "top 50 rough candidates" the reranker will then carefully
    re-score.
    """
    retriever = get_hybrid_retriever(k=k)
    results = retriever.invoke(query)
    return results


if __name__ == "__main__":
    sample_query = "remote senior python backend developer with Kubernetes"
    results = hybrid_search(sample_query, k=10)

    print(f"[hybrid_search] Top {len(results)} fused results for '{sample_query}':")
    for i, doc in enumerate(results, 1):
        print(f"{i}. {doc.metadata.get('title')} @ {doc.metadata.get('company')} "
              f"[{doc.metadata.get('section')}]")