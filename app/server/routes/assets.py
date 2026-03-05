"""Asset management routes."""

from fastapi import APIRouter, HTTPException
from server.db import db

router = APIRouter(prefix="/api", tags=["assets"])


@router.get("/assets")
async def list_assets():
    """List all assets from asset_state table."""
    rows = await db.fetch("""
        SELECT machine_id, machine_type, production_line, zone, criticality,
               status, last_vibration, last_temperature, last_pressure, last_rpm,
               last_reading_at, health_score, updated_at
        FROM asset_state
        ORDER BY machine_id
    """)
    return {"assets": rows}


@router.get("/assets/{machine_id}")
async def get_asset(machine_id: str):
    """Get single asset with latest health score and predictions."""
    asset = await db.fetchrow("""
        SELECT machine_id, machine_type, production_line, zone, criticality,
               status, last_vibration, last_temperature, last_pressure, last_rpm,
               last_reading_at, health_score, updated_at
        FROM asset_state
        WHERE machine_id = $1
    """, machine_id)

    if not asset:
        raise HTTPException(status_code=404, detail=f"Asset {machine_id} not found")

    health_scores = await db.fetch("""
        SELECT id, score, health_category, risk_factors, computed_at
        FROM health_scores
        WHERE machine_id = $1
        ORDER BY computed_at DESC
        LIMIT 10
    """, machine_id)

    predictions = await db.fetch("""
        SELECT id, predicted_ttf_hours, confidence, failure_mode,
               recommended_action, estimated_cost_usd, created_at
        FROM failure_predictions
        WHERE machine_id = $1
        ORDER BY created_at DESC
        LIMIT 5
    """, machine_id)

    alerts = await db.fetch("""
        SELECT id, severity, source, message, acknowledged, created_at
        FROM alerts
        WHERE machine_id = $1
        ORDER BY created_at DESC
        LIMIT 10
    """, machine_id)

    return {
        "asset": asset,
        "health_scores": health_scores,
        "predictions": predictions,
        "alerts": alerts,
    }
