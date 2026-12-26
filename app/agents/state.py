"""Shared state passed between every node in the agent graph."""
from __future__ import annotations

from typing import List, Optional, TypedDict


class TraceStep(TypedDict):
    agent: str
    summary: str


class TicketState(TypedDict, total=False):
    ticket_text: str
    ticket_type: Optional[str]       # "bug" | "feature" | "question"
    research_notes: Optional[str]
    patch: Optional[str]
    review_feedback: Optional[str]
    review_passed: Optional[bool]
    retry_count: int
    max_retries: int
    final_reply: Optional[str]
    trace: List[TraceStep]


def new_state(ticket_text: str, max_retries: int = 2) -> TicketState:
    return TicketState(
        ticket_text=ticket_text,
        ticket_type=None,
        research_notes=None,
        patch=None,
        review_feedback=None,
        review_passed=None,
        retry_count=0,
        max_retries=max_retries,
        final_reply=None,
        trace=[],
    )
