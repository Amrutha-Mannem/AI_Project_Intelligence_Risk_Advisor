import copy
import csv
import io
from typing import Optional, List, Dict, Any
from fastapi import APIRouter, Response, HTTPException, Query
from fastapi.responses import JSONResponse
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from pydantic import BaseModel
from app.config import settings
from app.deps import orchestrator, llm_provider
from app.models.project import RiskItem

router = APIRouter(prefix="/api/export", tags=["Export & Settings"])


class KeyUpdateRequest(BaseModel):
    gemini_api_key: Optional[str] = None
    openai_api_key: Optional[str] = None
    gemini_model: Optional[str] = None
    clear_gemini: bool = False
    clear_openai: bool = False
    test_connection: bool = False
    persist_env: bool = False


def _filter_approved(items: List[Dict[str, Any]], approved_only: bool) -> List[Dict[str, Any]]:
    if not approved_only:
        return items
    return [item for item in items if (item.get("review_status") or "draft").lower() == "approved"]


def _get_export_context(approved_only: bool = False) -> Dict[str, Any]:
    analysis = orchestrator.get_latest_analysis()
    persisted_doc = orchestrator.get_documentation()
    if not analysis and not persisted_doc:
        raise HTTPException(
            status_code=400,
            detail="No project analysis or documentation available. Run the multi-agent pipeline first.",
        )

    base = copy.deepcopy(analysis) if analysis else {}
    docs = copy.deepcopy(persisted_doc or base.get("documentation") or {})

    user_stories = _filter_approved(docs.get("user_stories", []), approved_only)
    risk_register = _filter_approved(
        docs.get("risk_register") or base.get("risks", []),
        approved_only,
    )
    risk_register = [RiskItem.model_validate(item).model_dump() for item in risk_register]
    blockers = _filter_approved(
        docs.get("blockers") or base.get("blockers", []),
        approved_only,
    )
    action_items = _filter_approved(
        docs.get("action_items") or base.get("action_items", []),
        approved_only,
    )
    pending_decisions = _filter_approved(docs.get("pending_decisions", []), approved_only)

    docs["user_stories"] = user_stories
    docs["risk_register"] = risk_register
    docs["blockers"] = blockers
    docs["action_items"] = action_items
    docs["pending_decisions"] = pending_decisions
    base["documentation"] = docs
    base["risks"] = risk_register
    base["blockers"] = blockers
    base["action_items"] = action_items
    base["pending_decisions"] = pending_decisions
    base["approved_only"] = approved_only
    return base


def _artifact_export_rows(artifact: str, docs: Dict[str, Any]) -> tuple[List[str], List[List[Any]]]:
    if artifact == "user_stories":
        headers = [
            "ID", "Feature / Module", "Title", "Role", "User Story", "Acceptance Criteria",
            "Priority", "Status", "Review Status", "Source File", "Evidence",
        ]
        rows = [
            [
                item.get("id", ""),
                item.get("epic_tag") or item.get("title", ""),
                item.get("title", ""),
                item.get("as_a", ""),
                f"As a {item.get('as_a', '')}, I want {item.get('i_want_to', '')}, so that {item.get('so_that', '')}",
                "\n".join(item.get("acceptance_criteria", [])),
                item.get("priority", "Not specified"),
                item.get("status", "Draft"),
                item.get("review_status", "draft"),
                item.get("source_reference", "Not specified"),
                item.get("supporting_sentence", ""),
            ]
            for item in docs.get("user_stories", [])
        ]
        return headers, rows

    if artifact == "risk_register":
        headers = [
            "ID", "Description", "Category", "Likelihood", "Impact", "Likelihood Score",
            "Impact Score", "Score (1-9)", "Severity Band", "Mitigation", "Owner",
            "Status", "Review Status", "Source File", "Evidence",
        ]
        rows = [
            [
                item.get("id", ""),
                item.get("risk_title", ""),
                item.get("category", ""),
                item.get("probability", "Not specified"),
                item.get("impact", "Not specified"),
                item.get("likelihood_score", ""),
                item.get("impact_score", ""),
                item.get("risk_score", ""),
                item.get("risk_band", "Not specified"),
                item.get("mitigation_strategy", ""),
                item.get("owner", "Not specified"),
                item.get("status", "identified"),
                item.get("review_status", "draft"),
                item.get("source_reference", "Not specified"),
                item.get("supporting_sentence", ""),
            ]
            for item in docs.get("risk_register", [])
        ]
        return headers, rows

    if artifact == "action_items":
        headers = [
            "ID", "Description", "Related Issue", "Assigned Person", "Priority",
            "Due Date", "Origin", "Status", "Review Status", "Source File", "Evidence",
        ]
        rows = [
            [
                item.get("id", ""),
                item.get("task_description", ""),
                item.get("related_risk_or_blocker") or "None",
                item.get("assignee", "Not specified"),
                item.get("priority", "Not specified"),
                item.get("due_date", "Not specified"),
                item.get("origin", "Not specified"),
                item.get("status", "Pending"),
                item.get("review_status", "draft"),
                item.get("source_reference", "Not specified"),
                item.get("supporting_sentence", ""),
            ]
            for item in docs.get("action_items", [])
        ]
        return headers, rows

    if artifact == "blockers":
        headers = [
            "ID", "Title", "Description", "Severity", "Assigned Owner",
            "Impacted Deliverable", "Suggested Resolution", "Status",
            "Review Status", "Source File", "Evidence",
        ]
        rows = [
            [
                item.get("id", ""),
                item.get("title", ""),
                item.get("description", ""),
                item.get("severity", "Not specified"),
                item.get("assigned_owner", "Not specified"),
                item.get("impacted_deliverable", "Not specified"),
                item.get("suggested_resolution", ""),
                item.get("status", "open"),
                item.get("review_status", "draft"),
                item.get("source_reference", "Not specified"),
                item.get("supporting_sentence", ""),
            ]
            for item in docs.get("blockers", [])
        ]
        return headers, rows

    if artifact == "pending_decisions":
        headers = [
            "ID", "Decision Needed", "Decision Maker", "Status", "Review Status",
            "Source File", "Evidence",
        ]
        rows = [
            [
                item.get("id", ""),
                item.get("decision_needed", ""),
                item.get("decision_maker", "Not specified"),
                item.get("status", "Pending"),
                item.get("review_status", "draft"),
                item.get("source_reference", "Not specified"),
                item.get("supporting_sentence", ""),
            ]
            for item in docs.get("pending_decisions", [])
        ]
        return headers, rows

    raise HTTPException(status_code=400, detail=f"Unsupported documentation artifact: {artifact}")


def _spreadsheet_safe(value: Any) -> Any:
    if isinstance(value, (list, tuple)):
        value = "\n".join(str(part) for part in value)
    if isinstance(value, str) and value.startswith(("=", "+", "-", "@", "\t", "\r")):
        return f"'{value}"
    return value


def _documentation_workbook(data: Dict[str, Any], artifact: Optional[str] = None) -> bytes:
    docs = data.get("documentation", {})
    artifacts = [artifact] if artifact else [
        "user_stories", "risk_register", "blockers", "action_items", "pending_decisions"
    ]
    sheet_names = {
        "user_stories": "User Stories",
        "risk_register": "Risk Register",
        "blockers": "Blockers",
        "action_items": "Action Items",
        "pending_decisions": "Pending Decisions",
    }

    workbook = Workbook()
    workbook.remove(workbook.active)
    for artifact_name in artifacts:
        headers, rows = _artifact_export_rows(artifact_name, docs)
        sheet = workbook.create_sheet(sheet_names[artifact_name])
        sheet.append(headers)
        for row in rows:
            sheet.append([_spreadsheet_safe(value) for value in row])
        sheet.freeze_panes = "A2"
        sheet.auto_filter.ref = sheet.dimensions
        sheet.sheet_view.showGridLines = False
        for cell in sheet[1]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill(fill_type="solid", fgColor="1F4E78")
        for column in sheet.columns:
            width = max((len(str(cell.value or "")) for cell in column), default=0)
            sheet.column_dimensions[column[0].column_letter].width = min(max(width + 2, 12), 60)

    output = io.BytesIO()
    workbook.save(output)
    return output.getvalue()


@router.post("/settings/keys")
async def update_api_keys(req: KeyUpdateRequest):
    llm_provider.update_keys(
        gemini_key=req.gemini_api_key,
        openai_key=req.openai_api_key,
        gemini_model=req.gemini_model,
        clear_gemini=req.clear_gemini,
        clear_openai=req.clear_openai,
        persist_env=req.persist_env,
    )
    verification = llm_provider.test_connections() if req.test_connection else None
    return {
        "status": "success",
        "active_provider": llm_provider.get_active_provider_name(),
        "gemini_model": llm_provider.gemini_model,
        "gemini_configured": bool(llm_provider.gemini_key),
        "openai_configured": bool(llm_provider.openai_key),
        "last_error": llm_provider.last_error,
        "verification": verification,
    }


@router.get("/status")
async def get_system_status():
    return {
        "active_provider": llm_provider.get_active_provider_name(),
        "gemini_model": llm_provider.gemini_model,
        "gemini_configured": bool(llm_provider.gemini_key),
        "openai_configured": bool(llm_provider.openai_key),
        "last_error": llm_provider.last_error,
    }


@router.get("/markdown")
async def export_markdown_report(approved_only: bool = Query(default=False)):
    data = _get_export_context(approved_only=approved_only)
    scope = data.get("scope_report", {})
    forecast = data.get("delivery_forecast", {})
    health = data.get("health_report", {})
    risks = data.get("risks", [])
    blockers = data.get("blockers", [])
    actions = data.get("action_items", [])
    docs = data.get("documentation", {})
    user_stories = docs.get("user_stories", [])
    pending_decisions = docs.get("pending_decisions", [])

    md_lines = [
        "# AI Project Intelligence & Risk Advisor Report",
        f"**Filter Mode:** {'Approved Items Only' if approved_only else 'All Generated Items'}",
        f"**Project Title:** {scope.get('project_title', 'Project Intelligence')}",
        f"**Objective:** {scope.get('project_objective', 'Not specified')}",
        f"**Overall Health:** {health.get('overall_score', 'N/A')}/100 ({health.get('health_grade', 'N/A')} — {health.get('overall_tier', 'N/A')})",
        f"**Delivery Forecast:** {forecast.get('forecast_status', 'Not specified')} (Estimated delay: {forecast.get('predicted_delay_days', 0)} days)",
        "\n---\n",
        "## Executive Summary",
        health.get("executive_summary", "Run full pipeline for executive summary."),
        "\n## Health Dimension Breakdown",
    ]

    for cat in health.get("categories", []):
        qual = f" [{cat.get('qualitative_status')}]" if cat.get("qualitative_status") else ""
        md_lines.append(f"- **{cat.get('category_name')}:** {cat.get('score')}/100{qual} [{cat.get('status', '').upper()}]")
        if cat.get("explanation"):
            md_lines.append(f"  *Details:* {cat.get('explanation')}")
        md_lines.append(f"  *Advice:* {cat.get('improvement_advice')}")

    md_lines.append("\n## Risk Register")
    md_lines.append("| ID | Risk | Cause | Impact | Probability | Severity | Status | Owner | Mitigation | Review | Source | Supporting Sentence |")
    md_lines.append("|---|---|---|---|---|---|---|---|---|---|---|---|")
    for r in risks:
        md_lines.append(
            f"| {r.get('id')} | {r.get('risk_title')} | {r.get('cause', 'Not specified')} | "
            f"{r.get('impact', 'Not specified')} | {r.get('probability', 'Not specified')} | {r.get('severity_score')} | "
            f"{r.get('status')} | {r.get('owner', 'Not specified')} | {r.get('mitigation_strategy')} | "
            f"{r.get('review_status', 'draft')} | {r.get('source_reference', 'Not specified')} | "
            f"{r.get('supporting_sentence', '')} |"
        )

    md_lines.append("\n## Active Blockers & Impediments")
    md_lines.append("| ID | Blocker Title | Severity | Owner | Impacted Milestone | Suggested Resolution | Source |")
    md_lines.append("|---|---|---|---|---|---|---|")
    for b in blockers:
        md_lines.append(
            f"| {b.get('id')} | {b.get('title')} | {b.get('severity')} | {b.get('assigned_owner')} | "
            f"{b.get('impacted_deliverable')} | {b.get('suggested_resolution')} | {b.get('source_reference', 'Not specified')} |"
        )

    md_lines.append("\n## Action Items & Next Steps")
    md_lines.append("| ID | Action | Owner | Deadline | Priority | Status | Linked Risk | Review | Source | Supporting Sentence |")
    md_lines.append("|---|---|---|---|---|---|---|---|---|---|")
    for a in actions:
        md_lines.append(
            f"| {a.get('id')} | {a.get('task_description')} | {a.get('assignee', 'Not specified')} | "
            f"{a.get('due_date', 'Not specified')} | {a.get('priority', 'Not specified')} | "
            f"{a.get('status', 'Pending')} | {a.get('related_risk_or_blocker') or 'None'} | "
            f"{a.get('review_status', 'draft')} | {a.get('source_reference', 'Not specified')} | "
            f"{a.get('supporting_sentence', '')} |"
        )

    md_lines.append("\n## Pending Decisions")
    md_lines.append("| ID | Decision Needed | Decision Maker | Status | Review | Source | Supporting Sentence |")
    md_lines.append("|---|---|---|---|---|---|---|")
    for d in pending_decisions:
        md_lines.append(
            f"| {d.get('id')} | {d.get('decision_needed')} | {d.get('decision_maker', 'Not specified')} | "
            f"{d.get('status', 'Pending')} | {d.get('review_status', 'draft')} | "
            f"{d.get('source_reference', 'Not specified')} | {d.get('supporting_sentence', '')} |"
        )

    md_lines.append("\n## Generated Agile User Stories")
    for us in user_stories:
        pts = f"{us.get('estimated_story_points')} pts - " if us.get("estimated_story_points") else ""
        md_lines.append(
            f"### {us.get('id')}: {us.get('title')} ({pts}{us.get('priority', 'Not specified')}) "
            f"[{us.get('review_status', 'draft').upper()}]"
        )
        md_lines.append(f"- **As a:** {us.get('as_a')}")
        md_lines.append(f"- **I want:** {us.get('i_want_to')}")
        md_lines.append(f"- **So that:** {us.get('so_that')}")
        md_lines.append(f"- **Source:** {us.get('source_reference', 'Not specified')}")
        md_lines.append(f"- **Supporting Sentence:** {us.get('supporting_sentence', '')}")
        md_lines.append("- **Acceptance Criteria:**")
        for ac in us.get("acceptance_criteria", []):
            md_lines.append(f"  - {ac}")
        md_lines.append("")

    content = "\n".join(md_lines)
    return Response(
        content=content,
        media_type="text/markdown",
        headers={"Content-Disposition": "attachment; filename=project_intelligence_report.md"},
    )


@router.get("/json")
async def export_json_report(approved_only: bool = Query(default=False)):
    return JSONResponse(
        content=_get_export_context(approved_only=approved_only),
        headers={"Content-Disposition": "attachment; filename=project_intelligence_data.json"},
    )


@router.get("/csv")
async def export_csv_report(
    approved_only: bool = Query(default=False),
    artifact: Optional[str] = Query(default=None),
):
    data = _get_export_context(approved_only=approved_only)
    docs = data.get("documentation", {})

    buf = io.StringIO()
    writer = csv.writer(buf)
    if artifact:
        headers, rows = _artifact_export_rows(artifact, docs)
        writer.writerow(headers)
        writer.writerows([[_spreadsheet_safe(value) for value in row] for row in rows])
        return Response(
            content=buf.getvalue(),
            media_type="text/csv",
            headers={"Content-Disposition": f"attachment; filename={artifact}.csv"},
        )

    writer.writerow([
        "Artifact Type",
        "ID",
        "Title / Action / Decision",
        "Role / Owner / Decision Maker",
        "Cause / Feature",
        "Benefit / Mitigation / Due Date",
        "Probability / Priority",
        "Impact / Linked Risk",
        "Status",
        "Review Status",
        "Source File",
        "Supporting Sentence",
    ])

    for us in docs.get("user_stories", []):
        writer.writerow([
            "User Story",
            us.get("id", ""),
            us.get("title", ""),
            us.get("as_a", ""),
            us.get("i_want_to", ""),
            us.get("so_that", ""),
            us.get("priority", "Not specified"),
            us.get("epic_tag", ""),
            "N/A",
            us.get("review_status", "draft"),
            us.get("source_reference", "Not specified"),
            us.get("supporting_sentence", ""),
        ])

    for r in docs.get("risk_register", []):
        writer.writerow([
            "Risk Register",
            r.get("id", ""),
            r.get("risk_title", ""),
            r.get("owner", "Not specified"),
            r.get("cause", "Not specified"),
            r.get("mitigation_strategy", ""),
            r.get("probability", "Not specified"),
            r.get("impact", "Not specified"),
            r.get("status", "identified"),
            r.get("review_status", "draft"),
            r.get("source_reference", "Not specified"),
            r.get("supporting_sentence", ""),
        ])

    for blocker in docs.get("blockers", []):
        writer.writerow([
            "Blocker",
            blocker.get("id", ""),
            blocker.get("title", ""),
            blocker.get("assigned_owner", "Not specified"),
            blocker.get("impacted_deliverable", "Not specified"),
            blocker.get("suggested_resolution", ""),
            blocker.get("severity", "Not specified"),
            blocker.get("impacted_deliverable", "Not specified"),
            blocker.get("status", "open"),
            blocker.get("review_status", "draft"),
            blocker.get("source_reference", "Not specified"),
            blocker.get("supporting_sentence", ""),
        ])

    for a in docs.get("action_items", []):
        writer.writerow([
            "Action Item",
            a.get("id", ""),
            a.get("task_description", ""),
            a.get("assignee", "Not specified"),
            "N/A",
            a.get("due_date", "Not specified"),
            a.get("priority", "Not specified"),
            a.get("related_risk_or_blocker") or "",
            a.get("status", "Pending"),
            a.get("review_status", "draft"),
            a.get("source_reference", "Not specified"),
            a.get("supporting_sentence", ""),
        ])

    for d in docs.get("pending_decisions", []):
        writer.writerow([
            "Pending Decision",
            d.get("id", ""),
            d.get("decision_needed", ""),
            d.get("decision_maker", "Not specified"),
            "N/A",
            "N/A",
            "N/A",
            "N/A",
            d.get("status", "Pending"),
            d.get("review_status", "draft"),
            d.get("source_reference", "Not specified"),
            d.get("supporting_sentence", ""),
        ])

    return Response(
        content=buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=project_documentation_export.csv"},
    )


@router.get("/excel")
async def export_excel_report(
    approved_only: bool = Query(default=False),
    artifact: Optional[str] = Query(default=None),
):
    data = _get_export_context(approved_only=approved_only)
    content = _documentation_workbook(data, artifact=artifact)
    filename = f"{artifact}.xlsx" if artifact else "project_documentation_workbook.xlsx"
    return Response(
        content=content,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )
