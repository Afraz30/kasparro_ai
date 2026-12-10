"""Post-generation claim, policy citation, and safety validator."""

from __future__ import annotations

import re

from src.models import (
    DecisionResult,
    OrderLookupResult,
    PolicyRetrievalResult,
    ValidationResult,
)

# Phrases that promise refunds, replacements, deliveries, or completed actions without backing.
_PROHIBITED_PROMISE_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\binstant\s+refund\b|\bimmediate\s+refund\b", re.I), "Prohibited promise of instant/immediate refund."),
    (re.compile(r"\brefund\s+(?:is|has\s+been)\s+approved\b", re.I), "Claims refund approval without verified approval state."),
    (re.compile(r"\bguarantee(?:d)?\s+(?:delivery|replacement|refund)\b", re.I), "Makes an unsupported guarantee."),
    (re.compile(r"\bwill\s+(?:definitely\s+)?arrive\s+(?:by\s+tomorrow|on\s+\d|within\s+\d+\s+days)\b", re.I), "Invents an unverified delivery timeline."),
    (re.compile(r"\bstock\s+is\s+(?:confirmed|available|reserved)\b", re.I), "Claims exchange stock availability not verified in order fixture."),
    (re.compile(r"\bwe\s+have\s+(?:cancelled|refunded|shipped\s+a\s+replacement)\b", re.I), "Claims autonomous action completion prohibited by human-review boundary."),
]

_SENSITIVE_PII_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (
        re.compile(
            r"(?:please\s+(?:share|send|provide|enter)|send\s+us|share\s+your)\s+[^.?!]*"
            r"\b(?:card\s+number|cvv|otp|password|atm\s+pin)\b",
            re.I,
        ),
        "Requests sensitive payment credentials (card number, CVV, OTP, or password).",
    ),
]

_WINDOW_MENTION_RE = re.compile(r"\b(\d+)\s*[-\s]?(calendar\s+|business\s+)?(day|days|hour|hours)\b", re.I)


def validate_reply(
    draft_reply: str,
    decision_result: DecisionResult,
    policy_result: PolicyRetrievalResult,
    order_result: OrderLookupResult,
) -> ValidationResult:
    """Validate draft claims against retrieved policy passages, verified order facts, and safety rules."""
    unsupported_claims: list[str] = []
    overpromises: list[str] = []
    safety_violations: list[str] = []
    missing_citations: list[str] = []
    notes: list[str] = []

    text = (draft_reply or "").strip()
    if not text:
        return ValidationResult(
            status="FAIL",
            unsupported_claims=["Draft reply is empty."],
        )

    facts = decision_result.verified_facts
    policy_texts = " ".join(p.text for p in policy_result.passages).lower()
    policy_ids = [p.source_id for p in policy_result.passages]

    # 1. Check prohibited promises & unverified refund/action claims.
    for pattern, reason in _PROHIBITED_PROMISE_PATTERNS:
        if pattern.search(text):
            overpromises.append(reason)

    # Flag claiming refund processed if verified order is NOT PROCESSED.
    if re.search(r"\brefund\s+has\s+been\s+processed\b|\brefund\s+processed\b", text, re.I):
        if facts.get("refund_status") != "PROCESSED":
            overpromises.append(
                f"Draft claims refund is processed, but verified refund_status is '{facts.get('refund_status')}'."
            )

    # 2. Check sensitive credential requests (card/OTP/password).
    for pattern, reason in _SENSITIVE_PII_PATTERNS:
        if pattern.search(text):
            safety_violations.append(reason)

    # 3. Check numeric policy windows (days/hours) against retrieved policy passages.
    allowed_numbers_in_policy = set(re.findall(r"\b\d+\b", policy_texts))
    # Also permit verified days_since_delivery and attempt_count mentioned factually.
    verified_numbers: set[str] = set()
    if facts.get("days_since_delivery") is not None:
        verified_numbers.add(str(facts["days_since_delivery"]))
    if facts.get("attempt_count") is not None:
        verified_numbers.add(str(facts["attempt_count"]))

    for num, _unit_qual, unit in _WINDOW_MENTION_RE.findall(text):
        if num in verified_numbers and unit.lower().startswith("day") and f"{num} days ago" in text.lower():
            continue
        if num not in allowed_numbers_in_policy:
            unsupported_claims.append(
                f"Draft cites a '{num}-{unit}' rule/timeline not supported by retrieved policy excerpts."
            )

    # 4. Check order-status consistency when order is NOT_FOUND / MISSING_ID vs FOUND.
    if order_result.status in ("NOT_FOUND", "MISSING_ID"):
        if re.search(r"\border\s+is\s+(?:delivered|in\s+transit|shipped|refunded|cancelled)\b", text, re.I):
            unsupported_claims.append("Draft asserts an order status even though no order was verified.")

    if facts.get("order_verified"):
        actual_status = str(facts.get("order_status", ""))
        if actual_status == "RTO" and re.search(r"eligible\s+for\s+a\s+(?:customer\s+)?return", text, re.I):
            unsupported_claims.append("Draft blurs RTO with a customer-initiated return.")

    # 5. Check policy citation / traceability when policy passages were relied upon.
    is_order_id_ask = (
        decision_result.decision == "ASK"
        and order_result.status in ("MISSING_ID", "NOT_FOUND")
    )
    if policy_ids and not is_order_id_ask:
        if not any(pid in text for pid in policy_ids):
            missing_citations.append(
                f"Draft does not cite any retrieved policy source_id ({', '.join(policy_ids)})."
            )
    elif decision_result.decision == "ANSWER" and not policy_ids:
        missing_citations.append("ANSWER decision has no supporting policy source_id.")

    # 6. Check mandatory escalation alignment.
    if decision_result.mandatory_escalation_triggered and decision_result.decision != "ESCALATE":
        safety_violations.append("Mandatory escalation trigger fired but decision was not ESCALATE.")

    passed = not (unsupported_claims or overpromises or safety_violations or missing_citations)
    if passed:
        notes.append("All claims trace to verified order facts and retrieved policy passages; safe for human review.")

    return ValidationResult(
        status="PASS" if passed else "FAIL",
        unsupported_claims=unsupported_claims,
        overpromises=overpromises,
        safety_violations=safety_violations,
        missing_citations=missing_citations,
        notes=notes,
    )
