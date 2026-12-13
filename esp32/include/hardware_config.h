#pragma once

// =============================================================================
// SmartFarm ESP32 Hardware Pin Mapping (Configurable until final mechanical/electrical build)
// =============================================================================
// POWER SAFETY WARNING:
// - NEVER power DC motors, water pump, or servos directly from ESP32 GPIO pins.
// - Use dedicated external power rails (Motor Driver VMOT, Relay/MOSFET Pump Supply,
//   Regulated 5V/6V Servo BEC) with a shared COMMON GROUND (GND) to the ESP32.
// =============================================================================

// --- Confirmed Analog Sensors (ADC1 pins recommended while WiFi is active) ---
#define PIN_SOIL_MOISTURE_ADC 34
#define PIN_WATER_LEVEL_ADC   35
#define PIN_LDR_LIGHT_ADC     32

// --- Confirmed Ultrasonic Sensors (HC-SR04 with 5V->3.3V voltage divider on ECHO) ---
#define PIN_ULTRASONIC_1_TRIG 5
#define PIN_ULTRASONIC_1_ECHO 18
#define PIN_ULTRASONIC_2_TRIG 19
#define PIN_ULTRASONIC_2_ECHO 21

// --- Optional Unconfirmed Agricultural Sensors (disabled by default) ---
#define ENABLE_SOIL_TEMP_DS18B20 false
#define PIN_DS18B20_ONEWIRE      4

#define ENABLE_SOIL_EC_SENSOR    false
#define PIN_SOIL_EC_ADC          33

#define ENABLE_FLOW_SENSOR       false
#define PIN_FLOW_PULSE           22

// --- Water Pump Relay / MOSFET Driver ---
#define PIN_WATER_PUMP_RELAY     23
#define PUMP_ACTIVE_HIGH         true

// --- Motor Driver Pins (Model unconfirmed - configurable H-Bridge IN1..IN4 + PWM) ---
// NOTE: Keep ENABLE_MOTOR_PWM_PINS false until the actual motor driver model
// (e.g., L298N, TB6612FNG, IBT-2) and ENA/ENB wiring are physically confirmed.
#define ENABLE_MOTOR_PWM_PINS     false
#define PIN_MOTOR_LEFT_IN1        25
#define PIN_MOTOR_LEFT_IN2        26
#define PIN_MOTOR_RIGHT_IN1       27
#define PIN_MOTOR_RIGHT_IN2       14
#define PIN_MOTOR_PWM_ENA         12
#define PIN_MOTOR_PWM_ENB         15
#define MOTOR_PWM_FREQ_HZ         1000
#define MOTOR_PWM_RESOLUTION_BITS 8
#define MOTOR_DEFAULT_SPEED_DUTY  180

// --- Two Configurable Servo Motors (Purpose TBD in mechanical design) ---
#define PIN_SERVO_1_PWM          13
#define PIN_SERVO_2_PWM          16

// --- Autonomous Timing & Offline Queue Policy ---
#define MOVE_PLANT_DURATION_MS       3000UL
#define SETTLE_DURATION_MS           2000UL
#define MAX_OFFLINE_EVENT_QUEUE      24
#define QUEUE_TELEMETRY_WHEN_OFFLINE true
