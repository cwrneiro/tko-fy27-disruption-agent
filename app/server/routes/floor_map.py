"""Floor map route for SVG rendering."""

from fastapi import APIRouter
from server.db import db

router = APIRouter(prefix="/api", tags=["floor_map"])

ZONE_INFO = {
    "Zone A": {"name": "Assembly Line Alpha", "line": "PL-001", "product": "Automotive Parts"},
    "Zone B": {"name": "Precision CNC Bay", "line": "PL-002", "product": "Aerospace Components"},
    "Zone C": {"name": "Welding & Fabrication", "line": "PL-003", "product": "Steel Structures"},
    "Zone D": {"name": "Packaging & QC", "line": "PL-004", "product": "Consumer Goods"},
    "Zone E": {"name": "Electronics Assembly", "line": "PL-005", "product": "Circuit Boards"},
}


@router.get("/floor-map")
async def get_floor_map():
    """Return zones with machines and health scores for SVG rendering."""
    machines = await db.fetch("""
        SELECT machine_id, machine_type, production_line, zone, criticality,
               status, health_score, last_vibration, last_temperature
        FROM asset_state
        ORDER BY zone, machine_id
    """)

    # Group by zone
    zones = {}
    for zone_key, zone_meta in ZONE_INFO.items():
        zone_machines = [m for m in machines if m.get("zone") == zone_key]
        scores = [m["health_score"] for m in zone_machines if m.get("health_score") is not None]
        avg_score = sum(scores) / len(scores) if scores else 0

        critical_count = sum(1 for m in zone_machines if m.get("status") == "CRITICAL")
        at_risk_count = sum(1 for m in zone_machines if m.get("status") in ("AT_RISK", "FAIR"))

        if avg_score >= 70:
            zone_status = "GOOD"
        elif avg_score >= 50:
            zone_status = "FAIR"
        elif avg_score >= 30:
            zone_status = "AT_RISK"
        else:
            zone_status = "CRITICAL"

        zones[zone_key] = {
            "zone": zone_key,
            "name": zone_meta["name"],
            "production_line": zone_meta["line"],
            "product": zone_meta["product"],
            "avg_health_score": round(avg_score, 1),
            "status": zone_status,
            "total_machines": len(zone_machines),
            "critical_count": critical_count,
            "at_risk_count": at_risk_count,
            "machines": [
                {
                    "machine_id": m["machine_id"],
                    "machine_type": m.get("machine_type", ""),
                    "status": m.get("status", "UNKNOWN"),
                    "health_score": round(float(m.get("health_score", 0) or 0), 1),
                    "criticality": m.get("criticality", ""),
                }
                for m in zone_machines
            ],
        }

    # Get alert counts per zone
    alert_counts = await db.fetch("""
        SELECT zone, COUNT(*) as count
        FROM alerts
        WHERE NOT acknowledged
        GROUP BY zone
    """)
    alert_map = {r["zone"]: r["count"] for r in alert_counts}
    for zone_key in zones:
        zones[zone_key]["active_alerts"] = alert_map.get(zone_key, 0)

    return {"zones": zones}
