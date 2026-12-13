from typing import Dict, Any, List, Optional
from fastapi import APIRouter, HTTPException, Body
from pydantic import BaseModel
from app.deps import orchestrator, vector_store

router = APIRouter(prefix="/api/agents", tags=["Multi-Agent Pipeline"])


class AgentRunRequest(BaseModel):
    document_ids: Optional[List[str]] = None


class DocItemUpdateRequest(BaseModel):
    review_status: Optional[str] = None
    title: Optional[str] = None
    as_a: Optional[str] = None
    i_want_to: Optional[str] = None
    so_that: Optional[str] = None
    priority: Optional[str] = None
    risk_title: Optional[str] = None
    description: Optional[str] = None
    cause: Optional[str] = None
    probability: Optional[str] = None
    impact: Optional[str] = None
    owner: Optional[str] = None
    severity: Optional[str] = None
    assigned_owner: Optional[str] = None
    impacted_deliverable: Optional[str] = None
    suggested_resolution: Optional[str] = None
    status: Optional[str] = None
    mitigation_strategy: Optional[str] = None
    task_description: Optional[str] = None
    assignee: Optional[str] = None
    due_date: Optional[str] = None
    related_risk_or_blocker: Optional[str] = None
    origin: Optional[str] = None
    decision_needed: Optional[str] = None
    decision_maker: Optional[str] = None


def _require_docs():
    if len(vector_store.chunks) == 0:
        raise HTTPException(
            status_code=400,
            detail="Knowledge base is empty. Upload documents or load sample artifacts first.",
        )


@router.post("/run")
async def run_full_pipeline(req: Optional[AgentRunRequest] = Body(default=None)) -> Dict[str, Any]:
    _require_docs()
    doc_ids = req.document_ids if req else None
    return orchestrator.run_full_pipeline(document_ids=doc_ids)


@router.get("/latest")
async def get_latest_analysis():
    latest = orchestrator.get_latest_analysis()
    if not latest:
        doc = orchestrator.get_documentation()
        if doc:
            return {"status": "partial", "documentation": doc}
        return {"status": "empty", "message": "No analysis yet. Ingest documents and trigger pipeline."}
    return latest


@router.get("/history")
async def get_analysis_history():
    return orchestrator.get_analysis_history()


@router.get("/history/{run_id}")
async def get_history_item(run_id: str):
    data = orchestrator.get_history_item(run_id)
    if not data:
        raise HTTPException(status_code=404, detail=f"Analysis run {run_id} not found in history.")
    return data


@router.post("/scope")
async def run_scope_agent(req: Optional[AgentRunRequest] = Body(default=None)):
    _require_docs()
    doc_ids = req.document_ids if req else None
    data = orchestrator.scope_agent.run(document_ids=doc_ids).model_dump()
    data["engine_used"] = orchestrator.scope_agent.last_engine_used
    data["llm_error"] = orchestrator.scope_agent.last_llm_error
    return data


@router.post("/risks")
async def run_risk_agent(req: Optional[AgentRunRequest] = Body(default=None)):
    _require_docs()
    doc_ids = req.document_ids if req else None
    risks, forecast = orchestrator.risk_agent.run(document_ids=doc_ids)
    return {
        "risks": [r.model_dump() for r in risks],
        "delivery_forecast": forecast.model_dump(),
        "engine_used": orchestrator.risk_agent.last_engine_used,
        "llm_error": orchestrator.risk_agent.last_llm_error,
    }


@router.post("/blockers")
async def run_blocker_agent(req: Optional[AgentRunRequest] = Body(default=None)):
    _require_docs()
    doc_ids = req.document_ids if req else None
    blockers, action_items = orchestrator.blocker_agent.run(document_ids=doc_ids)
    return {
        "blockers": [b.model_dump() for b in blockers],
        "action_items": [a.model_dump() for a in action_items],
        "engine_used": orchestrator.blocker_agent.last_engine_used,
        "llm_error": orchestrator.blocker_agent.last_llm_error,
    }


@router.post("/documentation")
async def run_documentation_agent(req: Optional[AgentRunRequest] = Body(default=None)):
    _require_docs()
    doc_ids = req.document_ids if req else None
    return orchestrator.run_documentation_pipeline(document_ids=doc_ids)


@router.get("/documentation")
async def get_documentation_bundle():
    doc = orchestrator.get_documentation()
    if not doc:
        return {
            "status": "empty",
            "user_stories": [],
            "risk_register": [],
            "blockers": [],
            "action_items": [],
            "pending_decisions": [],
            "missing_documentation_gaps": [],
        }
    return doc


@router.patch("/documentation/{item_type}/{item_id}")
@router.put("/documentation/{item_type}/{item_id}")
async def update_documentation_item(item_type: str, item_id: str, req: DocItemUpdateRequest):
    updates = req.model_dump(exclude_none=True)
    try:
        updated_doc = orchestrator.update_documentation_item(item_type, item_id, updates)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    if updated_doc is None:
        raise HTTPException(status_code=404, detail=f"Documentation item {item_type}/{item_id} not found.")
    return updated_doc
