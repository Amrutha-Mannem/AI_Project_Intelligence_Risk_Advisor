from typing import List, Optional
from fastapi import APIRouter, HTTPException, Query
from app.deps import orchestrator, vector_store

router = APIRouter(prefix="/api/health", tags=["Project Health Scoring"])


@router.get("/score")
async def get_health_score(document_ids: Optional[List[str]] = Query(default=None)):
    latest = orchestrator.get_latest_analysis()
    latest_corpus = (latest or {}).get("corpus", {}).get("document_ids")
    corpus_changed = bool(document_ids) and set(document_ids) != set(latest_corpus or [])
    if not latest or corpus_changed:
        if len(vector_store.chunks) > 0:
            latest = orchestrator.run_full_pipeline(document_ids=document_ids)
        else:
            raise HTTPException(status_code=400, detail="No project documents available to compute health.")

    return latest.get("health_report", {})
