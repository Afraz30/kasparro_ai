"""Traceable policy retrieval with silent and conflicting policy detection."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from src.models import (
    IntentResult,
    OrderLookupResult,
    PolicyPassage,
    PolicyRetrievalResult,
)

DEFAULT_POLICY_PATH = Path(__file__).resolve().parent.parent / "data" / "policy.json"


def load_policy_snapshot(policy_path: Path = DEFAULT_POLICY_PATH) -> dict[str, Any]:
    """Load the policy snapshot JSON from disk."""
    with policy_path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def _to_passage(raw: dict[str, Any], retrieved_at: str) -> PolicyPassage:
    return PolicyPassage(
        source_id=raw["source_id"],
        url_or_label=raw["url_or_label"],
        section=raw["section"],
        retrieved_at=retrieved_at,
        text=raw["text"],
        intent_tags=list(raw.get("intent_tags", [])),
    )


def retrieve_policy(
    intent_result: IntentResult,
    order_result: OrderLookupResult | None = None,
    simulate_conflict: bool = False,
    policy_path: Path = DEFAULT_POLICY_PATH,
) -> PolicyRetrievalResult:
    """Retrieve exact policy passages for an intent and detect silent or conflicting rules."""
    snapshot = load_policy_snapshot(policy_path)
    brand = snapshot.get("brand", "UrbanStride")
    version = snapshot.get("version", "1.0")
    retrieved_at = snapshot.get("retrieved_at", "2026-12-10")
    sources = snapshot.get("sources", [])
    conflict_sources = snapshot.get("conflict_sources", [])

    # 1. Explicit silent topic check (e.g., guaranteed shipping ETA or RTO refund timeline)
    if intent_result.silent_topics:
        return PolicyRetrievalResult(
            coverage_status="SILENT",
            passages=[],
            gaps=[
                f"Policy does not specify rules or timelines for: {', '.join(intent_result.silent_topics)}."
            ],
            brand=brand,
            policy_version=version,
            retrieved_at=retrieved_at,
        )

    matched = [
        _to_passage(src, retrieved_at)
        for src in sources
        if intent_result.intent in src.get("intent_tags", [])
    ]

    # Narrow refund passages to payment method when known or asked explicitly.
    if intent_result.intent == "REFUND_STATUS":
        payment_method = (
            order_result.order.get("payment_method")
            if order_result and order_result.status == "FOUND" and order_result.order
            else None
        )
        if payment_method == "COD" or intent_result.entities.get("is_general_policy_question"):
            matched = [p for p in matched if p.source_id != "POL-REF-PRE-01"]
        elif payment_method == "PREPAID":
            matched = [p for p in matched if p.source_id != "POL-REF-COD-01"]

    # Narrow cancellation passages to shipment state when verified.
    if intent_result.intent == "CANCELLATION" and order_result and order_result.status == "FOUND" and order_result.order:
        ship_status = order_result.order.get("shipment_status")
        if ship_status == "NOT_SHIPPED":
            matched = [p for p in matched if p.source_id == "POL-CAN-01"]
        elif ship_status in ("SHIPPED", "NDR", "RTO_IN_TRANSIT", "DELIVERED"):
            matched = [p for p in matched if p.source_id == "POL-CAN-02"]

    # Include RTO policy if order is RTO even when user phrased it as a return/refund.
    if (
        order_result
        and order_result.status == "FOUND"
        and order_result.order
        and order_result.order.get("order_status") == "RTO"
    ):
        rto_passages = [_to_passage(s, retrieved_at) for s in sources if s["source_id"] == "POL-RTO-01"]
        existing_ids = {p.source_id for p in matched}
        for rp in rto_passages:
            if rp.source_id not in existing_ids:
                matched.append(rp)

    # 2. Check for conflicting policy versions (via test flag or explicit message mention)
    conflict_requested = simulate_conflict or bool(
        intent_result.entities.get("mentions_policy_conflict")
    )
    if conflict_requested:
        applicable_conflicts = [
            _to_passage(c, retrieved_at)
            for c in conflict_sources
            if intent_result.intent in c.get("intent_tags", [])
            or intent_result.entities.get("mentions_policy_conflict")
        ]
        # Ensure base POL-RET-01 is also present for side-by-side comparison.
        existing_ids = {p.source_id for p in matched}
        for src in sources:
            if src["source_id"] == "POL-RET-01" and src["source_id"] not in existing_ids:
                matched.append(_to_passage(src, retrieved_at))
        if applicable_conflicts:
            matched.extend(applicable_conflicts)
            return PolicyRetrievalResult(
                coverage_status="CONFLICT",
                passages=matched,
                conflict_details=(
                    "Conflicting return windows found across policy sources: "
                    "POL-RET-01 specifies 7 calendar days while POL-RET-LEGACY-01 specifies 14 calendar days."
                ),
                brand=brand,
                policy_version=version,
                retrieved_at=retrieved_at,
            )

    # 3. No matching passages -> policy is silent
    if not matched:
        return PolicyRetrievalResult(
            coverage_status="SILENT",
            passages=[],
            gaps=[f"No published policy passage found for intent '{intent_result.intent}'."],
            brand=brand,
            policy_version=version,
            retrieved_at=retrieved_at,
        )

    return PolicyRetrievalResult(
        coverage_status="MATCHED",
        passages=matched,
        brand=brand,
        policy_version=version,
        retrieved_at=retrieved_at,
    )
