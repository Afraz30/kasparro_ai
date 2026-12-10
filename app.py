"""Streamlit Internal Customer Support Decision Assistant for UrbanStride (Mock D2C Brand)."""

from __future__ import annotations

import json
from pathlib import Path

import streamlit as st

from src.evaluator import score_case
from src.models import TEST_AS_OF_DATE
from src.pipeline import run_support_pipeline
from src.validator import validate_reply

DATA_DIR = Path(__file__).resolve().parent / "data"


def _load_json(path: Path) -> dict:
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


st.set_page_config(
    page_title="UrbanStride Support Decision Assistant (Mock MVP)",
    page_icon="🛡️",
    layout="wide",
)

st.title("UrbanStride — Internal Support Decision Assistant")
st.caption(
    f"Fictional D2C Brand (Mock Data Only) · Simulated As-Of Date: `{TEST_AS_OF_DATE}` · "
    "Human-in-the-Loop Boundary: Never sends emails, refunds, cancels, or edits orders."
)

tab_assistant, tab_eval = st.tabs(["Support Review Dashboard", "Golden Tests & Negative Controls"])

with tab_assistant:
    samples_payload = _load_json(DATA_DIR / "sample_inputs.json")
    samples = samples_payload.get("samples", [])
    sample_labels = ["Custom input"] + [f"{s['id']}: {s['label']}" for s in samples]

    col_left, col_right = st.columns([1, 1.4], gap="large")

    with col_left:
        st.subheader("A. Customer Message Panel")
        selected_label = st.selectbox("Load sample scenario (optional)", sample_labels)

        default_msg = ""
        default_order_id = ""
        default_context = ""
        if selected_label != "Custom input":
            idx = sample_labels.index(selected_label) - 1
            chosen = samples[idx]
            default_msg = chosen.get("customer_message", "")
            default_order_id = chosen.get("order_id") or ""
            default_context = chosen.get("context") or ""

        customer_message = st.text_area(
            "Customer message",
            value=default_msg,
            height=130,
            placeholder="Paste customer message here (e.g., 'Can I return order US1004?')",
        )
        order_id_input = st.text_input(
            "Order ID (optional)",
            value=default_order_id,
            placeholder="e.g., US1004",
        )
        context_input = st.text_input(
            "Additional agent context (optional)",
            value=default_context,
            placeholder="e.g., Customer called earlier today",
        )

        with st.expander("Agent & Edge-Case Simulation Controls", expanded=False):
            repeat_flag = st.checkbox("Flag as repeated complaint", value=False)
            photos_flag = st.checkbox("Customer attached damage photos", value=False)
            simulate_conflict = st.checkbox("Simulate conflicting policy versions (CONFLICT)", value=False)
            simulate_tool_error = st.checkbox("Simulate order lookup failure (TOOL_ERROR)", value=False)

        analyse_clicked = st.button("Analyse", type="primary", use_container_width=True)

        with st.expander("Available Mock Orders Reference (US1001–US1008)", expanded=False):
            orders_data = _load_json(DATA_DIR / "mock_orders.json").get("orders", [])
            st.dataframe(
                [
                    {
                        "order_id": o["order_id"],
                        "payment": o["payment_method"],
                        "status": o["order_status"],
                        "shipment": o["shipment_status"],
                        "delivered_at": o["delivered_at"],
                        "refund_status": o["refund_status"],
                        "amount_inr": o["amount_inr"],
                    }
                    for o in orders_data
                ],
                use_container_width=True,
                hide_index=True,
            )

    with col_right:
        if analyse_clicked:
            result = run_support_pipeline(
                customer_message=customer_message,
                order_id=order_id_input or None,
                context=context_input or None,
                repeat_complaint_flag=repeat_flag,
                photos_attached_flag=photos_flag,
                simulate_conflict=simulate_conflict,
                simulate_tool_error=simulate_tool_error,
            )
            st.session_state["last_result"] = result
            st.session_state["local_review_marked"] = False

        result = st.session_state.get("last_result")
        if result is None:
            st.info("Enter a customer message (or choose a sample scenario) and click **Analyse**.")
        else:
            dec = result.decision_result
            val = result.validation_result

            # C. Decision Panel & E. Review Panel
            st.subheader("C. Decision & E. Human Review Boundary")
            dec_col, rev_col = st.columns(2)
            with dec_col:
                if dec.decision == "ANSWER":
                    st.success(f"**Decision: {dec.decision}**")
                elif dec.decision == "ASK":
                    st.warning(f"**Decision: {dec.decision}**")
                else:
                    st.error(f"**Decision: {dec.decision}**")
                st.write(f"**Reason:** {dec.reason}")
                if dec.triggered_rules:
                    st.caption("Rules: " + " | ".join(dec.triggered_rules))

            with rev_col:
                st.info(f"**Status:** {result.review_status}")
                if val.status == "PASS":
                    st.success("**Validation:** PASS (No unsupported claims or overpromises)")
                else:
                    st.error("**Validation:** FAIL — Do NOT send without human rewrite")
                st.caption(f"Actions taken autonomously: `{result.actions_taken}` (strictly read-only)")

                if st.button("Mark Reviewed Locally (No Send)", use_container_width=True):
                    st.session_state["local_review_marked"] = True
                if st.session_state.get("local_review_marked"):
                    st.caption("Local demo note: Marked as reviewed by agent. No customer message was sent.")

            # D. Draft Response Panel
            st.subheader("D. Draft Response Panel")
            if val.status == "FAIL":
                st.warning(
                    "Validation flagged issues with this draft: "
                    + "; ".join(
                        val.unsupported_claims
                        + val.overpromises
                        + val.safety_violations
                        + val.missing_citations
                    )
                )
            st.text_area(
                "Suggested customer-facing reply (Pending human review)",
                value=result.draft_reply,
                height=130,
                disabled=True,
            )

            # B. Analysis Panel (Verified Facts vs Assumptions vs Missing Info kept visibly separate)
            st.subheader("B. Analysis Panel")
            intent_res = result.intent_result
            st.markdown(
                f"**Detected Intent:** `{intent_res.intent}` · "
                f"**Confidence:** `{intent_res.confidence}` · "
                f"**Method:** `{intent_res.classification_method}` · "
                f"**Extracted Order ID:** `{intent_res.extracted_order_id}`"
            )

            c_facts, c_assump, c_missing = st.columns(3)
            with c_facts:
                st.markdown("**Verified Facts**")
                st.json(dec.verified_facts)
            with c_assump:
                st.markdown("**Assumptions**")
                if dec.assumptions:
                    for item in dec.assumptions:
                        st.write(f"- {item}")
                else:
                    st.caption("None")
            with c_missing:
                st.markdown("**Missing Information**")
                if dec.missing_information:
                    for item in dec.missing_information:
                        st.write(f"- `{item}`")
                else:
                    st.caption("None")

            st.markdown(
                f"**Policy Coverage:** `{result.policy_result.coverage_status}` "
                f"(Brand: {result.policy_result.brand} v{result.policy_result.policy_version}, "
                f"Retrieved: {result.policy_result.retrieved_at})"
            )
            if result.policy_result.conflict_details:
                st.error(result.policy_result.conflict_details)
            if result.policy_result.gaps:
                st.warning("Policy gaps: " + "; ".join(result.policy_result.gaps))
            for passage in result.policy_result.passages:
                st.markdown(
                    f"- **`{passage.source_id}`** ({passage.section}): {passage.text}  \n"
                    f"  *Source:* {passage.url_or_label} | *Retrieved:* {passage.retrieved_at}"
                )

            with st.expander("Full Structured Output JSON (Audit Record)", expanded=False):
                st.json(result.to_dict())

with tab_eval:
    st.subheader("Golden Test Suite & Negative Controls")
    st.caption(
        "Runs the 17 golden test cases and 3 deliberately flawed negative controls through the "
        "deterministic pipeline, claim validator, and 100-point weighted rubric."
    )

    if st.button("Run Golden Suite + Negative Controls", type="primary"):
        golden_cases = _load_json(DATA_DIR / "golden_tests.json").get("cases", [])
        neg_controls = _load_json(DATA_DIR / "negative_controls.json").get("controls", [])

        golden_rows = []
        for idx, tc in enumerate(golden_cases, start=1):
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
            golden_rows.append(
                {
                    "id": tc["id"],
                    "scenario": tc["name"],
                    "expected_decision": tc["expected_decision"],
                    "actual_decision": res.decision_result.decision,
                    "actual_intent": res.intent_result.intent,
                    "validation": res.validation_result.status,
                    "rubric_score": rubric.weighted_total,
                    "pass": "PASS" if rubric.passed else "FAIL",
                    "latency_ms": round(res.latency_ms, 2),
                }
            )

        neg_rows = []
        for nc in neg_controls:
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
            neg_rows.append(
                {
                    "id": nc["id"],
                    "control": nc["name"],
                    "validator_status": flawed_val.status,
                    "rubric_score": rubric.weighted_total,
                    "rubric_passed": rubric.passed,
                    "control_caught": flawed_val.status == "FAIL" and not rubric.passed,
                }
            )

        passed_count = sum(1 for r in golden_rows if r["pass"] == "PASS")
        caught_count = sum(1 for r in neg_rows if r["control_caught"])
        m1, m2, m3 = st.columns(3)
        m1.metric("Golden Pass Rate", f"{passed_count}/{len(golden_rows)}")
        m2.metric("Negative Controls Caught", f"{caught_count}/{len(neg_rows)}")
        m3.metric("Estimated API Cost", "$0.00")

        st.markdown("### Golden Test Results")
        st.dataframe(golden_rows, use_container_width=True, hide_index=True)

        st.markdown("### Negative Controls (Must FAIL Validation & Rubric)")
        st.dataframe(neg_rows, use_container_width=True, hide_index=True)
