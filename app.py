from datetime import datetime, timezone
import random
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["GET"],
    allow_headers=["*"],
)


def make_station_reading(station_id: str, name: str, base_temp: float):
  return {
      "station_id": station_id,
      "name": name,
      "timestamp": datetime.now(timezone.utc).isoformat(),
      "temperature_c": round(base_temp + random.uniform(-1.2, 1.2), 1),
      "humidity_pct": round(random.uniform(60.0, 82.0), 1),
      "pressure_hpa": round(random.uniform(1006.0, 1013.0), 1),
      
  }


@app.get("/api/stations/latest")
def get_latest_stations():
  return {
      "stations": [
          make_station_reading("ST-01", "สถานีจำลอง 1", 29.5),
          make_station_reading("ST-02", "สถานีจำลอง 2", 28.2),
      ]
  }