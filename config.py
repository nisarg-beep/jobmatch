"""
Central config — loads environment variables and defines shared constants.
Import from here anywhere in the project instead of calling os.getenv() repeatedly.
"""
import os
import secrets
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

# Project root — used to build absolute paths (DB file, generated secret file)
BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"

# --- API keys ---
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
COHERE_API_KEY = os.getenv("COHERE_API_KEY")
ADZUNA_APP_ID = os.getenv("ADZUNA_APP_ID")
ADZUNA_APP_KEY = os.getenv("ADZUNA_APP_KEY")
LANGCHAIN_API_KEY = os.getenv("LANGCHAIN_API_KEY")

# --- Model settings ---
EMBEDDING_MODEL = "models/gemini-embedding-001"   # local embedding model
RERANKER_MODEL = "BAAI/bge-reranker-base"     # local cross-encoder reranker
LLM_MODEL = "gemini-3.5-flash"                     # swap for your preferred LLM

# --- Retrieval settings ---
TOP_K_INITIAL_RETRIEVAL = 50   # candidates pulled by fast hybrid search
TOP_N_AFTER_RERANK = 10        # final results kept after reranking

# --- Vector store ---
VECTOR_DB_PATH = "data/processed/chroma_db"
COLLECTION_NAME = "job_postings"


# --- Auth / users ---
# Secret used to sign JWT access tokens. Prefer setting JWT_SECRET_KEY in .env.
# If it isn't set, we generate one once and cache it on disk so that issued
# tokens stay valid across server restarts (a random per-process secret would
# silently log every user out each time the app boots).
JWT_ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_DAYS = int(os.getenv("ACCESS_TOKEN_EXPIRE_DAYS", "7"))

# --- Database ---
# SQLAlchemy URL for user accounts + stored resumes. SQLite by default so
# there's no external service to run; point DATABASE_URL at Postgres later
# and the ORM layer keeps working unchanged.
DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{DATA_DIR / 'app.db'}")


def _persisted_secret() -> str:
    """
    Returns the JWT secret, generating and caching one on first run.

    Reading the order matters: an env var always wins, then a previously
    generated secret file, and only then do we mint a brand new one.
    """
    env_value = os.getenv("JWT_SECRET_KEY")
    if env_value:
        return env_value

    secret_file = DATA_DIR / ".jwt_secret"
    if secret_file.exists():
        return secret_file.read_text().strip()

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    new_secret = secrets.token_urlsafe(48)
    secret_file.write_text(new_secret)
    # Restrict to owner-only read/write — it's a signing key.
    secret_file.chmod(0o600)
    return new_secret


JWT_SECRET_KEY = _persisted_secret()
