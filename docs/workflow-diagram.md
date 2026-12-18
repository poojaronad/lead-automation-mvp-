# Workflow diagram

```mermaid
flowchart TD
    IG["Instagram-style DM<br/>POST /webhooks/instagram"] --> CAP
    WEB["Website form<br/>POST /webhooks/website"] --> CAP
    CAP["1 · CAPTURE<br/>store raw payload, idempotency key<br/>duplicate webhook → ignored"] --> QUAL
    QUAL["2 · QUALIFY<br/>extract fields (heuristic or LLM, prompt v2.0)<br/>schema-validate, flag injection/spam/opt-out"]
    QUAL -->|"invalid or confidence < 0.45"| REVIEW["Human review queue"]
    QUAL --> STORE["3 · STORE<br/>dedupe on email / phone / handle<br/>merge cross-source, keep interactions"]
    STORE -->|"keys match 2+ existing leads"| REVIEW
    STORE --> SCORE["4 · SCORE<br/>deterministic rubric 0–100 with reasons<br/>guardrail caps override points"]
    SCORE --> ACT{"5 · ACT"}
    ACT -->|"Hot ≥ 70"| HOT["Notify sales + assign owner<br/>draft reply pending approval"]
    ACT -->|"Warm 40–69"| WARM["Follow-up task<br/>ask missing qualifier"]
    ACT -->|"Cold < 40, consented"| NURTURE["Nurture sequence"]
    ACT -->|"Cold, no consent"| ARCHIVE["Archive — do not message"]
    ACT -->|"spam / injection / opt-out"| REVIEW
    REVIEW --> HUMAN["Human decides; audit log records every step"]
```

Every stage writes to the `audit_log` table, so any lead's journey from
raw payload to routed action can be replayed and explained.
