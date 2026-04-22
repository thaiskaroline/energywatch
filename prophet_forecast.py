"""
EnergyWatch — Prophet Forecasting
===================================
Lê séries por zona do Delta Lake, treina um modelo Prophet
por zona/hora e exporta os forecasts de volta ao Delta.

Requisitos:
    pip install prophet pandas pyarrow deltalake
"""

import os
import json
import datetime
import logging
import pandas as pd
from prophet import Prophet
from prophet.diagnostics import cross_validation, performance_metrics
from deltalake import DeltaTable, write_deltalake

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("energywatch.forecast")

# ──────────────────────────────────────────────────────────────────────────────
# CONFIG
# ──────────────────────────────────────────────────────────────────────────────
ZONES          = ["Norte", "Sul", "Leste", "Oeste", "Centro"]
INPUT_DIR      = "data/prophet_input"          # CSVs exportados pelo ETL
OUTPUT_DIR     = "data/forecast"               # Delta ou Parquet de saída
FORECAST_DAYS  = 7
CV_INITIAL     = "365 days"
CV_PERIOD      = "30 days"
CV_HORIZON     = "7 days"
RUN_CROSS_VAL  = False   # True para rodar cross-validation (lento)

PROPHET_PARAMS = dict(
    seasonality_mode     = "multiplicative",
    yearly_seasonality   = True,
    weekly_seasonality   = True,
    daily_seasonality    = True,
    changepoint_prior_scale = 0.05,
    seasonality_prior_scale = 10,
    interval_width       = 0.80,   # IC 80%
)

os.makedirs(OUTPUT_DIR, exist_ok=True)


# ──────────────────────────────────────────────────────────────────────────────
# HELPERS
# ──────────────────────────────────────────────────────────────────────────────
def load_zone_series(zone: str) -> pd.DataFrame:
    path = os.path.join(INPUT_DIR, f"{zone.lower()}.csv")
    df = pd.read_csv(path, parse_dates=["ds"])
    df = df.dropna(subset=["y"]).sort_values("ds").reset_index(drop=True)
    log.info(f"[{zone}] {len(df):,} registros carregados de {path}")
    return df


def add_regressors(m: Prophet, df: pd.DataFrame) -> pd.DataFrame:
    """
    Adiciona regressores externos ao modelo e ao DataFrame:
      - is_weekend  (0/1)
      - hour_sin / hour_cos  (componentes cíclicas da hora)
    """
    df = df.copy()
    df["is_weekend"] = df["ds"].dt.dayofweek.isin([5, 6]).astype(float)
    df["hour_sin"]   = df["ds"].dt.hour.apply(lambda h: __import__("math").sin(2 * 3.14159 * h / 24))
    df["hour_cos"]   = df["ds"].dt.hour.apply(lambda h: __import__("math").cos(2 * 3.14159 * h / 24))

    m.add_regressor("is_weekend")
    m.add_regressor("hour_sin")
    m.add_regressor("hour_cos")
    return df


def build_future(m: Prophet, df: pd.DataFrame, zone: str) -> pd.DataFrame:
    future = m.make_future_dataframe(
        periods=FORECAST_DAYS * 24,
        freq="H",
        include_history=True,
    )
    # Replica regressores no período futuro
    future["is_weekend"] = future["ds"].dt.dayofweek.isin([5, 6]).astype(float)
    import math
    future["hour_sin"] = future["ds"].dt.hour.apply(lambda h: math.sin(2 * math.pi * h / 24))
    future["hour_cos"] = future["ds"].dt.hour.apply(lambda h: math.cos(2 * math.pi * h / 24))
    return future


def train_prophet(df: pd.DataFrame, zone: str) -> tuple:
    """Treina o modelo Prophet e retorna (model, forecast_df)."""
    m = Prophet(**PROPHET_PARAMS)
    df = add_regressors(m, df)

    log.info(f"[{zone}] Treinando Prophet...")
    m.fit(df)

    future   = build_future(m, df, zone)
    forecast = m.predict(future)
    log.info(f"[{zone}] Forecast gerado: {len(forecast)} pontos")
    return m, forecast


def evaluate_model(m: Prophet, df: pd.DataFrame, zone: str) -> dict:
    if not RUN_CROSS_VAL:
        return {}
    log.info(f"[{zone}] Cross-validation ({CV_INITIAL}/{CV_PERIOD}/{CV_HORIZON})...")
    cv_df = cross_validation(m, initial=CV_INITIAL, period=CV_PERIOD, horizon=CV_HORIZON, parallel="processes")
    perf  = performance_metrics(cv_df)
    metrics = {
        "mae":  round(perf["mae"].mean(), 4),
        "rmse": round(perf["rmse"].mean(), 4),
        "mape": round(perf["mape"].mean(), 4),
    }
    log.info(f"[{zone}] Métricas: {metrics}")
    return metrics


def save_forecast(forecast: pd.DataFrame, zone: str, metrics: dict):
    """Seleciona colunas relevantes e persiste como Parquet / Delta."""
    cols = ["ds", "yhat", "yhat_lower", "yhat_upper",
            "trend", "weekly", "daily", "yearly",
            "multiplicative_terms"]
    cols_avail = [c for c in cols if c in forecast.columns]

    out = forecast[cols_avail].copy()
    out["zone"]      = zone
    out["is_future"] = out["ds"] > pd.Timestamp.now()
    out["run_at"]    = pd.Timestamp.now()
    if metrics:
        out["cv_mae"]  = metrics.get("mae")
        out["cv_rmse"] = metrics.get("rmse")
        out["cv_mape"] = metrics.get("mape")

    # Salva como Parquet (use write_deltalake() se tiver Delta configurado)
    path = os.path.join(OUTPUT_DIR, f"{zone.lower()}_forecast.parquet")
    out.to_parquet(path, index=False)
    log.info(f"[{zone}] ✓ Forecast salvo → {path}")

    # JSON summary (para API FastAPI)
    summary = (
        out[out["is_future"]]
        .head(FORECAST_DAYS * 24)
        [["ds", "yhat", "yhat_lower", "yhat_upper"]]
        .assign(ds=lambda x: x["ds"].astype(str))
        .to_dict(orient="records")
    )
    json_path = os.path.join(OUTPUT_DIR, f"{zone.lower()}_forecast.json")
    with open(json_path, "w") as f:
        json.dump({"zone": zone, "generated_at": str(pd.Timestamp.now()), "forecast": summary}, f, indent=2)
    log.info(f"[{zone}] ✓ JSON summary → {json_path}")


# ──────────────────────────────────────────────────────────────────────────────
# MAIN
# ──────────────────────────────────────────────────────────────────────────────
def run_all():
    log.info("=== EnergyWatch — Prophet Forecasting ===")
    results = {}

    for zone in ZONES:
        log.info(f"\n{'─'*50}\n Zona: {zone}\n{'─'*50}")
        try:
            df           = load_zone_series(zone)
            model, fc    = train_prophet(df, zone)
            metrics      = evaluate_model(model, df, zone)
            save_forecast(fc, zone, metrics)
            results[zone] = {"status": "ok", "metrics": metrics}
        except Exception as exc:
            log.error(f"[{zone}] ERRO: {exc}")
            results[zone] = {"status": "error", "error": str(exc)}

    # Relatório final
    log.info("\n=== Relatório de Execução ===")
    for zone, res in results.items():
        status = "✓" if res["status"] == "ok" else "✗"
        log.info(f"  {status} {zone}: {res}")

    return results


if __name__ == "__main__":
    run_all()
