from typing import List, Optional
from pydantic import BaseModel, Field, computed_field


def _risk_level_score(value: Optional[str]) -> Optional[int]:
    label = (value or "").strip().lower()
    if label.startswith("suggested:"):
        label = label.split(":", 1)[1].strip()
    return {"low": 1, "medium": 2, "high": 3}.get(label)


class ScopeItem(BaseModel):
    id: str
    title: str
    description: str
    category: str  # 'core_feature', 'infrastructure', 'integration', 'security', 'out_of_scope'
    in_scope: bool = True
    confidence: float = 0.9
    source_reference: Optional[str] = None
    supporting_sentence: Optional[str] = None


class Deliverable(BaseModel):
    id: str
    title: str
    description: str
    target_date: Optional[str] = "Not specified"
    milestone: Optional[str] = "Not specified"
    status: str = "pending"  # 'pending', 'in_progress', 'completed', 'at_risk'
    deliverable_type: str = "feature"  # 'documentation', 'code', 'deployment', 'test'
    source_reference: Optional[str] = None
    supporting_sentence: Optional[str] = None


class ScopeReport(BaseModel):
    project_title: str
    project_objective: str
    target_audience: str
    in_scope_items: List[ScopeItem]
    out_of_scope_items: List[ScopeItem]
    known_limitations: List[ScopeItem] = Field(default_factory=list)
    key_deliverables: List[Deliverable]
    summary: str


class RiskItem(BaseModel):
    id: str
    risk_title: str
    description: str
    cause: Optional[str] = "Not specified"
    category: str  # 'technical', 'schedule', 'resource', 'scope_creep', 'dependency', 'external'
    probability: str = "Not specified"  # 'High', 'Medium', 'Low', 'Not specified', or 'Suggested: ...'
    impact: str = "Not specified"  # 'High', 'Medium', 'Low', 'Not specified', or 'Suggested: ...'
    severity_score: int = Field(default=6, ge=1, le=25)  # 1 to 25 matrix score
    early_warning_signs: List[str] = Field(default_factory=list)
    mitigation_strategy: str = "Suggested: Monitor and review mitigation steps with stakeholders."
    contingency_plan: Optional[str] = None
    owner: Optional[str] = "Not specified"
    status: str = "identified"  # 'identified', 'mitigating', 'resolved'
    source_reference: Optional[str] = None
    supporting_sentence: Optional[str] = None
    review_status: str = "draft"  # 'draft', 'approved', 'rejected'

    @computed_field
    @property
    def likelihood_score(self) -> Optional[int]:
        return _risk_level_score(self.probability)

    @computed_field
    @property
    def impact_score(self) -> Optional[int]:
        return _risk_level_score(self.impact)

    @computed_field
    @property
    def risk_score(self) -> Optional[int]:
        likelihood = self.likelihood_score
        impact = self.impact_score
        return likelihood * impact if likelihood is not None and impact is not None else None

    @computed_field
    @property
    def risk_band(self) -> str:
        score = self.risk_score
        if score is None:
            return "Not specified"
        if score <= 2:
            return "Low"
        if score <= 4:
            return "Medium"
        if score <= 8:
            return "High"
        return "Critical"


class DeliveryForecast(BaseModel):
    forecast_status: str  # 'On Track', 'At Risk', 'Critical Delay'
    predicted_delay_days: int = 0
    delay_estimate_label: str = "Estimated"
    confidence_level: float = 0.5
    confidence_label: str = "Estimated"
    critical_path_factors: List[str] = Field(default_factory=list)
    forecast_narrative: str = ""
    recommendations: List[str] = Field(default_factory=list)


class BlockerItem(BaseModel):
    id: str
    title: str
    description: str
    severity: str  # 'critical', 'high', 'medium', 'low'
    assigned_owner: Optional[str] = "Not specified"
    impacted_deliverable: Optional[str] = "Not specified"
    suggested_resolution: str = "Suggested: Coordinate with dependency owner to unblock."
    status: str = "open"  # 'open', 'investigating', 'resolved'
    source_reference: Optional[str] = None
    supporting_sentence: Optional[str] = None
    review_status: str = "draft"  # 'draft', 'approved', 'rejected'


class ActionItem(BaseModel):
    id: str
    task_description: str
    assignee: str = "Not specified"
    priority: str = "Not specified"  # 'Urgent', 'High', 'Medium', 'Low', 'Not specified', or 'Suggested: ...'
    due_date: Optional[str] = "Not specified"
    related_risk_or_blocker: Optional[str] = None
    origin: str = "Not specified"
    status: str = "Pending"  # 'Pending', 'todo', 'in_progress', 'done'
    source_reference: Optional[str] = None
    supporting_sentence: Optional[str] = None
    review_status: str = "draft"  # 'draft', 'approved', 'rejected'


class UserStory(BaseModel):
    id: str
    title: str
    as_a: str
    i_want_to: str
    so_that: str
    acceptance_criteria: List[str] = Field(default_factory=list)
    priority: str = "Not specified"  # 'Must Have', 'Should Have', 'Could Have', 'Not specified', or 'Suggested: ...'
    estimated_story_points: Optional[int] = None
    epic_tag: Optional[str] = None
    status: str = "Draft"
    source_reference: Optional[str] = None
    supporting_sentence: Optional[str] = None
    review_status: str = "draft"  # 'draft', 'approved', 'rejected'


class PendingDecision(BaseModel):
    id: str
    decision_needed: str
    decision_maker: str = "Not specified"
    status: str = "Pending"
    source_reference: Optional[str] = None
    supporting_sentence: Optional[str] = None
    review_status: str = "draft"  # 'draft', 'approved', 'rejected'


class DocumentationBundle(BaseModel):
    user_stories: List[UserStory] = Field(default_factory=list)
    risk_register: List[RiskItem] = Field(default_factory=list)
    blockers: List[BlockerItem] = Field(default_factory=list)
    action_items: List[ActionItem] = Field(default_factory=list)
    pending_decisions: List[PendingDecision] = Field(default_factory=list)
    missing_documentation_gaps: List[str] = Field(default_factory=list)
    selected_document_ids: List[str] = Field(default_factory=list)
    message: Optional[str] = None
