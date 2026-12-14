from datetime import datetime, timezone
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],  # แก้จาก ["GET"] เป็น ["*"] เพื่อให้รับ POST ได้
    allow_headers=["*"],
)

# โครงสร้างข้อมูลที่ ESP32 ส่งเข้ามา
class SensorData(BaseModel):
    station_id: str
    name: str
    temperature_c: float
    humidity_pct: float
    pressure_hpa: float
    msl_pressure_hpa: float

# ตัวแปรเก็บข้อมูลล่าสุดที่ได้รับจาก ESP32
latest_readings = {}

# 1. ช่องทางสำหรับ ESP32 ส่งข้อมูลเข้ามา (POST)
@app.post("/api/stations/update")
def update_station_data(data: SensorData):
    latest_readings[data.station_id] = {
        "station_id": data.station_id,
        "name": data.name,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "temperature_c": round(data.temperature_c, 1),
        "humidity_pct": round(data.humidity_pct, 1),
        "pressure_hpa": round(data.pressure_hpa, 1),
        "msl_pressure_hpa": round(data.msl_pressure_hpa, 1),
    }
    return {"status": "success", "received": latest_readings[data.station_id]}

# 2. ช่องทางสำหรับหน้าเว็บดึงข้อมูลล่าสุดไปแสดง (GET)
@app.get("/api/stations/latest")
def get_latest_stations():
    return {"stations": list(latest_readings.values())}
