import re
from abc import ABC, abstractmethod
from typing import List, Dict, Any, Optional, Tuple
from app.models.document import DocumentChunk
from app.rag.vector_store import VectorStore
from app.rag.retriever import HybridRetriever
from app.agents.llm_provider import LLMProvider


class BaseAgent(ABC):
    """
    Abstract Base Agent for the Project Intelligence Pipeline.
    Provides uniform access to RAG knowledge base context,
    document selection filtering, source attribution, and LLM invocation.
    """

    def __init__(self, name: str, role: str, vector_store: VectorStore, retriever: HybridRetriever, llm: LLMProvider):
        self.name = name
        self.role = role
        self.vector_store = vector_store
        self.retriever = retriever
        self.llm = llm
        self.last_engine_used: str = "Local Heuristic Engine"
        self.last_llm_error: Optional[str] = None

    @staticmethod
    def clean_doc_name(source_name: str) -> str:
        return re.sub(r"^doc_[a-f0-9]{8}_", "", source_name or "Not specified")

    def get_active_pool(self, document_ids: Optional[List[str]] = None) -> List[DocumentChunk]:
        """
        Returns the active pool of DocumentChunks:
        - If `document_ids` is provided and non-empty, returns only chunks from those documents.
        - Otherwise returns all uploaded user documents (non-sample, non-test), or sample documents if no user docs exist.
        """
        all_chunks = self.vector_store.chunks
        if document_ids:
            wanted = set(document_ids)
            return [c for c in all_chunks if c.document_id in wanted]

        user_chunks = [c for c in all_chunks if not c.document_id.startswith(("sample_", "test_"))]
        if user_chunks:
            return user_chunks
        return [c for c in all_chunks if not c.document_id.startswith("test_")] or all_chunks

    def get_relevant_context(
        self,
        queries: List[str],
        top_k: int = 6,
        document_ids: Optional[List[str]] = None,
    ) -> str:
        """
        Retrieves grounded chunk excerpts across topic queries within the active
        document pool (either selected `document_ids` or all uploaded user documents).
        """
        pool = self.get_active_pool(document_ids=document_ids)
        if not pool:
            return ""

        pool_doc_ids = {c.document_id for c in pool}
        seen_chunks = set()
        context_snippets = []

        # Always anchor with early chunks (Chunk #0/#1) per selected document so titles/abstracts are present
        ordered_pool = sorted(pool, key=lambda c: (self.clean_doc_name(c.source_name), c.chunk_index))
        for chunk in ordered_pool:
            if chunk.chunk_index <= 1 and chunk.chunk_id not in seen_chunks:
                seen_chunks.add(chunk.chunk_id)
                clean_source = self.clean_doc_name(chunk.source_name)
                clean_content = re.sub(r"\(cid:\d+\)\s*", "", chunk.content)
                context_snippets.append(
                    f"--- Source: {clean_source} (Chunk #{chunk.chunk_index}) ---\n{clean_content}"
                )

        for q in queries:
            results = self.retriever.retrieve(q, top_k=top_k)
            for chunk, score, citation in results:
                if chunk.document_id not in pool_doc_ids:
                    continue
                if chunk.chunk_id not in seen_chunks:
                    seen_chunks.add(chunk.chunk_id)
                    clean_source = self.clean_doc_name(chunk.source_name)
                    clean_content = re.sub(r"\(cid:\d+\)\s*", "", chunk.content)
                    context_snippets.append(
                        f"--- Source: {clean_source} (Chunk #{chunk.chunk_index}) ---\n{clean_content}"
                    )

        # Ensure every selected document has representation in context even if small
        for chunk in ordered_pool:
            if chunk.chunk_id not in seen_chunks and len(context_snippets) < max(12, len(pool)):
                seen_chunks.add(chunk.chunk_id)
                clean_source = self.clean_doc_name(chunk.source_name)
                clean_content = re.sub(r"\(cid:\d+\)\s*", "", chunk.content)
                context_snippets.append(
                    f"--- Source: {clean_source} (Chunk #{chunk.chunk_index}) ---\n{clean_content}"
                )

        return "\n\n".join(context_snippets)

    def find_source_for_text(
        self,
        keywords_or_text: Any,
        document_ids: Optional[List[str]] = None,
    ) -> Tuple[str, str]:
        """
        Finds the exact document filename and supporting sentence in the active pool
        that contains the evidence. Never blindly defaults to chunks[0].
        """
        pool = self.get_active_pool(document_ids=document_ids)
        if not pool:
            return "Not specified", ""

        if isinstance(keywords_or_text, str):
            needle = keywords_or_text.strip().lower()
            keywords = [w for w in re.findall(r"\w+", needle) if len(w) > 3]
        else:
            needle = ""
            keywords = [str(k).lower() for k in keywords_or_text if k]

        best_score = 0
        best_file = "Not specified"
        best_sentence = ""

        for chunk in pool:
            clean_file = self.clean_doc_name(chunk.source_name)
            sentences = re.split(r"(?<=[.!?])\s+|\n+", chunk.content)
            for sent in sentences:
                s_clean = sent.strip()
                if not s_clean:
                    continue
                s_lower = s_clean.lower()
                if needle and len(needle) > 15 and needle[:35] in s_lower:
                    return clean_file, s_clean
                score = sum(1 for kw in keywords if kw in s_lower)
                if score > best_score:
                    best_score = score
                    best_file = clean_file
                    best_sentence = s_clean

        if best_score > 0:
            return best_file, best_sentence

        # Fallback: match at chunk level across all chunks in pool
        for chunk in pool:
            txt_l = chunk.content.lower()
            if any(kw in txt_l for kw in keywords):
                first_sent = next((s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", chunk.content) if s.strip()), "")
                return self.clean_doc_name(chunk.source_name), first_sent

        return "Not specified", ""

    def validate_source_reference(
        self,
        proposed_source: Optional[str],
        supporting_text: str,
        document_ids: Optional[List[str]] = None,
    ) -> str:
        """
        Verifies a proposed source_reference against files actually in the active pool;
        if missing or mismatched, locates the actual file containing `supporting_text`.
        """
        pool = self.get_active_pool(document_ids=document_ids)
        valid_names = {self.clean_doc_name(c.source_name): self.clean_doc_name(c.source_name) for c in pool}
        if proposed_source:
            clean_prop = self.clean_doc_name(proposed_source.strip())
            if clean_prop in valid_names:
                return clean_prop
        matched_file, _ = self.find_source_for_text(supporting_text, document_ids=document_ids)
        if matched_file != "Not specified":
            return matched_file
        if len(valid_names) == 1:
            return next(iter(valid_names.values()))
        return "Not specified"

    def get_active_document_name(self, document_ids: Optional[List[str]] = None) -> str:
        """Returns the clean file name when a single active document exists, or comma-joined names."""
        pool = self.get_active_pool(document_ids=document_ids)
        if not pool:
            return "Not specified"
        names = list(dict.fromkeys(self.clean_doc_name(c.source_name) for c in pool))
        return names[0] if len(names) == 1 else ", ".join(names[:3])

    @staticmethod
    def limit_by_source(items: List[Any], limit: int) -> List[Any]:
        """Apply an output limit without letting the first source dominate the results."""
        grouped: Dict[str, List[Any]] = {}
        for item in items:
            source = getattr(item, "source_reference", None) or "Not specified"
            grouped.setdefault(source, []).append(item)

        balanced: List[Any] = []
        index = 0
        while len(balanced) < limit:
            found_at_index = False
            for source_items in grouped.values():
                if index < len(source_items):
                    balanced.append(source_items[index])
                    found_at_index = True
                    if len(balanced) == limit:
                        return balanced
            if not found_at_index:
                break
            index += 1
        return balanced

    @abstractmethod
    def run(self, **kwargs) -> Any:
        pass
