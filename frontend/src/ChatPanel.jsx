import { useState } from "react";
import { api } from "./api.js";

export default function ChatPanel() {
  const [messages, setMessages] = useState([]);
  const [message, setMessage] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  function newChat() {
    setMessages([]);
    setMessage("");
    setError("");
  }

  async function send(event) {
    event.preventDefault();
    const text = message.trim();
    if (!text || text.length > 500 || loading) return;

    setLoading(true);
    setError("");
    try {
      const data = await api("/chat", {
        method: "POST",
        body: { message: text, history: messages.slice(-6) },
      });
      setMessages((old) => [
        ...old,
        { role: "patient", content: text },
        {
          role: "assistant",
          content: data.answer,
          sources: data.sources || [],
          emergency: !!data.emergency,
        },
      ]);
      setMessage("");
    } catch (e) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  }

  return (
    <section className="panel chat-panel" aria-label="Patient chat">
      <div className="chat-heading">
        <h2>Clinic chat</h2>
        <button type="button" className="link" onClick={newChat} disabled={loading}>New chat</button>
      </div>
      <div className="chat-messages" aria-live="polite">
        {messages.length === 0 && (
          <p className="empty">Ask about clinic timings, procedures, doctors or policy.</p>
        )}
        {messages.map((item, index) => (
          <div className={`chat-message ${item.role}`} key={index}>
            {item.emergency ? (
              <p className="refusal emergency">{item.content}</p>
            ) : (
              <p>{item.content}</p>
            )}
            {item.sources?.length > 0 && (
              <p className="chat-sources">
                Sources: {item.sources.map((source, sourceIndex) => (
                  <span key={source.chunk_id}>
                    {sourceIndex > 0 ? " · " : ""}
                    {source.source} › {source.section}
                  </span>
                ))}
              </p>
            )}
          </div>
        ))}
      </div>
      {error && <p className="refusal" role="alert">{error}</p>}
      <form className="chat-form" onSubmit={send}>
        <label>
          Your question
          <textarea
            value={message}
            onChange={(event) => setMessage(event.target.value)}
            maxLength={500}
            rows={3}
            disabled={loading}
          />
        </label>
        <div className="chat-actions">
          <span className="muted">{message.length}/500</span>
          <button className="primary" type="submit" disabled={loading || !message.trim()}>
            {loading ? "Asking..." : "Send"}
          </button>
        </div>
      </form>
    </section>
  );
}
