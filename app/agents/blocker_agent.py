import re
from typing import Dict, List, Tuple, Optional
from app.agents.base_agent import BaseAgent
from app.models.document import DocumentChunk
from app.models.project import BlockerItem, ActionItem


class BlockerActionAgent(BaseAgent):
    """
    Blocker and Action Item Identification Agent.
    Extracts active impediments, stuck tasks, open blockers, and assigned
    action items strictly from uploaded meeting notes, tasks, and updates.
    """

    def __init__(self, vector_store, retriever, llm):
        super().__init__(
            name="BlockerActionAgent",
            role="Blocker & Action Item Identification Specialist",
            vector_store=vector_store,
            retriever=retriever,
            llm=llm,
        )

    def run(self, document_ids: Optional[List[str]] = None) -> Tuple[List[BlockerItem], List[ActionItem]]:
        context = self.get_relevant_context(
            [
                "blocker blocked impediment stuck issue error failure dependency wait delay not available",
                "action item to-do todo next steps will provide assigned owner due date by friday follow-up",
                "sprint meeting notes retrospective status updates task obstacles pending",
            ],
            top_k=6,
            document_ids=document_ids,
        )

        prompt = f"""
You are an expert Project Scrum Master & Blocker Resolution Agent.
Analyze the following project document excerpts strictly without inventing missing values (use "Not specified" if absent):
1. Blockers: id, title, description, severity (critical|high|medium|low), assigned_owner ("Not specified" if absent), impacted_deliverable ("Not specified" if absent), suggested_resolution (prefix with "Suggested: "), status (open|investigating|resolved), source_reference (exact filename from '--- Source: <filename> ---'), supporting_sentence
2. Action Items: id, task_description, assignee ("Not specified" if absent), priority ("Not specified" unless stated in text, or "Suggested: Medium"), due_date ("Not specified" if absent), related_risk_or_blocker, origin ("Explicitly Assigned" when the document names an assignee, otherwise "Unassigned"), status (Pending|todo|in_progress|done|Blocked), source_reference, supporting_sentence

Document Context:
{context}

Respond in strictly valid JSON matching that schema.
"""
        json_data = self.llm.generate_json(
            prompt,
            system_instruction="You are a strict blocker and action item identification agent. Only extract items present in the document text.",
        )
        if json_data and "blockers" in json_data and "action_items" in json_data:
            try:
                blockers = []
                for idx, b in enumerate(json_data["blockers"], 1):
                    support = b.get("supporting_sentence") or b.get("description") or b.get("title", "")
                    b["source_reference"] = self.validate_source_reference(
                        b.get("source_reference"), support, document_ids=document_ids
                    )
                    b.setdefault("supporting_sentence", support)
                    b.setdefault("id", f"BLK-{idx:02d}")
                    b.setdefault("assigned_owner", "Not specified")
                    b.setdefault("impacted_deliverable", "Not specified")
                    blockers.append(BlockerItem(**b))

                actions = []
                for idx, a in enumerate(json_data["action_items"], 1):
                    support = a.get("supporting_sentence") or a.get("task_description", "")
                    a["source_reference"] = self.validate_source_reference(
                        a.get("source_reference"), support, document_ids=document_ids
                    )
                    a.setdefault("supporting_sentence", support)
                    a.setdefault("id", f"ACT-{idx:02d}")
                    a.setdefault("assignee", "Not specified")
                    a.setdefault("priority", "Not specified")
                    a.setdefault("due_date", "Not specified")
                    a.setdefault("status", "Pending")
                    if not a.get("origin"):
                        a["origin"] = (
                            "Explicitly Assigned"
                            if a["assignee"].strip().lower() not in {"", "not specified", "unassigned"}
                            else "Unassigned"
                        )
                    actions.append(ActionItem(**a))

                self.last_engine_used = self.llm.last_engine
                self.last_llm_error = self.llm.last_error
                return blockers, actions
            except Exception as e:
                parse_err = f"{self.llm.last_engine} schema error ({e}); fell back to Local Heuristic Engine."
                self.last_llm_error = f"{self.llm.last_error}; {parse_err}" if self.llm.last_error else parse_err
                print(f"[BlockerAgent] JSON parse error: {e}. Falling back to dynamic heuristic extractor.")
        else:
            self.last_llm_error = self.llm.last_error

        self.last_engine_used = "Local Heuristic Engine"
        return self._heuristic_extraction(context, document_ids=document_ids)

    @staticmethod
    def _extract_due_date(text: str) -> str:
        # Check `(Due: Nov 14)` or `by Friday` / `by Wednesday` / ISO dates
        due_paren = re.search(r"\bDue(?:\s+Date)?\s*[:=]\s*([A-Za-z]+\s+\d{1,2}|\d{4}-\d{2}-\d{2}|[A-Za-z]+)", text, re.I)
        if due_paren:
            return due_paren.group(1).strip()
        by_day = re.search(
            r"\bby\s+(Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday|(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+\d{1,2}|\d{4}-\d{2}-\d{2})\b",
            text,
            re.I,
        )
        if by_day:
            val = by_day.group(1).strip()
            return val.capitalize() if val.lower() in {"monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"} else val
        iso_m = re.search(r"\b(20\d{2}-\d{2}-\d{2})\b", text)
        if iso_m:
            return iso_m.group(1)
        return "Not specified"

    @staticmethod
    def _extract_assignee(text: str) -> str:
        owner_explicit = re.search(r"\b(?:Owner|Assignee|Assigned to)\s*[:=]\s*([A-Z][A-Za-z\s]+?)(?=\s*\||$|\.)", text, re.I)
        if owner_explicit:
            return owner_explicit.group(1).strip()

        team_will = re.search(
            r"\b(?:the\s+)?([A-Za-z]+\s+team)\s+(?:will|must|needs to|to|should)\b",
            text,
            re.I,
        )
        if team_will:
            return team_will.group(1).strip().title()

        person_to = re.search(
            r"(?:^|[:.\-\s])([A-Z][a-z]{1,20})\s+(?:to|will|should)\s+[a-z]",
            text,
        )
        if person_to:
            cand = person_to.group(1).strip()
            if cand.lower() not in {"the", "this", "that", "action", "blocker", "team", "user"}:
                return cand
        return "Not specified"

    @staticmethod
    def _extract_priority(text: str) -> str:
        m = re.search(r"\bPriority\s*[:=]\s*(Critical|Urgent|High|Medium|Low)\b", text, re.I)
        if m:
            return m.group(1).capitalize()
        return "Not specified"

    @staticmethod
    def _blocker_section_heading(line: str) -> Optional[str]:
        clean = re.sub(r"^#+\s*", "", line).strip().strip("*").strip()
        clean = re.sub(r"^\s*(?:[-*+]|\d+(?:\.\d+)*(?:[.)])?)\s+", "", clean)
        normalized = re.sub(r"[\s&/]+", " ", clean).strip().strip(":").lower()
        if (
            "planned fix" in normalized
            and "area" in normalized
            and any(term in normalized for term in ("what is going wrong", "what was observed", "current limitation"))
        ):
            return "limitations_table"
        if re.search(r"\b(?:current status and )?(?:known|current) limitations?\b", normalized):
            return "limitations"
        has_blocker_topic = bool(re.search(r"\b(?:blockers?|impediments?)\b", normalized))
        is_heading = (
            line.lstrip().startswith("#")
            or line.strip().endswith(":")
            or normalized in {
                "blocker",
                "blockers",
                "active blockers",
                "current blockers",
                "open blockers",
                "impediment",
                "impediments",
                "active impediments",
                "current impediments",
                "blockers and issues",
                "blockers and impediments",
                "resolved blockers",
                "closed blockers",
                "resolved impediments",
            }
        )
        if has_blocker_topic and is_heading:
            if re.search(r"\b(?:resolved|closed|fixed|completed|historical)\b", normalized):
                return "resolved"
            return "blocker"
        if normalized in {
            "action items",
            "scope",
            "in scope",
            "out of scope",
            "risks",
            "risk register",
            "deliverables",
            "pending decisions",
            "resolved blockers",
            "closed blockers",
            "resolved impediments",
            "status",
            "current status",
            "sprint progress",
            "summary",
            "near-term improvements",
            "near term improvements",
            "roadmap",
            "future work",
        } and (is_heading or len(clean) < 60):
            return "other"
        if line.lstrip().startswith("#") or re.match(r"^\s*\d+\.\d+(?:\.\d+)*[.)]?\s+\S", line):
            return "other"
        return None

    @staticmethod
    def _has_limitation_evidence(text: str) -> bool:
        return bool(
            re.search(
                r"\b(?:not yet|not built|not measured|not a measurement|still pending|pending|"
                r"depends on|cannot|unable to|unavailable|inaccurate|inconsistent|simulated,? not real|"
                r"not always|does not always|stop partway|limited to|only .{0,40} covered|"
                r"no server[- ]side|need(?:s)? (?:further|more|the most) work|"
                r"without (?:pretrained )?weights|untrained|exposed|committed)\b",
                text.lower(),
            )
        )

    def _extract_limitation_table_rows(
        self, ordered_pool: List[DocumentChunk]
    ) -> List[Tuple[str, str, str, str, str]]:
        rows: List[Tuple[str, str, str, str, str]] = []
        states: Dict[str, Dict[str, Any]] = {}

        def flush_cell(document_id: str, source_name: str) -> None:
            state = states[document_id]
            value = re.sub(
                r"(?:---\s*Page\s+\d+\s*---|\[Table Page \d+\]:)",
                " ",
                state["cell"],
                flags=re.I,
            )
            value = re.sub(r"\s+", " ", value).strip()
            state["cell"] = ""
            if not value:
                return
            sentences = re.split(r"(?<=[.!?])\s+", value)
            if (
                len(sentences) > 1
                and len(sentences[-1].split()) <= 5
                and sentences[-1].rstrip(".!?").lower() in sentences[-2].lower()
            ):
                sentences.pop()
                value = " ".join(sentences).strip()
            state["cells"].append(value)
            if len(state["cells"]) == 3:
                area, limitation, planned_fix = state["cells"]
                if self._has_limitation_evidence(limitation):
                    rows.append(
                        (
                            document_id,
                            self.clean_doc_name(source_name),
                            area,
                            limitation,
                            planned_fix,
                        )
                    )
                state["cells"] = []

        for chunk in ordered_pool:
            document_id = chunk.document_id
            state = states.setdefault(document_id, {"active": False, "cell": "", "cells": []})
            for raw_line in chunk.content.splitlines():
                section = self._blocker_section_heading(raw_line)
                if section is not None:
                    if state["active"]:
                        flush_cell(document_id, chunk.source_name)
                    state["active"] = section == "limitations_table"
                    if state["active"]:
                        state["cell"] = ""
                        state["cells"] = []
                    continue
                if not state["active"]:
                    continue

                row_label = raw_line.split("|", 1)[0].strip()
                if (
                    "|" in raw_line
                    and re.fullmatch(r"[A-Z][A-Za-z0-9/&() -]{1,40}", row_label)
                ):
                    if state["cell"]:
                        flush_cell(document_id, chunk.source_name)
                    if state["cells"]:
                        state["cells"] = []

                parts = raw_line.split("|")
                for part_index, part in enumerate(parts):
                    if part.strip():
                        state["cell"] += " " + part.strip()
                    if part_index < len(parts) - 1:
                        flush_cell(document_id, chunk.source_name)

        for document_id, state in states.items():
            if state["active"]:
                source_name = next(c.source_name for c in ordered_pool if c.document_id == document_id)
                flush_cell(document_id, source_name)

        return rows

    def _heuristic_extraction(
        self, context: str, document_ids: Optional[List[str]] = None
    ) -> Tuple[List[BlockerItem], List[ActionItem]]:
        pool = self.get_active_pool(document_ids=document_ids)
        if not pool or not context.strip():
            return [], []

        blockers: List[BlockerItem] = []
        action_items: List[ActionItem] = []
        seen_blk = set()
        seen_act = set()
        section_by_document: Dict[str, Optional[str]] = {}

        ordered_pool = sorted(pool, key=lambda c: (self.clean_doc_name(c.source_name), c.chunk_index))
        limitation_rows = self._extract_limitation_table_rows(ordered_pool)
        limitation_table_documents = {row[0] for row in limitation_rows}
        for document_id, source_name, area, limitation, planned_fix in limitation_rows:
            description = f"{area}: {limitation}"
            blocker_id = f"BLK-{len(blockers) + 1:02d}"
            seen_blk.add(re.sub(r"\W+", "", description[:50].lower()))
            severity = "high" if re.search(r"\b(?:security|exposed|cannot|unavailable)\b", limitation, re.I) else "medium"
            blockers.append(
                BlockerItem(
                    id=blocker_id,
                    title=description[:75],
                    description=description,
                    severity=severity,
                    assigned_owner="Not specified",
                    impacted_deliverable=area,
                    suggested_resolution=(
                        f"Suggested: {planned_fix}"
                        if planned_fix
                        else "Suggested: Confirm an owner and timeline for this limitation."
                    ),
                    status="open",
                    source_reference=source_name,
                    supporting_sentence=limitation,
                )
            )
            if planned_fix:
                seen_act.add(re.sub(r"\W+", "", planned_fix[:45].lower()))
                action_items.append(
                    ActionItem(
                        id=f"ACT-{len(action_items) + 1:02d}",
                        task_description=planned_fix,
                        assignee="Not specified",
                        priority="Not specified",
                        due_date="Not specified",
                        related_risk_or_blocker=blocker_id,
                        origin="Unassigned",
                        status="Pending",
                        source_reference=source_name,
                        supporting_sentence=planned_fix,
                        review_status="draft",
                    )
                )

        for chunk in ordered_pool:
            clean_file = self.clean_doc_name(chunk.source_name)
            current_section = section_by_document.get(chunk.document_id)
            lines = [l.strip() for l in chunk.content.splitlines() if l.strip()]

            for idx, raw_line in enumerate(lines):
                if raw_line.startswith("--- Source:"):
                    continue

                section_heading = self._blocker_section_heading(raw_line)
                if section_heading is not None:
                    current_section = section_heading
                    section_by_document[chunk.document_id] = current_section
                    continue
                if current_section == "limitations_table":
                    continue

                # Handle CSV row records (`Task_ID: TSK-103 | ... | Status: Blocked | ...`)
                if "|" in raw_line and ("status:" in raw_line.lower() or "task_id:" in raw_line.lower()):
                    status_m = re.search(r"Status\s*:\s*([^|]+)", raw_line, re.I)
                    title_m = re.search(r"Title\s*:\s*([^|]+)", raw_line, re.I)
                    assignee_m = re.search(r"Assignee\s*:\s*([^|]+)", raw_line, re.I)
                    prio_m = re.search(r"Priority\s*:\s*([^|]+)", raw_line, re.I)
                    due_m = re.search(r"Due_Date\s*:\s*([^|]+)", raw_line, re.I)

                    status_val = status_m.group(1).strip() if status_m else ""
                    title_val = title_m.group(1).strip() if title_m else raw_line
                    assignee_val = assignee_m.group(1).strip() if assignee_m else "Not specified"
                    prio_val = prio_m.group(1).strip() if prio_m else "Not specified"
                    due_val = due_m.group(1).strip() if due_m else "Not specified"

                    if "blocked" in status_val.lower():
                        sig = re.sub(r"\W+", "", title_val.lower())
                        if sig not in seen_blk:
                            seen_blk.add(sig)
                            sev = "critical" if prio_val.lower() == "critical" else ("high" if prio_val.lower() == "high" else "medium")
                            blockers.append(
                                BlockerItem(
                                    id=f"BLK-{len(blockers)+1:02d}",
                                    title=title_val[:75],
                                    description=raw_line,
                                    severity=sev,
                                    assigned_owner=assignee_val,
                                    impacted_deliverable=title_val[:60],
                                    suggested_resolution="Suggested: Unblock task dependencies with assigned owner.",
                                    status="open",
                                    source_reference=clean_file,
                                    supporting_sentence=raw_line,
                                )
                            )
                    elif status_val.lower() in ("todo", "pending", "in progress"):
                        sig = re.sub(r"\W+", "", title_val.lower())
                        if sig not in seen_act:
                            seen_act.add(sig)
                            action_items.append(
                                ActionItem(
                                    id=f"ACT-{len(action_items)+1:02d}",
                                    task_description=title_val,
                                    assignee=assignee_val,
                                    priority=prio_val,
                                    due_date=due_val,
                                    origin=(
                                        "Explicitly Assigned"
                                        if assignee_val.strip().lower() not in {"", "not specified", "unassigned"}
                                        else "Unassigned"
                                    ),
                                    status="Pending" if status_val.lower() == "todo" else status_val,
                                    source_reference=clean_file,
                                    supporting_sentence=raw_line,
                                    review_status="draft",
                                )
                            )
                    continue

                # Attach parenthetical metadata like `(Due: Nov 14)` to its preceding sentence before splitting
                normalized_line = re.sub(r"\.\s*\(([^)]*(?:due|owner|priority)[^)]*)\)", r" (\1).", raw_line, flags=re.I)
                sentences = re.split(r"(?<=[.!?])\s+", normalized_line)
                for s_idx, sent in enumerate(sentences):
                    clean_sent = re.sub(r"^[-*#\d\.\s]+", "", sent).strip()
                    if len(clean_sent) < 8:
                        continue
                    line_lower = clean_sent.lower()

                    # Look ahead at indented metadata line (`- Owner: Alex | Priority: Critical`)
                    extra_meta = ""
                    if idx + 1 < len(lines) and ("owner:" in lines[idx + 1].lower() or "priority:" in lines[idx + 1].lower()):
                        extra_meta = lines[idx + 1]
                    if idx + 2 < len(lines) and ("owner:" in lines[idx + 2].lower() or "priority:" in lines[idx + 2].lower()):
                        extra_meta += " " + lines[idx + 2]
                    combined_for_meta = f"{clean_sent} {extra_meta}".strip()

                    # 1. Blockers
                    is_blocker = bool(re.search(r"\b(?:blocker|blocked|impediment)\b", line_lower)) or any(
                        k in line_lower
                        for k in ["stuck on", "waiting on", "waiting for", "failing"]
                    )
                    is_documented_limitation = (
                        current_section == "limitations"
                        and chunk.document_id not in limitation_table_documents
                        and self._has_limitation_evidence(clean_sent)
                    )
                    if is_documented_limitation and not any(
                        phrase in line_lower
                        for phrase in ("areas below", "documenting them clearly", "these points come from")
                    ):
                        is_blocker = True
                    if "not available" in line_lower:
                        is_blocker = is_blocker or any(
                            signal in line_lower
                            for signal in [
                                "still not available",
                                "waiting",
                                "blocking",
                                "cannot proceed",
                                "prevent",
                                "delay",
                                "failure",
                            ]
                        )
                    if "unavailable" in line_lower:
                        is_blocker = is_blocker or any(
                            signal in line_lower
                            for signal in ["waiting", "blocking", "cannot proceed", "prevent", "delay", "failure"]
                        )
                    if "rate limit" in line_lower:
                        is_blocker = is_blocker or any(
                            signal in line_lower
                            for signal in ["429", "caus", "throttl", "fail", "error", "block", "delay"]
                        )
                    is_metadata = bool(re.match(r"^(?:owner|assignee|priority|due date|status)\s*[:=]", line_lower))
                    is_resolved_line = bool(
                        re.match(r"^(?:resolved|closed|fixed|completed|no longer blocked)\b", line_lower)
                    )
                    if current_section == "blocker" and not is_metadata and not is_resolved_line:
                        is_blocker = True
                    if current_section == "resolved" or is_metadata or is_resolved_line:
                        is_blocker = False
                    # Do not classify pure action sub-bullets (`- Action: Priya to publish...`) as blockers
                    if is_blocker and not line_lower.startswith("action:"):
                        sig = re.sub(r"\W+", "", clean_sent[:50].lower())
                        if sig not in seen_blk:
                            seen_blk.add(sig)
                            severity = (
                                "critical"
                                if any(w in combined_for_meta.lower() for w in ["critical", "showstopper", "cannot proceed", "429"])
                                else ("high" if "high" in combined_for_meta.lower() or "waiting" in line_lower or "not available" in line_lower else "medium")
                            )
                            owner = self._extract_assignee(combined_for_meta)
                            impact_m = re.search(r"blocking\s+([^.;]+)", clean_sent, re.I)
                            impacted = impact_m.group(1).strip() if impact_m else "Not specified"
                            blockers.append(
                                BlockerItem(
                                    id=f"BLK-{len(blockers)+1:02d}",
                                    title=re.sub(r"^BLOCKER:\s*", "", clean_sent, flags=re.I)[:75],
                                    description=clean_sent,
                                    severity=severity,
                                    assigned_owner=owner,
                                    impacted_deliverable=impacted,
                                    suggested_resolution="Suggested: Align dependency owner and unblock impacted workflow.",
                                    status="open",
                                    source_reference=clean_file,
                                    supporting_sentence=clean_sent,
                                )
                            )

                    # 2. Action Items (explicit Action/ACT bullets OR `X will <do Y> by <date>` / `<Person> to <do Y>`)
                    has_action_id = bool(re.search(r"\bACT-\d+\b", clean_sent, re.I))
                    is_explicit_action = has_action_id or any(
                        k in line_lower for k in ["action:", "action item", "todo:", "to-do", "next step"]
                    )
                    action_text = clean_sent.rsplit("|", 1)[-1].strip()
                    is_limitation_action = (
                        current_section == "limitations"
                        and chunk.document_id not in limitation_table_documents
                        and bool(
                        re.match(
                            r"^(?:add|build|fix|connect|test|repair|create|make|check|write|evaluate|train|"
                            r"load|revoke|replace|remove|report|apply|use|set up)\b",
                            action_text,
                            re.I,
                        )
                        )
                    )
                    is_commitment = bool(
                        re.search(r"\b(?:will|must|should)\s+(?:provide|implement|publish|complete|build|conduct|deliver|fix|deploy|create|update|integrate|verify|prepare)\b", line_lower)
                        or re.search(r"\b[A-Z][a-z]+\s+to\s+(?:integrate|implement|publish|build|conduct|provide|complete|fix|deliver)\b", clean_sent)
                    )
                    # Ignore `product manager needs to approve...` here so it goes to PendingDecision instead of duplicating as an action item
                    is_approval_decision = bool(re.search(r"\bneeds?\s+to\s+(?:approve|decide|sign\s*off|confirm)\b", line_lower))

                    if (is_explicit_action or is_commitment or is_limitation_action) and not is_approval_decision and not line_lower.startswith("blocker"):
                        desc = re.sub(
                            r"^(?:ACT-\d+\s*[:\-]\s*|Action\s*[:\-]\s*)",
                            "",
                            action_text if is_limitation_action else clean_sent,
                            flags=re.I,
                        ).strip()
                        sig = re.sub(r"\W+", "", desc[:45].lower())
                        if sig not in seen_act:
                            seen_act.add(sig)
                            assignee = self._extract_assignee(combined_for_meta)
                            due = self._extract_due_date(combined_for_meta)
                            prio = self._extract_priority(combined_for_meta)
                            action_items.append(
                                ActionItem(
                                    id=f"ACT-{len(action_items)+1:02d}",
                                    task_description=desc,
                                    assignee=assignee,
                                    priority=prio,
                                    due_date=due,
                                    origin=(
                                        "Explicitly Assigned"
                                        if assignee.strip().lower() not in {"", "not specified", "unassigned"}
                                        else "Unassigned"
                                    ),
                                    status="Pending",
                                    source_reference=clean_file,
                                    supporting_sentence=action_text if is_limitation_action else clean_sent,
                                    review_status="draft",
                                )
                            )

        return self.limit_by_source(blockers, 10), self.limit_by_source(action_items, 12)
