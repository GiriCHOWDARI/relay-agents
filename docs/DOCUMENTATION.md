# Relay — End-to-End Technical Documentation

A plain-language companion to the project [`README.md`](../README.md): what Relay does, how its
agents fit together, and what every non-obvious term in the codebase actually means.

- **Live app:** https://relay-app-50049467076.development.catalystappsail.in
- **Source:** https://github.com/GiriCHOWDARI/relay-agents

## 1. Overview

Relay takes one incoming support ticket and routes it through five specialized agents that hand off
to each other: **Triage** classifies it, **Research** investigates it, **Coder** drafts a fix,
**Reviewer** checks that fix and can send it back for another attempt, and **Respond** writes the
final reply. It intentionally combines three patterns people usually build as separate demos — a
research assistant, an autonomous "coding crew", and a support/ops triage bot — into one linear
graph with a genuine conditional retry loop, rather than a single prompt pretending to be all three.

## 2. Architecture

```
 Static single-page UI  <----->  FastAPI Backend (Catalyst AppSail)  <----->  Groq LLM API
  (served by backend)                    |                                  (5 agents)
                                          |
                                          \---->  RunStore (pluggable)
                                                   CatalystRunStore (prod)
                                                   SQLiteRunStore (local/tests)
```

### The 5-agent state graph

```
Triage ──question──► Respond ──► END
   │
   └──bug/feature──► Research ──► Coder ──► Reviewer ──┬─pass / retries exhausted─► Respond ──► END
                                     ▲                   │
                                     └────fail, retry─────┘
```

A plain question short-circuits straight to **Respond**; nothing else runs. A bug or feature
request goes through Research → Coder → Reviewer, with a real conditional edge: on a failed review
the graph loops back to Coder with the reviewer's own feedback, up to a configured `max_retries`,
after which it gives up and responds anyway with the last attempt.

## 3. Terminology

| Term | What it means, and where Relay uses it |
|---|---|
| **Multi-agent system** | An application built as several cooperating LLM-driven roles that each do one job and hand state to the next, instead of one model trying to do everything in a single prompt. |
| **LangGraph / StateGraph** | A library for defining an agent pipeline as an explicit graph: named nodes (one per agent) and edges that say which node runs next, over a shared state object that accumulates each agent's output. |
| **Conditional edge** | An edge whose destination is decided at runtime by a function, not fixed in advance. Relay uses two: question-vs-bug/feature routing, and pass-vs-retry after review. |
| **Retry loop** | The graph structure where Reviewer's failure routes back to Coder with feedback rather than ending the run — bounded by `max_retries` so a persistently failing fix doesn't loop forever. |
| **Agent trace** | A running log appended to on every step — agent name, a short note, a timestamp — so a run's full reasoning path is visible in both the UI and the raw API response. |
| **Deterministic fake LLM (test double)** | A `FakeLLMClient` used automatically whenever no `GROQ_API_KEY` is set, returning fixed responses instead of calling a real model, so the whole pipeline is runnable and testable with no API key and no network access. |
| **Retry with exponential backoff (`tenacity`)** | A failed Groq call (specifically rate limits, since a 5-agent run can burn through the free tier's per-minute token limit within one ticket) is retried automatically, waiting longer each attempt. |
| **Repository pattern / pluggable store** | Persistence kept behind one interface (`RunStore`) with two interchangeable implementations (SQLite, Catalyst Data Store), so a dependency-less local setup "just works" by falling back automatically. |
| **Dependency-conflict isolation** | Zoho Catalyst's official SDK (`zcatalyst-sdk`) pins an older `typing-extensions` than FastAPI/Pydantic/Groq need. Verified the SDK actually works against the newer version anyway, then kept it out of the main `requirements.txt` and installed it separately with `--no-deps` at startup — resolving the conflict without forking the SDK. |

## 4. Technology stack

| Layer | Technology |
|---|---|
| Backend | FastAPI (Python) |
| Agent orchestration | LangGraph (StateGraph, conditional edges) |
| Frontend | Static single-page HTML/CSS/JS, served by the backend |
| Hosting | Zoho Catalyst AppSail |
| LLM | Groq API (`openai/gpt-oss-20b`) via `langchain-groq` |
| Persistence | Pluggable `RunStore` — Catalyst Data Store (prod) / SQLite (local, tests) |
| Retry handling | `tenacity` (exponential backoff on rate limits) |
| Testing | pytest — 13 tests passing, no API key or network required |

## 5. Testing and live verification

- **13 passed** — the full graph (bug-ticket pipeline with a retry, question short-circuit, feature
  classification, retry-loop termination, trace structure) and the API (health check, UI served,
  bug/question runs, validation errors, persistence, 404 on unknown run).
- Verified live with a real bug ticket (a 500 error on CSV export past a 90-day range): the
  pipeline correctly classified it as a bug, ran Research → Coder → Reviewer with one retry, and
  returned a genuine, specific patch plus a coherent final reply — not a canned response.
- A real Groq model-name deprecation (`llama-3.1-8b-instant` was decommissioned mid-build) surfaced
  as a live failure and was fixed by switching the default model and adding rate-limit
  retry/backoff, since a 5-agent run can burn through the free tier's per-minute token limit in one
  ticket.

## 6. Deployment

Deployed to Zoho Catalyst AppSail the same way as Relay's sibling projects: every dependency
vendored ahead of time for AppSail's exact Python runtime, since AppSail only runs what's already in
the uploaded bundle. Verified live after deployment via the health check and a real end-to-end
`/api/run` call.
