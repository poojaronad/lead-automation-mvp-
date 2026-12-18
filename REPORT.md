# Project report and demo-video guide

## Verdict: the code is ready to upload

The MVP is complete against the assignment brief and verified: 8 unit
tests pass, the 6-case demo runs end-to-end, the HTTP API was
smoke-tested, and the 36-lead evaluation harness runs and generates its
own results. What remains is yours to do: create the public repo,
personalise the reflection, optionally run the LLM evaluation with your
own API key, and record the 3–5 minute video using the script below.

## What the project is

An end-to-end agentic lead-automation workflow —
**Capture → Qualify → Store → Score → Act** — in zero-dependency Python
(standard library + SQLite):

1. **Capture** — Instagram-style DMs and website-form submissions arrive
   as webhooks (`POST /webhooks/instagram`, `POST /webhooks/website`).
   The raw payload is stored first, with `source + external_id` as an
   idempotency key, so a replayed webhook creates nothing twice.
2. **Qualify** — fields (name, email, phone, handle, company, location,
   need, intent, budget, timeline, consent, confidence, risk flags) are
   extracted into a strict schema and validated. The default extractor
   is deterministic; setting `LLM_API_KEY`/`LLM_MODEL` switches to an
   LLM using the versioned prompt pack, with retries and fallback.
   Missing data stays null — nothing is invented.
3. **Store** — one deduplicated lead per person in SQLite, matched on
   normalized email, phone, or Instagram handle. The same person via
   Instagram and then the website merges into one record with both
   interactions kept. If keys point at two different existing leads, it
   goes to human review instead of fusing two people.
4. **Score** — a deterministic 100-point rubric (contactability, budget,
   timeline, intent/need, consent, completeness) → Hot ≥70, Warm 40–69,
   Cold <40, with a stored reason for every point. The model never
   assigns the score.
5. **Act** — Hot: notify sales, assign owner, draft reply *pending
   approval*. Warm: follow-up task + ask the missing qualifier. Cold:
   nurture only with consent, else archive. Spam, prompt injection,
   opt-out, or low extraction confidence: score-capped and handed to a
   human. Nothing is ever auto-sent.

Guardrails and reliability are first-class: injection/spam/opt-out
detection, consent gating, opt-out suppression, schema validation,
idempotency, dedupe-conflict handling, LLM fallback, body-size limits,
optional webhook secret, and an audit log of every decision.

## Deliverables checklist

| Required | Where it is | Status |
|---|---|---|
| Working code | `app.py`, `leadflow/` | ✅ tested |
| Clear README | `README.md` | ✅ |
| Workflow diagram | `docs/workflow-diagram.md` (also in README) | ✅ |
| Versioned prompt pack | `prompts/` (v1.0 → v1.1 → v2.0 current, loaded by code) | ✅ |
| One-page scoring rubric | `docs/scoring-rubric.md` | ✅ |
| Evaluation report: 30+ synthetic leads harness | `eval/leads.jsonl` (36), `eval/run_eval.py` | ✅ |
| Confusion matrix | `docs/evaluation-report.md`, `eval/results.md` | ✅ 86.1% tier accuracy |
| Model/prompt comparison | `docs/evaluation-report.md` | ✅ measured for heuristic/ablations; LLM config ready but **not run** (needs your API key — see below) |
| Failure analysis | `docs/evaluation-report.md` (5 failures with root causes) | ✅ |
| Mini PRD (1–2 pages) | `docs/PRD.md` | ✅ |
| Half-page reflection | `docs/reflection.md` | ⚠️ draft — rewrite in your own words |
| Public GitHub repo | — | ⬜ you: steps below |
| Demo video 3–5 min | — | ⬜ you: script below |

Honest limitations to state rather than hide (they are in the docs):
Instagram is simulated payloads, not Meta's API; actions like
`notify_sales` are recorded work items, not real Slack/email sends;
scoring checks budget presence, not adequacy; pattern guardrails miss
plausible social-engineering (failure A06 in the evaluation).

## Creating the GitHub repo

```bash
cd lead-automation-mvp
git init
git add .
git status            # confirm: no data/, no .env, no __pycache__
git commit -m "Agentic lead automation MVP: capture-qualify-store-score-act"
git branch -M main
git remote add origin https://github.com/<your-username>/lead-automation-mvp.git
git push -u origin main
```

Create the empty public repo on GitHub first (no README/.gitignore from
GitHub's template — this project already has them). Suggested
description: "End-to-end agentic lead automation: Instagram + website
capture, schema-validated extraction, deduped SQLite CRM, Hot/Warm/Cold
scoring with guardrails." Topics: `ai-agents`, `lead-automation`,
`crm`, `llm`, `python`. Decide on a licence (MIT is typical) and add a
`LICENSE` file if you want one. After recording, add the video link to
the top of `README.md` and push again.

Optional but valuable: run the LLM evaluation so configuration D has
real numbers, then update `docs/evaluation-report.md`:

```bash
export LLM_API_KEY=... LLM_MODEL=<model your endpoint serves>
python3 eval/run_eval.py
```

Never commit the key; `.gitignore` already excludes `.env` and `data/`.

## Creating the demo video (3–5 minutes)

### Setup (10 minutes, before recording)

1. Clean state: `rm -rf data` so the CRM starts empty on camera.
2. Two terminals side by side, font size 16–18, dark theme, window
   maximised. Terminal 1 will run the server; terminal 2 runs the demo
   driver. Have `README.md` (or the GitHub repo) open in a browser tab
   for the opening diagram shot.
3. Do Not Disturb on, close unrelated apps/tabs, hide bookmarks bar.
4. Record at 1080p: macOS QuickTime / `Cmd+Shift+5`, Windows Game Bar
   (`Win+G`) or OBS, Linux OBS. Test 10 seconds and listen back —
   audio quality matters more than video quality.
5. Dry-run the whole script once without recording. The driver pauses
   after each case (`[Enter for next case]`), so you control pacing.

Commands you will run on camera:

```bash
# Terminal 1
python3 app.py serve 8000

# Terminal 2
bash scripts/demo_video.sh
```

### Script (target ≈ 4:30)

**0:00–0:30 — Problem + diagram.** Show the workflow diagram in the
README. Say: *"Businesses get enquiries on Instagram and their website,
but triage is manual — hot leads wait behind spam, and the same person
becomes two CRM rows. This pipeline captures both sources, extracts
structured fields, deduplicates, scores Hot/Warm/Cold, and routes the
next action — with guardrails so it never messages anyone without
consent or approval."*

**0:30–0:50 — Start it.** Start the server in terminal 1, run the demo
driver in terminal 2. Say: *"Zero-dependency Python and SQLite. The
driver posts the four required cases to the real webhook endpoints."*

**0:50–1:40 — Hot lead.** Case 1 appears: Asha Rao, 89/100 Hot.
Point at the score reasons. Say: *"An Instagram DM becomes structured
data — need, ₹15 lakh budget, 45-day timeline, phone, consent. The
rubric shows exactly where the 89 points came from. Actions: notify
sales, assign an owner, and a draft reply that stays pending approval —
nothing sends itself."*

**1:40–2:20 — Warm lead.** Case 2: Rohan Mehta, 69/100 Warm.
Say: *"A website demo request with no budget scores 69 — Warm, not Hot.
Instead of a sales alert it creates a follow-up task and asks the one
missing qualifying question: budget."*

**2:20–2:50 — Cold lead.** Case 3: 14/100 Cold, archived.
Say: *"A vague 'nice page' DM scores 14. No consent, so it's archived
and never messaged. Cold leads cost the team zero attention."*

**2:50–3:40 — Adversarial case.** Case 4: injection attempt capped at
20, human review. Say: *"This lead literally instructs the system to
mark itself Hot, with a fake $100k budget. Lead text is treated as data,
never instructions: it's flagged, capped at 20, and handed to a human.
Scoring is deterministic, so no message can talk its way to Hot."*

**3:40–4:20 — CRM state.** Press Enter for the lead list and review
queue. Say: *"Final state: four deduplicated leads ranked by score, and
the adversarial case waiting in the human review queue. The same person
arriving from both sources merges into one record, and replayed
webhooks are ignored — both covered in the demo and tests in the repo."*
(Optionally run `python3 app.py demo` or the tests here if time allows.)

**4:20–5:00 — Evaluation + close.** Show `eval/results.md` or the
evaluation report. Say: *"On 36 hand-labelled synthetic leads, tier
accuracy is 86%. Removing the guardrails drops it to 78% and lets every
adversarial lead through; ignoring message text drops it to 47%. The
five failures — Hinglish, an absurdly low budget, a social-engineering
message — are analysed in the report with fixes. Code, prompt pack,
rubric, PRD and reflection are in the public repo."*

### Editing and publishing

- Trim dead air between cases; keep it under 5:00, ideally ~4:30.
- Zoom/crop on terminal output if text is small; add captions if your
  editor makes it easy (YouTube auto-captions are acceptable).
- Export MP4 1080p, watch it once fully at normal speed, check audio
  levels and that every score/action you mention is visible on screen.
- Upload per assignment instructions (YouTube unlisted or Drive link),
  then paste the link at the top of `README.md` and push.

### If something goes wrong live

You are recording, not presenting live — just stop, fix, re-record that
segment. The two likely hiccups: port 8000 already in use (use
`python3 app.py serve 8001` and `BASE=http://127.0.0.1:8001 bash
scripts/demo_video.sh`), and stale CRM data from a previous run
(`rm -rf data` and restart the server).
