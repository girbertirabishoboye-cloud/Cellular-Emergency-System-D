import os
import sqlite3
from datetime import datetime, timezone
from typing import Optional, Literal

from fastapi import FastAPI, Header, HTTPException, Query
from pydantic import BaseModel, Field
from dotenv import load_dotenv

load_dotenv()

DB_PATH = os.getenv("DATABASE_PATH", "emergency_system.db")
API_KEY = os.getenv("API_KEY", "").strip()
if len(API_KEY) < 32:
    raise RuntimeError("API_KEY is missing or too short. Set a unique random secret (at least 32 characters) in your local .env file.")

app = FastAPI(title="Cellular Emergency System API", version="1.0.0")


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with db() as con:
        con.executescript("""
        CREATE TABLE IF NOT EXISTS events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            event_type TEXT NOT NULL,
            caller_number TEXT,
            latitude REAL,
            longitude REAL,
            gps_valid INTEGER DEFAULT 0,
            gps_source TEXT,
            nearest_contact_name TEXT,
            nearest_contact_phone TEXT,
            distance_km REAL,
            call_status TEXT,
            message TEXT,
            device_id TEXT DEFAULT 'ESP32-01',
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS stations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            service_type TEXT NOT NULL,
            latitude REAL NOT NULL,
            longitude REAL NOT NULL,
            phone TEXT,
            active INTEGER DEFAULT 1
        );
        CREATE TABLE IF NOT EXISTS device_status (
            device_id TEXT PRIMARY KEY,
            status TEXT NOT NULL,
            latitude REAL,
            longitude REAL,
            last_seen TEXT NOT NULL
        );
        """)
        count = con.execute("SELECT COUNT(*) FROM stations").fetchone()[0]
        if count == 0:
            # Illustrative test records only. Replace with verified operational contacts.
            con.executemany(
                """INSERT INTO stations
                (name, service_type, latitude, longitude, phone)
                VALUES (?, ?, ?, ?, ?)""",
                [
                    ("Kigali Police Test Station", "Police", -1.9500, 30.0600, "0783003109"),
                    ("Kigali Fire Test Station", "Fire", -1.9440, 30.0610, ""),
                    ("Kigali Medical Test Station", "Medical", -1.9560, 30.0580, ""),
                ],
            )


@app.on_event("startup")
def startup():
    init_db()


class EventIn(BaseModel):
    event_type: str = Field(..., min_length=2, max_length=60)
    caller_number: Optional[str] = None
    latitude: Optional[float] = Field(None, ge=-90, le=90)
    longitude: Optional[float] = Field(None, ge=-180, le=180)
    gps_valid: bool = False
    gps_source: Optional[str] = None
    nearest_contact_name: Optional[str] = None
    nearest_contact_phone: Optional[str] = None
    distance_km: Optional[float] = Field(None, ge=0)
    call_status: Optional[str] = None
    message: Optional[str] = None
    device_id: str = "ESP32-01"


class DeviceHeartbeat(BaseModel):
    device_id: str = "ESP32-01"
    status: str = "online"
    latitude: Optional[float] = Field(None, ge=-90, le=90)
    longitude: Optional[float] = Field(None, ge=-180, le=180)


class StationIn(BaseModel):
    name: str
    service_type: str
    latitude: float = Field(..., ge=-90, le=90)
    longitude: float = Field(..., ge=-180, le=180)
    phone: Optional[str] = None


def require_key(x_api_key: Optional[str]):
    if not x_api_key or x_api_key != API_KEY:
        raise HTTPException(status_code=401, detail="Invalid or missing API key")


@app.get("/")
def root():
    return {"service": "Cellular Emergency System API", "status": "running"}


@app.get("/health")
def health():
    return {"status": "ok", "time": utc_now()}


@app.post("/api/events")
def create_event(payload: EventIn, x_api_key: Optional[str] = Header(None)):
    require_key(x_api_key)
    created = utc_now()
    with db() as con:
        cur = con.execute("""
            INSERT INTO events (
                event_type, caller_number, latitude, longitude, gps_valid,
                gps_source, nearest_contact_name, nearest_contact_phone,
                distance_km, call_status, message, device_id, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            payload.event_type, payload.caller_number, payload.latitude,
            payload.longitude, int(payload.gps_valid), payload.gps_source,
            payload.nearest_contact_name, payload.nearest_contact_phone,
            payload.distance_km, payload.call_status, payload.message,
            payload.device_id, created
        ))
        event_id = cur.lastrowid
    return {"accepted": True, "event_id": event_id, "created_at": created}


@app.post("/api/device/heartbeat")
def heartbeat(payload: DeviceHeartbeat, x_api_key: Optional[str] = Header(None)):
    require_key(x_api_key)
    now = utc_now()
    with db() as con:
        con.execute("""
            INSERT INTO device_status(device_id, status, latitude, longitude, last_seen)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(device_id) DO UPDATE SET
                status=excluded.status, latitude=excluded.latitude,
                longitude=excluded.longitude, last_seen=excluded.last_seen
        """, (payload.device_id, payload.status, payload.latitude, payload.longitude, now))
    return {"accepted": True, "last_seen": now}


@app.get("/api/events")
def list_events(limit: int = Query(100, ge=1, le=1000)):
    with db() as con:
        rows = con.execute(
            "SELECT * FROM events ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
    return [dict(r) for r in rows]


@app.get("/api/stations")
def list_stations():
    with db() as con:
        rows = con.execute("SELECT * FROM stations WHERE active=1 ORDER BY name").fetchall()
    return [dict(r) for r in rows]


@app.post("/api/stations")
def add_station(payload: StationIn, x_api_key: Optional[str] = Header(None)):
    require_key(x_api_key)
    with db() as con:
        cur = con.execute("""
            INSERT INTO stations(name, service_type, latitude, longitude, phone)
            VALUES (?, ?, ?, ?, ?)
        """, (payload.name, payload.service_type, payload.latitude,
              payload.longitude, payload.phone))
        station_id = cur.lastrowid
    return {"created": True, "id": station_id}


@app.get("/api/device/status")
def get_device_status():
    with db() as con:
        rows = con.execute("SELECT * FROM device_status ORDER BY last_seen DESC").fetchall()
    return [dict(r) for r in rows]
