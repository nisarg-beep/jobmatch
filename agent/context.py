"""
Request-scoped context for the current candidate's profile.

This module is the bridge between "the user's stored resume" and "the agent's
system prompt". The problem it solves: the agent executor is built once and
cached for the whole process (see agent/agent_executor.py), but the profile
changes per request. We can't bake the profile into the executor at build
time, and we don't want to rebuild the executor on every message.

The solution is a `ContextVar` — a piece of state scoped to the current
request. The chat route sets it before invoking the agent; the prompt
template reads it when formatting. Because the prompt is formatted on every
single model call (including each step of a tool-calling loop), the agent
always sees the profile of whoever is currently talking to it.

`ContextVar` is the right tool here rather than a global or a parameter
because it's automatically isolated per request — two users chatting at the
same time can't see each other's profiles.
"""

from contextvars import ContextVar
from typing import Any

# Holds the formatted profile text (a string) for the current request.
# None means "no profile for this request".
_candidate_profile: ContextVar[str | None] = ContextVar(
    "candidate_profile",
    default=None,
)


def set_candidate_profile(profile: str | None) -> Any:
    """
    Sets the profile for the current request and returns a reset token.

    Always call this in a try/finally with `reset_candidate_profile(token)`
    so the value never leaks into an unrelated request handled by the same
    worker thread.
    """
    return _candidate_profile.set(profile)


def reset_candidate_profile(token: Any) -> None:
    """Restores the previous profile value (see `set_candidate_profile`)."""
    _candidate_profile.reset(token)


def get_candidate_profile() -> str | None:
    """Returns the profile text for the current request, or None."""
    return _candidate_profile.get()


def resolve_candidate_profile() -> str:
    """
    The callable the prompt template uses to fill in `{candidate_profile}`.

    LangChain supports zero-argument callables as prompt partial variables
    and invokes them at format time — so this returns the profile of
    whoever is currently chatting, not whoever was chatting when the
    executor was built.

    Returning a friendly "no resume" instruction instead of an empty string
    matters: the agent should proactively ask for a resume rather than
    answering generic questions as if it knew nothing about the user.
    """
    profile = get_candidate_profile()
    if profile:
        return profile

    return (
        "The user has NOT uploaded a resume yet, so you know nothing about "
        "their background. If their question depends on their skills, "
        "experience, or seniority, ask them to upload a resume first "
        "(they can do that from the sidebar) and suggest a specific query "
        "once it's parsed. For general questions (how job searching works, "
        "how to write a cover letter), answer normally without pretending "
        "to know their profile."
    )


def format_profile_block(profile: dict | None) -> str:
    """
    Renders a parsed resume profile into a compact text block for the prompt.

    Kept deliberately short and factual — it's prepended to every system
    prompt, so every token here is paid for on every single message. The
    goal is to give the agent exactly what it needs (skills, years, titles,
    seniority) and nothing more.
    """
    if not profile:
        return ""

    skills = profile.get("skills") or []
    titles = profile.get("job_titles") or []
    education = profile.get("education") or []
    years = profile.get("years_experience")
    seniority = profile.get("seniority_level") or "unclear"

    lines = [
        "The candidate's stored resume profile (from their uploaded resume):",
        f"- Seniority level: {seniority}",
    ]

    if years is not None:
        lines.append(f"- Years of experience: {years}")
    if skills:
        lines.append(f"- Skills: {', '.join(skills)}")
    if titles:
        lines.append(f"- Past job titles: {', '.join(titles)}")
    if education:
        lines.append(f"- Education: {', '.join(education)}")

    lines.append(
        "Use this to tailor your answers automatically — match job titles and "
        "roles to their seniority, call out their strongest skills, and "
        "prioritise postings that fit them. Never ask them to repeat "
        "information that is already here. If you need details this profile "
        "doesn't contain, ask specifically for that."
    )

    return "\n".join(lines)
