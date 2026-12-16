from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
import psycopg
from psycopg.rows import dict_row
from pydantic import BaseModel

THAI_TZ = timezone(timedelta(hours=7))
TARGET_HOURS = [1, 4, 7, 10, 13, 16, 19, 22]
RETENTION_DAYS = 3

DATABASE_URL = os.environ.get("DATABASE_URL")
if not DATABASE_URL:
    raise RuntimeError("กรุณาตั้งค่า Environment Variable ชื่อ DATABASE_URL บน Render")


class SensorData(BaseModel):
    station_id: str
    name: str
    temperature_c: float
    humidity_pct: float
    pressure_hpa: float
    msl_pressure_hpa: float


def get_conn():
    return psycopg.connect(DATABASE_URL, row_factory=dict_row)


def init_db():
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                CREATE TABLE IF NOT EXISTS latest_stations (
                    station_id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    timestamp TEXT NOT NULL,
                    date_str TEXT NOT NULL,
                    time_slot TEXT NOT NULL,
                    temperature_c DOUBLE PRECISION NOT NULL,
                    humidity_pct DOUBLE PRECISION NOT NULL,
                    pressure_hpa DOUBLE PRECISION NOT NULL,
                    msl_pressure_hpa DOUBLE PRECISION NOT NULL
                )
            """)
            cur.execute("""
                CREATE TABLE IF NOT EXISTS history_records (
                    slot_key TEXT PRIMARY KEY,
                    station_id TEXT NOT NULL,
                    name TEXT NOT NULL,
                    timestamp TEXT NOT NULL,
                    date_str TEXT NOT NULL,
                    time_slot TEXT NOT NULL,
                    temperature_c DOUBLE PRECISION NOT NULL,
                    humidity_pct DOUBLE PRECISION NOT NULL,
                    pressure_hpa DOUBLE PRECISION NOT NULL,
                    msl_pressure_hpa DOUBLE PRECISION NOT NULL
                )
            """)


def cleanup_expired_history(now_thai: datetime) -> int:
    cutoff_date = (now_thai - timedelta(days=RETENTION_DAYS - 1)).strftime("%Y-%m-%d")
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "DELETE FROM history_records WHERE date_str < %s",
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


@app.get("/")
def root():
    return {"status": "ok", "message": "Weather API (PostgreSQL) is running"}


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
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO latest_stations (
                    station_id, name, timestamp, date_str, time_slot,
                    temperature_c, humidity_pct, pressure_hpa, msl_pressure_hpa
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (station_id) DO UPDATE SET
                    name = EXCLUDED.name,
                    timestamp = EXCLUDED.timestamp,
                    date_str = EXCLUDED.date_str,
                    time_slot = EXCLUDED.time_slot,
                    temperature_c = EXCLUDED.temperature_c,
                    humidity_pct = EXCLUDED.humidity_pct,
                    pressure_hpa = EXCLUDED.pressure_hpa,
                    msl_pressure_hpa = EXCLUDED.msl_pressure_hpa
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
                cur.execute(
                    """
                    INSERT INTO history_records (
                        slot_key, station_id, name, timestamp, date_str, time_slot,
                        temperature_c, humidity_pct, pressure_hpa, msl_pressure_hpa
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (slot_key) DO NOTHING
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
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT station_id, name, timestamp, date_str, time_slot,
                       temperature_c, humidity_pct, pressure_hpa, msl_pressure_hpa
                FROM latest_stations
                """
            )
            rows = cur.fetchall()
    return {"stations": rows}


@app.get("/api/stations/history")
def get_station_history():
    cleanup_expired_history(datetime.now(THAI_TZ))
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT station_id, name, timestamp, date_str, time_slot,
                       temperature_c, humidity_pct, pressure_hpa, msl_pressure_hpa
                FROM history_records
                ORDER BY date_str DESC, time_slot DESC
                """
            )
            rows = cur.fetchall()
    return {"history": rows}
