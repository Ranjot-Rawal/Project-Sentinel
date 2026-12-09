# PROJECT SENTINEL
**Human-in-the-Loop Risk & Recovery Control Plane**

PROJECT SENTINEL is an execution-risk governance system that detects project delays and blockers deterministically, uses **IBM watsonx.ai** (`ibm/granite-4-h-small`) to generate targeted recovery plans, enforces explicit human sign-off on every recommendation, and records an immutable audit trail in **IBM Cloudant**.

---

## Deliverables & Documentation
* **Problem Statement:** [problemstatement.pdf](./problemstatement.pdf)
* **Project Presentation:** [projectpresentation.pptx](./projectpresentation.pptx)
* **Sample Task Dataset:** [sentinel_tasks.json](./sentinel_tasks.json)

---

## Core Architecture & Workflow
1. **Input & Schema Guardrails (`app.py`, `sentinel/analyser.py`):** Validates uploaded or pasted JSON payloads, enforces size limits (`MAX_UPLOAD_BYTES`), and caps task volume (`MAX_TASKS_PER_UPLOAD`).
2. **Deterministic Risk Engine (`sentinel/analyser.py`):** Evaluates overdue days, completion progress, and task blockers using transparent rule-based scoring (`LOW`, `MEDIUM`, `HIGH`) before any generative AI call runs.
3. **AI Recovery Copilot (`IBM watsonx.ai`):** Passes verified risk findings to `ibm/granite-4-h-small` to draft an executive recovery summary and owner-specific mitigation actions.
4. **Human-in-the-Loop Governance (`app.py`):** Requires operators to explicitly **Approve** or **Reject** each proposed action (`action_0`, `action_1`, ...) before persistence.
5. **Immutable Audit Storage (`IBM Cloudant`):** Saves complete run snapshots (`tasks`, `assessment`, `plan`, and `approvals`) to the `sentinel_runs` NoSQL database.

---

## Repository Structure
```text
├── app.py                      # Streamlit control-plane UI & HITL approval workflow
├── sentinel/
│   ├── analyser.py             # Guardrails, deterministic risk scoring & watsonx.ai integration
│   └── database.py             # IBM Cloudant persistence layer (sentinel_runs)
├── sentinel_tasks.json         # Sample 7-task JSON payload for testing
├── problemstatement.pdf        # Problem statement & solution overview document
├── projectpresentation.pptx    # Project presentation deck
└── README.md                   # Repository overview & setup guide
