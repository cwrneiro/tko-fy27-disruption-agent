"""Recovery plan routes."""

import json
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import Optional
from server.db import db
from server.llm import call_llm_simple
from server.uc import search_vector_index

router = APIRouter(prefix="/api", tags=["plans"])


@router.get("/recovery-plans")
async def list_recovery_plans(
    machine_id: Optional[str] = None,
    limit: int = 20,
):
    """List recovery plans from Lakebase."""
    if machine_id:
        rows = await db.fetch("""
            SELECT rp.id, rp.machine_id, rp.diagnosis, rp.steps, rp.alternative_parts,
                   rp.estimated_downtime_hours, rp.estimated_cost_usd, rp.shutdown_cost_usd,
                   rp.created_at,
                   a.machine_type, a.production_line, a.zone
            FROM recovery_plans rp
            LEFT JOIN asset_state a ON rp.machine_id = a.machine_id
            WHERE rp.machine_id = $1
            ORDER BY rp.created_at DESC
            LIMIT $2
        """, machine_id, limit)
    else:
        rows = await db.fetch("""
            SELECT rp.id, rp.machine_id, rp.diagnosis, rp.steps, rp.alternative_parts,
                   rp.estimated_downtime_hours, rp.estimated_cost_usd, rp.shutdown_cost_usd,
                   rp.created_at,
                   a.machine_type, a.production_line, a.zone
            FROM recovery_plans rp
            LEFT JOIN asset_state a ON rp.machine_id = a.machine_id
            ORDER BY rp.created_at DESC
            LIMIT $1
        """, limit)
    return {"plans": rows}


class PlanRequest(BaseModel):
    machine_id: str
    symptoms: str


@router.post("/recovery-plans")
async def create_recovery_plan(request: PlanRequest):
    """Generate a recovery plan using LLM with context from Vector Search and machine data."""
    # Gather context
    machine = await db.fetchrow("""
        SELECT machine_id, machine_type, production_line, zone, criticality,
               status, last_vibration, last_temperature, last_pressure, last_rpm,
               health_score
        FROM asset_state WHERE machine_id = $1
    """, request.machine_id)

    if not machine:
        raise HTTPException(status_code=404, detail=f"Machine {request.machine_id} not found")

    # Get recent alerts
    alerts = await db.fetch("""
        SELECT severity, source, message FROM alerts
        WHERE machine_id = $1
        ORDER BY created_at DESC LIMIT 5
    """, request.machine_id)

    # Get recent predictions
    predictions = await db.fetch("""
        SELECT predicted_ttf_hours, confidence, failure_mode, recommended_action
        FROM failure_predictions
        WHERE machine_id = $1
        ORDER BY created_at DESC LIMIT 3
    """, request.machine_id)

    # Search knowledge base
    kb_results = await search_vector_index(
        f"{request.symptoms} {machine['machine_type']} repair maintenance procedure",
        num_results=5,
    )
    kb_context = "\n".join([
        f"- {r.get('content', 'N/A')}" for r in kb_results
    ]) if kb_results else "No relevant knowledge base entries found."

    # Build machine context string
    machine_ctx = {k: (v.isoformat() if hasattr(v, 'isoformat') else v) for k, v in machine.items()}

    prompt = f"""You are an expert industrial maintenance engineer. Generate a detailed recovery plan for the following machine issue.

## Machine Information
- Machine ID: {machine['machine_id']}
- Type: {machine['machine_type']}
- Production Line: {machine['production_line']}
- Zone: {machine['zone']}
- Criticality: {machine['criticality']}
- Current Status: {machine['status']}
- Health Score: {machine['health_score']}
- Last Vibration: {machine.get('last_vibration', 'N/A')} mm/s
- Last Temperature: {machine.get('last_temperature', 'N/A')} C
- Last Pressure: {machine.get('last_pressure', 'N/A')} bar
- Last RPM: {machine.get('last_rpm', 'N/A')}

## Reported Symptoms
{request.symptoms}

## Recent Alerts
{json.dumps([dict(a) for a in alerts], indent=2, default=str) if alerts else "No recent alerts."}

## Failure Predictions
{json.dumps([dict(p) for p in predictions], indent=2, default=str) if predictions else "No failure predictions available."}

## Knowledge Base References
{kb_context}

Generate a response in the following exact JSON format (no markdown, just raw JSON):
{{
    "diagnosis": "Clear diagnosis of the root cause",
    "steps": [
        {{
            "order": 1,
            "action": "Step description",
            "duration_minutes": 30,
            "requires_shutdown": false,
            "tools_needed": ["tool1", "tool2"]
        }}
    ],
    "alternative_parts": [
        {{
            "part_name": "Part name",
            "part_number": "PN-12345",
            "supplier": "Supplier name",
            "lead_time_days": 2,
            "cost_usd": 150.00
        }}
    ],
    "estimated_downtime_hours": 4.5,
    "estimated_cost_usd": 2500.00,
    "shutdown_cost_usd": 15000.00
}}"""

    messages = [
        {"role": "system", "content": "You are an expert industrial maintenance engineer. Respond only with valid JSON, no markdown formatting."},
        {"role": "user", "content": prompt},
    ]

    llm_response = await call_llm_simple(messages, temperature=0.3, max_tokens=4096)

    # Parse LLM response
    try:
        # Strip markdown code fences if present
        cleaned = llm_response.strip()
        if cleaned.startswith("```"):
            cleaned = cleaned.split("\n", 1)[1] if "\n" in cleaned else cleaned[3:]
            if cleaned.endswith("```"):
                cleaned = cleaned[:-3]
            cleaned = cleaned.strip()

        plan_data = json.loads(cleaned)
    except json.JSONDecodeError:
        # Fallback plan
        plan_data = {
            "diagnosis": f"Analysis of symptoms: {request.symptoms}",
            "steps": [
                {"order": 1, "action": "Perform initial visual inspection", "duration_minutes": 15, "requires_shutdown": False, "tools_needed": ["flashlight", "inspection mirror"]},
                {"order": 2, "action": "Review sensor data and recent readings", "duration_minutes": 10, "requires_shutdown": False, "tools_needed": ["tablet"]},
                {"order": 3, "action": "Perform diagnostic tests", "duration_minutes": 30, "requires_shutdown": True, "tools_needed": ["diagnostic kit"]},
                {"order": 4, "action": "Execute corrective maintenance", "duration_minutes": 60, "requires_shutdown": True, "tools_needed": ["standard toolkit"]},
                {"order": 5, "action": "Validate repair and restart", "duration_minutes": 20, "requires_shutdown": False, "tools_needed": ["test equipment"]},
            ],
            "alternative_parts": [],
            "estimated_downtime_hours": 2.5,
            "estimated_cost_usd": 1000.0,
            "shutdown_cost_usd": 5000.0,
        }

    # Save to Lakebase
    plan_id = await db.fetchval("""
        INSERT INTO recovery_plans (machine_id, diagnosis, steps, alternative_parts,
                                     estimated_downtime_hours, estimated_cost_usd, shutdown_cost_usd)
        VALUES ($1, $2, $3::jsonb, $4::jsonb, $5, $6, $7)
        RETURNING id
    """,
        request.machine_id,
        plan_data.get("diagnosis", ""),
        json.dumps(plan_data.get("steps", [])),
        json.dumps(plan_data.get("alternative_parts", [])),
        float(plan_data.get("estimated_downtime_hours", 0)),
        float(plan_data.get("estimated_cost_usd", 0)),
        float(plan_data.get("shutdown_cost_usd", 0)),
    )

    return {
        "plan_id": plan_id,
        "plan": plan_data,
        "machine_id": request.machine_id,
    }
