from pathlib import Path

import pytest

from app.models.notification import ChannelType
from app.services.agents.registry import CHANNEL_AGENTS, get_agent
from app.services.graph.nodes import (
    execute_channel_agent,
    persist_log,
    rag_enrich_content,
    return_result,
    route_channel,
)

BACKEND_ROOT = Path(__file__).resolve().parents[3]
GRAPH_NODE_MODULES = (
    execute_channel_agent,
    persist_log,
    rag_enrich_content,
    return_result,
    route_channel,
)
FORBIDDEN_CHANNEL_BRANCHES = (
    "ChannelType.email",
    "ChannelType.sms",
    "ChannelType.push",
)


def test_all_channel_types_have_registered_agents():
    enum_channels = set(ChannelType)
    registry_channels = set(CHANNEL_AGENTS.keys())

    assert enum_channels == registry_channels
    for channel in ChannelType:
        agent = get_agent(channel)
        assert agent.channel == channel


def test_persist_log_uses_mcp_not_crud_create_delivery_log():
    source = (
        BACKEND_ROOT / "app" / "services" / "graph" / "nodes" / "persist_log.py"
    ).read_text(encoding="utf-8")

    assert "log_notification" in source
    assert "create_delivery_log" not in source


def test_execute_and_persist_nodes_have_no_channel_specific_branching():
    graph_dir = BACKEND_ROOT / "app" / "services" / "graph"
    checked_files = [
        graph_dir / "notification_graph.py",
        graph_dir / "nodes" / "execute_channel_agent.py",
        graph_dir / "nodes" / "persist_log.py",
        graph_dir / "nodes" / "rag_enrich_content.py",
        graph_dir / "nodes" / "return_result.py",
    ]

    for path in checked_files:
        source = path.read_text(encoding="utf-8")
        for token in FORBIDDEN_CHANNEL_BRANCHES:
            assert token not in source, (
                f"{path.name} must not branch by channel; found {token}"
            )


def test_route_channel_only_uses_email_for_recipient_resolution():
    source = (
        BACKEND_ROOT / "app" / "services" / "graph" / "nodes" / "route_channel.py"
    ).read_text(encoding="utf-8")

    assert source.count("ChannelType.email") == 1
    assert "ChannelType.sms" not in source
    assert "ChannelType.push" not in source


def test_readme_documents_agent_langgraph_architecture():
    readme = (BACKEND_ROOT.parent / "README.md").read_text(encoding="utf-8")

    assert "Agentes + LangGraph" in readme
    assert "route_channel" in readme
    assert "rag_enrich_content" in readme
    assert "execute_channel_agent" in readme
    assert "CHANNEL_AGENTS" in readme
    assert "MCP" in readme
    assert "RAG" in readme
    assert "pgvector" in readme
    assert "services/channels/" not in readme


def test_readme_documents_repository_pattern():
    readme = (BACKEND_ROOT.parent / "README.md").read_text(encoding="utf-8")

    assert "Patrones de diseño" in readme
    assert "Repository" in readme
    assert "crud/notification.py" in readme
    assert "list_due_notifications" in readme
    assert "from app import crud" in readme


def test_readme_documents_strategy_registry_and_chain_patterns():
    readme = (BACKEND_ROOT.parent / "README.md").read_text(encoding="utf-8")

    assert "Strategy" in readme
    assert "Registry" in readme
    assert "Chain of Responsibility" in readme
    assert "services/agents/base.py" in readme
    assert "services/agents/registry.py" in readme
    assert "services/graph/notification_graph.py" in readme
    assert "CHANNEL_AGENTS" in readme
    assert "CHANNEL_REGISTRY" in readme
    assert "get_agent(channel).run()" in readme
    assert "routing_error" in readme


def test_readme_documents_unified_architecture_diagram():
    readme = (BACKEND_ROOT.parent / "README.md").read_text(encoding="utf-8")

    assert "```mermaid" in readme
    assert "flowchart TB" in readme
    assert "n8nLayer" in readme
    assert "CHANNEL_AGENTS Registry" in readme
    assert "LangGraph ChainOfResponsibility" in readme


def test_api_routes_delegate_persistence_to_crud():
    source = (
        BACKEND_ROOT / "app" / "api" / "routes" / "notifications.py"
    ).read_text(encoding="utf-8")

    assert "crud.create_notification" in source
    assert "crud.list_due_notifications" in source
    assert "crud.list_notifications" in source
    assert "crud.update_notification" in source
    assert "crud.delete_notification" in source


def test_graph_node_modules_are_registered():
    from app.services.graph import notification_graph

    graph_node_names = set(notification_graph.get_graph().nodes.keys()) - {"__start__", "__end__"}
    expected = {module.__name__.split(".")[-1] for module in GRAPH_NODE_MODULES}

    assert expected == graph_node_names


def test_readme_documents_architecture_justification_for_evaluator():
    readme = (BACKEND_ROOT.parent / "README.md").read_text(encoding="utf-8")

    assert "Justificación arquitectónica" in readme
    assert "LangGraph como orquestador" in readme
    assert "grafo de estado" in readme
    assert "Open/Closed Principle" in readme
    assert "MCP Server" in readme
    assert "RAG" in readme
    assert "n8n" in readme
    assert "retry" in readme.lower()
    assert "scheduling" in readme.lower()


def test_readme_documents_evaluator_demo_checklist():
    readme = (BACKEND_ROOT.parent / "README.md").read_text(encoding="utf-8")

    assert "Demo para el evaluador" in readme
    assert "docker compose up -d" in readme
    assert "dispatch_notification" in readme
    assert "scheduled_dispatcher" in readme
    assert "delivery_monitor" in readme
    assert "scheduled_at" in readme
    assert "Retry Exponential Backoff" in readme
    assert "n8n/workflows/" in readme


def test_readme_documents_n8n_orchestration_endpoints():
    readme = (BACKEND_ROOT.parent / "README.md").read_text(encoding="utf-8")

    assert "Orquestación n8n" in readme
    assert "/notifications/due" in readme
    assert "/dispatch" in readme
    assert "status=failed" in readme
