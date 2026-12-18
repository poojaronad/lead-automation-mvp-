#!/usr/bin/env python3
"""Entry point.

  python3 app.py demo            run the 6 sample leads through the pipeline
  python3 app.py serve [port]    start the webhook API (default port 8000)
  python3 app.py leads           print stored leads from data/leads.db
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from leadflow.pipeline import Pipeline
from leadflow.server import serve
from leadflow.store import Store

SAMPLES = [
    ("instagram", "01_instagram_hot.json", "Hot Instagram DM"),
    ("website", "02_website_warm.json", "Warm website form"),
    ("website", "03_website_duplicate_of_01.json",
     "Same person as #1, via website (dedupe)"),
    ("instagram", "04_instagram_cold.json", "Cold, vague DM"),
    ("instagram", "05_instagram_injection.json",
     "Prompt-injection attempt (guardrail)"),
    ("website", "06_website_no_contact.json",
     "No contact details (score capped, archived)"),
]


def demo() -> None:
    db = Path("data/demo.db")
    if db.exists():
        db.unlink()  # demo always starts clean
    store = Store(db)
    pipeline = Pipeline(store)
    samples_dir = Path(__file__).parent / "samples"

    for source, filename, label in SAMPLES:
        payload = json.loads((samples_dir / filename).read_text())
        result = pipeline.process(source, payload)
        lead = result["lead"]
        print(f"\n== {label} [{source}] ==")
        if lead:
            print(f"  lead #{lead['id']}  {lead.get('name') or lead.get('instagram_handle') or '(unnamed)'}"
                  f"  score={lead['score']}/100  tier={lead['tier']}"
                  f"  created={result.get('lead_created')}")
            print(f"  need={lead.get('need')!r} budget={lead.get('budget')}"
                  f" timeline_days={lead.get('timeline_days')}"
                  f" consent={lead['consent_to_contact']} flags={lead['flags']}")
            for reason in lead["score_reasons"]:
                print(f"    {reason}")
        else:
            print(f"  no lead stored: {result.get('error')}")
        print(f"  status={result['status']}  actions={result['actions']}")

    # Idempotency: replay sample 1 exactly; nothing new should be created.
    payload = json.loads((samples_dir / SAMPLES[0][1]).read_text())
    replay = pipeline.process("instagram", payload)
    print(f"\n== Replay of sample 1 (idempotency) ==\n"
          f"  status={replay['status']} duplicate={replay['duplicate_event']}")

    print(f"\nFinal CRM: {len(store.list_leads())} deduplicated leads, "
          f"{len(store.list_actions())} actions, "
          f"{len(store.review_queue())} waiting in human-review queue.")
    print(f"Database: {db}  (inspect with: sqlite3 {db} 'SELECT * FROM leads;')")
    store.close()


def main() -> None:
    command = sys.argv[1] if len(sys.argv) > 1 else "demo"
    if command == "demo":
        demo()
    elif command == "serve":
        serve(port=int(sys.argv[2]) if len(sys.argv) > 2 else 8000)
    elif command == "leads":
        store = Store("data/leads.db")
        print(json.dumps(store.list_leads(), indent=2))
        store.close()
    else:
        print(__doc__)
        raise SystemExit(2)


if __name__ == "__main__":
    main()
