"""Score step: deterministic, explainable Hot / Warm / Cold rubric.

The extractor (heuristic or LLM) supplies signals; rules assign points.
That split is deliberate: scoring stays testable, auditable, and immune
to a lead talking the model into a higher score.
"""
from __future__ import annotations

HOT_THRESHOLD = 70
WARM_THRESHOLD = 40
HIGH_INTENTS = {"buy", "demo", "quote", "pricing", "consultation"}


def score_lead(lead: dict) -> tuple[int, str, list[str]]:
    """Score a stored lead dict. Returns (score 0-100, tier, reasons)."""
    score = 0
    reasons: list[str] = []

    # Contactability (20)
    if lead.get("email") or lead.get("phone"):
        score += 20
        reasons.append("+20 reachable by email/phone")
    elif lead.get("instagram_handle"):
        score += 10
        reasons.append("+10 reachable only via Instagram DM")
    else:
        reasons.append("+0 no contact method")

    # Budget stated (20)
    if lead.get("budget"):
        score += 20
        reasons.append(f"+20 budget stated ({(lead.get('currency') or '')} {lead['budget']:,.0f})".replace("( ", "("))
    else:
        reasons.append("+0 no budget stated")

    # Timeline (20)
    days = lead.get("timeline_days")
    if days is not None and days <= 30:
        score += 20
        reasons.append(f"+20 timeline <= 30 days ({days}d)")
    elif days is not None and days <= 90:
        score += 12
        reasons.append(f"+12 timeline <= 90 days ({days}d)")
    elif days is not None and days <= 180:
        score += 6
        reasons.append(f"+6 timeline <= 180 days ({days}d)")
    else:
        reasons.append("+0 no near-term timeline")

    # Intent + specific need (20)
    if lead.get("intent") in HIGH_INTENTS and lead.get("need"):
        score += 20
        reasons.append(f"+20 clear intent ({lead['intent']}) with specific need")
    elif lead.get("intent") in HIGH_INTENTS:
        score += 12
        reasons.append(f"+12 intent ({lead['intent']}) but vague need")
    elif lead.get("need"):
        score += 6
        reasons.append("+6 need stated, intent unclear")
    else:
        reasons.append("+0 vague enquiry")

    # Consent (10)
    if lead.get("consent_to_contact"):
        score += 10
        reasons.append("+10 consented to contact")

    # Completeness (10)
    completeness = sum(1 for f in ("name", "company", "location") if lead.get(f))
    points = {0: 0, 1: 4, 2: 7, 3: 10}[completeness]
    score += points
    if points:
        reasons.append(f"+{points} profile completeness ({completeness}/3)")

    # Guardrail caps: flags override points, always.
    flags = lead.get("flags") or []
    if "spam" in flags or lead.get("intent") == "spam":
        reasons.append("capped: spam")
        return 0, "Cold", reasons
    if "prompt_injection" in flags:
        score = min(score, 20)
        reasons.append("capped at 20: prompt-injection attempt, human review")
    if "opt_out" in flags:
        score = min(score, 10)
        reasons.append("capped at 10: opted out of contact")
    if not (lead.get("email") or lead.get("phone") or lead.get("instagram_handle")):
        score = min(score, WARM_THRESHOLD - 1)
        reasons.append("capped below Warm: no way to reach them")

    score = max(0, min(100, score))
    tier = "Hot" if score >= HOT_THRESHOLD else "Warm" if score >= WARM_THRESHOLD else "Cold"
    return score, tier, reasons
