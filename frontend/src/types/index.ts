export interface User {
  id: number;
  name: string;
  email: string;
  role: string;
  preferred_language: "en" | "ar";
  created_at: string;
}

export interface FarmSettings {
  id: number;
  farm_id: number;
  moisture_threshold: number;
  target_moisture: number;
  hysteresis_buffer: number;
  max_pump_runtime: number;
  max_water_per_operation_ml: number | null;
  delay_between_irrigations_sec: number;
  safety_timeout_sec: number;
  pump_flow_rate_ml_per_sec: number;
  flow_sensor_installed: boolean;
  salinity_warning_threshold: number | null;
  temp_min_threshold: number | null;
  temp_max_threshold: number | null;
  tank_low_threshold: number;
  tank_empty_threshold: number;
  obstacle_stop_distance_cm: number;
  irrigation_safety_settings: Record<string, unknown>;
  route_config: Record<string, unknown> | null;
}

export interface Farm {
  id: number;
  user_id: number;
  name: string;
  description: string | null;
  total_plants: number;
  plant_type: string;
  soil_type: string;
  farm_area_sqm: number | null;
  is_demo: boolean;
  created_at: string;
  settings: FarmSettings | null;
}

export type PlantStatus =
  | "healthy"
  | "needs_water"
  | "irrigated"
  | "critical"
  | "not_inspected"
  | "sensor_unavailable";

export interface Plant {
  id: number;
  farm_id: number;
  plant_code: string;
  name: string;
  plant_type: string;
  row_number: number | null;
  column_number: number | null;
  route_order: number;
  coordinates: Record<string, unknown> | null;
  moisture_threshold: number | null;
  target_moisture: number | null;
  salinity_warning_threshold: number | null;
  temp_min: number | null;
  temp_max: number | null;
  current_status: PlantStatus;
  last_inspected_at: string | null;
  last_irrigated_at: string | null;
  notes: string | null;
  created_at: string;
  latest_moisture: number | null;
  latest_temperature: number | null;
  latest_salinity: number | null;
}

export interface Sensor {
  id: number;
  robot_id: number;
  sensor_code: string;
  sensor_type: string;
  sensor_name: string;
  hardware_model: string;
  unit: string;
  is_available: boolean;
  is_optional: boolean;
  connection_status: "connected" | "not_connected" | "error";
  last_reading_value: number | null;
  last_reading_at: string | null;
  configuration: Record<string, unknown> | null;
  status_classification: string | null;
}

export interface SensorReading {
  id: number;
  plant_id: number | null;
  plant_code: string | null;
  robot_id: number;
  sensor_id: number | null;
  sensor_type: string;
  value: number;
  unit: string;
  status_classification: string;
  is_demo: boolean;
  recorded_at: string;
}

export interface Robot {
  id: number;
  farm_id: number | null;
  user_id: number;
  robot_code: string;
  name: string;
  connection_status: "online" | "offline";
  operation_mode: "AUTO" | "MANUAL";
  operating_state: string;
  hardware_mode: "demo" | "real";
  current_plant_id: number | null;
  current_plant_code: string | null;
  battery_level: number | null;
  pump_active: boolean;
  water_tank_level: number | null;
  device_token_hint: string;
  pin_config: Record<string, unknown>;
  last_seen: string | null;
  is_demo: boolean;
  created_at: string;
}

export interface RobotCommand {
  id: number;
  robot_id: number;
  command_id: string;
  command: string;
  mode: string;
  expires_in_seconds: number;
  issued_at: string;
  expires_at: string;
  executed_at: string | null;
  status: string;
  error_message: string | null;
  is_demo: boolean;
}

export interface RobotEvent {
  id: number;
  robot_id: number;
  farm_id: number | null;
  plant_id: number | null;
  event_type: string;
  description: string;
  severity: "info" | "warning" | "critical";
  is_demo: boolean;
  created_at: string;
}

export interface IrrigationEvent {
  id: number;
  plant_id: number;
  plant_code: string | null;
  robot_id: number;
  farm_id: number;
  started_at: string;
  completed_at: string | null;
  duration_seconds: number;
  water_amount_ml: number | null;
  water_amount_type: "measured" | "estimated" | "unavailable";
  moisture_before: number | null;
  moisture_after: number | null;
  tank_level_before: number | null;
  status: "started" | "completed" | "failed" | "aborted";
  failure_reason: string | null;
  is_demo: boolean;
}

export interface NotificationItem {
  id: number;
  user_id: number;
  farm_id: number | null;
  robot_id: number | null;
  plant_id: number | null;
  category: "agricultural" | "hardware" | "system";
  title: string;
  message: string;
  severity: "info" | "warning" | "critical";
  is_read: boolean;
  is_demo: boolean;
  created_at: string;
}

export interface LiveSensorSummary {
  value: number | null;
  latest_value?: number | null;
  unit: string;
  status: string;
  health: "healthy" | "warning" | "critical" | "unavailable";
  last_updated: string | null;
  available: boolean;
}
