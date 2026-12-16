from io import BytesIO
from pathlib import Path
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from app.config import settings
from app.ingestion.parser import DocumentParser
from app.models.document import DocumentMetadata
from app.models.project import RiskItem
from app.models.chat import ChatQuery
from app.rag.chunker import DocumentChunker
from app.rag.embedder import Embedder
from app.rag.vector_store import VectorStore
from app.rag.retriever import HybridRetriever
from app.agents.llm_provider import LLMProvider
from app.agents.orchestrator import ProjectIntelligenceOrchestrator
from app.assistant.chat import ProjectIntelligenceAssistant
from main import app


def _setup_temp_pipeline(tmp_path: Path):
    index_dir = tmp_path / "indices"
    store = VectorStore(index_dir=index_dir)
    store.clear()
    embedder = Embedder()
    chunker = DocumentChunker()
    retriever = HybridRetriever(store, embedder)
    llm = LLMProvider()
    llm.gemini_client = None
    llm.openai_key = ""
    orch = ProjectIntelligenceOrchestrator(store, retriever, llm)
    assistant = ProjectIntelligenceAssistant(store, retriever, llm, orchestrator=orch)
    return store, chunker, embedder, orch, assistant


def _add_text_doc(store, chunker, embedder, doc_id: str, file_name: str, text: str):
    meta = DocumentMetadata(
        file_name=file_name,
        file_type="txt",
        file_size_bytes=len(text.encode("utf-8")),
        char_count=len(text),
        word_count=len(text.split()),
        line_count=len(text.splitlines()),
    )
    chunks = chunker.chunk_document(text, doc_id, meta)
    for c in chunks:
        c.source_name = file_name
    embeddings = embedder.embed_documents([c.content for c in chunks])
    store.add_chunks(chunks, embeddings)


def test_unrelated_documents_never_produce_finrelief_or_apsrtc(tmp_path):
    store, chunker, embedder, orch, _ = _setup_temp_pipeline(tmp_path)
    _add_text_doc(
        store,
        chunker,
        embedder,
        "doc_bakery01",
        "bakery_notes.txt",
        "Bakers requested an inventory dashboard to track flour batches. The supplier delayed yeast delivery by 3 days.",
    )
    res = orch.run_full_pipeline()
    serialized = str(res).lower()
    assert "finrelief" not in serialized
    assert "apsrtc" not in serialized
    assert "smart yatra" not in serialized
    # Advisor self-referential generic fallback must not appear
    assert "multi-format project artifact ingestion" not in serialized


def test_source_reference_matches_supporting_file_and_doc_selection(tmp_path):
    store, chunker, embedder, orch, _ = _setup_temp_pipeline(tmp_path)
    _add_text_doc(
        store,
        chunker,
        embedder,
        "doc_alpha01",
        "alpha_auth.txt",
        "Customers requested a login page with two-factor sign in.",
    )
    _add_text_doc(
        store,
        chunker,
        embedder,
        "doc_beta02",
        "beta_notifications.txt",
        "The email notification service is unavailable and QA is waiting for it.",
    )

    # Full corpus: verify source_reference comes from exact file containing the text
    bundle = orch.doc_agent.run()
    story_sources = " ".join((s.source_reference or "") for s in bundle.user_stories)
    assert "alpha_auth.txt" in story_sources
    risk_sources = " ".join((r.source_reference or "") for r in bundle.risk_register)
    assert "beta_notifications.txt" in risk_sources

    # Recognized features rule: login present -> login story; payment NOT mentioned -> no payment story
    story_text = " ".join(f"{s.title} {s.i_want_to}".lower() for s in bundle.user_stories)
    assert "login" in story_text
    assert "payment" not in story_text

    # Single-document selection filters cleanly
    alpha_only = orch.doc_agent.run(document_ids=["doc_alpha01"])
    alpha_srcs = {s.source_reference for s in alpha_only.user_stories}
    assert alpha_srcs == {"alpha_auth.txt"}


def test_scope_blockers_and_actions_remain_representative_across_sources(tmp_path):
    store, chunker, embedder, orch, _ = _setup_temp_pipeline(tmp_path)
    alpha_scope = "\n".join(
        f"Feature Alpha {index}: The project requires capability {index} for Alpha users."
        for index in range(12)
    )
    alpha_blockers_and_actions = "\n".join(
        [
            *(
                f"BLOCKER: Alpha dependency {index} is unavailable and blocks the release."
                for index in range(11)
            ),
            *(
                f"ACT-{index:02d}: Alpha team will implement capability {index}."
                for index in range(13)
            ),
        ]
    )
    _add_text_doc(
        store,
        chunker,
        embedder,
        "doc_alpha",
        "alpha_project.txt",
        f"{alpha_scope}\n{alpha_blockers_and_actions}",
    )
    _add_text_doc(
        store,
        chunker,
        embedder,
        "doc_beta",
        "beta_project.txt",
        (
            "Feature Beta: The project requires a reporting capability for Beta users.\n"
            "BLOCKER: Beta dependency is unavailable and blocks the release.\n"
            "ACT-99: Beta team will implement the reporting capability."
        ),
    )

    scope = orch.scope_agent.run()
    blockers, actions = orch.blocker_agent.run()

    assert "beta_project.txt" in {item.source_reference for item in scope.in_scope_items}
    assert "beta_project.txt" in {item.source_reference for item in blockers}
    assert "beta_project.txt" in {item.source_reference for item in actions}


def test_blocker_agent_ignores_resolved_or_unrelated_availability_mentions(tmp_path):
    store, chunker, embedder, orch, _ = _setup_temp_pipeline(tmp_path)
    _add_text_doc(
        store,
        chunker,
        embedder,
        "doc_status",
        "status_update.txt",
        (
            "Rate limiting and structured logging are in place on the API.\n"
            "Ground-truth labels are unavailable for this evaluation.\n"
            "If topology is not available, cross-cell propagation is treated as an optional fallback.\n"
            "React-Leaflet maps are operating normally."
        ),
    )

    blockers, actions = orch.blocker_agent.run()

    assert blockers == []
    assert actions == []


def test_scope_agent_extracts_items_listed_under_scope_headings(tmp_path):
    store, chunker, embedder, orch, _ = _setup_temp_pipeline(tmp_path)
    _add_text_doc(
        store,
        chunker,
        embedder,
        "doc_scopeheadings",
        "scope_boundaries.txt",
        (
            "# Project Title\nCedar Inventory\n"
            "## Project Objective\nTrack inventory levels for warehouse teams.\n"
            "## In Scope\n- The system shall provide searchable stock records.\n"
            "## Out of Scope\n"
            "- Mobile payment processing is excluded from this release.\n"
            "- Native mobile applications are deferred to Phase 2.\n"
        ),
    )

    report = orch.scope_agent.run()

    assert any("searchable stock records" in item.description.lower() for item in report.in_scope_items)
    assert len(report.out_of_scope_items) == 2
    assert all(item.source_reference == "scope_boundaries.txt" for item in report.out_of_scope_items)
    assert all(not item.in_scope for item in report.out_of_scope_items)


def test_scope_agent_extracts_explicit_out_of_scope_heading_and_ids(tmp_path):
    store, chunker, embedder, orch, _ = _setup_temp_pipeline(tmp_path)
    _add_text_doc(
        store,
        chunker,
        embedder,
        "doc_explicit_exclusions",
        "release_scope.txt",
        (
            "# Release Scope\n"
            "## Explicit Out-of-Scope Items\n"
            "- OOS-01: Native mobile apps are excluded from this release.\n"
            "- OOS-02: ERP integration is deferred to Phase 2.\n"
        ),
    )

    report = orch.scope_agent.run()

    assert len(report.out_of_scope_items) == 2
    assert [item.title for item in report.out_of_scope_items] == [
        "Native mobile apps are excluded from this release.",
        "ERP integration is deferred to Phase 2.",
    ]


def test_scope_agent_keeps_documented_limitations_separate_from_exclusions(tmp_path):
    store, chunker, embedder, orch, _ = _setup_temp_pipeline(tmp_path)
    _add_text_doc(
        store,
        chunker,
        embedder,
        "doc_limitations_scope",
        "status_report.txt",
        (
            "# Current Status and Known Limitations\n"
            "Bus positions are simulated, not real. The route marker is inaccurate on small screens.\n"
            "## Next Steps\n"
            "Connect live vehicle tracking data.\n"
        ),
    )

    report = orch.scope_agent.run()

    assert report.out_of_scope_items == []
    assert len(report.known_limitations) == 1
    assert report.known_limitations[0].source_reference == "status_report.txt"
    assert "simulated, not real" in report.known_limitations[0].description.lower()


def test_scope_agent_joins_wrapped_limitation_table_rows(tmp_path):
    store, chunker, embedder, orch, _ = _setup_temp_pipeline(tmp_path)
    _add_text_doc(
        store,
        chunker,
        embedder,
        "doc_wrapped_limitations",
        "status_report.txt",
        (
            "## Current Status and Known Limitations\n"
            "Maps Bus positions are simulated, not real.\n"
            "Marker placement is inaccurate on mobile screens.\n"
            "AI agent Replies lack source citations.\n"
            "Citation links are broken.\n"
            "## Next Steps\n"
            "Connect live vehicle tracking data.\n"
        ),
    )

    report = orch.scope_agent.run()

    assert [item.title for item in report.known_limitations] == ["Maps", "AI agent"]
    assert "inaccurate on mobile screens" in report.known_limitations[0].description
    assert "Citation links are broken" in report.known_limitations[1].description


def test_blocker_agent_extracts_open_blockers_from_section_and_ignores_resolved_section(tmp_path):
    store, chunker, embedder, orch, _ = _setup_temp_pipeline(tmp_path)
    _add_text_doc(
        store,
        chunker,
        embedder,
        "doc_blockerheadings",
        "sprint_status.txt",
        (
            "## Current Blockers\n"
            "- Vendor sandbox access is pending.\n"
            "- API capacity is below the required batch volume.\n"
            "## Resolved Blockers\n"
            "- Database credentials were fixed and access is restored.\n"
            "## Action Items\n"
            "- Priya will publish the API contract.\n"
        ),
    )

    blockers, _ = orch.blocker_agent.run()

    assert len(blockers) == 2
    assert all(blocker.source_reference == "sprint_status.txt" for blocker in blockers)
    assert all("database credentials" not in blocker.description.lower() for blocker in blockers)


def test_blocker_agent_extracts_documented_limitations_and_planned_fixes(tmp_path):
    store, chunker, embedder, orch, _ = _setup_temp_pipeline(tmp_path)
    _add_text_doc(
        store,
        chunker,
        embedder,
        "doc_limitations",
        "project_status.txt",
        (
            "## 8. Current Status and Known Limitations\n"
            "The areas below need the most work and are being treated as priorities.\n"
            "Area | What is going wrong | Planned fix\n"
            "Maps | Bus positions are simulated, not real; map recentering is inaccurate. | "
            "Fix marker and route logic, then connect real vehicle tracking data.\n"
            "Offline mode | Offline use is planned but not built. | Build offline support.\n"
            "## 9. Near-Term Improvements\n"
            "Add a customer portal in a future release.\n"
        ),
    )

    blockers, actions = orch.blocker_agent.run()

    blocker_text = " ".join(blocker.description.lower() for blocker in blockers)
    action_text = " ".join(action.task_description.lower() for action in actions)
    assert "simulated, not real" in blocker_text
    assert "not built" in blocker_text
    assert "fix marker and route logic" in action_text
    assert "build offline support" in action_text
    assert all(item.source_reference == "project_status.txt" for item in blockers + actions)
    assert not any("customer portal" in action.task_description.lower() for action in actions)


def test_document_generator_marks_action_origin_status_and_related_issue(tmp_path):
    store, chunker, embedder, orch, _ = _setup_temp_pipeline(tmp_path)
    _add_text_doc(
        store,
        chunker,
        embedder,
        "doc_cloudcrm",
        "cloudcrm_sprint.txt",
        (
            "BLOCKER: T004 CloudCRM Webhook Integration is waiting on vendor sandbox credentials.\n"
            "ACT-05: Automated UAT Regression Suite cannot start until T004 is unblocked.\n"
            "Assignee: Sneha Kulkarni | Priority: High | Due Date: 2026-06-10"
        ),
    )

    blockers, actions = orch.blocker_agent.run()
    bundle = orch.doc_agent.run(blockers=blockers, action_items=actions, risks=[])

    assert len(bundle.action_items) == 1
    action = bundle.action_items[0]
    assert action.origin == "Explicitly Assigned"
    assert action.status == "Blocked"
    assert action.related_risk_or_blocker == blockers[0].id


def test_risk_items_expose_video_likelihood_impact_scoring():
    risk = RiskItem(
        id="RSK-01",
        risk_title="Service dependency",
        description="A high-impact dependency may delay delivery.",
        category="dependency",
        probability="Suggested: High",
        impact="Medium",
    )

    assert risk.likelihood_score == 3
    assert risk.impact_score == 2
    assert risk.risk_score == 6
    assert risk.risk_band == "High"
    assert risk.model_dump()["risk_score"] == 6


def test_class_example_1_payment_api_delay_action_and_decision(tmp_path):
    store, chunker, embedder, orch, _ = _setup_temp_pipeline(tmp_path)
    _add_text_doc(
        store,
        chunker,
        embedder,
        "doc_ex1",
        "sprint_update.txt",
        (
            "The payment API is still not available. "
            "The frontend team is waiting for it. "
            "The backend team will provide the API by Friday. "
            "The product manager needs to approve the payment flow."
        ),
    )

    bundle = orch.doc_agent.run()

    # 1. Payment requirement story present; unrelated recognized features absent
    assert any("payment" in f"{s.title} {s.i_want_to}".lower() for s in bundle.user_stories)
    all_story_titles = " ".join(s.title.lower() for s in bundle.user_stories)
    assert "login" not in all_story_titles
    assert "dashboard" not in all_story_titles

    # 2. Risk that payment API delay may affect frontend integration
    assert len(bundle.risk_register) >= 1
    risk = bundle.risk_register[0]
    risk_blob = f"{risk.risk_title} {risk.description} {risk.cause}".lower()
    assert "payment" in risk_blob
    assert "frontend" in risk_blob
    assert risk.source_reference == "sprint_update.txt"
    assert risk.probability == "Not specified" or "Suggested" in risk.probability
    assert risk.review_status == "draft"

    # 3. Action item: Backend Team, provide API, Friday, Pending
    assert len(bundle.action_items) >= 1
    act = bundle.action_items[0]
    assert "backend" in act.assignee.lower()
    assert "api" in act.task_description.lower()
    assert act.due_date == "Friday"
    assert act.status.lower() == "pending"
    assert act.priority == "Not specified" or "Suggested" in act.priority
    assert act.source_reference == "sprint_update.txt"

    # 4. Pending decision: Product Manager, approve payment flow
    assert len(bundle.pending_decisions) >= 1
    dec = bundle.pending_decisions[0]
    assert "product manager" in dec.decision_maker.lower()
    assert "payment flow" in dec.decision_needed.lower()
    assert dec.status == "Pending"
    assert dec.source_reference == "sprint_update.txt"
    assert dec.supporting_sentence


def test_class_example_2_students_attendance_suggested_benefit(tmp_path):
    store, chunker, embedder, orch, _ = _setup_temp_pipeline(tmp_path)
    _add_text_doc(
        store,
        chunker,
        embedder,
        "doc_ex2",
        "student_reqs.txt",
        "Students requested a way to view their attendance.",
    )

    bundle = orch.doc_agent.run()
    assert len(bundle.user_stories) >= 1
    story = bundle.user_stories[0]
    assert "student" in story.as_a.lower()
    assert "attendance" in story.i_want_to.lower()
    assert "suggested" in story.so_that.lower()
    assert story.source_reference == "student_reqs.txt"
    assert "attendance" in (story.supporting_sentence or "").lower()


def test_class_example_3_sprint_meeting_notes_owners_and_due_dates(tmp_path):
    store, chunker, embedder, orch, _ = _setup_temp_pipeline(tmp_path)
    notes_path = settings.samples_dir / "sprint_meeting_notes.txt"
    text, meta = DocumentParser.parse(notes_path)
    chunks = chunker.chunk_document(text, "doc_notes_real", meta)
    for c in chunks:
        c.source_name = notes_path.name
    embeddings = embedder.embed_documents([c.content for c in chunks])
    store.add_chunks(chunks, embeddings)

    bundle = orch.run_documentation_pipeline()
    assert isinstance(bundle, dict)
    actions = bundle["action_items"]
    assert len(actions) >= 4

    owners = {a["assignee"] for a in actions}
    due_dates = {a["due_date"] for a in actions}
    for expected_owner in ("Alex", "Priya", "David", "Elena"):
        assert expected_owner in owners
    for expected_due in ("Wednesday", "Nov 13", "Nov 14", "Nov 15", "Nov 16"):
        assert expected_due in due_dates


def test_empty_or_non_requirement_text_returns_empty_stories_with_message(tmp_path):
    store, chunker, embedder, orch, _ = _setup_temp_pipeline(tmp_path)
    _add_text_doc(
        store,
        chunker,
        embedder,
        "doc_misc",
        "misc_memo.txt",
        "Thursday coffee inventory check completed cleanly.",
    )
    bundle = orch.doc_agent.run()
    assert bundle.user_stories == []
    assert bundle.message is not None


def test_documentation_persistence_review_and_exports(tmp_path):
    import app.api.routes_agents as routes_agents
    import app.api.routes_export as routes_export

    store, chunker, embedder, orch, _ = _setup_temp_pipeline(tmp_path)
    _add_text_doc(
        store,
        chunker,
        embedder,
        "doc_rev1",
        "review_sample.txt",
        (
            "Students and Instructors need a dashboard to view grades. "
            "The payment API is still not available. The frontend team is waiting for it. "
            "The backend team will provide the API by Friday. "
            "The product manager needs to approve the payment flow."
        ),
    )

    orig_orch_a, orig_vs_a = routes_agents.orchestrator, routes_agents.vector_store
    orig_orch_e = routes_export.orchestrator
    routes_agents.orchestrator = orch
    routes_agents.vector_store = store
    routes_export.orchestrator = orch

    client = TestClient(app)
    try:
        # Run standalone documentation endpoint
        r_doc = client.post("/api/agents/documentation")
        assert r_doc.status_code == 200
        doc_data = r_doc.json()
        # Different roles get distinct stories
        roles = {s["as_a"] for s in doc_data["user_stories"]}
        assert "Student" in roles and "Instructor" in roles
        # Standalone endpoint populates risk_register and action_items too
        assert len(doc_data["risk_register"]) >= 1
        assert len(doc_data["blockers"]) >= 1
        assert len(doc_data["action_items"]) >= 1
        assert len(doc_data["pending_decisions"]) >= 1

        story_id = doc_data["user_stories"][0]["id"]
        blocker_id = doc_data["blockers"][0]["id"]
        dec_id = doc_data["pending_decisions"][0]["id"]

        # Approve story and reject decision
        p1 = client.patch(
            f"/api/agents/documentation/user_stories/{story_id}",
            json={"review_status": "approved", "title": "Approved Dashboard Story"},
        )
        assert p1.status_code == 200
        p2 = client.patch(
            f"/api/agents/documentation/pending_decisions/{dec_id}",
            json={"review_status": "rejected"},
        )
        assert p2.status_code == 200
        p3 = client.patch(
            f"/api/agents/documentation/blockers/{blocker_id}",
            json={"review_status": "approved"},
        )
        assert p3.status_code == 200

        # Simulate server restart by constructing a new Orchestrator pointing at same tmp_path
        restarted_orch = ProjectIntelligenceOrchestrator(store, HybridRetriever(store, embedder), orch.llm)
        reloaded = restarted_orch.get_documentation()
        assert reloaded["user_stories"][0]["review_status"] == "approved"
        assert reloaded["user_stories"][0]["title"] == "Approved Dashboard Story"
        assert reloaded["blockers"][0]["review_status"] == "approved"
        assert reloaded["pending_decisions"][0]["review_status"] == "rejected"

        # Test exports with approved_only=true vs false
        csv_all = client.get("/api/export/csv?approved_only=false")
        assert csv_all.status_code == 200
        assert "Blocker" in csv_all.text
        assert "Pending Decision" in csv_all.text

        csv_app = client.get("/api/export/csv?approved_only=true")
        assert csv_app.status_code == 200
        assert "Approved Dashboard Story" in csv_app.text
        assert "Pending Decision" not in csv_app.text

        md_app = client.get("/api/export/markdown?approved_only=true")
        assert md_app.status_code == 200
        assert "Approved Dashboard Story" in md_app.text

        json_app = client.get("/api/export/json?approved_only=true")
        assert json_app.status_code == 200
        assert len(json_app.json()["documentation"]["user_stories"]) == 1
        assert len(json_app.json()["documentation"]["blockers"]) >= 1
        assert len(json_app.json()["documentation"]["pending_decisions"]) == 0

        blocker_csv = client.get("/api/export/csv?artifact=blockers&approved_only=true")
        assert blocker_csv.status_code == 200
        assert "Suggested Resolution" in blocker_csv.text
        assert "payment API" in blocker_csv.text

        blocker_excel = client.get("/api/export/excel?artifact=blockers&approved_only=true")
        assert blocker_excel.status_code == 200
        blocker_workbook = load_workbook(BytesIO(blocker_excel.content), read_only=True)
        assert blocker_workbook.sheetnames == ["Blockers"]
        assert blocker_workbook["Blockers"].max_row >= 2
        blocker_workbook.close()

        story_csv = client.get("/api/export/csv?artifact=user_stories&approved_only=true")
        assert story_csv.status_code == 200
        assert "Approved Dashboard Story" in story_csv.text
        assert "Acceptance Criteria" in story_csv.text

        story_excel = client.get("/api/export/excel?artifact=user_stories&approved_only=true")
        assert story_excel.status_code == 200
        story_workbook = load_workbook(BytesIO(story_excel.content), read_only=True)
        assert story_workbook.sheetnames == ["User Stories"]
        assert story_workbook["User Stories"].max_row == 2
        story_workbook.close()

        full_workbook = client.get("/api/export/excel")
        assert full_workbook.status_code == 200
        workbook = load_workbook(BytesIO(full_workbook.content), read_only=True)
        assert workbook.sheetnames == ["User Stories", "Risk Register", "Blockers", "Action Items", "Pending Decisions"]
        workbook.close()
    finally:
        routes_agents.orchestrator = orig_orch_a
        routes_agents.vector_store = orig_vs_a
        routes_export.orchestrator = orig_orch_e


def test_conversational_assistant_milestone3_prompts_and_validation(tmp_path):
    store, chunker, embedder, orch, assistant = _setup_temp_pipeline(tmp_path)
    for f in sorted(settings.samples_dir.glob("*.*")):
        if DocumentParser.is_supported(f):
            text, meta = DocumentParser.parse(f)
            chunks = chunker.chunk_document(text, f"sample_{f.stem}", meta)
            embeddings = embedder.embed_documents([c.content for c in chunks])
            store.add_chunks(chunks, embeddings)

    q1 = assistant.answer_query(ChatQuery(query="Are we on track?", top_k=5))
    assert q1.grounded is True
    assert len(q1.sources) > 0
    assert "scope clarity" in q1.answer.lower() or "timeline risk" in q1.answer.lower()

    q2 = assistant.answer_query(ChatQuery(query="What are our biggest risks?", top_k=5))
    assert q2.grounded is True
    assert q2.intent == "risks"
    assert len(q2.sources) > 0

    q3 = assistant.answer_query(ChatQuery(query="What is the recipe for chocolate cake?", top_k=5))
    assert q3.grounded is False
    assert q3.sources == []
