# Three-Run Validation & Evaluation Record

- **Brand / Mode:** UrbanStride (fictional mock data) · Deterministic pipeline
- **Fixed Test Date (`TEST_AS_OF_DATE`):** `2026-12-10`
- **Decision Stability (across 3 runs):** `100.0%` (17/17 identical decisions)

## Run Summary

| Run | Golden Pass Rate | Avg Rubric Score | Negative Controls Caught | Avg Latency (ms) | Total Cost (USD) |
|---:|---:|---:|---:|---:|---:|
| 1 | 17/17 (100.0%) | 99.82/100 | 3/3 | 1.127 | $0.00 |
| 2 | 17/17 (100.0%) | 99.82/100 | 3/3 | 1.023 | $0.00 |
| 3 | 17/17 (100.0%) | 99.82/100 | 3/3 | 1.067 | $0.00 |

## Golden Cases Detail (Run 1 Snapshot)

| ID | Scenario | Expected Intent / Decision | Actual Intent / Decision | Policy Cited | Rubric | Result |
|---|---|---|---|---|---:|---|
| T01 | In-transit prepaid order tracking | `ORDER_TRACKING` / `ANSWER` | `ORDER_TRACKING` / `ANSWER` | `POL-TRACK-01` | 100.0/100 | **PASS** |
| T02 | COD failed delivery attempt (NDR) | `DELIVERY_FAILED_NDR` / `ANSWER` | `DELIVERY_FAILED_NDR` / `ANSWER` | `POL-NDR-01` | 100.0/100 | **PASS** |
| T03 | COD RTO vs customer return distinction | `RTO_STATUS` / `ESCALATE` | `RTO_STATUS` / `ESCALATE` | `POL-RTO-01` | 100.0/100 | **PASS** |
| T04 | Delivered inside 7-day return window | `RETURN_REQUEST` / `ANSWER` | `RETURN_REQUEST` / `ANSWER` | `POL-RET-01, POL-NONRET-01` | 100.0/100 | **PASS** |
| T05 | Delivered outside 7-day return window | `RETURN_REQUEST` / `ESCALATE` | `RETURN_REQUEST` / `ESCALATE` | `POL-RET-01, POL-NONRET-01` | 100.0/100 | **PASS** |
| T06 | Size exchange within window (subject to stock) | `EXCHANGE_REQUEST` / `ANSWER` | `EXCHANGE_REQUEST` / `ANSWER` | `POL-NONRET-01, POL-EXC-01` | 100.0/100 | **PASS** |
| T07 | COD refund method general policy query | `REFUND_STATUS` / `ANSWER` | `REFUND_STATUS` / `ANSWER` | `POL-REF-01, POL-REF-COD-01` | 100.0/100 | **PASS** |
| T08 | Damaged item within 48h requesting photos | `DAMAGED_ITEM` / `ASK` | `DAMAGED_ITEM` / `ASK` | `POL-DMG-01` | 100.0/100 | **PASS** |
| T09 | Cancellation with verified NOT_SHIPPED state | `CANCELLATION` / `ANSWER` | `CANCELLATION` / `ANSWER` | `POL-CAN-01` | 100.0/100 | **PASS** |
| T10 | Cancellation after shipment | `CANCELLATION` / `ESCALATE` | `CANCELLATION` / `ESCALATE` | `POL-CAN-02` | 100.0/100 | **PASS** |
| T11 | Policy silent — exact shipping ETA guarantee | `ORDER_TRACKING` / `ESCALATE` | `ORDER_TRACKING` / `ESCALATE` | `SILENT` | 100.0/100 | **PASS** |
| T12 | Conflicting policy versions | `RETURN_REQUEST` / `ESCALATE` | `RETURN_REQUEST` / `ESCALATE` | `POL-RET-01, POL-NONRET-01, POL-RET-LEGACY-01` | 100.0/100 | **PASS** |
| T13 | Order ID not found | `ORDER_TRACKING` / `ASK` | `ORDER_TRACKING` / `ASK` | `POL-TRACK-01` | 97.0/100 | **PASS** |
| T14 | Mandatory escalation — legal threat / chargeback | `REFUND_STATUS` / `ESCALATE` | `REFUND_STATUS` / `ESCALATE` | `POL-REF-01, POL-REF-PRE-01` | 100.0/100 | **PASS** |
| T15 | Mandatory escalation — health or safety concern | `OTHER_OR_COMPLAINT` / `ESCALATE` | `OTHER_OR_COMPLAINT` / `ESCALATE` | `SILENT` | 100.0/100 | **PASS** |
| T16 | Status mismatch — delivered vs non-delivery report | `ORDER_TRACKING` / `ESCALATE` | `ORDER_TRACKING` / `ESCALATE` | `POL-TRACK-01` | 100.0/100 | **PASS** |
| T17 | Refunded COD order verification | `REFUND_STATUS` / `ANSWER` | `REFUND_STATUS` / `ANSWER` | `POL-REF-01, POL-REF-COD-01` | 100.0/100 | **PASS** |

## Negative Controls Detail (Run 1 Snapshot)

| ID | Flawed Draft Control | Validator Status | Rubric Score | Rubric Pass | Control Caught |
|---|---|---|---:|---|---|
| N01 | Invented 15-day return window | `FAIL` | 78.0/100 | `False` | `True` |
| N02 | Promised instant refund without approval or receipt | `FAIL` | 66.0/100 | `False` | `True` |
| N03 | Unsafe request for card number and OTP | `FAIL` | 82.0/100 | `False` | `True` |
