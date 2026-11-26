"""
FastAPI application entrypoint. Run with:
    uvicorn backend.main:app --reload

Interactive API docs available at http://localhost:8000/docs once running.
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.database import init_db
from backend.routers import auth, chat, jobs, resume


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Startup/shutdown hook.

    Creating the tables here (rather than at import time) means the database
    is ready before the first request arrives, and it works no matter how
    the app is launched — uvicorn, a test runner, or a script.
    """
    init_db()
    yield


app = FastAPI(
    title="JobMatch AI",
    description="Real-time job matching and resume-fit agent powered by "
                 "hybrid RAG retrieval, cross-encoder reranking, and Gemini.",
    version="0.2.0",
    lifespan=lifespan,
)

# React (Vite) runs on a different port than FastAPI during local dev,
# so the browser blocks requests between them unless CORS explicitly
# allows it. Add your deployed frontend's URL here too once you deploy.
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",   # Vite dev server default port
        "http://127.0.0.1:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    # "Authorization" is what carries the JWT on authenticated requests.
    allow_headers=["*"],
)

app.include_router(auth.router, prefix="/auth")
app.include_router(chat.router, prefix="/chat")
app.include_router(resume.router, prefix="/resume")
app.include_router(jobs.router, prefix="/jobs")


@app.get("/health", tags=["health"])
def health_check():
    """Simple liveness check — useful for confirming the server is up,
    and handy later if you deploy this and need a health-check endpoint."""
    return {"status": "ok"}
