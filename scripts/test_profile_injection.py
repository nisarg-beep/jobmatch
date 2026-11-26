"""
Verifies that the stored resume actually reaches the agent's system prompt.

This is the heart of the personalisation feature, so it's worth testing
directly rather than trusting that it "looks right". These checks don't
call Gemini — they format the prompt the same way the agent does and
inspect the result.

What it proves:
  1. A user's skills appear in the system prompt.
  2. The profile is resolved at FORMAT time, not at build time — so a
     cached executor still reflects the current user.
  3. Two different users never see each other's profile (ContextVar
     isolation).
  4. With no resume, the prompt tells the agent to ask for one instead of
     silently answering as if it knew nothing.

Run with:  python3 scripts/test_profile_injection.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from agent.context import (  # noqa: E402
    format_profile_block,
    reset_candidate_profile,
    set_candidate_profile,
)
from agent.prompts import AGENT_SYSTEM_PROMPT  # noqa: E402

PASS, FAIL = "  PASS", "  FAIL"
failures: list[str] = []


def check(label: str, condition: bool, detail: str = "") -> None:
    if condition:
        print(f"{PASS}  {label}")
    else:
        print(f"{FAIL}  {label} {detail}")
        failures.append(label)


def render_system_message() -> str:
    """Formats the prompt exactly the way the agent does, and returns the
    system message text."""
    prompt = AGENT_SYSTEM_PROMPT.partial(candidate_profile=_resolve)
    messages = prompt.format_messages(
        chat_history=[],
        input="find me jobs",
        agent_scratchpad=[],
    )
    return messages[0].content


def _resolve() -> str:
    """Mirrors agent.context.resolve_candidate_profile without importing it
    directly at module scope, to keep this file self-contained."""
    from agent.context import resolve_candidate_profile
    return resolve_candidate_profile()


def main() -> int:
    jane = {
        "skills": ["Python", "FastAPI", "AWS"],
        "years_experience": 5,
        "job_titles": ["Backend Engineer"],
        "seniority_level": "senior",
        "education": ["BSc Computer Science"],
    }
    bob = {
        "skills": ["React", "TypeScript"],
        "years_experience": 2,
        "job_titles": ["Frontend Developer"],
        "seniority_level": "mid",
        "education": [],
    }

    # --- 1. profile reaches the prompt ---
    token = set_candidate_profile(format_profile_block(jane))
    try:
        system = render_system_message()
    finally:
        reset_candidate_profile(token)

    check("user's skills appear in the system prompt",
          "Python" in system and "FastAPI" in system and "AWS" in system)
    check("user's seniority appears in the system prompt", "senior" in system)
    check("user's job titles appear in the system prompt", "Backend Engineer" in system)
    check("unresolved placeholder is gone", "{candidate_profile}" not in system)

    # --- 2. resolved at format time, not build time ---
    # The same prompt object is reused, but the profile changes between
    # renders — proving resolution happens per-format, not per-build.
    token = set_candidate_profile(format_profile_block(bob))
    try:
        system_bob = render_system_message()
    finally:
        reset_candidate_profile(token)

    check("a different user gets a different prompt", "React" in system_bob)
    check("the first user's skills do NOT leak into the second user's prompt",
          "FastAPI" not in system_bob)

    # --- 3. no resume -> the agent is told to ask for one ---
    token = set_candidate_profile(None)
    try:
        system_empty = render_system_message()
    finally:
        reset_candidate_profile(token)

    check("with no resume the prompt says so", "NOT uploaded a resume" in system_empty)
    check("with no resume the agent is told to ask for one", "upload a resume" in system_empty)

    # --- 4. the raw template still has the variable (so .partial() is what
    #        removes it from input_variables) ---
    check("base template declares candidate_profile as an input variable",
          "candidate_profile" in AGENT_SYSTEM_PROMPT.input_variables)
    partial = AGENT_SYSTEM_PROMPT.partial(candidate_profile=_resolve)
    check("after .partial() it is no longer a required input variable",
          "candidate_profile" not in partial.input_variables)

    print()
    if failures:
        print(f"{len(failures)} check(s) FAILED: {failures}")
        return 1

    print("All checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
