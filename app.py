import json
import os
from datetime import datetime, timezone
from typing import Any, Dict, List

import streamlit as st
from dotenv import load_dotenv

from sentinel.analyser import (
    deterministic_risk_assessment,
    enforce_task_guardrails,
    generate_recovery_plan_with_watsonx,
)
from sentinel.database import CloudantStore

load_dotenv()

st.set_page_config(
    page_title="PROJECT SENTINEL",
    page_icon="🛡️",
    layout="wide",
)

st.markdown(
    """
    <style>
      /* Page spacing & width */
      .block-container {
        padding-top: 1.5rem;
        padding-bottom: 2.5rem;
        max-width: 1200px;
      }

      /* Bordered containers (st.container(border=True)) */
      [data-testid="stVerticalBlockBorderWrapper"] {
        border-radius: 12px;
        padding: 0.65rem 0.9rem;
        margin-bottom: 0.5rem;
      }

      /* Metric cards */
      [data-testid="stMetricLabel"] {
        font-size: 0.85rem;
        font-weight: 600;
        opacity: 0.85;
      }
      [data-testid="stMetricValue"] {
        font-size: 1.65rem;
        font-weight: 700;
      }

      /* Custom status pills/badges */
      .sentinel-pill {
        display: inline-block;
        padding: 0.22rem 0.7rem;
        border-radius: 999px;
        font-size: 0.78rem;
        font-weight: 700;
        letter-spacing: 0.03em;
      }
      .pill-high, .pill-rejected {
        background: rgba(220, 38, 38, 0.14);
        color: #dc2626;
        border: 1px solid rgba(220, 38, 38, 0.35);
      }
      .pill-medium {
        background: rgba(217, 119, 6, 0.15);
        color: #d97706;
        border: 1px solid rgba(217, 119, 6, 0.35);
      }
      .pill-low, .pill-approved {
        background: rgba(22, 163, 74, 0.14);
        color: #16a34a;
        border: 1px solid rgba(22, 163, 74, 0.35);
      }
      .pill-pending {
        background: rgba(100, 116, 139, 0.15);
        color: #475569;
        border: 1px solid rgba(100, 116, 139, 0.35);
      }
    </style>
    """,
    unsafe_allow_html=True,
)

DEFAULT_TASKS: List[Dict[str, Any]] = [
    {
        "id": "T-001",
        "name": "Auth API & Token Refresh",
        "status": "in_progress",
        "progress": 15,
        "days_overdue": 3,
        "blocked": True,
        "owner": "Alex",
    },
    {
        "id": "T-002",
        "name": "Cloudant Schema & Indexing",
        "status": "completed",
        "progress": 100,
        "days_overdue": 0,
        "blocked": False,
        "owner": "Priya",
    },
    {
        "id": "T-003",
        "name": "Milestone 1 Integration QA",
        "status": "in_progress",
        "progress": 20,
        "days_overdue": 2,
        "blocked": False,
        "owner": "Sam",
    },
]


def render_badge(label: str, tone: str = "pending") -> None:
    allowed = {"high", "medium", "low", "pending", "approved", "rejected"}
    style_class = f"pill-{tone.lower()}" if tone.lower() in allowed else "pill-pending"
    st.markdown(
        f'<span class="sentinel-pill {style_class}">{label}</span>',
        unsafe_allow_html=True,
    )


@st.cache_resource
def get_store() -> CloudantStore:
    return CloudantStore()


def parse_tasks_from_inputs(uploaded_file: Any, raw_json_text: str) -> List[Dict[str, Any]]:
    max_bytes = int(os.getenv("MAX_UPLOAD_BYTES", "2097152"))
    if uploaded_file is not None:
        raw_bytes = uploaded_file.getvalue()
        if len(raw_bytes) > max_bytes:
            raise ValueError(f"Uploaded file ({len(raw_bytes)} bytes) exceeds MAX_UPLOAD_BYTES ({max_bytes}).")
        parsed = json.loads(raw_bytes.decode("utf-8"))
    else:
        raw_bytes = raw_json_text.encode("utf-8")
        if len(raw_bytes) > max_bytes:
            raise ValueError(f"Payload ({len(raw_bytes)} bytes) exceeds MAX_UPLOAD_BYTES ({max_bytes}).")
        parsed = json.loads(raw_json_text)

    if isinstance(parsed, dict) and isinstance(parsed.get("tasks"), list):
        return enforce_task_guardrails(parsed["tasks"])
    if isinstance(parsed, list):
        return enforce_task_guardrails(parsed)
    raise ValueError("JSON must be a list of task objects or an object with a 'tasks' list.")


def main() -> None:
    st.title("🛡️ PROJECT SENTINEL — Risk & Recovery Control Plane")
    st.caption("Deterministic-first risk scoring • IBM watsonx.ai recovery proposals • Human-in-the-loop approvals • Cloudant audit log")

    with st.sidebar:
        st.header("Project & Guardrails")
        with st.container(border=True):
            project_name = st.text_input("Project Name", value="PROJECT-SENTINEL")
            st.caption(f"Max Upload: `{os.getenv('MAX_UPLOAD_BYTES', '2097152')}` bytes")
            st.caption(f"Max Tasks: `{os.getenv('MAX_TASKS_PER_UPLOAD', '200')}`")
            st.caption(f"Model: `{os.getenv('WATSONX_MODEL_ID', 'ibm/granite-4-h-small')}`")

    with st.container(border=True):
        st.subheader("1. Task Input (JSON Upload or Editor)")
        uploaded_file = st.file_uploader("Upload tasks JSON file", type=["json"])
        raw_json_text = st.text_area(
            "Or edit / paste task JSON array",
            value=json.dumps(DEFAULT_TASKS, indent=2),
            height=200,
        )
        run_clicked = st.button("Run Risk & Recovery Analysis", type="primary")

    if run_clicked:
        try:
            tasks = parse_tasks_from_inputs(uploaded_file, raw_json_text)
            assessment = deterministic_risk_assessment(tasks)
            plan = generate_recovery_plan_with_watsonx(project_name, assessment)
            st.session_state["sentinel_run"] = {
                "project_name": project_name,
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "tasks": tasks,
                "assessment": assessment,
                "plan": plan,
                "approvals": {},
            }
        except Exception as exc:
            st.error(f"Input or analysis error: {exc}")
            return

    run_data = st.session_state.get("sentinel_run")
    if not run_data:
        st.info("Click **Run Risk & Recovery Analysis** to score task risks and generate recovery options.")
        return

    assessment = run_data["assessment"]
    plan = run_data["plan"]
    overall_level = str(assessment.get("overall_risk_level", "LOW")).upper()

    with st.container(border=True):
        st.subheader("2. Deterministic Risk Assessment")
        render_badge(f"{overall_level} RISK", overall_level.lower())
        st.write("")
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Overall Risk", overall_level)
        c2.metric("Flagged Tasks", f"{assessment['flagged_count']} / {assessment['total_tasks']}")
        c3.metric("Avg Flagged Score", assessment["average_flagged_risk_score"])
        c4.metric("Plan Provider", plan["provider"])

        if assessment["flagged_tasks"]:
            st.dataframe(assessment["flagged_tasks"], use_container_width=True)
        else:
            st.success("No high- or medium-risk tasks flagged under current thresholds.")

    with st.container(border=True):
        st.subheader("3. Proposed Recovery Actions (Human Approval Required)")
        st.caption(plan.get("summary", ""))

        approvals: Dict[str, str] = run_data.setdefault("approvals", {})
        for idx, item in enumerate(plan.get("recommended_actions", [])):
            key = f"action_{idx}"
            decision = approvals.get(key, "PENDING")
            with st.container(border=True):
                col_a, col_b, col_c = st.columns([6, 1.5, 1.5])
                with col_a:
                    approval_tag = "⚠️ Human Approval Required" if item.get("requires_human_approval", True) else "Advisory"
                    st.write(f"**{idx + 1}.** {item['action']}")
                    st.caption(f"Source: `{item.get('source', 'unknown')}` • {approval_tag}")
                with col_b:
                    if st.button("Approve", key=f"approve_{idx}", use_container_width=True):
                        approvals[key] = "APPROVED"
                        decision = "APPROVED"
                with col_c:
                    if st.button("Reject", key=f"reject_{idx}", use_container_width=True):
                        approvals[key] = "REJECTED"
                        decision = "REJECTED"
                render_badge(decision, decision.lower())

    with st.container(border=True):
        st.subheader("4. Persist Run & Approvals to IBM Cloudant")
        if st.button("Save Run to Cloudant", type="secondary"):
            try:
                store = get_store()
                record = {
                    "type": "sentinel_run",
                    "project_name": run_data["project_name"],
                    "timestamp": run_data["timestamp"],
                    "task_count": len(run_data["tasks"]),
                    "assessment": assessment,
                    "plan": plan,
                    "approvals": approvals,
                }
                doc_id = store.save_document("sentinel_runs", record)
                st.success(f"Saved run to Cloudant! Doc ID: `{doc_id}`")
            except Exception as exc:
                st.error(f"Failed to save to Cloudant: {exc}")


if __name__ == "__main__":
    main()