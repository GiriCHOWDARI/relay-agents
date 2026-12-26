"""The five agent nodes: triage, research, code, review, respond."""
from __future__ import annotations

from .llm import LLMClient
from .state import TicketState


def _log(state: TicketState, agent: str, summary: str) -> None:
    state.setdefault("trace", []).append({"agent": agent, "summary": summary})


def make_triage_node(llm: LLMClient):
    def triage(state: TicketState) -> TicketState:
        system = "You are the Triage agent. Classify the ticket as exactly one word: bug, feature, or question."
        result = llm.complete(system, state["ticket_text"]).strip().lower()
        ticket_type = next((t for t in ("bug", "feature", "question") if t in result), "bug")
        state["ticket_type"] = ticket_type
        _log(state, "Triage", f"Classified ticket as: {ticket_type}")
        return state
    return triage


def make_research_node(llm: LLMClient):
    def research(state: TicketState) -> TicketState:
        system = "You are the Research agent. Investigate the ticket and summarize the likely root cause and relevant context."
        notes = llm.complete(system, state["ticket_text"])
        state["research_notes"] = notes
        _log(state, "Research", notes)
        return state
    return research


def make_coder_node(llm: LLMClient):
    def coder(state: TicketState) -> TicketState:
        attempt = state.get("retry_count", 0) + 1
        system = "You are the Coder agent. Draft a code fix based on the research notes."
        prompt = f"Ticket: {state['ticket_text']}\nResearch: {state.get('research_notes', '')}\nattempt={attempt}"
        if state.get("review_feedback"):
            prompt += f"\nPrevious attempt was rejected with feedback: {state['review_feedback']}"
        patch = llm.complete(system, prompt)
        state["patch"] = patch
        _log(state, "Coder", f"Drafted patch (attempt {attempt})")
        return state
    return coder


def make_review_node(llm: LLMClient):
    def review(state: TicketState) -> TicketState:
        attempt = state.get("retry_count", 0) + 1
        system = "You are the Reviewer agent. Check whether the patch correctly fixes the ticket. Reply PASS or FAIL with a one-line reason."
        prompt = f"Ticket: {state['ticket_text']}\nPatch:\n{state.get('patch', '')}\nattempt={attempt}"
        verdict = llm.complete(system, prompt)
        passed = verdict.strip().upper().startswith("PASS")
        state["review_feedback"] = verdict
        state["review_passed"] = passed
        state["retry_count"] = attempt
        _log(state, "Reviewer", verdict)
        return state
    return review


def make_responder_node(llm: LLMClient):
    def respond(state: TicketState) -> TicketState:
        system = "You are the Responder agent. Write a short, friendly reply to the person who filed the ticket, summarizing what was found and fixed (or answered)."
        context = state.get("research_notes") or ""
        prompt = f"Ticket: {state['ticket_text']}\nType: {state.get('ticket_type')}\nContext: {context}"
        reply = llm.complete(system, prompt)
        state["final_reply"] = reply
        _log(state, "Responder", reply)
        return state
    return respond


def route_after_triage(state: TicketState) -> str:
    return "respond" if state.get("ticket_type") == "question" else "research"


def route_after_review(state: TicketState) -> str:
    if state.get("review_passed"):
        return "respond"
    if state.get("retry_count", 0) >= state.get("max_retries", 2):
        return "respond"
    return "code"
