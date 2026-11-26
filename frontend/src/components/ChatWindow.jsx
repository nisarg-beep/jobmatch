// Main chat interface — sends messages to the agent via POST /chat and
// renders the conversation. This is the primary way users interact with
// the agent's tool-calling (search_jobs, analyze_job_fit) conversationally,
// as opposed to the direct /jobs/search calls used elsewhere.

import { useState, useRef, useEffect } from "react";
import { sendChatMessage } from "../api/client";
import ReactMarkdown from "react-markdown";


export default function ChatWindow({ hasResume = false }) {
  const [messages, setMessages] = useState([
    {
      role: "assistant",
      content:
        "Hi! Upload your resume, then ask me things like \"find me remote python jobs\" or \"how well do I match a senior backend role?\"",
    },
  ]);
  const [input, setInput] = useState("");
  const [isSending, setIsSending] = useState(false);
  const messagesEndRef = useRef(null);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  // The stored resume may load a moment after the chat mounts (we fetch it
  // on login). When it arrives, swap the placeholder greeting for one that
  // reflects what we now know about the user. Only the very first message is
  // touched — once they've started talking, their conversation is theirs.
  useEffect(() => {
    setMessages((prev) => {
      if (prev.length !== 1 || prev[0].role !== "assistant") return prev;

      return [
        {
          role: "assistant",
          content: hasResume
            ? "Hi! I've got your resume on file, so I already know your background — ask me things like \"find me remote python jobs\" or \"how well do I match a senior backend role?\" and I'll answer based on it."
            : "Hi! Upload your resume and I'll remember it on your account — then you can ask things like \"find me remote python jobs\" or \"how well do I match a senior backend role?\" and I'll answer based on it.",
        },
      ];
    });
  }, [hasResume]);

  async function handleSend() {
    const trimmed = input.trim();
    if (!trimmed || isSending) return;

    const userMessage = { role: "user", content: trimmed };
    setMessages((prev) => [...prev, userMessage]);
    setInput("");
    setIsSending(true);

    try {
      const reply = await sendChatMessage(trimmed);
      setMessages((prev) => [...prev, { role: "assistant", content: reply }]);
    } catch (err) {
      const errorText =
        err.response?.data?.detail || "Something went wrong reaching the agent. Try again.";
      setMessages((prev) => [...prev, { role: "assistant", content: errorText, isError: true }]);
    } finally {
      setIsSending(false);
    }
  }

  function handleKeyDown(event) {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      handleSend();
    }
  }

  return (
    <div className="chat-window">
      <div className="chat-window__messages">
        {messages.map((message, index) => (
          <div
            key={index}
            className={`chat-message chat-message--${message.role}${
              message.isError ? " chat-message--error" : ""
            }`}
          >
            <div className="chat-message__bubble">
              {message.role === "assistant" ? (
                <ReactMarkdown>{message.content}</ReactMarkdown>
              ) : (
                message.content
              )}
            </div>
          </div>
        ))}

        {isSending && (
          <div className="chat-message chat-message--assistant">
            <div className="chat-message__bubble chat-message__bubble--typing">
              <span />
              <span />
              <span />
            </div>
          </div>
        )}

        <div ref={messagesEndRef} />
      </div>

      <div className="chat-window__input-row">
        <textarea
          className="chat-window__input"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={handleKeyDown}
          placeholder="Ask about jobs, or how well you match a role…"
          rows={1}
          disabled={isSending}
        />
        <button
          className="chat-window__send-button"
          onClick={handleSend}
          disabled={isSending || !input.trim()}
        >
          Send
        </button>
      </div>
    </div>
  );
}