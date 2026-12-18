import pytest
from app.rag.chunker import DocumentChunker
from app.rag.embedder import Embedder
from app.rag.vector_store import VectorStore
from app.rag.retriever import HybridRetriever
from app.agents.llm_provider import LLMProvider
from app.agents.orchestrator import ProjectIntelligenceOrchestrator
from app.ingestion.parser import DocumentParser
from app.config import settings


@pytest.fixture(scope="module")
def isolated_orchestrator(tmp_path_factory):
    tmp_dir = tmp_path_factory.mktemp("agents_store")
    store = VectorStore(index_dir=tmp_dir / "indices")
    store.clear()
    embedder = Embedder()
    chunker = DocumentChunker()
    retriever = HybridRetriever(store, embedder)
    llm = LLMProvider()
    llm.gemini_client = None
    llm.openai_key = ""
    orch = ProjectIntelligenceOrchestrator(store, retriever, llm)

    # Index sample meeting notes and tasks CSV into temporary store only
    samples = [
        settings.samples_dir / "sprint_meeting_notes.txt",
        settings.samples_dir / "tasks_backlog.csv",
    ]
    for p in samples:
        if p.exists():
            text, meta = DocumentParser.parse(p)
            chunks = chunker.chunk_document(text, f"sample_{p.stem}", meta)
            embeddings = embedder.embed_documents([c.content for c in chunks])
            store.add_chunks(chunks, embeddings)
    return orch


def test_scope_agent(isolated_orchestrator):
    report = isolated_orchestrator.scope_agent.run()
    assert report.project_title
    assert len(report.in_scope_items) > 0
    assert len(report.key_deliverables) > 0
    assert len(report.out_of_scope_items) > 0


def test_risk_forecast_agent(isolated_orchestrator):
    risks, forecast = isolated_orchestrator.risk_agent.run()
    assert len(risks) > 0
    assert forecast.forecast_status in ["On Track", "At Risk", "Critical Delay"]
    assert isinstance(forecast.predicted_delay_days, int)


def test_blocker_action_agent(isolated_orchestrator):
    blockers, action_items = isolated_orchestrator.blocker_agent.run()
    assert len(blockers) > 0
    assert len(action_items) > 0
    assert blockers[0].severity in ["critical", "high", "medium", "low"]


def test_doc_generator_agent(isolated_orchestrator):
    bundle = isolated_orchestrator.doc_agent.run()
    assert len(bundle.user_stories) > 0
    assert len(bundle.missing_documentation_gaps) > 0
    story = bundle.user_stories[0]
    assert story.as_a and story.i_want_to and story.so_that


def test_health_scorer_algorithm(isolated_orchestrator):
    analysis = isolated_orchestrator.run_full_pipeline()
    health = analysis["health_report"]
    assert 0.0 <= health["overall_score"] <= 100.0
    assert "health_grade" in health
    assert len(health["categories"]) == 5
    assert "Planning" in health["radar_metrics"]
    assert len(health["recommended_immediate_actions"]) > 0

    breakdown = health["dimension_breakdown"]
    assert len(breakdown) == 5
    total_weight = sum(d["weight"] for d in breakdown)
    assert total_weight == pytest.approx(1.0)
    for dim in breakdown:
        assert "weight_pct" in dim
        assert "weighted_contribution" in dim
        assert dim["improvement_advice"]
        assert dim["qualitative_status"]
        assert dim["explanation"]

    blocker_dim = next(d for d in breakdown if d["dimension"] == "Blocker Volume")
    assert "open_count" in blocker_dim
    assert "critical_count" in blocker_dim
    assert "age_summary" in blocker_dim
