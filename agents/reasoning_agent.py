"""Reasoning Agent - Takes machine_id + symptoms, searches Vector Search for relevant
procedures/parts, generates structured recovery plans with cost analysis.
"""

import subprocess
import json
import requests
import psycopg2
from databricks.connect import DatabricksSession

PROFILE = "tko"
CATALOG = "carneiro_tko_catalog"
PROJECT = "disruption-agent"
MODEL = "databricks-claude-sonnet-4-5"
VS_INDEX = "carneiro_tko_catalog.disruption_pipeline.knowledge_base_index"
WORKSPACE_HOST = "https://fe-sandbox-carneiro-tko.cloud.databricks.com"


def get_token():
    result = subprocess.run([
        'databricks', 'auth', 'token', '--host', WORKSPACE_HOST, '-p', PROFILE
    ], capture_output=True, text=True)
    return result.stdout.strip()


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


def search_knowledge_base(query: str, num_results: int = 5) -> list[dict]:
    """Search Vector Search index for relevant knowledge base entries."""
    token = get_token()
    url = f"{WORKSPACE_HOST}/api/2.0/vector-search/indexes/{VS_INDEX}/query"
    response = requests.post(url, json={
        "query_text": query,
        "columns": ["doc_id", "title", "content", "doc_type", "machine_type"],
        "num_results": num_results,
    }, headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"})

    if response.status_code != 200:
        print(f"Vector search error: {response.text}")
        return []

    data = response.json()
    result = data.get("result", {})
    columns = result.get("column_names", [])
    rows = result.get("data_array", [])

    return [dict(zip(columns, row)) for row in rows]


def generate_recovery_plan(machine_id: str, symptoms: str) -> dict:
    """Generate a structured recovery plan for a machine."""
    # Get machine data from UC
    spark = DatabricksSession.builder.profile(PROFILE).serverless().getOrCreate()
    machine = spark.sql(f"""
        SELECT * FROM {CATALOG}.disruption_bronze.machines
        WHERE machine_id = '{machine_id}'
    """).toPandas()

    if machine.empty:
        spark.stop()
        return {"error": f"Machine {machine_id} not found"}

    machine_row = machine.iloc[0]

    # Get maintenance history
    maint_history = spark.sql(f"""
        SELECT maintenance_type, failure_mode, parts_replaced, cost_usd, duration_hours
        FROM {CATALOG}.disruption_bronze.maintenance_logs
        WHERE machine_id = '{machine_id}'
        ORDER BY event_date DESC
        LIMIT 10
    """).toPandas()
    spark.stop()

    # Search knowledge base
    kb_results = search_knowledge_base(
        f"{symptoms} {machine_row['machine_type']} repair maintenance procedure",
        num_results=5,
    )

    kb_context = "\n\n".join([
        f"### {r.get('title', 'N/A')}\n{r.get('content', '')[:500]}"
        for r in kb_results
    ]) if kb_results else "No relevant knowledge base entries found."

    maint_context = "\n".join([
        f"- {row['maintenance_type']}: {row['failure_mode']} | Parts: {row['parts_replaced']} | Cost: ${row['cost_usd']} | Duration: {row['duration_hours']}h"
        for _, row in maint_history.iterrows()
    ]) if not maint_history.empty else "No maintenance history."

    # Revenue per hour for cost comparison
    line_revenue = {
        "PL-001": 18500, "PL-002": 24800, "PL-003": 12200,
        "PL-004": 8900, "PL-005": 21500,
    }
    hourly_revenue = line_revenue.get(machine_row['production_line'], 15000)

    prompt = f"""You are an expert industrial maintenance engineer. Generate a detailed recovery plan.

## Machine Information
- Machine ID: {machine_id}
- Type: {machine_row['machine_type']}
- Production Line: {machine_row['production_line']}
- Zone: {machine_row['zone']}
- Criticality: {machine_row['criticality']}
- Install Date: {machine_row['install_date']}
- Expected Lifespan: {machine_row['expected_lifespan_years']} years

## Reported Symptoms
{symptoms}

## Maintenance History
{maint_context}

## Knowledge Base References
{kb_context}

## Cost Context
- Line revenue: ${hourly_revenue}/hour (lost during shutdown)

Generate a response in this exact JSON format:
{{
    "diagnosis": "Clear root cause diagnosis",
    "steps": [
        {{"order": 1, "action": "Step description", "duration_minutes": 30, "requires_shutdown": false, "tools_needed": ["tool1"]}}
    ],
    "alternative_parts": [
        {{"part_name": "Name", "part_number": "PN-123", "supplier": "Supplier", "lead_time_days": 2, "cost_usd": 150.00}}
    ],
    "estimated_downtime_hours": 4.0,
    "estimated_cost_usd": 2500.00,
    "shutdown_cost_usd": {hourly_revenue * 4}
}}"""

    token = get_token()
    response = requests.post(
        f"{WORKSPACE_HOST}/serving-endpoints/{MODEL}/invocations",
        json={
            "messages": [
                {"role": "system", "content": "You are an expert industrial maintenance engineer. Respond only with valid JSON."},
                {"role": "user", "content": prompt},
            ],
            "max_tokens": 4096,
            "temperature": 0.3,
        },
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
    )

    llm_text = response.json()["choices"][0]["message"]["content"]

    # Parse response
    cleaned = llm_text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.split("\n", 1)[1].rsplit("```", 1)[0].strip()

    try:
        plan = json.loads(cleaned)
    except json.JSONDecodeError:
        plan = {
            "diagnosis": f"Analysis required for: {symptoms}",
            "steps": [{"order": 1, "action": "Perform diagnostic inspection", "duration_minutes": 30, "requires_shutdown": False, "tools_needed": ["inspection kit"]}],
            "alternative_parts": [],
            "estimated_downtime_hours": 2.0,
            "estimated_cost_usd": 1000.0,
            "shutdown_cost_usd": hourly_revenue * 2,
        }

    # Save to Lakebase
    conn = get_lakebase_conn()
    conn.autocommit = True
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO recovery_plans (machine_id, diagnosis, steps, alternative_parts,
                                     estimated_downtime_hours, estimated_cost_usd, shutdown_cost_usd)
        VALUES (%s, %s, %s::jsonb, %s::jsonb, %s, %s, %s)
        RETURNING id
    """, (
        machine_id,
        plan.get("diagnosis", ""),
        json.dumps(plan.get("steps", [])),
        json.dumps(plan.get("alternative_parts", [])),
        float(plan.get("estimated_downtime_hours", 0)),
        float(plan.get("estimated_cost_usd", 0)),
        float(plan.get("shutdown_cost_usd", 0)),
    ))
    plan_id = cur.fetchone()[0]
    conn.close()

    plan["plan_id"] = plan_id
    plan["machine_id"] = machine_id
    return plan


if __name__ == "__main__":
    import sys
    machine_id = sys.argv[1] if len(sys.argv) > 1 else "MCH-001"
    symptoms = sys.argv[2] if len(sys.argv) > 2 else "Elevated vibration readings above 5mm/s and temperature trending upward"

    print(f"Generating recovery plan for {machine_id}...")
    print(f"Symptoms: {symptoms}")
    result = generate_recovery_plan(machine_id, symptoms)
    print(json.dumps(result, indent=2))
