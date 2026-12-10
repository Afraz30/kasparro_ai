"""Mock order lookup adapter (exact order_id matching only, zero fabrication)."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

from src.models import OrderLookupResult

DEFAULT_ORDERS_PATH = Path(__file__).resolve().parent.parent / "data" / "mock_orders.json"


def load_mock_orders(orders_path: Path = DEFAULT_ORDERS_PATH) -> dict[str, dict[str, Any]]:
    """Load mock orders indexed by uppercase order_id."""
    with orders_path.open("r", encoding="utf-8") as fh:
        payload = json.load(fh)
    return {
        str(order["order_id"]).upper(): order
        for order in payload.get("orders", [])
    }


def lookup_order(
    order_id: str | None,
    simulate_tool_error: bool = False,
    orders_path: Path = DEFAULT_ORDERS_PATH,
    override_orders: dict[str, dict[str, Any]] | None = None,
) -> OrderLookupResult:
    """Look up an exact order_id from the mock JSON store (swappable for Shopify API)."""
    if simulate_tool_error:
        return OrderLookupResult(
            status="TOOL_ERROR",
            queried_order_id=order_id.strip().upper() if order_id else None,
            error_message="Simulated order lookup failure: unable to reach order store.",
        )

    if not order_id or not order_id.strip():
        return OrderLookupResult(
            status="MISSING_ID",
            queried_order_id=None,
        )

    normalized_id = order_id.strip().lstrip("#").upper()

    try:
        orders_map = (
            override_orders
            if override_orders is not None
            else load_mock_orders(orders_path)
        )
    except Exception as exc:  # pragma: no cover - defensive file/JSON error path
        return OrderLookupResult(
            status="TOOL_ERROR",
            queried_order_id=normalized_id,
            error_message=f"Order store read error: {exc}",
        )

    matched = orders_map.get(normalized_id)
    if matched is None:
        return OrderLookupResult(
            status="NOT_FOUND",
            queried_order_id=normalized_id,
        )

    return OrderLookupResult(
        status="FOUND",
        queried_order_id=normalized_id,
        order=copy.deepcopy(matched),
    )
