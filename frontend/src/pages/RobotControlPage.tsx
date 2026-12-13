import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowDown,
  ArrowLeft,
  ArrowRight,
  ArrowUp,
  Bot,
  Droplets,
  OctagonAlert,
  Pause,
  Play,
  Plus,
  RotateCcw,
  Square,
  Wifi,
} from "lucide-react";
import { apiRequest } from "../services/api";
import { useLanguage } from "../contexts/LanguageContext";
import { useToast } from "../contexts/ToastContext";
import { Robot, RobotCommand, RobotEvent } from "../types";
import { ConfirmDialog } from "../components/common/ConfirmDialog";
import { EmptyState, SkeletonCard } from "../components/common/SkeletonCard";
import { StatusBadge } from "../components/common/StatusBadge";

interface RobotStatusDetail {
  robot: Robot;
  mqtt_connected: boolean;
  last_command: RobotCommand | null;
  recent_commands: RobotCommand[];
  recent_events: RobotEvent[];
  active_mission_id: number | null;
  active_mission_status: string | null;
  active_mission_progress: number | null;
}

export const RobotControlPage: React.FC = () => {
  const { t } = useLanguage();
  const { showToast } = useToast();
  const queryClient = useQueryClient();
  const [selectedRobotId, setSelectedRobotId] = useState<number | undefined>(undefined);
  const [confirmManualOpen, setConfirmManualOpen] = useState(false);
  const [confirmEstopOpen, setConfirmEstopOpen] = useState(false);
  const [newRobotCode, setNewRobotCode] = useState("");
  const [newRobotName, setNewRobotName] = useState("");
  const [createdToken, setCreatedToken] = useState<string | null>(null);
  const [motorDriver, setMotorDriver] = useState("configurable_unconfirmed");
  const [servo1Purpose, setServo1Purpose] = useState("configurable_unconfirmed");
  const [servo2Purpose, setServo2Purpose] = useState("configurable_unconfirmed");

  const { data: robots = [], isLoading } = useQuery<Robot[]>({
    queryKey: ["robots"],
    queryFn: () => apiRequest("/api/robots"),
  });

  const activeRobot = robots.find((r) => r.id === selectedRobotId) || robots[0];

  const { data: statusDetail } = useQuery<RobotStatusDetail>({
    queryKey: ["robots", "status", activeRobot?.id],
    enabled: Boolean(activeRobot?.id),
    queryFn: () => apiRequest(`/api/robots/${activeRobot!.id}/status`),
    refetchInterval: 8000,
  });

  const refreshAll = () => {
    queryClient.invalidateQueries({ queryKey: ["robots"] });
    queryClient.invalidateQueries({ queryKey: ["dashboard"] });
  };

  const modeMutation = useMutation({
    mutationFn: ({ mode, confirmed }: { mode: "AUTO" | "MANUAL"; confirmed: boolean }) =>
      apiRequest<Robot>(`/api/robots/${activeRobot!.id}/mode`, {
        method: "POST",
        body: JSON.stringify({ mode, confirmed }),
      }),
    onSuccess: (r) => {
      showToast("success", `Mode switched to ${r.operation_mode}`);
      refreshAll();
    },
    onError: (e: Error) => showToast("error", "Mode Switch Failed", e.message),
  });

  const hwModeMutation = useMutation({
    mutationFn: (hardware_mode: "demo" | "real") =>
      apiRequest<Robot>(`/api/robots/${activeRobot!.id}/hardware-mode`, {
        method: "PUT",
        body: JSON.stringify({ hardware_mode }),
      }),
    onSuccess: (r) => {
      showToast("info", `Switched to ${r.hardware_mode.toUpperCase()} mode`);
      refreshAll();
    },
    onError: (e: Error) => showToast("error", "Hardware Mode Error", e.message),
  });

  const commandMutation = useMutation({
    mutationFn: (command: string) =>
      apiRequest<RobotCommand>(`/api/robots/${activeRobot!.id}/commands`, {
        method: "POST",
        body: JSON.stringify({ command, expires_in_seconds: 3 }),
      }),
    onSuccess: (cmd) => {
      showToast(
        cmd.status === "executed" ? "success" : "info",
        `Command ${cmd.command}`,
        cmd.status === "executed"
          ? "Executed by robot"
          : `Status: ${cmd.status} (awaiting ESP32 acknowledgment)`
      );
      refreshAll();
    },
    onError: (e: Error) => showToast("error", "Command Blocked / Failed", e.message),
  });

  const estopMutation = useMutation({
    mutationFn: () => apiRequest<RobotCommand>(`/api/robots/${activeRobot!.id}/emergency-stop`, { method: "POST" }),
    onSuccess: () => {
      showToast("warning", "EMERGENCY STOP ACTIVATED", "Motors halted and pump deactivated.");
      refreshAll();
    },
    onError: (e: Error) => showToast("error", "Emergency Stop Error", e.message),
  });

  const resetEstopMutation = useMutation({
    mutationFn: () =>
      apiRequest<Robot>(`/api/robots/${activeRobot!.id}/reset-emergency-stop`, {
        method: "POST",
        body: JSON.stringify({ confirmed: true }),
      }),
    onSuccess: () => {
      showToast("success", "Safety Lock Cleared", "Rover returned to IDLE state.");
      refreshAll();
    },
    onError: (e: Error) => showToast("error", "Reset Failed", e.message),
  });

  const pinConfigMutation = useMutation({
    mutationFn: () =>
      apiRequest<Robot>(`/api/robots/${activeRobot!.id}/pin-config`, {
        method: "PUT",
        body: JSON.stringify({
          pin_config: {
            ...(activeRobot?.pin_config || {}),
            motor_driver: motorDriver,
            servo_1_purpose: servo1Purpose,
            servo_2_purpose: servo2Purpose,
          },
        }),
      }),
    onSuccess: () => {
      showToast("success", "Hardware Pin & Servo Config Saved");
      refreshAll();
    },
    onError: (e: Error) => showToast("error", "Save Failed", e.message),
  });

  const missionMutation = useMutation({
    mutationFn: async (action: "start" | "pause" | "resume") => {
      if (action === "start") {
        return apiRequest("/api/missions/start", {
          method: "POST",
          body: JSON.stringify({ robot_id: activeRobot!.id, farm_id: activeRobot!.farm_id }),
        });
      }
      if (!statusDetail?.active_mission_id) throw new Error("No active mission found.");
      return apiRequest(`/api/missions/${statusDetail.active_mission_id}/${action}`, { method: "POST" });
    },
    onSuccess: () => {
      showToast("success", "Mission Updated");
      refreshAll();
    },
    onError: (e: Error) => showToast("error", "Mission Action Failed", e.message),
  });

  const registerRobotMutation = useMutation({
    mutationFn: () =>
      apiRequest<Robot & { device_token: string }>("/api/robots", {
        method: "POST",
        body: JSON.stringify({
          robot_code: newRobotCode,
          name: newRobotName,
          farm_id: activeRobot?.farm_id ?? null,
          hardware_mode: "real",
        }),
      }),
    onSuccess: (res) => {
      setCreatedToken(res.device_token);
      setNewRobotCode("");
      setNewRobotName("");
      showToast("success", "ESP32 Robot Registered", "Copy the device token now for your ESP32 firmware.");
      refreshAll();
    },
    onError: (e: Error) => showToast("error", "Registration Failed", e.message),
  });

  if (isLoading) return <SkeletonCard lines={5} />;

  if (!activeRobot) {
    return (
      <EmptyState
        title="No Robots Registered"
        description="Register your ESP32 SmartFarm rover below or use the Farm Setup Wizard."
      />
    );
  }

  const r = statusDetail?.robot || activeRobot;
  const isManual = r.operation_mode === "MANUAL";

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl sm:text-2xl font-bold text-slate-900">{t.robot.title}</h1>
          <p className="text-sm text-slate-500">Autonomous mission supervision & safety-gated emergency manual control.</p>
        </div>

        <div className="flex items-center gap-2">
          {r.operating_state === "emergency_stopped" && (
            <button
              onClick={() => resetEstopMutation.mutate()}
              className="inline-flex items-center gap-1.5 px-4 py-2.5 rounded-xl bg-amber-500 hover:bg-amber-600 text-white font-semibold text-sm shadow-sm"
            >
              <RotateCcw className="w-4 h-4" />
              <span>Clear Safety Lock</span>
            </button>
          )}
          <button
            onClick={() => setConfirmEstopOpen(true)}
            className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl bg-red-600 hover:bg-red-700 text-white font-bold text-sm shadow-sm"
          >
            <OctagonAlert className="w-5 h-5" />
            <span>{t.robot.emergencyStop}</span>
          </button>
        </div>
      </div>

      {/* Robot Selector & Hardware Mode Switch */}
      <div className="card-surface p-4 flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2">
          {robots.map((rb) => (
            <button
              key={rb.id}
              onClick={() => setSelectedRobotId(rb.id)}
              className={`px-3 py-1.5 rounded-lg text-sm font-medium border ${
                r.id === rb.id ? "bg-[#14532D] text-white border-[#14532D]" : "bg-white text-slate-700 border-slate-200"
              }`}
            >
              <Bot className="w-4 h-4 inline me-1.5" />
              {rb.robot_code}
            </button>
          ))}
        </div>

        <div className="flex items-center gap-2 text-xs">
          <span className="text-slate-500 font-medium">Hardware Mode:</span>
          <button
            onClick={() => hwModeMutation.mutate("demo")}
            className={`px-3 py-1.5 rounded-lg font-semibold border ${
              r.hardware_mode === "demo" ? "bg-amber-50 text-amber-800 border-amber-300" : "bg-white text-slate-600 border-slate-200"
            }`}
          >
            Demo Simulation
          </button>
          <button
            onClick={() => hwModeMutation.mutate("real")}
            className={`px-3 py-1.5 rounded-lg font-semibold border ${
              r.hardware_mode === "real" ? "bg-emerald-50 text-emerald-800 border-emerald-300" : "bg-white text-slate-600 border-slate-200"
            }`}
          >
            Real ESP32
          </button>
        </div>
      </div>

      {/* Main Control Grid */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        {/* Connection Panel + Auto Mission */}
        <div className="card-surface p-5 space-y-5">
          <div>
            <h2 className="text-base font-semibold text-slate-900 mb-3 flex items-center gap-2">
              <Wifi className="w-4 h-4 text-[#14532D]" />
              <span>ESP32 Connection Panel</span>
            </h2>
            <dl className="space-y-2 text-sm">
              <div className="flex justify-between">
                <dt className="text-slate-500">ESP32 Status</dt>
                <dd><StatusBadge status={r.connection_status} /></dd>
              </div>
              <div className="flex justify-between">
                <dt className="text-slate-500">MQTT Broker</dt>
                <dd><StatusBadge status={statusDetail?.mqtt_connected ? "online" : "offline"} label={statusDetail?.mqtt_connected ? "Connected" : "Disconnected"} /></dd>
              </div>
              <div className="flex justify-between">
                <dt className="text-slate-500">Operating State</dt>
                <dd><StatusBadge status={r.operating_state} /></dd>
              </div>
              <div className="flex justify-between">
                <dt className="text-slate-500">Water Tank</dt>
                <dd className="font-semibold">{r.water_tank_level !== null ? `${r.water_tank_level}%` : "Unavailable"}</dd>
              </div>
              <div className="flex justify-between">
                <dt className="text-slate-500">Last Heartbeat</dt>
                <dd className="text-xs">{r.last_seen ? new Date(r.last_seen).toLocaleTimeString() : "Never"}</dd>
              </div>
              <div className="flex justify-between">
                <dt className="text-slate-500">Last Command</dt>
                <dd className="text-xs font-mono">
                  {statusDetail?.last_command ? `${statusDetail.last_command.command} (${statusDetail.last_command.status})` : "None"}
                </dd>
              </div>
            </dl>
          </div>

          <div className="pt-4 border-t border-slate-100 space-y-2.5">
            <h3 className="text-sm font-semibold text-slate-800">Autonomous Mission Controls</h3>
            {statusDetail?.active_mission_progress !== null && statusDetail?.active_mission_progress !== undefined && (
              <div className="w-full bg-slate-100 rounded-full h-2.5">
                <div className="bg-[#22C55E] h-2.5 rounded-full" style={{ width: `${statusDetail.active_mission_progress}%` }} />
              </div>
            )}
            <div className="grid grid-cols-3 gap-2">
              <button
                onClick={() => missionMutation.mutate("start")}
                className="inline-flex items-center justify-center gap-1 py-2 px-2 rounded-lg bg-[#14532D] text-white text-xs font-semibold"
              >
                <Play className="w-3.5 h-3.5" /> Start
              </button>
              <button
                onClick={() => missionMutation.mutate("pause")}
                className="inline-flex items-center justify-center gap-1 py-2 px-2 rounded-lg bg-amber-500 text-white text-xs font-semibold"
              >
                <Pause className="w-3.5 h-3.5" /> Pause
              </button>
              <button
                onClick={() => missionMutation.mutate("resume")}
                className="inline-flex items-center justify-center gap-1 py-2 px-2 rounded-lg bg-blue-600 text-white text-xs font-semibold"
              >
                <RotateCcw className="w-3.5 h-3.5" /> Resume
              </button>
            </div>
          </div>
        </div>

        {/* Mobile-friendly Manual Control Pad */}
        <div className="lg:col-span-2 card-surface p-5 space-y-5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-base font-semibold text-slate-900">Emergency Manual Control Pad</h2>
              <p className="text-xs text-slate-500">
                Requires explicit MANUAL mode confirmation. Movement commands expire after 3s if communication drops.
              </p>
            </div>
            <div className="inline-flex rounded-lg border border-slate-200 p-1 bg-slate-50">
              <button
                onClick={() => modeMutation.mutate({ mode: "AUTO", confirmed: true })}
                className={`px-3 py-1.5 text-xs font-semibold rounded-md ${
                  !isManual ? "bg-[#14532D] text-white" : "text-slate-600"
                }`}
              >
                {t.robot.autoMode}
              </button>
              <button
                onClick={() => (isManual ? null : setConfirmManualOpen(true))}
                className={`px-3 py-1.5 text-xs font-semibold rounded-md ${
                  isManual ? "bg-amber-600 text-white" : "text-slate-600"
                }`}
              >
                {t.robot.manualMode}
              </button>
            </div>
          </div>

          {!isManual && (
            <div className="rounded-xl bg-slate-50 border border-slate-200 p-3 text-xs text-slate-600">
              Robot is currently in <strong>AUTO</strong> mode. Switch to <strong>MANUAL</strong> mode (with confirmation) to unlock directional drive and manual pump controls.
            </div>
          )}

          <div className="grid grid-cols-1 md:grid-cols-2 gap-6 items-center">
            {/* D-Pad */}
            <div className="flex flex-col items-center gap-2.5 select-none">
              <button
                disabled={!isManual}
                onClick={() => commandMutation.mutate("FORWARD")}
                className="w-20 h-16 rounded-xl bg-slate-100 hover:bg-[#14532D] hover:text-white active:scale-95 border border-slate-200 flex flex-col items-center justify-center text-xs font-semibold disabled:opacity-40"
              >
                <ArrowUp className="w-5 h-5" />
                <span>{t.robot.forward}</span>
              </button>
              <div className="flex items-center gap-2.5">
                <button
                  disabled={!isManual}
                  onClick={() => commandMutation.mutate("LEFT")}
                  className="w-20 h-16 rounded-xl bg-slate-100 hover:bg-[#14532D] hover:text-white active:scale-95 border border-slate-200 flex flex-col items-center justify-center text-xs font-semibold disabled:opacity-40"
                >
                  <ArrowLeft className="w-5 h-5" />
                  <span>{t.robot.left}</span>
                </button>
                <button
                  disabled={!isManual}
                  onClick={() => commandMutation.mutate("STOP")}
                  className="w-20 h-16 rounded-xl bg-red-50 text-red-700 hover:bg-red-600 hover:text-white border border-red-200 flex flex-col items-center justify-center text-xs font-bold disabled:opacity-40"
                >
                  <Square className="w-5 h-5" />
                  <span>{t.robot.stop}</span>
                </button>
                <button
                  disabled={!isManual}
                  onClick={() => commandMutation.mutate("RIGHT")}
                  className="w-20 h-16 rounded-xl bg-slate-100 hover:bg-[#14532D] hover:text-white active:scale-95 border border-slate-200 flex flex-col items-center justify-center text-xs font-semibold disabled:opacity-40"
                >
                  <ArrowRight className="w-5 h-5" />
                  <span>{t.robot.right}</span>
                </button>
              </div>
              <button
                disabled={!isManual}
                onClick={() => commandMutation.mutate("BACKWARD")}
                className="w-20 h-16 rounded-xl bg-slate-100 hover:bg-[#14532D] hover:text-white active:scale-95 border border-slate-200 flex flex-col items-center justify-center text-xs font-semibold disabled:opacity-40"
              >
                <ArrowDown className="w-5 h-5" />
                <span>{t.robot.backward}</span>
              </button>
            </div>

            {/* Pump Controls & Safety Notes */}
            <div className="space-y-3">
              <div className="rounded-xl border border-slate-200 p-4 space-y-3">
                <div className="flex items-center justify-between">
                  <span className="text-sm font-semibold flex items-center gap-2">
                    <Droplets className="w-4 h-4 text-blue-600" />
                    Manual Water Pump
                  </span>
                  <StatusBadge status={r.pump_active ? "irrigating" : "idle"} label={r.pump_active ? "PUMP ON" : "PUMP OFF"} />
                </div>
                <div className="grid grid-cols-2 gap-2">
                  <button
                    disabled={!isManual}
                    onClick={() => commandMutation.mutate("START_PUMP")}
                    className="py-2.5 rounded-lg bg-blue-600 hover:bg-blue-700 text-white text-xs font-semibold disabled:opacity-40"
                  >
                    {t.robot.startPump}
                  </button>
                  <button
                    disabled={!isManual}
                    onClick={() => commandMutation.mutate("STOP_PUMP")}
                    className="py-2.5 rounded-lg border border-slate-200 hover:bg-slate-50 text-slate-700 text-xs font-semibold disabled:opacity-40"
                  >
                    {t.robot.stopPump}
                  </button>
                </div>
                <p className="text-[11px] text-slate-500">
                  Safety: Pump activation is blocked if the water tank is empty, and ESP32 hardware firmware enforces max pump runtime locally.
                </p>
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* Register Real ESP32 Robot + Command History */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <div className="card-surface p-5 space-y-3">
          <h2 className="text-base font-semibold">Register New ESP32 Robot</h2>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <input
              value={newRobotCode}
              onChange={(e) => setNewRobotCode(e.target.value)}
              placeholder="Robot Code (e.g. ROBOT_02)"
              className="px-3 py-2 rounded-lg border border-slate-200 text-sm"
            />
            <input
              value={newRobotName}
              onChange={(e) => setNewRobotName(e.target.value)}
              placeholder="Robot Name"
              className="px-3 py-2 rounded-lg border border-slate-200 text-sm"
            />
          </div>
          <button
            disabled={!newRobotCode.trim() || !newRobotName.trim()}
            onClick={() => registerRobotMutation.mutate()}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-[#14532D] text-white text-sm font-medium disabled:opacity-40"
          >
            <Plus className="w-4 h-4" /> Register ESP32 Rover
          </button>
          {createdToken && (
            <div className="p-3 rounded-lg bg-emerald-50 border border-emerald-200 text-xs">
              <p className="font-semibold text-emerald-900">Device Token (save in ESP32 config/secrets.h):</p>
              <code className="block mt-1 font-mono break-all text-emerald-800">{createdToken}</code>
            </div>
          )}
        </div>

        <div className="card-surface p-5">
          <h2 className="text-base font-semibold mb-3">Command Audit Log</h2>
          <div className="space-y-2 max-h-56 overflow-y-auto text-xs">
            {(statusDetail?.recent_commands || []).map((c) => (
              <div key={c.id} className="flex items-center justify-between py-1.5 border-b border-slate-100">
                <div>
                  <span className="font-mono font-semibold">{c.command}</span>
                  <span className="text-slate-400 ms-2">({c.mode})</span>
                  {c.error_message && <p className="text-red-600">{c.error_message}</p>}
                </div>
                <StatusBadge status={c.status} />
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Configurable Hardware Pin & Servo Mapping */}
      <div className="card-surface p-5 space-y-4">
        <div>
          <h2 className="text-base font-semibold">Configurable Hardware & Mechanical Specifications</h2>
          <p className="text-xs text-slate-500">
            Motor driver model and servo motor purposes remain configurable until physical hardware assembly is finalized. Never power actuators directly from ESP32 GPIO.
          </p>
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-sm">
          <div>
            <label className="block text-xs font-medium text-slate-600 mb-1">Motor Driver Model</label>
            <input
              value={motorDriver}
              onChange={(e) => setMotorDriver(e.target.value)}
              placeholder={String((r.pin_config as Record<string, unknown>)?.motor_driver || "e.g. L298N / TB6612FNG")}
              className="w-full px-3 py-2 rounded-lg border border-slate-200"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-600 mb-1">Servo 1 Purpose</label>
            <input
              value={servo1Purpose}
              onChange={(e) => setServo1Purpose(e.target.value)}
              placeholder="e.g. Soil probe arm"
              className="w-full px-3 py-2 rounded-lg border border-slate-200"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-600 mb-1">Servo 2 Purpose</label>
            <input
              value={servo2Purpose}
              onChange={(e) => setServo2Purpose(e.target.value)}
              placeholder="e.g. Nozzle aim"
              className="w-full px-3 py-2 rounded-lg border border-slate-200"
            />
          </div>
        </div>
        <div className="flex items-center justify-between">
          <span className="text-xs text-slate-500 font-mono">
            Active Pin Map: {JSON.stringify((r.pin_config as Record<string, unknown>)?.pins || {})}
          </span>
          <button
            onClick={() => pinConfigMutation.mutate()}
            className="px-4 py-2 rounded-lg bg-[#14532D] text-white text-xs font-semibold hover:bg-[#0F3F22]"
          >
            Save Hardware Config
          </button>
        </div>
      </div>

      <ConfirmDialog
        open={confirmManualOpen}
        title={t.robot.manualConfirmTitle}
        description={t.robot.manualConfirmDesc}
        confirmLabel="Activate Manual Mode"
        onCancel={() => setConfirmManualOpen(false)}
        onConfirm={() => {
          setConfirmManualOpen(false);
          modeMutation.mutate({ mode: "MANUAL", confirmed: true });
        }}
      />

      <ConfirmDialog
        open={confirmEstopOpen}
        title="Trigger Emergency Stop?"
        description="This immediately halts all motors, turns off the water pump, and stops any active autonomous mission."
        confirmLabel="EMERGENCY STOP"
        danger
        onCancel={() => setConfirmEstopOpen(false)}
        onConfirm={() => {
          setConfirmEstopOpen(false);
          estopMutation.mutate();
        }}
      />
    </div>
  );
};
