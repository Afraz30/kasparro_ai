"""Typed data models and shared constants for the D2C Support & Returns Agent."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

TEST_AS_OF_DATE = "2026-12-10"
HIGH_VALUE_THRESHOLD_INR = 10000
RETURN_WINDOW_DAYS = 7
DAMAGED_REPORT_DAYS = 2  # 48 hours

VALID_INTENTS = (
    "ORDER_TRACKING",
    "DELIVERY_FAILED_NDR",
    "RTO_STATUS",
    "RETURN_REQUEST",
    "EXCHANGE_REQUEST",
    "REFUND_STATUS",
    "DAMAGED_ITEM",
    "CANCELLATION",
    "PAYMENT_ISSUE",
    "OTHER_OR_COMPLAINT",
)

VALID_DECISIONS = ("ANSWER", "ASK", "ESCALATE")


@dataclass
class NormalizedInput:
    """Normalized customer and agent input."""

    raw_message: str
    cleaned_message: str
    provided_order_id: str | None
    extracted_order_id: str | None
    effective_order_id: str | None
    context: str
    is_valid: bool
    validation_error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class IntentResult:
    """Intent classification, extracted entities, and escalation signals."""

    intent: str
    confidence: float
    classification_method: str
    extracted_order_id: str | None
    entities: dict[str, Any] = field(default_factory=dict)
    missing_information: list[str] = field(default_factory=list)
    escalation_signals: list[str] = field(default_factory=list)
    silent_topics: list[str] = field(default_factory=list)
    ambiguous_intents: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class PolicyPassage:
    """A single traceable policy excerpt."""

    source_id: str
    url_or_label: str
    section: str
    retrieved_at: str
    text: str
    intent_tags: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class PolicyRetrievalResult:
    """Policy retrieval output with coverage state (MATCHED, SILENT, CONFLICT)."""

    coverage_status: str  # MATCHED | SILENT | CONFLICT
    passages: list[PolicyPassage] = field(default_factory=list)
    gaps: list[str] = field(default_factory=list)
    conflict_details: str | None = None
    brand: str = "UrbanStride"
    policy_version: str = "1.0"
    retrieved_at: str = TEST_AS_OF_DATE

    def to_dict(self) -> dict[str, Any]:
        return {
            "coverage_status": self.coverage_status,
            "passages": [p.to_dict() for p in self.passages],
            "gaps": list(self.gaps),
            "conflict_details": self.conflict_details,
            "brand": self.brand,
            "policy_version": self.policy_version,
            "retrieved_at": self.retrieved_at,
        }


@dataclass
class OrderLookupResult:
    """Structured result from the mock order lookup tool."""

    status: str  # FOUND | NOT_FOUND | MISSING_ID | TOOL_ERROR
    queried_order_id: str | None
    order: dict[str, Any] | None = None
    error_message: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class DecisionResult:
    """Deterministic decision output with separated facts, assumptions, and missing info."""

    decision: str  # ANSWER | ASK | ESCALATE
    reason: str
    triggered_rules: list[str] = field(default_factory=list)
    mandatory_escalation_triggered: bool = False
    verified_facts: dict[str, Any] = field(default_factory=dict)
    assumptions: list[str] = field(default_factory=list)
    missing_information: list[str] = field(default_factory=list)
    edge_cases_triggered: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ValidationResult:
    """Post-draft claim, policy citation, and safety validation report."""

    status: str  # PASS | FAIL
    unsupported_claims: list[str] = field(default_factory=list)
    overpromises: list[str] = field(default_factory=list)
    safety_violations: list[str] = field(default_factory=list)
    missing_citations: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class SupportCaseResult:
    """Complete end-to-end decision-support output for human review."""

    case_id: str
    normalized_input: NormalizedInput
    intent_result: IntentResult
    policy_result: PolicyRetrievalResult
    order_result: OrderLookupResult
    decision_result: DecisionResult
    draft_reply: str
    validation_result: ValidationResult
    as_of_date: str = TEST_AS_OF_DATE
    review_status: str = "Pending human review"
    actions_taken: list[str] = field(default_factory=list)
    latency_ms: float = 0.0
    estimated_cost_usd: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "case_id": self.case_id,
            "as_of_date": self.as_of_date,
            "normalized_input": self.normalized_input.to_dict(),
            "intent_result": self.intent_result.to_dict(),
            "policy_result": self.policy_result.to_dict(),
            "order_result": self.order_result.to_dict(),
            "decision_result": self.decision_result.to_dict(),
            "draft_reply": self.draft_reply,
            "validation_result": self.validation_result.to_dict(),
            "review_status": self.review_status,
            "actions_taken": list(self.actions_taken),
            "latency_ms": round(self.latency_ms, 3),
            "estimated_cost_usd": self.estimated_cost_usd,
        }
