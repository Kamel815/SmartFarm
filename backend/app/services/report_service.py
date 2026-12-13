"""Database-backed agricultural and irrigation report builder."""

from collections import defaultdict
from datetime import datetime, timedelta, timezone
from statistics import mean
from typing import Any

from sqlalchemy.orm import Session

from app.models.farm import Farm, Plant
from app.models.irrigation import IrrigationEvent
from app.models.robot import Mission, RobotEvent
from app.models.sensor import SensorReading


def build_farm_report(
    db: Session,
    *,
    farm: Farm,
    report_type: str,
) -> dict[str, Any]:
    """Calculate daily, weekly, or monthly report metrics strictly from recorded database rows."""
    now = datetime.now(timezone.utc)
    days_map = {"daily": 1, "weekly": 7, "monthly": 30}
    days = days_map.get(report_type, 1)
    period_start = now - timedelta(days=days)

    plants = db.query(Plant).filter(Plant.farm_id == farm.id).order_by(Plant.route_order).all()
    plant_ids = [p.id for p in plants]

    readings: list[SensorReading] = []
    if plant_ids:
        readings = (
            db.query(SensorReading)
            .filter(SensorReading.plant_id.in_(plant_ids), SensorReading.recorded_at >= period_start)
            .order_by(SensorReading.recorded_at.asc())
            .all()
        )

    irrigations = (
        db.query(IrrigationEvent)
        .filter(IrrigationEvent.farm_id == farm.id, IrrigationEvent.started_at >= period_start)
        .order_by(IrrigationEvent.started_at.desc())
        .all()
    )

    missions = (
        db.query(Mission)
        .filter(Mission.farm_id == farm.id, Mission.started_at >= period_start)
        .all()
    )

    errors = (
        db.query(RobotEvent)
        .filter(
            RobotEvent.farm_id == farm.id,
            RobotEvent.created_at >= period_start,
            RobotEvent.severity.in_(["warning", "critical"]),
        )
        .order_by(RobotEvent.created_at.desc())
        .limit(50)
        .all()
    )

    inspected_plant_ids = {r.plant_id for r in readings if r.plant_id is not None}
    for p in plants:
        if p.last_inspected_at:
            ts = p.last_inspected_at if p.last_inspected_at.tzinfo else p.last_inspected_at.replace(tzinfo=timezone.utc)
            if ts >= period_start:
                inspected_plant_ids.add(p.id)

    completed_irrigations = [i for i in irrigations if i.status == "completed"]
    failed_irrigations = [i for i in irrigations if i.status in ("failed", "aborted")]
    irrigated_plant_ids = {i.plant_id for i in completed_irrigations}

    no_irrigation_required = max(0, len(inspected_plant_ids - irrigated_plant_ids))

    total_ml = sum((i.water_amount_ml or 0.0) for i in completed_irrigations)
    measured_ml = sum((i.water_amount_ml or 0.0) for i in completed_irrigations if i.water_amount_type == "measured")
    estimated_ml = sum((i.water_amount_ml or 0.0) for i in completed_irrigations if i.water_amount_type == "estimated")

    moisture_vals = [r.value for r in readings if r.sensor_type == "soil_moisture"]
    temp_vals = [r.value for r in readings if r.sensor_type == "soil_temperature"]
    salinity_vals = [r.value for r in readings if r.sensor_type == "soil_salinity"]

    op_minutes = 0.0
    for m in missions:
        start = m.started_at if m.started_at.tzinfo else m.started_at.replace(tzinfo=timezone.utc)
        end = m.completed_at if m.completed_at else now
        if end.tzinfo is None:
            end = end.replace(tzinfo=timezone.utc)
        op_minutes += max(0.0, (end - start).total_seconds() / 60.0)

    # Daily breakdown for charts
    daily_map: dict[str, dict[str, Any]] = defaultdict(
        lambda: {"date": "", "irrigations": 0, "water_liters": 0.0, "inspections": 0}
    )
    for ev in completed_irrigations:
        d = ev.started_at.strftime("%Y-%m-%d")
        daily_map[d]["date"] = d
        daily_map[d]["irrigations"] += 1
        daily_map[d]["water_liters"] = round(daily_map[d]["water_liters"] + (ev.water_amount_ml or 0.0) / 1000.0, 3)
    for r in readings:
        if r.sensor_type == "soil_moisture":
            d = r.recorded_at.strftime("%Y-%m-%d")
            daily_map[d]["date"] = d
            daily_map[d]["inspections"] += 1

    daily_breakdown = sorted(daily_map.values(), key=lambda x: x["date"])

    # Per-plant breakdown
    readings_by_plant: dict[int, dict[str, float]] = defaultdict(dict)
    inspections_by_plant: dict[int, int] = defaultdict(int)
    for r in readings:
        if r.plant_id:
            readings_by_plant[r.plant_id][r.sensor_type] = r.value
            if r.sensor_type == "soil_moisture":
                inspections_by_plant[r.plant_id] += 1

    irr_by_plant: dict[int, list[IrrigationEvent]] = defaultdict(list)
    for ev in irrigations:
        irr_by_plant[ev.plant_id].append(ev)

    plants_table: list[dict[str, Any]] = []
    most_irrigated: list[dict[str, Any]] = []
    for p in plants:
        p_irrs = irr_by_plant.get(p.id, [])
        p_comp = [x for x in p_irrs if x.status == "completed"]
        p_fail = [x for x in p_irrs if x.status in ("failed", "aborted")]
        p_water = sum((x.water_amount_ml or 0.0) for x in p_comp)
        p_wtype = p_comp[0].water_amount_type if p_comp else "unavailable"
        latest = readings_by_plant.get(p.id, {})
        row = {
            "plant_id": p.id,
            "plant_code": p.plant_code,
            "name": p.name,
            "plant_type": p.plant_type,
            "status": p.current_status,
            "inspections": max(inspections_by_plant.get(p.id, 0), 1 if p.id in inspected_plant_ids else 0),
            "irrigations": len(p_comp),
            "failed_irrigations": len(p_fail),
            "latest_moisture": latest.get("soil_moisture"),
            "latest_temperature": latest.get("soil_temperature"),
            "latest_salinity": latest.get("soil_salinity"),
            "water_consumed_ml": round(p_water, 2),
            "water_amount_type": p_wtype,
        }
        plants_table.append(row)
        if len(p_comp) > 0:
            most_irrigated.append(
                {"plant_code": p.plant_code, "irrigations": len(p_comp), "water_ml": round(p_water, 1)}
            )

    most_irrigated.sort(key=lambda x: x["irrigations"], reverse=True)

    return {
        "report_type": report_type,
        "farm_id": farm.id,
        "farm_name": farm.name,
        "is_demo": farm.is_demo,
        "period_start": period_start,
        "period_end": now,
        "total_plants": len(plants),
        "plants_inspected": len(inspected_plant_ids),
        "plants_irrigated": len(irrigated_plant_ids),
        "plants_no_irrigation_required": no_irrigation_required,
        "failed_irrigation_operations": len(failed_irrigations),
        "total_water_consumed_liters": round(total_ml / 1000.0, 3),
        "measured_water_liters": round(measured_ml / 1000.0, 3),
        "estimated_water_liters": round(estimated_ml / 1000.0, 3),
        "avg_soil_moisture": round(mean(moisture_vals), 2) if moisture_vals else None,
        "avg_soil_temperature": round(mean(temp_vals), 2) if temp_vals else None,
        "avg_soil_salinity": round(mean(salinity_vals), 2) if salinity_vals else None,
        "robot_operating_minutes": round(op_minutes, 1),
        "daily_breakdown": daily_breakdown,
        "most_irrigated_plants": most_irrigated[:10],
        "system_errors": [
            {
                "event_type": e.event_type,
                "description": e.description,
                "severity": e.severity,
                "created_at": e.created_at.isoformat(),
            }
            for e in errors[:20]
        ],
        "plants_table": plants_table,
    }
