"""
Builds the LangChain AgentExecutor — the orchestration layer that decides
which tool to call (search_jobs, parse_resume_text, analyze_job_fit) based
on the user's message, using Gemini's native tool-calling support.

Memory (conversation history) is NOT wired in here — that happens in
memory.py, which wraps this executor with RunnableWithMessageHistory.
Keeping them separate means this file only cares about "what tools exist
and how the agent reasons," not "how history is stored."
"""

from langchain_classic.agents import AgentExecutor, create_tool_calling_agent

from agent.tools import ALL_TOOLS, get_llm
from agent.prompts import AGENT_SYSTEM_PROMPT
from agent.context import resolve_candidate_profile

_agent_executor: AgentExecutor | None = None


def build_agent_executor(verbose: bool = False) -> AgentExecutor:
    """
    Builds (or returns cached) AgentExecutor.

    create_tool_calling_agent wires together the LLM, the tool list, and the
    prompt template — it relies on Gemini's native function-calling support
    (via ChatGoogleGenerativeAI) rather than an older text-parsing approach,
    which is more reliable at correctly deciding when and how to call a tool.
    """
    global _agent_executor

    if _agent_executor is not None:
        return _agent_executor

    llm = get_llm()

    # `.partial()` binds `{candidate_profile}` to a zero-argument callable
    # rather than a fixed string. LangChain invokes it every time the prompt
    # is formatted — i.e. on every model call, including each step of a
    # tool-calling loop — so the agent always sees the profile of the user
    # currently chatting, even though this executor is built only once.
    prompt = AGENT_SYSTEM_PROMPT.partial(candidate_profile=resolve_candidate_profile)

    agent = create_tool_calling_agent(
        llm=llm,
        tools=ALL_TOOLS,
        prompt=prompt,
    )

    _agent_executor = AgentExecutor(
        agent=agent,
        tools=ALL_TOOLS,
        verbose=verbose,          # set True while debugging to see tool-call reasoning
        handle_parsing_errors=True,  # gracefully retry if the LLM's output is malformed
        max_iterations=6,         # safety cap — prevents infinite tool-calling loops
    )

    return _agent_executor


if __name__ == "__main__":
    # Quick manual test — single-turn, no memory (memory.py adds that layer)
    executor = build_agent_executor(verbose=True)

    response = executor.invoke({
        "input": "find me remote senior python backend jobs",
        "chat_history": [],
    })

    print("\n[agent_executor] Final response:")
    print(response["output"])