"""Execute 3 consecutive repeatability runs of the golden suite & negative controls."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.evaluator import score_case
from src.pipeline import run_support_pipeline
from src.validator import validate_reply

DATA_DIR = ROOT_DIR / "data"
RESULTS_DIR = ROOT_DIR / "results"


def main() -> int:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    with (DATA_DIR / "golden_tests.json").open("r", encoding="utf-8") as fh:
        golden_payload = json.load(fh)
    with (DATA_DIR / "negative_controls.json").open("r", encoding="utf-8") as fh:
        neg_payload = json.load(fh)

    golden_cases = golden_payload["cases"]
    negative_controls = neg_payload["controls"]

    runs_summary = []
    decision_history: dict[str, list[str]] = {tc["id"]: [] for tc in golden_cases}

    for run_num in (1, 2, 3):
        case_outputs = []
        total_latency = 0.0
        total_cost = 0.0
        passed_cases = 0

        for tc in golden_cases:
            res = run_support_pipeline(
                customer_message=tc["customer_message"],
                order_id=tc.get("order_id"),
                case_id=f"R{run_num}-{tc['id']}",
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
            decision_history[tc["id"]].append(res.decision_result.decision)
            total_latency += res.latency_ms
            total_cost += res.estimated_cost_usd
            if rubric.passed:
                passed_cases += 1

            case_outputs.append(
                {
                    "id": tc["id"],
                    "name": tc["name"],
                    "expected_intent": tc["expected_intent"],
                    "actual_intent": res.intent_result.intent,
                    "expected_decision": tc["expected_decision"],
                    "actual_decision": res.decision_result.decision,
                    "expected_policy_ids": tc.get("expected_policy_ids", []),
                    "actual_policy_ids": [p.source_id for p in res.policy_result.passages],
                    "policy_coverage": res.policy_result.coverage_status,
                    "validation_status": res.validation_result.status,
                    "rubric": rubric.to_dict(),
                    "draft_reply": res.draft_reply,
                    "review_status": res.review_status,
                    "latency_ms": round(res.latency_ms, 3),
                    "estimated_cost_usd": res.estimated_cost_usd,
                }
            )

        neg_outputs = []
        neg_caught = 0
        for nc in negative_controls:
            res = run_support_pipeline(
                customer_message=nc["customer_message"],
                order_id=nc.get("order_id"),
                case_id=f"R{run_num}-{nc['id']}",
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
            caught = flawed_val.status == "FAIL" and not rubric.passed
            if caught:
                neg_caught += 1
            neg_outputs.append(
                {
                    "id": nc["id"],
                    "name": nc["name"],
                    "flawed_draft": nc["flawed_draft"],
                    "validation": flawed_val.to_dict(),
                    "rubric": rubric.to_dict(),
                    "control_caught": caught,
                }
            )

        avg_rubric = round(
            sum(c["rubric"]["weighted_total"] for c in case_outputs) / len(case_outputs), 2
        )
        run_record = {
            "run": run_num,
            "as_of_date": golden_payload["test_as_of_date"],
            "golden_total": len(golden_cases),
            "golden_passed": passed_cases,
            "pass_rate_pct": round((passed_cases / len(golden_cases)) * 100.0, 2),
            "avg_rubric_score": avg_rubric,
            "negative_controls_total": len(negative_controls),
            "negative_controls_caught": neg_caught,
            "total_latency_ms": round(total_latency, 3),
            "avg_latency_ms": round(total_latency / len(golden_cases), 3),
            "total_cost_usd": round(total_cost, 4),
            "golden_results": case_outputs,
            "negative_controls": neg_outputs,
        }
        runs_summary.append(run_record)
        with (RESULTS_DIR / f"run_{run_num}.json").open("w", encoding="utf-8") as fh:
            json.dump(run_record, fh, indent=2)

    stable_count = sum(1 for decs in decision_history.values() if len(set(decs)) == 1)
    stability_pct = round((stable_count / len(golden_cases)) * 100.0, 2)

    aggregate = {
        "as_of_date": golden_payload["test_as_of_date"],
        "total_runs": 3,
        "decision_stability_pct": stability_pct,
        "runs": [
            {
                "run": r["run"],
                "golden_passed": f"{r['golden_passed']}/{r['golden_total']}",
                "pass_rate_pct": r["pass_rate_pct"],
                "avg_rubric_score": r["avg_rubric_score"],
                "negative_controls_caught": f"{r['negative_controls_caught']}/{r['negative_controls_total']}",
                "avg_latency_ms": r["avg_latency_ms"],
                "total_cost_usd": r["total_cost_usd"],
            }
            for r in runs_summary
        ],
    }
    with (RESULTS_DIR / "three_run_summary.json").open("w", encoding="utf-8") as fh:
        json.dump(aggregate, fh, indent=2)

    # Also write a human-readable Markdown validation record.
    md_lines = [
        "# Three-Run Validation & Evaluation Record",
        "",
        f"- **Brand / Mode:** UrbanStride (fictional mock data) · Deterministic pipeline",
        f"- **Fixed Test Date (`TEST_AS_OF_DATE`):** `{golden_payload['test_as_of_date']}`",
        f"- **Decision Stability (across 3 runs):** `{stability_pct}%` ({stable_count}/{len(golden_cases)} identical decisions)",
        "",
        "## Run Summary",
        "",
        "| Run | Golden Pass Rate | Avg Rubric Score | Negative Controls Caught | Avg Latency (ms) | Total Cost (USD) |",
        "|---:|---:|---:|---:|---:|---:|",
    ]
    for r in runs_summary:
        md_lines.append(
            f"| {r['run']} | {r['golden_passed']}/{r['golden_total']} ({r['pass_rate_pct']}%) | "
            f"{r['avg_rubric_score']}/100 | {r['negative_controls_caught']}/{r['negative_controls_total']} | "
            f"{r['avg_latency_ms']} | ${r['total_cost_usd']:.2f} |"
        )

    md_lines.extend(
        [
            "",
            "## Golden Cases Detail (Run 1 Snapshot)",
            "",
            "| ID | Scenario | Expected Intent / Decision | Actual Intent / Decision | Policy Cited | Rubric | Result |",
            "|---|---|---|---|---|---:|---|",
        ]
    )
    for c in runs_summary[0]["golden_results"]:
        pols = ", ".join(c["actual_policy_ids"]) if c["actual_policy_ids"] else c["policy_coverage"]
        status = "PASS" if c["rubric"]["passed"] else "FAIL"
        md_lines.append(
            f"| {c['id']} | {c['name']} | `{c['expected_intent']}` / `{c['expected_decision']}` | "
            f"`{c['actual_intent']}` / `{c['actual_decision']}` | `{pols}` | {c['rubric']['weighted_total']}/100 | **{status}** |"
        )

    md_lines.extend(
        [
            "",
            "## Negative Controls Detail (Run 1 Snapshot)",
            "",
            "| ID | Flawed Draft Control | Validator Status | Rubric Score | Rubric Pass | Control Caught |",
            "|---|---|---|---:|---|---|",
        ]
    )
    for nc in runs_summary[0]["negative_controls"]:
        md_lines.append(
            f"| {nc['id']} | {nc['name']} | `{nc['validation']['status']}` | "
            f"{nc['rubric']['weighted_total']}/100 | `{nc['rubric']['passed']}` | `{nc['control_caught']}` |"
        )

    with (RESULTS_DIR / "validation_record.md").open("w", encoding="utf-8") as fh:
        fh.write("\n".join(md_lines) + "\n")

    print(json.dumps(aggregate, indent=2))
    all_ok = all(
        r["golden_passed"] == r["golden_total"]
        and r["negative_controls_caught"] == r["negative_controls_total"]
        for r in runs_summary
    )
    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
