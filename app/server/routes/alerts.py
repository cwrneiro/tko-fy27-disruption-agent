"""Alert management routes."""

from fastapi import APIRouter, Query, HTTPException
from typing import Optional
from server.db import db

router = APIRouter(prefix="/api", tags=["alerts"])


@router.get("/alerts")
async def list_alerts(
    severity: Optional[str] = Query(None),
    zone: Optional[str] = Query(None),
    acknowledged: Optional[bool] = Query(None),
    limit: int = Query(50, ge=1, le=200),
):
    """Get active alerts with optional filters."""
    conditions = []
    params = []
    idx = 1

    if severity:
        conditions.append(f"a.severity = ${idx}")
        params.append(severity)
        idx += 1

    if zone:
        conditions.append(f"a.zone = ${idx}")
        params.append(zone)
        idx += 1

    if acknowledged is not None:
        conditions.append(f"a.acknowledged = ${idx}")
        params.append(acknowledged)
        idx += 1

    where = "WHERE " + " AND ".join(conditions) if conditions else ""

    conditions.append(f"${idx}")
    params.append(limit)

    rows = await db.fetch(f"""
        SELECT a.id, a.machine_id, a.severity, a.source, a.message,
               a.zone, a.acknowledged, a.created_at, a.acknowledged_at,
               ast.machine_type, ast.production_line, ast.health_score
        FROM alerts a
        LEFT JOIN asset_state ast ON a.machine_id = ast.machine_id
        {where}
        ORDER BY
            CASE a.severity
                WHEN 'CRITICAL' THEN 0
                WHEN 'HIGH' THEN 1
                WHEN 'MEDIUM' THEN 2
                WHEN 'LOW' THEN 3
            END,
            a.created_at DESC
        LIMIT ${idx}
    """, *params)

    return {"alerts": rows}


@router.post("/alerts/{alert_id}/acknowledge")
async def acknowledge_alert(alert_id: int):
    """Acknowledge an alert."""
    existing = await db.fetchrow("SELECT id FROM alerts WHERE id = $1", alert_id)
    if not existing:
        raise HTTPException(status_code=404, detail=f"Alert {alert_id} not found")

    await db.execute("""
        UPDATE alerts
        SET acknowledged = true, acknowledged_at = NOW()
        WHERE id = $1
    """, alert_id)

    return {"success": True, "alert_id": alert_id}


@router.get("/alerts/summary")
async def alert_summary():
    """Get alert counts by severity."""
    rows = await db.fetch("""
        SELECT severity, COUNT(*) as count,
               COUNT(*) FILTER (WHERE NOT acknowledged) as unacknowledged
        FROM alerts
        GROUP BY severity
        ORDER BY
            CASE severity
                WHEN 'CRITICAL' THEN 0
                WHEN 'HIGH' THEN 1
                WHEN 'MEDIUM' THEN 2
                WHEN 'LOW' THEN 3
            END
    """)
    return {"summary": rows}
