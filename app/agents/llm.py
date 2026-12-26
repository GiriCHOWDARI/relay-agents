"""LLM client abstraction for the agent pipeline.

Mirrors the pattern used in the Sage project: a real client backed by Groq,
and a deterministic fake client so tests and local development don't need a
network call or an API key.
"""
from __future__ import annotations

import os
from abc import ABC, abstractmethod


class LLMClient(ABC):
    @abstractmethod
    def complete(self, system_prompt: str, user_prompt: str) -> str:
        """Return the model's reply to a single system+user prompt pair."""


class GroqClient(LLMClient):
    def __init__(self, model: str | None = None):
        from langchain_groq import ChatGroq

        api_key = os.environ.get("GROQ_API_KEY")
        if not api_key:
            raise RuntimeError("GROQ_API_KEY is not set")
        self._model = ChatGroq(
            model=model or os.environ.get("GROQ_MODEL", "openai/gpt-oss-20b"),
            api_key=api_key,
            temperature=0.2,
        )

    def complete(self, system_prompt: str, user_prompt: str) -> str:
        from groq import RateLimitError
        from langchain_core.messages import SystemMessage, HumanMessage
        from tenacity import (
            retry,
            retry_if_exception_type,
            stop_after_attempt,
            wait_exponential,
        )

        @retry(
            retry=retry_if_exception_type(RateLimitError),
            stop=stop_after_attempt(5),
            wait=wait_exponential(multiplier=1, min=1, max=20),
            reraise=True,
        )
        def _invoke():
            return self._model.invoke(
                [SystemMessage(content=system_prompt), HumanMessage(content=user_prompt)]
            )

        resp = _invoke()
        return resp.content if isinstance(resp.content, str) else str(resp.content)


class FakeLLMClient(LLMClient):
    """Deterministic, keyword-driven stand-in for the real LLM.

    Used in tests and whenever no GROQ_API_KEY is configured, so the graph's
    control flow (triage routing, the review/retry loop) can be exercised
    without a network call.
    """

    def complete(self, system_prompt: str, user_prompt: str) -> str:
        # Order matters: check the most specific / least ambiguous agent names
        # first, since prompts legitimately reference other agents by name
        # (e.g. the Coder's prompt mentions "research notes").
        role = system_prompt.lower()
        text = user_prompt.lower()

        if "triage" in role:
            if "?" in user_prompt and not any(w in text for w in ("crash", "error", "bug", "fails", "exception", "traceback")):
                return "question"
            if any(w in text for w in ("add", "support for", "would be nice", "feature request", "please add")):
                return "feature"
            return "bug"

        if "coder" in role or "coding" in role:
            attempt = "revised " if "previous attempt" in text else ""
            return (
                f"--- {attempt}patch ---\n"
                "def handle_request(payload):\n"
                "    if not payload:\n"
                "        raise ValueError(\"payload is required\")\n"
                "    return process(payload)\n"
            )

        if "research" in role:
            return (
                "Root cause: the described behavior matches a missing null-check / "
                "unhandled edge case in the relevant handler. Relevant context has "
                "been gathered from the ticket description; no external docs were "
                "required for this fake-LLM run."
            )

        if "review" in role:
            # Fail once, then pass, so the retry loop is exercised deterministically.
            if "attempt=1" in text:
                return "FAIL: patch does not cover the empty-list case, please handle it."
            return "PASS: patch addresses the root cause and handles edge cases."

        if "respond" in role:
            if "type: question" in text:
                return (
                    "Good question — plain-text files (.txt, .md, .csv, .json, .log) "
                    "can be uploaded directly, either by dragging them onto the chat "
                    "page or pasting the text in."
                )
            return (
                "Thanks for the report — we found the root cause and shipped a fix "
                "that guards against the missing/invalid input case you hit. It's "
                "been reviewed and should resolve the issue."
            )

        return "ok"


def get_default_client() -> LLMClient:
    if os.environ.get("GROQ_API_KEY"):
        return GroqClient()
    return FakeLLMClient()
