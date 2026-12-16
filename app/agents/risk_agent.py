import re
from typing import List, Dict, Any, Tuple, Optional
from app.agents.base_agent import BaseAgent
from app.models.project import RiskItem, DeliveryForecast


def _severity_from_labels(probability: str, impact: str, default_score: int = 9) -> int:
    def _rank(val: str) -> Optional[int]:
        v = (val or "").lower()
        if not v or "not specified" in v:
            return None
        if "crit" in v or "very high" in v or v.strip() == "5":
            return 5
        if "high" in v or v.strip() == "4":
            return 4
        if "med" in v or v.strip() == "3":
            return 3
        if "low" in v or v.strip() in ("1", "2"):
            return 2
        return None

    p_r = _rank(probability)
    i_r = _rank(impact)
    if p_r is not None and i_r is not None:
        return max(1, min(25, p_r * i_r))
    if p_r is not None:
        return max(1, min(25, p_r * 3))
    if i_r is not None:
        return max(1, min(25, 3 * i_r))
    return default_score


class RiskForecastAgent(BaseAgent):
    """
    Risk Detection and Delivery Forecasting Agent.
    Identifies technical, schedule, dependency, and resource vulnerabilities,
    computes quantitative risk severity matrix scores (1-25), and grounds every
    risk in the actual source file and supporting sentence.
    """

    def __init__(self, vector_store, retriever, llm):
        super().__init__(
            name="RiskForecastAgent",
            role="Risk Assessment & Schedule Forecasting Specialist",
            vector_store=vector_store,
            retriever=retriever,
            llm=llm,
        )

    @staticmethod
    def _extract_explicit_owner(text: str) -> str:
        owner_match = re.search(
            r"\b(?:Owner|Assignee|Assigned\s+to|Responsible|Accountable)\s*[:=-]\s*([A-Z][A-Za-z]*(?:\s+[A-Z][A-Za-z]*)?)",
            text,
            re.I,
        )
        if owner_match:
            owner = owner_match.group(1).strip()
            if owner.lower() not in {"not specified", "unassigned"}:
                return owner
        return "Not specified"

    def run(self, document_ids: Optional[List[str]] = None) -> Tuple[List[RiskItem], DeliveryForecast]:
        context = self.get_relevant_context(
            [
                "risks technical challenges schedule delay bottlenecks blockers critical path",
                "dependencies third-party api waiting external vendor resource constraints",
                "scope creep incomplete requirements missed deadlines bug backlog testing delays",
            ],
            top_k=6,
            document_ids=document_ids,
        )

        prompt = f"""
You are an expert Project Risk Manager and Delivery Forecasting Agent.
Analyze the following project document excerpts strictly without inventing facts:
1. Identify risks across Technical, Schedule, Resource, Scope Creep, Dependency, and External categories.
   For each risk provide:
   - id (e.g. RSK-01)
   - risk_title
   - description
   - cause (explicit cause from text, or "Not specified")
   - category (technical | schedule | resource | scope_creep | dependency | external)
   - probability (explicit High/Medium/Low if stated, otherwise "Not specified" or "Suggested: Medium")
   - impact (explicit High/Medium/Low if stated, otherwise "Suggested: Medium" or "Suggested: High")
   - severity_score (integer from 1 to 25)
   - early_warning_signs (list of strings from the documents)
   - mitigation_strategy (prefix with "Suggested: " if proposed by AI)
   - owner (explicit owner from text, or "Not specified")
   - status (identified | mitigating | resolved)
   - source_reference (exact filename from '--- Source: <filename> ---' containing the evidence)
   - supporting_sentence (verbatim sentence from that file)

2. Provide a Delivery Forecast:
   - forecast_status (On Track | At Risk | Critical Delay)
   - predicted_delay_days (integer estimate, 0 if on track)
   - confidence_level (float between 0.1 and 1.0)
   - critical_path_factors (list of strings from documents)
   - forecast_narrative (concise paragraph citing actual facts)
   - recommendations (list of actionable steps)

Document Context:
{context}

Respond in strictly valid JSON matching that schema.
"""
        json_data = self.llm.generate_json(
            prompt,
            system_instruction="You are a strict risk assessment agent. Ground all risks directly in the uploaded text excerpts.",
        )
        if json_data and "risks" in json_data and "delivery_forecast" in json_data:
            try:
                risks = []
                for idx, item in enumerate(json_data["risks"], 1):
                    support = item.get("supporting_sentence") or item.get("description") or item.get("risk_title", "")
                    item["source_reference"] = self.validate_source_reference(
                        item.get("source_reference"), support, document_ids=document_ids
                    )
                    item.setdefault("supporting_sentence", support)
                    item.setdefault("id", f"RSK-{idx:02d}")
                    item.setdefault("cause", "Not specified")
                    item.setdefault("owner", "Not specified")
                    item.setdefault("probability", "Not specified")
                    item.setdefault("impact", "Suggested: Medium")
                    if "severity_score" not in item or not item["severity_score"]:
                        item["severity_score"] = _severity_from_labels(item["probability"], item["impact"])
                    risks.append(RiskItem(**item))

                fc_raw = json_data["delivery_forecast"]
                fc_raw.setdefault("delay_estimate_label", "Estimated")
                fc_raw.setdefault("confidence_label", "Estimated")
                forecast = DeliveryForecast(**fc_raw)
                self.last_engine_used = self.llm.last_engine
                self.last_llm_error = self.llm.last_error
                return risks, forecast
            except Exception as e:
                parse_err = f"{self.llm.last_engine} schema error ({e}); fell back to Local Heuristic Engine."
                self.last_llm_error = f"{self.llm.last_error}; {parse_err}" if self.llm.last_error else parse_err
                print(f"[RiskAgent] JSON parse error: {e}. Falling back to dynamic heuristic engine.")
        else:
            self.last_llm_error = self.llm.last_error

        self.last_engine_used = "Local Heuristic Engine"
        return self._heuristic_analysis(context, document_ids=document_ids)

    def _heuristic_analysis(self, context: str, document_ids: Optional[List[str]] = None) -> Tuple[List[RiskItem], DeliveryForecast]:
        pool = self.get_active_pool(document_ids=document_ids)
        if not pool or not context.strip():
            return [], DeliveryForecast(
                forecast_status="On Track",
                predicted_delay_days=0,
                delay_estimate_label="Estimated",
                confidence_level=0.0,
                confidence_label="Estimated",
                critical_path_factors=[],
                forecast_narrative="No project documents available to analyze risks.",
                recommendations=[],
            )

        risks: List[RiskItem] = []
        critical_factors: List[str] = []
        delay_days = 0
        seen_signatures = set()

        # Walk chunk by chunk, sentence by sentence so every risk preserves its true source_reference
        for chunk in pool:
            clean_file = self.clean_doc_name(chunk.source_name)
            # Split into sentences or standalone lines
            raw_segments = re.split(r"(?<=[.!?])\s+|\n+", chunk.content)
            for idx, seg in enumerate(raw_segments):
                sent = re.sub(r"^[-*#\d\.\s]+", "", seg).strip()
                if len(sent) < 12 or sent.startswith("--- Source:"):
                    continue
                s_lower = sent.lower()

                # Check adjacent sentence for cascading context (e.g. "API is not available. Frontend team is waiting for it.")
                next_sent = raw_segments[idx + 1].strip() if idx + 1 < len(raw_segments) else ""
                combined_l = f"{s_lower} {next_sent.lower()}".strip()

                # 1. API / Dependency Availability & Waiting Cascade
                if (
                    any(k in s_lower for k in ["not available", "unavailable", "rate limit", "http 429", "throttling", "failing", "waiting on", "third-party", "external api", "timeout"])
                    or ("waiting for" in next_sent.lower() and ("api" in s_lower or "service" in s_lower or "endpoint" in s_lower))
                ):
                    support = sent if not ("waiting for" in next_sent.lower()) else f"{sent} {next_sent}".strip()
                    sig = re.sub(r"\W+", "", sent[:45].lower())
                    if sig in seen_signatures:
                        continue
                    seen_signatures.add(sig)

                    # Build descriptive title grounded in actual words
                    api_match = re.search(r"(?:the\s+)?([A-Za-z0-9_-]+\s+api|external\s+api|third-party\s+api|api\s+contract\s+specifications)", support, re.I)
                    dep_name = api_match.group(1).strip() if api_match else "API / dependency"
                    wait_match = re.search(r"([A-Za-z0-9_-]+(?:\s+team)?)\s+(?:is\s+)?waiting\s+(?:for|on)", support, re.I)
                    impacted = f"may affect {wait_match.group(1).strip()} integration" if wait_match else "delay may impact downstream integration"

                    sev_match = re.search(r"Severity\s*(\d{1,2})\s*/\s*25", support, re.I)
                    sev_score = int(sev_match.group(1)) if sev_match else 16
                    prob = "High" if sev_score >= 18 else "Not specified"
                    imp = "High" if "blocking" in combined_l or "waiting" in combined_l else "Suggested: High"

                    owner_m = re.search(r"\b([A-Z][a-z]+(?:\s+[Tt]eam)?)\s+(?:will|is|reported|to)\b", support)
                    owner = owner_m.group(1) if owner_m else self._extract_explicit_owner(support)

                    risks.append(
                        RiskItem(
                            id=f"RSK-{len(risks)+1:02d}",
                            risk_title=f"{dep_name.title()} delay {impacted}",
                            description=support,
                            cause=sent,
                            category="dependency",
                            probability=prob,
                            impact=imp,
                            severity_score=min(25, max(1, sev_score)),
                            early_warning_signs=[sent],
                            mitigation_strategy="Suggested: Track dependency delivery milestone and decouple downstream integration with interface contracts/mocks.",
                            owner=owner,
                            status="identified",
                            source_reference=clean_file,
                            supporting_sentence=support,
                            review_status="draft",
                        )
                    )
                    critical_factors.append(support[:90])
                    delay_days += 4
                    continue

                # 2. Explicit Schedule Slip / Delay / Overdue
                if any(k in s_lower for k in ["slip", "behind schedule", "delay", "overdue", "blocked", "risk"]):
                    sig = re.sub(r"\W+", "", sent[:45].lower())
                    if sig in seen_signatures:
                        continue
                    seen_signatures.add(sig)

                    # Extract numeric days if mentioned in sentence
                    days_m = re.search(r"(\d+)\s*(?:to\s*\d+\s*)?days?", sent, re.I)
                    if days_m:
                        delay_days = max(delay_days, int(days_m.group(1)))
                    else:
                        delay_days += 2

                    sev_m = re.search(r"Severity\s*(\d{1,2})\s*/\s*25", sent, re.I)
                    sev_score = int(sev_m.group(1)) if sev_m else 12
                    prob = "Not specified"
                    imp = "Suggested: High" if sev_score >= 15 else "Suggested: Medium"
                    owner = self._extract_explicit_owner(sent)

                    cat = "schedule"
                    if "test" in s_lower or "automation" in s_lower:
                        cat = "technical"
                    elif "drift" in s_lower or "unclear" in s_lower or "tbd" in s_lower:
                        cat = "scope_creep"
                    elif "single" in s_lower or "dependency" in s_lower or "bottleneck" in s_lower:
                        cat = "resource"

                    risks.append(
                        RiskItem(
                            id=f"RSK-{len(risks)+1:02d}",
                            risk_title=sent[:75],
                            description=sent,
                            cause=sent,
                            category=cat,
                            probability=prob,
                            impact=imp,
                            severity_score=min(25, max(1, sev_score)),
                            early_warning_signs=[sent],
                            mitigation_strategy="Suggested: Review mitigation and owner assignment during sprint checkpoint.",
                            owner=owner,
                            status="identified",
                            source_reference=clean_file,
                            supporting_sentence=sent,
                            review_status="draft",
                        )
                    )
                    critical_factors.append(sent[:90])
                    continue

                # 3. Resource / Key-person / Unassigned / Missing tests / Drift
                if any(k in s_lower for k in ["sole engineer", "key-person", "unassigned", "missing test", "no automated", "drift", "tbd", "incomplete", "bottleneck"]):
                    sig = re.sub(r"\W+", "", sent[:45].lower())
                    if sig in seen_signatures:
                        continue
                    seen_signatures.add(sig)

                    sev_m = re.search(r"Severity\s*(\d{1,2})\s*/\s*25", sent, re.I)
                    sev_score = int(sev_m.group(1)) if sev_m else 12
                    risks.append(
                        RiskItem(
                            id=f"RSK-{len(risks)+1:02d}",
                            risk_title=sent[:75],
                            description=sent,
                            cause=sent,
                            category="resource" if ("engineer" in s_lower or "unassigned" in s_lower) else "technical",
                            probability="Not specified",
                            impact="Suggested: Medium",
                            severity_score=min(25, max(1, sev_score)),
                            early_warning_signs=[sent],
                            mitigation_strategy="Suggested: Pair ownership / add automated verification and Definition of Ready checks.",
                            owner=self._extract_explicit_owner(sent),
                            status="identified",
                            source_reference=clean_file,
                            supporting_sentence=sent,
                            review_status="draft",
                        )
                    )
                    critical_factors.append(sent[:90])

        # Determine overall forecast strictly from detected risks/delays
        if delay_days >= 10 or len([r for r in risks if r.severity_score >= 15]) >= 2:
            status = "Critical Delay" if delay_days >= 10 else "At Risk"
            narrative = (
                f"Estimated schedule impact of {delay_days} days across {len(risks)} document-grounded risk(s)."
            )
        elif delay_days > 0 or len(risks) > 0:
            status = "At Risk"
            narrative = (
                f"Detected {len(risks)} risk(s) in uploaded artifacts (estimated {delay_days} days variance)."
            )
        else:
            status = "On Track"
            narrative = "No explicit schedule risks or delays detected in the uploaded documents."

        confidence_val = round(min(0.85, 0.45 + 0.08 * len(risks)), 2) if risks else 0.5
        forecast = DeliveryForecast(
            forecast_status=status,
            predicted_delay_days=delay_days,
            delay_estimate_label="Estimated",
            confidence_level=confidence_val,
            confidence_label="Estimated",
            critical_path_factors=critical_factors[:6] or ["No critical path bottlenecks identified in artifacts"],
            forecast_narrative=narrative,
            recommendations=[
                "Suggested: Review identified risks and assign explicit owners/mitigations where marked Not specified.",
            ]
            if risks
            else [],
        )

        return risks[:10], forecast
