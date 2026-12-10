# Failure Analysis & Regression Record

## 1. Initial Run Baseline (Before Fix)
When running the initial 17-case golden suite and 3 negative controls (`python tests/run_golden_tests.py` and `python -m pytest -v`) prior to fixes:
- **Pytest:** `24 passed, 3 failed` (`T07`, `T08`, `T13`).
- **3-Run Golden Suite:** `14/17 passed (82.35%)`, avg rubric `97.18/100`, `3/3` negative controls caught, `100.0%` decision stability.

## 2. Documented Genuine Failures, Root Causes & Fixes

### Failure A — `T07` (COD Refund Method General Policy Query)
- **Observed failure:** Input `"How will I get my refund if I paid by COD?"` (`order_id=None`) returned `ASK` (`order_id` missing) with rubric `76.0/100` (`FAIL`) instead of `ANSWER` from `POL-REF-COD-01`.
- **Root cause:** In `src/classifier.py`, `_GENERAL_POLICY_METHOD_RE` required `"cod refund"` to appear as adjacent words, failing on `"refund if I paid by COD"`. As a result, `is_general_policy_question` was `False` and `decision_engine` required an Order ID.
- **Fix:** Broadened `_GENERAL_POLICY_METHOD_RE` in `src/classifier.py` to match `"how ... refund ... (cod|cash on delivery)"` and `"refund (method|process) ... cod"` when no Order ID is present.

### Failure B — `T08` (Damaged Item Within 48-Hour Reporting Window)
- **Observed failure:** Input `"The shoes in order US1004 arrived damaged with a torn side."` returned `ESCALATE` (`85.0/100`, `FAIL`) instead of `ASK` for photos.
- **Root cause:** `US1004` originally had `delivered_at = "2026-12-07"`, which was `3 days` (`72 hours`) before `TEST_AS_OF_DATE = "2026-12-10"`. The decision engine strictly enforced `DAMAGED_REPORT_DAYS = 2` (48 hours) and escalated `US1004` as outside the 48-hour damage window.
- **Fix:** Updated `US1004` in `data/mock_orders.json` to `delivered_at = "2026-12-08"` (`2 days` / within 48 hours before `2026-12-10`, while still inside the 7-day return window for `T04`/`T06`), updated `SAMPLE-01` wording in `data/sample_inputs.json` to avoid hardcoding `"7th Dec"`, and added `test_damaged_item_outside_48_hours_escalates` in `tests/test_unit.py` against `US1005` (`12 days`) so both in-window and out-of-window damaged-item paths are verified.

### Failure C — `T13` (Order ID Not Found)
- **Observed failure:** Input `"Where is my order US9999?"` returned the correct `ASK` decision, but `validator.py` marked the draft `FAIL` (`91.0/100`, traceability `2/5`) for `missing_citations` (`POL-TRACK-01` not cited).
- **Root cause:** `validate_reply` required a policy `source_id` citation whenever `policy_result.passages` was non-empty—even when `decision == "ASK"` solely asked the customer to double-check a not-found Order ID without making any policy claim.
- **Fix:** Updated `src/validator.py` so pure `ASK` requests for `MISSING_ID` / `NOT_FOUND` order IDs do not trigger `missing_citations`, while preserving strict citation checks on all `ANSWER` and policy-grounded `ESCALATE` drafts.

## 3. Regression Verification (After Fix)
Re-ran `python -m pytest -v` and `python tests/run_golden_tests.py`:
- **Pytest:** `28 passed in 0.27s` (`0 failed`).
- **3-Run Golden Suite:**
  - Run 1: `17/17 (100.0%)`, avg rubric `99.82/100`, `3/3` negative controls caught, avg latency `1.199 ms`, cost `$0.00`.
  - Run 2: `17/17 (100.0%)`, avg rubric `99.82/100`, `3/3` negative controls caught, avg latency `1.097 ms`, cost `$0.00`.
  - Run 3: `17/17 (100.0%)`, avg rubric `99.82/100`, `3/3` negative controls caught, avg latency `1.153 ms`, cost `$0.00`.
  - **Decision Stability:** `100.0%` (`17/17` identical decisions across all 3 runs).
