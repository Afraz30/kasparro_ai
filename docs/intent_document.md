# Intent Document — UrbanStride D2C Support & Returns Agent

*(Kept to ≤ 2 pages for rapid reviewer sign-off. **UrbanStride** is a fictional Indian D2C footwear brand; all policies and orders are mock data.)*

## 1. User, Problem, Scope & Non-Goals
- **Intended User:** Internal D2C customer support agent reviewing incoming post-purchase tickets before replying.
- **Problem:** Support teams face high-volume tracking, NDR, RTO, return, exchange, refund, damaged-item, cancellation, and payment queries. Unconstrained AI replies risk inventing return windows, promising unapproved refunds, or blurring courier RTOs with customer returns.
- **Scope:** Single-message analysis + optional Order ID; 10 intents; local versioned policy snapshot (`v1.0`, `2026-12-10`); 8 mock orders (`US1001`–`US1008`); deterministic `ANSWER` / `ASK` / `ESCALATE` decision; policy- and order-grounded reply draft; post-draft claim validator; explicit `Pending human review` state.
- **Non-Goals:** No live Shopify/CRM APIs, no real PII, no sending customer emails/messages, no processing refunds, no cancelling or editing orders, and no autonomous exception approvals.

## 2. Order-Lifecycle Diagram (RTO vs. Customer Return)
```text
PLACED -> CONFIRMED -> SHIPPED -> IN_TRANSIT
                                      │
          ┌───────────────────────────┴───────────────────────────┐
          ▼                                                       ▼
     DELIVERED                                           NDR (Failed Attempt)
   (Buyer accepts parcel)                                         │
          │                                         ┌─────────────┴─────────────┐
          ▼                                         ▼                           ▼
Customer-Initiated Return / Exchange           Reattempt (if verified)     RTO_IN_TRANSIT -> Seller Warehouse
(7-day window; 48h for damaged items)                                      (Courier event — NOT a customer return)
```

## 3. Intents, Examples, Decision Rules, Fallbacks & Escalations

| # | Intent | Example Message | Primary Decision Rule | Fallback (`ASK`) | Escalation (`ESCALATE`) |
|---|---|---|---|---|---|
| 1 | `ORDER_TRACKING` | "Where is my order US1001?" | `ANSWER` with verified scan & timestamp (`POL-TRACK-01`); no invented ETA | Missing/not-found Order ID | Exact ETA requested (`SILENT`), delivered-vs-not-received mismatch, tool error |
| 2 | `DELIVERY_FAILED_NDR` | "Delivery failed NDR for US1002." | `ANSWER` with `failed_attempt_at` & `attempt_count` (`POL-NDR-01`); no fake retry date | Missing/not-found Order ID | Courier/tool error or mandatory trigger |
| 3 | `RTO_STATUS` | "US1003 shows RTO, can I return it?" | `ANSWER` verified RTO state (`POL-RTO-01`), distinguishing RTO from customer return | Missing/not-found Order ID | Customer requests normal return on RTO, `refund_status=UNKNOWN`, or RTO refund ETA (`SILENT`) |
| 4 | `RETURN_REQUEST` | "Can I return US1004?" | `ANSWER` eligible to *request* if ≤ 7 days & returnable (`POL-RET-01`) | Missing/not-found Order ID | Outside 7 days, personalised/non-returnable (`POL-NONRET-01`), policy conflict, not delivered |
| 5 | `EXCHANGE_REQUEST` | "Exchange US1004 to UK 10?" | `ANSWER` if ≤ 7 days, size given, returnable; note stock unverified (`POL-EXC-01`) | Missing Order ID or missing `requested_size` | Outside 7 days, personalised item, or status mismatch |
| 6 | `REFUND_STATUS` | "Is refund done for US1006?" / "How do COD refunds work?" | `ANSWER` verified `refund_status` (`POL-REF-01`) or COD method (`POL-REF-COD-01`) | Missing Order ID (unless general COD policy query) | `refund_status=UNKNOWN`, legal/chargeback threat |
| 7 | `DAMAGED_ITEM` | "Shoes in US1004 arrived torn." | Within 48h (`POL-DMG-01`) -> `ASK` for photos (no replacement promise) | Missing Order ID or missing `damage_photos` | Photos provided (human review), outside 48h window, or safety injury |
| 8 | `CANCELLATION` | "Cancel US1008 immediately." | `ANSWER` if `shipment_status=NOT_SHIPPED` (`POL-CAN-01`) | Missing/not-found Order ID | `SHIPPED` / post-dispatch (`POL-CAN-02`: cancellation not guaranteed) |
| 9 | `PAYMENT_ISSUE` | "Charged twice on US1001." | Always route to payments verification (`POL-PAY-01`); never ask for card/OTP | Missing Order ID/reference if unidentifiable | Always `ESCALATE` to payments team |
| 10 | `OTHER_OR_COMPLAINT` | "Warranty repair?" / "Ankle injury!" | Match policy if covered; otherwise never guess | Low-confidence unclear request (`< 0.5`) | Policy silent (`SILENT`), health/safety, legal, abuse, repeat complaint |

## 4. Mandatory Escalation Triggers, Edge Cases, Output Fields & Boundary
- **Mandatory Escalation Triggers (Rule Priority 1):** Legal threats or bank chargebacks; health or safety concerns; abusive or distressed customer tone; repeated complaints (message cue or agent flag); high-value orders (`> ₹10,000`, illustrative assignment assumption).
- **Edge-Case Behaviour:**
  - *Policy silent:* Sets `SILENT`, discloses gap, escalates (`ESCALATE`).
  - *Conflicting policy:* Returns both conflicting excerpts (`POL-RET-01` vs. `POL-RET-LEGACY-01`), flags conflict, escalates (`ESCALATE`).
  - *Ineligible request:* States 7-day / 48-hour / non-returnable policy kindly without granting exception, escalates (`ESCALATE`).
  - *Status mismatch:* Flags `DELIVERED` vs. non-delivery or `RTO` vs. customer-return mismatch, escalates (`ESCALATE`).
  - *Order not found / tool error:* `NOT_FOUND` / `MISSING_ID` → `ASK` without guessing; `TOOL_ERROR` → `ESCALATE`.
- **Output Schema Fields:** `case_id`, `intent`, `confidence`, `decision`, `reason`, `verified_facts`, `assumptions`, `missing_information` (visibly separated), `policy_evidence` (`source_id`, `excerpt`, `url_or_label`, `retrieved_at`), `draft_reply`, `validation` (`PASS`/`FAIL`), `review_status`, `actions_taken`.
- **Human-Review Boundary:** Every output has `review_status = "Pending human review"` and `actions_taken = []`. The system never sends messages, issues refunds, cancels orders, or edits records.
