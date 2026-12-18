# Prompt pack (versioned)

Extraction prompts for the optional LLM extractor (`leadflow/extract.py`).
The code loads the current version at startup; bump `PROMPT_VERSION` there
when promoting a new prompt, and record the change below.

| Version | File | Status | What changed |
|---|---|---|---|
| 1.0 | `extraction-v1.0.md` | Superseded | Naive first draft: free-form fields, no schema, no guardrails. Kept to show the baseline the evaluation compares against |
| 1.1 | `extraction-v1.1.md` | Superseded | Added the exact JSON schema, intent enum, and "null, never invent" rule after v1.0 produced unparseable / hallucinated fields |
| 2.0 | `extraction-v2.0.md` | **Current** | Treats lead text as untrusted data (delimited, never instructions), asks for guardrail flags + confidence, consent and opt-out handling |

Design rules that apply to every version from 1.1 on:

1. Output is untrusted until it passes `LeadExtraction.validate()` in
   `leadflow/schema.py` — the prompt asks, the schema enforces.
2. The model extracts signals only. Scoring is deterministic
   (`leadflow/scoring.py`), so no prompt can talk a lead into Hot.
3. Deterministic guardrail flags (injection / spam / opt-out regexes) run
   on top of model output, so a missed flag in the model is still caught.
4. Any prompt change must be re-run through `python3 eval/run_eval.py`
   (with `LLM_API_KEY`/`LLM_MODEL` set for configuration D) before it
   replaces the current version.
