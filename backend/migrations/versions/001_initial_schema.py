"""Initial SmartFarm schema.

Revision ID: 001_initial_schema
Revises:
Create Date: 2026-12-04 00:00:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "001_initial_schema"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("role", sa.String(length=40), nullable=False, server_default="farmer"),
        sa.Column("preferred_language", sa.String(length=10), nullable=False, server_default="en"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_users_email", "users", ["email"], unique=True)

    op.create_table(
        "farms",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("total_plants", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("plant_type", sa.String(length=120), nullable=False, server_default="Tomato"),
        sa.Column("soil_type", sa.String(length=80), nullable=False, server_default="loamy"),
        sa.Column("farm_area_sqm", sa.Float(), nullable=True),
        sa.Column("is_demo", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_farms_user_id", "farms", ["user_id"])

    op.create_table(
        "plants",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("farm_id", sa.Integer(), sa.ForeignKey("farms.id", ondelete="CASCADE"), nullable=False),
        sa.Column("plant_code", sa.String(length=40), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("plant_type", sa.String(length=120), nullable=False, server_default="Tomato"),
        sa.Column("row_number", sa.Integer(), nullable=True),
        sa.Column("column_number", sa.Integer(), nullable=True),
        sa.Column("route_order", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("coordinates", sa.JSON(), nullable=True),
        sa.Column("moisture_threshold", sa.Float(), nullable=True),
        sa.Column("target_moisture", sa.Float(), nullable=True),
        sa.Column("salinity_warning_threshold", sa.Float(), nullable=True),
        sa.Column("temp_min", sa.Float(), nullable=True),
        sa.Column("temp_max", sa.Float(), nullable=True),
        sa.Column("current_status", sa.String(length=30), nullable=False, server_default="not_inspected"),
        sa.Column("last_inspected_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_irrigated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("farm_id", "plant_code", name="uq_farm_plant_code"),
    )
    op.create_index("ix_plants_farm_id", "plants", ["farm_id"])
    op.create_index("ix_plants_plant_code", "plants", ["plant_code"])
    op.create_index("ix_plants_route_order", "plants", ["route_order"])
    op.create_index("ix_plants_current_status", "plants", ["current_status"])

    op.create_table(
        "farm_settings",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("farm_id", sa.Integer(), sa.ForeignKey("farms.id", ondelete="CASCADE"), nullable=False, unique=True),
        sa.Column("moisture_threshold", sa.Float(), nullable=False, server_default="35.0"),
        sa.Column("target_moisture", sa.Float(), nullable=False, server_default="60.0"),
        sa.Column("hysteresis_buffer", sa.Float(), nullable=False, server_default="4.0"),
        sa.Column("max_pump_runtime", sa.Integer(), nullable=False, server_default="30"),
        sa.Column("max_water_per_operation_ml", sa.Float(), nullable=True),
        sa.Column("delay_between_irrigations_sec", sa.Integer(), nullable=False, server_default="15"),
        sa.Column("safety_timeout_sec", sa.Integer(), nullable=False, server_default="45"),
        sa.Column("pump_flow_rate_ml_per_sec", sa.Float(), nullable=False, server_default="8.33"),
        sa.Column("flow_sensor_installed", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("salinity_warning_threshold", sa.Float(), nullable=True),
        sa.Column("temp_min_threshold", sa.Float(), nullable=True),
        sa.Column("temp_max_threshold", sa.Float(), nullable=True),
        sa.Column("tank_low_threshold", sa.Float(), nullable=False, server_default="20.0"),
        sa.Column("tank_empty_threshold", sa.Float(), nullable=False, server_default="8.0"),
        sa.Column("obstacle_stop_distance_cm", sa.Float(), nullable=False, server_default="20.0"),
        sa.Column("irrigation_safety_settings", sa.JSON(), nullable=False),
        sa.Column("route_config", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "robots",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("farm_id", sa.Integer(), sa.ForeignKey("farms.id", ondelete="SET NULL"), nullable=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("robot_code", sa.String(length=64), nullable=False, unique=True),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("connection_status", sa.String(length=20), nullable=False, server_default="offline"),
        sa.Column("operation_mode", sa.String(length=20), nullable=False, server_default="AUTO"),
        sa.Column("operating_state", sa.String(length=30), nullable=False, server_default="idle"),
        sa.Column("hardware_mode", sa.String(length=20), nullable=False, server_default="demo"),
        sa.Column("current_plant_id", sa.Integer(), sa.ForeignKey("plants.id", ondelete="SET NULL"), nullable=True),
        sa.Column("battery_level", sa.Float(), nullable=True),
        sa.Column("pump_active", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("water_tank_level", sa.Float(), nullable=True),
        sa.Column("device_token_hash", sa.String(length=128), nullable=False),
        sa.Column("device_token_hint", sa.String(length=32), nullable=False),
        sa.Column("pin_config", sa.JSON(), nullable=False),
        sa.Column("last_seen", sa.DateTime(timezone=True), nullable=True),
        sa.Column("is_demo", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_robots_farm_id", "robots", ["farm_id"])
    op.create_index("ix_robots_user_id", "robots", ["user_id"])
    op.create_index("ix_robots_robot_code", "robots", ["robot_code"], unique=True)

    op.create_table(
        "sensors",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("robot_id", sa.Integer(), sa.ForeignKey("robots.id", ondelete="CASCADE"), nullable=False),
        sa.Column("sensor_code", sa.String(length=64), nullable=False),
        sa.Column("sensor_type", sa.String(length=40), nullable=False),
        sa.Column("sensor_name", sa.String(length=120), nullable=False),
        sa.Column("hardware_model", sa.String(length=120), nullable=False),
        sa.Column("unit", sa.String(length=20), nullable=False),
        sa.Column("is_available", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("is_optional", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("connection_status", sa.String(length=20), nullable=False, server_default="not_connected"),
        sa.Column("last_reading_value", sa.Float(), nullable=True),
        sa.Column("last_reading_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("configuration", sa.JSON(), nullable=True),
        sa.UniqueConstraint("robot_id", "sensor_code", name="uq_robot_sensor_code"),
    )
    op.create_index("ix_sensors_robot_id", "sensors", ["robot_id"])

    op.create_table(
        "sensor_readings",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("plant_id", sa.Integer(), sa.ForeignKey("plants.id", ondelete="SET NULL"), nullable=True),
        sa.Column("robot_id", sa.Integer(), sa.ForeignKey("robots.id", ondelete="CASCADE"), nullable=False),
        sa.Column("sensor_id", sa.Integer(), sa.ForeignKey("sensors.id", ondelete="SET NULL"), nullable=True),
        sa.Column("sensor_type", sa.String(length=40), nullable=False),
        sa.Column("value", sa.Float(), nullable=False),
        sa.Column("unit", sa.String(length=20), nullable=False),
        sa.Column("status_classification", sa.String(length=24), nullable=False, server_default="normal"),
        sa.Column("is_demo", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("message_id", sa.String(length=96), nullable=True, unique=True),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_sensor_readings_plant_id", "sensor_readings", ["plant_id"])
    op.create_index("ix_sensor_readings_robot_id", "sensor_readings", ["robot_id"])
    op.create_index("ix_sensor_readings_sensor_type", "sensor_readings", ["sensor_type"])
    op.create_index("ix_sensor_readings_recorded_at", "sensor_readings", ["recorded_at"])

    op.create_table(
        "irrigation_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("plant_id", sa.Integer(), sa.ForeignKey("plants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("robot_id", sa.Integer(), sa.ForeignKey("robots.id", ondelete="CASCADE"), nullable=False),
        sa.Column("farm_id", sa.Integer(), sa.ForeignKey("farms.id", ondelete="CASCADE"), nullable=False),
        sa.Column("event_uid", sa.String(length=80), nullable=True, unique=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("duration_seconds", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("water_amount_ml", sa.Float(), nullable=True),
        sa.Column("water_amount_type", sa.String(length=20), nullable=False, server_default="estimated"),
        sa.Column("moisture_before", sa.Float(), nullable=True),
        sa.Column("moisture_after", sa.Float(), nullable=True),
        sa.Column("tank_level_before", sa.Float(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="completed"),
        sa.Column("failure_reason", sa.Text(), nullable=True),
        sa.Column("is_demo", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )
    op.create_index("ix_irrigation_events_plant_id", "irrigation_events", ["plant_id"])
    op.create_index("ix_irrigation_events_farm_id", "irrigation_events", ["farm_id"])
    op.create_index("ix_irrigation_events_started_at", "irrigation_events", ["started_at"])

    op.create_table(
        "missions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("robot_id", sa.Integer(), sa.ForeignKey("robots.id", ondelete="CASCADE"), nullable=False),
        sa.Column("farm_id", sa.Integer(), sa.ForeignKey("farms.id", ondelete="CASCADE"), nullable=False),
        sa.Column("mission_name", sa.String(length=160), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="pending"),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("total_plants", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("inspected_plants", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("irrigated_plants", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("current_plant_index", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("route_plant_ids", sa.JSON(), nullable=True),
        sa.Column("is_demo", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )
    op.create_index("ix_missions_robot_id", "missions", ["robot_id"])
    op.create_index("ix_missions_farm_id", "missions", ["farm_id"])

    op.create_table(
        "robot_commands",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("robot_id", sa.Integer(), sa.ForeignKey("robots.id", ondelete="CASCADE"), nullable=False),
        sa.Column("command_id", sa.String(length=64), nullable=False, unique=True),
        sa.Column("command", sa.String(length=50), nullable=False),
        sa.Column("command_payload", sa.JSON(), nullable=True),
        sa.Column("mode", sa.String(length=20), nullable=False, server_default="MANUAL"),
        sa.Column("expires_in_seconds", sa.Integer(), nullable=False, server_default="3"),
        sa.Column("issued_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("executed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="pending"),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("is_demo", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )
    op.create_index("ix_robot_commands_robot_id", "robot_commands", ["robot_id"])

    op.create_table(
        "robot_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("robot_id", sa.Integer(), sa.ForeignKey("robots.id", ondelete="CASCADE"), nullable=False),
        sa.Column("farm_id", sa.Integer(), sa.ForeignKey("farms.id", ondelete="SET NULL"), nullable=True),
        sa.Column("plant_id", sa.Integer(), sa.ForeignKey("plants.id", ondelete="SET NULL"), nullable=True),
        sa.Column("event_type", sa.String(length=60), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("severity", sa.String(length=20), nullable=False, server_default="info"),
        sa.Column("is_demo", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_robot_events_robot_id", "robot_events", ["robot_id"])
    op.create_index("ix_robot_events_created_at", "robot_events", ["created_at"])

    op.create_table(
        "notifications",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("farm_id", sa.Integer(), sa.ForeignKey("farms.id", ondelete="SET NULL"), nullable=True),
        sa.Column("robot_id", sa.Integer(), sa.ForeignKey("robots.id", ondelete="SET NULL"), nullable=True),
        sa.Column("plant_id", sa.Integer(), sa.ForeignKey("plants.id", ondelete="SET NULL"), nullable=True),
        sa.Column("category", sa.String(length=30), nullable=False, server_default="system"),
        sa.Column("title", sa.String(length=180), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("severity", sa.String(length=20), nullable=False, server_default="info"),
        sa.Column("is_read", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("is_demo", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_notifications_user_id", "notifications", ["user_id"])
    op.create_index("ix_notifications_created_at", "notifications", ["created_at"])


def downgrade() -> None:
    op.drop_table("notifications")
    op.drop_table("robot_events")
    op.drop_table("robot_commands")
    op.drop_table("missions")
    op.drop_table("irrigation_events")
    op.drop_table("sensor_readings")
    op.drop_table("sensors")
    op.drop_table("robots")
    op.drop_table("farm_settings")
    op.drop_table("plants")
    op.drop_table("farms")
    op.drop_table("users")
