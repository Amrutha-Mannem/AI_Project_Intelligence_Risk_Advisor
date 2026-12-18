from typing import List, Optional
from fastapi import APIRouter, HTTPException, Query
from app.deps import orchestrator, vector_store

router = APIRouter(prefix="/api/health", tags=["Project Health Scoring"])


@router.get("/score")
async def get_health_score(
    document_ids: Optional[List[str]] = Query(default=None),
    refresh: bool = Query(default=False),
):
    if len(vector_store.chunks) == 0:
        raise HTTPException(status_code=400, detail="No project documents available to compute health.")

    latest = orchestrator.get_latest_analysis()
    all_doc_ids = {c.document_id for c in vector_store.chunks}
    target_doc_ids = set(document_ids) if document_ids else all_doc_ids
    latest_corpus = set((latest or {}).get("corpus", {}).get("document_ids") or [])
    corpus_changed = target_doc_ids != latest_corpus

    if refresh or not latest or corpus_changed:
        latest = orchestrator.run_full_pipeline(document_ids=document_ids)

    report = dict(latest.get("health_report", {}))
    report["corpus"] = latest.get("corpus", {})
    report["engine_used"] = latest.get("engine_used")
    report["llm_error"] = latest.get("llm_error")
    return report
