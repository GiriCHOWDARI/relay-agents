"""Builds the LangGraph StateGraph wiring the five agents together.

Flow:

    triage --question--> respond
      |
      +--bug/feature--> research --> code --> review --+--PASS / retries exhausted--> respond
                                       ^                 |
                                       +---FAIL----------+
"""
from __future__ import annotations

from langgraph.graph import StateGraph, END

from .llm import LLMClient, get_default_client
from .nodes import (
    make_triage_node,
    make_research_node,
    make_coder_node,
    make_review_node,
    make_responder_node,
    route_after_triage,
    route_after_review,
)
from .state import TicketState


def build_graph(llm: LLMClient | None = None):
    llm = llm or get_default_client()

    graph = StateGraph(TicketState)
    graph.add_node("triage", make_triage_node(llm))
    graph.add_node("research", make_research_node(llm))
    graph.add_node("code", make_coder_node(llm))
    graph.add_node("review", make_review_node(llm))
    graph.add_node("respond", make_responder_node(llm))

    graph.set_entry_point("triage")
    graph.add_conditional_edges("triage", route_after_triage, {"research": "research", "respond": "respond"})
    graph.add_edge("research", "code")
    graph.add_edge("code", "review")
    graph.add_conditional_edges("review", route_after_review, {"code": "code", "respond": "respond"})
    graph.add_edge("respond", END)

    return graph.compile()
