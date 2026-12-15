from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
import sqlite3

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

THAI_TZ = timezone(timedelta(hours=7))
TARGET_HOURS = [1, 4, 7, 10, 13, 16, 19, 22]
RETENTION_DAYS = 3
DB_PATH = "weather.db"


class SensorData(BaseModel):
    station_id: str
    name: str
    temperature_c: float
    humidity_pct: float
    pressure_hpa: float
    msl_pressure_hpa: float


def get_conn():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with get_conn() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS latest_stations (
                station_id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                timestamp TEXT NOT NULL,
                date_str TEXT NOT NULL,
                time_slot TEXT NOT NULL,
                temperature_c REAL NOT NULL,
                humidity_pct REAL NOT NULL,
                pressure_hpa REAL NOT NULL,
                msl_pressure_hpa REAL NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS history_records (
                slot_key TEXT PRIMARY KEY,
                station_id TEXT NOT NULL,
                name TEXT NOT NULL,
                timestamp TEXT NOT NULL,
                date_str TEXT NOT NULL,
                time_slot TEXT NOT NULL,
                temperature_c REAL NOT NULL,
                humidity_pct REAL NOT NULL,
                pressure_hpa REAL NOT NULL,
                msl_pressure_hpa REAL NOT NULL
            )
        """)


def cleanup_expired_history(now_thai: datetime) -> int:
    # เก็บ 3 วันรวมวันนี้ เช่น วันที่ 15 เก็บวันที่ 13, 14, 15 -> ลบวันที่เก่ากว่า (วันนี้ - 2 วัน)
    cutoff_date = (now_thai - timedelta(days=RETENTION_DAYS - 1)).strftime("%Y-%m-%d")
    with get_conn() as conn:
        cur = conn.execute(
            "DELETE FROM history_records WHERE date_str < ?",
            (cutoff_date,),
        )
        return cur.rowcount


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    cleanup_expired_history(datetime.now(THAI_TZ))
    yield


app = FastAPI(lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.post("/api/stations/update")
def update_station_data(data: SensorData):
    now_thai = datetime.now(THAI_TZ)
    date_str = now_thai.strftime("%Y-%m-%d")
    time_slot = f"{now_thai.hour:02d}:00"

    record = {
        "station_id": data.station_id,
        "name": data.name,
        "timestamp": now_thai.isoformat(),
        "date_str": date_str,
        "time_slot": time_slot,
        "temperature_c": round(data.temperature_c, 1),
        "humidity_pct": round(data.humidity_pct, 1),
        "pressure_hpa": round(data.pressure_hpa, 1),
        "msl_pressure_hpa": round(data.msl_pressure_hpa, 1),
    }

    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO latest_stations (
                station_id, name, timestamp, date_str, time_slot,
                temperature_c, humidity_pct, pressure_hpa, msl_pressure_hpa
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(station_id) DO UPDATE SET
                name = excluded.name,
                timestamp = excluded.timestamp,
                date_str = excluded.date_str,
                time_slot = excluded.time_slot,
                temperature_c = excluded.temperature_c,
                humidity_pct = excluded.humidity_pct,
                pressure_hpa = excluded.pressure_hpa,
                msl_pressure_hpa = excluded.msl_pressure_hpa
            """,
            (
                record["station_id"],
                record["name"],
                record["timestamp"],
                record["date_str"],
                record["time_slot"],
                record["temperature_c"],
                record["humidity_pct"],
                record["pressure_hpa"],
                record["msl_pressure_hpa"],
            ),
        )

        if now_thai.hour in TARGET_HOURS:
            slot_key = f"{date_str}_{time_slot}_{data.station_id}"
            conn.execute(
                """
                INSERT OR IGNORE INTO history_records (
                    slot_key, station_id, name, timestamp, date_str, time_slot,
                    temperature_c, humidity_pct, pressure_hpa, msl_pressure_hpa
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    slot_key,
                    record["station_id"],
                    record["name"],
                    record["timestamp"],
                    record["date_str"],
                    record["time_slot"],
                    record["temperature_c"],
                    record["humidity_pct"],
                    record["pressure_hpa"],
                    record["msl_pressure_hpa"],
                ),
            )

    deleted_count = cleanup_expired_history(now_thai)
    return {
        "status": "success",
        "deleted_expired_records": deleted_count,
        "received": record,
    }


@app.get("/api/stations/latest")
def get_latest_stations():
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT station_id, name, timestamp, date_str, time_slot,
                   temperature_c, humidity_pct, pressure_hpa, msl_pressure_hpa
            FROM latest_stations
            """
        ).fetchall()
    return {"stations": [dict(r) for r in rows]}


@app.get("/api/stations/history")
def get_station_history():
    cleanup_expired_history(datetime.now(THAI_TZ))
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT station_id, name, timestamp, date_str, time_slot,
                   temperature_c, humidity_pct, pressure_hpa, msl_pressure_hpa
            FROM history_records
            ORDER BY date_str DESC, time_slot DESC
            """
        ).fetchall()
    return {"history": [dict(r) for r in rows]}
