import { useState } from "react";
import { api } from "./api.js";

export default function SearchDebug() {
  const [query, setQuery] = useState("");
  const [results, setResults] = useState(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  async function search(event) {
    event.preventDefault();
    if (!query.trim()) return;
    setLoading(true);
    setError("");
    try {
      setResults(await api("/staff/search-debug", { params: { q: query.trim() } }));
    } catch (e) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  }

  function column(title, rows) {
    return (
      <div className="search-column">
        <h3>{title}</h3>
        {(rows || []).map((row) => (
          <article className="search-result" key={`${title}-${row.chunk_id}`}>
            <strong>{row.rank}. {row.source} › {row.section}</strong>
            {row.score != null && <span className="muted"> Score: {Number(row.score).toFixed(3)}</span>}
            <p>{row.text}</p>
          </article>
        ))}
      </div>
    );
  }

  return (
    <section className="panel wide" aria-label="RAG search debug">
      <h2>Search debug</h2>
      <form onSubmit={search}>
        <label>
          Question
          <input value={query} onChange={(event) => setQuery(event.target.value)} />
        </label>
        <button className="primary" type="submit" disabled={loading || !query.trim()}>
          {loading ? "Searching..." : "Search"}
        </button>
      </form>
      {error && <p className="refusal" role="alert">{error}</p>}
      {results && (
        <div className="search-grid">
          {column("Keyword (BM25)", results.keyword)}
          {column("Vector", results.vector)}
          {column("Hybrid", results.hybrid)}
        </div>
      )}
    </section>
  );
}
