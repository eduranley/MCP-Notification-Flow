import json
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[4]
WORKFLOWS_DIR = REPO_ROOT / "n8n" / "workflows"

REQUIRED_WORKFLOWS = {
    "auth_login.json": {"Execute Workflow Trigger", "Login", "Extract Auth"},
    "dispatch_notification.json": {"Webhook", "Create Notification", "Retry On Failure"},
    "retry_exponential_backoff.json": {"Execute Workflow Trigger", "Dispatch", "Backoff Wait"},
    "scheduled_dispatcher.json": {"Every Minute", "Get Due Notifications", "Dispatch Due"},
    "delivery_monitor.json": {"Every 5 Minutes", "Get Failed Notifications", "Build Alert Payload"},
}


@pytest.mark.parametrize("filename,required_nodes", REQUIRED_WORKFLOWS.items())
def test_n8n_workflow_exports_exist_and_include_core_nodes(filename, required_nodes):
    path = WORKFLOWS_DIR / filename
    assert path.exists(), f"Missing workflow export: {path}"

    payload = json.loads(path.read_text(encoding="utf-8"))
    node_names = {node["name"] for node in payload["nodes"]}

    for node_name in required_nodes:
        assert node_name in node_names, f"{filename} missing node {node_name}"


def test_n8n_readme_documents_workflows_and_demo_checklist():
    readme = (REPO_ROOT / "n8n" / "README.md").read_text(encoding="utf-8")

    assert "dispatch_notification.json" in readme
    assert "retry_exponential_backoff.json" in readme
    assert "scheduled_dispatcher.json" in readme
    assert "delivery_monitor.json" in readme
    assert "Checklist de demo" in readme
    assert "NOTIFICATION_API_BASE_URL" in readme


def test_main_readme_documents_n8n_orchestration_and_design_patterns():
    readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")

    assert "Orquestación n8n" in readme
    assert "dispatch_notification" in readme
    assert "Strategy" in readme
    assert "Registry" in readme
    assert "Chain of Responsibility" in readme
    assert "CHANNEL_AGENTS" in readme
