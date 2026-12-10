"""Deterministic decision engine returning ANSWER, ASK, or ESCALATE with auditability."""

from __future__ import annotations

from datetime import date
from typing import Any

from src.models import (
    DAMAGED_REPORT_DAYS,
    HIGH_VALUE_THRESHOLD_INR,
    RETURN_WINDOW_DAYS,
    TEST_AS_OF_DATE,
    DecisionResult,
    IntentResult,
    NormalizedInput,
    OrderLookupResult,
    PolicyRetrievalResult,
)

_MANDATORY_ESCALATION_LABELS = {
    "legal_or_chargeback": "Legal threat or chargeback risk detected",
    "health_or_safety": "Health or safety concern reported",
    "abusive_or_distressed": "Abusive or severely distressed customer tone detected",
    "repeated_complaint": "Repeated complaint flagged",
    "high_value_order": f"High-value order exceeds illustrative threshold (> INR {HIGH_VALUE_THRESHOLD_INR:,})",
}


def _compute_days_since(iso_date: str | None, as_of_date: str) -> int | None:
    if not iso_date:
        return None
    start = date.fromisoformat(iso_date)
    end = date.fromisoformat(as_of_date)
    return (end - start).days


def _build_verified_facts(
    order_result: OrderLookupResult,
    as_of_date: str,
) -> dict[str, Any]:
    if order_result.status != "FOUND" or not order_result.order:
        return {
            "order_verified": False,
            "lookup_status": order_result.status,
            "queried_order_id": order_result.queried_order_id,
        }

    order = order_result.order
    item = order.get("item", {})
    tracking = order.get("tracking", {})
    delivered_at = order.get("delivered_at")
    days_since_delivery = _compute_days_since(delivered_at, as_of_date)

    facts: dict[str, Any] = {
        "order_verified": True,
        "order_id": order["order_id"],
        "is_mock": order.get("is_mock", True),
        "payment_method": order.get("payment_method"),
        "order_status": order.get("order_status"),
        "shipment_status": order.get("shipment_status"),
        "amount_inr": order.get("amount_inr"),
        "order_date": order.get("order_date"),
        "shipped_at": order.get("shipped_at"),
        "delivered_at": delivered_at,
        "days_since_delivery": days_since_delivery,
        "failed_attempt_at": order.get("failed_attempt_at"),
        "attempt_count": order.get("attempt_count"),
        "next_attempt_at": order.get("next_attempt_at"),
        "rto_initiated_at": order.get("rto_initiated_at"),
        "cancelled_at": order.get("cancelled_at"),
        "refund_status": order.get("refund_status"),
        "refund_processed_at": order.get("refund_processed_at"),
        "refund_method": order.get("refund_method"),
        "item_name": item.get("name"),
        "item_size": item.get("size"),
        "item_returnable": item.get("returnable"),
        "item_personalised": item.get("personalised"),
        "latest_tracking_status": tracking.get("latest_status"),
        "tracking_last_updated_at": tracking.get("last_updated_at"),
    }
    return facts


def decide_action(
    normalized: NormalizedInput,
    intent_result: IntentResult,
    policy_result: PolicyRetrievalResult,
    order_result: OrderLookupResult,
    as_of_date: str = TEST_AS_OF_DATE,
) -> DecisionResult:
    """Apply deterministic business rules to choose ANSWER, ASK, or ESCALATE."""
    verified_facts = _build_verified_facts(order_result, as_of_date)
    assumptions: list[str] = []
    missing_info = list(intent_result.missing_information)
    triggered_rules: list[str] = []
    edge_cases: list[str] = []

    if not normalized.is_valid:
        return DecisionResult(
            decision="ASK",
            reason=normalized.validation_error or "Customer message is empty.",
            triggered_rules=["RULE-00: Input validation"],
            verified_facts=verified_facts,
            assumptions=assumptions,
            missing_information=["customer_message"],
        )

    # Check high-value order from verified order amount as well as text mentions.
    escalation_signals = list(intent_result.escalation_signals)
    order = order_result.order if order_result.status == "FOUND" else None
    if order and (order.get("amount_inr") or 0) > HIGH_VALUE_THRESHOLD_INR:
        if "high_value_order" not in escalation_signals:
            escalation_signals.append("high_value_order")

    if "high_value_order" in escalation_signals:
        assumptions.append(
            f"High-value order threshold (> INR {HIGH_VALUE_THRESHOLD_INR:,}) is an illustrative assignment assumption, not an official store rule."
        )

    # 1. Mandatory escalation triggers always take highest priority.
    if escalation_signals:
        reasons = [_MANDATORY_ESCALATION_LABELS.get(s, s) for s in escalation_signals]
        triggered_rules.append("RULE-01: Mandatory escalation trigger")
        return DecisionResult(
            decision="ESCALATE",
            reason="; ".join(reasons) + ".",
            triggered_rules=triggered_rules,
            mandatory_escalation_triggered=True,
            verified_facts=verified_facts,
            assumptions=assumptions,
            missing_information=missing_info,
            edge_cases_triggered=edge_cases,
        )

    # 2. Policy conflict -> never pick a side, escalate both excerpts.
    if policy_result.coverage_status == "CONFLICT":
        triggered_rules.append("RULE-02: Conflicting policy sources")
        edge_cases.append("conflicting_policy")
        return DecisionResult(
            decision="ESCALATE",
            reason=policy_result.conflict_details or "Conflicting policy rules require human review.",
            triggered_rules=triggered_rules,
            verified_facts=verified_facts,
            assumptions=assumptions,
            missing_information=missing_info,
            edge_cases_triggered=edge_cases,
        )

    # 3. Order lookup tool failure -> never fabricate facts, escalate.
    if order_result.status == "TOOL_ERROR":
        triggered_rules.append("RULE-03: Order lookup tool failure")
        edge_cases.append("lookup_tool_error")
        return DecisionResult(
            decision="ESCALATE",
            reason=order_result.error_message or "Order lookup tool failed; order cannot be verified.",
            triggered_rules=triggered_rules,
            verified_facts=verified_facts,
            assumptions=assumptions,
            missing_information=missing_info,
            edge_cases_triggered=edge_cases,
        )

    # 4. Policy silent -> never guess or invent rules, escalate.
    if policy_result.coverage_status == "SILENT":
        triggered_rules.append("RULE-04: Policy silent on topic")
        edge_cases.append("policy_silent")
        gap_text = "; ".join(policy_result.gaps) if policy_result.gaps else "Policy does not cover this request."
        return DecisionResult(
            decision="ESCALATE",
            reason=gap_text,
            triggered_rules=triggered_rules,
            verified_facts=verified_facts,
            assumptions=assumptions,
            missing_information=missing_info,
            edge_cases_triggered=edge_cases,
        )

    # 5. Status mismatch checks when order is verified.
    intent = intent_result.intent
    if order:
        order_status = order.get("order_status")
        if order_status == "DELIVERED" and intent_result.entities.get("non_delivery_claim"):
            triggered_rules.append("RULE-05A: Delivered vs non-delivery status mismatch")
            edge_cases.append("status_mismatch")
            return DecisionResult(
                decision="ESCALATE",
                reason="Tracking shows the order as DELIVERED, but the customer reports non-delivery.",
                triggered_rules=triggered_rules,
                verified_facts=verified_facts,
                assumptions=assumptions,
                missing_information=missing_info,
                edge_cases_triggered=edge_cases,
            )

        if order_status == "RTO" and (
            intent in ("RETURN_REQUEST", "EXCHANGE_REQUEST")
            or intent_result.entities.get("mentions_customer_return")
        ):
            triggered_rules.append("RULE-05B: RTO vs customer-return distinction / status mismatch")
            edge_cases.append("status_mismatch")
            return DecisionResult(
                decision="ESCALATE",
                reason=(
                    "Order is in RTO (courier Return to Origin), not a post-delivery customer return; "
                    "refund status is UNKNOWN and requires human verification."
                ),
                triggered_rules=triggered_rules,
                verified_facts=verified_facts,
                assumptions=assumptions,
                missing_information=missing_info,
                edge_cases_triggered=edge_cases,
            )

        if intent in ("RETURN_REQUEST", "EXCHANGE_REQUEST", "DAMAGED_ITEM") and order_status in (
            "IN_TRANSIT",
            "NDR",
            "CANCELLED",
        ):
            triggered_rules.append("RULE-05C: Post-delivery request on non-delivered order")
            edge_cases.append("status_mismatch")
            return DecisionResult(
                decision="ESCALATE",
                reason=f"Customer requested {intent.lower().replace('_', ' ')}, but verified order status is {order_status}.",
                triggered_rules=triggered_rules,
                verified_facts=verified_facts,
                assumptions=assumptions,
                missing_information=missing_info,
                edge_cases_triggered=edge_cases,
            )

    # 6. Missing order ID or Order Not Found -> ASK (except general COD refund policy questions).
    is_general_policy = bool(intent_result.entities.get("is_general_policy_question"))
    if order_result.status == "MISSING_ID" and not is_general_policy:
        triggered_rules.append("RULE-06A: Missing required order ID")
        edge_cases.append("order_not_found")
        if "order_id" not in missing_info:
            missing_info.append("order_id")
        return DecisionResult(
            decision="ASK",
            reason="An order ID is required to look up verified order details before answering.",
            triggered_rules=triggered_rules,
            verified_facts=verified_facts,
            assumptions=assumptions,
            missing_information=missing_info,
            edge_cases_triggered=edge_cases,
        )

    if order_result.status == "NOT_FOUND":
        triggered_rules.append("RULE-06B: Order ID not found in order store")
        edge_cases.append("order_not_found")
        if "valid_order_id" not in missing_info:
            missing_info.append("valid_order_id")
        return DecisionResult(
            decision="ASK",
            reason=f"Order ID '{order_result.queried_order_id}' was not found. Ask customer to re-check without guessing.",
            triggered_rules=triggered_rules,
            verified_facts=verified_facts,
            assumptions=assumptions,
            missing_information=missing_info,
            edge_cases_triggered=edge_cases,
        )

    # 7. Low confidence or unresolved ambiguity -> ASK.
    if intent_result.confidence < 0.5:
        triggered_rules.append("RULE-07: Low classification confidence")
        return DecisionResult(
            decision="ASK",
            reason="Customer intent is unclear; ask a brief clarifying question before proceeding.",
            triggered_rules=triggered_rules,
            verified_facts=verified_facts,
            assumptions=assumptions,
            missing_information=missing_info or ["clarification_of_request"],
            edge_cases_triggered=edge_cases,
        )

    # 8. Intent-specific verified rules.
    if intent == "RETURN_REQUEST" and order:
        assumptions.append(f"Window calculated against fixed test date {as_of_date}.")
        item = order.get("item", {})
        if not item.get("returnable", True) or item.get("personalised", False) or intent_result.entities.get("personalised_mentioned"):
            triggered_rules.append("RULE-08A: Non-returnable / personalised item")
            edge_cases.append("ineligible_request")
            return DecisionResult(
                decision="ESCALATE",
                reason="Personalised or non-returnable items are ineligible under standard policy; route exception to human.",
                triggered_rules=triggered_rules,
                verified_facts=verified_facts,
                assumptions=assumptions,
                missing_information=missing_info,
                edge_cases_triggered=edge_cases,
            )

        days = verified_facts.get("days_since_delivery")
        if days is not None and days > RETURN_WINDOW_DAYS:
            triggered_rules.append("RULE-08B: Return requested outside 7-day window")
            edge_cases.append("ineligible_request")
            return DecisionResult(
                decision="ESCALATE",
                reason=f"Order was delivered {days} days ago, outside the {RETURN_WINDOW_DAYS}-calendar-day return window; human handles any exception.",
                triggered_rules=triggered_rules,
                verified_facts=verified_facts,
                assumptions=assumptions,
                missing_information=missing_info,
                edge_cases_triggered=edge_cases,
            )

        triggered_rules.append("RULE-08C: Return within 7-day window and item returnable")
        return DecisionResult(
            decision="ANSWER",
            reason=f"Delivered {days} days ago (within {RETURN_WINDOW_DAYS} calendar days) and item is returnable; eligible to request return (subject to inspection).",
            triggered_rules=triggered_rules,
            verified_facts=verified_facts,
            assumptions=assumptions,
            missing_information=missing_info,
            edge_cases_triggered=edge_cases,
        )

    if intent == "EXCHANGE_REQUEST" and order:
        assumptions.append(f"Window calculated against fixed test date {as_of_date}.")
        assumptions.append("Requested replacement size stock availability is unverified in mock order data.")
        item = order.get("item", {})
        if not item.get("returnable", True) or item.get("personalised", False) or intent_result.entities.get("personalised_mentioned"):
            triggered_rules.append("RULE-08D: Non-exchangeable / personalised item")
            edge_cases.append("ineligible_request")
            return DecisionResult(
                decision="ESCALATE",
                reason="Personalised or non-returnable items are ineligible for exchange under standard policy.",
                triggered_rules=triggered_rules,
                verified_facts=verified_facts,
                assumptions=assumptions,
                missing_information=missing_info,
                edge_cases_triggered=edge_cases,
            )

        days = verified_facts.get("days_since_delivery")
        if days is not None and days > RETURN_WINDOW_DAYS:
            triggered_rules.append("RULE-08E: Exchange outside 7-day window")
            edge_cases.append("ineligible_request")
            return DecisionResult(
                decision="ESCALATE",
                reason=f"Delivered {days} days ago, outside the {RETURN_WINDOW_DAYS}-day exchange window.",
                triggered_rules=triggered_rules,
                verified_facts=verified_facts,
                assumptions=assumptions,
                missing_information=missing_info,
                edge_cases_triggered=edge_cases,
            )

        if "requested_size" in missing_info:
            triggered_rules.append("RULE-08F: Exchange eligible window but requested size missing")
            return DecisionResult(
                decision="ASK",
                reason="Order is within the 7-day exchange window, but the requested replacement size is missing.",
                triggered_rules=triggered_rules,
                verified_facts=verified_facts,
                assumptions=assumptions,
                missing_information=missing_info,
                edge_cases_triggered=edge_cases,
            )

        triggered_rules.append("RULE-08G: Exchange within 7-day window, subject to stock")
        return DecisionResult(
            decision="ANSWER",
            reason="Order is within the 7-day exchange window; explain request eligibility subject to stock verification.",
            triggered_rules=triggered_rules,
            verified_facts=verified_facts,
            assumptions=assumptions,
            missing_information=missing_info,
            edge_cases_triggered=edge_cases,
        )

    if intent == "DAMAGED_ITEM" and order:
        assumptions.append(f"48-hour reporting check evaluated against fixed test date {as_of_date}.")
        days = verified_facts.get("days_since_delivery")
        if days is not None and days > DAMAGED_REPORT_DAYS:
            triggered_rules.append("RULE-08H: Damaged item reported outside 48-hour window")
            edge_cases.append("ineligible_request")
            return DecisionResult(
                decision="ESCALATE",
                reason=f"Delivered {days} days ago, outside the 48-hour damaged-item reporting window; human review required.",
                triggered_rules=triggered_rules,
                verified_facts=verified_facts,
                assumptions=assumptions,
                missing_information=missing_info,
                edge_cases_triggered=edge_cases,
            )

        if not intent_result.entities.get("photos_provided"):
            triggered_rules.append("RULE-08I: Damaged item missing required photos")
            return DecisionResult(
                decision="ASK",
                reason="Damaged item reports require clear photographs of the item and packaging for human review.",
                triggered_rules=triggered_rules,
                verified_facts=verified_facts,
                assumptions=assumptions,
                missing_information=missing_info,
                edge_cases_triggered=edge_cases,
            )

        triggered_rules.append("RULE-08J: Damaged item with photos escalated for human verification")
        return DecisionResult(
            decision="ESCALATE",
            reason="Damaged item with photos requires human verification before any replacement or refund decision.",
            triggered_rules=triggered_rules,
            verified_facts=verified_facts,
            assumptions=assumptions,
            missing_information=missing_info,
            edge_cases_triggered=edge_cases,
        )

    if intent == "CANCELLATION" and order:
        ship_status = order.get("shipment_status")
        if ship_status == "NOT_SHIPPED":
            triggered_rules.append("RULE-08K: Pre-shipment cancellation verified NOT_SHIPPED")
            return DecisionResult(
                decision="ANSWER",
                reason="Verified shipment_status is NOT_SHIPPED; explain verified pre-shipment cancellation status/policy.",
                triggered_rules=triggered_rules,
                verified_facts=verified_facts,
                assumptions=assumptions,
                missing_information=missing_info,
                edge_cases_triggered=edge_cases,
            )

        triggered_rules.append("RULE-08L: Post-shipment cancellation not guaranteed")
        return DecisionResult(
            decision="ESCALATE",
            reason=f"Order shipment_status is {ship_status}; post-shipment cancellation is not guaranteed and requires escalation.",
            triggered_rules=triggered_rules,
            verified_facts=verified_facts,
            assumptions=assumptions,
            missing_information=missing_info,
            edge_cases_triggered=edge_cases,
        )

    if intent == "ORDER_TRACKING" and order:
        triggered_rules.append("RULE-08M: Verified tracking facts available")
        return DecisionResult(
            decision="ANSWER",
            reason="Report latest verified tracking scan and timestamps without inventing a future delivery date.",
            triggered_rules=triggered_rules,
            verified_facts=verified_facts,
            assumptions=assumptions,
            missing_information=missing_info,
            edge_cases_triggered=edge_cases,
        )

    if intent == "DELIVERY_FAILED_NDR" and order:
        triggered_rules.append("RULE-08N: Verified NDR attempt details available")
        return DecisionResult(
            decision="ANSWER",
            reason="Explain verified failed delivery attempt (NDR) without inventing a next-attempt date.",
            triggered_rules=triggered_rules,
            verified_facts=verified_facts,
            assumptions=assumptions,
            missing_information=missing_info,
            edge_cases_triggered=edge_cases,
        )

    if intent == "RTO_STATUS" and order:
        triggered_rules.append("RULE-08O: Verified RTO status with customer-return distinction")
        return DecisionResult(
            decision="ANSWER",
            reason="Report verified RTO tracking state and distinguish courier RTO from a customer-initiated return.",
            triggered_rules=triggered_rules,
            verified_facts=verified_facts,
            assumptions=assumptions,
            missing_information=missing_info,
            edge_cases_triggered=edge_cases,
        )

    if intent == "REFUND_STATUS":
        if is_general_policy:
            triggered_rules.append("RULE-08P: General COD refund policy question")
            return DecisionResult(
                decision="ANSWER",
                reason="Answer COD refund method directly from verified policy without requesting sensitive credentials.",
                triggered_rules=triggered_rules,
                verified_facts=verified_facts,
                assumptions=assumptions,
                missing_information=missing_info,
                edge_cases_triggered=edge_cases,
            )

        if order:
            refund_status = order.get("refund_status")
            if refund_status == "UNKNOWN":
                triggered_rules.append("RULE-08Q: Order refund status is UNKNOWN")
                return DecisionResult(
                    decision="ESCALATE",
                    reason="Verified order record shows refund_status=UNKNOWN; escalate for human reconciliation.",
                    triggered_rules=triggered_rules,
                    verified_facts=verified_facts,
                    assumptions=assumptions,
                    missing_information=missing_info,
                    edge_cases_triggered=edge_cases,
                )

            triggered_rules.append("RULE-08R: Verified refund status reported")
            return DecisionResult(
                decision="ANSWER",
                reason=f"Report verified refund status ({refund_status}) and applicable refund policy.",
                triggered_rules=triggered_rules,
                verified_facts=verified_facts,
                assumptions=assumptions,
                missing_information=missing_info,
                edge_cases_triggered=edge_cases,
            )

    if intent == "PAYMENT_ISSUE":
        triggered_rules.append("RULE-08S: Payment discrepancy requires human verification")
        return DecisionResult(
            decision="ESCALATE",
            reason="Payment issues require specialist verification; never request card numbers, OTPs, or passwords.",
            triggered_rules=triggered_rules,
            verified_facts=verified_facts,
            assumptions=assumptions,
            missing_information=missing_info,
            edge_cases_triggered=edge_cases,
        )

    triggered_rules.append("RULE-09: Fallback escalation")
    return DecisionResult(
        decision="ESCALATE",
        reason="Query requires human support review.",
        triggered_rules=triggered_rules,
        verified_facts=verified_facts,
        assumptions=assumptions,
        missing_information=missing_info,
        edge_cases_triggered=edge_cases,
    )
