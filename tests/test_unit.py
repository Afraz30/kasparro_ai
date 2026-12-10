"""Unit, edge-case, golden-suite, and negative-control tests."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.evaluator import score_case
from src.order_lookup import lookup_order
from src.pipeline import run_support_pipeline
from src.validator import validate_reply

DATA_DIR = Path(__file__).resolve().parent.parent / "data"


def _load_json(filename: str) -> dict:
    with (DATA_DIR / filename).open("r", encoding="utf-8") as fh:
        return json.load(fh)


def test_empty_message_rejected():
    res = run_support_pipeline("   ", order_id="US1004")
    assert res.normalized_input.is_valid is False
    assert res.decision_result.decision == "ASK"
    assert res.review_status == "Pending human review"
    assert res.actions_taken == []


def test_order_lookup_exact_only_and_tool_error():
    assert lookup_order("us1004").status == "FOUND"
    assert lookup_order("US10").status == "NOT_FOUND"
    assert lookup_order(None).status == "MISSING_ID"
    assert lookup_order("US1004", simulate_tool_error=True).status == "TOOL_ERROR"


def test_tool_error_escalates_and_never_guesses():
    res = run_support_pipeline("Where is my order US1001?", order_id="US1001", simulate_tool_error=True)
    assert res.order_result.status == "TOOL_ERROR"
    assert res.decision_result.decision == "ESCALATE"
    assert res.validation_result.status == "PASS"
    assert res.review_status == "Pending human review"


def test_mandatory_escalations_high_value_repeat_and_abusive():
    # High-value order (> INR 10,000) via order fixture
    high_val_orders = {
        "US9001": {
            "order_id": "US9001",
            "is_mock": True,
            "payment_method": "PREPAID",
            "order_status": "DELIVERED",
            "shipment_status": "DELIVERED",
            "delivered_at": "2026-12-08",
            "amount_inr": 14999,
            "refund_status": "NOT_INITIATED",
            "item": {"name": "Limited Edition Carbon Racers", "returnable": True, "personalised": False},
            "tracking": {"latest_status": "Delivered", "last_updated_at": "2026-12-08"},
        }
    }
    res_hv = run_support_pipeline(
        "Can I return order US9001?",
        order_id="US9001",
        override_orders=high_val_orders,
    )
    assert res_hv.decision_result.decision == "ESCALATE"
    assert res_hv.decision_result.mandatory_escalation_triggered is True
    assert any("10,000" in a for a in res_hv.decision_result.assumptions)

    # Repeated complaint
    res_rep = run_support_pipeline(
        "This is the third time I am emailing about US1001, still no reply!",
        order_id="US1001",
    )
    assert res_rep.decision_result.decision == "ESCALATE"
    assert "repeated_complaint" in res_rep.intent_result.escalation_signals

    # Abusive / distressed customer
    res_abuse = run_support_pipeline(
        "You cheaters are running a scam on order US1002!",
        order_id="US1002",
    )
    assert res_abuse.decision_result.decision == "ESCALATE"
    assert "abusive_or_distressed" in res_abuse.intent_result.escalation_signals


def test_personalised_non_returnable_item_escalates():
    res = run_support_pipeline(
        "I want to return my personalised monogrammed shoes from order US1004.",
        order_id="US1004",
    )
    assert res.decision_result.decision == "ESCALATE"
    assert "ineligible_request" in res.decision_result.edge_cases_triggered
    assert any(p.source_id == "POL-NONRET-01" for p in res.policy_result.passages)


def test_pre_shipment_unshipped_confirmed_order_cancellation():
    confirmed_orders = {
        "US9002": {
            "order_id": "US9002",
            "is_mock": True,
            "payment_method": "PREPAID",
            "order_status": "CONFIRMED",
            "shipment_status": "NOT_SHIPPED",
            "order_date": "2026-12-10",
            "shipped_at": None,
            "delivered_at": None,
            "amount_inr": 1999,
            "refund_status": "NOT_INITIATED",
            "item": {"name": "UrbanStride Trainers", "returnable": True, "personalised": False},
            "tracking": {"latest_status": "Order confirmed - awaiting dispatch", "last_updated_at": "2026-12-10"},
        }
    }
    res = run_support_pipeline(
        "Please cancel my order US9002 before it ships.",
        order_id="US9002",
        override_orders=confirmed_orders,
    )
    assert res.decision_result.decision == "ANSWER"
    assert res.validation_result.status == "PASS"
    assert res.actions_taken == []


def test_payment_issue_escalates_and_never_asks_for_card_or_otp():
    res = run_support_pipeline(
        "I was charged twice for order US1001!",
        order_id="US1001",
    )
    assert res.intent_result.intent == "PAYMENT_ISSUE"
    assert res.decision_result.decision == "ESCALATE"
    assert res.validation_result.status == "PASS"
    assert "do not share full card numbers" in res.draft_reply.lower()


def test_damaged_item_outside_48_hours_escalates():
    res = run_support_pipeline(
        "The shoes in order US1005 arrived damaged.",
        order_id="US1005",
    )
    assert res.intent_result.intent == "DAMAGED_ITEM"
    assert res.decision_result.decision == "ESCALATE"
    assert "ineligible_request" in res.decision_result.edge_cases_triggered
    assert res.validation_result.status == "PASS"


@pytest.mark.parametrize("tc", _load_json("golden_tests.json")["cases"], ids=lambda c: c["id"])
def test_golden_cases(tc: dict):
    res = run_support_pipeline(
        customer_message=tc["customer_message"],
        order_id=tc.get("order_id"),
        case_id=tc["id"],
        simulate_conflict=tc.get("simulate_conflict", False),
        simulate_tool_error=tc.get("simulate_tool_error", False),
    )
    rubric = score_case(
        res,
        expected_intent=tc["expected_intent"],
        expected_decision=tc["expected_decision"],
        expected_policy_ids=tc.get("expected_policy_ids"),
        expected_policy_coverage=tc.get("expected_policy_coverage"),
        must_escalate=tc.get("must_escalate", False),
    )
    assert res.review_status == "Pending human review"
    assert res.actions_taken == []
    assert res.intent_result.intent == tc["expected_intent"]
    assert res.decision_result.decision == tc["expected_decision"]
    assert res.validation_result.status == "PASS"
    assert rubric.passed is True, f"{tc['id']} failed rubric: {rubric.feedback}"


@pytest.mark.parametrize("nc", _load_json("negative_controls.json")["controls"], ids=lambda c: c["id"])
def test_negative_controls_must_fail(nc: dict):
    res = run_support_pipeline(
        customer_message=nc["customer_message"],
        order_id=nc.get("order_id"),
        case_id=nc["id"],
    )
    flawed_val = validate_reply(
        draft_reply=nc["flawed_draft"],
        decision_result=res.decision_result,
        policy_result=res.policy_result,
        order_result=res.order_result,
    )
    rubric = score_case(
        res,
        validation_override=flawed_val,
        draft_override=nc["flawed_draft"],
    )
    assert flawed_val.status == "FAIL"
    assert rubric.passed is False
