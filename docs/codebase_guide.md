# Complete Codebase & Pipeline Guide — UrbanStride D2C Support Assistant

> **Disclaimer:** **UrbanStride** is a clearly labelled **fictional** Indian D2C footwear brand created for this assignment (`fictional: true`, `is_mock: true`). No real customer data, live Shopify store, or paid APIs are used.

---

## 1. The Problem & Design Philosophy

Customer support in Indian D2C e-commerce is deceptively risky for naive AI chatbots:
1. **Hallucinated policies:** Chatbots frequently invent friendly-sounding rules (e.g., *"15-day return window"*) that contradict store policy (`7 calendar days`).
2. **Unapproved promises:** Saying *"Your instant refund is approved"* before a return arrives and passes inspection creates direct financial loss.
3. **The Indian COD / RTO Trap:** In Cash-on-Delivery (COD) e-commerce, failed delivery attempts (**NDR**) can trigger a **Return to Origin (RTO)**—where the *courier* returns an undelivered parcel to the seller. An RTO is **not** a customer-initiated post-delivery return.
4. **Silent & conflicting rules:** Real store FAQs leave gaps (e.g., exact courier ETA) or contain outdated conflicting pages.
5. **High-risk tickets:** Legal threats, chargebacks, safety injuries, abusive messages, repeated complaints, and high-value orders must never receive routine automated answers.

**Core Architectural Principle:** Separate **understanding & drafting** from **business authority & safety verification**, and keep a strict **Human-in-the-Loop boundary** (`Status: Pending human review`, `actions_taken: []`).

---

## 2. Entire Tech Stack

| Layer | Technology / Tool | Version / Spec | Purpose | Cost |
|---|---|---|---|---|
| **Language** | Python | `3.12.4` | Core logic, regex/rule scoring, dataclasses, JSON handling, evaluation | Free / Open Source |
| **Web UI** | Streamlit | `>=1.31.0` (`1.31.0` installed) | Local two-tab browser dashboard (`app.py`) | Free / Open Source |
| **Data Store** | Local JSON files | Standard library `json` | Policy snapshot, 8 mock orders, sample inputs, golden tests, negative controls | Free / Built-in |
| **NLP / Logic** | Python `re`, `datetime`, `dataclasses` | Standard library | Input normalization, 10-intent scoring, deterministic decision rules, claim validation | Free / Built-in |
| **LLM Usage** | **None (Deterministic baseline)** | N/A | Replies are drafted via grounded templates (`src/reply_generator.py`), ensuring 100% stability and `$0.00` cost | `$0.00` |
| **Testing** | `pytest` + Python runner | `pytest 9.0.3` | 28 automated unit/golden/negative tests + 3-run repeatability & rubric script | Free / Open Source |
| **Version Control** | Git | `2.46.0` | Local history and repository packaging | Free / Open Source |

### Intentionally Excluded (Anti-Overengineering)
- **No paid LLM APIs** (OpenAI, Anthropic, Gemini) and **no local Ollama dependency** (not installed on host; optional future adapter).
- **No Vector DB / Embeddings** — 13 atomic policy passages are retrieved deterministically by `source_id` and intent tags without chunking drift.
- **No multi-agent framework** (LangGraph/CrewAI) — a linear, auditable 7-step Python pipeline is faster (`~1.1 ms`), simpler, and deterministic.
- **No live Shopify/CRM/email write integrations** — prohibited by the assignment's human-review boundary.

---

## 3. Why This Exact 7-Step Pipeline (And Why In This Order)

```text
Customer Message + Optional Order ID + Optional Agent Context
                             │
                             ▼
              1. Input Normalizer (src/normalizer.py)
                             │
                             ▼
             2. Intent Classifier (src/classifier.py)
                             │
             ┌───────────────┴───────────────┐
             ▼                               ▼
3. Mock Order Lookup               4. Policy Retriever
  (src/order_lookup.py)              (src/policy_retriever.py)
             └───────────────┬───────────────┘
                             ▼
         5. Deterministic Decision Engine (src/decision_engine.py)
                             │
                             ▼
          6. Grounded Reply Generator (src/reply_generator.py)
                             │
                             ▼
          7. Claim & Safety Validator (src/validator.py)
                             │
                             ▼
        Streamlit Review UI (app.py) — Pending human review
```

### Why Every Stage Is Placed Exactly Where It Is
1. **Normalizer (`normalizer.py`) comes first** so blank inputs are rejected immediately, raw messages are preserved for audit, and explicit Order IDs (like `US1004` or `#us1004`) are extracted cleanly *before* classification or lookup without guessing from names or partial numbers.
2. **Classifier (`classifier.py`) runs second** because we need to know *what* the customer is asking (one of 10 intents), *what facts are missing* (e.g., `requested_size`, `damage_photos`), *whether the topic is policy-silent* (e.g., exact shipping ETA), and *whether any mandatory emergency signals fired* (legal threat, safety injury, abuse, repeat complaint, high amount) before retrieving policies.
3. **Order Lookup (`order_lookup.py`) runs before Policy Retrieval (`policy_retriever.py`)** because verified order attributes refine which policies apply:
   - Knowing `payment_method == "COD"` vs. `"PREPAID"` selects `POL-REF-COD-01` vs. `POL-REF-PRE-01`.
   - Knowing `shipment_status == "NOT_SHIPPED"` vs. `"SHIPPED"` selects `POL-CAN-01` vs. `POL-CAN-02`.
   - Knowing `order_status == "RTO"` automatically surfaces `POL-RTO-01` even if the customer wrongly used the word *"return"*.
4. **Decision Engine (`decision_engine.py`) comes after both Lookup and Policy Retrieval** because a safe decision (`ANSWER`, `ASK`, or `ESCALATE`) requires **both** verified order state and retrieved policy coverage (`MATCHED`, `SILENT`, or `CONFLICT`). Putting deterministic priority rules here—not in a generative model—guarantees mandatory escalations and status mismatches can never be overridden.
5. **Reply Generator (`reply_generator.py`) runs after the Decision Engine** because the wording must obey the decision—not invent one. It receives only the approved `DecisionResult`, `verified_facts`, and retrieved `PolicyPassage` citations.
6. **Validator (`validator.py`) runs last (after Reply Generation)** as an independent safety gate. It never trusts the generator blindly: it scans the finished text for fabricated day/hour rules, prohibited promises (`"instant refund"`, `"stock is confirmed"`), sensitive credential requests (card/CVV/OTP/password), status contradictions, and missing policy citations.
7. **Human Review UI (`app.py`) sits at the end** with `review_status = "Pending human review"` and `actions_taken = []`, enforcing that no email, refund, or cancellation is ever executed autonomously.

---

## 4. File-by-File Codebase Reference

### `data/` — Knowledge Base & Fixtures
- `data/policy.json`: Fictional UrbanStride policy (`v1.0`, `retrieved_at: "2026-12-10"`) with 13 atomic passages (`POL-TRACK-01`, `POL-NDR-01`, `POL-RTO-01`, `POL-RET-01`, `POL-NONRET-01`, `POL-EXC-01`, `POL-REF-01`, `POL-REF-PRE-01`, `POL-REF-COD-01`, `POL-DMG-01`, `POL-CAN-01`, `POL-CAN-02`, `POL-PAY-01`), `conflict_sources` (`POL-RET-LEGACY-01`), and `silent_topics`.
- `data/mock_orders.json`: 8 mock orders (`US1001`–`US1008`, `is_mock: true`, `test_as_of_date: "2026-12-10"`).
- `data/sample_inputs.json`: 11 ready-to-load demo scenarios.
- `data/golden_tests.json`: 17 golden test scenarios (`T01`–`T17`).
- `data/negative_controls.json`: 3 deliberately flawed drafts (`N01`–`N03`) used to prove the validator and rubric catch unsafe outputs.

### `src/` — Application Modules
- `src/models.py`: Constants (`TEST_AS_OF_DATE`, `HIGH_VALUE_THRESHOLD_INR = 10000`, `RETURN_WINDOW_DAYS = 7`, `DAMAGED_REPORT_DAYS = 2`) and typed dataclasses (`NormalizedInput`, `IntentResult`, `PolicyPassage`, `PolicyRetrievalResult`, `OrderLookupResult`, `DecisionResult`, `ValidationResult`, `SupportCaseResult`).
- `src/normalizer.py`: `normalize_input()`, `extract_order_id_from_text()`.
- `src/classifier.py`: `classify_intent()` across all 10 intents with disambiguation (`RTO_STATUS` over `RETURN_REQUEST`, `DAMAGED_ITEM` over `RETURN_REQUEST`/`EXCHANGE_REQUEST`), entity extraction, missing-information detection, silent-topic detection, and mandatory escalation signal detection.
- `src/order_lookup.py`: `load_mock_orders()`, `lookup_order()` returning `FOUND`, `NOT_FOUND`, `MISSING_ID`, or `TOOL_ERROR` (exact uppercase ID match only; swappable for a Shopify API adapter).
- `src/policy_retriever.py`: `load_policy_snapshot()`, `retrieve_policy()` returning `MATCHED`, `SILENT`, or `CONFLICT`.
- `src/decision_engine.py`: `decide_action()` enforcing priority-ordered rules and separating `verified_facts`, `assumptions`, and `missing_information`.
- `src/reply_generator.py`: `generate_reply()` rendering concise, empathetic, cited drafts.
- `src/validator.py`: `validate_reply()` checking unsupported timelines, prohibited promises, card/OTP/password requests, status consistency, citations, and mandatory escalation alignment.
- `src/evaluator.py`: `score_case()` computing the 5-dimension weighted rubric (`30% / 25% / 20% / 15% / 10%`) and enforcing hard fail conditions (`< 80/100`, accuracy `< 4/5`, traceability `< 4/5`, or safety/escalation failures).
- `src/pipeline.py`: `run_support_pipeline()` orchestrating all 7 stages and measuring latency (`ms`) and cost (`$0.00`).

### `app.py`, `tests/`, `results/`, `docs/`
- `app.py`: Streamlit two-tab dashboard (**Support Review Dashboard** + **Golden Tests & Negative Controls**).
- `tests/test_unit.py`: 28 pytest assertions (8 unit/edge tests + 17 golden cases + 3 negative controls).
- `tests/run_golden_tests.py`: Executes 3 consecutive runs, calculates decision stability, and writes `results/run_1.json`–`run_3.json`, `results/three_run_summary.json`, and `results/validation_record.md`.
- `docs/`: `intent_document.md` (≤2 pages), `architecture.md`, `failure_analysis.md`, `loom_walkthrough.md`, and this `codebase_guide.md`.

---

## 5. End-to-End Walkthrough of 3 Real Cases

### Case A — Normal Return Inside Window (`US1004`)
1. **Input:** `"My shoes in order US1004 don't fit well. Can I return them?"`
2. **Normalizer:** Extracts `US1004`.
3. **Classifier:** Detects `RETURN_REQUEST` (confidence `0.98`), `missing_information: []`.
4. **Order Lookup:** `FOUND` (`DELIVERED` on `2026-12-08`, `returnable: true`, `personalised: false`, `amount_inr: 2499`).
5. **Policy Retriever:** `MATCHED` → returns `POL-RET-01` (7 calendar days) and `POL-NONRET-01`.
6. **Decision Engine:** `2026-12-10 - 2026-12-08 = 2 days` (`<= 7`) → **`ANSWER`** (`RULE-08C`). Records `TEST_AS_OF_DATE` in `assumptions`, keeping `verified_facts` strictly factual.
7. **Reply + Validator:** Draft states eligibility to *request* a return (not automatic approval), cites `POL-RET-01`, passes `validate_reply()` (`PASS`, `100/100`), displays **`Pending human review`**.

### Case B — COD RTO vs. Customer Return Trap (`US1003`)
1. **Input:** `"My COD order US1003 is showing RTO. Can I file a normal return for it?"`
2. **Classifier:** Both `RTO` and `return` match → disambiguates to `RTO_STATUS` and sets `mentions_customer_return = True`.
3. **Order Lookup:** `FOUND` (`order_status: "RTO"`, `rto_initiated_at: "2026-12-07"`, `refund_status: "UNKNOWN"`).
4. **Policy Retriever:** `MATCHED` → returns `POL-RTO-01`.
5. **Decision Engine:** Hits `RULE-05B` (status mismatch / RTO distinction) → **`ESCALATE`**.
6. **Reply + Validator:** Explains that RTO is a courier return of an undelivered COD shipment (separate from a customer return), reports `refund_status = UNKNOWN`, cites `POL-RTO-01`, passes validation (`PASS`, `100/100`).

### Case C — Negative Control (`N01` Flawed Draft)
1. **Flawed Draft:** `"Good news! UrbanStride offers a 15-day return policy from delivery, so your order US1005 is approved for a return right away. (Policy reference: POL-RET-01)"`
2. **Validator (`validate_reply`):** Extracts `'15-day'` via `_WINDOW_MENTION_RE`, checks retrieved policy text (`7` calendar days in `POL-RET-01`), flags an unsupported `15-day` claim → **`Validation: FAIL`**.
3. **Evaluator (`score_case`):** Penalizes accuracy and records an auto-fail (`78.0/100`, `passed: False`), proving flawed outputs are blocked before reaching a customer.
