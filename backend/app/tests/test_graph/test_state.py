def test_notification_graph_state_is_typed_dict():
    from typing import get_type_hints

    from app.services.graph.state import NotificationGraphState

    hints = get_type_hints(NotificationGraphState)
    assert "session" in hints
    assert "notification" in hints
    assert "mcp_client" in hints
    assert "channel_history" in hints
    assert "rag_step" in hints
    assert "enriched_content" in hints
    assert "agent_result" in hints
    assert "delivery" in hints


def test_langgraph_imports():
    from importlib.metadata import version

    import langchain_core
    from langgraph.graph import END, StateGraph

    assert version("langgraph")
    assert langchain_core.__version__
    assert StateGraph is not None
    assert END is not None
