# UrbanStride D2C Support & Returns Decision Assistant (MVP)

> **Fictional Data Disclaimer:** **UrbanStride** is a fictional Indian D2C footwear brand created solely for the Kasparro AI Product Manager Intern assignment. All policies in `data/policy.json` and all 8 orders (`US1001`–`US1008`) in `data/mock_orders.json` are synthetic mock data (`is_mock: true`). This system **never** sends emails/messages, processes refunds, cancels orders, or modifies order records—every output remains `Pending human review`.

## 1. Quick Start (100% Free & Local)

- **Tested Environment:** Python `3.12.4`, `streamlit>=1.31.0`, `pytest>=8.0.0`, zero paid APIs, zero external databases.

```powershell
# 1) Create & activate virtual environment (optional if packages already installed globally)
python -m venv .venv
.venv\Scripts\Activate.ps1

# 2) Install dependencies
pip install -r requirements.txt

# 3) Run the Streamlit internal support dashboard
python -m streamlit run app.py

# 4) Run automated unit, edge-case, golden, and negative-control tests
python -m pytest -v

# 5) Run the 3-run repeatability & rubric evaluation suite
python tests/run_golden_tests.py
```

## 2. Project Structure & Module Responsibilities

| Path | Purpose |
|---|---|
| `app.py` | Streamlit 2-tab internal support dashboard (`Pending human review` boundary + in-UI test runner) |
| `src/models.py` | Typed dataclasses, constants (`TEST_AS_OF_DATE = "2026-12-10"`, `HIGH_VALUE_THRESHOLD_INR = 10000`) |
| `src/normalizer.py` | Message trimming, empty-input rejection, explicit Order ID extraction without guessing |
| `src/classifier.py` | Deterministic 10-intent classifier, entity & missing-info extraction, mandatory escalation signals |
| `src/order_lookup.py` | Exact-ID mock order lookup (`FOUND`, `NOT_FOUND`, `MISSING_ID`, `TOOL_ERROR`) |
| `src/policy_retriever.py` | Exact policy passage lookup with `MATCHED`, `SILENT`, and `CONFLICT` detection |
| `src/decision_engine.py` | Priority-ordered deterministic `ANSWER` / `ASK` / `ESCALATE` engine |
| `src/reply_generator.py` | Grounded, empathetic reply drafts citing `source_id` and verified order facts only |
| `src/validator.py` | Post-draft claim, timeline, promise, PII-safety, and citation validator |
| `src/evaluator.py` | 100-point weighted rubric scorer (`30% / 25% / 20% / 15% / 10%`) |
| `data/policy.json` | Fictional UrbanStride policy snapshot (`v1.0`, retrieved `2026-12-10`) + conflict test passage |
| `data/mock_orders.json` | 8 mock orders (`US1001`–`US1008`) covering all required D2C lifecycle states |
| `data/sample_inputs.json` | 11 standalone sample inputs for quick UI/manual testing |
| `data/golden_tests.json` | 17 golden test scenarios (`T01`–`T17`) |
| `data/negative_controls.json` | 3 deliberately flawed drafts (`N01`–`N03`) that must fail validation and rubric |
| `results/` | Generated 3-run JSON outputs (`run_1.json`–`run_3.json`), summary JSON, and `validation_record.md` |
| `docs/` | `intent_document.md` (≤ 2 pages), `architecture.md`, `failure_analysis.md`, `loom_walkthrough.md` |

## 3. Policy Snapshot & Mock Order Fixtures

- **Policy Snapshot:** `UrbanStride` (`fictional: true`), Version `1.0`, Retrieved `2026-12-10`, Source label: `UrbanStride fictional policy snapshot (assignment-created)`.
- **Fixed Evaluation Date:** `TEST_AS_OF_DATE = "2026-12-10"` (used for deterministic 7-day return and 48-hour damage window checks).
- **Mock Orders (`data/mock_orders.json`):**
  - `US1001`: `PREPAID` · `IN_TRANSIT` (shipped `2026-12-07`, no delivery date)
  - `US1002`: `COD` · `NDR` (failed attempt `2026-12-09`, `attempt_count=1`, `next_attempt_at=null`)
  - `US1003`: `COD` · `RTO` (RTO initiated `2026-12-07`, `refund_status=UNKNOWN`)
  - `US1004`: `PREPAID` · `DELIVERED` (`2026-12-08`, 2 days ago — inside 7-day return & 48h damage windows)
  - `US1005`: `PREPAID` · `DELIVERED` (`2026-11-28`, 12 days ago — outside 7-day return & 48h damage windows)
  - `US1006`: `COD` · `REFUNDED` (`refund_status=PROCESSED`, `BANK_TRANSFER`, `2026-12-05`)
  - `US1007`: `PREPAID` · `CANCELLED` (`shipment_status=NOT_SHIPPED`, cancelled `2026-12-08`)
  - `US1008`: `PREPAID` · `IN_TRANSIT` (`shipment_status=SHIPPED` — post-shipment cancellation scenario)

## 4. Test & Three-Run Repeatability Summary

- **Pytest (`python -m pytest -v`):** `28 passed` (`0 failed`) covering unit tests, all 5 edge cases, all 5 mandatory escalation triggers, 17 golden scenarios (`T01`–`T17`), and 3 negative controls (`N01`–`N03`).
- **3-Run Repeatability (`python tests/run_golden_tests.py`, see [results/validation_record.md](results/validation_record.md)):**
  - **Pass Rate:** `17/17 (100.0%)` across Run 1, Run 2, and Run 3
  - **Decision Stability:** `100.0%` (`17/17` identical decisions across all 3 runs)
  - **Average Rubric Score:** `99.82 / 100`
  - **Negative Controls Caught:** `3/3` (`N01`, `N02`, `N03` all failed validator and rubric)
  - **Average Latency:** `~1.1–1.2 ms` per case · **Estimated Cost:** `$0.00`
- **Documented Failure & Fix:** Initial run scored `14/17 (82.35%)` due to failures on `T07`, `T08`, and `T13`. Root causes, fixes, and regression verification are recorded in [docs/failure_analysis.md](docs/failure_analysis.md).

## 5. Known Limitations & Honest Scope Notes
- **Deterministic Rules vs. LLM:** Intent classification and reply drafting are 100% deterministic (no Ollama or hosted LLM API required), which guarantees stability and zero cost at the trade-off of narrower tolerance for unseen phrasing or typos.
- **Evaluator Scope:** `src/evaluator.py` implements deterministic rule-based rubric scoring rather than an LLM judge (the PDF's optional LLM-judge bonus would require a local Ollama model or hosted LLM API).
- **Illustrative Assumptions:** High-value escalation threshold (`> ₹10,000`) and fixed `TEST_AS_OF_DATE` (`2026-12-10`) are documented assignment assumptions.

## 6. Submission Links
- **Loom Walkthrough Script / Checklist:** [docs/loom_walkthrough.md](docs/loom_walkthrough.md)
- **Loom Recording URL:** `<ADD_YOUR_LOOM_OR_VIDEO_LINK_HERE>`
- **Coding-Agent Session Link:** `<ADD_SESSION_REFERENCE_IF_APPLICABLE>`
