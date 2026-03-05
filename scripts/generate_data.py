"""Disruption Response Agent — Mock Data Generator
Tier 1 + UC Write: Polars + NumPy → Databricks Connect (serverless)

Tables: production_lines (5), machines (50), telemetry (250K),
        maintenance_logs (2500), external_signals (5000), parts_catalog (200)
Target: carneiro_tko_catalog.disruption_bronze
Also writes JSON to /Volumes/carneiro_tko_catalog/disruption_bronze/raw_files/
"""

import numpy as np
import polars as pl
from databricks.connect import DatabricksSession

rng = np.random.default_rng(42)

CATALOG = "carneiro_tko_catalog"
SCHEMA = "disruption_bronze"
VOLUME_PATH = f"/Volumes/{CATALOG}/{SCHEMA}/raw_files"

# ── Connect ──────────────────────────────────────────────────────────────────
print("Connecting to Databricks (serverless)...")
spark = DatabricksSession.builder.profile("tko").serverless().getOrCreate()
spark.sql(f"CREATE SCHEMA IF NOT EXISTS {CATALOG}.{SCHEMA}")

def write_table(df: pl.DataFrame, name: str):
    """Write Polars DF to UC Delta table and JSON in Volume."""
    pdf = df.to_pandas()
    sdf = spark.createDataFrame(pdf)
    fqn = f"{CATALOG}.{SCHEMA}.{name}"
    sdf.write.format("delta").mode("overwrite").option("overwriteSchema", "true").saveAsTable(fqn)
    count = spark.table(fqn).count()
    print(f"  {fqn}: {count:,} rows")
    # JSON copy to Volume for DLT ingestion
    sdf.write.format("json").mode("overwrite").save(f"{VOLUME_PATH}/{name}")
    print(f"  JSON → {VOLUME_PATH}/{name}")

# ── 1. production_lines (5 rows) ────────────────────────────────────────────
print("\n[1/6] production_lines")
production_lines = pl.DataFrame({
    "line_id": ["PL-001", "PL-002", "PL-003", "PL-004", "PL-005"],
    "line_name": [
        "Assembly Line Alpha", "Precision CNC Bay",
        "Welding & Fabrication", "Packaging & QC", "Electronics Assembly"
    ],
    "product_type": [
        "Automotive Parts", "Aerospace Components",
        "Steel Structures", "Consumer Goods", "Circuit Boards"
    ],
    "revenue_per_hour_usd": [18500.0, 24800.0, 12200.0, 8900.0, 21500.0],
    "daily_output_target": [450, 180, 320, 800, 250],
})
write_table(production_lines, "production_lines")

# ── 2. machines (50 rows) ───────────────────────────────────────────────────
print("\n[2/6] machines")
N_MACHINES = 50
MACHINE_TYPES = [
    "CNC Machine", "Assembly Robot", "Conveyor Belt", "Press",
    "Welder", "Packaging Unit", "Quality Scanner", "HVAC System",
]
_mt_w = np.array([20, 15, 15, 10, 10, 10, 10, 10], dtype=np.float64)

LINE_IDS = ["PL-001", "PL-002", "PL-003", "PL-004", "PL-005"]
ZONES = ["Zone A", "Zone B", "Zone C", "Zone D", "Zone E"]
_crit_w = np.array([15, 30, 40, 15], dtype=np.float64)

install_start = np.datetime64("2018-01-01")
install_span = (np.datetime64("2024-06-30") - install_start).astype(int)

# Assign 10 machines per production line
line_assignments = np.array([LINE_IDS[i // 10] for i in range(N_MACHINES)])
zone_assignments = np.array([ZONES[i // 10] for i in range(N_MACHINES)])

machines = pl.DataFrame({
    "machine_id": [f"MCH-{i+1:03d}" for i in range(N_MACHINES)],
    "machine_type": rng.choice(MACHINE_TYPES, size=N_MACHINES, p=_mt_w / _mt_w.sum()),
    "production_line": line_assignments,
    "zone": zone_assignments,
    "criticality": rng.choice(
        ["Critical", "High", "Medium", "Low"],
        size=N_MACHINES, p=_crit_w / _crit_w.sum()
    ),
    "install_date": install_start + rng.integers(0, install_span + 1, size=N_MACHINES).astype("timedelta64[D]"),
    "expected_lifespan_years": np.clip(rng.normal(12, 4, size=N_MACHINES).astype(int), 5, 25),
})
write_table(machines, "machines")

# ── 3. telemetry (250K rows) ────────────────────────────────────────────────
print("\n[3/6] telemetry")
N_TELEMETRY = 250_000
MACHINE_IDS = [f"MCH-{i+1:03d}" for i in range(N_MACHINES)]

# 10% of machines are "faulty" (first 5)
FAULTY_MACHINES = set(MACHINE_IDS[:5])

tel_start = np.datetime64("2024-01-01", "ms")
tel_span = int((np.datetime64("2025-12-31T23:59:59", "ms") - tel_start) / np.timedelta64(1, "ms"))

machine_ids_tel = rng.choice(MACHINE_IDS, size=N_TELEMETRY)
timestamps = tel_start + rng.integers(0, tel_span + 1, size=N_TELEMETRY).astype("timedelta64[ms]")

# Fault injection: faulty machines spike 15% of the time
is_faulty = np.array([m in FAULTY_MACHINES for m in machine_ids_tel])
is_spike = is_faulty & (rng.random(N_TELEMETRY) < 0.15)

# Vibration: normal ~2.5 mm/s, faulty spikes to 6-12
vibration = np.round(rng.normal(2.5, 0.8, size=N_TELEMETRY), 2)
vibration = np.where(is_spike, rng.uniform(6, 12, size=N_TELEMETRY), vibration)
vibration = np.maximum(vibration, 0.1)

# Temperature: normal ~65°C, faulty spikes to 90-120
temperature = np.round(rng.normal(65, 8, size=N_TELEMETRY), 1)
temperature = np.where(is_spike, rng.uniform(90, 120, size=N_TELEMETRY), temperature)

# Pressure: normal ~4.5 bar
pressure = np.round(rng.normal(4.5, 0.5, size=N_TELEMETRY), 2)
pressure = np.where(is_spike, rng.uniform(6.5, 9, size=N_TELEMETRY), pressure)
pressure = np.maximum(pressure, 0.5)

# RPM: normal ~1500
rpm_vals = np.round(rng.normal(1500, 200, size=N_TELEMETRY), 0)
rpm_vals = np.maximum(rpm_vals, 100)

# Energy: uniform 5-50, with 0.5% nulls
energy = np.round(rng.uniform(5, 50, size=N_TELEMETRY), 2)
energy_nulls = rng.random(N_TELEMETRY) < 0.005

# Anomaly flag
is_anomaly = (vibration > 5) | (temperature > 90) | (pressure > 6)

telemetry = pl.DataFrame({
    "machine_id": machine_ids_tel,
    "timestamp": timestamps,
    "vibration_mm_s": vibration,
    "temperature_c": temperature,
    "pressure_bar": pressure,
    "rpm": rpm_vals,
    "energy_kwh": energy,
    "is_anomaly": is_anomaly,
})

# Apply energy nulls
telemetry = telemetry.with_columns(
    pl.when(pl.Series(energy_nulls)).then(None)
    .otherwise(pl.col("energy_kwh"))
    .alias("energy_kwh")
)
write_table(telemetry, "telemetry")

# ── 4. maintenance_logs (2,500 rows) ────────────────────────────────────────
print("\n[4/6] maintenance_logs")
N_MAINT = 2_500
FAILURE_MODES = [
    "Bearing Wear", "Overheating", "Vibration Excess", "Pressure Loss",
    "Electrical Fault", "Calibration Drift", "Seal Leak", "Belt Wear",
]
_fm_w = np.array([20, 15, 15, 12, 12, 10, 8, 8], dtype=np.float64)
PARTS = ["Bearing", "Seal", "Belt", "Filter", "Motor", "Sensor", "Pump", "None"]
_pt_w = np.array([20, 15, 15, 15, 10, 10, 10, 5], dtype=np.float64)
_mtype_w = np.array([50, 30, 15, 5], dtype=np.float64)

maint_start = np.datetime64("2024-01-01")
maint_span = (np.datetime64("2025-12-31") - maint_start).astype(int)

maintenance_logs = pl.DataFrame({
    "machine_id": rng.choice(MACHINE_IDS, size=N_MAINT),
    "event_date": maint_start + rng.integers(0, maint_span + 1, size=N_MAINT).astype("timedelta64[D]"),
    "maintenance_type": rng.choice(
        ["Preventive", "Corrective", "Predictive", "Emergency"],
        size=N_MAINT, p=_mtype_w / _mtype_w.sum()
    ),
    "failure_mode": rng.choice(FAILURE_MODES, size=N_MAINT, p=_fm_w / _fm_w.sum()),
    "parts_replaced": rng.choice(PARTS, size=N_MAINT, p=_pt_w / _pt_w.sum()),
    "cost_usd": np.clip(np.round(rng.exponential(5000, size=N_MAINT), 2), 200, 50000),
    "duration_hours": np.clip(np.round(rng.exponential(4, size=N_MAINT), 1), 0.5, 72),
})
write_table(maintenance_logs, "maintenance_logs")

# ── 5. external_signals (5,000 rows) ────────────────────────────────────────
print("\n[5/6] external_signals")
N_SIGNALS = 5_000
_sig_w = np.array([30, 25, 20, 15, 10], dtype=np.float64)
_sev_w = np.array([50, 30, 15, 5], dtype=np.float64)

sig_start = np.datetime64("2024-01-01", "ms")
sig_span = int((np.datetime64("2025-12-31T23:59:59", "ms") - sig_start) / np.timedelta64(1, "ms"))

external_signals = pl.DataFrame({
    "timestamp": sig_start + rng.integers(0, sig_span + 1, size=N_SIGNALS).astype("timedelta64[ms]"),
    "signal_type": rng.choice(
        ["Power Fluctuation", "Supply Chain Delay", "Weather Alert",
         "Humidity Spike", "Regulatory Notice"],
        size=N_SIGNALS, p=_sig_w / _sig_w.sum()
    ),
    "affected_zone": rng.choice(ZONES, size=N_SIGNALS),
    "severity": rng.choice(
        ["LOW", "MEDIUM", "HIGH", "CRITICAL"],
        size=N_SIGNALS, p=_sev_w / _sev_w.sum()
    ),
    "ambient_temperature_c": np.round(rng.normal(22, 8, size=N_SIGNALS), 1),
})
write_table(external_signals, "external_signals")

# ── 6. parts_catalog (200 rows) ─────────────────────────────────────────────
print("\n[6/6] parts_catalog")
N_PARTS = 200
PART_BASES = [
    "Bearing", "Seal", "Belt", "Filter", "Motor", "Sensor", "Pump",
    "Valve", "Gear", "Actuator", "Coupling", "Bushing", "Gasket",
    "Spring", "Relay", "Capacitor", "Resistor", "Transformer", "Fan", "Impeller",
]
PART_SUFFIXES = [
    "Assembly", "Kit", "Module", "Unit", "Pack", "Set",
    "Standard", "Heavy-Duty", "Precision", "Industrial",
]

# Generate unique part names
part_names = []
for i in range(N_PARTS):
    base = PART_BASES[i % len(PART_BASES)]
    suffix = PART_SUFFIXES[i % len(PART_SUFFIXES)]
    size_label = ["Small", "Medium", "Large", "XL"][i % 4] if i >= 40 else ""
    name = f"{base} {suffix}" if not size_label else f"{size_label} {base} {suffix}"
    part_names.append(name)

# Compatible machine types: 1-3 types per part
compatible_types = []
for i in range(N_PARTS):
    n_types = rng.integers(1, 4)
    types = rng.choice(MACHINE_TYPES, size=n_types, replace=False).tolist()
    compatible_types.append(",".join(types))

parts_catalog = pl.DataFrame({
    "part_id": [f"PRT-{i+1:03d}" for i in range(N_PARTS)],
    "part_name": part_names,
    "compatible_machine_types": compatible_types,
    "unit_cost_usd": np.clip(np.round(np.exp(rng.normal(np.log(250), 1.2, size=N_PARTS)), 2), 5, 5000),
    "lead_time_days": np.clip(np.floor(rng.exponential(7, size=N_PARTS)).astype(int), 1, 90),
    "is_critical": rng.random(N_PARTS) < 0.25,
})
write_table(parts_catalog, "parts_catalog")

# ── UC Tags ──────────────────────────────────────────────────────────────────
print("\nApplying UC tags...")
for stmt in [
    f"ALTER TABLE {CATALOG}.{SCHEMA}.telemetry SET TAGS ('critical_path'='true', 'sensor_source'='simulated')",
    f"ALTER TABLE {CATALOG}.{SCHEMA}.maintenance_logs SET TAGS ('manual_entry'='true')",
    f"ALTER TABLE {CATALOG}.{SCHEMA}.external_signals SET TAGS ('sensor_source'='simulated')",
]:
    spark.sql(stmt)
    print(f"  Tagged: {stmt.split('TABLE ')[1].split(' SET')[0]}")

print("\nPhase 1 complete!")
spark.stop()
