"""
POST /chat — the main conversational endpoint. Sends the user's message to
the memory-wrapped agent and returns its reply. This is the endpoint your
React ChatWindow component will call on every message send.

Personalisation happens here: before invoking the agent, we look up the
logged-in user's stored resume and publish it to the request context. The
agent's system prompt picks it up automatically (see agent/context.py), so
the bot answers "for" that candidate without them re-stating their skills.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException

from backend.auth import get_current_user
from backend.models import User
from backend.schemas import ChatRequest, ChatResponse
from backend.dependencies import get_agent
from agent.context import (
    format_profile_block,
    reset_candidate_profile,
    set_candidate_profile,
)

router = APIRouter(tags=["chat"])


@router.post("/", response_model=ChatResponse)
def chat(
    request: ChatRequest,
    user: Annotated[User, Depends(get_current_user)],
    agent=Depends(get_agent),
) -> ChatResponse:
    """
    Sends a message to the agent within the given session. The agent
    automatically has access to prior turns in this session via
    RunnableWithMessageHistory (see agent/memory.py) — the frontend only
    needs to send the new message, not the full conversation history.

    Note the two separate scopes at play:
      - `user`  → identity. Which stored resume to personalise with.
      - `session_id` → conversation. Which chat history to continue.
    A user can start a new conversation (new session_id) and the agent
    still knows their resume, skills, and seniority.
    """
    # Build the profile block from the user's stored resume, if any.
    profile = user.resume_profile
    profile_text = format_profile_block(profile.to_profile_dict()) if profile else None

    # Publish it to the request context so the prompt template can read it.
    # The reset in `finally` guarantees the value can't leak into another
    # request handled by the same worker thread.
    context_token = set_candidate_profile(profile_text)

    try:
        response = agent.invoke(
            {"input": request.message},
            config={"configurable": {"session_id": request.session_id}},
        )
    except Exception as e:
        # Catch-all: agent/tool errors (e.g. Gemini API hiccup, malformed
        # tool output) shouldn't crash the server — surface a clean 500
        # instead of an unhandled stack trace leaking to the client.
        raise HTTPException(status_code=500, detail=f"Agent error: {str(e)}")
    finally:
        reset_candidate_profile(context_token)

    output = response["output"]

    # LangChain 1.0 can return output as a list of content blocks instead of
    # a plain string — normalize either shape into plain text.
    if isinstance(output, list):
        reply_text = "".join(
            block.get("text", "") for block in output if isinstance(block, dict)
        )
    else:
        reply_text = output

    return ChatResponse(reply=reply_text, has_resume=profile is not None)
