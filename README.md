# Agentic Lead Automation MVP

An MVP for automating lead evaluation and classification. It uses a structured workflow and prompt-based logic to assess incoming leads.

## Project overview

The project explores how an AI-assisted workflow can help evaluate leads against defined criteria and produce consistent classifications.

## Evaluation

The system classified **31 of 36 synthetic leads correctly**, an accuracy of **86.1%**.

This result is an initial evaluation, not a guarantee of performance on real-world leads. The evaluation also highlighted weaknesses, including susceptibility to social-engineering-style inputs.

## Repository contents

- `leadflow_core_logic.py` — core lead evaluation logic
- `evaluation_dataset.xlsx` — synthetic evaluation dataset
- `prompt_pack.md` — prompts used in the workflow
- `workflow_architecture.md` — workflow design and architecture
- `reflection.md` — project reflection and lessons learned

## Getting started

1. Clone the repository.
2. Follow the project-specific setup instructions, if provided.
3. Run the workflow using the project’s core logic.

## Limitations and next steps

This is a prototype evaluated on a small synthetic dataset. Further work should test it with broader, realistic examples and strengthen its handling of misleading or adversarial inputs.

## Extending the project

The MVP can be extended by improving the evaluation criteria, expanding the test dataset, and adding safeguards for uncertain or potentially manipulative inputs.
