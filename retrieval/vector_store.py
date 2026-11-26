"""
Sets up and manages the Chroma vector store for job posting chunks.

Uses the Gemini embeddings client from embedder.py (GoogleGenerativeAIEmbeddings
is itself a LangChain-compatible Embeddings object, so it plugs directly into
Chroma's embedding_function param).
"""

import time
from pathlib import Path

from langchain_chroma import Chroma
from langchain_core.documents import Document
from google.api_core.exceptions import ResourceExhausted

from config import VECTOR_DB_PATH, COLLECTION_NAME
from retrieval.embedder import get_embeddings_client

_vector_store: Chroma | None = None


def get_vector_store() -> Chroma:
    """
    Returns a cached Chroma vector store instance, backed by a local
    on-disk database at VECTOR_DB_PATH (persists across script runs —
    you don't need to re-embed everything every time you restart).
    """
    global _vector_store

    if _vector_store is None:
        Path(VECTOR_DB_PATH).mkdir(parents=True, exist_ok=True)

        _vector_store = Chroma(
            collection_name=COLLECTION_NAME,
            embedding_function=get_embeddings_client(),
            persist_directory=VECTOR_DB_PATH,
        )

    return _vector_store


def add_documents(
    documents: list[Document],
    batch_size: int = 10,
    delay_seconds: float = 8.0,
    max_retries: int = 5,
) -> list[str]:
    """
    Embeds and inserts a list of Documents (job chunks from chunker.py) into
    the vector store.

    Batches are kept small (10 by default) and paced with a delay between
    each one, to stay under Gemini's free-tier rate limit (100 embedding
    requests/minute). If a batch still hits a 429 rate-limit error, it
    retries with exponential backoff rather than crashing the whole run.
    """
    store = get_vector_store()
    all_ids = []
    total_batches = (len(documents) + batch_size - 1) // batch_size

    for i in range(0, len(documents), batch_size):
        batch = documents[i : i + batch_size]
        batch_num = i // batch_size + 1

        for attempt in range(1, max_retries + 1):
            try:
                ids = store.add_documents(batch)
                all_ids.extend(ids)
                print(f"[vector_store] Batch {batch_num}/{total_batches} "
                      f"inserted ({len(all_ids)}/{len(documents)} total)")
                break
            except ResourceExhausted as e:
                if attempt == max_retries:
                    print(f"[vector_store] Batch {batch_num} failed after "
                          f"{max_retries} attempts — giving up on this batch: {e}")
                    raise
                wait = delay_seconds * (2 ** (attempt - 1))  # exponential backoff
                print(f"[vector_store] Rate limited on batch {batch_num} "
                      f"(attempt {attempt}/{max_retries}) — waiting {wait:.0f}s before retry...")
                time.sleep(wait)

        # Pace ourselves even on success, so we don't slam straight into
        # the next rate-limit window.
        if i + batch_size < len(documents):
            time.sleep(delay_seconds)

    return all_ids


def similarity_search(query: str, k: int = 50) -> list[Document]:
    """
    Runs a pure vector similarity search — the "fast, rough" first-stage
    retrieval step described earlier. Returns the top-k most semantically
    similar chunks to the query.
    """
    store = get_vector_store()
    return store.similarity_search(query, k=k)


def similarity_search_with_scores(query: str, k: int = 50) -> list[tuple[Document, float]]:
    """
    Same as similarity_search, but also returns the similarity score for
    each result — useful for debugging and for the eval harness later.
    """
    store = get_vector_store()
    return store.similarity_search_with_score(query, k=k)


def get_collection_count() -> int:
    """Returns how many chunks are currently stored — useful sanity check."""
    store = get_vector_store()
    return store._collection.count()


def delete_collection() -> None:
    """
    Wipes the entire collection. Useful during development when you want
    to re-run ingestion from scratch without duplicate entries piling up.
    """
    store = get_vector_store()
    store.delete_collection()
    global _vector_store
    _vector_store = None
    print("[vector_store] Collection deleted.")


if __name__ == "__main__":
    from retrieval.embedder import embed_query  # noqa: F401 (import check only)

    print(f"[vector_store] Current chunk count: {get_collection_count()}")

    sample_query = "remote python backend developer"
    results = similarity_search(sample_query, k=5)

    print(f"[vector_store] Top {len(results)} results for '{sample_query}':")
    for doc in results:
        print(f" - {doc.metadata.get('title')} @ {doc.metadata.get('company')} "
              f"[{doc.metadata.get('section')}]")