import re
import uuid
from datetime import datetime, timezone
from typing import List, Dict, Any, Optional, Tuple
from app.rag.retriever import HybridRetriever
from app.rag.vector_store import VectorStore
from app.agents.llm_provider import LLMProvider
from app.models.chat import ChatQuery, ChatResponse, Citation, SourceReference

MIN_SIMILARITY_THRESHOLD = 0.22

_QUERY_STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "can", "could",
    "did", "do", "does", "for", "from", "had", "has", "have", "how",
    "in", "into", "is", "it", "its", "me", "my", "of", "on", "or",
    "our", "pending", "current", "top", "main", "all", "any", "should",
    "tell", "that", "the", "their", "them", "there", "these", "this",
    "to", "us", "was", "we", "were", "what", "when", "where", "which",
    "who", "why", "will", "with", "would", "you", "project", "document",
    "documents", "file", "files",
}

STRICT_GROUNDING_SYSTEM_PROMPT = (
    "You are the AI Project Intelligence & Risk Advisor Assistant. "
    "Follow these strict groundedness rules:\n"
    "1. Answer ONLY from the provided project document context and agent findings.\n"
    "2. Never invent or guess facts, dates, names, owners, or numbers.\n"
    "3. Cite the source document file name for each key statement.\n"
    "4. If the provided context does not contain enough information to answer, "
    "explicitly state that the uploaded documents do not contain this information."
)


def detect_intent(question: str) -> str:
    """Classifies user question into an agent-routing intent when applicable."""
    q = question.lower()
    if any(k in q for k in ("why is the project at risk", "why at risk", "project health", "health score", "overall status", "condition", "needs attention", "several issues", "are we on track", "on track", "off track")):
        return "health"
    if any(k in q for k in ("blocker", "blockers", "blocked", "impediment", "impediments", "stuck", "stalling")):
        return "blockers"
    if any(k in q for k in ("action item", "action items", "todo", "to-do", "next step", "next steps", "assigned task")):
        return "action_items"
    if any(k in q for k in ("deadline", "deadlines", "timeline", "schedule", "delay", "slip", "forecast", "milestone")):
        return "deadlines"
    if any(k in q for k in ("risk", "risks", "threat", "mitigation", "severity")):
        return "risks"
    if any(k in q for k in ("scope", "in-scope", "out-of-scope", "deliverable", "deliverables", "objective", "goal")):
        return "scope"
    return "general"


def _content_tokens(text: str) -> set:
    tokens = set(re.findall(r"\w+", text.lower()))
    meaningful = {t for t in tokens if len(t) > 1 and t not in _QUERY_STOPWORDS}
    return meaningful or tokens


def _token_overlap_ratio(question: str, chunk_text: str) -> Tuple[int, float]:
    q_tokens = _content_tokens(question)
    if not q_tokens:
        return 0, 0.0
    c_tokens = set(re.findall(r"\w+", chunk_text.lower()))
    overlap = 0
    for qt in q_tokens:
        if (
            qt in c_tokens
            or (qt.endswith("s") and qt[:-1] in c_tokens)
            or (f"{qt}s" in c_tokens)
            or (len(qt) >= 4 and any(ct.startswith(qt) or qt.startswith(ct) for ct in c_tokens if len(ct) >= 4))
        ):
            overlap += 1
    return overlap, overlap / max(len(q_tokens), 1)


def _gather_agent_context(intent: str, orchestrator: Any) -> Tuple[Optional[Dict[str, Any]], List[str]]:
    """Collects matching structured agent outputs for intent-style questions."""
    if orchestrator is None or intent == "general":
        return None, []

    cached = orchestrator.get_latest_analysis() if hasattr(orchestrator, "get_latest_analysis") else None
    agent_sources: List[str] = []

    if intent == "blockers":
        if cached and cached.get("blockers") is not None:
            blockers = cached["blockers"]
        else:
            b_objs, _ = orchestrator.blocker_agent.run()
            blockers = [b.model_dump() for b in b_objs]
        agent_sources.append("BlockerActionAgent")
        return {"intent": "blockers", "blockers": blockers}, agent_sources

    if intent == "action_items":
        if cached and cached.get("action_items") is not None:
            actions = cached["action_items"]
        else:
            _, a_objs = orchestrator.blocker_agent.run()
            actions = [a.model_dump() for a in a_objs]
        agent_sources.append("BlockerActionAgent")
        return {"intent": "action_items", "action_items": actions}, agent_sources

    if intent == "risks":
        if cached and cached.get("risks") is not None:
            risks = cached["risks"]
            forecast = cached.get("delivery_forecast", {})
        else:
            r_objs, f_obj = orchestrator.risk_agent.run()
            risks = [r.model_dump() for r in r_objs]
            forecast = f_obj.model_dump()
        agent_sources.append("RiskForecastAgent")
        return {"intent": "risks", "risks": risks, "delivery_forecast": forecast}, agent_sources

    if intent == "scope":
        if cached and cached.get("scope_report") is not None:
            scope = cached["scope_report"]
        else:
            scope = orchestrator.scope_agent.run().model_dump()
        agent_sources.append("ScopeDeliverableAgent")
        return {"intent": "scope", "scope_report": scope}, agent_sources

    if intent == "deadlines":
        if cached:
            forecast = cached.get("delivery_forecast", {})
            scope = cached.get("scope_report", {})
            actions = cached.get("action_items", [])
        else:
            _, f_obj = orchestrator.risk_agent.run()
            forecast = f_obj.model_dump()
            scope = orchestrator.scope_agent.run().model_dump()
            _, a_objs = orchestrator.blocker_agent.run()
            actions = [a.model_dump() for a in a_objs]
        agent_sources.extend(["RiskForecastAgent", "ScopeDeliverableAgent", "BlockerActionAgent"])
        return {
            "intent": "deadlines",
            "delivery_forecast": forecast,
            "deliverables": scope.get("key_deliverables", []),
            "action_items": actions,
        }, agent_sources

    if intent == "health":
        if cached and cached.get("health_report"):
            health = cached["health_report"]
            risks = cached.get("risks", [])
            blockers = cached.get("blockers", [])
            forecast = cached.get("delivery_forecast", {})
        else:
            full = orchestrator.run_full_pipeline()
            health = full.get("health_report", {})
            risks = full.get("risks", [])
            blockers = full.get("blockers", [])
            forecast = full.get("delivery_forecast", {})
        agent_sources.extend(["HealthScorer", "RiskForecastAgent", "BlockerActionAgent", "ScopeDeliverableAgent"])
        return {
            "intent": "health",
            "health_report": health,
            "risks": risks,
            "blockers": blockers,
            "delivery_forecast": forecast,
        }, agent_sources

    return None, []


def retrieve(
    question: str,
    retriever: HybridRetriever,
    vector_store: Optional[VectorStore] = None,
    orchestrator: Any = None,
    top_k: int = 5,
    min_score: float = MIN_SIMILARITY_THRESHOLD,
) -> Dict[str, Any]:
    """
    Step 1 of RAG (Retrieve):
    Retrieves relevant document chunks from the vector store, applies a minimum
    similarity & content-overlap threshold, and gathers matching agent context
    for intent-style project queries.
    """
    store = vector_store or retriever.vector_store
    intent = detect_intent(question)

    if not question.strip() or len(store.chunks) == 0:
        return {
            "question": question,
            "intent": intent,
            "chunks": [],
            "citations": [],
            "sources": [],
            "max_score": 0.0,
            "passed_threshold": False,
            "threshold": min_score,
            "agent_context": None,
            "agent_sources": [],
            "documents_indexed": len({c.document_id for c in store.chunks}),
            "total_chunks": len(store.chunks),
        }

    search_query = question
    if intent == "health" and "track" in question.lower():
        search_query = f"{question} schedule delay milestone timeline progress status risk"

    raw_results = retriever.retrieve(search_query, top_k=top_k or 5)
    filtered_results = []
    for chunk, score, citation in raw_results:
        overlap_count, overlap_ratio = _token_overlap_ratio(search_query, chunk.content)
        # Accept chunk if score passes threshold AND (content word matched or strong semantic score)
        if score >= min_score and (overlap_count >= 1 or score >= 0.36):
            filtered_results.append((chunk, score, citation))

    max_raw_score = max((float(s) for _, s, _ in raw_results), default=0.0)
    passed_threshold = len(filtered_results) > 0

    # Agent-routed project questions should use structured findings even when
    # document wording differs substantially from the question. Keep this
    # restricted to known project intents so unrelated/general questions remain
    # subject to the grounding guardrail.
    if not passed_threshold and intent != "general" and max_raw_score >= 0.18:
        passed_threshold = True

    # If the user asked an explicit project-health/agent question and documents exist
    # with at least weak lexical relevance, allow threshold only when chunks actually matched.
    citations: List[Citation] = [item[2] for item in filtered_results]
    sources: List[SourceReference] = [
        SourceReference(
            file=cit.document_name,
            snippet=cit.excerpt,
            score=cit.score,
            chunk_id=cit.chunk_id,
            reference=cit.reference or f"Chunk #{cit.chunk_index}",
        )
        for cit in citations
    ]

    agent_context = None
    agent_sources: List[str] = []
    if passed_threshold:
        agent_context, agent_sources = _gather_agent_context(intent, orchestrator)

    return {
        "question": question,
        "intent": intent,
        "chunks": filtered_results,
        "citations": citations,
        "sources": sources,
        "max_score": round(max((c.score for c in citations), default=max_raw_score), 4),
        "passed_threshold": passed_threshold,
        "threshold": min_score,
        "agent_context": agent_context,
        "agent_sources": agent_sources,
        "documents_indexed": len({c.document_id for c in store.chunks}),
        "total_chunks": len(store.chunks),
    }


def _format_agent_context_block(agent_context: Optional[Dict[str, Any]]) -> str:
    if not agent_context:
        return ""

    intent = agent_context.get("intent")
    lines: List[str] = [f"[Structured Agent Context — Intent: {intent}]"]

    if intent == "blockers":
        for b in agent_context.get("blockers", []):
            lines.append(
                f"- Blocker {b.get('id')}: {b.get('title')} | Severity: {b.get('severity')} | "
                f"Owner: {b.get('assigned_owner')} | Status: {b.get('status')} | "
                f"Source: {b.get('source_reference')} | Details: {b.get('description')}"
            )
    elif intent == "action_items":
        for a in agent_context.get("action_items", []):
            lines.append(
                f"- Action {a.get('id')}: {a.get('task_description')} | Assignee: {a.get('assignee')} | "
                f"Priority: {a.get('priority')} | Due: {a.get('due_date')} | "
                f"Status: {a.get('status')} | Source: {a.get('source_reference')}"
            )
    elif intent == "risks":
        for r in agent_context.get("risks", []):
            lines.append(
                f"- Risk {r.get('id')}: {r.get('risk_title')} (Severity {r.get('severity_score')}/25, "
                f"P:{r.get('probability')} x I:{r.get('impact')}) | Mitigation: {r.get('mitigation_strategy')} | "
                f"Source: {r.get('source_reference')}"
            )
    elif intent == "scope":
        s = agent_context.get("scope_report", {})
        lines.append(f"- Project Title: {s.get('project_title')}")
        lines.append(f"- Objective: {s.get('project_objective')}")
        for item in s.get("in_scope_items", [])[:6]:
            lines.append(f"  - In-Scope: {item.get('title')} ({item.get('source_reference')})")
        for item in s.get("out_of_scope_items", [])[:4]:
            lines.append(f"  - Out-of-Scope: {item.get('title')} ({item.get('source_reference')})")
    elif intent == "deadlines":
        f = agent_context.get("delivery_forecast", {})
        lines.append(
            f"- Delivery Forecast: {f.get('forecast_status')} (Predicted delay: {f.get('predicted_delay_days', 0)} days)"
        )
        for d in agent_context.get("deliverables", [])[:5]:
            lines.append(
                f"  - Deliverable: {d.get('title')} | Target: {d.get('target_date')} | "
                f"Status: {d.get('status')} | Source: {d.get('source_reference')}"
            )
        for a in agent_context.get("action_items", [])[:5]:
            lines.append(
                f"  - Action Due: {a.get('task_description')} (Owner: {a.get('assignee')}, Due: {a.get('due_date')}, Source: {a.get('source_reference')})"
            )
    elif intent == "health":
        h = agent_context.get("health_report", {})
        lines.append(
            f"- Overall Health: {h.get('overall_score')}/100 | Grade: {h.get('health_grade')} | "
            f"Tier: {h.get('overall_tier')}"
        )
        for dim in h.get("dimension_breakdown", []):
            lines.append(
                f"  - {dim.get('dimension')}: {dim.get('score')}/100 [{dim.get('qualitative_status')}] — {dim.get('explanation')}"
            )

    return "\n".join(lines)


def augment(
    question: str,
    chunks: List[Tuple[Any, float, Citation]],
    agent_context: Optional[Dict[str, Any]] = None,
    conversation_history: Optional[List[Dict[str, str]]] = None,
) -> Dict[str, Any]:
    """
    Step 2 of RAG (Augment):
    Combines retrieved document chunks, structured agent context, and strict
    anti-hallucination system instructions into a grounded prompt.
    """
    context_blocks = []
    for chunk, score, citation in chunks:
        ref_label = citation.reference or f"Chunk #{chunk.chunk_index}"
        context_blocks.append(
            f"[Source: {citation.document_name} | {ref_label} | Relevance: {score:.3f}]:\n{chunk.content}"
        )

    agent_block = _format_agent_context_block(agent_context)
    if agent_block:
        context_blocks.append(agent_block)

    context_str = "\n\n".join(context_blocks)

    history_block = ""
    if conversation_history:
        recent = conversation_history[-4:]
        history_lines = [
            f"{turn.get('role', 'user').capitalize()}: {turn.get('content', '')}"
            for turn in recent
            if turn.get("content")
        ]
        if history_lines:
            history_block = "Recent Conversation:\n" + "\n".join(history_lines) + "\n\n"

    prompt = (
        f"{history_block}"
        f"Document & Agent Context:\n{context_str}\n\n"
        f"User Question:\n{question}\n\n"
        "Instructions: Answer strictly from the Document & Agent Context above. "
        "Cite source file names. If information is missing, say so explicitly."
    )

    return {
        "prompt": prompt,
        "system_instruction": STRICT_GROUNDING_SYSTEM_PROMPT,
        "context_text": context_str,
        "context_chars": len(context_str),
        "chunk_count": len(chunks),
        "has_agent_context": bool(agent_block),
    }


def _synthesize_local_grounded_answer(
    question: str,
    retrieval_result: Dict[str, Any],
) -> str:
    """Deterministic grounded answer synthesis when no external LLM key is active."""
    chunks = retrieval_result.get("chunks", [])
    agent_ctx = retrieval_result.get("agent_context")
    intent = retrieval_result.get("intent", "general")

    if agent_ctx:
        if intent == "blockers" and agent_ctx.get("blockers"):
            items = agent_ctx["blockers"]
            bullets = []
            for b in items:
                src = b.get("source_reference") or (chunks[0][2].document_name if chunks else "Uploaded Document")
                bullets.append(
                    f"- **{b.get('title')}** (Severity: `{b.get('severity')}`, Owner: {b.get('assigned_owner')}) — "
                    f"{b.get('description')} *(Source: `{src}`)*"
                )
            return "Current project blockers identified from the uploaded documents:\n\n" + "\n".join(bullets)

        if intent == "action_items" and agent_ctx.get("action_items"):
            items = agent_ctx["action_items"]
            bullets = []
            for a in items:
                src = a.get("source_reference") or (chunks[0][2].document_name if chunks else "Uploaded Document")
                bullets.append(
                    f"- **{a.get('task_description')}** — Assignee: {a.get('assignee')}, "
                    f"Priority: {a.get('priority')}, Due: {a.get('due_date') or 'Not specified'}, "
                    f"Status: {a.get('status')} *(Source: `{src}`)*"
                )
            return "Action items identified from the uploaded documents:\n\n" + "\n".join(bullets)

        if intent == "risks" and agent_ctx.get("risks"):
            items = agent_ctx["risks"]
            bullets = []
            for r in items:
                src = r.get("source_reference") or (chunks[0][2].document_name if chunks else "Uploaded Document")
                bullets.append(
                    f"- **{r.get('risk_title')}** (Severity: {r.get('severity_score')}/25, "
                    f"P: {r.get('probability')} × I: {r.get('impact')}) — {r.get('description')} "
                    f"| Mitigation: {r.get('mitigation_strategy')} *(Source: `{src}`)*"
                )
            return "Top project risks identified from the uploaded documents:\n\n" + "\n".join(bullets)

        if intent == "scope" and agent_ctx.get("scope_report"):
            s = agent_ctx["scope_report"]
            in_items = [
                f"- {i.get('title')}: {i.get('description')} *(Source: `{i.get('source_reference')}`)*"
                for i in s.get("in_scope_items", [])[:5]
            ]
            out_items = [
                f"- Out of scope: {i.get('title')} *(Source: `{i.get('source_reference')}`)*"
                for i in s.get("out_of_scope_items", [])[:3]
            ]
            parts = [
                f"**Project:** {s.get('project_title')}",
                f"**Objective:** {s.get('project_objective')}",
            ]
            if in_items:
                parts.append("**In-Scope Items:**\n" + "\n".join(in_items))
            if out_items:
                parts.append("**Out-of-Scope Boundaries:**\n" + "\n".join(out_items))
            return "\n\n".join(parts)

        if intent == "deadlines":
            f = agent_ctx.get("delivery_forecast", {})
            delivs = agent_ctx.get("deliverables", [])
            actions = agent_ctx.get("action_items", [])
            parts = [
                f"**Schedule & Delivery Status:** {f.get('forecast_status', 'Not specified')} "
                f"(Estimated variance: {f.get('predicted_delay_days', 0)} days). {f.get('forecast_narrative', '')}".strip()
            ]
            if delivs:
                parts.append(
                    "**Deliverable Milestones:**\n"
                    + "\n".join(
                        f"- {d.get('title')} — Target: {d.get('target_date') or 'Not specified'} "
                        f"({d.get('status')}) *(Source: `{d.get('source_reference')}`)*"
                        for d in delivs[:5]
                    )
                )
            if actions:
                dated = [a for a in actions if a.get("due_date")]
                if dated:
                    parts.append(
                        "**Upcoming Action Due Dates:**\n"
                        + "\n".join(
                            f"- {a.get('task_description')} — Owner: {a.get('assignee')}, "
                            f"Due: {a.get('due_date')} *(Source: `{a.get('source_reference')}`)*"
                            for a in dated[:5]
                        )
                    )
            return "\n\n".join(parts)

        if intent == "health" and agent_ctx.get("health_report"):
            h = agent_ctx["health_report"]
            dims = h.get("dimension_breakdown", [])
            dim_lines = [
                f"- **{d.get('dimension')}** ({d.get('score')}/100 — **{d.get('qualitative_status')}**): {d.get('explanation')}"
                for d in dims
            ]
            vulns = h.get("top_vulnerabilities", [])
            parts = [
                f"**Project Health Condition:** **{h.get('overall_tier', 'Needs attention')}** "
                f"(Score: {h.get('overall_score')}/100, Grade: {h.get('health_grade')}).",
            ]
            if dim_lines:
                parts.append("**Dimension-by-Dimension Breakdown:**\n" + "\n".join(dim_lines))
            if vulns:
                parts.append("**Key Drivers:**\n" + "\n".join(f"- {v}" for v in vulns))
            return "\n\n".join(parts)

    # Sentence-level grounded extraction from retrieved chunks
    if not chunks:
        return "The uploaded documents do not contain information to answer this question."

    q_words = _content_tokens(question)
    scored_sents = []
    for chunk, score, cit in chunks[:4]:
        for sent in re.split(r"(?<=[.!?])\s+|\n+", chunk.content):
            clean = sent.strip()
            if len(clean) < 12 or clean.startswith("#"):
                continue
            matches = sum(1 for w in q_words if w in clean.lower())
            if matches > 0:
                scored_sents.append((matches, score, cit.document_name, cit.reference, clean))

    scored_sents.sort(key=lambda x: (x[0], x[1]), reverse=True)
    if scored_sents:
        bullets = [
            f"- **{src}** ({ref}): {text}"
            for _, _, src, ref, text in scored_sents[:4]
        ]
        return "Based on the uploaded project documents:\n\n" + "\n".join(bullets)

    top_chunk, top_score, top_cit = chunks[0]
    return (
        f"From **{top_cit.document_name}** ({top_cit.reference}, relevance {top_score:.2f}):\n\n"
        f"> \"{top_cit.excerpt}\""
    )


def generate(
    prompt: str,
    llm: Optional[LLMProvider] = None,
    system_instruction: str = STRICT_GROUNDING_SYSTEM_PROMPT,
    retrieval_result: Optional[Dict[str, Any]] = None,
    question: str = "",
) -> Dict[str, Any]:
    """
    Step 3 of RAG (Generate):
    Produces a grounded answer strictly from retrieved context. Never calls the
    LLM or local generator when no relevant chunks passed the similarity threshold.
    """
    res = retrieval_result or {}
    chunks = res.get("chunks", [])
    passed = res.get("passed_threshold", False)

    if not passed or (not chunks and not res.get("agent_context")):
        total_chunks = res.get("total_chunks", 0)
        if total_chunks == 0:
            msg = (
                "No project documents have been uploaded or indexed yet. "
                "Please upload project artifacts (PDF, DOCX, CSV, TXT, MD) before asking questions."
            )
        else:
            msg = (
                "I could not find relevant information in the uploaded project documents to answer this question. "
                "The uploaded documents do not contain details on this topic."
            )
        return {
            "answer": msg,
            "grounded": False,
            "confidence": 0.0,
            "engine_used": "Groundedness Guardrail",
            "llm_error": None,
        }

    llm_answer = ""
    llm_error = None
    engine_used = "Local Heuristic Engine"

    if llm is not None and prompt.strip():
        llm_answer = llm.generate_text(prompt, system_instruction=system_instruction)
        llm_error = llm.last_error
        if llm_answer.strip():
            engine_used = llm.last_engine

    if not llm_answer.strip():
        engine_used = "Local Heuristic Engine"
        llm_answer = _synthesize_local_grounded_answer(question or res.get("question", ""), res)

    top_score = float(res.get("max_score", 0.0))
    confidence = round(min(0.99, max(0.0, top_score)), 2)

    return {
        "answer": llm_answer.strip(),
        "grounded": True,
        "confidence": confidence,
        "engine_used": engine_used,
        "llm_error": llm_error,
    }


class ProjectIntelligenceAssistant:
    """
    RAG-grounded Conversational Project Intelligence Assistant.
    Implements explicit Retrieve -> Augment -> Generate flow, groundedness
    thresholding, agent-context routing, and session workflow tracing.
    """

    def __init__(
        self,
        vector_store: VectorStore,
        retriever: HybridRetriever,
        llm: LLMProvider,
        orchestrator: Any = None,
    ):
        self.vector_store = vector_store
        self.retriever = retriever
        self.llm = llm
        self.orchestrator = orchestrator
        self.sessions: Dict[str, Dict[str, Any]] = {}

    def retrieve(self, question: str, top_k: int = 5) -> Dict[str, Any]:
        return retrieve(
            question=question,
            retriever=self.retriever,
            vector_store=self.vector_store,
            orchestrator=self.orchestrator,
            top_k=top_k,
        )

    def augment(
        self,
        question: str,
        retrieval_result: Dict[str, Any],
        conversation_history: Optional[List[Dict[str, str]]] = None,
    ) -> Dict[str, Any]:
        return augment(
            question=question,
            chunks=retrieval_result.get("chunks", []),
            agent_context=retrieval_result.get("agent_context"),
            conversation_history=conversation_history,
        )

    def generate(self, prompt_data: Dict[str, Any], retrieval_result: Dict[str, Any], question: str) -> Dict[str, Any]:
        return generate(
            prompt=prompt_data.get("prompt", ""),
            llm=self.llm,
            system_instruction=prompt_data.get("system_instruction", STRICT_GROUNDING_SYSTEM_PROMPT),
            retrieval_result=retrieval_result,
            question=question,
        )

    def get_workflow_trace(self, session_id: Optional[str] = None) -> Optional[Dict[str, Any]]:
        if session_id:
            return self.sessions.get(session_id)
        if not self.sessions:
            return None
        last_key = list(self.sessions.keys())[-1]
        return self.sessions[last_key]

    def answer_query(self, query_req: ChatQuery) -> ChatResponse:
        query = query_req.query.strip()
        session_id = (query_req.session_id or "").strip() or f"sess_{uuid.uuid4().hex[:10]}"

        if session_id not in self.sessions:
            self.sessions[session_id] = {
                "session_id": session_id,
                "history": [],
                "traces": [],
                "latest_trace": None,
            }
        session_entry = self.sessions[session_id]

        if not query:
            return ChatResponse(
                query="",
                answer="Please enter a valid question regarding the project.",
                sources=[],
                citations=[],
                grounded=False,
                confidence=0.0,
                confidence_score=0.0,
                session_id=session_id,
                intent="general",
                trace={},
                suggested_followups=[],
            )

        # Merge server-stored session history with request history if any
        effective_history = session_entry["history"] or query_req.conversation_history

        # 1. RETRIEVE
        retrieval_res = self.retrieve(query, top_k=query_req.top_k or 5)

        # 2. AUGMENT (only with retrieved context when threshold passed)
        if retrieval_res["passed_threshold"]:
            aug_res = self.augment(query, retrieval_res, conversation_history=effective_history)
        else:
            aug_res = {
                "prompt": "",
                "system_instruction": STRICT_GROUNDING_SYSTEM_PROMPT,
                "context_text": "",
                "context_chars": 0,
                "chunk_count": 0,
                "has_agent_context": False,
            }

        # 3. GENERATE
        gen_res = self.generate(aug_res, retrieval_res, question=query)

        grounded = gen_res["grounded"]
        confidence = gen_res["confidence"]
        citations: List[Citation] = retrieval_res["citations"] if grounded else []
        sources: List[SourceReference] = retrieval_res["sources"] if grounded else []
        followups = self._generate_suggested_followups(query, citations, grounded)

        doc_count = retrieval_res["documents_indexed"]
        chunk_total = retrieval_res["total_chunks"]

        trace = {
            "session_id": session_id,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "question": query,
            "intent": retrieval_res["intent"],
            "retrieval": {
                "passed_threshold": retrieval_res["passed_threshold"],
                "threshold": retrieval_res["threshold"],
                "max_score": retrieval_res["max_score"],
                "chunks_matched": len(citations),
                "sources": [s.model_dump() for s in sources],
            },
            "context": {
                "context_chars": aug_res["context_chars"],
                "has_agent_context": aug_res["has_agent_context"],
                "agent_sources_used": retrieval_res["agent_sources"],
            },
            "response": {
                "grounded": grounded,
                "confidence": confidence,
                "engine_used": gen_res["engine_used"],
                "llm_error": gen_res["llm_error"],
                "answer_preview": gen_res["answer"][:220],
            },
            "steps": [
                {"id": "uploaded_documents", "label": "Uploaded Documents", "completed": doc_count > 0, "detail": f"{doc_count} document(s)"},
                {"id": "document_ingestion", "label": "Document Ingestion", "completed": chunk_total > 0, "detail": f"{chunk_total} chunks"},
                {"id": "rag_knowledge_base", "label": "RAG Knowledge Base", "completed": chunk_total > 0, "detail": "Vector index ready" if chunk_total > 0 else "Empty"},
                {"id": "user_question", "label": "User Question", "completed": True, "detail": query},
                {
                    "id": "relevant_information_retrieval",
                    "label": "Relevant Information Retrieval",
                    "completed": retrieval_res["passed_threshold"],
                    "detail": (
                        f"{len(citations)} chunk(s), top score {retrieval_res['max_score']:.2f}"
                        + (f" + {', '.join(retrieval_res['agent_sources'])}" if retrieval_res["agent_sources"] else "")
                    )
                    if retrieval_res["passed_threshold"]
                    else f"Below threshold ({retrieval_res['max_score']:.2f} < {retrieval_res['threshold']})",
                },
                {
                    "id": "ai_response",
                    "label": "AI Response to User",
                    "completed": True,
                    "detail": f"Grounded ({gen_res['engine_used']})" if grounded else "Not found in documents",
                },
            ],
        }

        # Persist session history & trace
        session_entry["history"].append({"role": "user", "content": query})
        session_entry["history"].append({"role": "assistant", "content": gen_res["answer"]})
        session_entry["traces"].append(trace)
        session_entry["latest_trace"] = trace

        return ChatResponse(
            query=query,
            answer=gen_res["answer"],
            sources=sources,
            citations=citations,
            grounded=grounded,
            confidence=confidence,
            confidence_score=confidence,
            session_id=session_id,
            intent=retrieval_res["intent"],
            trace=trace,
            suggested_followups=followups,
            engine_used=gen_res["engine_used"],
            llm_error=gen_res["llm_error"],
        )

    def _generate_suggested_followups(self, query: str, citations: List[Citation], grounded: bool = True) -> List[str]:
        if not grounded:
            return [
                "What are the current blockers?",
                "What are the top risks?",
                "What are the pending action items?",
            ]
        q_lower = query.lower()
        if "risk" in q_lower:
            return [
                "Why is the project at risk?",
                "What are the current blockers?",
                "What are the pending action items?",
            ]
        elif "block" in q_lower or "impediment" in q_lower:
            return [
                "What are the pending action items?",
                "What are the top risks?",
                "Why is the project at risk?",
            ]
        elif "scope" in q_lower or "deliverable" in q_lower:
            return [
                "What features are out-of-scope?",
                "What are the current blockers?",
                "What are the milestone deadlines?",
            ]
        else:
            return [
                "What are the current blockers?",
                "What are the top risks?",
                "Why is the project at risk?",
            ]
