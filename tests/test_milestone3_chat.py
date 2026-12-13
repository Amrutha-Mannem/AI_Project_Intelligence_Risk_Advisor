from pathlib import Path
from fastapi.testclient import TestClient

from app.config import settings
from app.ingestion.parser import DocumentParser
from app.rag.chunker import DocumentChunker
from app.rag.embedder import Embedder
from app.rag.vector_store import VectorStore
from app.rag.retriever import HybridRetriever
from app.agents.llm_provider import LLMProvider
from app.agents.orchestrator import ProjectIntelligenceOrchestrator
from app.assistant.chat import (
    ProjectIntelligenceAssistant,
    retrieve,
    augment,
    generate,
)
from app.models.chat import ChatQuery
from main import app


def _build_temp_assistant(tmp_path: Path, load_samples: bool = True):
    store = VectorStore(index_dir=tmp_path)
    store.clear()
    embedder = Embedder()
    chunker = DocumentChunker()
    retriever = HybridRetriever(store, embedder)
    llm = LLMProvider()
    llm.gemini_client = None
    llm.openai_key = ""

    if load_samples:
        for file_path in sorted(settings.samples_dir.glob("*.*")):
            if DocumentParser.is_supported(file_path):
                text, meta = DocumentParser.parse(file_path)
                chunks = chunker.chunk_document(text, f"sample_{file_path.stem}", meta)
                embeddings = embedder.embed_documents([c.content for c in chunks])
                store.add_chunks(chunks, embeddings)

    orch = ProjectIntelligenceOrchestrator(store, retriever, llm)
    assistant = ProjectIntelligenceAssistant(store, retriever, llm, orchestrator=orch)
    return store, retriever, orch, assistant


def test_retrieve_returns_relevant_chunks(tmp_path):
    store, retriever, orch, _ = _build_temp_assistant(tmp_path)
    res = retrieve(
        "What are the current blockers?",
        retriever=retriever,
        vector_store=store,
        orchestrator=orch,
        top_k=4,
    )
    assert res["passed_threshold"] is True
    assert len(res["chunks"]) > 0
    assert len(res["sources"]) > 0
    top_source = res["sources"][0]
    assert top_source.file
    assert top_source.snippet
    assert top_source.score >= res["threshold"]


def test_out_of_scope_question_returns_grounded_false_and_skips_llm(tmp_path):
    store, retriever, orch, assistant = _build_temp_assistant(tmp_path)

    class GuardrailLLM(LLMProvider):
        def __init__(self):
            self.called = False
            self.gemini_client = None
            self.openai_key = ""
            self.last_error = None
            self.last_engine = "Local Heuristic Engine"

        def generate_text(self, prompt: str, system_instruction: str = "") -> str:
            self.called = True
            return "Should never be called"

    guard_llm = GuardrailLLM()
    assistant.llm = guard_llm

    resp = assistant.answer_query(ChatQuery(query="What is the recipe for chocolate cake?", top_k=5))
    assert resp.grounded is False
    assert resp.confidence == 0.0
    assert resp.sources == []
    assert "do not contain" in resp.answer.lower() or "could not find" in resp.answer.lower()
    assert guard_llm.called is False


def test_blocker_question_surfaces_known_blocker_with_sources(tmp_path):
    _, _, _, assistant = _build_temp_assistant(tmp_path)
    resp = assistant.answer_query(ChatQuery(query="What are the current blockers?", top_k=5))

    assert resp.grounded is True
    assert resp.intent == "blockers"
    assert resp.confidence > 0.0
    assert len(resp.sources) > 0
    assert all(s.file and s.snippet and s.score > 0 for s in resp.sources)

    answer_lower = resp.answer.lower()
    assert "rate limit" in answer_lower or "429" in answer_lower or "api contract" in answer_lower
    assert "sprint_meeting_notes.txt" in answer_lower or any(
        s.file == "sprint_meeting_notes.txt" for s in resp.sources
    )


def test_explicit_rag_chain_and_health_explanation(tmp_path):
    store, retriever, orch, assistant = _build_temp_assistant(tmp_path)

    # Explicit retrieve -> augment -> generate functions
    r = retrieve("Why is the project at risk?", retriever=retriever, vector_store=store, orchestrator=orch)
    assert r["passed_threshold"] is True
    assert r["intent"] == "health"

    a = augment("Why is the project at risk?", r["chunks"], agent_context=r["agent_context"])
    assert "Document & Agent Context:" in a["prompt"]
    assert "Scope Clarity" in a["context_text"]
    assert "Timeline Risk" in a["context_text"]
    assert "Blocker Volume" in a["context_text"]

    g = generate(a["prompt"], llm=None, system_instruction=a["system_instruction"], retrieval_result=r, question="Why is the project at risk?")
    assert g["grounded"] is True
    assert "Scope Clarity" in g["answer"]
    assert "Timeline Risk" in g["answer"]
    assert "Blocker Volume" in g["answer"]


def test_api_chat_and_workflow_trace_session(tmp_path):
    # Temporarily swap app.deps assistant & vector store context via TestClient
    import app.api.routes_chat as routes_chat
    orig_assistant = routes_chat.assistant
    _, _, _, temp_assistant = _build_temp_assistant(tmp_path)
    routes_chat.assistant = temp_assistant

    client = TestClient(app)
    try:
        r1 = client.post("/api/chat", json={"query": "What are the current blockers?", "top_k": 4})
        assert r1.status_code == 200
        d1 = r1.json()
        assert d1["grounded"] is True
        assert len(d1["sources"]) > 0
        assert "file" in d1["sources"][0]
        assert "snippet" in d1["sources"][0]
        assert "score" in d1["sources"][0]
        session_id = d1["session_id"]
        assert session_id
        assert set(["question", "retrieval", "context", "response"]).issubset(d1["trace"].keys())

        # Follow-up in same session
        r2 = client.post(
            "/api/chat",
            json={"query": "What is the recipe for chocolate cake?", "session_id": session_id, "top_k": 4},
        )
        assert r2.status_code == 200
        d2 = r2.json()
        assert d2["grounded"] is False
        assert d2["session_id"] == session_id

        # Check workflow-trace endpoint
        tr = client.get(f"/api/chat/workflow-trace?session_id={session_id}")
        assert tr.status_code == 200
        tdata = tr.json()
        assert tdata["session_id"] == session_id
        assert len(tdata["traces"]) == 2
        assert len(tdata["history"]) == 4
        assert tdata["latest_trace"]["response"]["grounded"] is False
    finally:
        routes_chat.assistant = orig_assistant
