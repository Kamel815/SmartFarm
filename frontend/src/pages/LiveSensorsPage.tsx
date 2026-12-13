import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Activity, AlertTriangle, CheckCircle2, Radio, Settings2 } from "lucide-react";
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { apiRequest } from "../services/api";
import { useLanguage } from "../contexts/LanguageContext";
import { useToast } from "../contexts/ToastContext";
import { Sensor, SensorReading } from "../types";
import { SkeletonCard } from "../components/common/SkeletonCard";
import { StatusBadge } from "../components/common/StatusBadge";

export const LiveSensorsPage: React.FC = () => {
  const { t } = useLanguage();
  const { showToast } = useToast();
  const queryClient = useQueryClient();
  const [selectedType, setSelectedType] = useState("soil_moisture");

  const { data: statusData, isLoading } = useQuery<{
    total_sensors: number;
    connected_count: number;
    not_connected_count: number;
    sensors: Sensor[];
  }>({
    queryKey: ["sensors", "status"],
    queryFn: () => apiRequest("/api/sensors/status"),
    refetchInterval: 10000,
  });

  const { data: readings = [] } = useQuery<SensorReading[]>({
    queryKey: ["sensors", "readings", selectedType],
    queryFn: () => apiRequest(`/api/sensors/readings?sensor_type=${selectedType}&hours=72&limit=60`),
    refetchInterval: 10000,
  });

  const toggleSensorMutation = useMutation({
    mutationFn: ({ id, is_available }: { id: number; is_available: boolean }) =>
      apiRequest(`/api/sensors/${id}/config`, {
        method: "PUT",
        body: JSON.stringify({ is_available }),
      }),
    onSuccess: () => {
      showToast("success", "Sensor Configuration Updated");
      queryClient.invalidateQueries({ queryKey: ["sensors"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard"] });
    },
    onError: (e: Error) => showToast("error", "Update Failed", e.message),
  });

  if (isLoading || !statusData) return <SkeletonCard lines={5} />;

  const chartData = [...readings]
    .reverse()
    .map((r) => ({
      time: new Date(r.recorded_at).toLocaleTimeString(),
      value: r.value,
    }));

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl sm:text-2xl font-bold text-slate-900">{t.pages.sensorsTitle}</h1>
          <p className="text-sm text-slate-500">{t.pages.sensorsSubtitle}</p>
        </div>
        <div className="flex items-center gap-3 text-xs font-semibold">
          <span className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full bg-green-50 text-green-700 border border-green-200">
            <CheckCircle2 className="w-4 h-4" />
            {statusData.connected_count} Connected
          </span>
          <span className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full bg-slate-100 text-slate-700 border border-slate-200">
            <AlertTriangle className="w-4 h-4" />
            {statusData.not_connected_count} Not Connected
          </span>
        </div>
      </div>

      {/* 7 Sensor Cards */}
      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
        {statusData.sensors.map((s) => {
          const connected = s.is_available && s.connection_status === "connected";
          const ageSec = s.last_reading_at ? (Date.now() - new Date(s.last_reading_at).getTime()) / 1000 : null;
          const isDelayed = connected && ageSec !== null && ageSec > 180;
          return (
            <div
              key={s.id}
              onClick={() => setSelectedType(s.sensor_type)}
              className={`card-surface p-5 cursor-pointer transition border ${
                selectedType === s.sensor_type ? "ring-2 ring-[#14532D] border-[#14532D]" : "hover:border-slate-300"
              }`}
            >
              <div className="flex items-start justify-between gap-2">
                <div>
                  <p className="text-xs font-mono text-slate-400">{s.sensor_code}</p>
                  <h3 className="text-base font-semibold text-slate-900 mt-0.5">{s.sensor_name}</h3>
                  <p className="text-xs text-slate-500">{s.hardware_model}</p>
                </div>
                <StatusBadge status={connected ? (s.status_classification || "normal") : "not_connected"} />
              </div>

              <div className="mt-4 flex items-baseline justify-between">
                {connected && s.last_reading_value !== null ? (
                  <p className="text-3xl font-bold text-slate-900">
                    {s.last_reading_value} <span className="text-sm font-normal text-slate-500">{s.unit}</span>
                  </p>
                ) : (
                  <p className="text-base font-semibold text-slate-500 flex items-center gap-1.5">
                    <Radio className="w-4 h-4 text-slate-400" />
                    <span>{s.is_available ? "Data Unavailable" : "Not Connected"}</span>
                  </p>
                )}
                <span className="text-xs text-slate-400">
                  {s.last_reading_at ? new Date(s.last_reading_at).toLocaleTimeString() : "No reading"}
                  {isDelayed && <span className="ms-1.5 text-amber-600 font-semibold">({t.common.delayed})</span>}
                </span>
              </div>

              {s.is_optional && (
                <div className="mt-4 pt-3 border-t border-slate-100 flex items-center justify-between text-xs">
                  <span className="text-amber-700 font-medium">Optional Hardware Probe</span>
                  <button
                    type="button"
                    onClick={(e) => {
                      e.stopPropagation();
                      toggleSensorMutation.mutate({ id: s.id, is_available: !s.is_available });
                    }}
                    className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md border border-slate-200 hover:bg-slate-50 font-medium text-slate-700"
                  >
                    <Settings2 className="w-3.5 h-3.5" />
                    <span>{s.is_available ? "Mark Not Installed" : "Enable Probe"}</span>
                  </button>
                </div>
              )}
            </div>
          );
        })}
      </div>

      {/* Selected Sensor Historical Chart */}
      <div className="card-surface p-5">
        <div className="flex items-center justify-between mb-4">
          <div className="flex items-center gap-2">
            <Activity className="w-4 h-4 text-[#14532D]" />
            <h2 className="text-base font-semibold capitalize">{selectedType.replace(/_/g, " ")} — Live Trend</h2>
          </div>
          <span className="text-xs text-slate-500">{chartData.length} recent readings</span>
        </div>

        {chartData.length === 0 ? (
          <p className="text-sm text-slate-500 py-8 text-center">
            No live readings recorded for this sensor channel yet.
          </p>
        ) : (
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={chartData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                <XAxis dataKey="time" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                <Line type="monotone" dataKey="value" stroke="#14532D" strokeWidth={2} dot={false} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        )}
      </div>
    </div>
  );
};
