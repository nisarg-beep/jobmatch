"""
Builds and queries a BM25 keyword search index over job posting chunks.

This is the "exact keyword match" half of hybrid search — it catches things
pure vector similarity can miss, like exact tech names, certifications, or
specific tools (e.g. "Kubernetes", "CFA", "Django") where matching the literal
term matters more than semantic similarity.

Unlike Chroma, BM25Retriever has no built-in disk persistence, so we pickle
the built index to disk ourselves and reload it rather than rebuilding from
scratch on every app restart.
"""

import json
import pickle
from pathlib import Path

from langchain_community.retrievers import BM25Retriever
from langchain_core.documents import Document

PROCESSED_DATA_DIR = Path("data/processed")
BM25_INDEX_PATH = PROCESSED_DATA_DIR / "bm25_index.pkl"

_bm25_retriever: BM25Retriever | None = None


def load_latest_chunks() -> list[Document]:
    """
    Loads the most recently saved chunks_*.json file from chunker.py and
    reconstructs them as LangChain Document objects.
    """
    files = sorted(PROCESSED_DATA_DIR.glob("chunks_*.json"))

    if not files:
        raise FileNotFoundError(
            "No chunk files found in data/processed/. Run chunker.py first."
        )

    latest_file = files[-1]
    with open(latest_file, "r", encoding="utf-8") as f:
        raw_chunks = json.load(f)

    documents = [
        Document(page_content=chunk["page_content"], metadata=chunk["metadata"])
        for chunk in raw_chunks
    ]

    print(f"[bm25_index] Loaded {len(documents)} chunks from {latest_file}")
    return documents


def build_bm25_index(documents: list[Document], k: int = 50) -> BM25Retriever:
    """
    Builds a BM25Retriever from a list of Documents and saves it to disk
    so it doesn't need to be rebuilt on every app restart.
    """
    retriever = BM25Retriever.from_documents(documents)
    retriever.k = k

    PROCESSED_DATA_DIR.mkdir(parents=True, exist_ok=True)
    with open(BM25_INDEX_PATH, "wb") as f:
        pickle.dump(retriever, f)

    print(f"[bm25_index] Built and saved BM25 index over {len(documents)} chunks "
          f"to {BM25_INDEX_PATH}")

    global _bm25_retriever
    _bm25_retriever = retriever

    return retriever


def get_bm25_retriever(k: int = 50) -> BM25Retriever:
    """
    Returns a cached BM25Retriever. Loads from the pickled index on disk if
    available; otherwise rebuilds from the latest chunks file.
    """
    global _bm25_retriever

    if _bm25_retriever is not None:
        return _bm25_retriever

    if BM25_INDEX_PATH.exists():
        with open(BM25_INDEX_PATH, "rb") as f:
            _bm25_retriever = pickle.load(f)
        _bm25_retriever.k = k
        print(f"[bm25_index] Loaded existing BM25 index from {BM25_INDEX_PATH}")
        return _bm25_retriever

    print("[bm25_index] No saved index found — building a new one from latest chunks.")
    documents = load_latest_chunks()
    return build_bm25_index(documents, k=k)


def bm25_search(query: str, k: int = 50) -> list[Document]:
    """Runs a keyword search and returns the top-k matching chunks."""
    retriever = get_bm25_retriever(k=k)
    retriever.k = k
    return retriever.invoke(query)


if __name__ == "__main__":
    # Quick manual test — rebuilds the index fresh from the latest chunks
    documents = load_latest_chunks()
    build_bm25_index(documents, k=50)

    sample_query = "Kubernetes Docker CI/CD experience"
    results = bm25_search(sample_query, k=5)

    print(f"[bm25_index] Top {len(results)} keyword matches for '{sample_query}':")
    for doc in results:
        print(f" - {doc.metadata.get('title')} @ {doc.metadata.get('company')} "
              f"[{doc.metadata.get('section')}]")