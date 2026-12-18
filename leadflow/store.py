"""Store step: SQLite CRM with deduplication.

Tables:
  raw_events    every captured payload, immutable, idempotency key
  leads         one deduplicated row per person
  interactions  one row per message/form submission, linked to a lead
  actions       routed next steps (notify, follow-up, draft, handover...)
  audit_log     every pipeline decision, for explainability

Swap SQLite for Supabase/Postgres later: the dedupe keys and unique
indexes below map 1:1 onto Postgres partial unique indexes.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


SCHEMA = """
CREATE TABLE IF NOT EXISTS raw_events (
    id INTEGER PRIMARY KEY,
    source TEXT NOT NULL,
    external_id TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'received',
    error TEXT,
    lead_id INTEGER REFERENCES leads(id),
    received_at TEXT NOT NULL,
    UNIQUE(source, external_id)
);
CREATE TABLE IF NOT EXISTS leads (
    id INTEGER PRIMARY KEY,
    name TEXT, email TEXT, phone TEXT, instagram_handle TEXT,
    company TEXT, location TEXT, need TEXT, intent TEXT,
    budget REAL, currency TEXT, timeline_days INTEGER,
    consent_to_contact INTEGER NOT NULL DEFAULT 0,
    confidence REAL, flags_json TEXT NOT NULL DEFAULT '[]',
    score INTEGER, tier TEXT, score_reasons_json TEXT NOT NULL DEFAULT '[]',
    status TEXT NOT NULL DEFAULT 'new',
    sources_json TEXT NOT NULL DEFAULT '[]',
    first_seen_at TEXT NOT NULL, last_seen_at TEXT NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_leads_email
    ON leads(email) WHERE email IS NOT NULL;
CREATE UNIQUE INDEX IF NOT EXISTS idx_leads_phone
    ON leads(phone) WHERE phone IS NOT NULL;
CREATE UNIQUE INDEX IF NOT EXISTS idx_leads_handle
    ON leads(instagram_handle) WHERE instagram_handle IS NOT NULL;
CREATE TABLE IF NOT EXISTS interactions (
    id INTEGER PRIMARY KEY,
    lead_id INTEGER REFERENCES leads(id),
    raw_event_id INTEGER REFERENCES raw_events(id),
    source TEXT NOT NULL, message TEXT,
    extraction_json TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS actions (
    id INTEGER PRIMARY KEY,
    lead_id INTEGER REFERENCES leads(id),
    raw_event_id INTEGER REFERENCES raw_events(id),
    type TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'pending',
    detail TEXT, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY,
    raw_event_id INTEGER, lead_id INTEGER,
    step TEXT NOT NULL, detail TEXT, created_at TEXT NOT NULL
);
"""

LEAD_FIELDS = ["name", "email", "phone", "instagram_handle", "company",
               "location", "need", "intent", "budget", "currency",
               "timeline_days", "confidence"]


class Store:
    def __init__(self, db_path: str | Path = "data/leads.db"):
        self.db_path = str(db_path)
        if self.db_path != ":memory:":
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        # check_same_thread=False: the HTTP server handles requests on
        # worker threads and serializes access with a lock (see server.py).
        self.conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)
        self.conn.commit()

    def close(self):
        self.conn.close()

    # -- capture ---------------------------------------------------------
    def record_raw_event(self, source: str, external_id: str, payload: dict):
        """Insert a raw event. Returns (event_id, is_duplicate)."""
        try:
            cur = self.conn.execute(
                "INSERT INTO raw_events(source, external_id, payload_json, received_at)"
                " VALUES (?, ?, ?, ?)",
                (source, external_id, json.dumps(payload), now_iso()),
            )
            self.conn.commit()
            return cur.lastrowid, False
        except sqlite3.IntegrityError:
            row = self.conn.execute(
                "SELECT id FROM raw_events WHERE source=? AND external_id=?",
                (source, external_id),
            ).fetchone()
            return row["id"], True

    def set_event_status(self, event_id: int, status: str,
                         lead_id: int | None = None, error: str | None = None):
        self.conn.execute(
            "UPDATE raw_events SET status=?, lead_id=COALESCE(?, lead_id), error=? WHERE id=?",
            (status, lead_id, error, event_id),
        )
        self.conn.commit()

    def get_event(self, event_id: int) -> dict | None:
        row = self.conn.execute("SELECT * FROM raw_events WHERE id=?", (event_id,)).fetchone()
        return dict(row) if row else None

    # -- dedupe + upsert ---------------------------------------------------
    def find_matches(self, extraction) -> list[dict]:
        """Find existing leads matching any dedupe key."""
        clauses, params = [], []
        for field_name in ("email", "phone", "instagram_handle"):
            value = getattr(extraction, field_name)
            if value:
                clauses.append(f"{field_name}=?")
                params.append(value)
        if not clauses:
            return []
        rows = self.conn.execute(
            f"SELECT * FROM leads WHERE {' OR '.join(clauses)}", params
        ).fetchall()
        return [self._lead_dict(r) for r in rows]

    def upsert_lead(self, extraction, source: str) -> tuple[dict, bool]:
        """Create or merge a lead. Returns (lead, created).

        Merge rule: fill blanks, refresh need/intent/timeline with the
        newest non-null values, never overwrite known data with null.
        Caller must check for multi-lead conflicts first (see pipeline).
        """
        matches = self.find_matches(extraction)
        ts = now_iso()
        if not matches:
            cols = LEAD_FIELDS + ["consent_to_contact", "flags_json", "sources_json",
                                  "first_seen_at", "last_seen_at"]
            values = [getattr(extraction, f) for f in LEAD_FIELDS] + [
                int(extraction.consent_to_contact), json.dumps(extraction.flags),
                json.dumps([source]), ts, ts,
            ]
            cur = self.conn.execute(
                f"INSERT INTO leads({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})",
                values,
            )
            self.conn.commit()
            return self.get_lead(cur.lastrowid), True

        lead = matches[0]
        updates: dict = {}
        for f in LEAD_FIELDS:
            new_val = getattr(extraction, f)
            if new_val in (None, ""):
                continue
            if f == "intent" and new_val == "other" and lead.get("intent") not in (None, "other"):
                continue  # a vague follow-up must not downgrade a known intent
            if lead.get(f) in (None, "") or f in ("need", "intent", "timeline_days", "confidence"):
                updates[f] = new_val
        # Opt-out always wins; consent otherwise only ever upgrades.
        if "opt_out" in extraction.flags:
            updates["consent_to_contact"] = 0
        elif extraction.consent_to_contact:
            updates["consent_to_contact"] = 1
        merged_flags = sorted(set(lead["flags"]) | set(extraction.flags))
        updates["flags_json"] = json.dumps(merged_flags)
        sources = list(lead["sources"])
        if source not in sources:
            sources.append(source)
        updates["sources_json"] = json.dumps(sources)
        updates["last_seen_at"] = ts
        assignments = ", ".join(f"{k}=?" for k in updates)
        self.conn.execute(f"UPDATE leads SET {assignments} WHERE id=?",
                          [*updates.values(), lead["id"]])
        self.conn.commit()
        return self.get_lead(lead["id"]), False

    def update_score(self, lead_id: int, score: int, tier: str,
                     reasons: list[str], status: str):
        self.conn.execute(
            "UPDATE leads SET score=?, tier=?, score_reasons_json=?, status=? WHERE id=?",
            (score, tier, json.dumps(reasons), status, lead_id),
        )
        self.conn.commit()

    # -- interactions / actions / audit ------------------------------------
    def add_interaction(self, lead_id, event_id, source, message, extraction):
        self.conn.execute(
            "INSERT INTO interactions(lead_id, raw_event_id, source, message,"
            " extraction_json, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (lead_id, event_id, source, message,
             json.dumps(extraction.to_dict()), now_iso()),
        )
        self.conn.commit()

    def add_action(self, lead_id, event_id, action_type, detail, status="pending"):
        cur = self.conn.execute(
            "INSERT INTO actions(lead_id, raw_event_id, type, status, detail, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (lead_id, event_id, action_type, status, detail, now_iso()),
        )
        self.conn.commit()
        return cur.lastrowid

    def audit(self, event_id, lead_id, step, detail=""):
        self.conn.execute(
            "INSERT INTO audit_log(raw_event_id, lead_id, step, detail, created_at)"
            " VALUES (?, ?, ?, ?, ?)",
            (event_id, lead_id, step, detail, now_iso()),
        )
        self.conn.commit()

    # -- reads ---------------------------------------------------------------
    def _lead_dict(self, row: sqlite3.Row) -> dict:
        lead = dict(row)
        lead["flags"] = json.loads(lead.pop("flags_json"))
        lead["score_reasons"] = json.loads(lead.pop("score_reasons_json"))
        lead["sources"] = json.loads(lead.pop("sources_json"))
        lead["consent_to_contact"] = bool(lead["consent_to_contact"])
        return lead

    def get_lead(self, lead_id: int) -> dict | None:
        row = self.conn.execute("SELECT * FROM leads WHERE id=?", (lead_id,)).fetchone()
        return self._lead_dict(row) if row else None

    def list_leads(self) -> list[dict]:
        rows = self.conn.execute(
            "SELECT * FROM leads ORDER BY score DESC, last_seen_at DESC").fetchall()
        return [self._lead_dict(r) for r in rows]

    def list_actions(self, status: str | None = None) -> list[dict]:
        if status:
            rows = self.conn.execute(
                "SELECT * FROM actions WHERE status=? ORDER BY id DESC", (status,)).fetchall()
        else:
            rows = self.conn.execute("SELECT * FROM actions ORDER BY id DESC").fetchall()
        return [dict(r) for r in rows]

    def review_queue(self) -> list[dict]:
        rows = self.conn.execute(
            "SELECT * FROM actions WHERE type='human_review' AND status='pending'"
            " ORDER BY id DESC").fetchall()
        return [dict(r) for r in rows]
