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
    page_title="PROJECT SENTINEL — Risk & Recovery Control Plane",
    page_icon="🛡️",
    layout="wide",
)

st.markdown(
    """
    <style>
      /* Top Navbar / Header */
      [data-testid="stHeader"] {
        background: rgba(5, 7, 11, 0.88) !important;
        backdrop-filter: blur(8px);
        border-bottom: 1px solid rgba(255, 130, 30, 0.14);
      }
      [data-testid="stHeader"] * {
        color: #E2E8F0 !important;
      }

      /* Obsidian & Amber Command-Center Canvas */
      .stApp {
        background:
          radial-gradient(circle at 50% 0%, rgba(255, 115, 16, 0.16), transparent 45%),
          radial-gradient(circle at 85% 35%, rgba(255, 159, 28, 0.07), transparent 40%),
          #05070B !important;
        color: #F8FAFC !important;
      }

      .main .block-container {
        padding-top: 1.5rem;
        padding-bottom: 3rem;
        max-width: 1280px;
      }

      h1, h2, h3, h4, p, span, label, .stMarkdown, .stCaption, [data-testid="stCaptionContainer"] {
        font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif !important;
      }
      h1, h2, h3, h4 {
        font-weight: 700 !important;
        letter-spacing: -0.015em !important;
        color: #F8FAFC !important;
      }
      label, .stCaption, [data-testid="stCaptionContainer"], [data-testid="stCaptionContainer"] * {
        color: #CBD5E1 !important;
      }

      /* Inline Code Chips */
      code {
        background: rgba(255, 138, 28, 0.14) !important;
        color: #FDBA74 !important;
        border: 1px solid rgba(255, 138, 28, 0.28) !important;
        border-radius: 5px !important;
        padding: 0.1rem 0.35rem !important;
        font-size: 0.82em !important;
      }

      /* Glowing Amber Command Header */
      .sentinel-banner {
        background:
          radial-gradient(circle at 65% 20%, rgba(255, 138, 28, 0.22), transparent 55%),
          linear-gradient(180deg, rgba(20, 24, 33, 0.96) 0%, rgba(9, 12, 18, 0.98) 100%);
        border: 1px solid rgba(255, 130, 30, 0.45);
        border-radius: 14px;
        padding: 1.35rem 1.75rem;
        margin-bottom: 1.25rem;
        box-shadow:
          0 0 28px rgba(255, 110, 20, 0.16),
          inset 0 1px 0 rgba(255, 200, 140, 0.14);
      }
      .sentinel-banner-title {
        font-size: 1.75rem;
        font-weight: 800;
        color: #FFFFFF !important;
        margin: 0;
        display: flex;
        align-items: center;
        gap: 0.6rem;
      }
      .sentinel-banner-sub {
        color: #CBD5E1 !important;
        font-size: 0.9rem;
        margin: 0.35rem 0 0 0;
      }

      /* Bordered Cards with Warm Amber Edge Glow */
      [data-testid="stVerticalBlockBorderWrapper"] {
        background: linear-gradient(180deg, rgba(17, 21, 30, 0.94) 0%, rgba(8, 11, 16, 0.96) 100%) !important;
        border: 1px solid rgba(255, 125, 25, 0.28) !important;
        border-radius: 12px !important;
        padding: 1rem 1.2rem !important;
        margin-bottom: 0.95rem !important;
        box-shadow: 0 8px 24px rgba(0, 0, 0, 0.45), 0 0 14px rgba(255, 115, 20, 0.06);
      }

      /* Inner Highlight Row for Risk / Recovery Items */
      .sentinel-row-card {
        background: linear-gradient(90deg, rgba(255, 94, 20, 0.11) 0%, rgba(18, 22, 31, 0.88) 55%, rgba(12, 15, 22, 0.92) 100%);
        border: 1px solid rgba(255, 128, 32, 0.35);
        border-left: 4px solid #FF7A18;
        border-radius: 10px;
        padding: 0.85rem 1rem;
        margin-bottom: 0.65rem;
      }

      /* Metric Tiles */
      [data-testid="stMetric"] {
        background: rgba(11, 15, 23, 0.9);
        border: 1px solid rgba(255, 130, 30, 0.24);
        border-radius: 10px;
        padding: 0.8rem 1rem;
      }
      [data-testid="stMetricLabel"], [data-testid="stMetricLabel"] * {
        font-size: 0.76rem !important;
        font-weight: 700 !important;
        text-transform: uppercase;
        letter-spacing: 0.06em;
        color: #94A3B8 !important;
      }
      [data-testid="stMetricValue"], [data-testid="stMetricValue"] * {
        font-size: 1.55rem !important;
        font-weight: 800 !important;
        color: #FFB020 !important;
      }

      /* Tabs */
      button[data-baseweb="tab"] {
        color: #94A3B8 !important;
        font-weight: 600 !important;
      }
      button[data-baseweb="tab"][aria-selected="true"] {
        color: #FF9E44 !important;
      }

      /* Status Badges */
      .sentinel-pill {
        display: inline-flex;
        align-items: center;
        gap: 0.35rem;
        padding: 0.28rem 0.8rem;
        border-radius: 6px;
        font-size: 0.75rem;
        font-weight: 800;
        letter-spacing: 0.05em;
        text-transform: uppercase;
      }
      .pill-high, .pill-rejected {
        background: linear-gradient(90deg, rgba(239, 68, 68, 0.28), rgba(249, 115, 22, 0.22));
        color: #FCA5A5 !important;
        border: 1px solid rgba(255, 92, 53, 0.65);
        box-shadow: 0 0 12px rgba(255, 80, 40, 0.22);
      }
      .pill-medium {
        background: rgba(245, 158, 11, 0.18);
        color: #FCD34D !important;
        border: 1px solid rgba(245, 158, 11, 0.55);
      }
      .pill-low, .pill-approved {
        background: rgba(34, 197, 94, 0.16);
        color: #86EFAC !important;
        border: 1px solid rgba(34, 197, 94, 0.5);
      }
      .pill-pending {
        background: rgba(255, 138, 28, 0.14);
        color: #FDBA74 !important;
        border: 1px solid rgba(255, 138, 28, 0.4);
      }

      /* Primary & Secondary Buttons */
      div.stButton > button[kind="primary"] {
        background: linear-gradient(135deg, #FF7A18 0%, #EA580C 100%) !important;
        color: #FFFFFF !important;
        border: 1px solid rgba(255, 190, 120, 0.45) !important;
        border-radius: 8px !important;
        font-weight: 700 !important;
        box-shadow: 0 4px 16px rgba(234, 88, 12, 0.35) !important;
      }
      div.stButton > button[kind="primary"]:hover {
        filter: brightness(1.08);
        transform: translateY(-1px);
      }

      div.stButton > button[kind="secondary"] {
        background: rgba(20, 25, 36, 0.92) !important;
        color: #F8FAFC !important;
        border: 1px solid rgba(255, 138, 28, 0.4) !important;
        border-radius: 8px !important;
        font-weight: 600 !important;
      }

      /* Text Inputs & Text Areas */
      .stTextArea textarea,
      .stTextArea textarea:focus,
      .stTextInput input,
      .stTextInput input:focus,
      [data-baseweb="input"] input,
      [data-baseweb="textarea"] textarea {
        background-color: #090D14 !important;
        border: 1px solid rgba(255, 130, 30, 0.3) !important;
        border-radius: 8px !important;
        color: #F8FAFC !important;
        caret-color: #FF8A1C !important;
      }

      /* File Dropzone */
      [data-testid="stFileUploaderDropzone"] {
        background-color: #090D14 !important;
        border: 1px dashed rgba(255, 130, 30, 0.35) !important;
        color: #E2E8F0 !important;
      }
      [data-testid="stFileUploaderDropzone"] * {
        color: #E2E8F0 !important;
      }

      /* Sidebar */
      [data-testid="stSidebar"] {
        background: linear-gradient(180deg, #070A10 0%, #0D1119 100%) !important;
        border-right: 1px solid rgba(255, 130, 30, 0.22);
      }
      [data-testid="stSidebar"] * {
        color: #E2E8F0;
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
    icon = {
        "high": "⚠️",
        "rejected": "✖",
        "medium": "◆",
        "low": "●",
        "approved": "✔",
        "pending": "◷",
    }.get(tone.lower(), "◷")
    st.markdown(
        f'<span class="sentinel-pill {style_class}"><span>{icon}</span> {label}</span>',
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
    st.markdown(
        """
        <div class="sentinel-banner">
            <h1 class="sentinel-banner-title">🛡️ PROJECT SENTINEL</h1>
            <p class="sentinel-banner-sub">Risk &amp; Recovery Control Plane • Deterministic Guardrails • IBM watsonx.ai &amp; Cloudant</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    with st.sidebar:
        st.markdown("### Control Parameters")
        with st.container(border=True):
            project_name = st.text_input("Project Name", value="PROJECT-SENTINEL")
            st.caption(f"Max Upload: `{os.getenv('MAX_UPLOAD_BYTES', '2097152')}` bytes")
            st.caption(f"Max Tasks: `{os.getenv('MAX_TASKS_PER_UPLOAD', '200')}`")
            st.caption(f"Model: `{os.getenv('WATSONX_MODEL_ID', 'ibm/granite-4-h-small')}`")

    with st.container(border=True):
        st.markdown("### 1. Task Payload Input")
        tab1, tab2 = st.tabs(["JSON Editor", "Upload JSON"])
        with tab1:
            raw_json_text = st.text_area(
                "Edit or paste task JSON array",
                value=json.dumps(DEFAULT_TASKS, indent=2),
                height=190,
            )
        with tab2:
            uploaded_file = st.file_uploader("Upload tasks JSON file", type=["json"])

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
        h_left, h_right = st.columns([8, 2])
        with h_left:
            st.markdown("### 2. Deterministic Risk Assessment")
        with h_right:
            render_badge(f"{overall_level} RISK", overall_level.lower())

        st.write("")
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Overall Risk", overall_level)
        c2.metric("Flagged Tasks", f"{assessment['flagged_count']} / {assessment['total_tasks']}")
        c3.metric("Avg Flagged Score", assessment["average_flagged_risk_score"])
        c4.metric("Plan Provider", plan["provider"])

        st.write("")
        if assessment["flagged_tasks"]:
            st.dataframe(assessment["flagged_tasks"], use_container_width=True)
        else:
            st.success("No high- or medium-risk tasks flagged under current thresholds.")

    with st.container(border=True):
        st.markdown("### 3. Proposed Recovery Actions (Human Approval Required)")
        st.caption(plan.get("summary", ""))

        approvals: Dict[str, str] = run_data.setdefault("approvals", {})
        for idx, item in enumerate(plan.get("recommended_actions", [])):
            key = f"action_{idx}"
            decision = approvals.get(key, "PENDING")
            approval_tag = "Human Approval Required" if item.get("requires_human_approval", True) else "Advisory"

            st.markdown(
                f"""
                <div class="sentinel-row-card">
                    <div style="font-weight: 700; color: #F8FAFC; font-size: 0.98rem;">
                        {idx + 1}. {item['action']}
                    </div>
                    <div style="color: #FDBA74; font-size: 0.82rem; margin-top: 0.25rem;">
                        Source: <code>{item.get('source', 'unknown')}</code> • {approval_tag}
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )
            col_b, col_c, col_d = st.columns([1.6, 1.6, 6.8])
            with col_b:
                if st.button("Approve", key=f"approve_{idx}", use_container_width=True):
                    approvals[key] = "APPROVED"
                    decision = "APPROVED"
            with col_c:
                if st.button("Reject", key=f"reject_{idx}", use_container_width=True):
                    approvals[key] = "REJECTED"
                    decision = "REJECTED"
            with col_d:
                render_badge(decision, decision.lower())

    with st.container(border=True):
        st.markdown("### 4. Persist Run & Approvals to IBM Cloudant")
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