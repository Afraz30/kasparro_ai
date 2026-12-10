# Architecture & Design Documentation

## 1. Overview
The **UrbanStride Support Decision Assistant** is a deterministic, local, zero-cost Python + Streamlit MVP designed around safety, auditability, and human-in-the-loop control. Rather than allowing a generative model to decide return eligibility, refund approval, or order state, deterministic Python rules serve as the authority for decisions and claim validation.

## 2. System Pipeline
```text
Customer Message + Optional Order ID + Optional Context
        │
        ▼
1. Input Normalizer (src/normalizer.py)
   - Trims whitespace, rejects empty messages, extracts explicit Order IDs without guessing
        │
        ▼
2. Intent Classifier (src/classifier.py)
   - Weighted regex rule scorer across 10 intents
   - Extracts entities (requested_size, non_delivery_claim, photos_provided, etc.)
   - Detects mandatory escalation signals & policy-silent topics
        │
        ├───────────────────────────────┐
        ▼                               ▼
3. Mock Order Lookup              4. Policy Retriever
   (src/order_lookup.py)             (src/policy_retriever.py)
   - Exact ID lookup in JSON         - Exact atomic passages from data/policy.json
   - FOUND / NOT_FOUND /             - Includes source_id, label, retrieved_at
     MISSING_ID / TOOL_ERROR         - Detects SILENT and CONFLICT states
        │                               │
        └───────────────┬───────────────┘
                        ▼
5. Deterministic Decision Engine (src/decision_engine.py)
   - Priority: Mandatory Escalation -> Policy Conflict -> Tool Error -> Policy Silent
     -> Status Mismatch -> Missing/Not-Found ID -> Low Confidence -> Intent Rules
   - Outputs ANSWER / ASK / ESCALATE + separated verified_facts, assumptions, missing_information
                        │
                        ▼
6. Grounded Reply Generator (src/reply_generator.py)
   - Slot-filled templates using ONLY verified_facts and retrieved policy excerpts
                        │
                        ▼
7. Claim & Safety Validator (src/validator.py)
   - Checks fabricated timelines, prohibited promises, card/OTP/password requests,
     order-status consistency, citations, and mandatory escalation alignment
                        │
                        ▼
8. Streamlit Review UI (app.py) — Status: Pending human review (actions_taken = [])
```

## 3. Module Responsibilities
- `src/models.py`: Typed dataclasses, constants (`TEST_AS_OF_DATE = "2026-12-10"`, `HIGH_VALUE_THRESHOLD_INR = 10000`, `RETURN_WINDOW_DAYS = 7`, `DAMAGED_REPORT_DAYS = 2`).
- `src/normalizer.py`: Input sanitization and explicit Order ID extraction (`US\d{3,6}` or labeled `order id`).
- `src/classifier.py`: 10-intent scoring, entity extraction, missing-information detection, escalation signal detection.
- `src/order_lookup.py`: Swappable lookup boundary reading `data/mock_orders.json` (can be replaced with a Shopify Admin/Order API adapter without changing decision logic).
- `src/policy_retriever.py`: Exact excerpt retrieval with `MATCHED` / `SILENT` / `CONFLICT` states.
- `src/decision_engine.py`: Strict rule-priority decisioning and separation of facts vs. assumptions vs. missing info.
- `src/reply_generator.py`: Concise, empathetic, citation-grounded reply drafting.
- `src/validator.py`: Post-generation verification layer blocking unsafe drafts.
- `src/evaluator.py`: Weighted 100-point rubric calculator (`30% / 25% / 20% / 15% / 10%`).
- `src/pipeline.py`: End-to-end pipeline orchestrator.

## 4. Assumptions Log (Reference for Live Pitch)
1. **Fictional Brand:** *UrbanStride* policies and mock orders (`US1001`–`US1008`) are synthetic assignment fixtures (`fictional: true`, `is_mock: true`).
2. **Fixed Evaluation Date:** `TEST_AS_OF_DATE = "2026-12-10"` is pinned so day-window arithmetic (e.g., 2 days vs. 12 days since delivery) remains reproducible across runs.
3. **High-Value Order Threshold:** Orders `> ₹10,000` trigger mandatory human escalation. This threshold is an illustrative assumption, explicitly surfaced in the `assumptions` field.
4. **Exchange Stock Availability:** Mock orders do not carry live warehouse inventory counts; exchange responses explicitly state stock is subject to verification and never promise availability.
5. **Deterministic Baseline vs. LLM Judge Bonus:** No local Ollama model or paid API is used (`$0.00` cost, `100%` decision stability). Automated rubric evaluation in `src/evaluator.py` uses deterministic structural/rule checks rather than an LLM judge.

## 5. Trade-offs & Limitations
- **Pro:** 100% deterministic stability across repeated runs, ~1.2 ms latency, zero API cost, zero risk of LLM eligibility hallucination.
- **Con / Limitation:** Rule/regex intent classification can miss unusual phrasing, typos, or multi-sentence nuance outside defined patterns; template wording is less conversational than a tuned LLM. An optional local Ollama adapter could sit inside `reply_generator.py` / `classifier.py` without changing `decision_engine.py` or `validator.py`.
