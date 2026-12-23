from langchain_core.documents import Document
from langchain_core.runnables import RunnableLambda

from app.rag import AnswerResult, retrieve_hybrid, validate_answer


def chunks(count=1):
    return [
        Document(
            page_content=f"Clinic detail {index}",
            metadata={
                "chunk_id": f"{index:016x}",
                "source": "clinic_policy_faq.md",
                "section": "Timings",
            },
        )
        for index in range(count)
    ]


def test_hybrid_results_are_limited_to_four_chunks():
    docs = chunks(6)
    retriever = RunnableLambda(lambda _: docs)

    assert retrieve_hybrid("question", retriever) == docs[:4]


def test_validate_answer_rejects_mixed_retrieved_and_unknown_source_ids():
    result = AnswerResult(
        answer="The clinic opens at 9 AM.",
        source_ids=["0000000000000000", "not-retrieved"],
        answered=True,
    )

    assert validate_answer(result, chunks()) is None


def test_validate_answer_returns_metadata_for_valid_source_ids():
    result = AnswerResult(
        answer="The clinic opens at 9 AM. [0000000000000000]",
        source_ids=["0000000000000000"],
        answered=True,
    )

    assert validate_answer(result, chunks()) == (
        "The clinic opens at 9 AM.",
        [{
            "chunk_id": "0000000000000000",
            "source": "clinic_policy_faq.md",
            "section": "Timings",
        }],
    )
