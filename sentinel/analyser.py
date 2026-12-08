import json
import os
import re
import time
from typing import Any, Dict, List
from dotenv import load_dotenv
from ibm_watsonx_ai import APIClient, Credentials
from ibm_watsonx_ai.foundation_models import ModelInference

load_dotenv()


def enforce_task_guardrails(tasks: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Deterministic Python guardrail: cap task count and sanitize text fields."""
    max_tasks = int(os.getenv("MAX_TASKS_PER_UPLOAD", "200"))
    if not isinstance(tasks, list):
        raise ValueError("Tasks payload must be a list of task objects.")
    if len(tasks) > max_tasks:
        raise ValueError(f"Task count ({len(tasks)}) exceeds MAX_TASKS_PER_UPLOAD ({max_tasks}).")

    sanitized: List[Dict[str, Any]] = []
    for idx, item in enumerate(tasks):
        if not isinstance(item, dict):
            continue
        name = re.sub(r"[\x00-\x1f\x7f]", "", str(item.get("name") or item.get("title") or f"Task {idx + 1}"))[:160].strip()
        status = str(item.get("status") or "todo").strip().lower()
        try:
            progress = max(0, min(100, int(item.get("progress", 0))))
        except (TypeError, ValueError):
            progress = 0
        try:
            days_overdue = max(0, int(item.get("days_overdue", 0)))
        except (TypeError, ValueError):
            days_overdue = 0
        blocked = bool(item.get("blocked", False))

        sanitized.append({
            "id": str(item.get("id") or f"T-{idx + 1:03d}")[:40],
            "name": name or f"Task {idx + 1}",
            "status": status,
            "progress": progress,
            "days_overdue": days_overdue,
            "blocked": blocked,
            "owner": re.sub(r"[\x00-\x1f\x7f]", "", str(item.get("owner") or "Unassigned"))[:80].strip(),
        })
    return sanitized


def deterministic_risk_assessment(tasks: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Deterministic-first scoring so risk flags never depend solely on LLM output."""
    safe_tasks = enforce_task_guardrails(tasks)
    flagged: List[Dict[str, Any]] = []
    total_score = 0

    for t in safe_tasks:
        reasons: List[str] = []
        risk = 0
        if t["blocked"]:
            risk += 40
            reasons.append("Task is marked blocked")
        if t["days_overdue"] > 0:
            overdue_pts = min(40, t["days_overdue"] * 10)
            risk += overdue_pts
            reasons.append(f"Overdue by {t['days_overdue']} day(s)")
        if t["status"] in {"in_progress", "active"} and t["progress"] < 25 and t["days_overdue"] >= 2:
            risk += 20
            reasons.append("Low progress on overdue active task")

        capped = min(100, risk)
        if capped >= 40:
            flagged.append({
                "task_id": t["id"],
                "task_name": t["name"],
                "owner": t["owner"],
                "risk_score": capped,
                "reasons": reasons,
                "requires_human_approval": capped >= 70,
            })
            total_score += capped

    avg_score = round(total_score / len(flagged), 1) if flagged else 0.0
    overall_level = "HIGH" if avg_score >= 70 or any(f["risk_score"] >= 80 for f in flagged) else ("MEDIUM" if flagged else "LOW")

    return {
        "total_tasks": len(safe_tasks),
        "flagged_count": len(flagged),
        "overall_risk_level": overall_level,
        "average_flagged_risk_score": avg_score,
        "flagged_tasks": flagged,
    }


def generate_recovery_plan_with_watsonx(project_name: str, assessment: Dict[str, Any]) -> Dict[str, Any]:
    """Use IBM watsonx.ai Granite to propose recovery actions, with deterministic fallback."""
    api_key = (os.getenv("WATSONX_API_KEY") or "").strip()
    url = (os.getenv("WATSONX_URL") or "https://us-south.ml.cloud.ibm.com").strip()
    project_id = (os.getenv("WATSONX_PROJECT_ID") or "").strip()
    model_id = (os.getenv("WATSONX_MODEL_ID") or "ibm/granite-4-h-small").strip()

    fallback_actions = [
        {
            "action": "Unblock highest-risk tasks first and reassign owners if stalled > 48h",
            "requires_human_approval": True,
            "source": "deterministic_fallback",
        },
        {
            "action": "Scope down non-critical stretch items to protect milestone deadline",
            "requires_human_approval": True,
            "source": "deterministic_fallback",
        },
    ]

    if not api_key or api_key == "myapi" or not project_id:
        return {
            "provider": "deterministic_fallback",
            "model_id": model_id,
            "summary": "watsonx.ai key/project not yet configured; generated deterministic recovery actions.",
            "recommended_actions": fallback_actions,
        }

    prompt = (
        f"Project: {project_name}\n"
        f"Risk Summary: {json.dumps(assessment)}\n"
        "Provide 3 concise, practical project recovery steps as plain bullet lines. "
        "Do not execute changes automatically; flag high-impact changes for human approval."
    )

    last_exc: Exception | None = None
    for attempt in range(3):
        try:
            credentials = Credentials(url=url, api_key=api_key)
            client = APIClient(credentials)
            model = ModelInference(
                model_id=model_id,
                api_client=client,
                project_id=project_id,
                params={"max_new_tokens": 350, "temperature": 0.2},
            )
            response = model.generate_text(prompt=prompt)
            lines = [line.strip("- *•\t ").strip() for line in str(response).splitlines() if line.strip()]
            actions = [
                {"action": line[:240], "requires_human_approval": True, "source": "watsonx.ai"}
                for line in lines[:4]
            ] or fallback_actions

            return {
                "provider": "watsonx.ai",
                "model_id": model_id,
                "summary": f"Generated {len(actions)} recovery recommendations via {model_id}.",
                "recommended_actions": actions,
            }
        except Exception as exc:
            last_exc = exc
            msg = str(exc)
            if ("429" in msg or "consumption_limit_reached" in msg) and attempt < 2:
                time.sleep(1.5 * (attempt + 1))
                continue
            break

    return {
        "provider": "deterministic_fallback",
        "model_id": model_id,
        "summary": f"watsonx.ai fallback used ({type(last_exc).__name__}: {last_exc}).",
        "recommended_actions": fallback_actions,
    }
