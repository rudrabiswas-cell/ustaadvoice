from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Dict, Optional
from typing import Optional

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from app.database import get_conn, get_full_state, init_db
from app.parser import process_voice_command

BASE_DIR = Path(__file__).resolve().parent.parent
STATIC_DIR = BASE_DIR / "static"


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db(force_reset=False)
    yield


app = FastAPI(title="UstaadVoice API", version="1.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.exception_handler(Exception)
async def global_json_exception_handler(_: Request, exc: Exception):
    # Guarantee JSON responses instead of plain-text "Internal Server Error"
    return JSONResponse(
        status_code=500,
        content={"status": "error", "detail": f"{type(exc).__name__}: {exc}"},
    )


class VoiceCommandRequest(BaseModel):
    text: str
    simulate_noise: bool = False
    noise_confirmed: bool = False
    input_mode: str = "voice"
    teach_context: Optional[Dict[str, Any]] = None


class AccentRequest(BaseModel):
    spoken_phrase: str
    mapped_canonical: str
    target_type: str = "inventory"


class VoiceProfileRequest(BaseModel):
    owner_name: str
    voiceprint_locked: bool = True


@app.get("/", response_class=HTMLResponse)
def serve_home():
    index_file = STATIC_DIR / "index.html"
    if index_file.exists():
        return FileResponse(str(index_file))
    return HTMLResponse(
        "<h1>UstaadVoice Backend Running</h1><p>Add static/index.html to load the dashboard.</p>"
    )


@app.get("/manifest.json")
def serve_pwa_manifest():
    return JSONResponse(
        {
            "name": "UstaadVoice — Garage Voice Assistant",
            "short_name": "UstaadVoice",
            "start_url": "/",
            "display": "standalone",
            "background_color": "#090d16",
            "theme_color": "#f59e0b",
            "description": "Voice-first Hinglish inventory, billing, and P&L assistant for Indian mechanics.",
        }
    )


@app.get("/api/health")
def health():
    return {"status": "healthy", "service": "UstaadVoice"}


@app.get("/api/state")
def read_state(person: Optional[str] = None):
    return get_full_state(person_filter=person)


@app.post("/api/voice/command")
def handle_voice_command(payload: VoiceCommandRequest):
    if not payload.text.strip():
        raise HTTPException(status_code=400, detail="Command text cannot be empty.")
    return process_voice_command(
        raw_text=payload.text,
        simulate_noise=payload.simulate_noise,
        noise_confirmed=payload.noise_confirmed,
        input_mode=payload.input_mode,
        teach_context=payload.teach_context,
    )


@app.post("/api/accent")
def add_accent_mapping(payload: AccentRequest):
    phrase = payload.spoken_phrase.strip().lower()
    canonical = payload.mapped_canonical.strip()
    if not phrase or not canonical:
        raise HTTPException(status_code=400, detail="Both spoken phrase and mapped item are required.")
    conn = get_conn()
    try:
        conn.execute(
            "INSERT OR REPLACE INTO accent_profile (spoken_phrase, mapped_canonical, target_type) VALUES (?, ?, ?)",
            (phrase, canonical, payload.target_type),
        )
        conn.commit()
    finally:
        conn.close()
    return {
        "status": "ok",
        "spoken_reply": f"Saved '{phrase}' as {canonical} in your accent profile.",
        "state": get_full_state(),
    }


@app.delete("/api/accent/{accent_id}")
def delete_accent_mapping(accent_id: int):
    conn = get_conn()
    try:
        conn.execute("DELETE FROM accent_profile WHERE id = ?", (accent_id,))
        conn.commit()
    finally:
        conn.close()
    return {"status": "ok", "state": get_full_state()}


@app.post("/api/profile/voiceprint")
def update_voiceprint(payload: VoiceProfileRequest):
    conn = get_conn()
    try:
        conn.execute(
            "INSERT OR REPLACE INTO voice_settings (key, value) VALUES ('owner_name', ?)",
            (payload.owner_name.strip() or "Raju Ustaad",),
        )
        conn.execute(
            "INSERT OR REPLACE INTO voice_settings (key, value) VALUES ('voiceprint_locked', ?)",
            ("true" if payload.voiceprint_locked else "false",),
        )
        conn.commit()
    finally:
        conn.close()
    return {
        "status": "ok",
        "spoken_reply": f"Voiceprint profile updated for {payload.owner_name}.",
        "state": get_full_state(),
    }


@app.post("/api/reset")
def reset_demo_database():
    init_db(force_reset=True)
    return {
        "status": "ok",
        "spoken_reply": "Demo garage database reset to initial state.",
        "state": get_full_state(),
    }
