import React, { useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Activity,
  Battery,
  Bot,
  CheckCircle2,
  Droplets,
  Play,
  Sprout,
  Sun,
  Thermometer,
  Waves,
  AlertTriangle,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { apiRequest } from "../services/api";
import { useLanguage } from "../contexts/LanguageContext";
import { useToast } from "../contexts/ToastContext";
import { EmptyState, SkeletonCard } from "../components/common/SkeletonCard";
import { StatusBadge } from "../components/common/StatusBadge";
import { LiveSensorSummary } from "../types";

interface DashboardResponse {
  has_farm: boolean;
  farms: Array<{ id: number; name: string; is_demo: boolean; total_plants: number }>;
  active_farm: { id: number; name: string; plant_type: string; soil_type: string; is_demo: boolean; total_plants: number } | null;
  stats: {
    total_plants: number;
    plants_inspected: number;
    plants_irrigated: number;
    plants_needing_water: number;
    total_water_liters: number;
    measured_water_liters: number;
    estimated_water_liters: number;
    robot_status: string;
    robot_connection: string;
  };
  live_sensors: Record<string, LiveSensorSummary>;
  robot: {
    id: number;
    robot_code: string;
    name: string;
    connection_status: string;
    operation_mode: string;
    operating_state: string;
    hardware_mode: string;
    current_plant_code: string | null;
    battery_level: number | null;
    pump_active: boolean;
    water_tank_level: number | null;
    last_seen: string | null;
    is_demo: boolean;
  } | null;
  recent_activity: Array<{
    id: number;
    event_type: string;
    description: string;
    severity: string;
    is_demo: boolean;
    created_at: string;
  }>;
  charts: {
    range: string;
    series: Array<{
      label: string;
      moisture: number | null;
      temperature: number | null;
      salinity: number | null;
      water_liters: number;
      irrigations: number;
    }>;
  };
}

export const DashboardPage: React.FC = () => {
  const { t } = useLanguage();
  const { showToast } = useToast();
  const queryClient = useQueryClient();
  const [range, setRange] = useState<"24h" | "7d" | "30d">("7d");
  const [farmId, setFarmId] = useState<number | undefined>(undefined);

  const { data, isLoading, isError, error } = useQuery<DashboardResponse>({
    queryKey: ["dashboard", range, farmId],
    queryFn: () => {
      const params = new URLSearchParams({ range });
      if (farmId) params.set("farm_id", String(farmId));
      return apiRequest(`/api/dashboard/overview?${params.toString()}`);
    },
    refetchInterval: 15000,
  });

  const demoStepMutation = useMutation({
    mutationFn: () => apiRequest<{ plant_code: string; soil_moisture: number; irrigated: boolean }>("/api/demo/step", { method: "POST" }),
    onSuccess: (res) => {
      showToast(
        "success",
        `Demo Patrol: ${res.plant_code}`,
        `Moisture ${res.soil_moisture}% — ${res.irrigated ? "Irrigated" : "No water needed"}`
      );
      queryClient.invalidateQueries({ queryKey: ["dashboard"] });
    },
    onError: (err: Error) => showToast("error", "Demo Step Failed", err.message),
  });

  if (isLoading) {
    return (
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <SkeletonCard />
        <SkeletonCard />
        <SkeletonCard />
      </div>
    );
  }

  if (isError) {
    return (
      <EmptyState
        title="Unable to load dashboard"
        description={error instanceof Error ? error.message : "Backend request failed."}
      />
    );
  }

  if (!data?.has_farm || !data.active_farm) {
    return (
      <EmptyState
        title="Welcome to SmartFarm"
        description="You haven't configured a farm yet. Use the Farm Setup Wizard to create your agricultural plot and plant records."
        action={
          <Link
            to="/farms"
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-[#14532D] text-white text-sm font-medium hover:bg-[#0F3F22]"
          >
            <Sprout className="w-4 h-4" />
            <span>Open Farm Setup Wizard</span>
          </Link>
        }
      />
    );
  }

  const statCards = [
    { label: t.dashboard.totalPlants, value: data.stats.total_plants, sub: `${data.active_farm.plant_type} (${data.active_farm.soil_type})`, icon: Sprout, color: "text-[#14532D] bg-green-50" },
    { label: t.dashboard.plantsInspected, value: data.stats.plants_inspected, sub: "Verified by rover telemetry", icon: CheckCircle2, color: "text-emerald-700 bg-emerald-50" },
    { label: t.dashboard.plantsIrrigated, value: data.stats.plants_irrigated, sub: "Completed pump cycles", icon: Droplets, color: "text-blue-700 bg-blue-50" },
    { label: t.dashboard.needsWater, value: data.stats.plants_needing_water, sub: "Below moisture threshold", icon: AlertTriangle, color: "text-amber-700 bg-amber-50" },
    {
      label: t.dashboard.waterConsumed,
      value: `${data.stats.total_water_liters.toFixed(2)} L`,
      sub: data.stats.measured_water_liters > 0 ? "Measured + Estimated" : "Estimated from pump runtime",
      icon: Waves,
      color: "text-cyan-700 bg-cyan-50",
    },
    {
      label: t.dashboard.robotStatus,
      value: data.stats.robot_status.replace(/_/g, " ").toUpperCase(),
      sub: `Connection: ${data.stats.robot_connection}`,
      icon: Bot,
      color: "text-slate-700 bg-slate-100",
    },
  ];

  const sensorCards = [
    { key: "soil_moisture", label: t.sensors.soilMoisture, icon: Droplets },
    { key: "soil_salinity", label: t.sensors.soilSalinity, icon: Activity },
    { key: "soil_temperature", label: t.sensors.soilTemperature, icon: Thermometer },
    { key: "water_tank", label: t.sensors.waterTank, icon: Waves },
    { key: "light_intensity", label: t.sensors.lightIntensity, icon: Sun },
    { key: "battery", label: t.sensors.battery, icon: Battery },
  ];

  return (
    <div className="space-y-6">
      {/* Top Toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl sm:text-2xl font-bold text-slate-900">{t.dashboard.title}</h1>
          <p className="text-sm text-slate-500">
            {data.active_farm.name} {data.active_farm.is_demo && "• Simulated Demo Dataset"}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {data.farms.length > 1 && (
            <select
              value={data.active_farm.id}
              onChange={(e) => setFarmId(Number(e.target.value))}
              className="px-3 py-2 rounded-lg border border-slate-200 bg-white text-sm"
            >
              {data.farms.map((f) => (
                <option key={f.id} value={f.id}>
                  {f.name}
                </option>
              ))}
            </select>
          )}

          {data.robot?.hardware_mode === "demo" && (
            <button
              onClick={() => demoStepMutation.mutate()}
              disabled={demoStepMutation.isPending}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-[#14532D] hover:bg-[#0F3F22] text-white text-sm font-medium disabled:opacity-50"
            >
              <Play className="w-4 h-4" />
              <span>{t.common.runDemoStep}</span>
            </button>
          )}
        </div>
      </div>

      {/* 6 Main KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-3 gap-4">
        {statCards.map((c) => {
          const Icon = c.icon;
          return (
            <div key={c.label} className="card-surface p-5 flex items-start justify-between">
              <div>
                <p className="text-xs font-medium text-slate-500 uppercase tracking-wide">{c.label}</p>
                <p className="text-2xl font-bold text-slate-900 mt-1.5">{c.value}</p>
                <p className="text-xs text-slate-500 mt-1">{c.sub}</p>
              </div>
              <div className={`p-2.5 rounded-xl ${c.color}`}>
                <Icon className="w-5 h-5" />
              </div>
            </div>
          );
        })}
      </div>

      {/* Live Sensor Overview + Robot Status Card */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        <div className="lg:col-span-2 card-surface p-5">
          <div className="flex items-center justify-between mb-4">
            <h2 className="text-base font-semibold text-slate-900">{t.dashboard.liveSensors}</h2>
            <Link to="/sensors" className="text-xs font-medium text-[#14532D] hover:underline">
              View All 7 Hardware Channels →
            </Link>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 gap-3.5">
            {sensorCards.map(({ key, label, icon: Icon }) => {
              const s = data.live_sensors[key];
              const available = s?.available && s?.value !== null;
              return (
                <div key={key} className="rounded-xl border border-slate-200 p-3.5 bg-slate-50/50">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-medium text-slate-600">{label}</span>
                    <Icon className="w-4 h-4 text-slate-400" />
                  </div>
                  <div className="mt-2">
                    {available ? (
                      <p className="text-xl font-bold text-slate-900">
                        {s.value} <span className="text-xs font-normal text-slate-500">{s.unit}</span>
                      </p>
                    ) : (
                      <p className="text-sm font-semibold text-slate-500">{t.common.notConnected}</p>
                    )}
                  </div>
                  <div className="mt-2 flex items-center justify-between gap-2">
                    <StatusBadge status={available ? s.health : "not_connected"} />
                    <span className="text-[11px] text-slate-400 truncate">
                      {s?.last_updated ? new Date(s.last_updated).toLocaleTimeString() : "—"}
                    </span>
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        {/* Robot Status Card */}
        <div className="card-surface p-5 flex flex-col justify-between">
          <div>
            <div className="flex items-center justify-between mb-4">
              <h2 className="text-base font-semibold text-slate-900">Rover Telemetry</h2>
              {data.robot && <StatusBadge status={data.robot.connection_status} />}
            </div>
            {data.robot ? (
              <dl className="space-y-2.5 text-sm">
                <div className="flex justify-between">
                  <dt className="text-slate-500">Robot ID</dt>
                  <dd className="font-mono font-semibold">{data.robot.robot_code}</dd>
                </div>
                <div className="flex justify-between">
                  <dt className="text-slate-500">Control Mode</dt>
                  <dd className="font-semibold">{data.robot.operation_mode}</dd>
                </div>
                <div className="flex justify-between">
                  <dt className="text-slate-500">Current Operation</dt>
                  <dd><StatusBadge status={data.robot.operating_state} /></dd>
                </div>
                <div className="flex justify-between">
                  <dt className="text-slate-500">Current Plant</dt>
                  <dd className="font-mono">{data.robot.current_plant_code || "—"}</dd>
                </div>
                <div className="flex justify-between">
                  <dt className="text-slate-500">Pump Status</dt>
                  <dd className={data.robot.pump_active ? "text-blue-600 font-semibold" : "text-slate-600"}>
                    {data.robot.pump_active ? "ACTIVE" : "OFF"}
                  </dd>
                </div>
                <div className="flex justify-between">
                  <dt className="text-slate-500">Battery</dt>
                  <dd>{data.robot.battery_level !== null ? `${data.robot.battery_level}%` : t.common.notConnected}</dd>
                </div>
                <div className="flex justify-between">
                  <dt className="text-slate-500">Last Heartbeat</dt>
                  <dd className="text-xs text-slate-600">
                    {data.robot.last_seen ? new Date(data.robot.last_seen).toLocaleString() : "Never"}
                  </dd>
                </div>
              </dl>
            ) : (
              <p className="text-sm text-slate-500">No robot assigned to this farm.</p>
            )}
          </div>
          <Link
            to="/robot"
            className="mt-5 w-full text-center py-2 rounded-lg border border-slate-200 text-sm font-medium text-[#14532D] hover:bg-green-50"
          >
            Open Robot Control Center
          </Link>
        </div>
      </div>

      {/* Charts Section */}
      <div className="card-surface p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="text-base font-semibold text-slate-900">{t.dashboard.chartsTitle}</h2>
          <div className="inline-flex rounded-lg border border-slate-200 p-0.5 bg-slate-50">
            {(["24h", "7d", "30d"] as const).map((r) => (
              <button
                key={r}
                onClick={() => setRange(r)}
                className={`px-3 py-1 text-xs font-medium rounded-md ${
                  range === r ? "bg-[#14532D] text-white" : "text-slate-600 hover:text-slate-900"
                }`}
              >
                {t.dashboard.ranges[r]}
              </button>
            ))}
          </div>
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <div className="h-60">
            <p className="text-xs font-medium text-slate-500 mb-2">Soil Moisture Over Time (%)</p>
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={data.charts.series}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                <XAxis dataKey="label" tick={{ fontSize: 11 }} />
                <YAxis domain={[0, 100]} tick={{ fontSize: 11 }} />
                <Tooltip />
                <Legend />
                <Line type="monotone" dataKey="moisture" name="Soil Moisture (%)" stroke="#14532D" strokeWidth={2.5} dot={false} connectNulls />
              </LineChart>
            </ResponsiveContainer>
          </div>

          <div className="h-60">
            <p className="text-xs font-medium text-slate-500 mb-2">Soil Temperature (°C) & Salinity (mS/cm) Over Time</p>
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={data.charts.series}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                <XAxis dataKey="label" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                <Legend />
                <Line type="monotone" dataKey="temperature" name="Soil Temp (°C)" stroke="#F59E0B" strokeWidth={2} dot={false} connectNulls />
                <Line type="monotone" dataKey="salinity" name="Soil Salinity (mS/cm)" stroke="#8B5CF6" strokeWidth={2} dot={false} connectNulls />
              </LineChart>
            </ResponsiveContainer>
          </div>

          <div className="h-60">
            <p className="text-xs font-medium text-slate-500 mb-2">Water Consumption Over Time (Liters)</p>
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.charts.series}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                <XAxis dataKey="label" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                <Legend />
                <Bar dataKey="water_liters" name="Water (L)" fill="#3B82F6" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>

          <div className="h-60">
            <p className="text-xs font-medium text-slate-500 mb-2">Irrigation Operations Per Day</p>
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.charts.series}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                <XAxis dataKey="label" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                <Legend />
                <Bar dataKey="irrigations" name="Irrigations" fill="#22C55E" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Recent Activity */}
      <div className="card-surface p-5">
        <h2 className="text-base font-semibold text-slate-900 mb-3">{t.dashboard.recentActivity}</h2>
        {data.recent_activity.length === 0 ? (
          <p className="text-sm text-slate-500">No robot activity recorded yet.</p>
        ) : (
          <div className="divide-y divide-slate-100">
            {data.recent_activity.map((ev) => (
              <div key={ev.id} className="py-2.5 flex flex-wrap items-center justify-between gap-2 text-sm">
                <div className="flex items-center gap-2.5">
                  <StatusBadge status={ev.severity} />
                  <span className="font-medium text-slate-800">{ev.description}</span>
                </div>
                <span className="text-xs text-slate-400">{new Date(ev.created_at).toLocaleString()}</span>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
};
