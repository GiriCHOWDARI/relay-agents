from __future__ import annotations

import os
from pathlib import Path
from typing import List, Optional

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .agents.graph import build_graph
from .agents.state import new_state
from .storage import get_default_store

STATIC_DIR = Path(__file__).parent / "static"

app = FastAPI(title="Relay — Multi-Agent Support-to-Fix Pipeline")

_graph = build_graph()
_store = get_default_store()


class RunRequest(BaseModel):
    ticket_text: str
    max_retries: Optional[int] = 2


class TraceStepOut(BaseModel):
    agent: str
    summary: str


class RunResponse(BaseModel):
    id: str
    ticket_type: Optional[str]
    retry_count: int
    review_passed: Optional[bool]
    final_reply: Optional[str]
    patch: Optional[str]
    trace: List[TraceStepOut]


@app.get("/healthz")
def healthz():
    return {"status": "ok"}


@app.post("/api/run", response_model=RunResponse)
def run_ticket(req: RunRequest):
    text = req.ticket_text.strip()
    if not text:
        raise HTTPException(status_code=400, detail="ticket_text must not be empty")
    if len(text) > 4000:
        raise HTTPException(status_code=400, detail="ticket_text is too long (max 4000 characters)")

    state = new_state(text, max_retries=req.max_retries or 2)
    result = _graph.invoke(state)

    run_id = _store.save_run(result)
    return RunResponse(
        id=run_id,
        ticket_type=result.get("ticket_type"),
        retry_count=result.get("retry_count", 0),
        review_passed=result.get("review_passed"),
        final_reply=result.get("final_reply"),
        patch=result.get("patch"),
        trace=result.get("trace", []),
    )


@app.get("/api/runs")
def list_runs(limit: int = 20):
    return _store.list_runs(limit=limit)


@app.get("/api/runs/{run_id}")
def get_run(run_id: str):
    run = _store.get_run(run_id)
    if not run:
        raise HTTPException(status_code=404, detail="run not found")
    return run


# Serve the static frontend
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/")
def index():
    return FileResponse(str(STATIC_DIR / "index.html"))
