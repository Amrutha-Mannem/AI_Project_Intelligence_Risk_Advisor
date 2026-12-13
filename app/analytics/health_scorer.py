from datetime import datetime, date
import re
from typing import List, Dict, Any, Optional
from app.models.project import ScopeReport, RiskItem, DeliveryForecast, BlockerItem, ActionItem, DocumentationBundle
from app.models.health import ProjectHealthReport, HealthCategoryScore


class HealthScorer:
    """
    Project Health Scoring Algorithm.
    Evaluates current project condition (not just predictions) across 5 weighted
    dimensions: Scope Clarity, Timeline Risk, Risk Exposure, Documentation, and
    Blocker Volume, mapping numerical 0-100 scores to qualitative status tiers
    (Healthy / Needs attention / Several issues).
    """

    @staticmethod
    def _extract_blocker_age_summary(
        open_blockers: List[BlockerItem],
        action_items: List[ActionItem],
        document_texts: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """Derives blocker count and grounded age info from dates present in documents."""
        if not open_blockers:
            return {"count": 0, "age_summary": "0 open blockers", "oldest_days": 0}

        parsed_dates: List[date] = []
        texts_to_scan: List[str] = list(document_texts or [])
        for b in open_blockers:
            texts_to_scan.append(f"{b.title} {b.description}")
        for a in action_items:
            if a.due_date:
                texts_to_scan.append(a.due_date)

        for txt in texts_to_scan:
            for m in re.findall(r"\b(20\d{2}-\d{2}-\d{2})\b", txt):
                try:
                    parsed_dates.append(datetime.strptime(m, "%Y-%m-%d").date())
                except ValueError:
                    pass

        if parsed_dates:
            earliest = min(parsed_dates)
            latest = max(parsed_dates)
            span_days = max(0, (date.today() - earliest).days)
            doc_span = max(0, (latest - earliest).days)
            if span_days > 0:
                age_str = f"Earliest artifact date {earliest.isoformat()} ({span_days} days old; {doc_span}-day span in docs)"
            else:
                age_str = f"Artifact date {earliest.isoformat()} ({doc_span}-day span in docs)"
            return {"count": len(open_blockers), "age_summary": age_str, "oldest_days": span_days}

        return {
            "count": len(open_blockers),
            "age_summary": "Blocker age not dated in uploaded artifacts",
            "oldest_days": None,
        }

    @staticmethod
    def _detect_dependency_cascades(
        forecast: DeliveryForecast,
        blockers: List[BlockerItem],
        risks: List[RiskItem],
    ) -> List[str]:
        """Finds dependency cascades explicitly mentioned across blockers, risks, and critical path."""
        cascades: List[str] = []
        cascade_terms = ("blocking", "waiting", "slip", "delay", "compress", "depend", "cascade", "downstream", "qa", "release", "milestone")
        for b in blockers:
            combined = f"{b.title} {b.description} {b.impacted_deliverable or ''}".lower()
            if any(t in combined for t in cascade_terms):
                impact = f" -> impacts {b.impacted_deliverable}" if b.impacted_deliverable else ""
                cascades.append(f"{b.title}{impact}")
        for r in risks:
            if r.category in ("dependency", "schedule") or any(t in r.description.lower() for t in cascade_terms):
                cascades.append(r.risk_title)
        for cp in forecast.critical_path_factors:
            if cp and cp not in cascades:
                cascades.append(cp)
        # Deduplicate preserving order
        return list(dict.fromkeys(cascades))[:4]

    def compute_health(
        self,
        scope_report: ScopeReport,
        risks: List[RiskItem],
        forecast: DeliveryForecast,
        blockers: List[BlockerItem],
        action_items: List[ActionItem],
        doc_bundle: DocumentationBundle,
        total_documents: int,
        document_texts: Optional[List[str]] = None,
    ) -> ProjectHealthReport:

        # 1. Planning & Scope Clarity (Weight 20%)
        planning_base = 70.0
        if len(scope_report.in_scope_items) >= 4:
            planning_base += 15.0
        if len(scope_report.key_deliverables) >= 3:
            planning_base += 10.0
        if len(scope_report.out_of_scope_items) >= 1:
            planning_base += 5.0
        planning_score = min(100.0, max(20.0, planning_base))
        scope_qual = "Clear" if planning_score >= 80 else "Needs attention"
        scope_expl = (
            f"Scope Clarity is {scope_qual}: {len(scope_report.in_scope_items)} in-scope items, "
            f"{len(scope_report.key_deliverables)} deliverables, and {len(scope_report.out_of_scope_items)} out-of-scope boundaries defined."
        )
        planning_cat = HealthCategoryScore(
            category_name="Planning & Scope Definition",
            score=round(planning_score, 1),
            weight=0.20,
            status="healthy" if planning_score >= 80 else ("warning" if planning_score >= 60 else "critical"),
            qualitative_status=scope_qual,
            explanation=scope_expl,
            findings=[
                f"Scope Clarity: {scope_qual}",
                f"{len(scope_report.in_scope_items)} in-scope functional items identified",
                f"{len(scope_report.key_deliverables)} milestones/deliverables tracked",
                f"{len(scope_report.out_of_scope_items)} out-of-scope boundaries delineated",
            ],
            improvement_advice="Formalize acceptance criteria on all secondary deliverables to prevent mid-cycle scope drift.",
        )

        # 2. Timeline Risk & Schedule Variance (Weight 25%)
        timeline_base = 95.0
        timeline_base -= min(50.0, forecast.predicted_delay_days * 3.5)
        if forecast.forecast_status == "Critical Delay":
            timeline_base -= 25.0
        elif forecast.forecast_status == "At Risk":
            timeline_base -= 12.0
        timeline_score = min(100.0, max(15.0, timeline_base))
        cascades = self._detect_dependency_cascades(forecast, blockers, risks)
        if forecast.forecast_status == "Critical Delay" or forecast.predicted_delay_days >= 7 or timeline_score < 60:
            timeline_qual = "Delayed"
        elif forecast.forecast_status == "At Risk" or forecast.predicted_delay_days > 0 or timeline_score < 80 or cascades:
            timeline_qual = "Watch"
        else:
            timeline_qual = "On Track"

        cascade_note = (
            f" Dependency cascades observed: {'; '.join(cascades[:2])}."
            if cascades
            else " No critical dependency cascades detected."
        )
        timeline_expl = (
            f"Timeline Risk is {timeline_qual} (forecast: {forecast.forecast_status}, "
            f"variance: {forecast.predicted_delay_days} days).{cascade_note}"
        )
        timeline_findings = [
            f"Timeline Risk: {timeline_qual} ({forecast.forecast_status})",
            f"Estimated schedule delay buffer: {forecast.predicted_delay_days} days",
            f"{len(forecast.critical_path_factors)} critical path bottlenecks identified",
        ]
        if cascades:
            timeline_findings.append(f"Dependency cascade: {cascades[0]}")

        timeline_cat = HealthCategoryScore(
            category_name="Timeline & Schedule Adherence",
            score=round(timeline_score, 1),
            weight=0.25,
            status="healthy" if timeline_score >= 80 else ("warning" if timeline_score >= 60 else "critical"),
            qualitative_status=timeline_qual,
            explanation=timeline_expl,
            findings=timeline_findings,
            improvement_advice="Rebalance sprint capacity to unblock critical path activities and avoid downstream QA compression.",
        )

        # 3. Risk Exposure & Mitigation (Weight 25%)
        high_risks = [r for r in risks if r.severity_score >= 15]
        med_risks = [r for r in risks if 8 <= r.severity_score < 15]
        risk_base = 90.0 - (len(high_risks) * 12.0) - (len(med_risks) * 5.0)
        risk_score = min(100.0, max(15.0, risk_base))
        risk_qual = "Healthy" if risk_score >= 80 else ("Needs attention" if risk_score >= 60 else "Several issues")
        risk_expl = (
            f"Risk Exposure is {risk_qual}: {len(high_risks)} high-severity risks (>= 15) and "
            f"{len(med_risks)} medium-severity risks currently tracked."
        )
        risk_cat = HealthCategoryScore(
            category_name="Risk Exposure & Mitigation",
            score=round(risk_score, 1),
            weight=0.25,
            status="healthy" if risk_score >= 80 else ("warning" if risk_score >= 60 else "critical"),
            qualitative_status=risk_qual,
            explanation=risk_expl,
            findings=[
                f"{len(high_risks)} high-severity risks (score >= 15)",
                f"{len(med_risks)} medium-severity risks",
                f"{len([r for r in risks if r.mitigation_strategy])} risks have proactive mitigation plans",
            ],
            improvement_advice="Implement fallback mechanisms and contingency triggers for elevated dependency risks.",
        )

        # 4. Documentation & Story Coverage (Weight 15%)
        doc_base = 65.0
        if doc_bundle.user_stories:
            doc_base += min(25.0, len(doc_bundle.user_stories) * 5.0)
        doc_base -= min(20.0, len(doc_bundle.missing_documentation_gaps) * 4.0)
        doc_score = min(100.0, max(20.0, doc_base))
        doc_qual = "Healthy" if doc_score >= 80 else ("Needs attention" if doc_score >= 60 else "Several issues")
        doc_expl = (
            f"Documentation is {doc_qual}: {len(doc_bundle.user_stories)} user stories generated, "
            f"{len(doc_bundle.missing_documentation_gaps)} documentation gaps flagged."
        )
        doc_cat = HealthCategoryScore(
            category_name="Documentation Completeness",
            score=round(doc_score, 1),
            weight=0.15,
            status="healthy" if doc_score >= 80 else ("warning" if doc_score >= 60 else "critical"),
            qualitative_status=doc_qual,
            explanation=doc_expl,
            findings=[
                f"{len(doc_bundle.user_stories)} structured user stories generated",
                f"{len(doc_bundle.missing_documentation_gaps)} critical documentation gaps identified",
            ],
            improvement_advice="Draft test automation specifications and operational runbooks.",
        )

        # 5. Blocker Volume & Impediments (Weight 15%) — Count AND Age
        open_blockers = [b for b in blockers if b.status != "resolved"]
        crit_blockers = [b for b in open_blockers if b.severity == "critical"]
        high_blockers = [b for b in open_blockers if b.severity == "high"]
        other_open = [b for b in open_blockers if b.severity not in ("critical", "high")]
        blocker_base = 95.0 - (len(crit_blockers) * 20.0) - (len(high_blockers) * 10.0) - (len(other_open) * 5.0)
        blocker_score = min(100.0, max(10.0, blocker_base))
        age_info = self._extract_blocker_age_summary(open_blockers, action_items, document_texts)
        blocker_qual = (
            "Healthy"
            if len(open_blockers) == 0
            else ("Needs attention" if blocker_score >= 60 else "Several issues")
        )
        blocker_expl = (
            f"Blocker Volume is {blocker_qual}: {len(open_blockers)} open blockers "
            f"({len(crit_blockers)} critical, {len(high_blockers)} high). {age_info['age_summary']}."
        )
        blocker_cat = HealthCategoryScore(
            category_name="Blocker & Impediment Resolution",
            score=round(blocker_score, 1),
            weight=0.15,
            status="healthy" if blocker_score >= 80 else ("warning" if blocker_score >= 60 else "critical"),
            qualitative_status=blocker_qual,
            explanation=blocker_expl,
            findings=[
                f"Open Blocker Count: {len(open_blockers)} ({len(crit_blockers)} critical, {len(high_blockers)} high)",
                f"Blocker Age: {age_info['age_summary']}",
                f"{len(action_items)} actionable follow-up items mapped",
            ],
            improvement_advice="Assign dedicated owners to all open critical blockers immediately.",
        )

        # Weighted Composite Score
        categories = [planning_cat, timeline_cat, risk_cat, doc_cat, blocker_cat]
        overall_score = sum(cat.score * cat.weight for cat in categories)
        overall_score = round(max(0.0, min(100.0, overall_score)), 1)

        # Health Grade (existing) + Qualitative Overall Tier (Milestone 3)
        if overall_score >= 85.0:
            health_grade = "A (Excellent)"
        elif overall_score >= 70.0:
            health_grade = "B (Good)"
        elif overall_score >= 50.0:
            health_grade = "C (At Risk)"
        else:
            health_grade = "D (Critical)"

        if overall_score >= 80.0 and not crit_blockers and timeline_qual == "On Track":
            overall_tier = "Healthy"
        elif overall_score >= 55.0 and len(crit_blockers) <= 1:
            overall_tier = "Needs attention"
        else:
            overall_tier = "Several issues"

        dimension_breakdown = [
            {
                "dimension": "Scope Clarity",
                "category_name": planning_cat.category_name,
                "score": planning_cat.score,
                "status": planning_cat.status,
                "qualitative_status": scope_qual,
                "explanation": scope_expl,
                "findings": planning_cat.findings,
            },
            {
                "dimension": "Timeline Risk",
                "category_name": timeline_cat.category_name,
                "score": timeline_cat.score,
                "status": timeline_cat.status,
                "qualitative_status": timeline_qual,
                "explanation": timeline_expl,
                "dependency_cascades": cascades,
                "findings": timeline_cat.findings,
            },
            {
                "dimension": "Blocker Volume",
                "category_name": blocker_cat.category_name,
                "score": blocker_cat.score,
                "status": blocker_cat.status,
                "qualitative_status": blocker_qual,
                "explanation": blocker_expl,
                "open_count": len(open_blockers),
                "critical_count": len(crit_blockers),
                "high_count": len(high_blockers),
                "age_summary": age_info["age_summary"],
                "findings": blocker_cat.findings,
            },
            {
                "dimension": "Risk Exposure",
                "category_name": risk_cat.category_name,
                "score": risk_cat.score,
                "status": risk_cat.status,
                "qualitative_status": risk_qual,
                "explanation": risk_expl,
                "findings": risk_cat.findings,
            },
            {
                "dimension": "Documentation",
                "category_name": doc_cat.category_name,
                "score": doc_cat.score,
                "status": doc_cat.status,
                "qualitative_status": doc_qual,
                "explanation": doc_expl,
                "findings": doc_cat.findings,
            },
        ]

        # Executive Summary
        executive_summary = (
            f"Active Initiative: {scope_report.project_title}. "
            f"Current project condition: {overall_tier} ({overall_score}/100, {health_grade}). "
            f"Scope Clarity is {scope_qual}; Timeline Risk is {timeline_qual} "
            f"(variance: {forecast.predicted_delay_days} days); "
            f"Blocker Volume stands at {len(open_blockers)} open blockers ({len(crit_blockers)} critical) "
            f"alongside {len(high_risks)} high-severity risks."
        )

        # Positives
        top_positives = []
        if planning_score >= 75:
            top_positives.append("Well-articulated scope definition and milestone roadmap.")
        if len(action_items) >= 3:
            top_positives.append(f"Strong action item accountability with {len(action_items)} tracked tasks.")
        if len(doc_bundle.user_stories) >= 3:
            top_positives.append(f"Agile user story coverage established with {len(doc_bundle.user_stories)} structured stories.")
        if not top_positives:
            top_positives.append("Baseline project artifacts ingested into unified RAG knowledge base.")

        # Vulnerabilities
        top_vulnerabilities = []
        if forecast.predicted_delay_days > 0:
            top_vulnerabilities.append(f"Schedule pressure resulting in estimated {forecast.predicted_delay_days}-day delivery delay.")
        if cascades:
            top_vulnerabilities.append(f"Dependency cascade: {cascades[0]}")
        if high_risks:
            top_vulnerabilities.append(f"{len(high_risks)} elevated risks threatening milestone delivery.")
        if crit_blockers:
            top_vulnerabilities.append(f"{len(crit_blockers)} critical blockers halting progress ({age_info['age_summary']}).")
        if not top_vulnerabilities:
            top_vulnerabilities.append("Monitor third-party dependencies as project corpus expands.")

        # Immediate Actions
        immediate_actions = [
            f"Resolve blocker: {crit_blockers[0].title}" if crit_blockers else "Review sprint backlog priorities.",
            f"Execute mitigation for risk: {high_risks[0].risk_title}" if high_risks else "Maintain weekly risk register reviews.",
            "Complete missing technical documentation items (Test Plan & Runbooks).",
        ]

        radar_metrics = {
            "Planning": planning_score,
            "Timeline": timeline_score,
            "Risk": risk_score,
            "Docs": doc_score,
            "Blockers": blocker_score,
        }

        return ProjectHealthReport(
            overall_score=overall_score,
            health_grade=health_grade,
            overall_tier=overall_tier,
            radar_metrics=radar_metrics,
            categories=categories,
            dimension_breakdown=dimension_breakdown,
            executive_summary=executive_summary,
            top_positives=top_positives,
            top_vulnerabilities=top_vulnerabilities,
            recommended_immediate_actions=immediate_actions,
        )
