from abc import ABC, abstractmethod
from typing import List, Dict, Any, Optional
from app.rag.vector_store import VectorStore
from app.rag.retriever import HybridRetriever
from app.agents.llm_provider import LLMProvider


class BaseAgent(ABC):
    """
    Abstract Base Agent for the Project Intelligence Pipeline.
    Provides uniform access to RAG knowledge base context,
    LLM invocation, and fallback heuristics.
    """

    def __init__(self, name: str, role: str, vector_store: VectorStore, retriever: HybridRetriever, llm: LLMProvider):
        self.name = name
        self.role = role
        self.vector_store = vector_store
        self.retriever = retriever
        self.llm = llm
        self.last_engine_used: str = "Local Heuristic Engine"
        self.last_llm_error: Optional[str] = None

    def get_relevant_context(self, queries: List[str], top_k: int = 6) -> str:
        """
        Retrieves grounded chunk excerpts across a set of topic queries.
        Always isolates to the LATEST uploaded user document only.
        If no user docs exist, falls back to sample documents.
        """
        import re

        # Separate user vs sample chunks
        all_chunks = self.vector_store.chunks
        user_chunks = [c for c in all_chunks if not c.document_id.startswith("sample_")]

        if user_chunks:
            # Always use ONLY the latest uploaded document
            # Latest = last document_id seen among user_chunks (upload order)
            latest_doc_id = None
            seen_ids = []
            for c in user_chunks:
                if c.document_id not in seen_ids:
                    seen_ids.append(c.document_id)
            latest_doc_id = seen_ids[-1]  # most recently uploaded
            pool = [c for c in user_chunks if c.document_id == latest_doc_id]
        else:
            pool = all_chunks  # fallback to samples

        seen_chunks = set()
        context_snippets = []

        for q in queries:
            results = self.retriever.retrieve(q, top_k=top_k)
            for chunk, score, citation in results:
                # Only accept chunks from the active pool
                if pool and chunk.document_id not in [c.document_id for c in pool]:
                    continue
                if chunk.chunk_id not in seen_chunks:
                    seen_chunks.add(chunk.chunk_id)
                    clean_source = re.sub(r"^doc_[a-f0-9]{8}_", "", chunk.source_name)
                    context_snippets.append(
                        f"--- Source: {clean_source} (Chunk #{chunk.chunk_index}) ---\n{chunk.content}"
                    )

        # Fallback: if retriever returned nothing from active pool, take first N chunks from pool directly
        if not context_snippets and pool:
            for chunk in pool[:8]:
                clean_source = re.sub(r"^doc_[a-f0-9]{8}_", "", chunk.source_name)
                context_snippets.append(
                    f"--- Source: {clean_source} (Chunk #{chunk.chunk_index}) ---\n{chunk.content}"
                )

        return "\n\n".join(context_snippets)

    def get_active_document_name(self) -> str:
        """Returns the clean file name of the latest uploaded user document."""
        import re
        user_chunks = [c for c in self.vector_store.chunks if not c.document_id.startswith("sample_")]
        if not user_chunks:
            return "Uploaded Document"
        # Find most recently added doc
        seen_ids = []
        for c in user_chunks:
            if c.document_id not in seen_ids:
                seen_ids.append(c.document_id)
        latest_id = seen_ids[-1]
        for c in user_chunks:
            if c.document_id == latest_id:
                return re.sub(r"^doc_[a-f0-9]{8}_", "", c.source_name)
        return "Uploaded Document"

    @abstractmethod
    def run(self, **kwargs) -> Any:
        pass
