# Reflection

> Draft — personalise this in your own words before submitting; markers
> can tell, and half a page of honest specifics beats a polished generic.

The most useful decision in this project was also the least glamorous:
the model does not get to decide. Extraction can be done by heuristics or
an LLM, but scoring is a deterministic rubric with stored reasons, and
guardrail flags are checked by plain pattern matching on top of whatever
the extractor returns. I started out imagining an "agent" that reads a DM
and acts; building the adversarial cases — a lead literally instructing
the system to mark itself Hot — made it obvious that autonomy without a
hard boundary is a liability in anything that touches customers. The
agent's job is to prepare work (extract, dedupe, draft, route); a human
approves anything that leaves the building.

The evaluation harness taught me more than the pipeline did. Writing 36
labelled leads forced me to say what Hot actually means, and the five
failures were more informative than the 31 passes: Hinglish with the
budget in words, a $10 budget for an enterprise rollout that the rubric
rewards like any other budget, and a social-engineering message with no
injection phrase that sailed through as Hot. Each failure points at a
concrete v2 fix rather than a vague "improve the AI".

If I had another week I would run the LLM extractor through the same
harness and compare it honestly against the heuristic baseline, add
budget-adequacy and service-area checks to scoring, and wire one real
notification channel behind the approval step. The main lesson I am
taking away: in applied AI, the schema, the rubric, the dedupe keys and
the review queue *are* the product — the model is a replaceable part
inside them.
