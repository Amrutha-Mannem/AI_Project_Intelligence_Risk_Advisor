import html
import pytest
from fastapi.testclient import TestClient
from main import app

client = TestClient(app)


def test_root_index():
    response = client.get("/")
    assert response.status_code == 200
    assert "AI Project Intelligence & Risk Advisor" in html.unescape(response.text)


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
    # If analysis has been run, returns markdown
    if response.status_code == 200:
        assert "# AI Project Intelligence & Risk Advisor Report" in response.text


def test_projects_and_upload_attach(tmp_path):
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

    # Clean up test project and doc
    client.delete(f"/api/ingest/documents/{doc_id}")
    client.delete(f"/api/projects/{project_id}")


def test_llm_config_and_error_reporting():
    from app.config import settings
    from app.deps import llm_provider

    assert settings.gemini_model == "gemini-3.8-flash"

    # Upload a temporary doc so chat & agents run against real chunks
    up = client.post(
        "/api/ingest/upload",
        files=[("files", ("llm_test.txt", b"The payment API is delayed and needs review.", "text/plain"))],
    )
    assert up.status_code == 200
    doc_id = up.json()[0]["document_id"]

    # Simulate an active Gemini client that raises an error
    class FailingModels:
        def generate_content(self, **kwargs):
            raise RuntimeError("Simulated Gemini outage")

    class FailingClient:
        models = FailingModels()

    orig_client = llm_provider.gemini_client
    orig_openai = llm_provider.openai_key
    try:
        llm_provider.gemini_client = FailingClient()
        llm_provider.openai_key = ""

        resp = client.post("/api/chat/query", json={"query": "What is the status?", "top_k": 2})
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
        llm_provider.gemini_client = orig_client
        llm_provider.openai_key = orig_openai
        client.delete(f"/api/ingest/documents/{doc_id}")
