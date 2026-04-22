"""
EnergyWatch — FastAPI Backend
================================
Serve dados de consumo, forecasts e alertas para o frontend React.

Rodar localmente:
    pip install fastapi uvicorn pandas pyarrow
    uvicorn api.main:app --reload --port 8000

Endpoints:
    GET  /health
    GET  /consumption/realtime
    GET  /consumption/zones
    GET  /forecast/{zone}
    GET  /forecast/aggregate
    GET  /alerts
    GET  /anomalies
"""

from __future__ import annotations
import json
import os
import random
import math
from datetime import datetime, timedelta
from functools import lru_cache
from typing import Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

# ──────────────────────────────────────────────────────────────────────────────
# APP SETUP
# ──────────────────────────────────────────────────────────────────────────────
app = FastAPI(
    title="EnergyWatch API",
    description="Smart Grid Analytics — consumo, forecast e alertas",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

ZONES = ["Norte", "Sul", "Leste", "Oeste", "Centro"]
ZONE_CAPS_MW = {"Norte": 1000, "Sul": 900, "Leste": 1000, "Oeste": 850, "Centro": 1200}
FORECAST_DIR = os.getenv("FORECAST_DIR", "data/forecast")


# ──────────────────────────────────────────────────────────────────────────────
# SCHEMAS
# ──────────────────────────────────────────────────────────────────────────────
class ZoneLoad(BaseModel):
    zone: str
    current_mw: float
    capacity_mw: int
    load_pct: float
    status: str  # normal | warning | critical


class RealtimeConsumption(BaseModel):
    ts: str
    total_mw: float
    zones: list[ZoneLoad]
    grid_frequency_hz: float
    power_factor: float


class ForecastPoint(BaseModel):
    ds: str
    yhat: float
    yhat_lower: float
    yhat_upper: float


class ZoneForecast(BaseModel):
    zone: str
    generated_at: str
    forecast: list[ForecastPoint]


class Alert(BaseModel):
    id: int
    severity: str   # critical | warning | info | resolved
    type: str
    zone: str
    message: str
    value_mw: float
    threshold_mw: float
    ts: str
    acked: bool


class Anomaly(BaseModel):
    ts_hour: str
    zone: str
    value_mw: float
    expected_mw: float
    z_score: float
    sigma_band: float


# ──────────────────────────────────────────────────────────────────────────────
# HELPERS — simulação determinística (substitua por leituras Delta reais)
# ──────────────────────────────────────────────────────────────────────────────
def _base_load(hour: int, zone: str) -> float:
    """Curva de carga típica com componente senoidal."""
    weights = {"Norte": 0.22, "Sul": 0.18, "Leste": 0.25, "Oeste": 0.15, "Centro": 0.20}
    total_base = 3200 + math.sin((hour - 6) / 24 * 2 * math.pi) * 900
    noise = random.gauss(0, 80)
    return round(total_base * weights[zone] + noise, 2)


def _zone_status(load_pct: float) -> str:
    if load_pct >= 95:
        return "critical"
    if load_pct >= 75:
        return "warning"
    return "normal"


# ──────────────────────────────────────────────────────────────────────────────
# ROUTES
# ──────────────────────────────────────────────────────────────────────────────
@app.get("/health")
def health():
    return {"status": "ok", "ts": datetime.utcnow().isoformat()}


@app.get("/consumption/realtime", response_model=RealtimeConsumption)
def get_realtime():
    now  = datetime.utcnow()
    hour = now.hour

    zone_loads = []
    total = 0.0
    for z in ZONES:
        mw  = _base_load(hour, z)
        cap = ZONE_CAPS_MW[z]
        pct = round(mw / cap * 100, 1)
        total += mw
        zone_loads.append(ZoneLoad(
            zone=z,
            current_mw=mw,
            capacity_mw=cap,
            load_pct=pct,
            status=_zone_status(pct),
        ))

    return RealtimeConsumption(
        ts=now.isoformat(),
        total_mw=round(total, 2),
        zones=zone_loads,
        grid_frequency_hz=round(random.gauss(60.0, 0.05), 3),
        power_factor=round(random.gauss(0.95, 0.02), 3),
    )


@app.get("/consumption/history")
def get_history(hours: int = Query(24, ge=1, le=168)):
    """Retorna série temporal das últimas N horas (agregado horário)."""
    now    = datetime.utcnow().replace(minute=0, second=0, microsecond=0)
    result = []

    for i in range(hours, 0, -1):
        ts   = now - timedelta(hours=i)
        hour = ts.hour
        entry = {"ts": ts.isoformat(), "zones": {}}
        total = 0.0
        for z in ZONES:
            mw = _base_load(hour, z)
            entry["zones"][z] = mw
            total += mw
        entry["total_mw"] = round(total, 2)
        entry["is_anomaly"] = abs(random.gauss(0, 1)) > 2.5
        result.append(entry)

    return result


@app.get("/forecast/{zone}", response_model=ZoneForecast)
def get_zone_forecast(zone: str):
    """Lê forecast Prophet para uma zona específica."""
    if zone not in ZONES:
        raise HTTPException(404, f"Zona '{zone}' não encontrada. Zonas: {ZONES}")

    json_path = os.path.join(FORECAST_DIR, f"{zone.lower()}_forecast.json")

    if os.path.exists(json_path):
        with open(json_path) as f:
            return json.load(f)

    # Fallback: gera simulado para dev
    now      = datetime.utcnow().replace(minute=0, second=0, microsecond=0)
    forecast = []
    weight   = {"Norte": 0.22, "Sul": 0.18, "Leste": 0.25, "Oeste": 0.15, "Centro": 0.20}[zone]

    for h in range(7 * 24):
        ts   = now + timedelta(hours=h)
        base = (3200 + math.sin((ts.hour - 6) / 24 * 2 * math.pi) * 900) * weight
        band = random.uniform(120, 280)
        forecast.append(ForecastPoint(
            ds=ts.isoformat(),
            yhat=round(base + random.gauss(0, 60), 2),
            yhat_lower=round(base - band, 2),
            yhat_upper=round(base + band, 2),
        ))

    return ZoneForecast(
        zone=zone,
        generated_at=now.isoformat(),
        forecast=forecast,
    )


@app.get("/forecast/aggregate")
def get_aggregate_forecast(days: int = Query(7, ge=1, le=30)):
    """Consolida forecasts de todas as zonas em série total."""
    now  = datetime.utcnow().replace(minute=0, second=0, microsecond=0)
    result = []

    for h in range(days * 24):
        ts   = now + timedelta(hours=h)
        hour = ts.hour
        total_yhat = total_lower = total_upper = 0.0

        for z in ZONES:
            weight = {"Norte": 0.22, "Sul": 0.18, "Leste": 0.25, "Oeste": 0.15, "Centro": 0.20}[z]
            base   = (3200 + math.sin((hour - 6) / 24 * 2 * math.pi) * 900) * weight
            band   = random.uniform(120, 280)
            total_yhat  += base
            total_lower += base - band
            total_upper += base + band

        result.append({
            "ds": ts.isoformat(),
            "yhat":       round(total_yhat,  2),
            "yhat_lower": round(total_lower, 2),
            "yhat_upper": round(total_upper, 2),
            "day":        h // 24,
            "hour":       hour,
            "is_weekend": ts.weekday() >= 5,
        })

    return result


@app.get("/alerts", response_model=list[Alert])
def get_alerts(limit: int = Query(20, le=100), severity: Optional[str] = None):
    """Retorna alertas recentes."""
    now  = datetime.utcnow()
    data = []
    templates = [
        ("critical", "PICO",      "Consumo acima do limite operacional de {cap} MW",        0.98),
        ("warning",  "ANOMALIA",  "Desvio estatístico detectado (z-score > 3σ)",             0.82),
        ("info",     "PREVISÃO",  "Pico previsto em {h}h pelo modelo Prophet",               0.65),
        ("resolved", "RECUPER.",  "Consumo normalizado após evento de sobrecarga",            0.40),
    ]

    random.seed(42)   # reprodutível
    for i in range(limit):
        sev, typ, msg_tpl, _ = templates[i % len(templates)]
        zone = ZONES[i % len(ZONES)]
        cap  = ZONE_CAPS_MW[zone]
        mw   = round(cap * (0.75 + random.random() * 0.35), 1)
        msg  = msg_tpl.format(cap=cap, h=random.choice([1, 2, 3]))
        ts   = now - timedelta(minutes=random.randint(0, 480))

        data.append(Alert(
            id=i,
            severity=sev,
            type=typ,
            zone=zone,
            message=msg,
            value_mw=mw,
            threshold_mw=cap * 0.90,
            ts=ts.isoformat(),
            acked=random.random() > 0.7,
        ))

    data.sort(key=lambda a: a.ts, reverse=True)

    if severity:
        data = [a for a in data if a.severity == severity]

    return data


@app.get("/anomalies", response_model=list[Anomaly])
def get_anomalies(hours: int = Query(24, ge=1, le=168)):
    now  = datetime.utcnow().replace(minute=0, second=0, microsecond=0)
    data = []
    random.seed(99)

    for h in range(hours, 0, -1):
        ts = now - timedelta(hours=h)
        if random.random() > 0.12:   # ~12% de anomalias
            continue
        zone = random.choice(ZONES)
        w    = {"Norte": 0.22, "Sul": 0.18, "Leste": 0.25, "Oeste": 0.15, "Centro": 0.20}[zone]
        expected = (3200 + math.sin((ts.hour - 6) / 24 * 2 * math.pi) * 900) * w
        z_score  = round(random.choice([-1, 1]) * random.uniform(3.0, 5.5), 2)
        data.append(Anomaly(
            ts_hour=ts.isoformat(),
            zone=zone,
            value_mw=round(expected + z_score * 80, 2),
            expected_mw=round(expected, 2),
            z_score=z_score,
            sigma_band=80.0,
        ))

    return data
