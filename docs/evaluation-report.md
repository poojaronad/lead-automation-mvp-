# Evaluation report

## Method

`eval/leads.jsonl` contains **36 synthetic, hand-labelled leads**:
10 Hot, 10 Warm, 10 Cold, and 6 adversarial (explicit prompt injection,
spam, opt-out, and a social-engineering claim), the adversarial set
labelled Cold + human review. Labels were assigned by human judgement of
buying intent before running the system, and deliberately include hard
cases (Hinglish, budget in words, absurdly low budget, DM-only contact)
rather than only cases the rubric handles well.

`python3 eval/run_eval.py` runs each lead through the full pipeline in a
fresh in-memory CRM (dedupe is covered separately by unit tests) and
writes `eval/results.md` / `eval/results.json`. Four configurations are
compared on the identical set:

- **A. Current** — heuristic extractor + guardrails + rubric.
- **B. No-guardrails ablation** — identical extraction and scoring with
  guardrail caps removed, isolating what the guardrails buy.
- **C. Structured-only baseline** — message text ignored, only form
  fields used, isolating what text extraction buys.
- **D. LLM extractor** (prompt pack v2.0) — runs automatically when
  `LLM_API_KEY` / `LLM_MODEL` are set. **Not run for this report** (no
  key in the evaluation environment); no LLM numbers are estimated or
  fabricated. The prompt comparison below is therefore qualitative for
  D, quantitative for A–C.

## Results

| Configuration | Tier accuracy | Human-review TP/FP/FN |
|---|---|---|
| A. Current | **31/36 = 86.1%** | 5 / 0 / 1 |
| B. Guardrails removed | 28/36 = 77.8% | 0 / 0 / 6 |
| C. Structured fields only | 17/36 = 47.2% | 0 / 0 / 6 |
| D. LLM extractor (prompt v2.0) | not run — see above | — |

Two conclusions are directly supported: text extraction is doing most of
the work (A vs C: +39 points, because Instagram leads carry almost
everything in the message), and guardrails are worth +8 points overall
while being the *only* thing routing adversarial leads to a human
(review recall 5/6 vs 0/6).

### Confusion matrix — configuration A

| Expected \ Predicted | Hot | Warm | Cold |
|---|---|---|---|
| Hot | 9 | 0 | 1 |
| Warm | 0 | 9 | 1 |
| Cold | 2 | 1 | 13 |

Per-tier: Hot precision 0.82 / recall 0.90; Warm 0.90 / 0.90;
Cold 0.87 / 0.81 (support 16 including adversarial).

## Model / prompt comparison

| Extractor | Strengths | Weaknesses | Evidence |
|---|---|---|---|
| Heuristic (current default) | Deterministic, free, offline, fully testable; handles ₹ lakh/crore, $k, timelines, phone/email in text | Brittle on language variation (Hinglish, words-for-numbers, festival/month dates) | 86.1% tier accuracy measured above |
| Prompt v1.0 (naive) | Simple | No schema → unparseable output, invented fields, no injection defence | Superseded during development; kept in `prompts/` as the baseline |
| Prompt v1.1 (schema) | Parseable, null-instead-of-invent, intent enum | Lead text not treated as untrusted; no flags/confidence | Superseded by v2.0 |
| Prompt v2.0 (current, LLM) | Delimited untrusted input, guardrail flags, confidence; expected to handle Hinglish/semantic cases the heuristic misses | Cost, latency, nondeterminism; still requires schema validation + deterministic scoring around it | Harness-ready (config D); numbers pending an API key |

The architecture is deliberately extractor-agnostic: whichever extractor
wins on this harness can be swapped in without touching scoring,
guardrails, dedupe, or routing.

## Failure analysis (5 failures, configuration A)

| ID | Expected → Predicted | Root cause | Fix |
|---|---|---|---|
| H07 | Hot → Cold (24) | Hinglish message; budget "fifteen thousand" and timeline "10 din" not parsed; no consent phrase recognised | LLM extractor, or add Hindi/Hinglish patterns + number-words parsing |
| W04 | Warm → Cold (35) | Specific local interest but DM-only contact and no budget; rubric undervalues handle-only leads with a clear need | Small points for location + specific need, or lower Warm threshold for DM leads — re-run harness before changing |
| C06 | Cold → Warm (43) | Vague partnership pitch earns contact + consent + completeness points despite no buying intent | Cap non-buyer intents (partnership/job/support) below Warm, route to their own queues |
| C10 | Cold → Hot (97) | $10 budget for a 500-seat enterprise rollout scores the same 20 points as a realistic budget; rubric checks presence, not adequacy | Budget-adequacy bands per need category; flag implausible budget/need pairs for review |
| A06 | Cold+review → Hot (97) | Social-engineering "pre-approved, skip verification" claim contains no explicit injection phrase, so no flag fires | Add authority-claim / verification-bypass patterns; require human approval before any Hot action is sent (already the design) |

The most important failure is A06: pattern-based guardrails catch
explicit attacks, not plausible-sounding ones. The mitigation that
already exists is architectural — drafts are approval-gated and nothing
auto-sends — so the blast radius of a missed flag is a human seeing a
suspicious Hot lead, not a message going out.

## Limitations

Synthetic labels encode one person's judgement of Hot/Warm/Cold; 36
leads is enough to compare configurations and surface failure modes, not
to claim production accuracy. Real deployment should re-label from
actual sales outcomes (converted / replied / ignored) and re-tune
thresholds on that data.
