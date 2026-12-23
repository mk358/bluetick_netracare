"""Build the NetraCare Iteration 3 clinic knowledge index."""

from app.rag import build_index


if __name__ == "__main__":
    chunks, _ = build_index()
    print(f"Built index with {len(chunks)} chunks.")
    for chunk in chunks[:8]:
        print(
            f"{chunk.metadata['chunk_id']} "
            f"{chunk.metadata['source']} > {chunk.metadata['section']} "
            f"| {chunk.page_content[:160].replace(chr(10), ' ')}"
        )
