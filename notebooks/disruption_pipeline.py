# Databricks notebook source
# MAGIC %md
# MAGIC # Disruption Response Agent — Lakeflow DLT Pipeline
# MAGIC Medallion architecture: Bronze → Silver → Gold
# MAGIC
# MAGIC Source: `/Volumes/carneiro_tko_catalog/disruption_bronze/raw_files/`
# MAGIC Target: `carneiro_tko_catalog.disruption_pipeline`

# COMMAND ----------

import dlt
from pyspark.sql import functions as F
from pyspark.sql.types import *

VOLUME_PATH = "/Volumes/carneiro_tko_catalog/disruption_bronze/raw_files"

# ── BRONZE LAYER ─────────────────────────────────────────────────────────────

# COMMAND ----------

@dlt.table(
    name="bronze_telemetry",
    comment="Raw telemetry readings from factory sensors",
    table_properties={"quality": "bronze"}
)
def bronze_telemetry():
    return (
        spark.read.format("json").load(f"{VOLUME_PATH}/telemetry")
        .select(
            F.col("machine_id").cast("string"),
            F.col("timestamp").cast("timestamp"),
            F.col("vibration_mm_s").cast("double"),
            F.col("temperature_c").cast("double"),
            F.col("pressure_bar").cast("double"),
            F.col("rpm").cast("double"),
            F.col("energy_kwh").cast("double"),
            F.col("is_anomaly").cast("boolean"),
            F.current_timestamp().alias("_ingested_at")
        )
    )

# COMMAND ----------

@dlt.table(
    name="bronze_machines",
    comment="Raw machine/asset registry",
    table_properties={"quality": "bronze"}
)
def bronze_machines():
    return (
        spark.read.format("json").load(f"{VOLUME_PATH}/machines")
        .select(
            F.col("machine_id").cast("string"),
            F.col("machine_type").cast("string"),
            F.col("production_line").cast("string"),
            F.col("zone").cast("string"),
            F.col("criticality").cast("string"),
            F.col("install_date").cast("date"),
            F.col("expected_lifespan_years").cast("int"),
            F.current_timestamp().alias("_ingested_at")
        )
    )

# COMMAND ----------

@dlt.table(
    name="bronze_maintenance_logs",
    comment="Raw maintenance event logs",
    table_properties={"quality": "bronze"}
)
def bronze_maintenance_logs():
    return (
        spark.read.format("json").load(f"{VOLUME_PATH}/maintenance_logs")
        .select(
            F.col("machine_id").cast("string"),
            F.col("event_date").cast("date"),
            F.col("maintenance_type").cast("string"),
            F.col("failure_mode").cast("string"),
            F.col("parts_replaced").cast("string"),
            F.col("cost_usd").cast("double"),
            F.col("duration_hours").cast("double"),
            F.current_timestamp().alias("_ingested_at")
        )
    )

# COMMAND ----------

@dlt.table(
    name="bronze_external_signals",
    comment="Raw external environmental and supply chain signals",
    table_properties={"quality": "bronze"}
)
def bronze_external_signals():
    return (
        spark.read.format("json").load(f"{VOLUME_PATH}/external_signals")
        .select(
            F.col("timestamp").cast("timestamp"),
            F.col("signal_type").cast("string"),
            F.col("affected_zone").cast("string"),
            F.col("severity").cast("string"),
            F.col("ambient_temperature_c").cast("double"),
            F.current_timestamp().alias("_ingested_at")
        )
    )

# ── SILVER LAYER ─────────────────────────────────────────────────────────────

# COMMAND ----------

@dlt.table(
    name="silver_telemetry",
    comment="Telemetry with moving averages, stddev anomaly detection, and DQ expectations",
    table_properties={"quality": "silver"}
)
@dlt.expect_or_drop("valid_vibration", "vibration_mm_s IS NOT NULL AND vibration_mm_s >= 0")
@dlt.expect_or_drop("valid_temperature", "temperature_c IS NOT NULL")
@dlt.expect("valid_machine_id", "machine_id IS NOT NULL")
def silver_telemetry():
    from pyspark.sql.window import Window

    raw = dlt.read("bronze_telemetry")

    # Windows for moving averages
    w_30m = (Window.partitionBy("machine_id")
             .orderBy(F.col("timestamp").cast("long"))
             .rangeBetween(-1800, 0))  # 30 min in seconds
    w_1h = (Window.partitionBy("machine_id")
            .orderBy(F.col("timestamp").cast("long"))
            .rangeBetween(-3600, 0))  # 1 hour in seconds

    return (
        raw
        # 30-min moving averages
        .withColumn("vibration_ma_30m", F.round(F.avg("vibration_mm_s").over(w_30m), 3))
        .withColumn("temperature_ma_30m", F.round(F.avg("temperature_c").over(w_30m), 2))
        .withColumn("pressure_ma_30m", F.round(F.avg("pressure_bar").over(w_30m), 3))
        # 1-hr moving averages
        .withColumn("vibration_ma_1h", F.round(F.avg("vibration_mm_s").over(w_1h), 3))
        .withColumn("temperature_ma_1h", F.round(F.avg("temperature_c").over(w_1h), 2))
        .withColumn("pressure_ma_1h", F.round(F.avg("pressure_bar").over(w_1h), 3))
        # Stddev-based anomaly detection (1h window)
        .withColumn("_vib_std", F.stddev("vibration_mm_s").over(w_1h))
        .withColumn("_temp_std", F.stddev("temperature_c").over(w_1h))
        .withColumn("is_anomaly_smoothed",
            (F.abs(F.col("vibration_mm_s") - F.col("vibration_ma_1h")) > 2 * F.col("_vib_std")) |
            (F.abs(F.col("temperature_c") - F.col("temperature_ma_1h")) > 2 * F.col("_temp_std"))
        )
        .drop("_vib_std", "_temp_std")
    )

# COMMAND ----------

@dlt.table(
    name="silver_machines",
    comment="Machines enriched with age and remaining lifespan",
    table_properties={"quality": "silver"}
)
def silver_machines():
    return (
        dlt.read("bronze_machines")
        .withColumn("age_years",
            F.round(F.datediff(F.current_date(), F.col("install_date")) / 365.25, 1))
        .withColumn("remaining_lifespan_years",
            F.greatest(
                F.lit(0),
                F.col("expected_lifespan_years") - F.round(F.datediff(F.current_date(), F.col("install_date")) / 365.25, 1)
            ))
    )

# COMMAND ----------

@dlt.table(
    name="silver_maintenance",
    comment="Maintenance logs joined with machine metadata",
    table_properties={"quality": "silver"}
)
def silver_maintenance():
    logs = dlt.read("bronze_maintenance_logs")
    machines = dlt.read("bronze_machines").select(
        "machine_id", "machine_type", "production_line", "zone", "criticality"
    )
    return (
        logs.join(machines, on="machine_id", how="left")
    )

# ── GOLD LAYER ───────────────────────────────────────────────────────────────

# COMMAND ----------

@dlt.table(
    name="gold_machine_health_summary",
    comment="Daily health scores per machine (0-100 scale)",
    table_properties={"quality": "gold"}
)
def gold_machine_health_summary():
    telemetry = dlt.read("silver_telemetry")
    machines = dlt.read("silver_machines").select(
        "machine_id", "machine_type", "production_line", "zone",
        "criticality", "age_years", "remaining_lifespan_years"
    )

    daily_stats = (
        telemetry
        .withColumn("date", F.to_date("timestamp"))
        .groupBy("machine_id", "date")
        .agg(
            F.count("*").alias("reading_count"),
            F.sum(F.col("is_anomaly").cast("int")).alias("anomaly_count"),
            F.sum(F.col("is_anomaly_smoothed").cast("int")).alias("smoothed_anomaly_count"),
            F.max("vibration_mm_s").alias("peak_vibration"),
            F.max("temperature_c").alias("peak_temperature"),
            F.max("pressure_bar").alias("peak_pressure"),
            F.avg("vibration_mm_s").alias("avg_vibration"),
            F.avg("temperature_c").alias("avg_temperature"),
            F.avg("energy_kwh").alias("avg_energy"),
        )
    )

    return (
        daily_stats
        .join(machines, on="machine_id", how="left")
        .withColumn("anomaly_rate", F.col("anomaly_count") / F.col("reading_count"))
        # Health score: 100 - penalties for anomaly rate and peak violations
        .withColumn("health_score",
            F.greatest(F.lit(0), F.least(F.lit(100),
                F.lit(100)
                - (F.col("anomaly_rate") * 200)  # Up to -20 for high anomaly rate
                - F.when(F.col("peak_vibration") > 8, F.lit(15)).otherwise(F.lit(0))
                - F.when(F.col("peak_vibration") > 5, F.lit(5)).otherwise(F.lit(0))
                - F.when(F.col("peak_temperature") > 100, F.lit(15)).otherwise(F.lit(0))
                - F.when(F.col("peak_temperature") > 90, F.lit(5)).otherwise(F.lit(0))
                - F.when(F.col("peak_pressure") > 7, F.lit(10)).otherwise(F.lit(0))
                - F.when(F.col("peak_pressure") > 6, F.lit(5)).otherwise(F.lit(0))
            ))
        )
        .withColumn("health_category",
            F.when(F.col("health_score") < 50, "Critical")
            .when(F.col("health_score") < 75, "At Risk")
            .when(F.col("health_score") < 90, "Fair")
            .otherwise("Good")
        )
    )

# COMMAND ----------

@dlt.table(
    name="gold_mtbf_by_machine_type",
    comment="Mean Time Between Failures and avg repair metrics by machine type",
    table_properties={"quality": "gold"}
)
def gold_mtbf_by_machine_type():
    from pyspark.sql.window import Window

    maint = dlt.read("silver_maintenance")

    # Only corrective/emergency = failures
    failures = (
        maint
        .filter(F.col("maintenance_type").isin("Corrective", "Emergency"))
        .withColumn("prev_event_date",
            F.lag("event_date").over(
                Window.partitionBy("machine_id").orderBy("event_date")
            ))
        .withColumn("days_between_failures",
            F.datediff("event_date", "prev_event_date"))
        .filter(F.col("prev_event_date").isNotNull())
    )

    return (
        failures
        .groupBy("machine_type")
        .agg(
            F.round(F.avg("days_between_failures"), 1).alias("mtbf_days"),
            F.count("*").alias("failure_count"),
            F.round(F.avg("cost_usd"), 2).alias("avg_repair_cost_usd"),
            F.round(F.avg("duration_hours"), 1).alias("avg_repair_hours"),
        )
    )

# COMMAND ----------

@dlt.table(
    name="gold_production_line_risk",
    comment="Production line risk level based on machine health scores",
    table_properties={"quality": "gold"}
)
def gold_production_line_risk():
    health = dlt.read("gold_machine_health_summary")

    return (
        health
        .groupBy("production_line", "date")
        .agg(
            F.round(F.avg("health_score"), 1).alias("avg_health_score"),
            F.min("health_score").alias("min_health_score"),
            F.count(F.when(F.col("health_category") == "Critical", True)).alias("critical_machines"),
            F.count(F.when(F.col("health_category") == "At Risk", True)).alias("at_risk_machines"),
            F.count("*").alias("total_machines"),
        )
        .withColumn("risk_level",
            F.when(
                (F.col("critical_machines") > 0) | (F.col("avg_health_score") < 60),
                "HIGH"
            ).when(
                (F.col("at_risk_machines") > 2) | (F.col("avg_health_score") < 75),
                "MEDIUM"
            ).otherwise("LOW")
        )
    )
