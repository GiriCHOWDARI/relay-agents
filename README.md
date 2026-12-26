# Relay — Multi-Agent Support-to-Fix Pipeline

Relay is a 5-agent [LangGraph](https://github.com/langchain-ai/langgraph) pipeline that
takes an incoming support ticket and carries it all the way from triage to a final
reply — researching the issue, writing and reviewing a fix, and looping back for
another attempt when the fix doesn't pass review.

It combines three workflow patterns people usually build separately — a research
assistant, an autonomous "coding crew", and a support/ops triage bot — into one
linear graph with a real conditional retry loop.

## Documentation

[`docs/DOCUMENTATION.md`](docs/DOCUMENTATION.md) — architecture, the full agent graph, and a
glossary of every non-obvious term used in this project (conditional edges, the retry loop,
pluggable persistence, and more).

## How it works

```
Triage ──question──► Respond ──► END
   │
   └──bug/feature──► Research ──► Code ──► Review ──┬─pass / retries exhausted─► Respond ──► END
                                     ▲                │
                                     └────fail, retry─┘
```

1. **Triage** — classifies the incoming ticket as `question`, `bug`, or `feature`.
   A plain question short-circuits straight to **Respond**; nothing else runs.
2. **Research** — investigates the issue and writes research notes.
3. **Coder** — writes a patch based on the research notes (or the reviewer's
   feedback, on a retry).
4. **Reviewer** — checks the patch. On a pass, the ticket moves to **Respond**.
   On a fail, it loops back to **Coder** with feedback — up to `max_retries`
   times, after which it gives up and responds anyway with whatever the last
   attempt produced.
5. **Respond** — writes the final reply back to the user, including the patch
   when one exists.

Every step appends a trace entry (agent name, a short note, timestamp), so a run's
full reasoning path is visible in the UI and the API response.

## Stack

- **FastAPI** — backend, serving both the JSON API and a static single-page UI.
- **LangGraph** (`StateGraph`) — the agent graph itself: conditional edges,
  state, and the retry loop.
- **Groq** (via `langchain-groq`) — the LLM backend in production. A deterministic
  `FakeLLMClient` is used instead whenever `GROQ_API_KEY` isn't set, so the whole
  pipeline runs and is fully testable with no API key and no network access.
- **Zoho Catalyst AppSail** — hosting. Persistence is pluggable: a `RunStore`
  abstraction has a `SQLiteRunStore` (local dev/tests) and a `CatalystRunStore`
  (production, via Catalyst's Data Store). `get_default_store()` tries Catalyst
  first and falls back to SQLite automatically, so local development needs no
  cloud credentials at all.

## API

| Method | Path                | Description                                   |
|--------|---------------------|------------------------------------------------|
| GET    | `/healthz`          | Health check                                   |
| POST   | `/api/run`          | Run a ticket through the pipeline              |
| GET    | `/api/runs`         | List past runs                                 |
| GET    | `/api/runs/{id}`    | Fetch one run by id                            |

`POST /api/run` takes `{"ticket_text": "..."}` (1–4000 chars) and returns the
ticket type, the full agent trace, the retry count, whether review passed, the
final patch (if any), and the final reply.

## Running locally

```bash
python3 -m venv .venv
source .venv/bin/activate   # .venv\Scripts\activate on Windows
pip install -r requirements.txt
pip install -r requirements-dev.txt   # for running tests
python run.py
```

The app starts on port 9000 (or `$PORT`) and serves its UI at `/`. Without a
`GROQ_API_KEY` set, it runs entirely on the deterministic fake LLM — handy for
trying it out or running the tests with no external dependencies.

## Tests

```bash
python -m pytest -q
```

13 tests, all passing, covering:
- the full graph (bug-ticket pipeline with a retry, question short-circuit,
  feature classification, retry-loop termination, trace structure), and
- the API (health check, UI served, bug/question runs, validation errors,
  persistence + listing + fetch-by-id, 404 on unknown run).

```
.............                                                            [100%]
13 passed
```

## A note on the `zcatalyst-sdk` dependency

`zcatalyst-sdk` (the official Python SDK for Zoho Catalyst, used by
`CatalystRunStore` for production persistence) publishes a wheel that pins
`typing-extensions~=4.12.1`. That's incompatible with the `typing-extensions
>=4.16.0` required by FastAPI, Pydantic, Groq, and several other dependencies
of this project — installing everything from one `requirements.txt` with
`pip install -r requirements.txt` fails with `ResolutionImpossible`.

The SDK's own runtime dependencies (`requests`, `websocket-client`) are
already satisfied by the versions this project needs anyway, and the package
has been verified to import and work correctly against `typing-extensions
4.16.0` despite its stricter declared pin. So `zcatalyst_sdk` is kept out of
`requirements.txt` and listed instead in `requirements-catalyst.txt`, which
`run.py` installs separately with `pip install --no-deps` on startup if the
package isn't already present. This keeps the main dependency resolution
conflict-free while still getting the real SDK into the running app before
it starts serving requests. Verified end-to-end in a clean virtual
environment: a plain `pip install -r requirements.txt` succeeds, the app
starts, `zcatalyst_sdk` self-installs on first run, and all 13 tests pass.

## License

Personal portfolio project.
