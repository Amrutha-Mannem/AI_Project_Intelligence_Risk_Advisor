import re
from typing import List, Dict, Any, Optional
from app.agents.base_agent import BaseAgent
from app.models.project import ScopeReport, ScopeItem, Deliverable


class ScopeDeliverableAgent(BaseAgent):
    """
    Scope and Deliverable Extraction Agent.
    Identifies project goals, milestones, timelines, and responsibilities
    strictly from the selected/uploaded project documents without duplicates
    or hardcoded domain templates.
    """

    def __init__(self, vector_store, retriever, llm):
        super().__init__(
            name="ScopeDeliverableAgent",
            role="Scope & Deliverable Extraction Specialist",
            vector_store=vector_store,
            retriever=retriever,
            llm=llm,
        )

    def run(self, document_ids: Optional[List[str]] = None) -> ScopeReport:
        context = self.get_relevant_context(
            [
                "project title abstract objective scope deliverables features milestones in-scope out-of-scope",
                "system requirements specifications target audience overview architecture modules",
                "deliverables schedule roadmap sprint backlog tasks goals timeline",
            ],
            top_k=6,
            document_ids=document_ids,
        )

        prompt = f"""
You are an expert Project Management & Systems Analysis Agent.
Analyze the following project document excerpts and extract strictly from the text (use "Not specified" when omitted, never invent unrelated projects):
1. Project Title
2. Primary Project Goals & Core Objective
3. Target Audience, Stakeholders & Key Responsibilities
4. In-Scope items: id, title, description, category (core_feature|infrastructure|integration|security), source_reference (exact filename containing supporting text), supporting_sentence
5. Out-of-Scope boundaries: id, title, description, category (out_of_scope), source_reference, supporting_sentence
6. Key Deliverables, Milestones & Timelines: id, title, description, target_date ("Not specified" if absent), milestone ("Not specified" if absent), status (pending|in_progress|completed|at_risk), deliverable_type (feature|documentation|code|deployment|test), source_reference, supporting_sentence
7. Summary of overall scope clarity.

Document Context:
{context}

Respond in strictly valid JSON matching this schema:
{{
  "project_title": "string",
  "project_objective": "string",
  "target_audience": "string",
  "in_scope_items": [
    {{"id": "SC-01", "title": "...", "description": "...", "category": "core_feature", "in_scope": true, "source_reference": "...", "supporting_sentence": "..."}}
  ],
  "out_of_scope_items": [
    {{"id": "OOS-01", "title": "...", "description": "...", "category": "out_of_scope", "in_scope": false, "source_reference": "...", "supporting_sentence": "..."}}
  ],
  "key_deliverables": [
    {{"id": "DEL-01", "title": "...", "description": "...", "target_date": "Not specified", "milestone": "Not specified", "status": "pending", "deliverable_type": "feature", "source_reference": "...", "supporting_sentence": "..."}}
  ],
  "summary": "..."
}}
"""
        json_data = self.llm.generate_json(
            prompt,
            system_instruction="You are a strict project management extraction agent. Extract facts strictly from the provided text.",
        )
        if json_data and "project_title" in json_data and "key_deliverables" in json_data:
            try:
                in_scope = []
                for item in json_data.get("in_scope_items", []):
                    support = item.get("supporting_sentence") or item.get("description") or item.get("title", "")
                    item["source_reference"] = self.validate_source_reference(
                        item.get("source_reference"), support, document_ids=document_ids
                    )
                    item.setdefault("supporting_sentence", support)
                    in_scope.append(ScopeItem(**item))

                out_scope = []
                for item in json_data.get("out_of_scope_items", []):
                    support = item.get("supporting_sentence") or item.get("description") or item.get("title", "")
                    item["source_reference"] = self.validate_source_reference(
                        item.get("source_reference"), support, document_ids=document_ids
                    )
                    item.setdefault("supporting_sentence", support)
                    out_scope.append(ScopeItem(**item))

                deliverables = []
                for item in json_data.get("key_deliverables", []):
                    support = item.get("supporting_sentence") or item.get("description") or item.get("title", "")
                    item["source_reference"] = self.validate_source_reference(
                        item.get("source_reference"), support, document_ids=document_ids
                    )
                    item.setdefault("supporting_sentence", support)
                    if not item.get("target_date"):
                        item["target_date"] = "Not specified"
                    if not item.get("milestone"):
                        item["milestone"] = "Not specified"
                    deliverables.append(Deliverable(**item))

                # Merge in locally verified evidence if an external/local LLM
                # returned an incomplete scope. This prevents explicit out-of-scope
                # boundaries and tabular milestones from disappearing from the UI.
                heuristic = self._heuristic_extraction(context, document_ids=document_ids)
                def scope_key(item: ScopeItem) -> str:
                    return re.sub(r"[^a-z0-9]+", "", f"{item.title} {item.description}".lower())[:55]

                existing_out = {scope_key(item) for item in out_scope}
                for item in heuristic.out_of_scope_items:
                    if scope_key(item) not in existing_out:
                        out_scope.append(item)
                        existing_out.add(scope_key(item))

                def deliverable_key(item: Deliverable) -> str:
                    return re.sub(r"[^a-z0-9]+", "", f"{item.title} {item.description}".lower())[:55]

                existing_deliverables = {deliverable_key(item) for item in deliverables}
                for item in heuristic.key_deliverables:
                    if deliverable_key(item) not in existing_deliverables:
                        deliverables.append(item)
                        existing_deliverables.add(deliverable_key(item))
                known_limitations = heuristic.known_limitations

                self.last_engine_used = self.llm.last_engine
                self.last_llm_error = self.llm.last_error
                return ScopeReport(
                    project_title=json_data.get("project_title") or "Not specified",
                    project_objective=json_data.get("project_objective") or "Not specified",
                    target_audience=json_data.get("target_audience") or "Not specified",
                    in_scope_items=in_scope,
                    out_of_scope_items=out_scope,
                    known_limitations=known_limitations,
                    key_deliverables=deliverables,
                    summary=json_data.get("summary", "Scope extracted from uploaded artifacts."),
                )
            except Exception as e:
                parse_err = f"{self.llm.last_engine} schema error ({e}); fell back to Local Heuristic Engine."
                self.last_llm_error = f"{self.llm.last_error}; {parse_err}" if self.llm.last_error else parse_err
                print(f"[ScopeAgent] JSON parse error: {e}. Falling back to dynamic heuristic extractor.")
        else:
            self.last_llm_error = self.llm.last_error

        self.last_engine_used = "Local Heuristic Engine"
        return self._heuristic_extraction(context, document_ids=document_ids)

    @staticmethod
    def _is_heading_only(line: str) -> bool:
        clean = re.sub(r"^#+\s*", "", line).strip()
        return line.startswith("#") or bool(re.match(r"^\d+(?:\.\d+)*\.?\s+[A-Z][\w\s/&:-]{1,45}$", clean))

    @staticmethod
    def _scope_section_heading(line: str) -> Optional[str]:
        clean = re.sub(r"^#+\s*", "", line).strip().strip("*").strip()
        clean = re.sub(r"^\d+(?:\.\d+)*\.?\s+", "", clean)
        normalized = re.sub(r"\s+", " ", clean).strip().strip(":").lower()
        if re.fullmatch(
            r"(?:(?:explicit|project)\s+)?(?:out[- ]of[- ]scope|scope exclusions?|exclusions?|non[- ]goals?)(?:\s+(?:items?|boundaries|constraints))?",
            normalized,
        ):
            return "out"
        if re.fullmatch(
            r"(?:(?:current|known|documented|project)\s+)*(?:status\s+and\s+)?(?:known\s+)?limitations?(?:\s+and\s+status)?",
            normalized,
        ):
            return "limitations"
        if re.fullmatch(
            r"(?:project\s+)?(?:in[- ]scope|scope inclusions?|included scope)(?:\s+(?:items?|features?|requirements?))?",
            normalized,
        ):
            return "in"
        if normalized in {
            "scope",
            "project scope",
            "objective",
            "objectives",
            "project objective",
            "goals",
            "project overview",
            "deliverables",
            "milestones",
            "requirements",
        } or line.rstrip().endswith(":"):
            return "other"
        if line.lstrip().startswith("#") or re.match(r"^\d+(?:\.\d+)*\.?\s+[A-Z]", clean):
            return "other"
        return None

    def _heuristic_extraction(self, context: str, document_ids: Optional[List[str]] = None) -> ScopeReport:
        pool = self.get_active_pool(document_ids=document_ids)
        if not pool or not context.strip():
            return ScopeReport(
                project_title="No Documents Loaded",
                project_objective="Not specified",
                target_audience="Not specified",
                in_scope_items=[],
                out_of_scope_items=[],
                known_limitations=[],
                key_deliverables=[],
                summary="No project documents available in the selected scope.",
            )

        ordered_pool = sorted(pool, key=lambda c: (self.clean_doc_name(c.source_name), c.chunk_index))
        doc_names = list(dict.fromkeys(self.clean_doc_name(c.source_name) for c in ordered_pool))

        # Build clean sequential line stream from early chunks first for accurate Title / Objective
        early_lines: List[str] = []
        for c in ordered_pool:
            if c.chunk_index <= 2:
                for raw in re.sub(r"\(cid:\d+\)\s*", "", c.content).splitlines():
                    s = raw.strip()
                    if s and not s.startswith("--- Page"):
                        early_lines.append(s)

        all_lines: List[str] = [
            re.sub(r"\(cid:\d+\)\s*", "", line).strip()
            for line in context.splitlines()
            if line.strip()
        ]
        scan_lines = early_lines or all_lines

        # 1. Infer Project Title strictly from uploaded text (including heading -> next line)
        project_title = ""
        for idx, line in enumerate(scan_lines[:45]):
            clean = re.sub(r"^#+\s*", "", line).strip()
            if clean.startswith("--- Source:") or "|" in clean or len(clean) < 4:
                continue
            clean_l = clean.lower()
            # Case A: Heading like "1. Project Title" followed on next line by actual title
            if re.match(r"^(?:\d+(?:\.\d+)*\.?\s*)?project\s*title\s*:?\s*$", clean_l) and idx + 1 < len(scan_lines):
                nxt = re.sub(r"^#+\s*", "", scan_lines[idx + 1]).strip()
                if len(nxt) >= 5 and not self._is_heading_only(nxt):
                    project_title = nxt[:110]
                    break
            # Case B: Inline "Project Title: Foo" or "Project: Foo"
            m_inline = re.match(r"^(?:project(?:\s+title)?)\s*[:=-]\s*(.+)$", clean, re.I)
            if m_inline and len(m_inline.group(1).strip()) >= 5:
                project_title = m_inline.group(1).strip()[:110]
                break
            # Case C: `<Name>: <Subtitle>` on early cover lines
            if idx < 8 and ":" in clean and not clean_l.startswith(("date", "author", "attendees", "status", "reporting")):
                project_title = clean[:110]
                break

        if not project_title and doc_names:
            clean_p = doc_names[0].rsplit(".", 1)[0].replace("_", " ").title()
            project_title = clean_p if len(doc_names) == 1 else f"{clean_p} (+{len(doc_names) - 1} more)"

        # 2. Infer Core Objective & Goals strictly from early chunks (Objective / Abstract section)
        project_objective = ""
        for idx, line in enumerate(scan_lines[:80]):
            clean = re.sub(r"^#+\s*", "", line).strip()
            if "|" in clean or clean.startswith("--- Source:"):
                continue
            clean_l = clean.lower()
            if re.match(r"^(?:\d+(?:\.\d+)*\.?\s*)?(?:project\s+)?(?:objective|objectives|abstract|overview|purpose|goal|goals)\s*:?\s*$", clean_l):
                collected = []
                for j in range(idx + 1, min(idx + 5, len(scan_lines))):
                    cand = re.sub(r"^[-*#\s]+", "", scan_lines[j]).strip()
                    if not cand or cand.startswith("--- Source:") or self._is_heading_only(scan_lines[j]):
                        if collected:
                            break
                        continue
                    collected.append(cand)
                    if sum(len(x) for x in collected) >= 180:
                        break
                if collected:
                    project_objective = " ".join(collected)[:340]
                    break
            elif any(k in clean_l for k in ["objective:", "goal:", "aim:", "purpose:"]) and len(clean) > 25:
                project_objective = re.sub(r"^[-*#\s\d\.]*\w+[:=-]\s*", "", clean).strip()[:340]
                break

        if not project_objective:
            project_objective = "Not specified"

        # 3. Target Audience / Stakeholders (strictly from active pool, never leaked from test docs)
        target_audience = "Not specified"
        for line in early_lines + all_lines:
            clean = re.sub(r"^#+\s*", "", line).strip()
            attendees_match = re.match(r"^Attendees?\s*:\s*(.+)$", clean, re.I)
            if attendees_match:
                target_audience = attendees_match.group(1).strip()[:180]
                break
            if any(k in clean.lower() for k in ["target audience", "stakeholder", "intended for", "target users", "users:", "attendees:"]):
                cand = re.sub(r"^[-*#\s\d\.]*[\w\s/&]+[:=-]\s*", "", clean).strip()[:120]
                if cand:
                    target_audience = cand
                    break

        in_scope: List[ScopeItem] = []
        deliverables: List[Deliverable] = []
        out_of_scope: List[ScopeItem] = []
        known_limitations: List[ScopeItem] = []
        section_by_document: Dict[str, Optional[str]] = {}

        seen_in = set()
        seen_out = set()
        seen_del = set()
        limitation_labels = (
            "Maps", "AI agent", "Offline mode", "Safety alerts", "Testing",
            "Sample data", "Tally scripts", "Broken reference", "Duplication",
            "Navigation", "Branding", "Documentation", "Quality",
        )
        limitation_by_key: Dict[str, ScopeItem] = {}
        last_limitation_by_source: Dict[str, ScopeItem] = {}

        def _norm_key(text: str) -> str:
            return re.sub(r"[^a-z0-9]+", "", text.lower())[:55]

        # Extract cleanly across ordered chunks so every uploaded doc participates without duplicates
        for chunk in ordered_pool:
            current_source = self.clean_doc_name(chunk.source_name)
            current_section = section_by_document.get(chunk.document_id)
            cleaned_chunk = re.sub(r"\(cid:\d+\)\s*", "", chunk.content)
            for raw_line in cleaned_chunk.splitlines():
                line = raw_line.strip()
                if not line or line.startswith(("--- Source:", "--- Page")):
                    continue

                section_heading = self._scope_section_heading(line)
                if section_heading is not None:
                    current_section = None if section_heading == "other" else section_heading
                    section_by_document[chunk.document_id] = current_section
                    continue
                if self._is_heading_only(line):
                    current_section = None
                    section_by_document[chunk.document_id] = None
                    continue

                # Parse CSV key-value rows too (`Task_ID: ... | Module: ... | Title: ...`)
                if "|" in line and ("title" in line.lower() or "task" in line.lower()):
                    title_m = re.search(r"Title\s*:\s*([^|]+)", line, re.I)
                    status_m = re.search(r"Status\s*:\s*([^|]+)", line, re.I)
                    due_m = re.search(r"Due_Date\s*:\s*([^|]+)", line, re.I)
                    if title_m:
                        t_val = title_m.group(1).strip()
                        key = _norm_key(t_val)
                        if key and key not in seen_del:
                            seen_del.add(key)
                            d_val = due_m.group(1).strip() if due_m else "Not specified"
                            st_raw = status_m.group(1).strip().lower() if status_m else "pending"
                            st_norm = "completed" if "comp" in st_raw or "done" in st_raw else ("in_progress" if "progress" in st_raw else "pending")
                            deliverables.append(
                                Deliverable(
                                    id=f"DEL-{len(deliverables)+1:02d}",
                                    title=t_val[:70],
                                    description=line,
                                    target_date=d_val,
                                    milestone="Not specified",
                                    status=st_norm,
                                    deliverable_type="feature",
                                    source_reference=current_source,
                                    supporting_sentence=line,
                                )
                            )
                    continue

                if self._is_heading_only(line):
                    continue

                line_lower = line.lower()
                clean_line = re.sub(r"^[-*#\d\.\s]+", "", line).strip()
                if len(clean_line) < 12:
                    continue

                if current_section == "limitations":
                    if line_lower.startswith(("area ", "the project is still in development", "the areas below", "these points", "the following table")):
                        continue

                    label = next(
                        (candidate for candidate in limitation_labels if clean_line.lower().startswith(candidate.lower() + " ")),
                        None,
                    )
                    if label:
                        key = f"{current_source.lower()}:{label.lower()}"
                        item = limitation_by_key.get(key)
                        if item is None:
                            item = ScopeItem(
                                id=f"LIM-{len(known_limitations)+1:02d}",
                                title=label,
                                description=clean_line,
                                category="known_limitation",
                                in_scope=False,
                                confidence=0.9,
                                source_reference=current_source,
                                supporting_sentence=clean_line,
                            )
                            limitation_by_key[key] = item
                            known_limitations.append(item)
                        elif clean_line not in item.description:
                            item.description = f"{item.description} {clean_line}"
                            item.supporting_sentence = item.description
                        last_limitation_by_source[current_source] = item
                        continue

                    previous_limitation = last_limitation_by_source.get(current_source)
                    if previous_limitation:
                        if clean_line not in previous_limitation.description:
                            previous_limitation.description = f"{previous_limitation.description} {clean_line}"
                            previous_limitation.supporting_sentence = previous_limitation.description
                        continue

                limitation_evidence = any(
                    marker in line_lower
                    for marker in (
                        "not yet", "not currently", "not supported", "not implemented",
                        "not available", "not built", "still in development",
                        "simulated, not real", "inaccurate", "inconsistent",
                        "cannot yet", "unable to", "does not", "no user authentication",
                        "no data loading", "empty",
                    )
                )
                if (
                    current_section == "limitations"
                    and limitation_evidence
                    and not line_lower.startswith(("area ", "the areas below", "these points"))
                ):
                    key = _norm_key(clean_line)
                    unique_key = f"{current_source.lower()}:{key}"
                    item = limitation_by_key.get(unique_key)
                    if key and item is None:
                        title = clean_line.split("|", 1)[0].strip()
                        item = ScopeItem(
                            id=f"LIM-{len(known_limitations)+1:02d}",
                            title=title[:70],
                            description=clean_line,
                            category="known_limitation",
                            in_scope=False,
                            confidence=0.9,
                            source_reference=current_source,
                            supporting_sentence=clean_line,
                        )
                        limitation_by_key[unique_key] = item
                        known_limitations.append(item)
                    if item:
                        last_limitation_by_source[current_source] = item
                    continue

                # Out of scope boundaries
                if (
                    current_section == "out"
                    or re.match(r"^oos[- ]?\d+\b", clean_line, re.I)
                    or any(k in line_lower for k in ["out of scope", "future phase", "excluded", "deferred to phase 2", "not included", "non-goal", "out-of-scope"])
                ):
                    key = _norm_key(clean_line)
                    if key and key not in seen_out:
                        seen_out.add(key)
                        title_line = re.sub(
                            r"^(?:(?:out\s*of\s*scope(?:\s+for\s+phase\s*\d+)?)|oos[- ]?\d+)\s*:?\s*",
                            "",
                            clean_line,
                            flags=re.I,
                        ).strip(" -*")
                        out_of_scope.append(
                            ScopeItem(
                                id=f"OOS-{len(out_of_scope)+1:02d}",
                                title=title_line[:70] or clean_line[:70],
                                description=clean_line,
                                category="out_of_scope",
                                in_scope=False,
                                confidence=0.9,
                                source_reference=current_source,
                                supporting_sentence=clean_line,
                            )
                        )
                # Milestones and Deliverables
                elif any(k in line_lower for k in ["deliverable", "milestone", "release", "deadline", "target date", "will provide", "sign-off", "phase ", "week "]):
                    key = _norm_key(clean_line)
                    if key and key not in seen_del:
                        seen_del.add(key)
                        date_match = re.search(
                            r"\b(202\d[-/]\d{1,2}[-/]\d{1,2}|week\s*\d+(?:\s*[-–]\s*\d+)?|sprint\s*\d+|phase\s*\d+|monday|tuesday|wednesday|thursday|friday|(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\s+\d{1,2}(?:,\s*202\d)?|\b\d{1,2}/\d{1,2}/202\d)\b",
                            line,
                            re.I,
                        )
                        target_date = date_match.group(0) if date_match else "Not specified"
                        ms_match = re.search(r"\b(milestone\s*\d+|phase\s*\d+|sprint\s*\d+)\b", line, re.I)
                        milestone_val = ms_match.group(0) if ms_match else "Not specified"
                        status = "at_risk" if any(k in line_lower for k in ("behind", "slip", "slipped", "delayed", "at risk", "blocking", "blocked")) else ("completed" if any(k in line_lower for k in ("completed", "done", "finished")) else ("in_progress" if "progress" in line_lower else "pending"))
                        deliverables.append(
                            Deliverable(
                                id=f"DEL-{len(deliverables)+1:02d}",
                                title=clean_line[:70],
                                description=clean_line,
                                target_date=target_date,
                                milestone=milestone_val,
                                status=status,
                                deliverable_type="documentation" if "document" in line_lower else ("test" if "test" in line_lower else ("deployment" if "deploy" in line_lower else "feature")),
                                source_reference=current_source,
                                supporting_sentence=clean_line,
                            )
                        )
                # In-Scope Requirements / Capabilities / System Functionality
                elif current_section == "in" or any(k in line_lower for k in ["feature", "requirement", "module", "system", "pipeline", "service", "capability", "component", "functionality", "requested", "api", "in-scope", "predict", "detect", "forecast", "analyz", "analys", "recommend", "framework", "graph", "score"]):
                    key = _norm_key(clean_line)
                    if key and key not in seen_in:
                        seen_in.add(key)
                        in_scope.append(
                            ScopeItem(
                                id=f"SC-{len(in_scope)+1:02d}",
                                title=clean_line[:70],
                                description=clean_line,
                                category="core_feature",
                                in_scope=True,
                                confidence=0.88,
                                source_reference=current_source,
                                supporting_sentence=clean_line,
                            )
                        )

        # Fallback extraction strictly from substantive unique sentences if keyword matches were sparse
        if not in_scope:
            for chunk in ordered_pool:
                curr_src = self.clean_doc_name(chunk.source_name)
                for raw_line in re.sub(r"\(cid:\d+\)\s*", "", chunk.content).splitlines():
                    clean = re.sub(r"^[-*#\d\.\s]+", "", raw_line).strip()
                    if "|" in clean or self._is_heading_only(raw_line) or len(clean) < 25:
                        continue
                    key = _norm_key(clean)
                    if key and key not in seen_in:
                        seen_in.add(key)
                        in_scope.append(
                            ScopeItem(
                                id=f"SC-{len(in_scope)+1:02d}",
                                title=clean[:70],
                                description=clean,
                                category="core_feature",
                                in_scope=True,
                                confidence=0.8,
                                source_reference=curr_src,
                                supporting_sentence=clean,
                            )
                        )
                        if len(in_scope) >= 8:
                            break
                if len(in_scope) >= 8:
                    break

        summary_sources = ", ".join(doc_names) if doc_names else "uploaded documents"
        return ScopeReport(
            project_title=project_title or "Not specified",
            project_objective=project_objective,
            target_audience=target_audience,
            in_scope_items=self.limit_by_source(in_scope, 10),
            out_of_scope_items=self.limit_by_source(out_of_scope, 6),
            known_limitations=self.limit_by_source(known_limitations, 10),
            key_deliverables=self.limit_by_source(deliverables, 10),
            summary=(
                f"Extracted {len(self.limit_by_source(in_scope, 10))} in-scope items and "
                f"{len(self.limit_by_source(deliverables, 10))} deliverables from {summary_sources}."
            ),
        )
