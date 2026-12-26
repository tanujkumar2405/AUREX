import asyncio
import secrets
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException, Header
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
import uvicorn

from . import config, memory
from .agent import respond
from . import learning

ROOT = Path(__file__).resolve().parent.parent
app = FastAPI(title="AUREX Personal AI", docs_url=None, redoc_url=None)
app.mount("/static", StaticFiles(directory=ROOT / "dashboard"), name="static")
devices = {}
assistant_clients = set()
device_lock = asyncio.Lock()

@app.on_event("startup")
async def startup():
    memory.init_db()
    if config.LEARNING_ENABLED:
        asyncio.create_task(learning.autonomous_loop())

@app.get("/")
async def home():
    return HTMLResponse((ROOT / "dashboard" / "index.html").read_text(encoding="utf-8"))

@app.get("/api/status")
async def status():
    try:
        now = datetime.now(ZoneInfo(config.TIMEZONE))
    except ZoneInfoNotFoundError:
        now = datetime.now().astimezone()
    async with device_lock:
        connected = [k for k, v in devices.items() if v.get("connected")]
    return {
        "name": config.NAME,
        "status": "online",
        "devices": connected,
        "time": now.isoformat(),
        "timezone": config.TIMEZONE,
        "model": config.OLLAMA_MODEL,
        "learning_enabled": config.LEARNING_ENABLED,
        "learning_domains": config.LEARNING_DOMAINS,
        "recent_research": memory.recent_research(5)
    }

@app.websocket("/ws/assistant")
async def assistant_ws(ws: WebSocket):
    token = ws.query_params.get("token", "")
    if not secrets.compare_digest(token, config.PAIRING_TOKEN):
        await ws.close(code=1008)
        return
    await ws.accept()
    assistant_clients.add(ws)
    try:
        if config.GREETING_ENABLED:
            await ws.send_json({
                "type": "assistant",
                "kind": "greeting",
                "text": "AUREX is online. What would you like to work on?"
            })
        while True:
            data = await ws.receive_json()
            if data.get("type") != "chat":
                continue
            text = str(data.get("text", "")).strip()[:4000]
            message_id = str(data.get("id", ""))[:80]
            if not text:
                continue
            # Generate using previous turns only, then persist this turn exactly once.
            memory.auto_capture_user_memory(text)
            answer = await respond(text)
            memory.add_message("user", text)
            memory.add_message("assistant", answer)
            await ws.send_json({
                "type": "assistant",
                "kind": "reply",
                "id": message_id,
                "text": answer
            })
    except WebSocketDisconnect:
        pass
    finally:
        assistant_clients.discard(ws)

async def broadcast_to_assistants(payload: dict):
    stale = []
    for client in list(assistant_clients):
        try:
            await client.send_json(payload)
        except Exception:
            stale.append(client)
    for client in stale:
        assistant_clients.discard(client)

@app.websocket("/ws/device")
async def device_ws(ws: WebSocket):
    token = ws.query_params.get("token", "")
    device_id = ws.query_params.get("id", "aurex-esp32")
    if not secrets.compare_digest(token, config.PAIRING_TOKEN):
        await ws.close(code=1008)
        return
    await ws.accept()
    async with device_lock:
        devices[device_id] = {"connected": True, "last_seen": datetime.now().astimezone().isoformat()}
    await ws.send_json({"type": "hello", "name": config.NAME, "device_id": device_id})
    try:
        while True:
            msg = await ws.receive_json()
            async with device_lock:
                if device_id in devices:
                    devices[device_id].update({
                        "connected": True,
                        "last_seen": datetime.now().astimezone().isoformat(),
                        "last_message": msg.get("type", "unknown")
                    })
            if msg.get("type") == "ping":
                await ws.send_json({"type": "pong"})
            elif msg.get("type") == "button":
                await broadcast_to_assistants({
                    "type": "device_event",
                    "device_id": device_id,
                    "event": "boot_button",
                    "text": "ESP32 BOOT button pressed"
                })
    except WebSocketDisconnect:
        pass
    finally:
        async with device_lock:
            devices.pop(device_id, None)

@app.post("/api/memory")
async def add_memory(payload: dict):
    fact = str(payload.get("fact", "")).strip()
    if not fact or len(fact) > 500:
        raise HTTPException(400, "Provide a memory fact up to 500 characters")
    memory.save_memory(fact)
    return {"saved": True}

@app.get("/api/memory")
async def list_memory():
    return {"memories": memory.get_memories()}

@app.delete("/api/history")
async def delete_history():
    memory.clear_history()
    return {"cleared": True}

def run():
    uvicorn.run(app, host=config.HOST, port=config.PORT, log_level="info", access_log=False)


def _require_token(token: str):
    if not token or not secrets.compare_digest(token, config.PAIRING_TOKEN):
        raise HTTPException(401, "Invalid AUREX token")

@app.post("/api/learn")
async def start_learning(payload: dict, x_aurex_token: str = Header(default="", alias="X-AUREX-Token")):
    _require_token(x_aurex_token)
    query = str(payload.get("query", "")).strip()[:300]
    domain = str(payload.get("domain", "general knowledge"))
    if domain not in config.LEARNING_DOMAINS:
        raise HTTPException(400, "Unsupported learning domain")
    if not query:
        raise HTTPException(400, "Enter a topic to research")
    try:
        return await learning.research_topic(query, domain)
    except Exception as exc:
        raise HTTPException(502, f"Research failed: {type(exc).__name__}")

@app.get("/api/knowledge")
async def get_knowledge(q: str = "", limit: int = 10, x_aurex_token: str = Header(default="", alias="X-AUREX-Token")):
    _require_token(x_aurex_token)
    return {"items": learning.retrieve(q, max(1, min(limit, 20))) if q else [], "research": memory.recent_research(20)}
