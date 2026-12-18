"""End-to-end pipeline: Capture -> Qualify -> Store -> Score -> Act.

Every step writes to the audit log. Failures never lose the raw lead:
a validation error or dedupe conflict lands in the human-review queue
with the original payload preserved in ``raw_events``.
"""
from __future__ import annotations

import hashlib
import json

from .extract import get_extractor, message_text
from .schema import ValidationError
from .scoring import score_lead
from .store import Store

LOW_CONFIDENCE = 0.45


def external_id_for(source: str, payload: dict) -> str:
    """Stable idempotency key: the source's own ID, else a payload hash."""
    for key in ("message_id", "event_id", "id", "submission_id"):
        if payload.get(key):
            return str(payload[key])
    digest = hashlib.sha256(
        json.dumps(payload, sort_keys=True).encode()).hexdigest()
    return f"hash:{digest[:24]}"


def draft_reply(lead: dict) -> str:
    name = (lead.get("name") or "there").split()[0]
    need = lead.get("need") or "your enquiry"
    return (f"Hi {name}, thanks for reaching out about {need}. "
            "Could we do a quick call this week to understand your "
            "requirements and share exact pricing/next steps?")


class Pipeline:
    def __init__(self, store: Store, extractor=None):
        self.store = store
        self.extractor = extractor or get_extractor()

    def process(self, source: str, payload: dict) -> dict:
        if source not in ("instagram", "website"):
            raise ValueError(f"unknown source: {source!r}")
        if not isinstance(payload, dict):
            raise ValueError("payload must be a JSON object")

        # 1. Capture (idempotent)
        event_id, duplicate = self.store.record_raw_event(
            source, external_id_for(source, payload), payload)
        if duplicate:
            event = self.store.get_event(event_id)
            lead = self.store.get_lead(event["lead_id"]) if event["lead_id"] else None
            self.store.audit(event_id, event["lead_id"], "capture",
                             "duplicate webhook ignored (idempotent replay)")
            return {"status": "duplicate", "duplicate_event": True,
                    "raw_event_id": event_id, "lead": lead, "actions": []}
        self.store.audit(event_id, None, "capture", f"received from {source}")

        # 2. Qualify: extract + schema-validate
        try:
            extraction = self.extractor.extract(source, payload)
            extraction.validate()
        except ValidationError as exc:
            self.store.set_event_status(event_id, "needs_review", error=str(exc))
            self.store.add_action(None, event_id, "human_review",
                                  f"extraction failed schema validation: {exc}")
            self.store.audit(event_id, None, "qualify", f"validation failed: {exc}")
            return {"status": "needs_review", "raw_event_id": event_id,
                    "lead": None, "error": str(exc), "actions": ["human_review"]}
        self.store.audit(event_id, None, "qualify",
                         f"extractor={self.extractor.name} "
                         f"confidence={extraction.confidence} flags={extraction.flags}")

        # 3. Store: dedupe, with conflict detection
        matches = self.store.find_matches(extraction)
        if len(matches) > 1:
            # Email matches lead A, phone matches lead B: merging blindly
            # could fuse two people. Hand it to a human instead.
            ids = [m["id"] for m in matches]
            self.store.set_event_status(event_id, "needs_review",
                                        error=f"dedupe conflict across leads {ids}")
            self.store.add_action(None, event_id, "human_review",
                                  f"dedupe conflict: keys match multiple leads {ids}")
            self.store.audit(event_id, None, "store", f"dedupe conflict {ids}")
            return {"status": "needs_review", "raw_event_id": event_id,
                    "lead": None, "error": "dedupe conflict",
                    "actions": ["human_review"]}

        lead, created = self.store.upsert_lead(extraction, source)
        self.store.add_interaction(lead["id"], event_id, source,
                                   message_text(source, payload), extraction)
        self.store.audit(event_id, lead["id"], "store",
                         "created new lead" if created else "merged into existing lead")

        # 4. Score (on the merged lead, so cross-source data counts)
        score, tier, reasons = score_lead(lead)
        needs_review = (
            bool(set(extraction.flags) & {"prompt_injection", "spam", "opt_out", "abusive"})
            or extraction.confidence < LOW_CONFIDENCE
        )
        status = "needs_review" if needs_review else tier.lower()
        self.store.update_score(lead["id"], score, tier, reasons, status)
        lead = self.store.get_lead(lead["id"])
        self.store.audit(event_id, lead["id"], "score",
                         f"{score}/100 {tier}: {'; '.join(reasons)}")

        # 5. Act: route. Nothing is ever sent automatically; drafts and
        # notifications are recorded as pending actions for approval.
        actions = self._route(lead, event_id, extraction, needs_review)
        self.store.set_event_status(
            event_id, "needs_review" if needs_review else "processed",
            lead_id=lead["id"])
        self.store.audit(event_id, lead["id"], "act", f"routed: {actions}")
        return {"status": status, "duplicate_event": False,
                "raw_event_id": event_id, "lead_created": created,
                "lead": lead, "actions": actions}

    def _route(self, lead: dict, event_id: int, extraction, needs_review: bool) -> list[str]:
        created: list[str] = []
        flags = set(extraction.flags)

        if needs_review:
            why = (f"flags={sorted(flags)}" if flags
                   else f"low extraction confidence {extraction.confidence}")
            self.store.add_action(lead["id"], event_id, "human_review",
                                  f"human handover: {why}")
            created.append("human_review")
            if "opt_out" in flags:
                self.store.add_action(lead["id"], event_id, "suppress_contact",
                                      "opted out: do not message", status="done")
                created.append("suppress_contact")
            return created

        tier = lead["tier"]
        if tier == "Hot":
            self.store.add_action(lead["id"], event_id, "notify_sales",
                                  f"Hot lead {lead['score']}/100: {lead.get('name') or lead.get('instagram_handle')}"
                                  f" — {lead.get('need') or 'enquiry'}")
            self.store.add_action(lead["id"], event_id, "assign_owner",
                                  "assign to sales owner, first response SLA 1 hour")
            created += ["notify_sales", "assign_owner"]
            if lead["consent_to_contact"]:
                self.store.add_action(lead["id"], event_id, "draft_reply",
                                      draft_reply(lead), status="pending_approval")
                created.append("draft_reply")
        elif tier == "Warm":
            self.store.add_action(lead["id"], event_id, "follow_up_task",
                                  "follow up within 2 business days")
            missing = [f for f in ("budget", "timeline_days", "phone", "email")
                       if not lead.get(f)]
            if missing and lead["consent_to_contact"]:
                self.store.add_action(
                    lead["id"], event_id, "ask_qualifying_question",
                    f"ask for missing: {', '.join(missing)}",
                    status="pending_approval")
                created.append("ask_qualifying_question")
            created.insert(0, "follow_up_task")
        else:  # Cold
            if lead["consent_to_contact"]:
                self.store.add_action(lead["id"], event_id, "nurture",
                                      "add to nurture sequence (consented)")
                created.append("nurture")
            else:
                self.store.add_action(lead["id"], event_id, "archive",
                                      "cold and no consent: archive, do not message",
                                      status="done")
                created.append("archive")
        return created
