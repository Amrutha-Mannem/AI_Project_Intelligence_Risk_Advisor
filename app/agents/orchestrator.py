import json
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, Optional, List
from app.rag.vector_store import VectorStore
from app.rag.retriever import HybridRetriever
from app.agents.llm_provider import LLMProvider
from app.agents.scope_agent import ScopeDeliverableAgent
from app.agents.risk_agent import RiskForecastAgent
from app.agents.blocker_agent import BlockerActionAgent
from app.agents.doc_generator_agent import DocumentationGeneratorAgent
from app.analytics.health_scorer import HealthScorer
from app.models.project import ScopeReport, DeliveryForecast, DocumentationBundle
from app.models.health import ProjectHealthReport


class ProjectIntelligenceOrchestrator:
    """
    Multi-Agent Orchestrator.
    Coordinates sequential execution of the 4 specialized agents,
    manages inter-agent data passing, invokes the Health Scorer,
    persists Documentation review edits/statuses to disk,
    and maintains analysis history.
    """

    def __init__(self, vector_store: VectorStore, retriever: HybridRetriever, llm: LLMProvider):
        self.vector_store = vector_store
        self.retriever = retriever
        self.llm = llm

        # Initialize subagents
        self.scope_agent = ScopeDeliverableAgent(vector_store, retriever, llm)
        self.risk_agent = RiskForecastAgent(vector_store, retriever, llm)
        self.blocker_agent = BlockerActionAgent(vector_store, retriever, llm)
        self.doc_agent = DocumentationGeneratorAgent(vector_store, retriever, llm)
        self.health_scorer = HealthScorer()

        # Store persisted documentation edits next to the active vector store directory
        # (so tests using tmp_path never touch the user's data/ folder).
        self.doc_store_path: Path = self.vector_store.index_dir.parent / "documentation_store.json"
        self.history_store_path: Path = self.vector_store.index_dir.parent / "analysis_history.json"

        # Cached state & History
        self.last_analysis: Optional[Dict[str, Any]] = None
        self.analysis_history: List[Dict[str, Any]] = self._load_history_from_disk()
        self.persisted_documentation: Optional[Dict[str, Any]] = self._load_documentation_from_disk()

    def _load_history_from_disk(self) -> List[Dict[str, Any]]:
        if not self.history_store_path.exists():
            return []
        try:
            data = json.loads(self.history_store_path.read_text(encoding="utf-8"))
            return data if isinstance(data, list) else []
        except Exception as e:
            print(f"[Orchestrator] Could not load analysis history: {e}")
            return []

    def _save_history_to_disk(self) -> None:
        try:
            self.history_store_path.parent.mkdir(parents=True, exist_ok=True)
            self.history_store_path.write_text(
                json.dumps(self.analysis_history, indent=2),
                encoding="utf-8",
            )
        except Exception as e:
            print(f"[Orchestrator] Could not save analysis history: {e}")

    def _load_documentation_from_disk(self) -> Optional[Dict[str, Any]]:
        if self.doc_store_path.exists():
            try:
                data = json.loads(self.doc_store_path.read_text(encoding="utf-8"))
                if isinstance(data, dict) and "user_stories" in data:
                    data.setdefault("blockers", [])
                    return data
            except Exception as e:
                print(f"[Orchestrator] Could not load persisted documentation store: {e}")
        return None

    def _save_documentation_to_disk(self, doc_dict: Dict[str, Any]):
        try:
            self.doc_store_path.parent.mkdir(parents=True, exist_ok=True)
            self.doc_store_path.write_text(json.dumps(doc_dict, indent=2), encoding="utf-8")
            self.persisted_documentation = doc_dict
        except Exception as e:
            print(f"[Orchestrator] Could not save documentation store: {e}")

    def run_full_pipeline(self, document_ids: Optional[List[str]] = None) -> Dict[str, Any]:
        """
        Executes the complete multi-agent workflow:
        1. Scope & Deliverable extraction
        2. Risk detection & Delivery forecasting
        3. Blocker & Action item identification
        4. Documentation generation (User Stories, Risk Register, Action Items, Pending Decisions)
        5. Holistic Project Health Scoring
        """
        print("[Orchestrator] Step 1/5: Running Scope & Deliverables Extraction Agent...")
        scope_report: ScopeReport = self.scope_agent.run(document_ids=document_ids)

        print("[Orchestrator] Step 2/5: Running Risk Detection & Delivery Forecasting Agent...")
        risks, delivery_forecast = self.risk_agent.run(document_ids=document_ids)

        print("[Orchestrator] Step 3/5: Running Blocker & Action Item Identification Agent...")
        blockers, action_items = self.blocker_agent.run(document_ids=document_ids)

        print("[Orchestrator] Step 4/5: Running Documentation Generation Agent...")
        doc_bundle: DocumentationBundle = self.doc_agent.run(
            risks=risks,
            action_items=action_items,
            scope_report=scope_report,
            blockers=blockers,
            document_ids=document_ids,
        )

        print("[Orchestrator] Step 5/5: Computing Holistic Project Health Score...")
        active_texts = [
            c.content
            for c in self.doc_agent.get_active_pool(document_ids=document_ids)
        ]
        health_report: ProjectHealthReport = self.health_scorer.compute_health(
            scope_report=scope_report,
            risks=risks,
            forecast=delivery_forecast,
            blockers=blockers,
            action_items=action_items,
            doc_bundle=doc_bundle,
            total_documents=len(self.vector_store.chunks),
            document_texts=active_texts,
        )

        agents = [self.scope_agent, self.risk_agent, self.blocker_agent, self.doc_agent]
        unique_engines = list(dict.fromkeys(a.last_engine_used for a in agents))
        engine_used = unique_engines[0] if len(unique_engines) == 1 else ", ".join(unique_engines)
        unique_errors = list(dict.fromkeys(a.last_llm_error for a in agents if a.last_llm_error))
        llm_error = " | ".join(unique_errors) if unique_errors else None

        doc_dict = doc_bundle.model_dump()
        doc_dict["engine_used"] = self.doc_agent.last_engine_used
        doc_dict["llm_error"] = self.doc_agent.last_llm_error
        self._save_documentation_to_disk(doc_dict)

        analysis_result = {
            "corpus": {
                "document_ids": document_ids or list(dict.fromkeys(
                    c.document_id for c in self.scope_agent.get_active_pool(document_ids=document_ids)
                )),
                "source_names": list(dict.fromkeys(
                    self.scope_agent.clean_doc_name(c.source_name)
                    for c in self.scope_agent.get_active_pool(document_ids=document_ids)
                )),
                "analyzed_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            },
            "scope_report": scope_report.model_dump(),
            "risks": [r.model_dump() for r in risks],
            "delivery_forecast": delivery_forecast.model_dump(),
            "blockers": [b.model_dump() for b in blockers],
            "action_items": [a.model_dump() for a in action_items],
            "documentation": doc_dict,
            "health_report": health_report.model_dump(),
            "engine_used": engine_used,
            "llm_error": llm_error,
            "agent_summary": {
                "active_llm": engine_used,
                "engine_used": engine_used,
                "llm_error": llm_error,
                "total_risks_identified": len(risks),
                "total_blockers_open": len(blockers),
                "total_action_items": len(action_items),
                "total_user_stories_generated": len(doc_bundle.user_stories),
                "total_pending_decisions": len(doc_bundle.pending_decisions),
                "overall_health_score": health_report.overall_score,
                "overall_health_tier": health_report.overall_tier,
                "health_grade": health_report.health_grade,
            },
        }

        self.last_analysis = analysis_result

        # Preserve execution history
        history_entry = {
            "id": f"run_{len(self.analysis_history) + 1}",
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "project_title": scope_report.project_title,
            "overall_score": health_report.overall_score,
            "health_grade": health_report.health_grade,
            "total_risks": len(risks),
            "total_blockers": len(blockers),
            "data": analysis_result,
        }
        self.analysis_history.append(history_entry)
        self._save_history_to_disk()

        return analysis_result

    def run_documentation_pipeline(self, document_ids: Optional[List[str]] = None) -> Dict[str, Any]:
        """Runs standalone Documentation Generation with full agent inputs and persists to disk."""
        scope_report = self.scope_agent.run(document_ids=document_ids)
        risks, _forecast = self.risk_agent.run(document_ids=document_ids)
        blockers, action_items = self.blocker_agent.run(document_ids=document_ids)
        doc_bundle = self.doc_agent.run(
            risks=risks,
            action_items=action_items,
            scope_report=scope_report,
            blockers=blockers,
            document_ids=document_ids,
        )
        doc_dict = doc_bundle.model_dump()
        doc_dict["engine_used"] = self.doc_agent.last_engine_used
        doc_dict["llm_error"] = self.doc_agent.last_llm_error
        self._save_documentation_to_disk(doc_dict)
        if self.last_analysis is not None:
            self.last_analysis["documentation"] = doc_dict
        return doc_dict

    def get_documentation(self) -> Optional[Dict[str, Any]]:
        if self.last_analysis and self.last_analysis.get("documentation"):
            return self.last_analysis["documentation"]
        return self._load_documentation_from_disk() or self.persisted_documentation

    def update_documentation_item(
        self,
        item_type: str,
        item_id: str,
        updates: Dict[str, Any],
    ) -> Optional[Dict[str, Any]]:
        """
        Updates an item (user_stories | risk_register | blockers | action_items | pending_decisions)
        with user edits and/or review_status ('draft' | 'approved' | 'rejected') and
        persists the bundle to disk immediately.
        """
        doc = self.get_documentation()
        if not doc:
            return None

        valid_collections = {
            "user_stories",
            "risk_register",
            "blockers",
            "action_items",
            "pending_decisions",
        }
        if item_type not in valid_collections:
            raise ValueError(f"Unsupported documentation collection: {item_type}")

        items = doc.get(item_type, [])
        target = None
        for entry in items:
            if entry.get("id") == item_id:
                target = entry
                break

        if target is None:
            return None

        allowed_status = {"draft", "approved", "rejected"}
        for k, v in updates.items():
            if v is None:
                continue
            if k == "review_status" and v not in allowed_status:
                raise ValueError(f"review_status must be one of {allowed_status}")
            if k in target or k in (
                "review_status",
                "cause",
                "owner",
                "supporting_sentence",
                "source_reference",
                "origin",
                "status",
            ):
                target[k] = v

        self._save_documentation_to_disk(doc)
        if self.last_analysis is not None:
            self.last_analysis["documentation"] = doc
        return doc

    def get_latest_analysis(self) -> Optional[Dict[str, Any]]:
        return self.last_analysis

    def get_analysis_history(self) -> List[Dict[str, Any]]:
        return [
            {
                "id": h["id"],
                "timestamp": h["timestamp"],
                "project_title": h["project_title"],
                "overall_score": h["overall_score"],
                "health_grade": h["health_grade"],
                "total_risks": h["total_risks"],
                "total_blockers": h["total_blockers"],
            }
            for h in self.analysis_history
        ]

    def get_history_item(self, run_id: str) -> Optional[Dict[str, Any]]:
        for h in self.analysis_history:
            if h["id"] == run_id:
                return h["data"]
        return None
