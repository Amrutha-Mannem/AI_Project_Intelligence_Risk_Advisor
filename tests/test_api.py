import html
import pytest
from fastapi.testclient import TestClient

import app.api.routes_ingest as routes_ingest
import app.api.routes_projects as routes_projects
import app.api.routes_rag as routes_rag
import app.api.routes_chat as routes_chat
import app.api.routes_agents as routes_agents
import app.api.routes_health as routes_health
import app.api.routes_export as routes_export
from app.config import settings
from app.rag.chunker import DocumentChunker
from app.rag.embedder import Embedder
from app.rag.vector_store import VectorStore
from app.rag.retriever import HybridRetriever
from app.agents.llm_provider import LLMProvider
from app.agents.orchestrator import ProjectIntelligenceOrchestrator
from app.assistant.chat import ProjectIntelligenceAssistant
from main import app


@pytest.fixture(scope="module", autouse=True)
def isolated_api_state(tmp_path_factory):
    """Isolate API tests from user's live data/indices, data/uploads, and data/projects.json."""
    tmp = tmp_path_factory.mktemp("api_store")
    store = VectorStore(index_dir=tmp / "indices")
    store.clear()
    embedder = Embedder()
    chunker = DocumentChunker()
    retriever = HybridRetriever(store, embedder)
    llm = LLMProvider()
    llm.gemini_client = None
    llm.openai_key = ""
    orch = ProjectIntelligenceOrchestrator(store, retriever, llm)
    ast = ProjectIntelligenceAssistant(store, retriever, llm, orchestrator=orch)

    orig_upload_dir = settings.upload_dir
    orig_projects_file = routes_projects.PROJECTS_FILE
    orig_refs = (
        routes_ingest.chunker,
        routes_ingest.embedder,
        routes_ingest.vector_store,
        routes_ingest.orchestrator,
        routes_rag.vector_store,
        routes_rag.retriever,
        routes_chat.assistant,
        routes_agents.orchestrator,
        routes_agents.vector_store,
        routes_health.orchestrator,
        routes_health.vector_store,
        routes_export.orchestrator,
        routes_export.llm_provider,
    )

    test_upload_dir = tmp / "uploads"
    test_upload_dir.mkdir(parents=True, exist_ok=True)
    settings.upload_dir = test_upload_dir
    routes_projects.PROJECTS_FILE = tmp / "projects.json"

    routes_ingest.chunker = chunker
    routes_ingest.embedder = embedder
    routes_ingest.vector_store = store
    routes_ingest.orchestrator = orch
    routes_rag.vector_store = store
    routes_rag.retriever = retriever
    routes_chat.assistant = ast
    routes_agents.orchestrator = orch
    routes_agents.vector_store = store
    routes_health.orchestrator = orch
    routes_health.vector_store = store
    routes_export.orchestrator = orch
    routes_export.llm_provider = llm

    try:
        yield
    finally:
        settings.upload_dir = orig_upload_dir
        routes_projects.PROJECTS_FILE = orig_projects_file
        (
            routes_ingest.chunker,
            routes_ingest.embedder,
            routes_ingest.vector_store,
            routes_ingest.orchestrator,
            routes_rag.vector_store,
            routes_rag.retriever,
            routes_chat.assistant,
            routes_agents.orchestrator,
            routes_agents.vector_store,
            routes_health.orchestrator,
            routes_health.vector_store,
            routes_export.orchestrator,
            routes_export.llm_provider,
        ) = orig_refs


client = TestClient(app)


def test_root_index():
    response = client.get("/")
    assert response.status_code == 200
    page = html.unescape(response.text)
    assert "AI Project Intelligence & Risk Advisor" in page
    assert all(
        panel_id in page
        for panel_id in ("kpi-health", "kpi-risks", "kpi-actions", "scope-objective-text", "forecast-panel")
    )
    assert 'data-page="page-blockers"' in page
    assert 'data-tab="blockers"' not in page
    assert 'data-tab="decisions"' not in page


def test_indexed_documents_expose_explicit_owner_names():
    upload = client.post(
        "/api/ingest/upload",
        files=[(
            "files",
            (
                "owned_sprint.txt",
                b"Attendees: Sarah (Tech Lead), Priya (Backend), Alex (ML/Data)\n"
                b"Action: Alex to fix the embedding pipeline. Owner: Alex | Priority: Critical",
                "text/plain",
            ),
        )],
    )
    assert upload.status_code == 200
    documents = client.get("/api/ingest/documents").json()
    owned = next(d for d in documents if d["file_name"] == "owned_sprint.txt")
    assert {"Sarah", "Priya", "Alex"} <= set(owned["mentioned_owners"])
    for doc_id in {c.document_id for c in routes_ingest.vector_store.chunks if c.source_name == "owned_sprint.txt"}:
        client.delete(f"/api/ingest/documents/{doc_id}")


def test_incremental_upload_updates_knowledge_base_and_invalidates_analysis():
    first = client.post(
        "/api/ingest/upload",
        files=[("files", ("initial_notes.txt", b"Orion project objective is to automate the release checklist.", "text/plain"))],
    )
    assert first.status_code == 200
    first_id = first.json()[0]["document_id"]
    routes_ingest.orchestrator.last_analysis = {"health_report": {"overall_score": 99}}

    second = client.post(
        "/api/ingest/upload",
        files=[("files", ("sprint_update.md", b"Orion update: Nova release deployment is blocked by the vendor API quota.", "text/markdown"))],
    )
    assert second.status_code == 200
    second_id = second.json()[0]["document_id"]

    assert routes_ingest.orchestrator.last_analysis is None
    stats = client.get("/api/rag/stats").json()
    assert {first_id, second_id}.issubset({chunk.document_id for chunk in routes_ingest.vector_store.chunks})
    assert stats["total_documents"] >= 2
    search = client.post("/api/rag/search", json={"query": "Nova release deployment vendor API quota", "top_k": 5})
    assert search.status_code == 200
    assert any(item["source_name"] == "sprint_update.md" for item in search.json()["results"])

    client.delete(f"/api/ingest/documents/{first_id}")
    client.delete(f"/api/ingest/documents/{second_id}")


def test_reuploading_same_filename_replaces_old_artifact_without_losing_other_documents():
    first = client.post(
        "/api/ingest/upload",
        files=[("files", ("meeting_note.txt", b"Old meeting note: Orion vendor API credentials are pending.", "text/plain"))],
    )
    assert first.status_code == 200

    keeper = client.post(
        "/api/ingest/upload",
        files=[("files", ("project_scope.md", b"Orion scope: deliver an interactive release dashboard.", "text/markdown"))],
    )
    assert keeper.status_code == 200

    replacement = client.post(
        "/api/ingest/upload",
        files=[("files", ("meeting_note.txt", b"New meeting note: Orion vendor API credentials have been approved.", "text/plain"))],
    )
    assert replacement.status_code == 200

    meeting_results = [
        chunk for chunk in routes_ingest.vector_store.chunks
        if chunk.source_name == "meeting_note.txt"
    ]
    keeper_results = [
        chunk for chunk in routes_ingest.vector_store.chunks
        if chunk.source_name == "project_scope.md"
    ]
    assert meeting_results
    assert keeper_results
    assert all("approved" in chunk.content.lower() for chunk in meeting_results)
    assert all("pending" not in chunk.content.lower() for chunk in meeting_results)

    for doc_id in {chunk.document_id for chunk in meeting_results + keeper_results}:
        client.delete(f"/api/ingest/documents/{doc_id}")


def test_analysis_history_restores_and_history_detail_endpoint():
    uploaded = client.post(
        "/api/ingest/upload",
        files=[("files", ("history_project.txt", b"Project history: build a secure billing dashboard. Vendor API credentials are pending.", "text/plain"))],
    )
    assert uploaded.status_code == 200
    doc_id = uploaded.json()[0]["document_id"]

    run = client.post("/api/agents/run", json={"document_ids": [doc_id]})
    assert run.status_code == 200
    history = client.get("/api/agents/history")
    assert history.status_code == 200
    assert history.json()

    run_id = history.json()[-1]["id"]
    detail = client.get(f"/api/agents/history/{run_id}")
    assert detail.status_code == 200
    assert detail.json()["scope_report"]["project_title"]
    assert detail.json()["corpus"]["document_ids"] == [doc_id]

    restarted = ProjectIntelligenceOrchestrator(
        routes_ingest.vector_store,
        routes_rag.retriever,
        routes_export.llm_provider,
    )
    assert restarted.get_history_item(run_id) is not None

    client.delete(f"/api/ingest/documents/{doc_id}")


def test_loading_new_samples_invalidates_cached_analysis(tmp_path, monkeypatch):
    (tmp_path / "demo_update.txt").write_text(
        "Project Polaris has a new demo status update.", encoding="utf-8"
    )
    monkeypatch.setattr(settings, "samples_dir", tmp_path)
    routes_ingest.orchestrator.last_analysis = {"health_report": {"overall_score": 99}}

    response = client.post("/api/ingest/load-samples")

    assert response.status_code == 200
    result = response.json()[0]
    assert result["status"] == "success"
    assert routes_ingest.orchestrator.last_analysis is None
    client.delete(f"/api/ingest/documents/{result['document_id']}")


def test_full_analysis_api_returns_dashboard_insights():
    uploaded = client.post(
        "/api/ingest/upload",
        files=[
            (
                "files",
                (
                    "orion_status.md",
                    (
                        "# Orion Reporting Project\n"
                        "## Objective\nBuild a reporting dashboard for release managers.\n"
                        "## In Scope\n- Provide an interactive release status dashboard.\n"
                        "## Deliverables\n- Dashboard and API integration by 2026-12-20.\n"
                        "## Current Blockers\n- Vendor API credentials are pending and block integration.\n"
                        "## Action Items\n- Maya will obtain vendor API credentials by 2026-12-15.\n"
                    ).encode(),
                    "text/markdown",
                ),
            )
        ],
    )
    assert uploaded.status_code == 200
    doc_id = uploaded.json()[0]["document_id"]
    analysis = client.post("/api/agents/run", json={"document_ids": [doc_id]})
    assert analysis.status_code == 200
    data = analysis.json()
    assert 0 <= data["health_report"]["overall_score"] <= 100
    assert data["scope_report"]["project_title"]
    assert isinstance(data["risks"], list)
    assert isinstance(data["action_items"], list)
    assert data["delivery_forecast"]["forecast_status"]

    chat = client.post("/api/chat", json={"query": "What is blocking the Orion project?", "top_k": 5})
    assert chat.status_code == 200
    assert chat.json()["grounded"] is True
    assert chat.json()["sources"]
    client.delete(f"/api/ingest/documents/{doc_id}")


def test_system_status():
    response = client.get("/api/export/status")
    assert response.status_code == 200
    data = response.json()
    assert "active_provider" in data


def test_rag_stats():
    response = client.get("/api/rag/stats")
    assert response.status_code == 200
    data = response.json()
    assert "total_chunks" in data


def test_chat_query():
    payload = {"query": "What are the project blockers?", "top_k": 3}
    response = client.post("/api/chat/query", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert "answer" in data
    assert isinstance(data["citations"], list)
    assert isinstance(data["suggested_followups"], list)


def test_export_markdown():
    response = client.get("/api/export/markdown")
    if response.status_code == 200:
        assert "# AI Project Intelligence & Risk Advisor Report" in response.text


def test_export_json_sets_attachment_filename(monkeypatch):
    monkeypatch.setattr(routes_export, "_get_export_context", lambda approved_only=False: {"example": True})

    response = client.get("/api/export/json")

    assert response.status_code == 200
    assert "attachment" in response.headers["content-disposition"]
    assert response.headers["content-disposition"].endswith("project_intelligence_data.json")
    assert response.json() == {"example": True}


def test_projects_and_upload_attach():
    # Unknown project returns 404
    bad_upload = client.post(
        "/api/ingest/upload?project_id=nonexistent_proj",
        files=[("files", ("note.txt", b"Simple project note.", "text/plain"))],
    )
    assert bad_upload.status_code == 404

    # Create project and attach uploaded doc
    create_resp = client.post("/api/projects/", json={"name": "Test Project", "description": "Testing attach"})
    assert create_resp.status_code == 200
    project_id = create_resp.json()["project_id"]

    upload_resp = client.post(
        f"/api/ingest/upload?project_id={project_id}",
        files=[("files", ("note.txt", b"Project milestone M1 on Friday.", "text/plain"))],
    )
    assert upload_resp.status_code == 200
    uploaded = upload_resp.json()
    assert len(uploaded) == 1
    assert uploaded[0]["status"] == "success"
    doc_id = uploaded[0]["document_id"]

    proj_resp = client.get(f"/api/projects/{project_id}")
    assert proj_resp.status_code == 200
    assert doc_id in proj_resp.json()["document_ids"]

    client.delete(f"/api/ingest/documents/{doc_id}")
    client.delete(f"/api/projects/{project_id}")


def test_llm_config_and_error_reporting():
    assert settings.gemini_model == "gemini-3.8-flash"

    up = client.post(
        "/api/ingest/upload",
        files=[("files", ("llm_test.txt", b"The payment API is delayed and needs review.", "text/plain"))],
    )
    assert up.status_code == 200
    doc_id = up.json()[0]["document_id"]

    class FailingModels:
        def generate_content(self, **kwargs):
            raise RuntimeError("Simulated Gemini outage")

    class FailingClient:
        models = FailingModels()

    orig_client = routes_export.llm_provider.gemini_client
    orig_openai = routes_export.llm_provider.openai_key
    try:
        routes_export.llm_provider.gemini_client = FailingClient()
        routes_export.llm_provider.openai_key = ""

        resp = client.post("/api/chat/query", json={"query": "Why is the payment API delayed and needing review?", "top_k": 2})
        assert resp.status_code == 200
        data = resp.json()
        assert data["engine_used"] == "Local Heuristic Engine"
        assert data["llm_error"] is not None
        assert "Simulated Gemini outage" in data["llm_error"]

        agent_resp = client.post("/api/agents/scope")
        assert agent_resp.status_code == 200
        agent_data = agent_resp.json()
        assert agent_data["engine_used"] == "Local Heuristic Engine"
        assert "Simulated Gemini outage" in (agent_data["llm_error"] or "")
    finally:
        routes_export.llm_provider.gemini_client = orig_client
        routes_export.llm_provider.openai_key = orig_openai
        client.delete(f"/api/ingest/documents/{doc_id}")


def test_health_score_and_dashboard_widgets():
    root_resp = client.get("/")
    assert root_resp.status_code == 200
    assert "btn-health-check" in root_resp.text
    assert "dashboard-snapshot-grid" in root_resp.text
    assert "dash-top-risks" in root_resp.text
    assert "dash-top-blockers" in root_resp.text
    assert "dash-top-actions" in root_resp.text

    up = client.post(
        "/api/ingest/upload",
        files=[
            ("files", ("health_doc_a.txt", b"The Auth API is delayed by 5 days and blocks QA release testing.", "text/plain")),
            ("files", ("health_doc_b.txt", b"Sprint goal: deliver notification dashboard and risk export.", "text/plain")),
        ],
    )
    assert up.status_code == 200
    doc_ids = [item["document_id"] for item in up.json() if item["status"] == "success"]
    assert len(doc_ids) == 2

    try:
        single_resp = client.get(f"/api/health/score?document_ids={doc_ids[0]}")
        assert single_resp.status_code == 200
        single_data = single_resp.json()
        assert single_data["corpus"]["document_ids"] == [doc_ids[0]]
        assert len(single_data["dimension_breakdown"]) == 5
        for dim in single_data["dimension_breakdown"]:
            assert "weight" in dim
            assert "weighted_contribution" in dim
            assert dim["improvement_advice"]
        assert len(single_data["recommended_immediate_actions"]) > 0

        # Requesting all documents afterwards must recompute rather than returning stale single-doc cache
        all_resp = client.get("/api/health/score")
        assert all_resp.status_code == 200
        all_data = all_resp.json()
        assert set(doc_ids).issubset(set(all_data["corpus"]["document_ids"]))
    finally:
        for did in doc_ids:
            client.delete(f"/api/ingest/documents/{did}")


def test_gemini_503_fallback_and_key_verification():
    class _Resp:
        def __init__(self, text):
            self.text = text

    class TransientThenFallbackModels:
        def __init__(self):
            self.calls = []

        def generate_content(self, **kwargs):
            model = kwargs.get("model")
            self.calls.append(model)
            if model == "gemini-3.8-flash":
                raise RuntimeError("503 UNAVAILABLE. This model is currently experiencing high demand.")
            return _Resp("OK from fallback model")

    class FakeGeminiClient:
        def __init__(self):
            self.models = TransientThenFallbackModels()

    provider = routes_export.llm_provider
    orig_client = provider.gemini_client
    orig_gemini_key = provider.gemini_key
    orig_openai_key = provider.openai_key
    orig_model = provider.gemini_model
    try:
        provider.gemini_key = "AIzaFakeTestKeyForUnitTest"
        provider.openai_key = "key_InvalidPrefixTest"
        provider.gemini_model = "gemini-3.8-flash"
        provider.gemini_client = FakeGeminiClient()

        text = provider.generate_text("Say hello")
        assert text == "OK from fallback model"
        assert provider.last_engine == "Gemini (gemini-2.5-flash)"
        assert provider.last_error is None
        assert provider.gemini_model == "gemini-2.5-flash"

        # Reset back to 3.8-flash to verify test_connections() diagnostics + invalid OpenAI prefix warning
        provider.gemini_model = "gemini-3.8-flash"
        diag = provider.test_connections()
        assert diag["gemini"]["ok"] is True
        assert diag["gemini"]["model"] == "gemini-2.5-flash"
        assert diag["openai"]["ok"] is False
        assert "must start with 'sk-'" in diag["openai"]["message"]

        # Verify clear_openai via settings API without network call
        clear_resp = client.post(
            "/api/export/settings/keys",
            json={"clear_openai": True, "gemini_model": "gemini-2.5-flash"},
        )
        assert clear_resp.status_code == 200
        clear_data = clear_resp.json()
        assert clear_data["openai_configured"] is False
        assert clear_data["gemini_model"] == "gemini-2.5-flash"
    finally:
        provider.gemini_client = orig_client
        provider.gemini_key = orig_gemini_key
        provider.openai_key = orig_openai_key
        provider.gemini_model = orig_model
        provider.last_engine = provider.get_active_provider_name()
        provider.last_error = None
