"""End-to-end orchestration pipeline for the D2C Support & Returns Agent."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

from src.classifier import classify_intent
from src.decision_engine import decide_action
from src.models import TEST_AS_OF_DATE, SupportCaseResult
from src.normalizer import normalize_input
from src.order_lookup import DEFAULT_ORDERS_PATH, lookup_order
from src.policy_retriever import DEFAULT_POLICY_PATH, retrieve_policy
from src.reply_generator import generate_reply
from src.validator import validate_reply


def run_support_pipeline(
    customer_message: str | None,
    order_id: str | None = None,
    context: str | None = None,
    case_id: str = "CASE-0001",
    as_of_date: str = TEST_AS_OF_DATE,
    repeat_complaint_flag: bool = False,
    photos_attached_flag: bool = False,
    simulate_conflict: bool = False,
    simulate_tool_error: bool = False,
    policy_path: Path = DEFAULT_POLICY_PATH,
    orders_path: Path = DEFAULT_ORDERS_PATH,
    override_orders: dict[str, dict[str, Any]] | None = None,
) -> SupportCaseResult:
    """Execute the full 7-step decision-support pipeline with human-review boundary."""
    t0 = time.perf_counter()

    normalized = normalize_input(customer_message, order_id=order_id, context=context)
    intent_result = classify_intent(
        normalized,
        repeat_complaint_flag=repeat_complaint_flag,
        photos_attached_flag=photos_attached_flag,
    )
    order_result = lookup_order(
        normalized.effective_order_id,
        simulate_tool_error=simulate_tool_error,
        orders_path=orders_path,
        override_orders=override_orders,
    )
    policy_result = retrieve_policy(
        intent_result,
        order_result=order_result,
        simulate_conflict=simulate_conflict,
        policy_path=policy_path,
    )
    decision_result = decide_action(
        normalized=normalized,
        intent_result=intent_result,
        policy_result=policy_result,
        order_result=order_result,
        as_of_date=as_of_date,
    )
    draft_reply = generate_reply(
        intent_result=intent_result,
        policy_result=policy_result,
        order_result=order_result,
        decision_result=decision_result,
    )
    validation_result = validate_reply(
        draft_reply=draft_reply,
        decision_result=decision_result,
        policy_result=policy_result,
        order_result=order_result,
    )

    elapsed_ms = (time.perf_counter() - t0) * 1000.0

    return SupportCaseResult(
        case_id=case_id,
        normalized_input=normalized,
        intent_result=intent_result,
        policy_result=policy_result,
        order_result=order_result,
        decision_result=decision_result,
        draft_reply=draft_reply,
        validation_result=validation_result,
        as_of_date=as_of_date,
        review_status="Pending human review",
        actions_taken=[],
        latency_ms=elapsed_ms,
        estimated_cost_usd=0.0,
    )
