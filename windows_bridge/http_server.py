from __future__ import annotations

import uvicorn
from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from windows_bridge.bridge import bridge
from windows_bridge.config import API_KEY, CAPTURES_DIR, HOST, PORT
from windows_bridge.models import ActRequest, AppCommandRequest, ClipboardCommandRequest, FileCommandRequest, ObserveRequest, WindowCommandRequest


def require_api_key(x_api_key: str | None = Header(default=None)) -> None:
    if not API_KEY:
        return
    if x_api_key != API_KEY:
        raise HTTPException(status_code=401, detail="Invalid or missing X-API-Key header.")


def as_http_error(func, *args, **kwargs):
    try:
        return func(*args, **kwargs)
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=400, detail=str(exc)) from exc


app = FastAPI(
    title="Windows Bridge API v2",
    version="3.0.0",
    description="Agent-first Windows desktop bridge with session-based observation context and six primary commands.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1", "http://localhost"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.mount("/captures", StaticFiles(directory=str(CAPTURES_DIR)), name="captures")


@app.get("/")
def root(_: None = Depends(require_api_key)) -> dict:
    return {
        "name": "Windows Bridge API v2",
        "version": app.version,
        "auth_required": bool(API_KEY),
        "auth_header": "X-API-Key" if API_KEY else None,
        "captures_dir": str(CAPTURES_DIR),
        "routes": ["/observe", "/act", "/window", "/app", "/clipboard", "/file"],
        "mcp_entrypoint": "python .\\windows_bridge_mcp.py",
    }


@app.get("/health")
def health() -> dict:
    return bridge.health()


@app.post("/observe")
def observe(payload: ObserveRequest, _: None = Depends(require_api_key)) -> dict:
    return as_http_error(bridge.observe, payload)


@app.post("/act")
def act(payload: ActRequest, _: None = Depends(require_api_key)) -> dict:
    return as_http_error(bridge.act, payload)


@app.post("/window")
def window(payload: WindowCommandRequest, _: None = Depends(require_api_key)) -> dict:
    return as_http_error(bridge.window, payload)


@app.post("/app")
def app_command(payload: AppCommandRequest, _: None = Depends(require_api_key)) -> dict:
    return as_http_error(bridge.app, payload)


@app.post("/clipboard")
def clipboard(payload: ClipboardCommandRequest, _: None = Depends(require_api_key)) -> dict:
    return as_http_error(bridge.clipboard, payload)


@app.post("/file")
def file_command(payload: FileCommandRequest, _: None = Depends(require_api_key)) -> dict:
    return as_http_error(bridge.file, payload)


def print_startup_banner() -> None:
    print()
    print("Windows Bridge API v2")
    print(f"Listening on: http://{HOST}:{PORT}")
    if API_KEY:
        print(f"API key: {API_KEY}")
        print("Header: X-API-Key")
    else:
        print("API key: disabled for local use")
    print(f"Captures: {CAPTURES_DIR}")
    print("Primary routes: /observe /act /window /app /clipboard /file")
    print("MCP entrypoint: python .\\windows_bridge_mcp.py")
    print()


def main() -> None:
    print_startup_banner()
    uvicorn.run("windows_bridge.http_server:app", host=HOST, port=PORT, reload=False)
