"""Unity Catalog data access via Databricks SQL Statement Execution API."""

import aiohttp
from server.config import get_oauth_token, get_workspace_host, get_warehouse_id, UC_CATALOG, UC_SCHEMA


async def execute_uc_query(sql: str) -> list[dict]:
    """Execute SQL against UC via Statement Execution API and return rows as dicts."""
    host = get_workspace_host()
    token = get_oauth_token()
    warehouse_id = get_warehouse_id()

    url = f"{host}/api/2.0/sql/statements"
    payload = {
        "warehouse_id": warehouse_id,
        "statement": sql,
        "wait_timeout": "30s",
        "disposition": "INLINE",
        "format": "JSON_ARRAY",
    }
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }

    async with aiohttp.ClientSession() as session:
        async with session.post(url, json=payload, headers=headers) as response:
            if response.status != 200:
                error_text = await response.text()
                raise Exception(f"UC SQL error ({response.status}): {error_text}")
            data = await response.json()

    status = data.get("status", {}).get("state", "")
    if status == "FAILED":
        error = data.get("status", {}).get("error", {})
        raise Exception(f"UC SQL failed: {error.get('message', 'Unknown error')}")

    manifest = data.get("manifest", {})
    columns = [col["name"] for col in manifest.get("schema", {}).get("columns", [])]
    result_data = data.get("result", {}).get("data_array", [])

    rows = []
    for row_arr in result_data:
        row = {}
        for i, col_name in enumerate(columns):
            row[col_name] = row_arr[i] if i < len(row_arr) else None
        rows.append(row)

    return rows


async def get_production_line_risk() -> list[dict]:
    """Get production line risk data from UC gold table."""
    sql = f"""
    SELECT production_line, date, avg_health_score, min_health_score,
           critical_machines, at_risk_machines, total_machines, risk_level
    FROM {UC_CATALOG}.{UC_SCHEMA}.gold_production_line_risk
    ORDER BY date DESC, production_line
    LIMIT 50
    """
    return await execute_uc_query(sql)


async def get_machine_health_summary(production_line: str = None) -> list[dict]:
    """Get machine health summary from UC gold table."""
    where = f"WHERE production_line = '{production_line}'" if production_line else ""
    sql = f"""
    SELECT machine_id, date, reading_count, anomaly_count, health_score,
           health_category, peak_vibration, peak_temperature, peak_pressure,
           avg_vibration, avg_temperature, avg_energy,
           machine_type, production_line, zone, criticality
    FROM {UC_CATALOG}.{UC_SCHEMA}.gold_machine_health_summary
    {where}
    ORDER BY date DESC, machine_id
    LIMIT 100
    """
    return await execute_uc_query(sql)


async def get_mtbf_data() -> list[dict]:
    """Get MTBF data from UC gold table."""
    sql = f"""
    SELECT machine_type, mtbf_days, failure_count, avg_repair_cost_usd, avg_repair_hours
    FROM {UC_CATALOG}.{UC_SCHEMA}.gold_mtbf_by_machine_type
    ORDER BY mtbf_days ASC
    """
    return await execute_uc_query(sql)


async def search_vector_index(query: str, num_results: int = 5) -> list[dict]:
    """Search the Vector Search index for relevant knowledge base entries."""
    from server.config import VECTOR_SEARCH_ENDPOINT, VECTOR_SEARCH_INDEX
    host = get_workspace_host()
    token = get_oauth_token()

    url = f"{host}/api/2.0/vector-search/indexes/{VECTOR_SEARCH_INDEX}/query"
    payload = {
        "query_text": query,
        "columns": ["doc_id", "title", "content", "doc_type", "machine_type"],
        "num_results": num_results,
    }
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }

    try:
        async with aiohttp.ClientSession() as session:
            async with session.post(url, json=payload, headers=headers) as response:
                if response.status != 200:
                    error_text = await response.text()
                    print(f"[VS] Vector search error ({response.status}): {error_text}")
                    return []
                data = await response.json()

        result = data.get("result", {})
        columns = result.get("column_names", [])
        data_array = result.get("data_array", [])

        results = []
        for row in data_array:
            entry = {}
            for i, col in enumerate(columns):
                entry[col] = row[i] if i < len(row) else None
            results.append(entry)
        return results
    except Exception as e:
        print(f"[VS] Vector search failed: {e}")
        return []
