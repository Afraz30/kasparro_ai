# Loom Walkthrough Script & Checklist (5–7 Minutes)

- **Target length:** 5:30–6:30 minutes (recorded locally via Loom or OBS Studio).
- **Reminder:** Keep mock/fictional UrbanStride banner visible and never claim any live Shopify/email/refund execution.

## Timed Walkthrough Script

| Time | Segment | What to Show & Say |
|---|---|---|
| **0:00–0:40** | **Problem & Safety Boundary** | Open `app.py` (`streamlit run app.py`). Explain the Indian D2C post-purchase support problem (hallucinated return windows, unapproved refunds, COD RTO vs. customer returns) and point to the header: fictional **UrbanStride** mock data, fixed `TEST_AS_OF_DATE`, and strict **`Pending human review`** boundary (`actions_taken: []`). |
| **0:40–1:30** | **Architecture** | Briefly show `docs/architecture.md` or walk through the 7 pipeline stages (`normalizer` → `classifier` → `order_lookup` + `policy_retriever` → `decision_engine` → `reply_generator` → `validator`). Emphasize why deterministic rules—not an LLM—govern eligibility and escalations. |
| **1:30–2:45** | **Normal Run End-to-End** | Select `SAMPLE-01` (`US1004` return inside 7-day window) and click **Analyse**. Point out: `RETURN_REQUEST`, visibly separated **Verified Facts** (`delivered_at: 2026-12-08`, `days_since_delivery: 2`), **Assumptions**, **Missing Info**, exact `POL-RET-01` excerpt + retrieval date, `ANSWER` decision (eligible to *request*, not approved), `PASS` validation, and `Pending human review`. |
| **2:45–4:00** | **Edge Cases (RTO & Policy Silent / Conflict)** | Load `SAMPLE-04` (`US1003` COD RTO return request) → show how it distinguishes courier RTO from a customer return and `ESCALATE`s with `refund_status=UNKNOWN`. Then toggle **Simulate conflicting policy versions** on `US1004` (or load `SAMPLE-07` exact ETA) → show `CONFLICT` / `SILENT` detection and `ESCALATE`. |
| **4:00–5:00** | **Validator & Negative Controls** | Switch to the **Golden Tests & Negative Controls** tab in Streamlit and click **Run Golden Suite + Negative Controls**. Highlight `N01` (invented 15-day window), `N02` (instant refund promise), and `N03` (card/OTP request) all showing `FAIL` in the validator and rubric. |
| **5:00–6:00** | **Failure, Fix & 3-Run Regression** | Show `docs/failure_analysis.md` and run `python tests/run_golden_tests.py` + `python -m pytest -v` in the terminal. Explain the real `T07`/`T08`/`T13` failures caught on the initial run (`14/17`) and how fixing the COD general-policy regex, 48h fixture date alignment, and `ASK` citation exemption brought all 3 runs to `17/17` (`100%` decision stability, `99.82/100` avg rubric, `$0.00` cost). |
| **6:00–6:30** | **Iteration, Prompts & Limitations** | Briefly show `data/policy.json`, `docs/intent_document.md`, and mention your AI coding-agent session workflow + honest limitations (regex intent rules vs. LLM phrasing flexibility) and next step (swapping `order_lookup.py` for a read-only Shopify adapter). |

## Pre-Recording Checklist
- [ ] Start Streamlit app cleanly: `python -m streamlit run app.py`
- [ ] Verify terminal shows `28 passed` for `python -m pytest -v`
- [ ] Verify `results/validation_record.md` is up to date
- [ ] Add recorded Loom URL and AI coding-agent session link into `README.md` before final ZIP/repo share
