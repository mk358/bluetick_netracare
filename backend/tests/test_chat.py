import pytest

import app.main as main_module
from app.llm import EMERGENCY_RESPONSE, RedFlagResult


def login(client, role, **details):
    response = client.post("/login", json={"role": role, **details})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['token']}"}


def test_chat_rewrites_with_only_the_six_most_recent_messages(client, monkeypatch):
    headers = login(client, "patient", name="Asha Verma", mobile="9000000001")
    history = [
        {"role": "patient" if index % 2 == 0 else "assistant", "content": f"message-{index}"}
        for index in range(8)
    ]
    calls = {}
    retrieved = [object()]

    def rewrite(received_history, latest_message):
        calls["rewrite"] = (received_history, latest_message)
        return "standalone follow-up question"

    def retrieve(question, _retriever):
        calls["retrieve"] = question
        return retrieved

    def answer(question, received_history, _docs):
        calls["answer"] = (question, received_history)
        return object()

    monkeypatch.setattr(main_module.rag, "rewrite_question", rewrite)
    monkeypatch.setattr(main_module.rag, "make_retrievers", lambda: (None, None, object(), []))
    monkeypatch.setattr(main_module.rag, "retrieve_hybrid", retrieve)
    monkeypatch.setattr(main_module.rag, "answer_question", answer)
    monkeypatch.setattr(
        main_module.rag,
        "validate_answer",
        lambda _result, _docs: ("Grounded answer", [{
            "chunk_id": "0123456789abcdef",
            "source": "clinic_policy_faq.md",
            "section": "Timings",
        }]),
    )

    response = client.post(
        "/chat",
        json={"message": "What about after it?", "history": history},
        headers=headers,
    )

    assert response.status_code == 200, response.text
    assert calls["rewrite"] == (history[-6:], "What about after it?")
    assert calls["retrieve"] == "standalone follow-up question"
    assert calls["answer"] == ("standalone follow-up question", history[-6:])
    assert response.json()["answer"] == "Grounded answer"
    assert response.json()["sources"][0]["section"] == "Timings"


def test_chat_red_flag_returns_emergency_and_saves_chat_origin(client, monkeypatch):
    patient_headers = login(client, "patient", name="Asha Verma", mobile="9000000001")
    staff_headers = login(client, "staff", name="Priya")
    monkeypatch.setattr(
        main_module,
        "check_red_flags",
        lambda _message: RedFlagResult(
            red_flag=True,
            category="curtain_or_shadow",
            why="A curtain over vision was described.",
        ),
    )

    def should_not_run(*_args, **_kwargs):
        pytest.fail("A red flag must stop before rewrite, retrieval, or answer generation.")

    monkeypatch.setattr(main_module.rag, "rewrite_question", should_not_run)
    monkeypatch.setattr(main_module.rag, "make_retrievers", should_not_run)
    monkeypatch.setattr(main_module.rag, "retrieve_hybrid", should_not_run)
    monkeypatch.setattr(main_module.rag, "answer_question", should_not_run)

    response = client.post(
        "/chat",
        json={"message": "A curtain came down over my eye"},
        headers=patient_headers,
    )

    assert response.status_code == 200
    assert response.json() == {
        "answer": EMERGENCY_RESPONSE,
        "sources": [],
        "emergency": True,
    }
    cases = client.get("/urgent-cases", headers=staff_headers).json()
    assert len(cases) == 1
    assert cases[0]["source"] == "chat"
    assert cases[0]["reason"] == "A curtain came down over my eye"

    seen = client.post(f"/urgent-cases/{cases[0]['id']}/seen", headers=staff_headers)
    assert seen.status_code == 200
    assert client.get("/urgent-cases", headers=staff_headers).json() == []


def test_chat_red_flag_check_failure_does_not_run_rag(client, monkeypatch):
    patient_headers = login(client, "patient", name="Asha Verma", mobile="9000000001")
    staff_headers = login(client, "staff", name="Priya")

    def fail_check(_message):
        raise RuntimeError("red-flag provider unavailable")

    def should_not_run(*_args, **_kwargs):
        pytest.fail("RAG must not run when red-flag checking fails.")

    monkeypatch.setattr(main_module, "check_red_flags", fail_check)
    monkeypatch.setattr(main_module.rag, "rewrite_question", should_not_run)
    monkeypatch.setattr(main_module.rag, "make_retrievers", should_not_run)

    response = client.post(
        "/chat",
        json={"message": "My eye feels scratchy"},
        headers=patient_headers,
    )

    assert response.status_code == 503
    assert response.json()["detail"] == (
        "We couldn't check your message just now. Please try again, "
        "or call the clinic if it's urgent."
    )
    assert client.get("/urgent-cases", headers=staff_headers).json() == []


def test_chat_is_patient_only(client, monkeypatch):
    staff_headers = login(client, "staff", name="Priya")
    monkeypatch.setattr(
        main_module,
        "check_red_flags",
        lambda _message: pytest.fail("Role check must happen before the red-flag check."),
    )

    response = client.post(
        "/chat",
        json={"message": "What time do you open?"},
        headers=staff_headers,
    )

    assert response.status_code == 403
