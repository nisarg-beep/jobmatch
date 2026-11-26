"""
The missing link between chunker.py and the retrieval layer.

Loads the latest chunked job postings and loads them into BOTH indexes:
1. The Chroma vector store (retrieval/vector_store.py) — for semantic search
2. The BM25 keyword index (retrieval/bm25_index.py) — for keyword search

Run this once after chunker.py, and again any time you re-run ingestion
with fresh job postings (e.g. from ingestion/scheduler.py).

Usage:
    python -m ingestion.build_index
"""

from ingestion.chunker import load_latest_cleaned_jobs, chunk_all_jobs, save_chunks
from retrieval.vector_store import add_documents, get_collection_count, delete_collection
from retrieval.bm25_index import build_bm25_index


def run_full_index_build(rebuild: bool = True) -> None:
    """
    Full pipeline: load cleaned jobs -> chunk them -> embed + insert into
    Chroma -> build the BM25 index over the same chunks.

    Args:
        rebuild: if True, wipes the existing Chroma collection first, so
                 re-running this doesn't create duplicate entries every
                 time you re-ingest the same postings. Set False if you're
                 intentionally appending new postings to an existing index.
    """
    print("[build_index] Loading latest cleaned jobs...")
    jobs = load_latest_cleaned_jobs()

    print("[build_index] Chunking postings...")
    documents = chunk_all_jobs(jobs)
    save_chunks(documents)  # keeps chunks_*.json in sync, used by bm25_index's fallback loader

    if rebuild:
        print("[build_index] Rebuild=True — clearing existing vector store collection...")
        try:
            delete_collection()
        except Exception:
            pass  # collection may not exist yet on a first run — safe to ignore

    print(f"[build_index] Embedding and inserting {len(documents)} chunks into Chroma...")
    add_documents(documents)

    print("[build_index] Building BM25 keyword index over the same chunks...")
    build_bm25_index(documents)

    total = get_collection_count()
    print(f"[build_index] Done. Vector store now holds {total} chunks. "
          f"BM25 index built over {len(documents)} chunks.")


if __name__ == "__main__":
    run_full_index_build(rebuild=True)