import asyncio
import json
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, date as date_type
from typing import Optional

from dotenv import load_dotenv

load_dotenv()

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .excel_generator import generate_excel
from .jira_client import fetch_all_tickets
from .mongo_client import get_document_ids
from .parser import parse_description

SESSION_URL_BASE = "https://platform.dxfactor.com/member-concierge/chat-log"

app = FastAPI(title="OMAP Jira → Excel")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
app.mount("/static", StaticFiles(directory="frontend"), name="static")


@app.get("/")
async def index():
    return FileResponse("frontend/index.html")


class ProcessRequest(BaseModel):
    org_id: str
    date_from: Optional[date_type] = None
    date_to: Optional[date_type] = None


def _sse(data: dict) -> str:
    return f"data: {json.dumps(data)}\n\n"


def _matches(ticket: dict, org_id: str, date_from, date_to, parsed: dict) -> bool:
    if parsed.get("org_id") != org_id:
        return False
    if date_from or date_to:
        created_str = ticket.get("fields", {}).get("created", "")
        try:
            created = datetime.fromisoformat(created_str.replace("Z", "+00:00")).date()
        except Exception:
            return False
        if date_from and created < date_from:
            return False
        if date_to and created > date_to:
            return False
    return True


@app.post("/api/process/stream")
async def process_stream(req: ProcessRequest):
    """SSE endpoint — streams ticket and document events as they resolve."""

    org_id = req.org_id.strip()
    if not org_id:
        raise HTTPException(400, "Organization ID is required")

    async_queue: asyncio.Queue = asyncio.Queue()
    loop = asyncio.get_event_loop()

    def push(data: dict):
        loop.call_soon_threadsafe(async_queue.put_nowait, data)

    def run_sync():
        try:
            matched = []

            def on_ticket(issue: dict):
                ticket_id = issue.get("key", "")
                raw_desc = issue.get("fields", {}).get("description") or ""
                parsed = parse_description(raw_desc)
                session_id = parsed.get("session_id", "")

                # Push every ticket so the UI can show progress
                push({"type": "ticket", "key": ticket_id, "session_id": session_id})

                if _matches(issue, org_id, req.date_from, req.date_to, parsed):
                    matched.append((ticket_id, parsed))

            fetch_all_tickets(org_id=org_id, on_ticket=on_ticket)

            # Batch MongoDB lookup
            push({"type": "mongo_start", "count": len(matched)})
            session_ids = [p.get("session_id", "") for _, p in matched if p.get("session_id")]
            doc_id_map = get_document_ids(session_ids) if session_ids else {}

            for session_id, doc_id in doc_id_map.items():
                push({"type": "document", "session_id": session_id, "document_id": doc_id})

            rows = []
            for ticket_id, parsed in matched:
                session_id = parsed.get("session_id", "")
                document_id = doc_id_map.get(session_id)
                rows.append({
                    "ticket_id": ticket_id,
                    "session_id": session_id,
                    "session_url": f"{SESSION_URL_BASE}/{document_id}" if document_id else "",
                    "note": parsed.get("note", ""),
                })

            push({"type": "complete", "total": len(rows), "rows": rows})

        except Exception as e:
            push({"type": "error", "msg": str(e)})

    executor = ThreadPoolExecutor(max_workers=1)
    loop.run_in_executor(executor, run_sync)

    async def generate():
        while True:
            try:
                event = await asyncio.wait_for(async_queue.get(), timeout=60)
                yield _sse(event)
                if event.get("type") in ("complete", "error"):
                    break
            except asyncio.TimeoutError:
                yield _sse({"type": "keepalive"})

    return StreamingResponse(generate(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.post("/api/download")
async def download_excel(req: ProcessRequest):
    """Generates and returns the Excel file."""
    org_id = req.org_id.strip()
    if not org_id:
        raise HTTPException(400, "Organization ID is required")

    try:
        tickets = fetch_all_tickets(org_id=org_id)
    except Exception as e:
        raise HTTPException(502, f"Jira error: {e}")

    matched = []
    for ticket in tickets:
        raw_desc = ticket.get("fields", {}).get("description") or ""
        parsed = parse_description(raw_desc)
        if _matches(ticket, org_id, req.date_from, req.date_to, parsed):
            matched.append((ticket["key"], parsed))

    session_ids = [p.get("session_id", "") for _, p in matched if p.get("session_id")]
    doc_id_map = get_document_ids(session_ids) if session_ids else {}

    rows = []
    for ticket_id, parsed in matched:
        session_id = parsed.get("session_id", "")
        document_id = doc_id_map.get(session_id)
        rows.append({
            "ticket_id": ticket_id,
            "session_id": session_id,
            "session_url": f"{SESSION_URL_BASE}/{document_id}" if document_id else "",
            "note": parsed.get("note", ""),
        })

    if not rows:
        raise HTTPException(404, f"No tickets found for Organization ID {org_id}")

    xlsx_bytes = generate_excel(org_id, rows)
    return Response(
        content=xlsx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="org_{org_id}_sessions.xlsx"'},
    )
