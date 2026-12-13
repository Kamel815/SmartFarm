import React, { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Droplets, Save, ShieldAlert } from "lucide-react";
import { apiRequest } from "../services/api";
import { useLanguage } from "../contexts/LanguageContext";
import { useToast } from "../contexts/ToastContext";
import { FarmSettings, IrrigationEvent, Plant, Robot } from "../types";
import { SkeletonCard } from "../components/common/SkeletonCard";
import { StatusBadge } from "../components/common/StatusBadge";

export const IrrigationPage: React.FC = () => {
  const { t } = useLanguage();
  const { showToast } = useToast();
  const queryClient = useQueryClient();

  const { data: settings, isLoading } = useQuery<FarmSettings>({
    queryKey: ["settings"],
    queryFn: () => apiRequest("/api/settings"),
  });

  const { data: summary } = useQuery<{
    total_operations: number;
    completed_operations: number;
    failed_operations: number;
    total_water_ml: number;
    measured_water_ml: number;
    estimated_water_ml: number;
    avg_duration_seconds: number;
    avg_moisture_gain: number | null;
  }>({
    queryKey: ["irrigation", "summary"],
    queryFn: () => apiRequest("/api/irrigation/summary"),
  });

  const { data: history = [] } = useQuery<IrrigationEvent[]>({
    queryKey: ["irrigation", "history"],
    queryFn: () => apiRequest("/api/irrigation/history?limit=100"),
  });

  const [form, setForm] = useState({
    moisture_threshold: 35,
    target_moisture: 60,
    hysteresis_buffer: 4,
    max_pump_runtime: 30,
    max_water_per_operation_ml: 500,
    delay_between_irrigations_sec: 15,
    safety_timeout_sec: 45,
    pump_flow_rate_ml_per_sec: 8.33,
    flow_sensor_installed: false,
    tank_low_threshold: 20,
    tank_empty_threshold: 8,
  });

  useEffect(() => {
    if (settings) {
      setForm({
        moisture_threshold: settings.moisture_threshold,
        target_moisture: settings.target_moisture,
        hysteresis_buffer: settings.hysteresis_buffer,
        max_pump_runtime: settings.max_pump_runtime,
        max_water_per_operation_ml: settings.max_water_per_operation_ml ?? 500,
        delay_between_irrigations_sec: settings.delay_between_irrigations_sec,
        safety_timeout_sec: settings.safety_timeout_sec,
        pump_flow_rate_ml_per_sec: settings.pump_flow_rate_ml_per_sec,
        flow_sensor_installed: settings.flow_sensor_installed,
        tank_low_threshold: settings.tank_low_threshold,
        tank_empty_threshold: settings.tank_empty_threshold,
      });
    }
  }, [settings]);

  const [evalMoisture, setEvalMoisture] = useState(28);
  const [evalTank, setEvalTank] = useState(65);
  const [evalPlantId, setEvalPlantId] = useState<number | undefined>(undefined);
  const [evalResult, setEvalResult] = useState<{
    should_irrigate: boolean;
    reason: string;
    recommended_duration_sec: number;
    estimated_water_ml: number;
    safety_blocked: boolean;
  } | null>(null);

  const { data: robots = [] } = useQuery<Robot[]>({
    queryKey: ["robots"],
    queryFn: () => apiRequest("/api/robots"),
  });

  const { data: plants = [] } = useQuery<Plant[]>({
    queryKey: ["plants", settings?.farm_id],
    enabled: Boolean(settings?.farm_id),
    queryFn: () => apiRequest(`/api/farms/${settings!.farm_id}/plants`),
  });

  const evaluateMutation = useMutation({
    mutationFn: () => {
      const targetPlant = evalPlantId || plants[0]?.id;
      const targetRobot = robots[0]?.id;
      if (!targetPlant || !targetRobot) throw new Error("A plant and robot are required to evaluate rules.");
      return apiRequest<NonNullable<typeof evalResult>>("/api/irrigation/evaluate", {
        method: "POST",
        body: JSON.stringify({
          plant_id: targetPlant,
          robot_id: targetRobot,
          soil_moisture: evalMoisture,
          water_tank_level: evalTank,
        }),
      });
    },
    onSuccess: (res) => setEvalResult(res),
    onError: (e: Error) => showToast("error", "Evaluation Failed", e.message),
  });

  const saveMutation = useMutation({
    mutationFn: () =>
      apiRequest("/api/settings", {
        method: "PUT",
        body: JSON.stringify(form),
      }),
    onSuccess: () => {
      showToast("success", "Irrigation Rules Saved");
      queryClient.invalidateQueries({ queryKey: ["settings"] });
    },
    onError: (e: Error) => showToast("error", "Save Failed", e.message),
  });

  if (isLoading) return <SkeletonCard lines={5} />;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl sm:text-2xl font-bold text-slate-900">{t.pages.irrigationTitle}</h1>
        <p className="text-sm text-slate-500">{t.pages.irrigationSubtitle}</p>
      </div>

      {/* Summary Cards */}
      {summary && (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          <div className="card-surface p-4">
            <p className="text-xs text-slate-500">Completed / Total Operations</p>
            <p className="text-2xl font-bold mt-1">
              {summary.completed_operations} <span className="text-sm font-normal text-slate-400">/ {summary.total_operations}</span>
            </p>
          </div>
          <div className="card-surface p-4">
            <p className="text-xs text-slate-500">Failed Operations</p>
            <p className="text-2xl font-bold mt-1 text-red-600">{summary.failed_operations}</p>
          </div>
          <div className="card-surface p-4">
            <p className="text-xs text-slate-500">Total Water Consumed</p>
            <p className="text-2xl font-bold mt-1 text-blue-700">{(summary.total_water_ml / 1000).toFixed(2)} L</p>
            <p className="text-[11px] text-slate-400">
              Measured: {(summary.measured_water_ml / 1000).toFixed(2)} L • Est: {(summary.estimated_water_ml / 1000).toFixed(2)} L
            </p>
          </div>
          <div className="card-surface p-4">
            <p className="text-xs text-slate-500">Avg Moisture Gain</p>
            <p className="text-2xl font-bold mt-1 text-emerald-700">
              {summary.avg_moisture_gain !== null ? `+${summary.avg_moisture_gain}%` : "—"}
            </p>
          </div>
        </div>
      )}

      {/* Rule Configuration */}
      <div className="card-surface p-5 space-y-4">
        <div className="flex items-center justify-between">
          <h2 className="text-base font-semibold flex items-center gap-2">
            <ShieldAlert className="w-4 h-4 text-[#14532D]" />
            <span>Irrigation Automation & Safety Parameters</span>
          </h2>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 text-sm">
          <div>
            <label className="block text-xs font-medium text-slate-600 mb-1">Min Soil Moisture Trigger (%)</label>
            <input type="number" value={form.moisture_threshold} onChange={(e) => setForm({ ...form, moisture_threshold: Number(e.target.value) })} className="w-full px-3 py-2 rounded-lg border border-slate-200" />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-600 mb-1">Target Soil Moisture (%)</label>
            <input type="number" value={form.target_moisture} onChange={(e) => setForm({ ...form, target_moisture: Number(e.target.value) })} className="w-full px-3 py-2 rounded-lg border border-slate-200" />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-600 mb-1">Hysteresis Buffer (%)</label>
            <input type="number" value={form.hysteresis_buffer} onChange={(e) => setForm({ ...form, hysteresis_buffer: Number(e.target.value) })} className="w-full px-3 py-2 rounded-lg border border-slate-200" />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-600 mb-1">Max Pump Runtime (sec)</label>
            <input type="number" value={form.max_pump_runtime} onChange={(e) => setForm({ ...form, max_pump_runtime: Number(e.target.value) })} className="w-full px-3 py-2 rounded-lg border border-slate-200" />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-600 mb-1">Max Water / Operation (mL)</label>
            <input type="number" value={form.max_water_per_operation_ml} onChange={(e) => setForm({ ...form, max_water_per_operation_ml: Number(e.target.value) })} className="w-full px-3 py-2 rounded-lg border border-slate-200" />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-600 mb-1">Cooldown Delay (sec)</label>
            <input type="number" value={form.delay_between_irrigations_sec} onChange={(e) => setForm({ ...form, delay_between_irrigations_sec: Number(e.target.value) })} className="w-full px-3 py-2 rounded-lg border border-slate-200" />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-600 mb-1">Tank Empty Interlock (%)</label>
            <input type="number" value={form.tank_empty_threshold} onChange={(e) => setForm({ ...form, tank_empty_threshold: Number(e.target.value) })} className="w-full px-3 py-2 rounded-lg border border-slate-200" />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-600 mb-1">Calibrated Pump Flow (mL/s)</label>
            <input type="number" step="0.1" value={form.pump_flow_rate_ml_per_sec} onChange={(e) => setForm({ ...form, pump_flow_rate_ml_per_sec: Number(e.target.value) })} className="w-full px-3 py-2 rounded-lg border border-slate-200" />
          </div>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3 pt-2">
          <label className="inline-flex items-center gap-2 text-sm text-slate-700">
            <input
              type="checkbox"
              checked={form.flow_sensor_installed}
              onChange={(e) => setForm({ ...form, flow_sensor_installed: e.target.checked })}
              className="rounded border-slate-300"
            />
            <span>Flow sensor installed (when unchecked, water consumption is labeled <strong>estimated</strong>)</span>
          </label>
          <button
            onClick={() => saveMutation.mutate()}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-[#14532D] text-white text-sm font-semibold hover:bg-[#0F3F22]"
          >
            <Save className="w-4 h-4" /> Save Rules
          </button>
        </div>
      </div>

      {/* Rule Evaluation Simulator */}
      <div className="card-surface p-5 space-y-3">
        <h2 className="text-base font-semibold">Rule-Based Decision Simulator</h2>
        <p className="text-xs text-slate-500">
          Dry-run your current thresholds, hysteresis, cooldowns, and tank safety interlocks without activating hardware.
        </p>
        <div className="grid grid-cols-1 sm:grid-cols-4 gap-3 items-end text-sm">
          <div>
            <label className="block text-xs text-slate-600 mb-1">Plant</label>
            <select
              value={evalPlantId ?? plants[0]?.id ?? ""}
              onChange={(e) => setEvalPlantId(Number(e.target.value))}
              className="w-full px-3 py-2 rounded-lg border border-slate-200 bg-white"
            >
              {plants.slice(0, 30).map((p) => (
                <option key={p.id} value={p.id}>
                  {p.plant_code}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="block text-xs text-slate-600 mb-1">Test Soil Moisture (%)</label>
            <input type="number" value={evalMoisture} onChange={(e) => setEvalMoisture(Number(e.target.value))} className="w-full px-3 py-2 rounded-lg border border-slate-200" />
          </div>
          <div>
            <label className="block text-xs text-slate-600 mb-1">Test Water Tank (%)</label>
            <input type="number" value={evalTank} onChange={(e) => setEvalTank(Number(e.target.value))} className="w-full px-3 py-2 rounded-lg border border-slate-200" />
          </div>
          <button
            type="button"
            onClick={() => evaluateMutation.mutate()}
            className="py-2 px-4 rounded-lg bg-slate-900 text-white text-sm font-medium hover:bg-slate-800"
          >
            Test Decision
          </button>
        </div>
        {evalResult && (
          <div
            className={`p-3 rounded-xl border text-xs ${
              evalResult.safety_blocked
                ? "bg-red-50 border-red-200 text-red-800"
                : evalResult.should_irrigate
                ? "bg-emerald-50 border-emerald-200 text-emerald-900"
                : "bg-slate-50 border-slate-200 text-slate-700"
            }`}
          >
            <strong>{evalResult.should_irrigate ? "IRRIGATE" : evalResult.safety_blocked ? "SAFETY BLOCKED" : "SKIP IRRIGATION"}:</strong>{" "}
            {evalResult.reason}{" "}
            {evalResult.should_irrigate && `(Duration: ${evalResult.recommended_duration_sec}s, Est. Water: ${evalResult.estimated_water_ml} mL)`}
          </div>
        )}
      </div>

      {/* Irrigation History Table */}
      <div className="card-surface p-5">
        <h2 className="text-base font-semibold mb-3 flex items-center gap-2">
          <Droplets className="w-4 h-4 text-blue-600" />
          <span>Irrigation Operation History</span>
        </h2>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="bg-slate-50 text-xs text-slate-600 uppercase border-y border-slate-200">
              <tr>
                <th className="py-2.5 px-3 text-start">Plant ID</th>
                <th className="py-2.5 px-3 text-start">Before → After</th>
                <th className="py-2.5 px-3 text-start">Start Time</th>
                <th className="py-2.5 px-3 text-start">Duration</th>
                <th className="py-2.5 px-3 text-start">Water Consumed</th>
                <th className="py-2.5 px-3 text-start">Status</th>
                <th className="py-2.5 px-3 text-start">Source</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {history.map((ev) => (
                <tr key={ev.id}>
                  <td className="py-2.5 px-3 font-mono font-semibold text-[#14532D]">{ev.plant_code || `#${ev.plant_id}`}</td>
                  <td className="py-2.5 px-3">
                    {ev.moisture_before ?? "—"}% → {ev.moisture_after ?? "—"}%
                  </td>
                  <td className="py-2.5 px-3 text-xs text-slate-500">{new Date(ev.started_at).toLocaleString()}</td>
                  <td className="py-2.5 px-3">{ev.duration_seconds}s</td>
                  <td className="py-2.5 px-3">
                    {ev.water_amount_ml !== null ? `${ev.water_amount_ml} mL` : "Unavailable"}{" "}
                    <span className="text-xs text-slate-400">({ev.water_amount_type})</span>
                  </td>
                  <td className="py-2.5 px-3"><StatusBadge status={ev.status} /></td>
                  <td className="py-2.5 px-3 text-xs">{ev.is_demo ? "Demo" : "ESP32"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
