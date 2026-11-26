"""
Generates embeddings for job posting chunks and user queries using Gemini's
embedding model, via langchain-google-genai.

This module is used in two places:
1. vector_store.py — embeds job chunks when inserting them into Chroma
2. hybrid_search.py — embeds the incoming user query at search time
"""

from langchain_google_genai import GoogleGenerativeAIEmbeddings

from config import EMBEDDING_MODEL, GEMINI_API_KEY

_embeddings_client: GoogleGenerativeAIEmbeddings | None = None


def get_embeddings_client() -> GoogleGenerativeAIEmbeddings:
    """
    Returns a cached GoogleGenerativeAIEmbeddings client.

    Cached (singleton-style) so we don't reinitialize the client on every
    call — LangChain vector stores expect an embeddings object they can
    reuse across many calls.
    """
    global _embeddings_client

    if _embeddings_client is None:
        if not GEMINI_API_KEY:
            raise ValueError(
                "Missing GOOGLE_API_KEY. Add it to your .env file before running this."
            )

        _embeddings_client = GoogleGenerativeAIEmbeddings(
            model=EMBEDDING_MODEL,
            google_api_key=GEMINI_API_KEY,
        )

    return _embeddings_client


def embed_documents(texts: list[str]) -> list[list[float]]:
    """
    Embeds a batch of texts (e.g. job posting chunks) for storage in the
    vector store. Use this at ingestion time, not query time.
    """
    client = get_embeddings_client()
    return client.embed_documents(texts)


def embed_query(text: str) -> list[float]:
    """
    Embeds a single query string (e.g. a user's search question) at
    retrieval time. Gemini's API distinguishes between document embeddings
    and query embeddings internally for better retrieval accuracy, so this
    uses embed_query() rather than embed_documents() with a single item.
    """
    client = get_embeddings_client()
    return client.embed_query(text)


if __name__ == "__main__":
    # Quick manual test
    sample_texts = [
        "Looking for a Python developer with 3+ years of FastAPI experience.",
        "Senior backend engineer needed, strong in distributed systems.",
    ]

    doc_vectors = embed_documents(sample_texts)
    print(f"[embedder] Embedded {len(doc_vectors)} documents, dimension = {len(doc_vectors[0])}")

    query_vector = embed_query("backend engineer with API experience")
    print(f"[embedder] Embedded query, dimension = {len(query_vector)}")