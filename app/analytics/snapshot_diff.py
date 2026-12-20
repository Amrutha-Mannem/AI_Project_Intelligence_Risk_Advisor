from datetime import datetime
from typing import Dict, Any, List, Optional


class SnapshotDiffEngine:
    """
    Stores versioned project snapshots on each analysis/upload and computes
    structured diffs between consecutive snapshots for the Insights Dashboard.
    """

    def __init__(self):
        self.snapshots: List[Dict[str, Any]] = []
        self.latest_diff: Optional[Dict[str, Any]] = None
        self.pending_added_files: List[str] = []
        self.pending_replaced_files: List[str] = []

    def record_upload_events(self, added_files: List[str], replaced_files: List[str]) -> None:
        """Record filenames added or replaced since the last analysis snapshot."""
        for f in added_files:
            if f not in self.pending_added_files:
                self.pending_added_files.append(f)
        for f in replaced_files:
            if f not in self.pending_replaced_files:
                self.pending_replaced_files.append(f)

    def clear(self) -> None:
        """Reset all snapshots and pending upload events (e.g. on Start a new project)."""
        self.snapshots.clear()
        self.latest_diff = None
        self.pending_added_files.clear()
        self.pending_replaced_files.clear()

    def create_snapshot(
        self,
        analysis_result: Dict[str, Any],
        total_documents: int,
        total_chunks: int,
        analysis_date: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        """
        Persist a new versioned snapshot from an analysis_result and compute
        the structured diff against the previous snapshot (if one exists).
        """
        now_str = datetime.now().strftime("%d %b %Y, %I:%M %p")
        health = analysis_result.get("health_report", {})
        forecast = analysis_result.get("delivery_forecast", {})
        action_items = analysis_result.get("action_items", [])
        blockers = analysis_result.get("blockers", [])
        risks = analysis_result.get("risks", [])
        decisions = analysis_result.get("decisions", [])

        tasks_done = sum(1 for a in action_items if str(a.get("status", "")).lower() == "done")
        tasks_total = len(action_items)

        snapshot = {
            "version": len(self.snapshots) + 1,
            "timestamp": now_str,
            "iso_timestamp": datetime.now().isoformat(),
            "total_documents": total_documents,
            "total_chunks": total_chunks,
            "health_score": round(float(health.get("overall_score", 0)), 1),
            "health_grade": health.get("health_grade", ""),
            "health_status": self._health_status_label(float(health.get("overall_score", 0))),
            "forecast_status": forecast.get("forecast_status", "Unknown"),
            "predicted_delay_days": int(forecast.get("predicted_delay_days", 0)),
            "analysis_date": analysis_date or datetime.now().strftime("%Y-%m-%d"),
            "tasks_done": tasks_done,
            "tasks_total": tasks_total,
            "action_items": action_items,
            "blockers": blockers,
            "risks": risks,
            "decisions": decisions,
            "added_files": list(self.pending_added_files),
            "replaced_files": list(self.pending_replaced_files),
        }

        prev = self.snapshots[-1] if self.snapshots else None
        self.snapshots.append(snapshot)

        if prev is not None:
            self.latest_diff = self._compute_diff(prev, snapshot)
        else:
            self.latest_diff = None

        # Reset pending file lists after snapshot is recorded
        self.pending_added_files.clear()
        self.pending_replaced_files.clear()

        return self.latest_diff

    @staticmethod
    def _health_status_label(score: float) -> str:
        if score >= 80:
            return "Healthy"
        if score >= 60:
            return "Needs attention"
        return "At Risk"

    def _compute_diff(self, prev: Dict[str, Any], curr: Dict[str, Any]) -> Dict[str, Any]:
        health_delta = round(curr["health_score"] - prev["health_score"], 1)

        # Blockers diff
        prev_blockers = {b.get("title", b.get("id", "")): b for b in prev.get("blockers", [])}
        curr_blockers = {b.get("title", b.get("id", "")): b for b in curr.get("blockers", [])}

        blockers_resolved = []
        for title, pb in prev_blockers.items():
            cb = curr_blockers.get(title)
            if pb.get("status", "open") != "resolved" and (cb is None or cb.get("status") == "resolved"):
                blockers_resolved.append({
                    "title": title,
                    "resolution": (cb or pb).get("suggested_resolution", "Resolved"),
                })

        blockers_added = []
        for title, cb in curr_blockers.items():
            if title not in prev_blockers and cb.get("status", "open") != "resolved":
                blockers_added.append({"title": title, "severity": cb.get("severity", "medium")})

        # Decisions diff
        prev_decisions = {d.get("title", d.get("id", "")): d for d in prev.get("decisions", [])}
        curr_decisions = {d.get("title", d.get("id", "")): d for d in curr.get("decisions", [])}
        decisions_taken = []
        decisions_pending = []
        for title, cd in curr_decisions.items():
            pd = prev_decisions.get(title)
            if str(cd.get("status", "")).lower() == "decided":
                if pd is None or str(pd.get("status", "")).lower() != "decided":
                    decisions_taken.append({"title": title, "outcome": cd.get("outcome", "Decided")})
            elif title not in prev_decisions:
                decisions_pending.append({"title": title})

        # Actions diff
        prev_actions = {a.get("task_description", a.get("id", "")): a for a in prev.get("action_items", [])}
        curr_actions = {a.get("task_description", a.get("id", "")): a for a in curr.get("action_items", [])}

        actions_done = []
        actions_added = []
        actions_overdue = []
        for desc, ca in curr_actions.items():
            pa = prev_actions.get(desc)
            c_status = str(ca.get("status", "")).lower()
            p_status = str(pa.get("status", "")).lower() if pa else ""
            if c_status == "done" and p_status != "done":
                actions_done.append({"task_description": desc, "assignee": ca.get("assignee", "Team")})
            elif pa is None:
                actions_added.append({"task_description": desc, "assignee": ca.get("assignee", "Team")})
            if c_status == "overdue" and p_status != "overdue":
                actions_overdue.append({
                    "task_description": desc,
                    "assignee": ca.get("assignee", "Team"),
                    "due_date": ca.get("due_date", ""),
                })

        # Risks diff
        prev_risks = {r.get("risk_title", r.get("id", "")): r for r in prev.get("risks", [])}
        curr_risks = {r.get("risk_title", r.get("id", "")): r for r in curr.get("risks", [])}

        risks_added = []
        for title, cr in curr_risks.items():
            if title not in prev_risks and cr.get("status", "identified") != "resolved":
                risks_added.append({
                    "risk_title": title,
                    "probability": cr.get("probability", "Medium"),
                    "impact": cr.get("impact", "Medium"),
                })

        risks_cleared = []
        for title, pr in prev_risks.items():
            cr = curr_risks.get(title)
            if pr.get("status", "identified") != "resolved" and (cr is None or cr.get("status") == "resolved"):
                risks_cleared.append({"risk_title": title})

        return {
            "version": curr["version"],
            "timestamp": curr["timestamp"],
            "added_files": curr["added_files"],
            "replaced_files": curr["replaced_files"],
            "total_documents": curr["total_documents"],
            "total_chunks": curr["total_chunks"],
            "health_score_prev": prev["health_score"],
            "health_score_curr": curr["health_score"],
            "health_score_delta": health_delta,
            "health_status": curr["health_status"],
            "tasks_done_prev": prev["tasks_done"],
            "tasks_done_curr": curr["tasks_done"],
            "tasks_total": curr["tasks_total"],
            "delivery_forecast_prev": prev["forecast_status"],
            "delivery_forecast_curr": curr["forecast_status"],
            "analysis_date_prev": prev["analysis_date"],
            "analysis_date_curr": curr["analysis_date"],
            "blockers_resolved": blockers_resolved,
            "blockers_added": blockers_added,
            "decisions_taken": decisions_taken,
            "decisions_pending": decisions_pending,
            "actions_done": actions_done,
            "actions_added": actions_added,
            "actions_overdue": actions_overdue,
            "risks_added": risks_added,
            "risks_cleared": risks_cleared,
        }

    def format_diff_summary_text(self) -> str:
        """Format the latest diff as a downloadable plain-text/markdown summary."""
        if not self.latest_diff:
            return "No incremental diff available yet. Upload documents and run analysis at least twice."
        d = self.latest_diff
        sign = "+" if d["health_score_delta"] >= 0 else ""
        lines = [
            "# What Changed in the Latest Upload",
            f"Timestamp: {d['timestamp']}",
            f"Added files: {', '.join(d['added_files']) or 'None'}",
            f"Replaced files: {', '.join(d['replaced_files']) or 'None'}",
            f"Knowledge base: {d['total_documents']} documents, {d['total_chunks']} chunks",
            "",
            f"- Health score: {d['health_score_prev']} -> {d['health_score_curr']} ({sign}{d['health_score_delta']}, {d['health_status']})",
            f"- Tasks done: {d['tasks_done_prev']} of {d['tasks_total']} -> {d['tasks_done_curr']} of {d['tasks_total']}",
            f"- Delivery forecast: {d['delivery_forecast_prev']} -> {d['delivery_forecast_curr']}",
            f"- Analysis date: {d['analysis_date_prev']} -> {d['analysis_date_curr']}",
        ]
        for b in d["blockers_resolved"]:
            lines.append(f"- Blocker resolved: {b['title']} -> {b['resolution']}")
        for b in d["blockers_added"]:
            lines.append(f"- New blocker: {b['title']}")
        for dec in d["decisions_taken"]:
            lines.append(f"- Decision taken: {dec['title']} -> {dec['outcome']}")
        for dec in d["decisions_pending"]:
            lines.append(f"- Pending decision: {dec['title']}")
        for a in d["actions_done"]:
            lines.append(f"- Action done: {a['task_description']} ({a['assignee']})")
        for a in d["actions_added"]:
            lines.append(f"- New action: {a['task_description']} ({a['assignee']})")
        for a in d["actions_overdue"]:
            lines.append(f"- Action now overdue: {a['task_description']} ({a['assignee']}, due {a['due_date']})")
        for r in d["risks_added"]:
            lines.append(f"- New risk [{r['probability']}]: {r['risk_title']}")
        for r in d["risks_cleared"]:
            lines.append(f"- Risk cleared: {r['risk_title']}")
        return "\n".join(lines)
