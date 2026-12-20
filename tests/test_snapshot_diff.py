from fastapi.testclient import TestClient
from main import app
from app.analytics.snapshot_diff import SnapshotDiffEngine


def test_snapshot_diff_engine_across_two_uploads():
    engine = SnapshotDiffEngine()
    engine.record_upload_events(added_files=["spec_v1.txt"], replaced_files=[])

    analysis_v1 = {
        "health_report": {"overall_score": 64.0, "health_grade": "C (At Risk)"},
        "delivery_forecast": {"forecast_status": "At Risk", "predicted_delay_days": 10},
        "action_items": [
            {"id": "A1", "task_description": "Set up server", "assignee": "Rahul", "status": "done"},
            {"id": "A2", "task_description": "Finish e-pass", "assignee": "Ananya", "status": "in_progress"},
        ],
        "blockers": [
            {"id": "B1", "title": "Payment gateway pending", "status": "open", "suggested_resolution": "Accounts approval"},
        ],
        "risks": [
            {"id": "RR-1", "risk_title": "Payment gateway delay", "probability": "High", "impact": "High", "status": "identified"},
        ],
        "decisions": [],
    }

    diff1 = engine.create_snapshot(analysis_v1, total_documents=1, total_chunks=10, analysis_date="2027-01-22")
    assert diff1 is None  # First snapshot has no previous snapshot to diff against

    # Second incremental upload: replaces spec_v1.txt, adds week8.txt
    engine.record_upload_events(added_files=["week8.txt"], replaced_files=["spec_v1.txt"])
    analysis_v2 = {
        "health_report": {"overall_score": 70.0, "health_grade": "B (Good)"},
        "delivery_forecast": {"forecast_status": "At Risk", "predicted_delay_days": 5},
        "action_items": [
            {"id": "A1", "task_description": "Set up server", "assignee": "Rahul", "status": "done"},
            {"id": "A2", "task_description": "Finish e-pass", "assignee": "Ananya", "status": "done"},
            {"id": "A3", "task_description": "Load test", "assignee": "Sameer", "status": "todo"},
        ],
        "blockers": [
            {"id": "B1", "title": "Payment gateway pending", "status": "resolved", "suggested_resolution": "Approved by accounts"},
            {"id": "B2", "title": "Sponsor logos pending", "status": "open", "suggested_resolution": "Follow up"},
        ],
        "risks": [
            {"id": "RR-2", "risk_title": "Internal exams", "probability": "High", "impact": "Medium", "status": "identified"},
        ],
        "decisions": [
            {"id": "D1", "title": "Results screen", "status": "decided", "outcome": "Separate tab"},
        ],
    }

    diff2 = engine.create_snapshot(analysis_v2, total_documents=2, total_chunks=18, analysis_date="2027-01-29")
    assert diff2 is not None
    assert diff2["health_score_prev"] == 64.0
    assert diff2["health_score_curr"] == 70.0
    assert diff2["health_score_delta"] == 6.0
    assert diff2["tasks_done_prev"] == 1
    assert diff2["tasks_done_curr"] == 2
    assert diff2["added_files"] == ["week8.txt"]
    assert diff2["replaced_files"] == ["spec_v1.txt"]
    assert len(diff2["blockers_resolved"]) == 1
    assert len(diff2["blockers_added"]) == 1
    assert len(diff2["actions_done"]) == 1
    assert len(diff2["actions_added"]) == 1
    assert len(diff2["risks_cleared"]) == 1
    assert len(diff2["risks_added"]) == 1
    assert len(diff2["decisions_taken"]) == 1

    summary_text = engine.format_diff_summary_text()
    assert "What Changed in the Latest Upload" in summary_text
    assert "Health score: 64.0 -> 70.0 (+6.0" in summary_text


def test_api_incremental_upload_and_diff_summary_export():
    client = TestClient(app)
    client.delete("/api/ingest/clear")

    res1 = client.post(
        "/api/ingest/upload?mode=new",
        files={"files": ("notes.txt", b"Project goal: Build FestFlow app.\nRisk: Payment gateway pending.", "text/plain")},
    )
    assert res1.status_code == 200
    assert res1.json()[0]["status"] == "success"

    # Replace same-named file in add mode
    res2 = client.post(
        "/api/ingest/upload?mode=add",
        files={"files": ("notes.txt", b"Project goal: Build FestFlow app.\nPayment gateway approved.", "text/plain")},
    )
    assert res2.status_code == 200
    docs = client.get("/api/ingest/documents").json()
    assert len(docs) == 1
    assert docs[0]["file_name"] == "notes.txt"

    export_res = client.get("/api/export/diff-summary")
    assert export_res.status_code == 200
