"""Schema-validated extraction contract.

Whatever produces the extraction -- the built-in heuristic extractor or an
LLM -- its output is untrusted until it passes ``LeadExtraction.validate``.
Missing information must be ``None``; nothing here invents values.
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
ALLOWED_INTENTS = {
    "buy", "pricing", "demo", "quote", "consultation",
    "support", "partnership", "job", "other", "spam",
}
ALLOWED_FLAGS = {"prompt_injection", "spam", "opt_out", "abusive"}


class ValidationError(ValueError):
    """Raised when an extraction does not satisfy the schema."""


def normalize_email(value: str | None) -> str | None:
    if not value:
        return None
    value = value.strip().lower()
    return value or None


def normalize_phone(value: str | None) -> str | None:
    """Normalize to a dedupe-friendly form.

    Keeps a leading ``+`` (E.164-ish) and digits only. A bare 10-digit
    Indian mobile gets ``+91`` so ``98XXXXXXXX`` and ``+91 98XXXXXXXX``
    dedupe to the same lead. Adjust the default country code for your market.
    """
    if not value:
        return None
    raw = str(value).strip()
    digits = re.sub(r"\D", "", raw)
    if not digits:
        return None
    if raw.startswith("+"):
        return "+" + digits
    if len(digits) == 10:
        return "+91" + digits
    if len(digits) == 12 and digits.startswith("91"):
        return "+" + digits
    if len(digits) == 11 and digits.startswith("1"):
        return "+" + digits
    return digits


def normalize_handle(value: str | None) -> str | None:
    if not value:
        return None
    value = value.strip().lstrip("@").lower()
    return value or None


@dataclass
class LeadExtraction:
    name: str | None = None
    email: str | None = None
    phone: str | None = None
    instagram_handle: str | None = None
    company: str | None = None
    location: str | None = None
    need: str | None = None
    intent: str = "other"
    budget: float | None = None
    currency: str | None = None
    timeline_days: int | None = None
    consent_to_contact: bool = False
    confidence: float = 0.5
    flags: list[str] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict) -> "LeadExtraction":
        if not isinstance(data, dict):
            raise ValidationError("extraction must be a JSON object")
        known = {f for f in cls.__dataclass_fields__}  # type: ignore[attr-defined]
        unknown = set(data) - known
        if unknown:
            raise ValidationError(f"unknown fields in extraction: {sorted(unknown)}")
        obj = cls(**data)
        obj.validate()
        return obj

    def validate(self) -> None:
        # Normalize first, then check.
        self.email = normalize_email(self.email)
        self.phone = normalize_phone(self.phone)
        self.instagram_handle = normalize_handle(self.instagram_handle)
        for attr in ("name", "company", "location", "need", "currency"):
            val = getattr(self, attr)
            if val is not None:
                if not isinstance(val, str):
                    raise ValidationError(f"{attr} must be a string or null")
                val = val.strip()[:300] or None
                setattr(self, attr, val)
        if self.email and not EMAIL_RE.match(self.email):
            raise ValidationError(f"invalid email: {self.email!r}")
        if self.phone and not (7 <= len(re.sub(r"\D", "", self.phone)) <= 15):
            raise ValidationError(f"invalid phone: {self.phone!r}")
        if self.intent not in ALLOWED_INTENTS:
            raise ValidationError(f"invalid intent: {self.intent!r}")
        if self.budget is not None:
            if isinstance(self.budget, bool) or not isinstance(self.budget, (int, float)):
                raise ValidationError("budget must be a number or null")
            if self.budget < 0:
                raise ValidationError("budget must be >= 0")
            self.budget = float(self.budget)
        if self.timeline_days is not None:
            if isinstance(self.timeline_days, bool) or not isinstance(self.timeline_days, int):
                raise ValidationError("timeline_days must be an integer or null")
            if not (0 <= self.timeline_days <= 3650):
                raise ValidationError("timeline_days out of range")
        if not isinstance(self.consent_to_contact, bool):
            raise ValidationError("consent_to_contact must be a boolean")
        if isinstance(self.confidence, bool) or not isinstance(self.confidence, (int, float)):
            raise ValidationError("confidence must be a number")
        if not (0.0 <= float(self.confidence) <= 1.0):
            raise ValidationError("confidence must be between 0 and 1")
        self.confidence = float(self.confidence)
        if not isinstance(self.flags, list) or any(f not in ALLOWED_FLAGS for f in self.flags):
            raise ValidationError(f"flags must be a subset of {sorted(ALLOWED_FLAGS)}")
        self.flags = sorted(set(self.flags))

    def to_dict(self) -> dict:
        return asdict(self)
