from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field


class Citation(BaseModel):
    document_name: str
    chunk_id: str
    score: float
    excerpt: str
    file_type: str
    chunk_index: int = 0
    page: Optional[int] = None
    reference: str = ""


class SourceReference(BaseModel):
    file: str
    snippet: str
    score: float
    chunk_id: str = ""
    reference: str = ""


class ChatQuery(BaseModel):
    query: str
    top_k: int = 5
    session_id: Optional[str] = None
    conversation_history: List[Dict[str, str]] = Field(default_factory=list)


class ChatResponse(BaseModel):
    query: str
    answer: str
    sources: List[SourceReference] = Field(default_factory=list)
    citations: List[Citation] = Field(default_factory=list)
    grounded: bool = True
    confidence: float = 0.0
    confidence_score: float = 0.0
    session_id: str = ""
    intent: str = "general"
    trace: Dict[str, Any] = Field(default_factory=dict)
    suggested_followups: List[str] = Field(default_factory=list)
    engine_used: str = "Local Heuristic Engine"
    llm_error: Optional[str] = None
