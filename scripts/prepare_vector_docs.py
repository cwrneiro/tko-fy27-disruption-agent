"""Generate technical knowledge base documents and create Vector Search index.

Creates ~200 documents: maintenance procedures, part specs, troubleshooting guides.
Writes to UC table, then creates a Delta Sync vector search index.
"""

import numpy as np
import polars as pl
from databricks.connect import DatabricksSession
import subprocess
import json

PROFILE = "tko"
CATALOG = "carneiro_tko_catalog"
SCHEMA = "disruption_bronze"
TABLE = "knowledge_base"
VS_INDEX = f"{CATALOG}.disruption_pipeline.knowledge_base_index"
VS_ENDPOINT = "disruption-vs-endpoint"

rng = np.random.default_rng(42)

# ── Document templates ───────────────────────────────────────────────────────
MACHINE_TYPES = [
    "CNC Machine", "Assembly Robot", "Conveyor Belt", "Press",
    "Welder", "Packaging Unit", "Quality Scanner", "HVAC System",
]

FAILURE_MODES = [
    "Bearing Wear", "Overheating", "Vibration Excess", "Pressure Loss",
    "Electrical Fault", "Calibration Drift", "Seal Leak", "Belt Wear",
]

PARTS = [
    "Bearing Assembly", "Thermal Paste", "Drive Belt", "Oil Filter",
    "Servo Motor", "Vibration Sensor", "Hydraulic Pump", "Pressure Valve",
    "Control Board", "Cooling Fan", "Power Supply Unit", "Encoder",
    "Spindle", "Gear Assembly", "Actuator", "Coupling",
]

def gen_maintenance_procedure(doc_id, machine_type, failure_mode):
    steps = rng.integers(4, 8)
    step_list = []
    possible_steps = [
        "Shut down machine and engage lockout/tagout procedures",
        "Disconnect power supply and wait 5 minutes for discharge",
        "Remove protective cover and inspect component",
        "Clean debris from surrounding area",
        "Use torque wrench to remove mounting bolts (spec: 25-35 Nm)",
        "Inspect for wear patterns and discoloration",
        "Measure component tolerance with micrometer",
        "Apply anti-seize compound to threads",
        "Install replacement part per manufacturer specs",
        "Reconnect electrical connections and verify continuity",
        "Run calibration procedure per SOP-CAL-001",
        "Perform functional test at 50% then 100% capacity",
        "Document all measurements in maintenance log",
        "Verify safety interlocks before returning to production",
    ]
    selected = rng.choice(possible_steps, size=min(steps, len(possible_steps)), replace=False)
    step_text = "\n".join(f"  {i+1}. {s}" for i, s in enumerate(selected))

    safety_notes = rng.choice([
        "PPE Required: Safety glasses, steel-toe boots, heat-resistant gloves.",
        "Ensure LOTO procedures are followed. Two-person verification required.",
        "Coolant may be hot. Allow 30 minutes cooling before service.",
        "High voltage present. Only certified electricians may perform this step.",
        "Compressed air hazard. Depressurize system before disassembly.",
    ])

    return {
        "doc_id": f"PROC-{doc_id:04d}",
        "doc_type": "maintenance_procedure",
        "title": f"{failure_mode} Repair Procedure for {machine_type}",
        "machine_type": machine_type,
        "content": f"""MAINTENANCE PROCEDURE: {failure_mode} - {machine_type}

SCOPE: This procedure covers the diagnosis and repair of {failure_mode.lower()} on {machine_type} equipment.

SAFETY: {safety_notes}

TOOLS REQUIRED: Standard toolkit, torque wrench (25-35 Nm), multimeter, micrometer, cleaning solvent.

ESTIMATED TIME: {rng.integers(1, 8)} hours
SKILL LEVEL: {'Advanced' if rng.random() > 0.6 else 'Intermediate'}

PROCEDURE:
{step_text}

QUALITY CHECK:
- Verify vibration levels below 3.0 mm/s
- Temperature must stabilize below 75°C within 15 minutes
- Pressure readings within ±0.5 bar of nominal
- No unusual noise during 30-minute observation period""",
    }

def gen_part_spec(doc_id, part_name, machine_type):
    cost = round(float(np.exp(rng.normal(np.log(300), 1.0))), 2)
    lead_time = int(rng.integers(1, 45))
    return {
        "doc_id": f"SPEC-{doc_id:04d}",
        "doc_type": "part_specification",
        "title": f"{part_name} Specification - Compatible with {machine_type}",
        "machine_type": machine_type,
        "content": f"""PART SPECIFICATION: {part_name}

COMPATIBLE EQUIPMENT: {machine_type}
PART NUMBER: {part_name.upper().replace(' ', '-')}-{rng.integers(1000, 9999)}
MANUFACTURER: {rng.choice(['Siemens', 'ABB', 'Fanuc', 'Bosch', 'SKF', 'NSK', 'Parker'])}

SPECIFICATIONS:
- Material: {rng.choice(['Stainless Steel 316L', 'Carbon Steel AISI 1045', 'Aluminum 6061-T6', 'Ceramic Composite', 'Bronze CuSn8'])}
- Operating Temperature: {rng.integers(-20, 40)}°C to {rng.integers(80, 200)}°C
- Max Load: {rng.integers(500, 50000)} N
- Tolerance: ±{rng.choice(['0.01', '0.02', '0.05', '0.1'])} mm
- Service Life: {rng.integers(2000, 20000)} hours

PROCUREMENT:
- Unit Cost: ${cost:,.2f}
- Lead Time: {lead_time} days
- Minimum Order: {rng.choice([1, 5, 10, 25])} units
- Critical Spare: {'Yes' if rng.random() > 0.7 else 'No'}

ALTERNATIVE PARTS:
- {part_name} (Generic) - ${cost * 0.6:.2f} - Lead time: {lead_time + 5} days
- {part_name} (Premium) - ${cost * 1.4:.2f} - Lead time: {max(1, lead_time - 3)} days

INSTALLATION NOTES:
- Reference procedure PROC-{rng.integers(1, 100):04d}
- Torque specification: {rng.integers(15, 60)} Nm
- Use threadlocker on all fasteners""",
    }

def gen_troubleshooting_guide(doc_id, machine_type, failure_mode):
    return {
        "doc_id": f"TSG-{doc_id:04d}",
        "doc_type": "troubleshooting_guide",
        "title": f"Troubleshooting {failure_mode} on {machine_type}",
        "machine_type": machine_type,
        "content": f"""TROUBLESHOOTING GUIDE: {failure_mode} - {machine_type}

SYMPTOM IDENTIFICATION:
- Primary indicator: {rng.choice(['Elevated vibration readings', 'Temperature above normal range', 'Unusual noise pattern', 'Pressure fluctuations', 'Reduced output quality'])}
- Secondary indicators: {rng.choice(['Increased energy consumption', 'Intermittent fault codes', 'Visual wear marks', 'Fluid leakage', 'Erratic sensor readings'])}
- Telemetry threshold: vibration > {rng.uniform(3, 6):.1f} mm/s OR temperature > {rng.integers(80, 110)}°C

ROOT CAUSE ANALYSIS:
1. CHECK: Sensor calibration - verify last calibration date
2. CHECK: Component age vs expected lifespan
3. CHECK: Environmental factors (ambient temperature, humidity)
4. CHECK: Recent maintenance history for related issues
5. CHECK: Production load patterns for overwork conditions

DIAGNOSTIC STEPS:
1. Review telemetry data for the past 48 hours
2. Compare current readings with baseline values
3. Perform visual inspection of {rng.choice(['bearings', 'seals', 'belts', 'electrical connections', 'mounting points'])}
4. Run diagnostic test sequence (Mode {rng.integers(1, 5)})
5. Check for correlated failures on adjacent machines

RESOLUTION MATRIX:
| Cause | Probability | Action | Est. Cost | Downtime |
|-------|------------|--------|-----------|----------|
| Worn {rng.choice(['bearing', 'seal', 'belt'])} | {rng.integers(30, 60)}% | Replace component | ${rng.integers(200, 5000)} | {rng.integers(2, 8)}h |
| {rng.choice(['Misalignment', 'Imbalance', 'Looseness'])} | {rng.integers(15, 35)}% | Adjust/tighten | ${rng.integers(100, 1000)} | {rng.integers(1, 4)}h |
| {rng.choice(['Contamination', 'Corrosion', 'Fouling'])} | {rng.integers(10, 25)}% | Clean/treat | ${rng.integers(50, 500)} | {rng.integers(1, 3)}h |
| Control system fault | {rng.integers(5, 15)}% | Reprogram/replace | ${rng.integers(500, 10000)} | {rng.integers(4, 12)}h |

ESCALATION:
- If resolution not found within 4 hours, escalate to Engineering
- If safety risk identified, immediately initiate emergency shutdown""",
    }

# ── Generate documents ───────────────────────────────────────────────────────
print("Generating knowledge base documents...")
docs = []
doc_id = 1

# ~70 maintenance procedures
for i in range(70):
    mt = MACHINE_TYPES[i % len(MACHINE_TYPES)]
    fm = FAILURE_MODES[i % len(FAILURE_MODES)]
    docs.append(gen_maintenance_procedure(doc_id, mt, fm))
    doc_id += 1

# ~65 part specifications
for i in range(65):
    part = PARTS[i % len(PARTS)]
    mt = MACHINE_TYPES[i % len(MACHINE_TYPES)]
    docs.append(gen_part_spec(doc_id, part, mt))
    doc_id += 1

# ~65 troubleshooting guides
for i in range(65):
    mt = MACHINE_TYPES[i % len(MACHINE_TYPES)]
    fm = FAILURE_MODES[i % len(FAILURE_MODES)]
    docs.append(gen_troubleshooting_guide(doc_id, mt, fm))
    doc_id += 1

print(f"Generated {len(docs)} documents")

# ── Write to UC ──────────────────────────────────────────────────────────────
print("Writing to Unity Catalog...")
df = pl.DataFrame(docs)

spark = DatabricksSession.builder.profile(PROFILE).serverless().getOrCreate()

fqn = f"{CATALOG}.{SCHEMA}.{TABLE}"
sdf = spark.createDataFrame(df.to_pandas())
sdf.write.format("delta").mode("overwrite").option("overwriteSchema", "true").saveAsTable(fqn)
count = spark.table(fqn).count()
print(f"  {fqn}: {count} documents")

# ── Enable Change Data Feed for Vector Search ────────────────────────────────
print("Enabling Change Data Feed...")
spark.sql(f"ALTER TABLE {fqn} SET TBLPROPERTIES (delta.enableChangeDataFeed = true)")

spark.stop()

# ── Create Vector Search endpoint ────────────────────────────────────────────
print(f"\nCreating Vector Search endpoint '{VS_ENDPOINT}'...")
try:
    result = subprocess.run([
        'databricks', 'vector-search', 'endpoints', 'create-endpoint',
        VS_ENDPOINT, '--profile', PROFILE
    ], capture_output=True, text=True, timeout=30)
    if result.returncode == 0:
        print(f"  Endpoint '{VS_ENDPOINT}' creation initiated")
    elif "already exists" in result.stderr.lower() or "RESOURCE_ALREADY_EXISTS" in result.stderr:
        print(f"  Endpoint '{VS_ENDPOINT}' already exists")
    else:
        print(f"  Note: {result.stderr.strip()}")
except Exception as e:
    print(f"  Warning: {e}")

# ── Create Delta Sync Vector Search index ────────────────────────────────────
print(f"Creating Vector Search index '{VS_INDEX}'...")
index_config = {
    "name": VS_INDEX,
    "endpoint_name": VS_ENDPOINT,
    "primary_key": "doc_id",
    "index_type": "DELTA_SYNC",
    "delta_sync_index_spec": {
        "source_table": fqn,
        "pipeline_type": "TRIGGERED",
        "embedding_source_columns": [
            {
                "name": "content",
                "embedding_model_endpoint_name": "databricks-gte-large-en"
            }
        ]
    }
}

result = subprocess.run([
    'databricks', 'api', 'post', '/api/2.0/vector-search/indexes',
    '--profile', PROFILE, '--json', json.dumps(index_config)
], capture_output=True, text=True, timeout=60)

if result.returncode == 0:
    resp = json.loads(result.stdout)
    print(f"  Index created: {resp.get('name', VS_INDEX)}")
    print(f"  Status: {resp.get('status', {}).get('ready', 'PROVISIONING')}")
else:
    if "already exists" in result.stderr.lower() or "RESOURCE_ALREADY_EXISTS" in (result.stdout + result.stderr):
        print(f"  Index already exists")
    else:
        print(f"  Note: {result.stderr.strip()[:200]}")
        print(f"  Response: {result.stdout.strip()[:200]}")

print("\nPhase 5A complete! Vector Search index is provisioning.")
