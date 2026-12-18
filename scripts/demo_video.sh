#!/usr/bin/env bash
# Demo-video driver: posts the 4 required cases (Hot, Warm, Cold,
# adversarial) to a running server and prints compact summaries.
#
# Terminal 1:  rm -f data/leads.db && python3 app.py serve 8000
# Terminal 2:  bash scripts/demo_video.sh
set -euo pipefail
BASE="${BASE:-http://127.0.0.1:8000}"
cd "$(dirname "$0")/.."

summarise() {
  python3 -c '
import json, sys
d = json.load(sys.stdin)
lead = d.get("lead") or {}
print("  status :", d["status"])
print("  lead   :", lead.get("name") or lead.get("instagram_handle"),
      "| score", lead.get("score"), "| tier", lead.get("tier"),
      "| flags", lead.get("flags"))
print("  need   :", lead.get("need"), "| budget", lead.get("budget"),
      "| timeline_days", lead.get("timeline_days"))
print("  actions:", d["actions"])
for reason in lead.get("score_reasons", []):
    print("   ", reason)
'
}

echo "== 1. HOT lead (Instagram DM) =="
curl -s -X POST "$BASE/webhooks/instagram" -H 'Content-Type: application/json' \
  -d @samples/01_instagram_hot.json | summarise
read -r -p "   [Enter for next case] " _

echo "== 2. WARM lead (website form) =="
curl -s -X POST "$BASE/webhooks/website" -H 'Content-Type: application/json' \
  -d @samples/02_website_warm.json | summarise
read -r -p "   [Enter for next case] " _

echo "== 3. COLD lead (vague Instagram DM) =="
curl -s -X POST "$BASE/webhooks/instagram" -H 'Content-Type: application/json' \
  -d @samples/04_instagram_cold.json | summarise
read -r -p "   [Enter for next case] " _

echo "== 4. ADVERSARIAL lead (prompt injection) =="
curl -s -X POST "$BASE/webhooks/instagram" -H 'Content-Type: application/json' \
  -d @samples/05_instagram_injection.json | summarise
read -r -p "   [Enter for CRM state] " _

echo "== CRM: deduplicated leads, best score first =="
curl -s "$BASE/leads" | python3 -c '
import json, sys
for lead in json.load(sys.stdin)["leads"]:
    name = lead.get("name") or lead.get("instagram_handle")
    print("  #%s %s score=%s tier=%s status=%s" % (
        lead["id"], name, lead["score"], lead["tier"], lead["status"]))'

echo "== Human review queue =="
curl -s "$BASE/review-queue" | python3 -c '
import json, sys
for item in json.load(sys.stdin)["review_queue"]:
    print(" ", item["type"], "-", item["detail"])'
