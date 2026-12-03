"""The per-node LangGraph wiring: the graph compiles and exposes the expected control nodes."""

from app.agents.graph import NODE_GRAPH


def test_node_graph_exposes_the_control_loop():
    nodes = set(NODE_GRAPH.get_graph().nodes)
    assert {"propose", "validate", "act", "delegate", "finish"} <= nodes
