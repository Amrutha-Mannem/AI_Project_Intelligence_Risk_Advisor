from typing import Dict, Any
from fastapi import APIRouter, HTTPException
from app.deps import orchestrator, vector_store

router = APIRouter(prefix="/api/agents", tags=["Multi-Agent Pipeline"])


def _require_docs():
    if len(vector_store.chunks) == 0:
        raise HTTPException(
            status_code=400,
            detail="Knowledge base is empty. Upload documents or load sample artifacts first.",
        )


@router.post("/run")
async def run_full_pipeline() -> Dict[str, Any]:
    _require_docs()
    return orchestrator.run_full_pipeline()


@router.get("/latest")
async def get_latest_analysis():
    latest = orchestrator.get_latest_analysis()
    if not latest:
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
async def run_scope_agent():
    _require_docs()
    data = orchestrator.scope_agent.run().model_dump()
    data["engine_used"] = orchestrator.scope_agent.last_engine_used
    data["llm_error"] = orchestrator.scope_agent.last_llm_error
    return data


@router.post("/risks")
async def run_risk_agent():
    _require_docs()
    risks, forecast = orchestrator.risk_agent.run()
    return {
        "risks": [r.model_dump() for r in risks],
        "delivery_forecast": forecast.model_dump(),
        "engine_used": orchestrator.risk_agent.last_engine_used,
        "llm_error": orchestrator.risk_agent.last_llm_error,
    }


@router.post("/blockers")
async def run_blocker_agent():
    _require_docs()
    blockers, action_items = orchestrator.blocker_agent.run()   # fixed: was self_b typo
    return {
        "blockers": [b.model_dump() for b in blockers],
        "action_items": [a.model_dump() for a in action_items],
        "engine_used": orchestrator.blocker_agent.last_engine_used,
        "llm_error": orchestrator.blocker_agent.last_llm_error,
    }


@router.post("/documentation")
async def run_documentation_agent():
    _require_docs()
    doc_bundle = orchestrator.doc_agent.run()
    data = doc_bundle.model_dump()
    data["engine_used"] = orchestrator.doc_agent.last_engine_used
    data["llm_error"] = orchestrator.doc_agent.last_llm_error
    return data
