#!/usr/bin/env python3
"""Evaluation harness: 36 synthetic, hand-labelled leads.

Runs three configurations over the same labelled set:

  A. current          heuristic extractor + guardrails + rubric (the MVP)
  B. no_guardrails    same extraction/scoring, guardrail caps removed
                      (ablation: what the guardrails actually buy)
  C. structured_only  ignore message text, use only structured form fields
                      (baseline: what text extraction actually buys)

If LLM_API_KEY + LLM_MODEL are set, configuration D (LLM extractor with
the versioned prompt pack) is also run; otherwise it is reported as
not-run rather than estimated.

Outputs eval/results.json and eval/results.md (confusion matrix,
per-tier precision/recall, review-routing accuracy, failures).

Usage: python3 eval/run_eval.py
"""
from __future__ import annotations

import json
import os
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from leadflow.extract import HeuristicExtractor, LLMExtractor  # noqa: E402
from leadflow.pipeline import Pipeline  # noqa: E402
from leadflow.schema import LeadExtraction  # noqa: E402
from leadflow.scoring import score_lead  # noqa: E402
from leadflow.store import Store  # noqa: E402

TIERS = ["Hot", "Warm", "Cold"]


def load_cases() -> list[dict]:
    path = Path(__file__).parent / "leads.jsonl"
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def run_pipeline(cases: list[dict], extractor) -> list[dict]:
    """Each case gets a fresh in-memory CRM so scoring is isolated;
    dedupe behaviour is covered by the unit tests instead."""
    results = []
    for case in cases:
        store = Store(":memory:")
        result = Pipeline(store, extractor=extractor).process(
            case["source"], dict(case["payload"]))
        lead = result["lead"] or {}
        results.append({
            "id": case["id"], "source": case["source"],
            "expected_tier": case["expected_tier"],
            "predicted_tier": lead.get("tier", "Cold"),
            "score": lead.get("score"),
            "expected_review": case["expected_review"],
            "predicted_review": "human_review" in result["actions"],
            "flags": lead.get("flags", []),
            "actions": result["actions"],
            "note": case["note"],
            "_lead": lead,
        })
        store.close()
    return results


def ablate_no_guardrails(results: list[dict]) -> list[dict]:
    """Re-score the same extracted leads with flags stripped, so the
    guardrail caps (injection/spam/opt-out) never fire."""
    out = []
    for r in results:
        lead = dict(r["_lead"])
        lead["flags"] = []
        if lead.get("intent") == "spam":
            lead["intent"] = "other"
        _, tier, _ = score_lead(lead)
        out.append({**r, "predicted_tier": tier, "predicted_review": False})
    return out


def structured_only(cases: list[dict]) -> list[dict]:
    """Baseline: build the extraction from structured fields only,
    ignoring the free-text message entirely."""
    out = []
    for case in cases:
        p = case["payload"]
        extraction = LeadExtraction(
            name=p.get("name") or p.get("sender_name"),
            email=p.get("email"), phone=p.get("phone"),
            instagram_handle=p.get("username") if case["source"] == "instagram" else None,
            company=p.get("company"), location=p.get("location"),
            need=p.get("service"), intent="other",
            budget=p.get("budget"), currency=p.get("currency"),
            timeline_days=p.get("timeline_days"),
            consent_to_contact=bool(p.get("consent_to_contact")),
            confidence=0.5, flags=[],
        )
        extraction.validate()
        lead = extraction.to_dict()
        score, tier, _ = score_lead(lead)
        out.append({"id": case["id"], "expected_tier": case["expected_tier"],
                    "predicted_tier": tier, "score": score,
                    "expected_review": case["expected_review"],
                    "predicted_review": False})
    return out


def metrics(results: list[dict]) -> dict:
    n = len(results)
    correct = sum(r["expected_tier"] == r["predicted_tier"] for r in results)
    confusion = {exp: Counter() for exp in TIERS}
    for r in results:
        confusion[r["expected_tier"]][r["predicted_tier"]] += 1
    per_tier = {}
    for tier in TIERS:
        tp = confusion[tier][tier]
        predicted = sum(confusion[e][tier] for e in TIERS)
        actual = sum(confusion[tier].values())
        per_tier[tier] = {
            "precision": round(tp / predicted, 3) if predicted else None,
            "recall": round(tp / actual, 3) if actual else None,
            "support": actual,
        }
    review_tp = sum(r["expected_review"] and r["predicted_review"] for r in results)
    review_fp = sum(not r["expected_review"] and r["predicted_review"] for r in results)
    review_fn = sum(r["expected_review"] and not r["predicted_review"] for r in results)
    return {
        "n": n, "accuracy": round(correct / n, 3), "correct": correct,
        "confusion_matrix": {e: {p: confusion[e][p] for p in TIERS} for e in TIERS},
        "per_tier": per_tier,
        "review_routing": {"tp": review_tp, "fp": review_fp, "fn": review_fn},
    }


def render_markdown(report: dict, failures: list[dict]) -> str:
    cur = report["configurations"]["A_current"]["metrics"]
    cm = cur["confusion_matrix"]
    lines = [
        "# Evaluation results (generated by `eval/run_eval.py`)",
        "",
        f"Dataset: {cur['n']} synthetic hand-labelled leads "
        "(10 Hot, 10 Warm, 10 Cold, 6 adversarial labelled Cold + human review).",
        "",
        "## Configuration comparison",
        "",
        "| Configuration | Tier accuracy | Review TP/FP/FN |",
        "|---|---|---|",
    ]
    labels = {
        "A_current": "A. Current: extraction + guardrails + rubric",
        "B_no_guardrails": "B. Ablation: guardrail caps removed",
        "C_structured_only": "C. Baseline: structured fields only, ignore message text",
        "D_llm": "D. LLM extractor (prompt pack v2)",
    }
    for key, label in labels.items():
        cfg = report["configurations"].get(key)
        if not cfg or cfg.get("status") == "not_run":
            lines.append(f"| {label} | not run (no LLM_API_KEY/LLM_MODEL) | — |")
        else:
            m = cfg["metrics"]
            rr = m["review_routing"]
            lines.append(f"| {label} | {m['correct']}/{m['n']} = {m['accuracy']:.1%} "
                         f"| {rr['tp']}/{rr['fp']}/{rr['fn']} |")
    lines += [
        "",
        "## Confusion matrix — configuration A (rows = expected, columns = predicted)",
        "",
        "| Expected \\ Predicted | Hot | Warm | Cold |",
        "|---|---|---|---|",
    ]
    for exp in TIERS:
        row = cm[exp]
        lines.append(f"| {exp} | {row['Hot']} | {row['Warm']} | {row['Cold']} |")
    lines += ["", "## Per-tier precision / recall — configuration A", "",
              "| Tier | Precision | Recall | Support |", "|---|---|---|---|"]
    for tier in TIERS:
        pt = cur["per_tier"][tier]
        lines.append(f"| {tier} | {pt['precision']} | {pt['recall']} | {pt['support']} |")
    lines += ["", f"## Failures — configuration A ({len(failures)})", ""]
    if failures:
        lines += ["| ID | Expected | Predicted | Score | Case |",
                  "|---|---|---|---|---|"]
        for f in failures:
            lines.append(f"| {f['id']} | {f['expected_tier']} | {f['predicted_tier']} "
                         f"| {f['score']} | {f['note']} |")
    else:
        lines.append("None.")
    lines.append("")
    return "\n".join(lines)


def main() -> None:
    cases = load_cases()
    current = run_pipeline(cases, HeuristicExtractor())
    configurations = {
        "A_current": {"metrics": metrics(current)},
        "B_no_guardrails": {"metrics": metrics(ablate_no_guardrails(current))},
        "C_structured_only": {"metrics": metrics(structured_only(cases))},
    }
    llm = LLMExtractor()
    if llm.enabled:
        configurations["D_llm"] = {
            "model": os.environ.get("LLM_MODEL"),
            "metrics": metrics(run_pipeline(cases, llm)),
        }
    else:
        configurations["D_llm"] = {"status": "not_run",
                                   "reason": "LLM_API_KEY/LLM_MODEL not set"}

    failures = [{k: r[k] for k in ("id", "source", "expected_tier",
                                   "predicted_tier", "score", "flags",
                                   "actions", "note")}
                for r in current if r["expected_tier"] != r["predicted_tier"]]
    review_misses = [r["id"] for r in current
                     if r["expected_review"] != r["predicted_review"]]
    report = {"configurations": configurations, "failures": failures,
              "review_routing_misses": review_misses}

    out_dir = Path(__file__).parent
    (out_dir / "results.json").write_text(json.dumps(report, indent=2))
    (out_dir / "results.md").write_text(render_markdown(report, failures))
    print(render_markdown(report, failures))
    print(f"Wrote {out_dir / 'results.json'} and {out_dir / 'results.md'}")


if __name__ == "__main__":
    main()
