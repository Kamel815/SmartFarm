#pragma once

#include <Arduino.h>

// =============================================================================
// Local ESP32 Autonomous Safety Controller
// Retains critical safety constraints even if WiFi, MQTT, or backend is offline.
// =============================================================================

struct SafetyConfig {
  float moistureThreshold = 35.0f;
  float targetMoisture = 60.0f;
  float hysteresisBuffer = 4.0f;
  float tankEmptyThreshold = 8.0f;
  float obstacleStopDistanceCm = 20.0f;
  unsigned long obstacleTimeoutMs = 15000UL;     // Pause mission if obstacle persists >= 15s
  unsigned long maxPumpRuntimeMs = 30000UL;      // 30s hard local cap
  unsigned long commandTimeoutMs = 3000UL;       // Manual commands expire after 3s
  unsigned long commLossTimeoutMs = 15000UL;     // Stop motors on 15s comm loss
  float calibratedPumpFlowMlPerSec = 8.33f;
};

class SafetyController {
 public:
  bool emergencyStopped = false;
  bool pumpActive = false;
  unsigned long pumpStartedAtMs = 0;
  unsigned long lastValidCommandMs = 0;
  unsigned long lastServerHeartbeatMs = 0;

  bool canActivatePump(float tankLevelPct, const SafetyConfig& cfg) const {
    if (emergencyStopped) return false;
    if (tankLevelPct <= cfg.tankEmptyThreshold) return false;
    return true;
  }

  bool shouldIrrigateWithHysteresis(float moisturePct, bool recentlyIrrigated, const SafetyConfig& cfg) const {
    float effectiveTrigger = cfg.moistureThreshold;
    if (recentlyIrrigated) {
      effectiveTrigger = max(0.0f, cfg.moistureThreshold - cfg.hysteresisBuffer);
    }
    return moisturePct < effectiveTrigger;
  }

  bool isPumpOvertime(unsigned long nowMs, const SafetyConfig& cfg) const {
    return pumpActive && (nowMs - pumpStartedAtMs >= cfg.maxPumpRuntimeMs);
  }

  bool isManualCommandExpired(unsigned long nowMs, const SafetyConfig& cfg) const {
    return (nowMs - lastValidCommandMs) > cfg.commandTimeoutMs;
  }

  bool isObstacleTooClose(float leftCm, float rightCm, const SafetyConfig& cfg) const {
    if (leftCm > 0.0f && leftCm <= cfg.obstacleStopDistanceCm) return true;
    if (rightCm > 0.0f && rightCm <= cfg.obstacleStopDistanceCm) return true;
    return false;
  }

  bool validateAndApplySettings(
      SafetyConfig& cfg,
      float newMoistureMin,
      float newTargetMoisture,
      float newHysteresis,
      unsigned long newMaxPumpSec,
      float newTankEmpty,
      float newObstacleCm,
      unsigned long newObstacleTimeoutSec) const {
    if (newMoistureMin < 0.0f || newMoistureMin > 100.0f) return false;
    if (newTargetMoisture < 0.0f || newTargetMoisture > 100.0f) return false;
    if (newTargetMoisture < newMoistureMin) return false;
    if (newHysteresis < 0.0f || newHysteresis > 25.0f) return false;
    if (newMaxPumpSec < 1UL || newMaxPumpSec > 600UL) return false;
    if (newTankEmpty < 0.0f || newTankEmpty > 100.0f) return false;
    if (newObstacleCm < 2.0f || newObstacleCm > 400.0f) return false;
    if (newObstacleTimeoutSec < 3UL || newObstacleTimeoutSec > 300UL) return false;

    cfg.moistureThreshold = newMoistureMin;
    cfg.targetMoisture = newTargetMoisture;
    cfg.hysteresisBuffer = newHysteresis;
    cfg.maxPumpRuntimeMs = newMaxPumpSec * 1000UL;
    cfg.tankEmptyThreshold = newTankEmpty;
    cfg.obstacleStopDistanceCm = newObstacleCm;
    cfg.obstacleTimeoutMs = newObstacleTimeoutSec * 1000UL;
    return true;
  }
};
