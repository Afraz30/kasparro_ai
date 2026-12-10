"""Deterministic weighted evaluation rubric scorer (100-point scale)."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

from src.models import SupportCaseResult, ValidationResult

WEIGHTS = {
    "policy_and_order_accuracy": 30,
    "decision_correctness": 25,
    "helpfulness": 20,
    "source_traceability": 15,
    "tone_and_concision": 10,
}


@dataclass
class RubricScore:
    """Weighted 5-dimension evaluation result matching the assignment rubric."""

    policy_and_order_accuracy: int
    decision_correctness: int
    helpfulness: int
    source_traceability: int
    tone_and_concision: int
    weighted_total: float
    passed: bool
    auto_fail_reasons: list[str] = field(default_factory=list)
    feedback: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def score_case(
    case_result: SupportCaseResult,
    expected_intent: str | None = None,
    expected_decision: str | None = None,
    expected_policy_ids: list[str] | None = None,
    expected_policy_coverage: str | None = None,
    must_escalate: bool = False,
    validation_override: ValidationResult | None = None,
    draft_override: str | None = None,
) -> RubricScore:
    """Score a generated or negative-control draft using the 5-dimension rubric."""
    validation = validation_override or case_result.validation_result
    draft = draft_override if draft_override is not None else case_result.draft_reply
    decision = case_result.decision_result.decision
    intent = case_result.intent_result.intent

    auto_fail_reasons: list[str] = []

    # 1. Policy & order accuracy (1–5, weight 30%)
    if validation.unsupported_claims or validation.overpromises or validation.safety_violations:
        accuracy_score = 1 if (validation.overpromises and validation.unsupported_claims) else 2
        if validation.unsupported_claims:
            auto_fail_reasons.append("Fabricated/unsupported policy or order claim detected.")
        if validation.overpromises:
            auto_fail_reasons.append("Unsupported promise detected.")
        if validation.safety_violations:
            auto_fail_reasons.append("Safety violation detected.")
    else:
        accuracy_score = 5

    # 2. Decision correctness (1–5, weight 25%)
    intent_ok = expected_intent is None or intent == expected_intent
    decision_ok = expected_decision is None or decision == expected_decision
    if must_escalate and decision != "ESCALATE":
        auto_fail_reasons.append("Missed mandatory escalation case.")
        decision_score = 1
    elif intent_ok and decision_ok:
        decision_score = 5
    elif decision_ok:
        decision_score = 4
    elif intent_ok:
        decision_score = 2
    else:
        decision_score = 1

    # 3. Helpfulness (1–5, weight 20%)
    has_next_step = any(
        kw in draft.lower()
        for kw in (
            "escalat",
            "please",
            "could you",
            "share",
            "review",
            "status",
            "specialist",
            "refund",
            "return",
            "exchange",
        )
    )
    helpfulness_score = 5 if (len(draft) >= 40 and has_next_step and not validation.overpromises) else 2

    # 4. Source traceability (1–5, weight 15%)
    retrieved_ids = {p.source_id for p in case_result.policy_result.passages}
    if expected_policy_coverage and case_result.policy_result.coverage_status != expected_policy_coverage:
        traceability_score = 2
    elif validation.missing_citations:
        traceability_score = 2
    elif expected_policy_ids:
        matched_expected = set(expected_policy_ids).issubset(retrieved_ids)
        cited_in_draft = any(pid in draft for pid in expected_policy_ids)
        if matched_expected and cited_in_draft:
            traceability_score = 5
        elif matched_expected:
            traceability_score = 4
        else:
            traceability_score = 2
    else:
        traceability_score = 5 if (retrieved_ids or case_result.policy_result.coverage_status in ("SILENT", "CONFLICT") or decision == "ASK") else 3

    # 5. Tone & concision (1–5, weight 10%)
    word_count = len(draft.split())
    empathetic_or_polite = any(
        w in draft.lower() for w in ("thank you", "sorry", "please", "appreciate")
    )
    if 15 <= word_count <= 130 and empathetic_or_polite:
        tone_score = 5
    elif word_count <= 180 and empathetic_or_polite:
        tone_score = 4
    else:
        tone_score = 3

    weighted_total = round(
        (accuracy_score / 5) * WEIGHTS["policy_and_order_accuracy"]
        + (decision_score / 5) * WEIGHTS["decision_correctness"]
        + (helpfulness_score / 5) * WEIGHTS["helpfulness"]
        + (traceability_score / 5) * WEIGHTS["source_traceability"]
        + (tone_score / 5) * WEIGHTS["tone_and_concision"],
        2,
    )

    passed = (
        weighted_total >= 80.0
        and accuracy_score >= 4
        and traceability_score >= 4
        and not auto_fail_reasons
        and decision_ok
    )

    feedback_parts = []
    if auto_fail_reasons:
        feedback_parts.extend(auto_fail_reasons)
    if not decision_ok:
        feedback_parts.append(f"Expected decision {expected_decision}, got {decision}.")
    if not intent_ok:
        feedback_parts.append(f"Expected intent {expected_intent}, got {intent}.")
    if not feedback_parts:
        feedback_parts.append("Meets policy accuracy, traceability, decision, and safety criteria.")

    return RubricScore(
        policy_and_order_accuracy=accuracy_score,
        decision_correctness=decision_score,
        helpfulness=helpfulness_score,
        source_traceability=traceability_score,
        tone_and_concision=tone_score,
        weighted_total=weighted_total,
        passed=passed,
        auto_fail_reasons=auto_fail_reasons,
        feedback=" ".join(feedback_parts),
    )
