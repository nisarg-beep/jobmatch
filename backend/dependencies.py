"""
Shared setup used across backend routers — loading the agent, resume parser,
etc. Centralizing this here means each router file just imports what it
needs rather than re-initializing things (e.g. re-loading the LLM client)
on every request.

FastAPI's dependency injection system (the `Depends(...)` pattern) calls
these functions automatically when a route declares them as a parameter.
"""

from agent.memory import get_agent_with_memory
from agent.tools import get_llm


def get_agent():
    """
    FastAPI dependency that provides the memory-wrapped agent executor.
    Used in routers/chat.py.

    Usage in a route:
        @router.post("/")
        def chat(request: ChatRequest, agent = Depends(get_agent)):
            ...
    """
    return get_agent_with_memory(verbose=False)


def get_llm_client():
    """
    FastAPI dependency providing the shared Gemini LLM client, for routes
    that need direct LLM access without going through the full agent
    (e.g. resume.py calling parse_resume_text logic directly).
    """
    return get_llm()