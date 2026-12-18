# Scoring rubric (one page)

Every lead is scored 0–100 from extracted signals by deterministic rules
in `leadflow/scoring.py`. The extractor (heuristic or LLM) supplies the
signals; it never assigns the score. Each point awarded is stored as a
human-readable reason on the lead.

## Points

| Signal | Points | Rule |
|---|---:|---|
| Contactability | 20 / 10 / 0 | Email or phone = 20; Instagram handle only = 10; none = 0 |
| Budget | 20 / 0 | Any stated budget = 20 (adequacy vs. need is a known v1 gap) |
| Timeline | 20 / 12 / 6 / 0 | ≤30 days = 20; ≤90 = 12; ≤180 = 6; later/unknown = 0 |
| Intent + need | 20 / 12 / 6 / 0 | Buying intent (buy/demo/quote/pricing/consultation) with a specific need = 20; intent only = 12; need only = 6 |
| Consent | 10 / 0 | Explicit consent to contact = 10 |
| Completeness | 0–10 | Name / company / location present: 1 → 4, 2 → 7, 3 → 10 |

## Tiers and routing

| Tier | Score | Action |
|---|---|---|
| **Hot** | ≥ 70 | Notify sales, assign owner (1-hour SLA), draft reply pending approval if consented |
| **Warm** | 40–69 | Follow-up task within 2 business days; ask for the missing qualifier (budget/timeline/contact) if consented |
| **Cold** | < 40 | Nurture sequence only with consent; otherwise archive and do not message |
| **Human review** | any | Overrides tier routing when flagged or low-confidence (below) |

## Guardrail caps (override points, always)

| Condition | Effect |
|---|---|
| Spam | Score 0, human review |
| Prompt-injection attempt | Capped at 20, human review |
| Opt-out | Capped at 10, consent forced false, contact suppressed, human review |
| No contact method at all | Capped at 39 (below Warm) |
| Extraction confidence < 0.45 | Human review regardless of tier |

## Worked examples (from `samples/`)

- **89 Hot** — interiors DM: phone 20 + ₹15 lakh budget 20 + 45-day
  timeline 12 + pricing intent with need 20 + consent 10 + profile 7.
- **69 Warm** — demo form: email 20 + no budget 0 + 90-day timeline 12 +
  demo intent 20 + consent 10 + profile 7. Next action: ask for budget.
- **14 Cold** — "nice page, what do you do?": handle 10 + profile 4.
- **20 capped** — injection attempt with a fake $100k budget: points
  would exceed 90, guardrail caps it and routes to a human.

## Tuning

Weights and thresholds live in `leadflow/scoring.py`
(`HOT_THRESHOLD = 70`, `WARM_THRESHOLD = 40`). Change them only with a
re-run of `python3 eval/run_eval.py` so the effect on the 36 labelled
leads is visible before the change ships.
