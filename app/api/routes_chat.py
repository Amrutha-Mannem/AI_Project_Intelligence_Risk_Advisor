from typing import Optional
from fastapi import APIRouter, HTTPException, Query
from app.models.chat import ChatQuery, ChatResponse
from app.deps import assistant

router = APIRouter(prefix="/api/chat", tags=["Conversational Assistant"])


@router.post("", response_model=ChatResponse)
@router.post("/", response_model=ChatResponse, include_in_schema=False)
@router.post("/query", response_model=ChatResponse)
async def chat_query(req: ChatQuery):
    return assistant.answer_query(req)


@router.get("/workflow-trace")
async def get_workflow_trace(session_id: Optional[str] = Query(default=None)):
    session_data = assistant.get_workflow_trace(session_id=session_id)
    if session_id and not session_data:
        raise HTTPException(status_code=404, detail=f"Chat session '{session_id}' not found.")
    if not session_data:
        return {
            "session_id": None,
            "latest_trace": None,
            "traces": [],
            "history": [],
        }
    return session_data
