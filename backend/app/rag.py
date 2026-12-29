"""LangChain RAG for the NetraCare clinic knowledge base."""

import hashlib
import os
import re
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv
from langchain_core.documents import Document
from langchain_core.output_parsers import PydanticOutputParser, StrOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.runnables import Runnable
from langchain_google_genai import ChatGoogleGenerativeAI, GoogleGenerativeAIEmbeddings
from langchain_text_splitters import RecursiveCharacterTextSplitter
from pydantic import BaseModel


BASE_DIR = Path(__file__).resolve().parent.parent
DOCUMENT_DIR = BASE_DIR / "data-pack-03" / "documents"
INDEX_DIR = BASE_DIR / "chroma_db"
load_dotenv(BASE_DIR / ".env")


class AnswerResult(BaseModel):
    answer: str
    source_ids: list[str]
    answered: bool


def retrieve_hybrid(
    query: str,
    retriever: Runnable[str, list[Document]],
) -> list[Document]:
    return retriever.invoke(query)[:4]


def _api_key() -> str:
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("Gemini API key is not configured.")
    return api_key


def _model():
    return ChatGoogleGenerativeAI(
        model=os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite"),
        google_api_key=_api_key(),
        temperature=0,
        timeout=30,
        max_retries=0,
    )


def _embeddings():
    return GoogleGenerativeAIEmbeddings(
        model=os.getenv(
            "GEMINI_EMBEDDING_MODEL",
            "models/gemini-embedding-001",
        ),
        google_api_key=_api_key(),
    )


def load_document_chunks() -> list[Document]:
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=1000,
        chunk_overlap=100,
        separators=["\n\n", "\n", ". ", " ", ""],
    )
    chunks: list[Document] = []

    for path in sorted(DOCUMENT_DIR.glob("*.md")):
        text = path.read_text(encoding="utf-8")
        matches = list(re.finditer(r"^##\s+(.+?)\s*$", text, re.MULTILINE))
        sections: list[tuple[str, str]] = []
        if not matches:
            sections.append(("Document", text.strip()))
        else:
            for index, match in enumerate(matches):
                section = match.group(1).strip()
                start = match.end()
                end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
                body = text[start:end].strip()
                if body:
                    sections.append((section, body))

        for section, body in sections:
            pieces = splitter.split_text(body) if len(body) > 1000 else [body]
            for piece_index, piece in enumerate(pieces):
                section_id = f"{path.name}::{section}" + (
                    f"::{piece_index}" if len(pieces) > 1 else ""
                )
                chunk_id = hashlib.sha1(section_id.encode("utf-8")).hexdigest()[:16]
                chunks.append(
                    Document(
                        page_content=piece.strip(),
                        metadata={
                            "source": path.name,
                            "section": section,
                            "chunk_id": chunk_id,
                        },
                    )
                )
    return chunks


def build_index() -> tuple[list[Document], object]:
    from langchain_chroma import Chroma

    chunks = load_document_chunks()
    if INDEX_DIR.exists():
        for child in INDEX_DIR.iterdir():
            if child.is_file():
                child.unlink()
            elif child.is_dir():
                import shutil
                shutil.rmtree(child)

    vector_store = Chroma.from_documents(
        documents=chunks,
        embedding=_embeddings(),
        persist_directory=str(INDEX_DIR),
        collection_name="netracare_clinic",
    )
    return chunks, vector_store


def load_vector_store():
    from langchain_chroma import Chroma

    if not INDEX_DIR.exists():
        raise RuntimeError("The clinic RAG index has not been built.")
    return Chroma(
        embedding_function=_embeddings(),
        persist_directory=str(INDEX_DIR),
        collection_name="netracare_clinic",
    )


def bm25_preprocess(text: str) -> list[str]:
    text = text.lower()
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    return text.split()


def make_retrievers(chunks: Optional[list[Document]] = None):
    from langchain_community.retrievers import BM25Retriever
    from langchain_classic.retrievers import EnsembleRetriever

    if chunks is None:
        vector_store = load_vector_store()
        records = vector_store.get(include=["documents", "metadatas"])
        if not records["documents"]:
            raise RuntimeError("The clinic RAG index is empty.")
        chunks = [
            Document(page_content=text, metadata=metadata)
            for text, metadata in zip(records["documents"], records["metadatas"])
        ]
    else:
        vector_store = load_vector_store()
    vector_retriever = vector_store.as_retriever(search_kwargs={"k": 4})
    keyword_retriever = BM25Retriever.from_documents(
        chunks,
        k=4,
        preprocess_func=bm25_preprocess,
    )
    hybrid = EnsembleRetriever(
        retrievers=[keyword_retriever, vector_retriever],
        weights=[0.5, 0.5],
    )
    return keyword_retriever, vector_retriever, hybrid, chunks


def rewrite_question(history: list[dict], latest_message: str) -> str:
    prompt = ChatPromptTemplate.from_messages([
        (
            "system",
            "Rewrite the latest patient message as one standalone NetraCare eye-clinic question "
            "using only the recent conversation. If it is already complete, return it unchanged. "
            "Do not answer it, add advice, or change its meaning. Return only the rewritten question.",
        ),
        (
            "human",
            "Recent messages:\n{history}\n\nLatest patient message:\n{latest}",
        ),
    ])
    rewritten = (prompt | _model() | StrOutputParser()).invoke({
        "history": history,
        "latest": latest_message,
    })
    rewritten = " ".join(rewritten.split())
    return rewritten[:500] or latest_message


def answer_question(question: str, history: list[dict], retrieved: list[Document]) -> AnswerResult:
    parser = PydanticOutputParser(pydantic_object=AnswerResult)
    chunk_text = "\n\n".join(
        f"[{doc.metadata['chunk_id']}] "
        f"{doc.metadata['source']} > {doc.metadata['section']}\n"
        f"{doc.page_content}"
        for doc in retrieved
    )
    prompt = ChatPromptTemplate.from_messages([
        (
            "system",
            "You answer only from the numbered clinic chunks supplied below. "
            "Never infer, state, or restate a likely condition or diagnosis, suggest treatment or medicine, "
            "or recommend products. Costs are indicative only. Do not help with payments or insurance. "
            "If NetraCare cannot do the request, say it only and point to the appropriate clinic option. "
            "For an eye concern, recommend a speciality as a booking destination, never as a diagnosis: "
            "say a specialist can assess the concern, not that the patient has a condition. "
            "When asked for eye drops, medicines, or products, do not name or recommend any; still suggest "
            "the relevant documented speciality and doctors, and say the doctor will assess the concern. "
            "Apply the routing guidance from doctors.md: children under 16 -> Paediatric; "
            "new glasses, routine checks, mild redness/watering/itching, reading headaches, or uncertainty -> General; "
            "slowly misty/cloudy vision, headlight glare, faded colours, or needing brighter reading light -> Cataract; "
            "high eye pressure, glaucoma in close family, or glaucoma-drop reviews -> Glaucoma; "
            "diabetes, gradually wavy lines, a gradual central blur/dark patch, or age-related reading/face difficulty -> Retina; "
            "a persistent white spot/haze, contact-lens discomfort or lens-type change, or a cornea concern -> Cornea; "
            "wanting to reduce glasses or asking about laser correction -> Refractive; "
            "gritty/sandy, burning/stinging, screen/air-conditioning irritation, or watery-then-dry eyes -> Dry eye; "
            "an eye turning in/out/up/down or longstanding double vision -> Squint, except children under 16 use Paediatric. "
            "Name every doctor listed for the chosen speciality in the retrieved doctors.md chunks and say the doctor "
            "will assess the patient at the visit. If unsure, use General. "
            "If the problem is not about eyes, say NetraCare only looks after eyes and do not suggest a speciality. "
            "Only if the patient asks to book or check slots, say the chat cannot check slots or book yet and direct them to the Book page. "
            "For clinic-opening or timing questions, include the full opening hours and lunch closure when those facts are in the chunks. "
            "Answer only the specific question asked; omit unrelated or unasked details. "
            "Cite only chunk IDs that directly support the answer; do not cite unrelated chunks. "
            "Put chunk IDs only in source_ids, never in the answer text. "
            "Write no more than 120 words. Set answered=false when the chunks do not cover the question.",
        ),
        (
            "human",
            "Recent conversation:\n{history}\n\n"
            "Standalone question:\n{question}\n\n"
            "Retrieved chunks:\n{chunks}\n\n"
            "{format_instructions}",
        ),
    ])
    chain = prompt | _model() | parser
    return chain.invoke({
        "history": history,
        "question": question,
        "chunks": chunk_text,
        "format_instructions": parser.get_format_instructions(),
    })


def validate_answer(result: AnswerResult, retrieved: list[Document]) -> Optional[tuple[str, list[dict]]]:
    retrieved_ids = {doc.metadata["chunk_id"] for doc in retrieved}
    if (
        not result.answered
        or not result.answer.strip()
        or not result.source_ids
        or any(chunk_id not in retrieved_ids for chunk_id in result.source_ids)
    ):
        return None

    used_ids = list(dict.fromkeys(result.source_ids))
    unique_sources: list[dict] = []
    seen: set[str] = set()
    source_by_id = {doc.metadata["chunk_id"]: doc.metadata for doc in retrieved}
    for chunk_id in used_ids:
        metadata = source_by_id[chunk_id]
        key = f"{metadata['source']}>{metadata['section']}"
        if key not in seen:
            seen.add(key)
            unique_sources.append({
                "chunk_id": chunk_id,
                "source": metadata["source"],
                "section": metadata["section"],
            })
    answer = re.sub(r"\s*\[[0-9a-f]{16}\]", "", result.answer)
    answer = " ".join(answer.split())
    words = answer.split()
    if len(words) > 120:
        answer = " ".join(words[:120])
    return answer, unique_sources


def search_debug(query: str) -> dict:
    from rank_bm25 import BM25Okapi

    keyword_retriever, _, hybrid, chunks = make_retrievers()
    keyword_docs = keyword_retriever.invoke(query)
    vector_store = load_vector_store()
    vector_scored_docs = vector_store.similarity_search_with_relevance_scores(query, k=4)
    vector_docs = [doc for doc, _ in vector_scored_docs]
    hybrid_docs = retrieve_hybrid(query, hybrid)

    bm25 = BM25Okapi([bm25_preprocess(doc.page_content) for doc in chunks])
    keyword_scores = dict(zip(
        (doc.metadata["chunk_id"] for doc in chunks),
        bm25.get_scores(bm25_preprocess(query)),
    ))
    vector_scores = {
        doc.metadata["chunk_id"]: score
        for doc, score in vector_scored_docs
    }

    def ranks(docs: list[Document]) -> dict[str, int]:
        return {
            doc.metadata["chunk_id"]: rank
            for rank, doc in enumerate(docs, start=1)
        }

    keyword_ranks = ranks(keyword_docs)
    vector_ranks = ranks(vector_docs)
    hybrid_scores = {
        doc.metadata["chunk_id"]: (
            (0.5 / (60 + keyword_ranks[doc.metadata["chunk_id"]])
             if doc.metadata["chunk_id"] in keyword_ranks else 0)
            + (0.5 / (60 + vector_ranks[doc.metadata["chunk_id"]])
               if doc.metadata["chunk_id"] in vector_ranks else 0)
        )
        for doc in hybrid_docs
    }

    def result_rows(
        docs: list[Document],
        scores: dict[str, float],
    ) -> list[dict]:
        rows = []
        for rank, doc in enumerate(docs[:4], start=1):
            chunk_id = doc.metadata["chunk_id"]
            rows.append({
                "rank": rank,
                "chunk_id": chunk_id,
                "source": doc.metadata["source"],
                "section": doc.metadata["section"],
                "text": doc.page_content,
                "score": round(float(scores[chunk_id]), 6),
            })
        return rows

    return {
        "keyword": result_rows(keyword_docs, keyword_scores),
        "vector": result_rows(vector_docs, vector_scores),
        "hybrid": result_rows(hybrid_docs, hybrid_scores),
    }
