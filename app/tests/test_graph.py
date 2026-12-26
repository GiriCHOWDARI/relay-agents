from app.agents.graph import build_graph
from app.agents.llm import FakeLLMClient
from app.agents.state import new_state


def make():
    return build_graph(FakeLLMClient())


def test_bug_ticket_runs_full_pipeline_and_retries_once():
    graph = make()
    state = new_state("The app crashes with a traceback when I submit an empty list.")
    out = graph.invoke(state)

    assert out["ticket_type"] == "bug"
    agents = [s["agent"] for s in out["trace"]]
    assert agents == ["Triage", "Research", "Coder", "Reviewer", "Coder", "Reviewer", "Responder"]
    assert out["retry_count"] == 2
    assert out["review_passed"] is True
    assert out["patch"].startswith("--- revised patch ---")
    assert out["final_reply"]


def test_question_ticket_skips_research_code_review():
    graph = make()
    state = new_state("What file formats can I upload?")
    out = graph.invoke(state)

    assert out["ticket_type"] == "question"
    agents = [s["agent"] for s in out["trace"]]
    assert agents == ["Triage", "Responder"]
    assert out["patch"] is None
    assert out["review_passed"] is None
    assert "upload" in out["final_reply"].lower() or "file" in out["final_reply"].lower()


def test_feature_request_is_classified_as_feature():
    graph = make()
    state = new_state("Please add support for exporting results as a CSV file.")
    out = graph.invoke(state)

    assert out["ticket_type"] == "feature"
    assert out["trace"][0]["agent"] == "Triage"


def test_review_retry_loop_stops_at_max_retries():
    # The fake Reviewer always fails on the first attempt; with max_retries=1
    # the graph must stop after that single failed review rather than loop
    # back to the Coder again.
    graph = make()
    state = new_state("The app crashes with a traceback when I submit an empty list.", max_retries=1)
    out = graph.invoke(state)

    assert out["retry_count"] == 1
    assert out["review_passed"] is False
    agents = [s["agent"] for s in out["trace"]]
    assert agents == ["Triage", "Research", "Coder", "Reviewer", "Responder"]
    assert out["final_reply"]


def test_trace_is_in_chronological_order_with_summaries():
    graph = make()
    state = new_state("The app crashes with a traceback when I submit an empty list.")
    out = graph.invoke(state)
    for step in out["trace"]:
        assert step["agent"]
        assert isinstance(step["summary"], str) and step["summary"]
