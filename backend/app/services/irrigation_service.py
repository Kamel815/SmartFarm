"""Rule-based Irrigation Automation & Safety Engine."""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy.orm import Session

from app.models.farm import FarmSettings, Plant
from app.models.irrigation import IrrigationEvent
from app.models.robot import Robot


@dataclass
class IrrigationDecision:
    should_irrigate: bool
    reason: str
    recommended_duration_sec: int
    estimated_water_ml: float
    safety_blocked: bool = False
    block_code: Optional[str] = None


def evaluate_irrigation_rules(
    db: Session,
    *,
    plant: Plant,
    robot: Robot,
    settings: FarmSettings,
    soil_moisture: float,
    water_tank_level: float,
) -> IrrigationDecision:
    """Evaluate irrigation rules with hysteresis, tank safety, cooldown, and robot safety state."""
    if robot.operating_state == "emergency_stopped":
        return IrrigationDecision(
            should_irrigate=False,
            reason="Robot is in EMERGENCY STOP state.",
            recommended_duration_sec=0,
            estimated_water_ml=0.0,
            safety_blocked=True,
            block_code="EMERGENCY_STOP",
        )

    if water_tank_level <= settings.tank_empty_threshold:
        return IrrigationDecision(
            should_irrigate=False,
            reason=f"Water tank level ({water_tank_level:.1f}%) is at or below empty threshold ({settings.tank_empty_threshold:.1f}%).",
            recommended_duration_sec=0,
            estimated_water_ml=0.0,
            safety_blocked=True,
            block_code="WATER_TANK_EMPTY",
        )

    # Check cooldown delay between irrigation operations on this plant
    if plant.last_irrigated_at:
        last_irr = plant.last_irrigated_at
        if last_irr.tzinfo is None:
            last_irr = last_irr.replace(tzinfo=timezone.utc)
        elapsed = (datetime.now(timezone.utc) - last_irr).total_seconds()
        if elapsed < settings.delay_between_irrigations_sec:
            remaining = int(settings.delay_between_irrigations_sec - elapsed)
            return IrrigationDecision(
                should_irrigate=False,
                reason=f"Cooldown active ({remaining}s remaining before next irrigation).",
                recommended_duration_sec=0,
                estimated_water_ml=0.0,
                safety_blocked=False,
                block_code="COOLDOWN_ACTIVE",
            )

    min_threshold = plant.moisture_threshold if plant.moisture_threshold is not None else settings.moisture_threshold
    target_moisture = plant.target_moisture if plant.target_moisture is not None else settings.target_moisture

    # Hysteresis: do not re-trigger unless moisture falls below (min_threshold - hysteresis_buffer) if recently irrigated
    effective_trigger = min_threshold
    if plant.current_status == "irrigated":
        effective_trigger = max(0.0, min_threshold - settings.hysteresis_buffer)

    if soil_moisture >= effective_trigger:
        return IrrigationDecision(
            should_irrigate=False,
            reason=f"Soil moisture ({soil_moisture:.1f}%) meets threshold ({effective_trigger:.1f}%).",
            recommended_duration_sec=0,
            estimated_water_ml=0.0,
            safety_blocked=False,
        )

    # Calculate safe pump runtime capped by max_pump_runtime and max_water_per_operation_ml
    deficit = max(1.0, target_moisture - soil_moisture)
    # Proportional estimate: ~0.9s per % moisture deficit, bounded by max_pump_runtime
    desired_sec = max(5, min(settings.max_pump_runtime, int(round(deficit * 0.9))))
    est_water_ml = round(desired_sec * settings.pump_flow_rate_ml_per_sec, 1)

    if settings.max_water_per_operation_ml and est_water_ml > settings.max_water_per_operation_ml:
        desired_sec = max(1, int(settings.max_water_per_operation_ml / settings.pump_flow_rate_ml_per_sec))
        est_water_ml = round(desired_sec * settings.pump_flow_rate_ml_per_sec, 1)

    return IrrigationDecision(
        should_irrigate=True,
        reason=f"Moisture ({soil_moisture:.1f}%) below threshold ({effective_trigger:.1f}%). Irrigation authorized for {desired_sec}s.",
        recommended_duration_sec=desired_sec,
        estimated_water_ml=est_water_ml,
        safety_blocked=False,
    )


def get_irrigation_summary(
    db: Session,
    *,
    farm_id: Optional[int] = None,
    days: int = 30,
) -> dict:
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    query = db.query(IrrigationEvent).filter(IrrigationEvent.started_at >= cutoff)
    if farm_id is not None:
        query = query.filter(IrrigationEvent.farm_id == farm_id)
    events = query.all()

    completed = [e for e in events if e.status == "completed"]
    failed = [e for e in events if e.status in ("failed", "aborted")]
    measured_ml = sum((e.water_amount_ml or 0.0) for e in completed if e.water_amount_type == "measured")
    estimated_ml = sum((e.water_amount_ml or 0.0) for e in completed if e.water_amount_type == "estimated")
    total_ml = sum((e.water_amount_ml or 0.0) for e in completed)
    durations = [e.duration_seconds for e in completed if e.duration_seconds > 0]
    gains = [
        e.moisture_after - e.moisture_before
        for e in completed
        if e.moisture_before is not None and e.moisture_after is not None
    ]

    return {
        "total_operations": len(events),
        "completed_operations": len(completed),
        "failed_operations": len(failed),
        "total_water_ml": round(total_ml, 2),
        "measured_water_ml": round(measured_ml, 2),
        "estimated_water_ml": round(estimated_ml, 2),
        "avg_duration_seconds": round(sum(durations) / len(durations), 1) if durations else 0.0,
        "avg_moisture_gain": round(sum(gains) / len(gains), 2) if gains else None,
        "is_demo_included": any(e.is_demo for e in events),
    }
