"""
Wraps the AgentExecutor with session-based conversational memory using
RunnableWithMessageHistory.

This is short-term, per-conversation memory — it remembers what was said
earlier in THIS session (e.g. "the Python job you showed me 2 messages ago"),
not long-term facts about the user across different sessions.

Storage here is a simple in-memory dict, which means history resets if the
app restarts. When you're ready to persist across restarts, swap
ChatMessageHistory for SQLChatMessageHistory (same interface, backed by
SQLite/Postgres) — see the commented-out alternative below.
"""

from langchain_community.chat_message_histories import ChatMessageHistory
from langchain_core.chat_history import BaseChatMessageHistory
from langchain_core.runnables.history import RunnableWithMessageHistory

from agent.agent_executor import build_agent_executor

# In-memory store: {session_id: ChatMessageHistory}
# Each browser session / API caller gets its own isolated history here.
_session_store: dict[str, BaseChatMessageHistory] = {}

_agent_with_memory: RunnableWithMessageHistory | None = None


def get_session_history(session_id: str) -> BaseChatMessageHistory:
    """
    Returns the ChatMessageHistory for a given session_id, creating a new
    one if this is the first message in that session.

    --- To persist memory across app restarts, swap this for: ---
    # from langchain_community.chat_message_histories import SQLChatMessageHistory
    # def get_session_history(session_id: str) -> BaseChatMessageHistory:
    #     return SQLChatMessageHistory(
    #         session_id=session_id,
    #         connection="sqlite:///data/processed/chat_history.db",
    #     )
    """
    if session_id not in _session_store:
        _session_store[session_id] = ChatMessageHistory()
    return _session_store[session_id]


def get_agent_with_memory(verbose: bool = False) -> RunnableWithMessageHistory:
    """
    Returns (or builds) the AgentExecutor wrapped with automatic message
    history handling. Every .invoke() call with the same session_id will
    have the past conversation automatically injected as chat_history.
    """
    global _agent_with_memory

    if _agent_with_memory is not None:
        return _agent_with_memory

    executor = build_agent_executor(verbose=verbose)

    _agent_with_memory = RunnableWithMessageHistory(
        executor,
        get_session_history,
        input_messages_key="input",
        history_messages_key="chat_history",
        output_messages_key="output",
    )

    return _agent_with_memory


def clear_session(session_id: str) -> None:
    """Clears the conversation history for a given session — e.g. a 'new chat' button."""
    if session_id in _session_store:
        del _session_store[session_id]
        print(f"[memory] Cleared session history for '{session_id}'")


if __name__ == "__main__":
    agent = get_agent_with_memory(verbose=True)
    session_id = "test_user_123"

    # First turn
    response_1 = agent.invoke(
        {"input": "find me remote senior python backend jobs"},
        config={"configurable": {"session_id": session_id}},
    )
    print("\n[memory] Turn 1 response:", response_1["output"])

    # Second turn — should be able to reference the first turn's results
    response_2 = agent.invoke(
        {"input": "of those, which ones mention Kubernetes?"},
        config={"configurable": {"session_id": session_id}},
    )
    print("\n[memory] Turn 2 response:", response_2["output"])