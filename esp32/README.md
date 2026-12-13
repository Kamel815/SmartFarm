# SmartFarm ESP32 Firmware

## Hardware Inventory Mapping
- **Confirmed**:
  - ESP32 Dev Board
  - 2x Ultrasonic Sensors (`HC-SR04`) — use a 5V→3.3V voltage divider on ECHO pins
  - 1x Soil Moisture Sensor (ADC1 GPIO 34)
  - 1x Water Level Detector (ADC1 GPIO 35)
  - 1x LDR Light Sensor (ADC1 GPIO 32)
  - 1x Water Pump via Relay/MOSFET (GPIO 23)
  - DC Motors + Motor Driver (pins configurable in `include/hardware_config.h`)
  - 2x Servo Motors (pins configurable in `include/hardware_config.h`, mechanical purpose TBD)
- **Optional Future Hardware (Disabled by Default)**:
  - `ENABLE_SOIL_TEMP_DS18B20` (Waterproof DS18B20 probe)
  - `ENABLE_SOIL_EC_SENSOR` (Agricultural EC / Salinity sensor)
  - `ENABLE_FLOW_SENSOR` (Inline water flow sensor for measured mL consumption)

## Power & Wiring Safety Rules
1. **Never** power DC motors, water pumps, or servos directly from ESP32 GPIO or 3.3V pins.
2. Use separate regulated power supplies for the motor driver (`VMOT`), pump relay supply, and servo BEC (`5V/6V`).
3. Tie all grounds together (`Common GND`) between the ESP32, motor driver, pump driver, servo BEC, and sensors.
4. Keep `include/safety_controller.h` enabled so pump max runtime (`30s`), empty tank shutoff, obstacle stopping, and manual command timeouts run locally even if WiFi/MQTT disconnects.

## Building & Flashing (PlatformIO)
1. Copy `config/secrets.example.h` to `include/secrets.h` and update WiFi, MQTT broker IP, `ROBOT_CODE`, and `DEVICE_HTTP_TOKEN`.
   - `include/secrets.h` is excluded from Git via `.gitignore` and **must** exist before compiling (`main.cpp` enforces `#if __has_include("secrets.h")` and refuses to compile with template credentials).
   - Never put real credentials in `config/secrets.example.h`.
2. Update `include/hardware_config.h` once motor driver, PWM enable (`ENABLE_MOTOR_PWM_PINS`), and servo specifications are finalized.
3. Run:
   ```bash
   pio run -t upload
   pio device monitor -b 115200
   ```
