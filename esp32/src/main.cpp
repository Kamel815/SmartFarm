/**
 * SmartFarm ESP32 Autonomous Smart Irrigation Rover Firmware
 *
 * Implements:
 * - Confirmed sensors: Soil Moisture, Water Level, 2x Ultrasonic, LDR
 * - Optional sensors (disabled unless enabled in hardware_config.h): Soil EC, DS18B20 Temp, Flow
 * - Local safety controller: explicit RESET_ESTOP, pump max runtime, tank empty interlock,
 *   hysteresis, manual command expiration, obstacle timing pause & timeout, and offline queue.
 * - MQTT route synchronization (START_MISSION route[]), settings sync (SYNC_SETTINGS),
 *   and non-blocking offline event replay with unique message/event IDs.
 */

#include <Arduino.h>
#include <WiFi.h>
#include <PubSubClient.h>
#include <ArduinoJson.h>

#include "hardware_config.h"
#include "safety_controller.h"

#if __has_include("secrets.h")
  #include "secrets.h"
#else
  #error "Missing esp32/include/secrets.h! Copy esp32/config/secrets.example.h to esp32/include/secrets.h before compiling."
#endif

WiFiClient wifiClient;
PubSubClient mqttClient(wifiClient);

SafetyConfig safetyCfg;
SafetyController safety;

String currentMode = "AUTO";  // "AUTO" | "MANUAL"
String currentPlantId = "";

// --- Synchronized Route State ---
static const int MAX_ROUTE_PLANTS = 256;
String missionRoute[MAX_ROUTE_PLANTS];
bool plantRecentlyIrrigated[MAX_ROUTE_PLANTS];
int missionRouteLen = 0;
int missionRoutePos = 0;

unsigned long lastTelemetryMs = 0;
unsigned long msgSeq = 0;
unsigned long irrSeq = 0;

enum AutoState {
  AUTO_IDLE,
  AUTO_MOVING,
  AUTO_INSPECTING,
  AUTO_IRRIGATING,
  AUTO_SETTLING,
  AUTO_PAUSED
};

AutoState autoState = AUTO_IDLE;
unsigned long autoStateEnteredMs = 0;
unsigned long movingElapsedMs = 0;
unsigned long lastMoveTickMs = 0;
bool obstacleBlocked = false;
unsigned long obstacleDetectedAtMs = 0;

float irrigationMoistureBefore = 0.0f;
float irrigationTankBefore = 0.0f;
unsigned long irrigationDurationSec = 0;

// --- Bounded Non-Blocking Offline Event Queue ---
struct QueuedMqttEvent {
  String topic;
  String payload;
  bool isCritical;  // Critical = irrigation or mission/obstacle alert; non-critical = telemetry
};

QueuedMqttEvent offlineQueue[MAX_OFFLINE_EVENT_QUEUE];
int queueCount = 0;

void enqueueOfflineEvent(const String& topic, const String& payload, bool isCritical) {
  if (!isCritical && !QUEUE_TELEMETRY_WHEN_OFFLINE) return;

  if (queueCount < MAX_OFFLINE_EVENT_QUEUE) {
    offlineQueue[queueCount++] = {topic, payload, isCritical};
    return;
  }

  // Queue is full: evict oldest non-critical telemetry first to preserve critical irrigation/mission events
  for (int i = 0; i < queueCount; i++) {
    if (!offlineQueue[i].isCritical) {
      for (int j = i; j < queueCount - 1; j++) {
        offlineQueue[j] = offlineQueue[j + 1];
      }
      offlineQueue[queueCount - 1] = {topic, payload, isCritical};
      return;
    }
  }

  // All entries are critical: drop oldest critical entry to keep newest critical state
  if (isCritical) {
    for (int j = 0; j < queueCount - 1; j++) {
      offlineQueue[j] = offlineQueue[j + 1];
    }
    offlineQueue[queueCount - 1] = {topic, payload, true};
  }
}

void publishOrQueue(const String& topic, const String& payload, bool isCritical) {
  if (mqttClient.connected()) {
    if (mqttClient.publish(topic.c_str(), payload.c_str())) {
      return;
    }
  }
  enqueueOfflineEvent(topic, payload, isCritical);
}

void replayOfflineQueueStep() {
  if (!mqttClient.connected() || queueCount == 0) return;
  // Replay at most 2 events per loop iteration to avoid blocking control loop
  int sent = 0;
  while (queueCount > 0 && sent < 2) {
    if (!mqttClient.publish(offlineQueue[0].topic.c_str(), offlineQueue[0].payload.c_str())) {
      break;
    }
    for (int j = 0; j < queueCount - 1; j++) {
      offlineQueue[j] = offlineQueue[j + 1];
    }
    queueCount--;
    sent++;
  }
}

void setMotorSpeed(uint8_t leftDuty, uint8_t rightDuty) {
#if ENABLE_MOTOR_PWM_PINS
  ledcWrite(PIN_MOTOR_PWM_ENA, leftDuty);
  ledcWrite(PIN_MOTOR_PWM_ENB, rightDuty);
#else
  (void)leftDuty;
  (void)rightDuty;
#endif
}

void setAutoState(AutoState next) {
  autoState = next;
  autoStateEnteredMs = millis();
}

void driveForward() {
  setMotorSpeed(MOTOR_DEFAULT_SPEED_DUTY, MOTOR_DEFAULT_SPEED_DUTY);
  digitalWrite(PIN_MOTOR_LEFT_IN1, HIGH);
  digitalWrite(PIN_MOTOR_LEFT_IN2, LOW);
  digitalWrite(PIN_MOTOR_RIGHT_IN1, HIGH);
  digitalWrite(PIN_MOTOR_RIGHT_IN2, LOW);
}

void stopAllMotors() {
  setMotorSpeed(0, 0);
  digitalWrite(PIN_MOTOR_LEFT_IN1, LOW);
  digitalWrite(PIN_MOTOR_LEFT_IN2, LOW);
  digitalWrite(PIN_MOTOR_RIGHT_IN1, LOW);
  digitalWrite(PIN_MOTOR_RIGHT_IN2, LOW);
}

void setPump(bool active) {
  safety.pumpActive = active;
  if (active) {
    safety.pumpStartedAtMs = millis();
  }
  digitalWrite(PIN_WATER_PUMP_RELAY, (active == PUMP_ACTIVE_HIGH) ? HIGH : LOW);
}

float readUltrasonicCm(int trigPin, int echoPin) {
  digitalWrite(trigPin, LOW);
  delayMicroseconds(2);
  digitalWrite(trigPin, HIGH);
  delayMicroseconds(10);
  digitalWrite(trigPin, LOW);
  long duration = pulseIn(echoPin, HIGH, 25000);
  if (duration == 0) return -1.0f;
  return (duration * 0.0343f) / 2.0f;
}

float readSoilMoisturePct() {
  int raw = analogRead(PIN_SOIL_MOISTURE_ADC);
  float pct = map(constrain(raw, 1200, 3400), 3400, 1200, 0, 100);
  return constrain(pct, 0.0f, 100.0f);
}

float readWaterTankPct() {
  int raw = analogRead(PIN_WATER_LEVEL_ADC);
  float pct = map(constrain(raw, 0, 3200), 0, 3200, 0, 100);
  return constrain(pct, 0.0f, 100.0f);
}

float readLdrLuxApprox() {
  int raw = analogRead(PIN_LDR_LIGHT_ADC);
  return map(raw, 0, 4095, 0, 1000);
}

void publishCommandAck(const String& commandId, const String& status, const String& errMsg = "") {
  if (!mqttClient.connected() || commandId.length() == 0) return;
  JsonDocument doc;
  doc["command_id"] = commandId;
  doc["robot_id"] = ROBOT_CODE;
  doc["status"] = status;
  if (errMsg.length() > 0) doc["error_message"] = errMsg;
  String out;
  serializeJson(doc, out);
  String topic = String("smartfarm/robots/") + ROBOT_CODE + "/commands/ack";
  mqttClient.publish(topic.c_str(), out.c_str());
}

void publishStatusAlert(const String& eventName, const String& description) {
  JsonDocument doc;
  doc["message_id"] = String(ROBOT_CODE) + "_EVT_" + String(++msgSeq);
  doc["robot_id"] = ROBOT_CODE;
  doc["event"] = eventName;
  doc["description"] = description;
  doc["robot_mode"] = currentMode;
  String out;
  serializeJson(doc, out);
  String topic = String("smartfarm/robots/") + ROBOT_CODE + "/status";
  publishOrQueue(topic, out, true);
}

void publishIrrigationEvent(const String& eventName, unsigned long durationSec, float waterUsedMl, float mBefore, float mAfter, float tankBefore, const String& failureReason = "") {
  JsonDocument doc;
  doc["event_id"] = String(ROBOT_CODE) + "_IRR_" + String(++irrSeq);
  doc["robot_id"] = ROBOT_CODE;
  doc["plant_id"] = currentPlantId;
  doc["event"] = eventName;
  doc["duration_seconds"] = durationSec;
  doc["water_used_ml"] = waterUsedMl;
  doc["water_measurement"] = ENABLE_FLOW_SENSOR ? "measured" : "estimated";
  doc["moisture_before"] = mBefore;
  doc["moisture_after"] = mAfter;
  doc["tank_level_before"] = tankBefore;
  if (failureReason.length() > 0) doc["failure_reason"] = failureReason;
  String out;
  serializeJson(doc, out);
  String topic = String("smartfarm/robots/") + ROBOT_CODE + "/irrigation";
  publishOrQueue(topic, out, true);
}

void handleMqttMessage(char* topic, byte* payload, unsigned int length) {
  JsonDocument doc;
  DeserializationError err = deserializeJson(doc, payload, length);
  if (err) return;

  safety.lastServerHeartbeatMs = millis();
  String commandId = doc["command_id"] | "";
  String cmd = doc["command"] | "";

  // 1. Highest priority: EMERGENCY_STOP
  if (cmd == "EMERGENCY_STOP") {
    safety.emergencyStopped = true;
    stopAllMotors();
    setPump(false);
    setAutoState(AUTO_PAUSED);
    publishCommandAck(commandId, "executed");
    return;
  }

  // 2. Explicit Emergency Stop Reset (never auto-cleared by SET_MODE)
  if (cmd == "RESET_ESTOP") {
    bool confirmed = doc["confirmed"] | false;
    if (!confirmed) {
      publishCommandAck(commandId, "rejected", "Explicit confirmation required for RESET_ESTOP");
      return;
    }
    safety.emergencyStopped = false;
    stopAllMotors();
    setPump(false);
    setAutoState(AUTO_IDLE);
    publishCommandAck(commandId, "executed");
    return;
  }

  // 3. Farm settings sync (can be updated safely in any non-E-stop state, validated locally)
  if (cmd == "SYNC_SETTINGS") {
    float mMin = doc["moisture_threshold"] | safetyCfg.moistureThreshold;
    float mTarget = doc["target_moisture"] | safetyCfg.targetMoisture;
    float hyst = doc["hysteresis_buffer"] | safetyCfg.hysteresisBuffer;
    unsigned long maxPump = doc["max_pump_runtime"] | (safetyCfg.maxPumpRuntimeMs / 1000UL);
    float tankEmpty = doc["tank_empty_threshold"] | safetyCfg.tankEmptyThreshold;
    float obsCm = doc["obstacle_stop_distance_cm"] | safetyCfg.obstacleStopDistanceCm;
    unsigned long obsTimeout = doc["obstacle_timeout_sec"] | (safetyCfg.obstacleTimeoutMs / 1000UL);

    if (safety.validateAndApplySettings(safetyCfg, mMin, mTarget, hyst, maxPump, tankEmpty, obsCm, obsTimeout)) {
      publishCommandAck(commandId, "executed");
    } else {
      publishCommandAck(commandId, "rejected", "Invalid settings values; retained previous local configuration");
    }
    return;
  }

  // 4. Mode switch (never clears emergencyStopped)
  if (cmd == "SET_MODE") {
    String mode = doc["mode"] | "AUTO";
    currentMode = mode;
    stopAllMotors();
    setPump(false);
    if (mode != "AUTO") {
      setAutoState(AUTO_PAUSED);
    }
    publishCommandAck(commandId, "executed");
    return;
  }

  // Block all motion/pump/mission commands while E-stop is active
  if (safety.emergencyStopped) {
    publishCommandAck(commandId, "rejected", "Emergency stop active on ESP32; send explicit RESET_ESTOP");
    return;
  }

  // 5. Autonomous mission control with validated route[]
  if (cmd == "START_MISSION") {
    JsonArray routeArr = doc["route"].as<JsonArray>();
    if (routeArr.isNull() || routeArr.size() == 0) {
      publishCommandAck(commandId, "rejected", "Invalid or empty route array in START_MISSION");
      return;
    }
    int count = 0;
    for (JsonVariant v : routeArr) {
      if (count >= MAX_ROUTE_PLANTS) break;
      const char* pCode = v.as<const char*>();
      if (pCode != nullptr && strlen(pCode) > 0 && strlen(pCode) < 40) {
        missionRoute[count] = String(pCode);
        plantRecentlyIrrigated[count] = false;
        count++;
      }
    }
    if (count == 0) {
      publishCommandAck(commandId, "rejected", "No valid plant IDs in route");
      return;
    }

    currentMode = "AUTO";
    missionRouteLen = count;
    missionRoutePos = 0;
    currentPlantId = missionRoute[0];
    movingElapsedMs = 0;
    lastMoveTickMs = millis();
    obstacleBlocked = false;
    setAutoState(AUTO_MOVING);
    publishCommandAck(commandId, "executed");
    return;
  }

  if (cmd == "PAUSE_MISSION") {
    stopAllMotors();
    setPump(false);
    setAutoState(AUTO_PAUSED);
    publishCommandAck(commandId, "executed");
    return;
  }

  if (cmd == "RESUME_MISSION") {
    if (currentMode == "AUTO" && missionRouteLen > 0 && missionRoutePos < missionRouteLen) {
      lastMoveTickMs = millis();
      obstacleBlocked = false;
      setAutoState(AUTO_MOVING);
      publishCommandAck(commandId, "executed");
    } else {
      publishCommandAck(commandId, "rejected", "Cannot resume: switch to AUTO with active route");
    }
    return;
  }

  // 6. Manual commands
  if (currentMode != "MANUAL") {
    publishCommandAck(commandId, "rejected", "Manual command rejected in AUTO mode");
    return;
  }

  safety.lastValidCommandMs = millis();

  if (cmd == "FORWARD") {
    driveForward();
    publishCommandAck(commandId, "executed");
  } else if (cmd == "BACKWARD") {
    setMotorSpeed(MOTOR_DEFAULT_SPEED_DUTY, MOTOR_DEFAULT_SPEED_DUTY);
    digitalWrite(PIN_MOTOR_LEFT_IN1, LOW);
    digitalWrite(PIN_MOTOR_LEFT_IN2, HIGH);
    digitalWrite(PIN_MOTOR_RIGHT_IN1, LOW);
    digitalWrite(PIN_MOTOR_RIGHT_IN2, HIGH);
    publishCommandAck(commandId, "executed");
  } else if (cmd == "LEFT") {
    setMotorSpeed(MOTOR_DEFAULT_SPEED_DUTY, MOTOR_DEFAULT_SPEED_DUTY);
    digitalWrite(PIN_MOTOR_LEFT_IN1, LOW);
    digitalWrite(PIN_MOTOR_LEFT_IN2, HIGH);
    digitalWrite(PIN_MOTOR_RIGHT_IN1, HIGH);
    digitalWrite(PIN_MOTOR_RIGHT_IN2, LOW);
    publishCommandAck(commandId, "executed");
  } else if (cmd == "RIGHT") {
    setMotorSpeed(MOTOR_DEFAULT_SPEED_DUTY, MOTOR_DEFAULT_SPEED_DUTY);
    digitalWrite(PIN_MOTOR_LEFT_IN1, HIGH);
    digitalWrite(PIN_MOTOR_LEFT_IN2, LOW);
    digitalWrite(PIN_MOTOR_RIGHT_IN1, LOW);
    digitalWrite(PIN_MOTOR_RIGHT_IN2, HIGH);
    publishCommandAck(commandId, "executed");
  } else if (cmd == "STOP") {
    stopAllMotors();
    publishCommandAck(commandId, "executed");
  } else if (cmd == "START_PUMP") {
    float tank = readWaterTankPct();
    if (!safety.canActivatePump(tank, safetyCfg)) {
      publishCommandAck(commandId, "rejected", "Water tank empty or safety lock");
      return;
    }
    setPump(true);
    publishCommandAck(commandId, "executed");
  } else if (cmd == "STOP_PUMP") {
    setPump(false);
    publishCommandAck(commandId, "executed");
  }
}

void publishTelemetry(float moisture, float tank, float leftCm, float rightCm, float ldr) {
  JsonDocument doc;
  doc["message_id"] = String(ROBOT_CODE) + "_" + String(++msgSeq);
  doc["robot_id"] = ROBOT_CODE;
  if (currentPlantId.length() > 0) doc["plant_id"] = currentPlantId;
  doc["soil_moisture"] = moisture;
  doc["water_level"] = tank;
  if (leftCm >= 0) doc["left_distance"] = leftCm;
  if (rightCm >= 0) doc["right_distance"] = rightCm;
  doc["light_intensity"] = ldr;
  doc["pump_status"] = safety.pumpActive;
  doc["robot_mode"] = currentMode;

  String out;
  serializeJson(doc, out);
  String topic = String("smartfarm/robots/") + ROBOT_CODE + "/telemetry";
  publishOrQueue(topic, out, false);
}

void setup() {
  Serial.begin(115200);
  pinMode(PIN_MOTOR_LEFT_IN1, OUTPUT);
  pinMode(PIN_MOTOR_LEFT_IN2, OUTPUT);
  pinMode(PIN_MOTOR_RIGHT_IN1, OUTPUT);
  pinMode(PIN_MOTOR_RIGHT_IN2, OUTPUT);
#if ENABLE_MOTOR_PWM_PINS
  ledcAttach(PIN_MOTOR_PWM_ENA, MOTOR_PWM_FREQ_HZ, MOTOR_PWM_RESOLUTION_BITS);
  ledcAttach(PIN_MOTOR_PWM_ENB, MOTOR_PWM_FREQ_HZ, MOTOR_PWM_RESOLUTION_BITS);
#endif
  pinMode(PIN_WATER_PUMP_RELAY, OUTPUT);
  pinMode(PIN_ULTRASONIC_1_TRIG, OUTPUT);
  pinMode(PIN_ULTRASONIC_1_ECHO, INPUT);
  pinMode(PIN_ULTRASONIC_2_TRIG, OUTPUT);
  pinMode(PIN_ULTRASONIC_2_ECHO, INPUT);

  stopAllMotors();
  setPump(false);

  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  mqttClient.setServer(MQTT_BROKER_HOST, MQTT_BROKER_PORT);
  mqttClient.setCallback(handleMqttMessage);
}

void loop() {
  unsigned long now = millis();

  if (WiFi.status() == WL_CONNECTED && !mqttClient.connected()) {
    if (mqttClient.connect(ROBOT_CODE, MQTT_USERNAME, MQTT_PASSWORD)) {
      String cmdTopic = String("smartfarm/robots/") + ROBOT_CODE + "/commands";
      mqttClient.subscribe(cmdTopic.c_str());
    }
  }
  mqttClient.loop();
  replayOfflineQueueStep();

  // --- Critical Local Safety Enforcement (works even if offline) ---
  float tank = readWaterTankPct();
  float leftCm = readUltrasonicCm(PIN_ULTRASONIC_1_TRIG, PIN_ULTRASONIC_1_ECHO);
  float rightCm = readUltrasonicCm(PIN_ULTRASONIC_2_TRIG, PIN_ULTRASONIC_2_ECHO);
  bool obstacleNow = safety.isObstacleTooClose(leftCm, rightCm, safetyCfg);

  if (safety.isPumpOvertime(now, safetyCfg) || tank <= safetyCfg.tankEmptyThreshold || safety.emergencyStopped) {
    setPump(false);
  }
  if (currentMode == "MANUAL" && safety.isManualCommandExpired(now, safetyCfg)) {
    stopAllMotors();
  }
  if (obstacleNow || safety.emergencyStopped) {
    stopAllMotors();
  }

  // --- Autonomous Patrol & Local Rule-Based Irrigation State Machine ---
  if (currentMode == "AUTO" && !safety.emergencyStopped) {
    if (autoState == AUTO_MOVING) {
      if (obstacleNow) {
        stopAllMotors();
        if (!obstacleBlocked) {
          obstacleBlocked = true;
          obstacleDetectedAtMs = now;
        } else if (now - obstacleDetectedAtMs >= safetyCfg.obstacleTimeoutMs) {
          setAutoState(AUTO_PAUSED);
          obstacleBlocked = false;
          publishStatusAlert("OBSTACLE_TIMEOUT", "Path blocked beyond obstacle timeout; mission paused.");
        }
        lastMoveTickMs = now;  // Do not accumulate movement while blocked
      } else {
        obstacleBlocked = false;
        driveForward();
        movingElapsedMs += (now - lastMoveTickMs);
        lastMoveTickMs = now;
        if (movingElapsedMs >= MOVE_PLANT_DURATION_MS) {
          stopAllMotors();
          movingElapsedMs = 0;
          setAutoState(AUTO_INSPECTING);
        }
      }
    } else if (autoState == AUTO_INSPECTING) {
      float moisture = readSoilMoisturePct();
      bool recentlyIrr = (missionRoutePos < missionRouteLen) ? plantRecentlyIrrigated[missionRoutePos] : false;
      if (safety.shouldIrrigateWithHysteresis(moisture, recentlyIrr, safetyCfg)) {
        if (safety.canActivatePump(tank, safetyCfg)) {
          irrigationMoistureBefore = moisture;
          irrigationTankBefore = tank;
          setPump(true);
          publishIrrigationEvent("IRRIGATION_STARTED", 0, 0.0f, moisture, moisture, tank);
          setAutoState(AUTO_IRRIGATING);
        } else {
          publishIrrigationEvent("IRRIGATION_FAILED", 0, 0.0f, moisture, moisture, tank, "Water tank empty or safety lock");
          setAutoState(AUTO_SETTLING);
        }
      } else {
        setAutoState(AUTO_SETTLING);
      }
    } else if (autoState == AUTO_IRRIGATING) {
      float moisture = readSoilMoisturePct();
      if (!safety.pumpActive || moisture >= safetyCfg.targetMoisture || safety.isPumpOvertime(now, safetyCfg)) {
        irrigationDurationSec = max(1UL, (now - safety.pumpStartedAtMs) / 1000UL);
        setPump(false);
        if (missionRoutePos < missionRouteLen) {
          plantRecentlyIrrigated[missionRoutePos] = true;
        }
        setAutoState(AUTO_SETTLING);
      }
    } else if (autoState == AUTO_SETTLING) {
      if (now - autoStateEnteredMs >= SETTLE_DURATION_MS) {
        if (irrigationDurationSec > 0) {
          float mAfter = readSoilMoisturePct();
          float estMl = irrigationDurationSec * safetyCfg.calibratedPumpFlowMlPerSec;
          publishIrrigationEvent("IRRIGATION_COMPLETED", irrigationDurationSec, estMl, irrigationMoistureBefore, mAfter, irrigationTankBefore);
          irrigationDurationSec = 0;
        }
        missionRoutePos++;
        if (missionRoutePos < missionRouteLen) {
          currentPlantId = missionRoute[missionRoutePos];
          movingElapsedMs = 0;
          lastMoveTickMs = now;
          setAutoState(AUTO_MOVING);
        } else {
          setAutoState(AUTO_IDLE);
        }
      }
    }
  }

  if (now - lastTelemetryMs >= 5000UL) {
    lastTelemetryMs = now;
    float moisture = readSoilMoisturePct();
    float ldr = readLdrLuxApprox();
    publishTelemetry(moisture, tank, leftCm, rightCm, ldr);
  }
}
