import re
from typing import List, Dict, Any, Optional, Tuple
from app.agents.base_agent import BaseAgent
from app.agents.risk_agent import RiskForecastAgent, _severity_from_labels
from app.agents.blocker_agent import BlockerActionAgent
from app.models.document import DocumentChunk
from app.models.project import (
    UserStory,
    RiskItem,
    ActionItem,
    BlockerItem,
    PendingDecision,
    DocumentationBundle,
    ScopeReport,
)


_RECOGNIZED_FEATURE_KEYWORDS = {
    "login": ("Authentication & Login Access", ["login", "log in", "sign in", "sign-in", "authenticate", "authentication", "oauth", "sso", "password"]),
    "dashboard": ("Interactive Project Dashboard", ["dashboard", "overview panel", "analytics view"]),
    "report generation": ("Report Generation & Export", ["report generation", "generate report", "export report", "markdown report", "pdf report"]),
    "notification": ("Notifications & Alerts", ["notification", "notifications", "alert", "alerts", "notify", "email alert", "reminder"]),
    "payment": ("Payment Processing & Integration", ["payment", "payments", "payment api", "checkout", "billing", "invoice", "transaction"]),
}

_KNOWN_ROLES = [
    "Product Manager",
    "Project Lead",
    "Frontend Team",
    "Backend Team",
    "Tech Lead",
    "Scrum Master",
    "Product Owner",
    "Team Member",
    "Stakeholder",
    "Administrator",
    "Instructor",
    "Developer",
    "Engineer",
    "Student",
    "Admin",
    "Manager",
    "Borrower",
    "Commuter",
    "Patient",
    "Doctor",
    "User",
]


def _normalize_role(raw_role: str) -> str:
    r = raw_role.strip()
    lower = r.lower()
    if lower in ("students",):
        return "Student"
    if lower in ("users", "end users", "end-users"):
        return "User"
    if lower in ("admins", "administrators"):
        return "Administrator"
    if lower in ("developers", "engineers"):
        return "Developer"
    if lower in ("managers", "project managers"):
        return "Manager"
    if lower in ("product managers",):
        return "Product Manager"
    if lower in ("stakeholders",):
        return "Stakeholder"
    if lower in ("instructors", "teachers"):
        return "Instructor"
    return r[:1].upper() + r[1:] if r else "User"


def _merge_sources(existing: Optional[str], incoming: Optional[str]) -> Optional[str]:
    parts: List[str] = []
    for val in (existing, incoming):
        if not val or val == "Not specified":
            continue
        for item in val.split(","):
            clean = item.strip()
            if clean and clean not in parts:
                parts.append(clean)
    return ", ".join(parts) if parts else (existing or incoming or "Not specified")


class DocumentationGeneratorAgent(BaseAgent):
    """
    Milestone 3 Documentation Generation Agent.
    Workflow:
      Project Documents -> Understand -> Identify important information ->
      Classify -> Generate structured documents -> Review and validate.

    Produces User Stories, Risk Register, Action Items, Pending Decisions, and
    Documentation Gaps grounded strictly in uploaded project documents and
    other agents' outputs, with disk-persisted review status ('draft'|'approved'|'rejected').
    """

    def __init__(self, vector_store, retriever, llm):
        super().__init__(
            name="DocumentationGeneratorAgent",
            role="Technical Documentation & Agile Artifact Specialist",
            vector_store=vector_store,
            retriever=retriever,
            llm=llm,
        )

    def run(
        self,
        risks: Optional[List[RiskItem]] = None,
        action_items: Optional[List[ActionItem]] = None,
        scope_report: Optional[ScopeReport] = None,
        blockers: Optional[List[BlockerItem]] = None,
        document_ids: Optional[List[str]] = None,
    ) -> DocumentationBundle:
        pool = self.get_active_pool(document_ids=document_ids)
        selected_ids = list(dict.fromkeys(c.document_id for c in pool))

        if not pool:
            self.last_engine_used = "Local Heuristic Engine"
            self.last_llm_error = None
            return DocumentationBundle(
                user_stories=[],
                risk_register=[],
                blockers=[],
                action_items=[],
                pending_decisions=[],
                missing_documentation_gaps=[],
                selected_document_ids=[],
                message="No documents available. Upload documents or select source documents first.",
            )

        # Ensure risk_register & action_items are populated even when run standalone (POST /api/agents/documentation)
        if risks is None:
            risk_agent = RiskForecastAgent(self.vector_store, self.retriever, self.llm)
            risks, _forecast = risk_agent.run(document_ids=selected_ids)
        if action_items is None or blockers is None:
            blocker_agent = BlockerActionAgent(self.vector_store, self.retriever, self.llm)
            extracted_blockers, extracted_actions = blocker_agent.run(document_ids=selected_ids)
            if blockers is None:
                blockers = extracted_blockers
            if action_items is None:
                action_items = extracted_actions

        context = self.get_relevant_context(
            [
                "user requirements user stories persona requested feature login dashboard report notification payment",
                "current open blockers impediments blocked tasks unresolved dependencies waiting on owners",
                "risks delay blocking waiting owner cause mitigation impact",
                "action items owner due date deadline pending decisions approval sign-off",
            ],
            top_k=8,
            document_ids=selected_ids,
        )

        # Workflow Stages 1-3: Understand, Identify, Classify
        signals = self._understand_and_identify(pool)
        classified = self._classify_signals(signals, scope_report=scope_report, risks=risks, blockers=blockers)

        prompt = f"""
You are a senior Technical Documentation & Agile Product Agent.
Generate structured project documentation strictly from the uploaded Document Context and extracted agent context below.
Rules:
- User stories format: As a [as_a], I want [i_want_to], so that [so_that].
- Include feature/module, role, acceptance_criteria, priority, and status for each story; use "Draft" when no status is stated.
- Recognize login, dashboard, report generation, notification, and payment ONLY if mentioned in the text.
- If different roles request/need the same feature, create a separate story for each role.
- Never invent facts, owners, dates, or unrelated sample domains. Use "Not specified" for missing values, and prefix AI-proposed fields (such as inferred benefit, priority, or mitigation) with "Suggested: ".
- Include exact `source_reference` (filename from '--- Source: <filename> ---') and verbatim `supporting_sentence` on every item.
- Also extract `pending_decisions` (decision_needed, decision_maker, status="Pending", source_reference, supporting_sentence).
- Also enrich `missing_documentation_gaps`.

Document Context:
{context}

Reply in strictly valid JSON matching:
{{
  "user_stories": [
    {{
      "id": "US-01",
      "title": "...",
      "as_a": "...",
      "i_want_to": "...",
      "so_that": "Suggested: ...",
      "acceptance_criteria": ["Given ... When ... Then ..."],
      "priority": "Not specified",
      "status": "Draft",
      "epic_tag": "...",
      "source_reference": "...",
      "supporting_sentence": "...",
      "review_status": "draft"
    }}
  ],
  "pending_decisions": [
    {{
      "id": "DEC-01",
      "decision_needed": "...",
      "decision_maker": "Not specified",
      "status": "Pending",
      "source_reference": "...",
      "supporting_sentence": "...",
      "review_status": "draft"
    }}
  ],
  "missing_documentation_gaps": ["..."]
}}
"""
        json_data = self.llm.generate_json(
            prompt,
            system_instruction="You are a strict documentation generator grounded only in provided text.",
        )

        user_stories: List[UserStory] = []
        pending_decisions: List[PendingDecision] = []
        gaps: List[str] = []

        if json_data and isinstance(json_data.get("user_stories"), list):
            try:
                for idx, item in enumerate(json_data.get("user_stories", []), 1):
                    support = item.get("supporting_sentence") or item.get("i_want_to") or item.get("title", "")
                    item["source_reference"] = self.validate_source_reference(
                        item.get("source_reference"), support, document_ids=selected_ids
                    )
                    item.setdefault("supporting_sentence", support)
                    item.setdefault("id", f"US-{idx:02d}")
                    item.setdefault("priority", "Not specified")
                    item.setdefault("status", "Draft")
                    item.setdefault("review_status", "draft")
                    item.setdefault("acceptance_criteria", [])
                    user_stories.append(UserStory(**item))

                for idx, dec in enumerate(json_data.get("pending_decisions", []), 1):
                    support = dec.get("supporting_sentence") or dec.get("decision_needed", "")
                    dec["source_reference"] = self.validate_source_reference(
                        dec.get("source_reference"), support, document_ids=selected_ids
                    )
                    dec.setdefault("supporting_sentence", support)
                    dec.setdefault("id", f"DEC-{idx:02d}")
                    dec.setdefault("decision_maker", "Not specified")
                    dec.setdefault("status", "Pending")
                    dec.setdefault("review_status", "draft")
                    pending_decisions.append(PendingDecision(**dec))

                gaps = list(json_data.get("missing_documentation_gaps", []))
                self.last_engine_used = self.llm.last_engine
                self.last_llm_error = self.llm.last_error
            except Exception as e:
                parse_err = f"{self.llm.last_engine} schema error ({e}); fell back to Local Heuristic Engine."
                self.last_llm_error = f"{self.llm.last_error}; {parse_err}" if self.llm.last_error else parse_err
                user_stories = []
                pending_decisions = []
                print(f"[DocGenAgent] JSON parse error: {e}. Falling back to local extractor.")
        else:
            self.last_llm_error = self.llm.last_error

        if not user_stories and not pending_decisions:
            self.last_engine_used = "Local Heuristic Engine"
            user_stories, pending_decisions, extra_risks, extra_actions, gaps = self._generate_structured_items(
                pool=pool,
                classified=classified,
                existing_risks=risks or [],
                existing_actions=action_items or [],
            )
            risks = list(risks or []) + extra_risks
            action_items = list(action_items or []) + extra_actions

        # Always also merge deterministic pending decisions if LLM missed them
        if not pending_decisions:
            pending_decisions = self._extract_pending_decisions(pool)

        # Stage 5: Review and Validate (normalize, link risks/actions, merge duplicates across docs)
        bundle = self._review_and_validate_bundle(
            user_stories=user_stories,
            risks=list(risks or []),
            action_items=list(action_items or []),
            blockers=list(blockers or []),
            pending_decisions=pending_decisions,
            gaps=gaps,
            pool=pool,
            selected_ids=selected_ids,
        )
        return bundle

    # ─── Stage 1: Understand & Identify important sentences ────────────
    def _understand_and_identify(self, pool: List[DocumentChunk]) -> List[Dict[str, str]]:
        signals: List[Dict[str, str]] = []
        for chunk in pool:
            clean_file = self.clean_doc_name(chunk.source_name)
            for raw_line in chunk.content.splitlines():
                line = re.sub(r"\(cid:\d+\)\s*", "", raw_line).strip()
                if not line or line.startswith("--- Source:"):
                    continue
                if "|" in line and "title:" in line.lower():
                    signals.append({"file": clean_file, "text": line, "kind": "csv_row"})
                    continue
                for sent in re.split(r"(?<=[.!?])\s+", line):
                    s = re.sub(r"^[-*#\d\.\s]+", "", sent).strip()
                    if len(s) >= 8:
                        signals.append({"file": clean_file, "text": s, "kind": "sentence"})
        return signals

    # ─── Stage 2: Classify signals into stories, decisions, gaps ─────
    def _classify_signals(
        self,
        signals: List[Dict[str, str]],
        scope_report: Optional[ScopeReport] = None,
        risks: Optional[List[RiskItem]] = None,
        blockers: Optional[List[BlockerItem]] = None,
    ) -> Dict[str, Any]:
        story_candidates: List[Dict[str, str]] = []
        decision_candidates: List[Dict[str, str]] = []

        for sig in signals:
            txt = sig["text"]
            tl = txt.lower()

            # Decision signals
            if (
                re.search(r"\bneeds?\s+to\s+(?:approve|decide|sign\s*off|confirm)\b", tl)
                or any(k in tl for k in ["pending decision", "decision needed", "awaiting approval", "debating", "decisions made", "to be decided"])
            ):
                decision_candidates.append(sig)

            # Story / Requirement signals
            is_user_story = "as a " in tl and "i want" in tl
            is_request = bool(re.search(r"\b(?:requested|need|needs|want|wants|allow|enable|able to|way to|should support|supports)\b", tl))
            is_recognized_feature = any(
                any(kw in tl for kw in kws)
                for _title, kws in _RECOGNIZED_FEATURE_KEYWORDS.values()
            )
            is_csv = sig["kind"] == "csv_row"
            if is_user_story or is_request or is_recognized_feature or is_csv:
                story_candidates.append(sig)

        # Also incorporate explicit in-scope items from ScopeAgent if provided
        if scope_report and scope_report.in_scope_items:
            for item in scope_report.in_scope_items:
                txt = item.supporting_sentence or item.description or item.title
                if txt:
                    story_candidates.append({
                        "file": item.source_reference or "Not specified",
                        "text": txt,
                        "kind": "scope_item",
                    })

        return {
            "all_signals": signals,
            "story_candidates": story_candidates,
            "decision_candidates": decision_candidates,
        }

    # ─── Stage 3 & 4: Generate structured artifacts locally ──────────
    @staticmethod
    def _detect_roles_in_text(text: str) -> List[str]:
        found: List[str] = []
        # 1. Look for plural or singular explicit role mentions before request/need verbs
        req_match = re.search(
            r"\b([A-Za-z][A-Za-z\s]{1,25}?)\s+(?:requested|want|wants|need|needs)\b",
            text,
            re.I,
        )
        if req_match:
            candidate_phrase = req_match.group(1).strip()
            for part in re.split(r"\s+and\s+|,\s*", candidate_phrase):
                p_clean = part.strip()
                if p_clean and p_clean.lower() not in {"the", "a", "this", "it", "they"}:
                    norm = _normalize_role(p_clean)
                    if norm not in found:
                        found.append(norm)

        # 2. Match known roles appearing in the sentence
        tl = text.lower()
        for role in _KNOWN_ROLES:
            if re.search(rf"\b{re.escape(role.lower())}s?\b", tl):
                norm = _normalize_role(role)
                if norm not in found and not any(norm.lower() in existing.lower() for existing in found):
                    found.append(norm)

        return found or ["User"]

    def _extract_pending_decisions(self, pool: List[DocumentChunk]) -> List[PendingDecision]:
        decisions: List[PendingDecision] = []
        seen = set()
        for sig in self._understand_and_identify(pool):
            txt = sig["text"]
            tl = txt.lower()
            src = sig["file"]

            # Pattern 1: `<Maker> needs to approve <X>` / `<Maker> must decide <X>`
            m = re.match(
                r"^(?:the\s+)?([A-Za-z][A-Za-z\s]{1,35}?)\s+(?:needs?\s+to|must|has\s+to|should)\s+(approve|decide|confirm|sign\s*off(?:\s+on)?)\s+(.+?)\.?$",
                txt,
                re.I,
            )
            if m:
                maker = m.group(1).strip().title()
                verb = m.group(2).strip().capitalize()
                obj = m.group(3).strip()
                decision_text = f"{verb} {obj}"
                key = re.sub(r"\W+", "", decision_text.lower())
                if key not in seen:
                    seen.add(key)
                    decisions.append(
                        PendingDecision(
                            id=f"DEC-{len(decisions)+1:02d}",
                            decision_needed=decision_text,
                            decision_maker=maker,
                            status="Pending",
                            source_reference=src,
                            supporting_sentence=txt,
                            review_status="draft",
                        )
                    )
                continue

            # Pattern 2: `pending decision` / `decision needed` / `debating` / `awaiting approval`
            if any(k in tl for k in ["pending decision", "decision needed", "awaiting approval", "debating", "to be decided", "requires approval"]):
                key = re.sub(r"\W+", "", txt[:50].lower())
                if key not in seen:
                    seen.add(key)
                    maker_m = re.search(r"(?:by|from|owner|maker)\s*[:=]?\s*([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)", txt)
                    maker = maker_m.group(1).strip() if maker_m else "Not specified"
                    decisions.append(
                        PendingDecision(
                            id=f"DEC-{len(decisions)+1:02d}",
                            decision_needed=txt,
                            decision_maker=maker,
                            status="Pending",
                            source_reference=src,
                            supporting_sentence=txt,
                            review_status="draft",
                        )
                    )

        return decisions

    def _generate_structured_items(
        self,
        pool: List[DocumentChunk],
        classified: Dict[str, Any],
        existing_risks: List[RiskItem],
        existing_actions: List[ActionItem],
    ) -> Tuple[List[UserStory], List[PendingDecision], List[RiskItem], List[ActionItem], List[str]]:
        stories: List[UserStory] = []
        seen_story_keys = set()

        for sig in classified.get("story_candidates", []):
            txt = sig["text"]
            src = sig["file"]
            tl = txt.lower()

            # 1. Explicit canonical User Story present in doc
            us_m = re.search(
                r"as\s+an?\s+([^,]+),\s*i\s+want\s+(?:to\s+)?([^,]+?)(?:,\s*so\s+that\s+(.+?))?\.?$",
                txt,
                re.I,
            )
            if us_m:
                role = _normalize_role(us_m.group(1).strip())
                feat = us_m.group(2).strip()
                ben = us_m.group(3).strip() if us_m.group(3) else f"Suggested: achieve {feat}"
                key = (role.lower(), re.sub(r"\W+", "", feat.lower())[:40])
                if key not in seen_story_keys:
                    seen_story_keys.add(key)
                    stories.append(
                        UserStory(
                            id=f"US-{len(stories)+1:02d}",
                            title=feat[:65].capitalize(),
                            as_a=role,
                            i_want_to=feat,
                            so_that=ben,
                            acceptance_criteria=[
                                f"Given {role} has access, When executing '{feat}', Then the system performs the action as specified in {src}."
                            ],
                            priority="Not specified",
                            epic_tag="Extracted Story",
                            source_reference=src,
                            supporting_sentence=txt,
                            review_status="draft",
                        )
                    )
                continue

            # 2. Explicit `"<Role> requested a way to <feature>"` / `"<Role> needs to <feature>"`
            req_m = re.search(
                r"\b([A-Za-z][A-Za-z\s]{1,25}?)\s+(?:requested|want|wants)\s+(?:a\s+way\s+to\s+|to\s+)?(.+?)(?:\s+so\s+that\s+(.+?))?\.?$",
                txt,
                re.I,
            )
            if req_m and not any(w in tl for w in ["need to approve", "needs to approve", "still not available"]):
                roles = self._detect_roles_in_text(txt)
                raw_feat = req_m.group(2).strip().rstrip(".")
                explicit_benefit = req_m.group(3).strip().rstrip(".") if req_m.group(3) else None
                for role in roles:
                    key = (role.lower(), re.sub(r"\W+", "", raw_feat.lower())[:40])
                    if key not in seen_story_keys:
                        seen_story_keys.add(key)
                        benefit = explicit_benefit or f"Suggested: enable {role} to {raw_feat} efficiently"
                        stories.append(
                            UserStory(
                                id=f"US-{len(stories)+1:02d}",
                                title=f"{role}: {raw_feat[:55]}",
                                as_a=role,
                                i_want_to=f"have a way to {raw_feat}" if "way to" in tl else raw_feat,
                                so_that=benefit,
                                acceptance_criteria=[
                                    f"Given an authorized {role}, When they {raw_feat}, Then the system displays accurate results."
                                ],
                                priority="Not specified",
                                epic_tag="User Requirement",
                                source_reference=src,
                                supporting_sentence=txt,
                                review_status="draft",
                            )
                        )
                continue

            # 3. Recognized features ONLY when mentioned in the document (`login`, `dashboard`, `report generation`, `notification`, `payment`)
            matched_recognized = False
            for feat_key, (feat_title, kws) in _RECOGNIZED_FEATURE_KEYWORDS.items():
                if any(kw in tl for kw in kws):
                    matched_recognized = True
                    # Avoid creating a duplicate feature story strictly from an approval line if an API/feature line already mentions it
                    roles = self._detect_roles_in_text(txt)
                    for role in roles:
                        key = (role.lower(), feat_key)
                        if key not in seen_story_keys:
                            seen_story_keys.add(key)
                            stories.append(
                                UserStory(
                                    id=f"US-{len(stories)+1:02d}",
                                    title=f"{feat_title} ({role})",
                                    as_a=role,
                                    i_want_to=f"use the {feat_key} capability described in '{txt[:90]}'",
                                    so_that=f"Suggested: support {feat_key} workflows reliably for {role}",
                                    acceptance_criteria=[
                                        f"Given valid configuration for {feat_key}, When {role} interacts with the workflow, Then the operation completes and updates status."
                                    ],
                                    priority="Not specified",
                                    epic_tag=feat_title,
                                    source_reference=src,
                                    supporting_sentence=txt,
                                    review_status="draft",
                                )
                            )
            if matched_recognized:
                continue

            # 4. CSV backlog rows (`Task_ID: ... | Module: ... | Title: ...`)
            if sig["kind"] == "csv_row":
                title_m = re.search(r"Title\s*:\s*([^|]+)", txt, re.I)
                mod_m = re.search(r"Module\s*:\s*([^|]+)", txt, re.I)
                prio_m = re.search(r"Priority\s*:\s*([^|]+)", txt, re.I)
                if title_m:
                    title_v = title_m.group(1).strip()
                    mod_v = mod_m.group(1).strip() if mod_m else "System Module"
                    prio_v = prio_m.group(1).strip() if prio_m else "Not specified"
                    key = ("team member", re.sub(r"\W+", "", title_v.lower())[:40])
                    if key not in seen_story_keys:
                        seen_story_keys.add(key)
                        stories.append(
                            UserStory(
                                id=f"US-{len(stories)+1:02d}",
                                title=title_v[:70],
                                as_a="Team Member",
                                i_want_to=f"deliver {title_v} within {mod_v}",
                                so_that=f"Suggested: fulfill the {mod_v} milestone tracked in {src}",
                                acceptance_criteria=[
                                    f"Given {mod_v} requirements, When {title_v} is completed, Then verification tests pass."
                                ],
                                priority=prio_v,
                                epic_tag=mod_v,
                                source_reference=src,
                                supporting_sentence=txt,
                                review_status="draft",
                            )
                        )
                continue

            # 5. General feature/capability/system statement
            if any(k in tl for k in ["feature", "requirement", "capability", "module", "implement", "supports", "system must", "shall"]):
                roles = self._detect_roles_in_text(txt)
                clean_feat = re.sub(r"^(?:the\s+system\s+(?:must|shall|should)\s+)", "", txt, flags=re.I).rstrip(".")
                for role in roles[:2]:
                    key = (role.lower(), re.sub(r"\W+", "", clean_feat.lower())[:35])
                    if key not in seen_story_keys:
                        seen_story_keys.add(key)
                        stories.append(
                            UserStory(
                                id=f"US-{len(stories)+1:02d}",
                                title=clean_feat[:65],
                                as_a=role,
                                i_want_to=clean_feat,
                                so_that=f"Suggested: satisfy documented requirement from {src}",
                                acceptance_criteria=[
                                    f"Given documented criteria in {src}, When {role} uses '{clean_feat[:50]}', Then expected behavior succeeds."
                                ],
                                priority="Not specified",
                                epic_tag="Core Requirements",
                                source_reference=src,
                                supporting_sentence=txt,
                                review_status="draft",
                            )
                        )

        pending_decisions = self._extract_pending_decisions(pool)

        # Dynamically check what standard docs are actually absent in the uploaded pool
        all_text_l = " ".join(c.content.lower() + " " + c.source_name.lower() for c in pool)
        gaps: List[str] = []
        if "test plan" not in all_text_l and "unit test" not in all_text_l and "qa" not in all_text_l:
            gaps.append("Suggested: Formal Test Plan / QA verification cases not found in uploaded documents.")
        if "runbook" not in all_text_l and "deployment" not in all_text_l and "rollback" not in all_text_l:
            gaps.append("Suggested: Deployment / operational runbook not found in uploaded documents.")
        if "risk" not in all_text_l and not existing_risks:
            gaps.append("Suggested: Formal Risk Register not explicitly included in uploaded documents.")

        return stories[:12], pending_decisions[:10], [], [], gaps

    # ─── Stage 5: Review, Validate & Merge Duplicates ────────────────
    def _review_and_validate_bundle(
        self,
        user_stories: List[UserStory],
        risks: List[RiskItem],
        action_items: List[ActionItem],
        blockers: List[BlockerItem],
        pending_decisions: List[PendingDecision],
        gaps: List[str],
        pool: List[DocumentChunk],
        selected_ids: List[str],
    ) -> DocumentationBundle:
        # 1. Merge duplicate user stories across documents
        dedup_stories: Dict[str, UserStory] = {}
        for s in user_stories:
            support = s.supporting_sentence or s.i_want_to or s.title
            s.source_reference = self.validate_source_reference(s.source_reference, support, document_ids=selected_ids)
            s.supporting_sentence = support
            if not s.review_status:
                s.review_status = "draft"
            if not s.status:
                s.status = "Draft"
            key = f"{s.as_a.lower()}::{re.sub(r'[^a-z0-9]+', '', s.i_want_to.lower())[:40]}"
            if key in dedup_stories:
                prev = dedup_stories[key]
                prev.source_reference = _merge_sources(prev.source_reference, s.source_reference)
            else:
                dedup_stories[key] = s
        final_stories = list(dedup_stories.values())
        for idx, s in enumerate(final_stories, 1):
            s.id = f"US-{idx:02d}"

        # 2. Merge duplicate risks and verify source + defaults
        dedup_risks: Dict[str, RiskItem] = {}
        for r in risks:
            support = r.supporting_sentence or r.description or r.risk_title
            r.source_reference = self.validate_source_reference(r.source_reference, support, document_ids=selected_ids)
            r.supporting_sentence = support
            if not r.cause:
                r.cause = "Not specified"
            if not r.owner:
                r.owner = "Not specified"
            if not r.probability:
                r.probability = "Not specified"
            if not r.impact:
                r.impact = "Not specified"
            if not r.review_status:
                r.review_status = "draft"
            key = re.sub(r"[^a-z0-9]+", "", r.risk_title.lower())[:45]
            if key in dedup_risks:
                prev = dedup_risks[key]
                prev.source_reference = _merge_sources(prev.source_reference, r.source_reference)
            else:
                dedup_risks[key] = r
        final_risks = list(dedup_risks.values())
        for idx, r in enumerate(final_risks, 1):
            r.id = f"RSK-{idx:02d}"

        # 3. Merge duplicate action items and link to risks when related
        dedup_actions: Dict[str, ActionItem] = {}
        for a in action_items:
            support = a.supporting_sentence or a.task_description
            a.source_reference = self.validate_source_reference(a.source_reference, support, document_ids=selected_ids)
            a.supporting_sentence = support
            if not a.assignee:
                a.assignee = "Not specified"
            if not a.priority:
                a.priority = "Not specified"
            if not a.due_date:
                a.due_date = "Not specified"
            if not a.status:
                a.status = "Pending"
            if not a.origin or a.origin == "Not specified":
                a.origin = (
                    "Explicitly Assigned"
                    if a.assignee.strip().lower() not in {"", "not specified", "unassigned"}
                    else "Unassigned"
                )
            if (
                a.status.lower() not in {"done", "completed", "resolved"}
                and re.search(
                    r"\b(?:blocked|cannot start|can't start|cannot proceed|waiting for|blocked by|blocked until)\b",
                    support,
                    re.I,
                )
            ):
                a.status = "Blocked"
            if not a.review_status:
                a.review_status = "draft"

            if not a.related_risk_or_blocker:
                action_text = f"{a.task_description} {support}"
                action_ids = set(re.findall(r"\b[A-Z]{1,8}-?\d+\b", action_text.upper()))
                action_tokens = set(re.findall(r"[a-z]{3,}", action_text.lower())) - {
                    "the", "and", "for", "with", "from", "will", "this", "that", "not",
                    "due", "task", "blocker", "action", "when", "until", "cannot",
                }
                for blocker in blockers:
                    blocker_text = f"{blocker.title} {blocker.description} {blocker.supporting_sentence or ''}"
                    blocker_ids = set(re.findall(r"\b[A-Z]{1,8}-?\d+\b", blocker_text.upper()))
                    blocker_tokens = set(re.findall(r"[a-z]{3,}", blocker_text.lower())) - {
                        "the", "and", "for", "with", "from", "will", "this", "that", "not",
                        "due", "task", "blocker", "action", "when", "until", "cannot",
                    }
                    same_source = a.source_reference == blocker.source_reference
                    if action_ids & blocker_ids or (same_source and len(action_tokens & blocker_tokens) >= 2):
                        a.related_risk_or_blocker = blocker.id
                        break

            # Link action to matching risk if not already linked
            if not a.related_risk_or_blocker and final_risks:
                a_tokens = set(re.findall(r"[a-z]{3,}", a.task_description.lower()))
                for r in final_risks:
                    r_tokens = set(re.findall(r"[a-z]{3,}", f"{r.risk_title} {r.description}".lower()))
                    if len(a_tokens & r_tokens) >= 2:
                        a.related_risk_or_blocker = r.id
                        break

            key = re.sub(r"[^a-z0-9]+", "", a.task_description.lower())[:45]
            if key in dedup_actions:
                prev = dedup_actions[key]
                prev.source_reference = _merge_sources(prev.source_reference, a.source_reference)
                if prev.assignee == "Not specified" and a.assignee != "Not specified":
                    prev.assignee = a.assignee
                if prev.due_date == "Not specified" and a.due_date != "Not specified":
                    prev.due_date = a.due_date
            else:
                dedup_actions[key] = a
        final_actions = list(dedup_actions.values())
        for idx, a in enumerate(final_actions, 1):
            a.id = f"ACT-{idx:02d}"

        final_blockers: List[BlockerItem] = []
        for blocker in blockers:
            support = blocker.supporting_sentence or blocker.description or blocker.title
            blocker.source_reference = self.validate_source_reference(
                blocker.source_reference, support, document_ids=selected_ids
            )
            blocker.supporting_sentence = support
            if not blocker.review_status:
                blocker.review_status = "draft"
            final_blockers.append(blocker)

        # 4. Merge duplicate pending decisions
        dedup_decisions: Dict[str, PendingDecision] = {}
        for d in pending_decisions:
            support = d.supporting_sentence or d.decision_needed
            d.source_reference = self.validate_source_reference(d.source_reference, support, document_ids=selected_ids)
            d.supporting_sentence = support
            if not d.decision_maker:
                d.decision_maker = "Not specified"
            if not d.status:
                d.status = "Pending"
            if not d.review_status:
                d.review_status = "draft"
            key = re.sub(r"[^a-z0-9]+", "", d.decision_needed.lower())[:45]
            if key in dedup_decisions:
                prev = dedup_decisions[key]
                prev.source_reference = _merge_sources(prev.source_reference, d.source_reference)
            else:
                dedup_decisions[key] = d
        final_decisions = list(dedup_decisions.values())
        for idx, d in enumerate(final_decisions, 1):
            d.id = f"DEC-{idx:02d}"

        message = None
        if not final_stories and not final_risks and not final_blockers and not final_actions and not final_decisions:
            message = "No user stories or structured documentation items could be extracted from the selected documents."
        elif not final_stories:
            message = "No explicit user stories could be extracted from the selected documents."

        return DocumentationBundle(
            user_stories=final_stories,
            risk_register=final_risks,
            blockers=final_blockers,
            action_items=final_actions,
            pending_decisions=final_decisions,
            missing_documentation_gaps=gaps,
            selected_document_ids=selected_ids,
            message=message,
        )
