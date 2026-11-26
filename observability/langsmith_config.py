"""
Centralizes LangSmith observability setup.

LangChain automatically traces every LLM call, tool call, and agent step
to LangSmith IF these three environment variables are set correctly:
    LANGCHAIN_TRACING_V2=true
    LANGCHAIN_API_KEY=<your key>
    LANGCHAIN_PROJECT=<project name>

This file doesn't add tracing itself (that happens automatically via env
vars once they're set) — it validates the setup on startup, gives a clear
status message instead of silent failures/warnings scattered across logs,
and provides a `traceable` decorator for wrapping custom functions (e.g.
resume parsing, gap analysis) as named, inspectable runs in the LangSmith
dashboard, beyond what LangChain auto-traces. 

Import and call `check_observability_status()` once, e.g. in
backend/main.py on startup, so you know at a glance whether tracing is
actually active or silently disabled.
"""

import os

from langsmith import traceable  # re-exported for use elsewhere, e.g. agent/tools.py

from config import LANGCHAIN_API_KEY


def check_observability_status() -> bool:
    """
    Checks whether LangSmith tracing is properly configured, and prints a
    clear one-line status instead of letting misconfiguration show up as
    repeated silent 403 errors buried in request logs.

    Returns:
        True if tracing is active and properly configured, False otherwise.
    """
    tracing_enabled = os.getenv("LANGCHAIN_TRACING_V2", "false").lower() == "true"
    project_name = os.getenv("LANGCHAIN_PROJECT", "default")

    if not tracing_enabled:
        print("[observability] LangSmith tracing is disabled "
              "(LANGCHAIN_TRACING_V2=false). Set it to 'true' and add a "
              "LANGCHAIN_API_KEY in .env to enable it.")
        return False

    if not LANGCHAIN_API_KEY:
        print("[observability] LANGCHAIN_TRACING_V2=true but no "
              "LANGCHAIN_API_KEY found — tracing will fail silently with "
              "403 errors. Add a real key from smith.langchain.com to "
              ".env, or set LANGCHAIN_TRACING_V2=false to disable cleanly.")
        return False

    print(f"[observability] LangSmith tracing active — project: '{project_name}'. "
          f"View traces at https://smith.langchain.com")
    return True


if __name__ == "__main__":
    check_observability_status()