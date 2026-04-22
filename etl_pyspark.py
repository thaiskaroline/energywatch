"""
EnergyWatch — PySpark ETL Pipeline (Databricks)
=================================================
Origem : UCI Individual Household Electric Power Consumption Dataset (Kaggle)
Destino: Delta Lake (ADLS Gen2)

Execução no Databricks:
  1. Upload do dataset para DBFS ou monte o ADLS
  2. Ajuste as constantes STORAGE_* para seu ambiente
  3. Execute cada célula/bloco sequencialmente
"""

from pyspark.sql import SparkSession
from pyspark.sql import functions as F
from pyspark.sql.types import (
    StructType, StructField, StringType, DoubleType, TimestampType
)
from pyspark.sql.window import Window
import datetime

# ──────────────────────────────────────────────────────────────────────────────
# CONFIG
# ──────────────────────────────────────────────────────────────────────────────
RAW_PATH        = "dbfs:/FileStore/energy/household_power_consumption.txt"
DELTA_BASE      = "abfss://energywatch@<your_storage>.dfs.core.windows.net"
SILVER_PATH     = f"{DELTA_BASE}/silver/consumption"
GOLD_PATH       = f"{DELTA_BASE}/gold/consumption_agg"
FORECAST_PATH   = f"{DELTA_BASE}/gold/forecast"
ANOMALY_PATH    = f"{DELTA_BASE}/gold/anomalies"

ZONES = ["Norte", "Sul", "Leste", "Oeste", "Centro"]
ZONE_WEIGHTS = [0.22, 0.18, 0.25, 0.15, 0.20]   # share of total load per zone

# ──────────────────────────────────────────────────────────────────────────────
# SPARK SESSION  (no Databricks esta sessão já existe — use spark diretamente)
# ──────────────────────────────────────────────────────────────────────────────
spark = (
    SparkSession.builder
    .appName("EnergyWatch-ETL")
    .config("spark.sql.extensions", "io.delta.sql.DeltaSparkSessionExtension")
    .config("spark.sql.catalog.spark_catalog", "org.apache.spark.sql.delta.catalog.DeltaCatalog")
    .getOrCreate()
)
spark.sparkContext.setLogLevel("WARN")


# ──────────────────────────────────────────────────────────────────────────────
# BRONZE → SILVER: Ingestão + limpeza
# ──────────────────────────────────────────────────────────────────────────────
def ingest_bronze() -> "DataFrame":
    """Lê CSV semicolon-delimited do UCI, retorna DataFrame limpo."""

    raw_schema = StructType([
        StructField("Date", StringType()),
        StructField("Time", StringType()),
        StructField("Global_active_power",   StringType()),
        StructField("Global_reactive_power", StringType()),
        StructField("Voltage",               StringType()),
        StructField("Global_intensity",      StringType()),
        StructField("Sub_metering_1",        StringType()),
        StructField("Sub_metering_2",        StringType()),
        StructField("Sub_metering_3",        StringType()),
    ])

    df = (
        spark.read
        .option("sep", ";")
        .option("header", True)
        .option("nullValue", "?")
        .schema(raw_schema)
        .csv(RAW_PATH)
    )

    # Cast + timestamp
    df = (
        df
        .withColumn(
            "ts",
            F.to_timestamp(F.concat_ws(" ", F.col("Date"), F.col("Time")), "d/M/yyyy HH:mm:ss")
        )
        .withColumn("active_power_kw",   F.col("Global_active_power").cast(DoubleType()))
        .withColumn("reactive_power_kw", F.col("Global_reactive_power").cast(DoubleType()))
        .withColumn("voltage",           F.col("Voltage").cast(DoubleType()))
        .withColumn("intensity_a",       F.col("Global_intensity").cast(DoubleType()))
        .withColumn("sub1_wh",           F.col("Sub_metering_1").cast(DoubleType()))
        .withColumn("sub2_wh",           F.col("Sub_metering_2").cast(DoubleType()))
        .withColumn("sub3_wh",           F.col("Sub_metering_3").cast(DoubleType()))
        .filter(F.col("ts").isNotNull() & F.col("active_power_kw").isNotNull())
        .select("ts", "active_power_kw", "reactive_power_kw", "voltage",
                "intensity_a", "sub1_wh", "sub2_wh", "sub3_wh")
    )
    return df


def enrich_silver(df) -> "DataFrame":
    """
    Adiciona dimensões temporais, simula zonas via weights fixos,
    calcula power_factor e escreve na camada Silver (Delta).
    """
    df = (
        df
        .withColumn("year",        F.year("ts"))
        .withColumn("month",       F.month("ts"))
        .withColumn("day_of_week", F.dayofweek("ts"))
        .withColumn("hour",        F.hour("ts"))
        .withColumn("minute",      F.minute("ts"))
        .withColumn("is_weekend",  F.col("day_of_week").isin(1, 7).cast("int"))
        .withColumn("power_factor",
            F.round(
                F.col("active_power_kw") /
                (F.sqrt(F.col("active_power_kw")**2 + F.col("reactive_power_kw")**2) + 1e-9),
                4
            )
        )
    )

    # Simula distribuição por zona usando pesos determinísticos
    for zone, weight in zip(ZONES, ZONE_WEIGHTS):
        col_name = f"load_{zone.lower()}_kw"
        df = df.withColumn(col_name, F.round(F.col("active_power_kw") * weight, 4))

    df.write.format("delta").mode("overwrite").partitionBy("year", "month").save(SILVER_PATH)
    print(f"✓ Silver escrito em {SILVER_PATH}")
    return df


# ──────────────────────────────────────────────────────────────────────────────
# SILVER → GOLD: Agregação por hora e zona
# ──────────────────────────────────────────────────────────────────────────────
def aggregate_gold():
    """Agrega consumo por hora/zona, calcula rolling stats, grava Gold."""

    silver = spark.read.format("delta").load(SILVER_PATH)

    # Bucket horário
    silver = silver.withColumn(
        "ts_hour",
        F.date_trunc("hour", F.col("ts"))
    )

    # Agregação base
    base_agg = (
        silver.groupBy("ts_hour", "year", "month", "hour", "is_weekend")
        .agg(
            F.sum("active_power_kw").alias("total_kw"),
            F.avg("active_power_kw").alias("avg_kw"),
            F.max("active_power_kw").alias("peak_kw"),
            F.avg("voltage").alias("avg_voltage"),
            F.avg("power_factor").alias("avg_pf"),
            *[
                F.sum(f"load_{z.lower()}_kw").alias(f"load_{z.lower()}_kw")
                for z in ZONES
            ],
        )
    )

    # Rolling 24h mean + std para detecção de anomalias
    w24 = (
        Window.orderBy(F.col("ts_hour").cast("long"))
        .rowsBetween(-23, 0)
    )

    base_agg = (
        base_agg
        .withColumn("rolling_mean_24h", F.avg("total_kw").over(w24))
        .withColumn("rolling_std_24h",  F.stddev("total_kw").over(w24))
        .withColumn("z_score",
            F.round(
                (F.col("total_kw") - F.col("rolling_mean_24h")) /
                (F.col("rolling_std_24h") + 1e-9),
                3
            )
        )
        .withColumn("is_anomaly", (F.abs(F.col("z_score")) > 3).cast("int"))
    )

    base_agg.write.format("delta").mode("overwrite").save(GOLD_PATH)
    print(f"✓ Gold escrito em {GOLD_PATH}  |  linhas: {base_agg.count():,}")
    return base_agg


# ──────────────────────────────────────────────────────────────────────────────
# ANOMALY TABLE
# ──────────────────────────────────────────────────────────────────────────────
def extract_anomalies():
    """Filtra registros anômalos e persiste tabela dedicada p/ alertas."""

    gold = spark.read.format("delta").load(GOLD_PATH)
    anomalies = (
        gold.filter(F.col("is_anomaly") == 1)
        .select(
            "ts_hour", "total_kw", "peak_kw", "z_score",
            "rolling_mean_24h", "rolling_std_24h",
            *[f"load_{z.lower()}_kw" for z in ZONES],
        )
        .orderBy("ts_hour")
    )
    anomalies.write.format("delta").mode("overwrite").save(ANOMALY_PATH)
    print(f"✓ Anomalias: {anomalies.count():,} registros → {ANOMALY_PATH}")
    return anomalies


# ──────────────────────────────────────────────────────────────────────────────
# EXPORT CSV para Prophet (pandas UDF approach)
# ──────────────────────────────────────────────────────────────────────────────
def export_for_prophet():
    """
    Exporta séries temporais por zona no formato esperado pelo Prophet:
    colunas 'ds' (datetime) e 'y' (valor).
    """
    gold = spark.read.format("delta").load(GOLD_PATH)

    for zone in ZONES:
        col = f"load_{zone.lower()}_kw"
        (
            gold.select(F.col("ts_hour").alias("ds"), F.col(col).alias("y"))
            .orderBy("ds")
            .write
            .mode("overwrite")
            .option("header", True)
            .csv(f"dbfs:/FileStore/energy/prophet_input/{zone.lower()}")
        )
        print(f"  → {zone} exportado")

    print("✓ Export Prophet concluído")


# ──────────────────────────────────────────────────────────────────────────────
# MAIN
# ──────────────────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    print("=== EnergyWatch ETL Pipeline ===")
    print(f"Início: {datetime.datetime.now():%Y-%m-%d %H:%M:%S}")

    df_raw    = ingest_bronze()
    df_silver = enrich_silver(df_raw)
    df_gold   = aggregate_gold()
    _         = extract_anomalies()
    export_for_prophet()

    print(f"\nFim: {datetime.datetime.now():%Y-%m-%d %H:%M:%S}")
    print("Pipeline concluído com sucesso ✓")
