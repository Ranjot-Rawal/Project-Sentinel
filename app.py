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
        project_name = st.text_input("Project Name", value="PROJECT-SENTINEL")
        st.text(f"Max Upload: {os.getenv('MAX_UPLOAD_BYTES', '2097152')} bytes")
        st.text(f"Max Tasks: {os.getenv('MAX_TASKS_PER_UPLOAD', '200')}")
        st.text(f"Model: {os.getenv('WATSONX_MODEL_ID', 'ibm/granite-4-h-small')}")

    st.subheader("1. Task Input (JSON Upload or Editor)")
    uploaded_file = st.file_uploader("Upload tasks JSON file", type=["json"])
    raw_json_text = st.text_area(
        "Or edit / paste task JSON array",
        value=json.dumps(DEFAULT_TASKS, indent=2),
        height=220,
    )

    if st.button("Run Risk & Recovery Analysis", type="primary"):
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

    st.divider()
    st.subheader("2. Deterministic Risk Assessment")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Overall Risk", assessment["overall_risk_level"])
    c2.metric("Flagged Tasks", f"{assessment['flagged_count']} / {assessment['total_tasks']}")
    c3.metric("Avg Flagged Score", assessment["average_flagged_risk_score"])
    c4.metric("Plan Provider", plan["provider"])

    if assessment["flagged_tasks"]:
        st.dataframe(assessment["flagged_tasks"], use_container_width=True)
    else:
        st.success("No high- or medium-risk tasks flagged under current thresholds.")

    st.divider()
    st.subheader("3. Proposed Recovery Actions (Human Approval Required)")
    st.caption(plan.get("summary", ""))

    approvals: Dict[str, str] = run_data.setdefault("approvals", {})
    for idx, item in enumerate(plan.get("recommended_actions", [])):
        key = f"action_{idx}"
        col_a, col_b, col_c = st.columns([6, 2, 2])
        with col_a:
            badge = "⚠️ Human Approval Required" if item.get("requires_human_approval", True) else "Advisory"
            st.write(f"**{idx + 1}.** {item['action']}  \n*Source: `{item.get('source', 'unknown')}` • {badge}*")
        with col_b:
            if st.button("Approve", key=f"approve_{idx}"):
                approvals[key] = "APPROVED"
        with col_c:
            if st.button("Reject", key=f"reject_{idx}"):
                approvals[key] = "REJECTED"
        st.write(f"Decision status: **`{approvals.get(key, 'PENDING')}`**")

    st.divider()
    st.subheader("4. Persist Run & Approvals to IBM Cloudant")
    if st.button("Save Run to Cloudant"):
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
