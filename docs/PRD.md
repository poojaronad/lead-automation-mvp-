# Mini PRD — Agentic Lead Automation

## Problem

Small businesses receive enquiries where customers already are — Instagram
DMs and website forms — but triage is manual. Hot leads wait behind spam
and vague messages, the same person enquiring twice becomes two CRM rows,
and follow-up depends on whoever happens to check the inbox. Response
speed and consistency, not lead volume, are usually the bottleneck.

## Users

- **Owner / sales rep** (primary): wants a short, trustworthy list of who
  to contact first, and why.
- **Operator / admin**: handles the exceptions the system is unsure about.
- **Lead** (indirect): expects a fast, relevant reply — and no messages
  they never consented to.

## Product

A five-stage pipeline — **Capture → Qualify → Store → Score → Act** —
that turns raw enquiries from at least two sources into deduplicated,
scored CRM records with a routed next step:

1. **Capture** Instagram-style and website-style webhook payloads; store
   the raw payload immutably with an idempotency key.
2. **Qualify** by extracting structured fields (name, contact, need,
   intent, budget, timeline, consent, confidence, risk flags) into a
   strict schema. Extraction may be heuristic or LLM-based; output is
   validated either way, and missing data stays null.
3. **Store** one deduplicated lead per person (email / phone / handle),
   with every interaction kept.
4. **Score** Hot / Warm / Cold with a deterministic, explainable rubric.
5. **Act**: Hot → notify sales, assign owner, draft reply for approval;
   Warm → follow-up task and one qualifying question; Cold → nurture
   only with consent, otherwise archive; risky or uncertain → human
   handover. Nothing is ever sent automatically in v1.

## Goals and success metrics

| Goal | Metric | Target |
|---|---|---|
| No lead lost | Captured payloads reaching a terminal status | 100% (incl. failures → review queue) |
| Fast Hot response | Hot lead → sales notification | < 1 minute, 1-hour first-response SLA |
| Trustworthy triage | Tier accuracy on labelled evaluation set | ≥ 85% (measured: 86.1%, see evaluation report) |
| Safe automation | Auto-sent messages without approval/consent | 0 |
| Clean CRM | Duplicate leads from cross-source enquiries | 0 for matching email/phone/handle |

## Non-goals (v1)

Real Instagram/Meta integration, actually sending messages, payments or
booking, multi-tenant accounts, and a polished dashboard. Actions are
recorded as pending work items at exactly the seam where Slack / email /
WhatsApp sends would attach.

## Key decisions

- **Deterministic scoring, model-extracted signals.** The LLM (when
  enabled) only extracts; rules score. This keeps every score auditable
  and prevents a lead from talking the system into Hot.
- **Guardrails over cleverness.** Prompt injection, spam, and opt-outs
  are flagged deterministically, score-capped, and handed to a human.
  Consent gates all outreach; drafts require approval.
- **SQLite first.** Zero-dependency and demo-friendly; the schema and
  dedupe indexes port directly to Supabase/Postgres.
- **Simulated sources.** Instagram-style payloads exercise the real
  pipeline without Meta app review; the webhook contract is the
  integration point.

## Risks and mitigations

| Risk | Mitigation |
|---|---|
| LLM hallucinates contact details | Schema validation, null rule, confidence, human review on low confidence |
| Adversarial leads game the score | Guardrail caps, deterministic scoring, review queue |
| Messaging without consent | Consent flag, opt-out suppression, approval-gated drafts |
| Duplicate / fused identities | Unique dedupe keys; multi-lead key conflicts go to human review |
| Extractor downtime | Raw payload stored first; retries, then heuristic fallback |

## Roadmap

v1.1: real LLM extraction evaluated against the harness; Slack/email
notification sends. v1.2: Meta webhook + signature verification, simple
leads dashboard. v2: budget-adequacy and service-area scoring, Hinglish /
multilingual extraction, reply-approval UI, Supabase storage.
