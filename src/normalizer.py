"""Input normalization and explicit order ID extraction."""

from __future__ import annotations

import re

from src.models import NormalizedInput

# Match explicit order IDs like US1004, #US1004, ORD1234, or "order id ABC123"
_EXPLICIT_US_ID_RE = re.compile(r"\b(US\d{3,6})\b", re.IGNORECASE)
_LABELED_ORDER_ID_RE = re.compile(
    r"\border\s*(?:id|number|no\.?|#)\s*[:#-]?\s*([A-Z0-9-]{4,12})\b",
    re.IGNORECASE,
)


def extract_order_id_from_text(text: str) -> str | None:
    """Extract an explicit order ID from customer text without guessing partial matches."""
    us_match = _EXPLICIT_US_ID_RE.search(text)
    if us_match:
        return us_match.group(1).upper()

    labeled_match = _LABELED_ORDER_ID_RE.search(text)
    if labeled_match:
        candidate = labeled_match.group(1).upper()
        # Require at least one digit so plain words are never mistaken for an order ID.
        if any(ch.isdigit() for ch in candidate):
            return candidate
    return None


def normalize_input(
    customer_message: str | None,
    order_id: str | None = None,
    context: str | None = None,
) -> NormalizedInput:
    """Trim whitespace, preserve raw message, and normalize explicit order IDs."""
    raw_msg = "" if customer_message is None else str(customer_message)
    cleaned_msg = " ".join(raw_msg.strip().split())

    cleaned_provided_id: str | None = None
    if order_id is not None and order_id.strip():
        cleaned_provided_id = order_id.strip().lstrip("#").upper()

    extracted_id = extract_order_id_from_text(cleaned_msg) if cleaned_msg else None
    effective_id = cleaned_provided_id or extracted_id
    cleaned_context = " ".join((context or "").strip().split())

    if not cleaned_msg:
        return NormalizedInput(
            raw_message=raw_msg,
            cleaned_message="",
            provided_order_id=cleaned_provided_id,
            extracted_order_id=extracted_id,
            effective_order_id=effective_id,
            context=cleaned_context,
            is_valid=False,
            validation_error="Customer message cannot be empty.",
        )

    return NormalizedInput(
        raw_message=raw_msg,
        cleaned_message=cleaned_msg,
        provided_order_id=cleaned_provided_id,
        extracted_order_id=extracted_id,
        effective_order_id=effective_id,
        context=cleaned_context,
        is_valid=True,
    )
