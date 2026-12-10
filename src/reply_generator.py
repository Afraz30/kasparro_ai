"""Policy- and order-grounded reply draft generator (template-first, zero hallucination)."""

from __future__ import annotations

from src.models import (
    DecisionResult,
    IntentResult,
    OrderLookupResult,
    PolicyRetrievalResult,
)


def _format_citations(policy_result: PolicyRetrievalResult) -> str:
    if not policy_result.passages:
        return "Policy basis: No matching UrbanStride policy rule found (escalated for human review)."
    ids = ", ".join(p.source_id for p in policy_result.passages)
    return f"Policy reference: {ids} ({policy_result.brand} snapshot v{policy_result.policy_version}, retrieved {policy_result.retrieved_at})."


def generate_reply(
    intent_result: IntentResult,
    policy_result: PolicyRetrievalResult,
    order_result: OrderLookupResult,
    decision_result: DecisionResult,
) -> str:
    """Generate a concise, empathetic, evidence-grounded reply draft for human review."""
    facts = decision_result.verified_facts
    order_id = facts.get("order_id") or order_result.queried_order_id or "your order"
    citations = _format_citations(policy_result)
    intent = intent_result.intent

    # 1. Mandatory escalations
    if decision_result.mandatory_escalation_triggered:
        return (
            f"Thank you for reaching out to UrbanStride, and I am truly sorry for the trouble you have experienced"
            f"{f' regarding order {order_id}' if facts.get('order_verified') else ''}. "
            "I am escalating your message to a senior support specialist for priority human review right away so they can look into this carefully and follow up with you directly. "
            f"({citations})"
        )

    # 2. Policy conflict
    if "conflicting_policy" in decision_result.edge_cases_triggered:
        return (
            "Thank you for checking with us. Our policy records currently show conflicting return-window rules across two passages "
            "(7 calendar days in POL-RET-01 vs. 14 calendar days in POL-RET-LEGACY-01). "
            "Rather than guessing which rule applies, I have flagged this conflict and escalated your request to a human specialist to confirm the applicable policy for you. "
            f"({citations})"
        )

    # 3. Lookup tool error
    if "lookup_tool_error" in decision_result.edge_cases_triggered:
        return (
            f"Thank you for contacting UrbanStride. We could not verify order {order_id} right now due to a temporary order-lookup system issue. "
            "I have escalated your request to a support specialist to verify your order details manually and get back to you. "
            f"({citations})"
        )

    # 4. Policy silent
    if "policy_silent" in decision_result.edge_cases_triggered:
        return (
            f"Thank you for reaching out{f' about order {order_id}' if facts.get('order_verified') else ''}. "
            "Our published store policy does not specify a rule or guaranteed timeline for this request, so I will not guess. "
            "I have escalated your message to a human support specialist who can review and follow up with accurate details. "
            f"({citations})"
        )

    # 5. Status mismatch
    if "status_mismatch" in decision_result.edge_cases_triggered:
        order_status = facts.get("order_status")
        if order_status == "DELIVERED" and intent_result.entities.get("non_delivery_claim"):
            return (
                f"I am sorry to hear you have not received order {order_id}. "
                f"Our verified tracking record shows order {order_id} was marked DELIVERED on {facts.get('delivered_at')} "
                f"(status: {facts.get('latest_tracking_status')}). Because this conflicts with your non-delivery report, "
                "I have escalated your case to our support team to investigate with the courier and assist you further. "
                f"({citations})"
            )
        if order_status == "RTO":
            return (
                f"Thank you for checking on order {order_id}. "
                f"Our records show order {order_id} is currently in RTO (Return to Origin, initiated on {facts.get('rto_initiated_at')}, "
                f"latest status: {facts.get('latest_tracking_status')}). An RTO is a courier-initiated return of an undelivered COD shipment to our warehouse, "
                "which is separate from a customer-initiated post-delivery return, so a standard return request does not apply. "
                f"Because the refund status is currently recorded as {facts.get('refund_status')}, I have escalated this to our support team to review and update you. "
                f"({citations})"
            )
        return (
            f"Thank you for contacting us about order {order_id}. "
            f"Our verified records show the order status is currently {order_status} ({facts.get('latest_tracking_status')}), "
            "so a post-delivery return or exchange cannot be processed at this stage. I have routed your message to a human specialist to review your options. "
            f"({citations})"
        )

    # 6. Missing order ID / Order not found
    if decision_result.decision == "ASK" and "order_not_found" in decision_result.edge_cases_triggered:
        if order_result.status == "NOT_FOUND":
            return (
                f"Thank you for reaching out to UrbanStride. I could not find an order matching '{order_result.queried_order_id}' in our records. "
                "Could you please double-check and share your exact order ID (for example, US1004) so I can check your order accurately?"
            )
        return (
            "Thank you for contacting UrbanStride. To check your order details and assist you accurately, "
            "could you please share your order ID (for example, US1004)?"
        )

    # 7. Unclear intent ASK
    if decision_result.decision == "ASK" and intent_result.confidence < 0.5:
        return (
            "Thank you for contacting UrbanStride. Could you please share a little more detail about how we can help "
            "(such as tracking, return, exchange, cancellation, or refund) along with your order ID if applicable?"
        )

    # 8. Ineligible requests (outside window / personalised)
    if "ineligible_request" in decision_result.edge_cases_triggered:
        if "RULE-08A" in decision_result.triggered_rules or "RULE-08D" in decision_result.triggered_rules:
            return (
                f"Thank you for reaching out regarding order {order_id}. "
                "Under UrbanStride policy, personalised or customised items are non-returnable and non-exchangeable, so I cannot approve a return or exchange automatically. "
                "I have escalated your request to our support team so a human specialist can review whether any exception is possible. "
                f"({citations})"
            )
        if intent == "DAMAGED_ITEM":
            return (
                f"I am sorry to hear about the issue with order {order_id}. "
                f"Verified order records show it was delivered on {facts.get('delivered_at')} ({facts.get('days_since_delivery')} days ago), "
                "which is outside our standard 48-hour damaged-item reporting window. I have escalated your case to a human specialist for review. "
                f"({citations})"
            )
        return (
            f"Thank you for reaching out about order {order_id}. "
            f"Verified records show it was delivered on {facts.get('delivered_at')} ({facts.get('days_since_delivery')} days ago), "
            "which is outside our 7-calendar-day window for standard return or exchange requests. "
            "I cannot grant an exception automatically, so I have escalated your request to a human specialist to review and respond. "
            f"({citations})"
        )

    # 9. Intent-specific grounded responses
    if intent == "ORDER_TRACKING":
        return (
            f"Thank you for checking on order {order_id}. "
            f"Your order ({facts.get('item_name')}) currently has status {facts.get('order_status')}: "
            f"{facts.get('latest_tracking_status')} (last updated on {facts.get('tracking_last_updated_at')}). "
            "A verified delivery date is not currently listed in courier tracking, and our team can assist further if tracking does not update. "
            f"({citations})"
        )

    if intent == "DELIVERY_FAILED_NDR":
        return (
            f"Thank you for reaching out about COD order {order_id}. "
            f"Our records show a failed delivery attempt (NDR) on {facts.get('failed_attempt_at')} "
            f"(attempt count: {facts.get('attempt_count')}; status: {facts.get('latest_tracking_status')}). "
            "A confirmed next-attempt date is not currently available in tracking. "
            "Please reply to confirm your delivery address and availability so our team can coordinate with the courier. "
            f"({citations})"
        )

    if intent == "RTO_STATUS":
        return (
            f"Thank you for checking on COD order {order_id}. "
            f"Your order is currently in RTO (Return to Origin), initiated on {facts.get('rto_initiated_at')}, "
            f"with latest status: {facts.get('latest_tracking_status')}. "
            "Please note that an RTO is a courier-initiated return of an undelivered shipment to our warehouse and is separate from a customer-initiated return. "
            f"Current refund status on file is {facts.get('refund_status')}. "
            f"({citations})"
        )

    if intent == "RETURN_REQUEST":
        return (
            f"Thank you for reaching out about order {order_id} ({facts.get('item_name')}). "
            f"Verified records show it was delivered on {facts.get('delivered_at')} ({facts.get('days_since_delivery')} days ago), "
            "so it is within our 7-calendar-day window to submit a return request (for unused, unpersonalised items). "
            "Please note that eligibility to request a return is not final approval; once returned and approved after quality inspection, refunds take 5 to 7 business days to reflect. "
            "Our team will review and share the next pickup steps with you. "
            f"({citations})"
        )

    if intent == "EXCHANGE_REQUEST":
        req_size = intent_result.entities.get("requested_size")
        if decision_result.decision == "ASK":
            return (
                f"Thank you for contacting us about order {order_id} ({facts.get('item_name')}). "
                f"Delivered on {facts.get('delivered_at')} ({facts.get('days_since_delivery')} days ago), your order is within the 7-calendar-day exchange request window. "
                "Could you please share the replacement size you would like? Please note that exchanges are subject to stock availability once verified. "
                f"({citations})"
            )
        return (
            f"Thank you for contacting us about exchanging order {order_id} ({facts.get('item_name')}) to size {req_size}. "
            f"Delivered on {facts.get('delivered_at')} ({facts.get('days_since_delivery')} days ago), your order is within our 7-calendar-day exchange window. "
            "Please note that exchange requests are subject to stock availability and verification by our support team before confirmation. "
            f"({citations})"
        )

    if intent == "DAMAGED_ITEM":
        if decision_result.decision == "ASK":
            return (
                f"I am sorry to hear your item in order {order_id} arrived damaged. "
                "Under our policy, damaged-item reports must be submitted within 48 hours of delivery with clear photographs of the item and packaging. "
                "Could you please share clear photos so our support team can review your case? (Replacements or refunds are subject to verification.) "
                f"({citations})"
            )
        return (
            f"I am sorry to hear your item in order {order_id} arrived damaged. "
            "Thank you for providing photos. I have escalated your report for human verification within our 48-hour damaged-item review process; "
            "our team will confirm the verified next step after inspection. "
            f"({citations})"
        )

    if intent == "CANCELLATION":
        if decision_result.decision == "ANSWER":
            if facts.get("order_status") == "CANCELLED":
                return (
                    f"Thank you for checking on order {order_id}. "
                    f"Verified records confirm this order was not shipped (shipment status: {facts.get('shipment_status')}) "
                    f"and is already recorded as CANCELLED as of {facts.get('cancelled_at')}. "
                    f"Current refund status on file is {facts.get('refund_status')}. "
                    f"({citations})"
                )
            return (
                f"Thank you for reaching out about order {order_id}. "
                f"Verified records show shipment status is {facts.get('shipment_status')}, so your order is eligible for a pre-shipment cancellation request, "
                "which our support team will process upon review. "
                f"({citations})"
            )
        return (
            f"Thank you for reaching out to cancel order {order_id}. "
            f"Verified records show your order has already shipped (shipment status: {facts.get('shipment_status')}, "
            f"latest status: {facts.get('latest_tracking_status')}). "
            "Under UrbanStride policy, post-shipment cancellation is not guaranteed, so I have escalated this to a human specialist to check courier interception options. "
            f"({citations})"
        )

    if intent == "REFUND_STATUS":
        if intent_result.entities.get("is_general_policy_question"):
            return (
                "For approved Cash on Delivery (COD) returns, refunds are processed via bank transfer through our official verification payout link "
                "after the returned item is received and passes quality inspection (typically 5 to 7 business days after approval). "
                "Please note UrbanStride support will never ask for your card number, CVV, OTP, or password. "
                f"({citations})"
            )
        refund_status = facts.get("refund_status")
        if refund_status == "PROCESSED":
            return (
                f"Thank you for checking on order {order_id}. "
                f"Verified records confirm your refund of INR {facts.get('amount_inr')} ({facts.get('payment_method')}) "
                f"has been PROCESSED via {facts.get('refund_method')} on {facts.get('refund_processed_at')}. "
                f"({citations})"
            )
        if decision_result.decision == "ESCALATE":
            return (
                f"Thank you for checking on order {order_id}. "
                f"Our records currently list the refund status as {refund_status}, so I have escalated this to our support team to verify and update you accurately. "
                f"({citations})"
            )
        return (
            f"Thank you for checking on order {order_id}. "
            f"Verified records show your refund status is currently {refund_status} (order status: {facts.get('order_status')}). "
            "Under UrbanStride policy, refunds are initiated only after a returned item is received and approved after inspection, taking 5 to 7 business days after approval. "
            f"({citations})"
        )

    if intent == "PAYMENT_ISSUE":
        return (
            f"Thank you for reporting a payment concern{f' for order {order_id}' if facts.get('order_verified') else ''}. "
            "I have escalated this to our payments verification team for review. "
            "Please do not share full card numbers, CVV, OTPs, or passwords; sharing only your order ID or transaction reference is sufficient. "
            f"({citations})"
        )

    return (
        "Thank you for contacting UrbanStride. I have escalated your message to a human support specialist for review. "
        f"({citations})"
    )
