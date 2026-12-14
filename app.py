from datetime import datetime, timezone, timedelta
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

THAI_TZ = timezone(timedelta(hours=7))
TARGET_HOURS = [1, 4, 7, 10, 13, 16, 19, 22]

class SensorData(BaseModel):
    station_id: str
    name: str
    temperature_c: float
    humidity_pct: float
    pressure_hpa: float
    msl_pressure_hpa: float

latest_readings = {}
history_records = {}  # เก็บประวัติย้อนหลังไม่เกิน 3 วัน

def cleanup_old_history(now_thai: datetime):
    # คำนวณวันที่ย้อนหลัง 3 วัน (เช่น วันนี้วันที่ 15 จะเก็บวันที่ 13, 14, 15)
    cutoff_date = (now_thai - timedelta(days=2)).strftime("%Y-%m-%d")
    keys_to_delete = [
        key for key, item in history_records.items()
        if item["date_str"] < cutoff_date
    ]
    for key in keys_to_delete:
        del history_records[key]

@app.post("/api/stations/update")
def update_station_data(data: SensorData):
    now_thai = datetime.now(THAI_TZ)
    date_str = now_thai.strftime("%Y-%m-%d")
    
    record = {
        "station_id": data.station_id,
        "name": data.name,
        "timestamp": now_thai.isoformat(),
        "date_str": date_str,
        "time_slot": f"{now_thai.hour:02d}:00",
        "temperature_c": round(data.temperature_c, 1),
        "humidity_pct": round(data.humidity_pct, 1),
        "pressure_hpa": round(data.pressure_hpa, 1),
        "msl_pressure_hpa": round(data.msl_pressure_hpa, 1),
    }
    
    # 1. อัปเดตข้อมูลล่าสุด
    latest_readings[data.station_id] = record

    # 2. บันทึกลงประวัติย้อนหลังหากตรงกับ 8 รอบเวลาตรวจอากาศ
    if now_thai.hour in TARGET_HOURS:
        slot_key = f"{date_str}_{record['time_slot']}_{data.station_id}"
        if slot_key not in history_records:
            history_records[slot_key] = record

    # 3. ลบข้อมูลที่เก่าเกิน 3 วันออกอัตโนมัติ
    cleanup_old_history(now_thai)

    return {"status": "success", "received": record}

@app.get("/api/stations/latest")
def get_latest_stations():
    return {"stations": list(latest_readings.values())}

@app.get("/api/stations/history")
def get_station_history():
    # ส่งข้อมูลประวัติทั้งหมดที่มี (สูงสุด 3 วัน) เรียงจากใหม่ไปเก่า
    sorted_history = sorted(
        history_records.values(),
        key=lambda x: (x["date_str"], x["time_slot"]),
        reverse=True
    )
    return {"history": sorted_history}
