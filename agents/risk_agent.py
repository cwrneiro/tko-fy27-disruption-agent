"""Risk Agent - Reads high-severity external signals, maps to machines by zone,
generates risk assessments via Foundation Model API, and writes alerts to Lakebase.
"""

import subprocess
import json
import psycopg2
from psycopg2.extras import execute_values
from databricks.connect import DatabricksSession

PROFILE = "tko"
CATALOG = "carneiro_tko_catalog"
PROJECT = "disruption-agent"
MODEL = "databricks-claude-sonnet-4-5"


def get_lakebase_conn():
    host_result = subprocess.run([
        'databricks', 'postgres', 'list-endpoints',
        f'projects/{PROJECT}/branches/production', '-p', PROFILE, '-o', 'json'
    ], capture_output=True, text=True)
    host = json.loads(host_result.stdout)[0]['status']['hosts']['host']

    token_result = subprocess.run([
        'databricks', 'postgres', 'generate-database-credential',
        f'projects/{PROJECT}/branches/production/endpoints/primary', '-p', PROFILE, '-o', 'json'
    ], capture_output=True, text=True)
    token = json.loads(token_result.stdout)['token']

    email_result = subprocess.run([
        'databricks', 'current-user', 'me', '-p', PROFILE, '-o', 'json'
    ], capture_output=True, text=True)
    email = json.loads(email_result.stdout)['userName']

    return psycopg2.connect(
        host=host, port=5432, database="disruption_ops",
        user=email, password=token, sslmode='require'
    )


def call_foundation_model(prompt: str) -> str:
    """Call Foundation Model API for risk assessment."""
    import requests
    host_result = subprocess.run([
        'databricks', 'auth', 'token', '--host',
        'https://fe-sandbox-carneiro-tko.cloud.databricks.com', '-p', PROFILE
    ], capture_output=True, text=True)
    token = host_result.stdout.strip()

    url = f"https://fe-sandbox-carneiro-tko.cloud.databricks.com/serving-endpoints/{MODEL}/invocations"
    response = requests.post(url, json={
        "messages": [
            {"role": "system", "content": "You are a factory risk assessment AI. Analyze external signals and generate concise risk assessments. Respond with JSON containing: severity (CRITICAL/HIGH/MEDIUM/LOW), message (risk description), recommended_action."},
            {"role": "user", "content": prompt},
        ],
        "max_tokens": 500,
        "temperature": 0.3,
    }, headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
    data = response.json()
    return data["choices"][0]["message"]["content"]


def run():
    print("Risk Agent: Starting...")

    # Connect to UC to get high-severity external signals
    spark = DatabricksSession.builder.profile(PROFILE).serverless().getOrCreate()

    signals = spark.sql(f"""
        SELECT timestamp, signal_type, affected_zone, severity, ambient_temperature_c
        FROM {CATALOG}.disruption_bronze.external_signals
        WHERE severity IN ('HIGH', 'CRITICAL')
        ORDER BY timestamp DESC
        LIMIT 20
    """).toPandas()

    print(f"Found {len(signals)} high-severity signals")

    if signals.empty:
        print("No high-severity signals to process")
        spark.stop()
        return

    # Get machines by zone
    machines = spark.sql(f"""
        SELECT machine_id, machine_type, zone, criticality
        FROM {CATALOG}.disruption_bronze.machines
    """).toPandas()
    spark.stop()

    # Group signals by zone and generate assessments
    conn = get_lakebase_conn()
    conn.autocommit = True
    cur = conn.cursor()

    alerts_created = 0
    for zone in signals['affected_zone'].unique():
        zone_signals = signals[signals['affected_zone'] == zone]
        zone_machines = machines[machines['zone'] == zone]

        if zone_machines.empty:
            continue

        # Build context for LLM
        signal_summary = "\n".join([
            f"- {row['signal_type']} (severity: {row['severity']}) at {row['timestamp']}, ambient temp: {row['ambient_temperature_c']}C"
            for _, row in zone_signals.head(5).iterrows()
        ])

        machine_list = ", ".join([
            f"{row['machine_id']} ({row['machine_type']}, {row['criticality']})"
            for _, row in zone_machines.iterrows()
        ])

        prompt = f"""Analyze these external signals for {zone}:

{signal_summary}

Affected machines: {machine_list}

What is the risk to these machines? Which machines are most vulnerable?"""

        try:
            assessment = call_foundation_model(prompt)
            # Parse the JSON response
            cleaned = assessment.strip()
            if cleaned.startswith("```"):
                cleaned = cleaned.split("\n", 1)[1].rsplit("```", 1)[0].strip()
            risk_data = json.loads(cleaned)

            # Create alerts for affected machines
            for _, machine in zone_machines.iterrows():
                if machine['criticality'] in ('Critical', 'High'):
                    cur.execute("""
                        INSERT INTO alerts (machine_id, severity, source, message, zone)
                        VALUES (%s, %s, %s, %s, %s)
                    """, (
                        machine['machine_id'],
                        risk_data.get('severity', 'MEDIUM'),
                        'risk_agent',
                        risk_data.get('message', f'External risk detected in {zone}'),
                        zone,
                    ))
                    alerts_created += 1
        except Exception as e:
            print(f"Error processing {zone}: {e}")
            # Still create a basic alert
            for _, machine in zone_machines.iterrows():
                if machine['criticality'] == 'Critical':
                    cur.execute("""
                        INSERT INTO alerts (machine_id, severity, source, message, zone)
                        VALUES (%s, %s, %s, %s, %s)
                    """, (
                        machine['machine_id'],
                        'HIGH',
                        'risk_agent',
                        f'High-severity external signal detected in {zone}: {zone_signals.iloc[0]["signal_type"]}',
                        zone,
                    ))
                    alerts_created += 1

    conn.close()
    print(f"Risk Agent: Created {alerts_created} alerts")


if __name__ == "__main__":
    run()
