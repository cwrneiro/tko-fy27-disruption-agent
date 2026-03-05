"""Seed provisioned Lakebase tables from UC gold layer data."""

import subprocess
import json
import numpy as np
import psycopg2
from psycopg2.extras import execute_values
from databricks.connect import DatabricksSession

PROFILE = "tko"
CATALOG = "carneiro_tko_catalog"
INSTANCE = "disruption-lakebase"

print("Connecting to Databricks (serverless)...")
spark = DatabricksSession.builder.profile(PROFILE).serverless().getOrCreate()

# Get provisioned Lakebase connection
def get_conn():
    inst = subprocess.run([
        'databricks', 'database', 'get-database-instance', INSTANCE,
        '-p', PROFILE, '-o', 'json'
    ], capture_output=True, text=True)
    host = json.loads(inst.stdout)['read_write_dns']

    cred = subprocess.run([
        'databricks', 'database', 'generate-database-credential',
        '--json', json.dumps({"request_id": "seed", "instance_names": [INSTANCE]}),
        '-p', PROFILE, '-o', 'json'
    ], capture_output=True, text=True)
    token = json.loads(cred.stdout)['token']

    email = subprocess.run([
        'databricks', 'current-user', 'me', '-p', PROFILE, '-o', 'json'
    ], capture_output=True, text=True)
    user = json.loads(email.stdout)['userName']

    return psycopg2.connect(
        host=host, port=5432, database="disruption_ops",
        user=user, password=token, sslmode='require'
    )

print("Connecting to provisioned Lakebase...")
conn = get_conn()
conn.autocommit = True
cur = conn.cursor()

# 1. Seed asset_state
print("\n[1/4] Seeding asset_state...")
machines_df = spark.table(f"{CATALOG}.disruption_bronze.machines").toPandas()

latest_tel = spark.sql(f"""
    SELECT machine_id,
           FIRST_VALUE(vibration_mm_s) OVER (PARTITION BY machine_id ORDER BY timestamp DESC) as last_vibration,
           FIRST_VALUE(temperature_c) OVER (PARTITION BY machine_id ORDER BY timestamp DESC) as last_temperature,
           FIRST_VALUE(pressure_bar) OVER (PARTITION BY machine_id ORDER BY timestamp DESC) as last_pressure,
           FIRST_VALUE(rpm) OVER (PARTITION BY machine_id ORDER BY timestamp DESC) as last_rpm,
           FIRST_VALUE(timestamp) OVER (PARTITION BY machine_id ORDER BY timestamp DESC) as last_reading_at
    FROM {CATALOG}.disruption_bronze.telemetry
""").dropDuplicates(["machine_id"]).toPandas()

health_df = spark.sql(f"""
    SELECT machine_id, health_score
    FROM {CATALOG}.disruption_pipeline.gold_machine_health_summary
    WHERE date = (SELECT MAX(date) FROM {CATALOG}.disruption_pipeline.gold_machine_health_summary)
""").toPandas()

import pandas as pd
merged = machines_df.merge(latest_tel, on="machine_id", how="left")
merged = merged.merge(health_df, on="machine_id", how="left")

rows = []
for _, r in merged.iterrows():
    rows.append((
        r["machine_id"], r["machine_type"], r["production_line"], r["zone"],
        r["criticality"], "Operational",
        r.get("last_vibration"), r.get("last_temperature"),
        r.get("last_pressure"), r.get("last_rpm"),
        r.get("last_reading_at"), r.get("health_score")
    ))

cur.execute("DELETE FROM asset_state")
execute_values(cur, """
    INSERT INTO asset_state (machine_id, machine_type, production_line, zone,
        criticality, status, last_vibration, last_temperature,
        last_pressure, last_rpm, last_reading_at, health_score)
    VALUES %s
""", rows)
print(f"  Inserted {len(rows)} rows")

# 2. Seed health_scores
print("\n[2/4] Seeding health_scores...")
health_full = spark.sql(f"""
    SELECT machine_id, health_score, health_category,
           CASE
               WHEN peak_vibration > 5 AND peak_temperature > 90 THEN ARRAY('high_vibration', 'high_temperature')
               WHEN peak_vibration > 5 THEN ARRAY('high_vibration')
               WHEN peak_temperature > 90 THEN ARRAY('high_temperature')
               WHEN peak_pressure > 6 THEN ARRAY('high_pressure')
               ELSE ARRAY('nominal')
           END as risk_factors
    FROM {CATALOG}.disruption_pipeline.gold_machine_health_summary
    WHERE date = (SELECT MAX(date) FROM {CATALOG}.disruption_pipeline.gold_machine_health_summary)
""").toPandas()

cur.execute("DELETE FROM health_scores")
hs_rows = []
for _, r in health_full.iterrows():
    rf = r["risk_factors"]
    rf_list = list(rf) if hasattr(rf, '__iter__') and not isinstance(rf, str) else [str(rf)]
    hs_rows.append((r["machine_id"], float(r["health_score"]), r["health_category"], rf_list))
execute_values(cur, """
    INSERT INTO health_scores (machine_id, score, health_category, risk_factors) VALUES %s
""", hs_rows)
print(f"  Inserted {len(hs_rows)} rows")

# 3. Failure predictions
print("\n[3/4] Generating failure_predictions...")
rng = np.random.default_rng(42)
low_health = health_full[health_full["health_score"] < 75]
failure_modes = ["Bearing Wear", "Overheating", "Vibration Excess", "Pressure Loss", "Electrical Fault"]
actions = [
    "Replace bearing assembly immediately",
    "Inspect cooling system and replace coolant",
    "Realign spindle and check mounting bolts",
    "Check pressure relief valve and seals",
    "Inspect wiring harness and replace fuse"
]
cur.execute("DELETE FROM failure_predictions")
pred_rows = []
for _, r in low_health.iterrows():
    idx = rng.integers(0, len(failure_modes))
    pred_rows.append((
        r["machine_id"],
        round(float(rng.uniform(24, 720)), 1),
        round(float(rng.uniform(0.55, 0.95)), 2),
        failure_modes[idx], actions[idx],
        round(float(rng.uniform(500, 15000)), 2)
    ))
if pred_rows:
    execute_values(cur, """
        INSERT INTO failure_predictions (machine_id, predicted_ttf_hours, confidence,
            failure_mode, recommended_action, estimated_cost_usd) VALUES %s
    """, pred_rows)
print(f"  Inserted {len(pred_rows)} rows")

# 4. Alerts
print("\n[4/4] Generating alerts...")
cur.execute("DELETE FROM alerts")
alert_rows = []
for _, r in low_health.iterrows():
    severity = "CRITICAL" if r["health_score"] < 50 else "HIGH"
    zone = merged[merged["machine_id"] == r["machine_id"]]["zone"].values
    zone_val = zone[0] if len(zone) > 0 else "Zone A"
    alert_rows.append((
        r["machine_id"], severity, "health_monitor",
        f"Machine {r['machine_id']} health score {r['health_score']:.0f} - {r['health_category']}",
        zone_val, False
    ))
if alert_rows:
    execute_values(cur, """
        INSERT INTO alerts (machine_id, severity, source, message, zone, acknowledged) VALUES %s
    """, alert_rows)
print(f"  Inserted {len(alert_rows)} rows")

conn.close()
spark.stop()
print("\nProvisioned Lakebase seeding complete!")
