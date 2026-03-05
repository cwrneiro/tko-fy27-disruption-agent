"""Health scores and production line risk routes."""

from fastapi import APIRouter, Query
from typing import Optional
from server.db import db
from server.uc import get_production_line_risk, get_machine_health_summary, get_mtbf_data

router = APIRouter(prefix="/api", tags=["health"])


@router.get("/health-scores")
async def list_health_scores(
    production_line: Optional[str] = Query(None),
    limit: int = Query(100, ge=1, le=500),
):
    """Get health scores from Lakebase."""
    if production_line:
        rows = await db.fetch("""
            SELECT hs.id, hs.machine_id, hs.score, hs.health_category,
                   hs.risk_factors, hs.computed_at,
                   a.machine_type, a.production_line, a.zone, a.criticality
            FROM health_scores hs
            JOIN asset_state a ON hs.machine_id = a.machine_id
            WHERE a.production_line = $1
            ORDER BY hs.computed_at DESC
            LIMIT $2
        """, production_line, limit)
    else:
        rows = await db.fetch("""
            SELECT hs.id, hs.machine_id, hs.score, hs.health_category,
                   hs.risk_factors, hs.computed_at,
                   a.machine_type, a.production_line, a.zone, a.criticality
            FROM health_scores hs
            JOIN asset_state a ON hs.machine_id = a.machine_id
            ORDER BY hs.computed_at DESC
            LIMIT $1
        """, limit)
    return {"health_scores": rows}


@router.get("/production-lines")
async def list_production_lines():
    """Get production line risk from UC gold table."""
    try:
        uc_data = await get_production_line_risk()
        if uc_data:
            return {"production_lines": uc_data}
    except Exception as e:
        print(f"[UC] Production line risk query failed: {e}")

    # Fallback: compute from Lakebase
    rows = await db.fetch("""
        SELECT production_line,
               AVG(health_score) as avg_health_score,
               MIN(health_score) as min_health_score,
               COUNT(*) FILTER (WHERE status = 'CRITICAL') as critical_machines,
               COUNT(*) FILTER (WHERE status IN ('AT_RISK', 'FAIR')) as at_risk_machines,
               COUNT(*) as total_machines,
               CASE
                   WHEN MIN(health_score) < 30 THEN 'HIGH'
                   WHEN MIN(health_score) < 60 THEN 'MEDIUM'
                   ELSE 'LOW'
               END as risk_level
        FROM asset_state
        GROUP BY production_line
        ORDER BY production_line
    """)
    return {"production_lines": rows}


@router.get("/machine-health-summary")
async def machine_health_summary(production_line: Optional[str] = Query(None)):
    """Get machine health summary from UC gold table."""
    try:
        data = await get_machine_health_summary(production_line)
        return {"summary": data}
    except Exception as e:
        print(f"[UC] Machine health summary failed: {e}")
        return {"summary": [], "error": str(e)}


@router.get("/mtbf")
async def mtbf():
    """Get MTBF data from UC gold table."""
    try:
        data = await get_mtbf_data()
        return {"mtbf": data}
    except Exception as e:
        print(f"[UC] MTBF query failed: {e}")
        return {"mtbf": [], "error": str(e)}
