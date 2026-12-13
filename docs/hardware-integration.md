# SmartFarm Hardware Integration Guide

## Confirmed Hardware Inventory
- **Controller**: ESP32 Development Board + Breadboard + Jumper Wires (M-M, M-F, F-F) + Resistors
- **Confirmed Sensors**:
  - 2x Ultrasonic Sensors (`HC-SR04`) — requires 1kΩ/2kΩ voltage divider on ECHO (5V → 3.3V)
  - 1x Capacitive Soil Moisture Sensor (ADC1 GPIO 34)
  - 1x Water Level Detector (ADC1 GPIO 35)
  - 1x LDR Light Sensor (ADC1 GPIO 32)
- **Movement & Irrigation**:
  - DC Motors + Wheels + Chassis + Motor Driver (model TBD; pins configurable in `esp32/include/hardware_config.h`)
  - 1x Water Pump + Water Tube + Water Tank (driven via Relay or MOSFET, never directly from GPIO)
  - 2x Servo Motors (mechanical purpose configurable)

## Unconfirmed / Optional Hardware (Not Included Yet)
- **Soil EC / Salinity Sensor**: Marked `Not Connected` by default.
- **Soil Temperature Probe** (Recommended: Waterproof `DS18B20` on GPIO 4 with 4.7kΩ pull-up).
- **Water Flow Sensor** (Recommended: YF-S201 / Hall-effect flow meter for measured mL instead of estimated pump runtime × flow rate).
- **Battery Voltage Divider Monitor**: Optional; battery reads `Not Connected` until installed.

## Power & Electrical Safety Requirements
- Separate regulated power rails: Motor Driver `VMOT`, Pump Supply, Servo BEC (5V/6V), and ESP32 5V/3.3V regulator.
- **Common Ground (`GND`)** must connect ESP32 GND, Motor Driver GND, Pump Supply GND, Servo BEC GND, and Sensor GNDs.
- Verify stall currents and fuse protection before powering actuators.
