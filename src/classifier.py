"""Deterministic 10-intent classifier, entity extractor, and escalation-signal detector."""

from __future__ import annotations

import re

from src.models import HIGH_VALUE_THRESHOLD_INR, IntentResult, NormalizedInput

# Ordered regex rules per intent with weights for transparent scoring.
_INTENT_PATTERNS: dict[str, list[tuple[re.Pattern[str], float]]] = {
    "RTO_STATUS": [
        (re.compile(r"\brto\b", re.I), 3.0),
        (re.compile(r"return\s+to\s+origin", re.I), 3.0),
        (re.compile(r"returning\s+to\s+(?:seller|warehouse|origin)", re.I), 2.5),
    ],
    "DELIVERY_FAILED_NDR": [
        (re.compile(r"\bndr\b", re.I), 3.0),
        (re.compile(r"delivery\s+failed|failed\s+delivery|missed\s+delivery", re.I), 3.0),
        (re.compile(r"delivery\s+attempt|customer\s+unavailable|reattempt", re.I), 2.2),
    ],
    "DAMAGED_ITEM": [
        (re.compile(r"\bdamaged\b|\bbroken\b|\bdefective\b|\bcracked\b|\btorn\b", re.I), 3.0),
        (re.compile(r"wrong\s+(?:item|product|shoe|size\s+sent)", re.I), 2.5),
        (re.compile(r"sole\s+snapped|manufacturing\s+defect", re.I), 2.5),
    ],
    "EXCHANGE_REQUEST": [
        (re.compile(r"\bexchange\b|\bswap\b", re.I), 3.0),
        (re.compile(r"different\s+size|another\s+size|change\s+size|size\s+replacement", re.I), 2.5),
    ],
    "CANCELLATION": [
        (re.compile(r"\bcancel\b|\bcancellation\b|\bcancelled\b", re.I), 3.0),
        (re.compile(r"stop\s+(?:the\s+)?(?:order|shipment|delivery)", re.I), 2.5),
    ],
    "PAYMENT_ISSUE": [
        (re.compile(r"charged\s+twice|double\s+charge|duplicate\s+charge", re.I), 3.0),
        (re.compile(r"payment\s+(?:failed|deducted|debited|stuck|issue)", re.I), 3.0),
        (re.compile(r"money\s+deducted.*(?:no\s+order|order\s+failed)", re.I), 2.5),
    ],
    "REFUND_STATUS": [
        (re.compile(r"\brefund\b|\bmoney\s+back\b|\bpayout\b", re.I), 2.8),
        (re.compile(r"cod\s+refund|prepaid\s+refund|when\s+will\s+i\s+get\s+my\s+money", re.I), 2.8),
    ],
    "RETURN_REQUEST": [
        (re.compile(r"\breturn\b|\bsend\s+(?:it\s+)?back\b", re.I), 2.4),
        (re.compile(r"doesn['’]?t\s+fit|don['’]?t\s+fit|too\s+(?:small|tight|big|loose)", re.I), 2.2),
    ],
    "ORDER_TRACKING": [
        (re.compile(r"where\s+is\s+my\s+order|\btrack(?:ing)?\b|\bdelivery\s+status\b", re.I), 2.6),
        (re.compile(r"marked\s+delivered|says\s+delivered|never\s+received|not\s+delivered", re.I), 2.6),
        (re.compile(r"\beta\b|exact\s+delivery\s+date|when\s+will\s+(?:it|my\s+order)\s+arrive", re.I), 2.4),
        (re.compile(r"order\s+status|in\s+transit", re.I), 2.0),
    ],
    "OTHER_OR_COMPLAINT": [
        (re.compile(r"\bcomplaint\b|\blegal\b|\bchargeback\b|\bwarranty\b|\brepair\b", re.I), 1.8),
        (re.compile(r"international\s+shipping|gift\s+card|store\s+credit", re.I), 2.2),
    ],
}

_ESCALATION_PATTERNS: dict[str, re.Pattern[str]] = {
    "legal_or_chargeback": re.compile(
        r"\blegal\b|\blawyer\b|consumer\s+(?:court|forum)|\bsue\b|legal\s+notice|"
        r"\bchargeback\b|bank\s+dispute|file\s+a\s+case|\bpolice\b",
        re.I,
    ),
    "health_or_safety": re.compile(
        r"\binjur(?:y|ed)\b|\bsprain\b|\brash\b|\ballerg(?:y|ic)\b|\bbleeding\b|"
        r"\bhurt\b|\bunsafe\b|\bsafety\b|\bhospital\b|\bmedical\b|\bburn\b|\btoxic\b",
        re.I,
    ),
    "abusive_or_distressed": re.compile(
        r"\bidiot\b|\bscam(?:mer)?\b|\bcheaters?\b|\buseless\b|\bpathetic\b|"
        r"\bharass\w*\b|\bfurious\b|\bdisgusted\b|\bstupid\b|\bdesperate\b|\bpanicking\b",
        re.I,
    ),
    "repeated_complaint": re.compile(
        r"(?:second|third|fourth|2nd|3rd|4th|multiple)\s+time|"
        r"again\s+and\s+again|still\s+no\s+(?:reply|response|help)|"
        r"already\s+(?:emailed|contacted|complained)|repeated\s+complaint",
        re.I,
    ),
}

_SILENT_TOPIC_PATTERNS: dict[str, re.Pattern[str]] = {
    "shipping_eta": re.compile(
        r"\beta\b|exact\s+delivery\s+(?:date|time)|guarantee\w*\s+.*delivery\s+date|"
        r"time\s+slot|arrive\s+by\s+tomorrow|how\s+many\s+days\s+to\s+deliver",
        re.I,
    ),
    "rto_refund_timeline": re.compile(
        r"rto\s+refund\s+(?:timeline|time|days)|when\s+will\s+(?:my\s+)?rto\s+refund",
        re.I,
    ),
    "warranty_repair": re.compile(
        r"\bwarranty\b|\brepair\b|sole\s+repair|6\s+months\s+later",
        re.I,
    ),
    "international_shipping": re.compile(
        r"international\s+shipping|ship\s+to\s+(?:usa|uk|dubai|singapore|abroad)",
        re.I,
    ),
    "gift_card_expiry": re.compile(
        r"gift\s+card\s+expir|store\s+credit\s+conversion",
        re.I,
    ),
}

_SIZE_RE = re.compile(r"\b(?:UK|US|EU)?\s*(?:size\s*)?([4-9]|1[0-3])\b", re.I)
_AMOUNT_RE = re.compile(r"(?:₹|rs\.?|inr)\s*([\d,]+)", re.I)
_NON_DELIVERY_RE = re.compile(
    r"never\s+received|didn['’]?t\s+receive|did\s+not\s+receive|"
    r"haven['’]?t\s+received|not\s+received|not\s+delivered",
    re.I,
)
_PERSONALISED_RE = re.compile(
    r"personali[sz]ed|customi[sz]ed|monogrammed|engraved",
    re.I,
)
_PHOTOS_RE = re.compile(
    r"photo(?:s)?\s+attached|attached\s+(?:the\s+)?photo|image\s+attached|"
    r"picture(?:s)?\s+attached|here\s+(?:is|are)\s+(?:the\s+)?photo",
    re.I,
)
_GENERAL_POLICY_METHOD_RE = re.compile(
    r"(?:how\s+(?:will|do|are)\s+.*refund.*(?:cod|cash\s+on\s+delivery)|"
    r"(?:cod|cash\s+on\s+delivery)\s+refund\s+(?:method|process|work)|"
    r"refund\s+(?:method|process)\s+(?:for|if)\s+.*(?:cod|cash\s+on\s+delivery))",
    re.I,
)
_CONFLICT_MENTION_RE = re.compile(
    r"7\s+days.*14\s+days|14\s+days.*7\s+days|two\s+different\s+(?:return\s+)?(?:rules|policies|windows)",
    re.I,
)
_INTENTS_REQUIRING_ORDER_ID = {
    "ORDER_TRACKING",
    "DELIVERY_FAILED_NDR",
    "RTO_STATUS",
    "RETURN_REQUEST",
    "EXCHANGE_REQUEST",
    "REFUND_STATUS",
    "DAMAGED_ITEM",
    "CANCELLATION",
}


def _detect_high_value_in_text(text: str) -> int | None:
    for match in _AMOUNT_RE.finditer(text):
        raw_digits = match.group(1).replace(",", "")
        if raw_digits.isdigit():
            val = int(raw_digits)
            if val > HIGH_VALUE_THRESHOLD_INR:
                return val
    return None


def classify_intent(
    normalized: NormalizedInput,
    repeat_complaint_flag: bool = False,
    photos_attached_flag: bool = False,
) -> IntentResult:
    """Classify customer intent, extract entities, and list missing info/escalation flags."""
    text = normalized.cleaned_message
    combined_for_signals = f"{text} {normalized.context}".strip()

    scores: dict[str, float] = {}
    for intent, rules in _INTENT_PATTERNS.items():
        total = 0.0
        for pattern, weight in rules:
            if pattern.search(text):
                total += weight
        if total > 0:
            scores[intent] = total

    escalation_signals: list[str] = []
    for signal_name, pattern in _ESCALATION_PATTERNS.items():
        if pattern.search(combined_for_signals):
            escalation_signals.append(signal_name)

    if repeat_complaint_flag and "repeated_complaint" not in escalation_signals:
        escalation_signals.append("repeated_complaint")

    high_value_inr = _detect_high_value_in_text(combined_for_signals)
    if high_value_inr is not None:
        escalation_signals.append("high_value_order")

    silent_topics = [
        topic for topic, pat in _SILENT_TOPIC_PATTERNS.items() if pat.search(text)
    ]

    if not scores:
        if any(
            s in escalation_signals
            for s in ("legal_or_chargeback", "health_or_safety", "abusive_or_distressed")
        ):
            primary_intent = "OTHER_OR_COMPLAINT"
            confidence = 0.85
        else:
            primary_intent = "OTHER_OR_COMPLAINT"
            confidence = 0.35
        ambiguous_intents: list[str] = []
    else:
        ranked = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
        primary_intent, top_score = ranked[0]
        # Disambiguate when RTO and RETURN both appear: RTO takes priority.
        if "RTO_STATUS" in scores and "RETURN_REQUEST" in scores:
            primary_intent = "RTO_STATUS"
            top_score = scores["RTO_STATUS"]
        # Disambiguate DAMAGED_ITEM vs RETURN_REQUEST/EXCHANGE_REQUEST: damaged takes priority.
        elif "DAMAGED_ITEM" in scores and primary_intent in ("RETURN_REQUEST", "EXCHANGE_REQUEST"):
            primary_intent = "DAMAGED_ITEM"
            top_score = scores["DAMAGED_ITEM"]
        # Disambiguate REFUND_STATUS when legal/chargeback also mentions refund.
        elif "REFUND_STATUS" in scores and primary_intent == "OTHER_OR_COMPLAINT":
            primary_intent = "REFUND_STATUS"
            top_score = scores["REFUND_STATUS"]

        total_score = sum(scores.values())
        confidence = round(min(0.98, 0.55 + (top_score / max(total_score, 1.0)) * 0.43), 2)
        ambiguous_intents = [
            intent for intent, sc in ranked[1:] if top_score - sc <= 0.3 and intent != primary_intent
        ]

    # Extract domain entities
    size_match = _SIZE_RE.search(text) if primary_intent == "EXCHANGE_REQUEST" else None
    requested_size = size_match.group(0).strip() if size_match else None
    is_general_cod_method = bool(
        primary_intent == "REFUND_STATUS"
        and _GENERAL_POLICY_METHOD_RE.search(text)
        and normalized.effective_order_id is None
    )

    entities = {
        "order_id": normalized.effective_order_id,
        "requested_size": requested_size,
        "non_delivery_claim": bool(_NON_DELIVERY_RE.search(text)),
        "personalised_mentioned": bool(_PERSONALISED_RE.search(text)),
        "photos_provided": bool(photos_attached_flag or _PHOTOS_RE.search(text)),
        "mentions_customer_return": bool(re.search(r"\breturn\b", text, re.I)),
        "mentions_policy_conflict": bool(_CONFLICT_MENTION_RE.search(text)),
        "is_general_policy_question": is_general_cod_method,
        "high_value_mentioned_inr": high_value_inr,
    }

    missing_info: list[str] = []
    if (
        primary_intent in _INTENTS_REQUIRING_ORDER_ID
        and not normalized.effective_order_id
        and not is_general_cod_method
    ):
        missing_info.append("order_id")

    if primary_intent == "EXCHANGE_REQUEST" and not requested_size:
        missing_info.append("requested_size")

    if primary_intent == "DAMAGED_ITEM" and not entities["photos_provided"]:
        missing_info.append("damage_photos")

    if primary_intent == "PAYMENT_ISSUE" and not normalized.effective_order_id:
        missing_info.append("transaction_or_order_reference")

    return IntentResult(
        intent=primary_intent,
        confidence=confidence,
        classification_method="deterministic_rule_scorer",
        extracted_order_id=normalized.extracted_order_id,
        entities=entities,
        missing_information=missing_info,
        escalation_signals=escalation_signals,
        silent_topics=silent_topics,
        ambiguous_intents=ambiguous_intents,
    )
