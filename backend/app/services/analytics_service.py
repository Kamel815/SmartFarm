"""Statistical agricultural analytics and modular Future AI/ML prediction interface."""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from statistics import mean, pstdev
from typing import Any, Optional

from sqlalchemy.orm import Session

from app.models.farm import Farm, FarmSettings, Plant
from app.models.irrigation import IrrigationEvent
from app.models.sensor import SensorReading


@dataclass
class IrrigationForecast:
    plant_id: int
    plant_code: str
    predicted_hours_until_needed: Optional[float]
    confidence: float
    method: str
    recommendation: str
    safety_note: str = "Final pump activation remains strictly gated by local ESP32 & FarmSettings safety rules."


class IrrigationPredictorInterface(ABC):
    """Abstract interface allowing future ML/AI models to plug in without rewriting SmartFarm."""

    @abstractmethod
    def predict_plant_irrigation(
        self,
        *,
        plant: Plant,
        recent_moisture_readings: list[float],
        settings: Optional[FarmSettings],
    ) -> IrrigationForecast:
        raise NotImplementedError


class RuleBasedBaselinePredictor(IrrigationPredictorInterface):
    """Initial rule-based + linear moisture decay estimator (no fabricated ML claims)."""

    def predict_plant_irrigation(
        self,
        *,
        plant: Plant,
        recent_moisture_readings: list[float],
        settings: Optional[FarmSettings],
    ) -> IrrigationForecast:
        threshold = plant.moisture_threshold if plant.moisture_threshold is not None else (settings.moisture_threshold if settings else 35.0)
        if not recent_moisture_readings:
            return IrrigationForecast(
                plant_id=plant.id,
                plant_code=plant.plant_code,
                predicted_hours_until_needed=None,
                confidence=0.0,
                method="rule_based_baseline",
                recommendation="Insufficient sensor readings to estimate next irrigation window.",
            )

        latest = recent_moisture_readings[-1]
        if latest <= threshold:
            return IrrigationForecast(
                plant_id=plant.id,
                plant_code=plant.plant_code,
                predicted_hours_until_needed=0.0,
                confidence=0.9,
                method="rule_based_baseline",
                recommendation=f"Moisture ({latest:.1f}%) is already below threshold ({threshold:.1f}%). Irrigation recommended when tank is ready.",
            )

        # Estimate gentle decay rate if multiple readings exist
        decay_per_step = 1.2
        if len(recent_moisture_readings) >= 2:
            diffs = [recent_moisture_readings[i - 1] - recent_moisture_readings[i] for i in range(1, len(recent_moisture_readings))]
            pos_decays = [d for d in diffs if d > 0]
            if pos_decays:
                decay_per_step = max(0.3, mean(pos_decays))

        est_hours = round(min(168.0, (latest - threshold) / decay_per_step * 4.0), 1)
        return IrrigationForecast(
            plant_id=plant.id,
            plant_code=plant.plant_code,
            predicted_hours_until_needed=est_hours,
            confidence=0.65 if len(recent_moisture_readings) >= 3 else 0.4,
            method="rule_based_baseline",
            recommendation=f"Estimated ~{est_hours}h until moisture reaches {threshold:.1f}% based on historical readings.",
        )


def compute_farm_analytics(db: Session, farm: Farm, days: int = 30) -> dict[str, Any]:
    """Compute statistical summaries, anomalies, water usage, and baseline forecasts."""
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    plants = db.query(Plant).filter(Plant.farm_id == farm.id).order_by(Plant.route_order).all()
    plant_ids = [p.id for p in plants]
    settings = db.query(FarmSettings).filter(FarmSettings.farm_id == farm.id).first()

    readings: list[SensorReading] = []
    if plant_ids:
        readings = (
            db.query(SensorReading)
            .filter(SensorReading.plant_id.in_(plant_ids), SensorReading.recorded_at >= cutoff)
            .order_by(SensorReading.recorded_at.asc())
            .all()
        )

    irrigations = (
        db.query(IrrigationEvent)
        .filter(IrrigationEvent.farm_id == farm.id, IrrigationEvent.started_at >= cutoff)
        .order_by(IrrigationEvent.started_at.desc())
        .all()
    )

    by_type: dict[str, list[float]] = {"soil_moisture": [], "soil_temperature": [], "soil_salinity": []}
    by_plant_moisture: dict[int, list[float]] = {}
    for r in readings:
        if r.sensor_type in by_type:
            by_type[r.sensor_type].append(r.value)
        if r.sensor_type == "soil_moisture" and r.plant_id:
            by_plant_moisture.setdefault(r.plant_id, []).append(r.value)

    # Simple statistical anomaly detection (z-score > 2.2 on moisture or out-of-range readings)
    anomalies: list[dict[str, Any]] = []
    moisture_vals = by_type["soil_moisture"]
    if len(moisture_vals) >= 5:
        m_avg = mean(moisture_vals)
        m_std = pstdev(moisture_vals) or 1.0
        for r in readings[-200:]:
            if r.sensor_type == "soil_moisture" and abs(r.value - m_avg) > 2.2 * m_std:
                anomalies.append(
                    {
                        "reading_id": r.id,
                        "plant_id": r.plant_id,
                        "sensor_type": r.sensor_type,
                        "value": r.value,
                        "recorded_at": r.recorded_at.isoformat(),
                        "reason": f"Statistical deviation from farm mean ({m_avg:.1f}%)",
                    }
                )

    completed_irr = [i for i in irrigations if i.status == "completed"]
    total_water_ml = sum((i.water_amount_ml or 0.0) for i in completed_irr)

    predictor = RuleBasedBaselinePredictor()
    forecasts = []
    for p in plants[:15]:
        fc = predictor.predict_plant_irrigation(
            plant=p,
            recent_moisture_readings=by_plant_moisture.get(p.id, [])[-6:],
            settings=settings,
        )
        forecasts.append(
            {
                "plant_id": fc.plant_id,
                "plant_code": fc.plant_code,
                "predicted_hours_until_needed": fc.predicted_hours_until_needed,
                "confidence": fc.confidence,
                "method": fc.method,
                "recommendation": fc.recommendation,
                "safety_note": fc.safety_note,
            }
        )

    return {
        "farm_id": farm.id,
        "farm_name": farm.name,
        "is_demo": farm.is_demo,
        "window_days": days,
        "averages": {
            "soil_moisture": round(mean(by_type["soil_moisture"]), 2) if by_type["soil_moisture"] else None,
            "soil_temperature": round(mean(by_type["soil_temperature"]), 2) if by_type["soil_temperature"] else None,
            "soil_salinity": round(mean(by_type["soil_salinity"]), 2) if by_type["soil_salinity"] else None,
        },
        "water_consumption": {
            "total_liters": round(total_water_ml / 1000.0, 3),
            "irrigation_count": len(completed_irr),
            "failed_count": len([i for i in irrigations if i.status in ("failed", "aborted")]),
            "irrigation_frequency_per_day": round(len(completed_irr) / max(1, days), 2),
        },
        "anomalies": anomalies[:20],
        "forecasts": forecasts,
        "ai_module_status": {
            "mode": "rule_based_statistics",
            "ml_ready": True,
            "description": "Modular IrrigationPredictorInterface active. External ML models can be plugged in without altering safety controllers.",
        },
    }
