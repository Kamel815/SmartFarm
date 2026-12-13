import React, { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, Droplets, Save } from "lucide-react";
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { apiRequest } from "../services/api";
import { useToast } from "../contexts/ToastContext";
import { Plant } from "../types";
import { SkeletonCard } from "../components/common/SkeletonCard";
import { StatusBadge } from "../components/common/StatusBadge";

interface PlantHistoryResponse {
  plant: Plant;
  moisture_history: Array<{ recorded_at: string; value: number; status: string }>;
  temperature_history: Array<{ recorded_at: string; value: number; status: string }>;
  salinity_history: Array<{ recorded_at: string; value: number; status: string }>;
  irrigation_history: Array<{
    id: number;
    started_at: string;
    duration_seconds: number;
    water_amount_ml: number | null;
    water_amount_type: string;
    moisture_before: number | null;
    moisture_after: number | null;
    status: string;
    failure_reason: string | null;
  }>;
  water_totals: { measured_ml: number; estimated_ml: number; total_ml: number };
}

export const PlantDetailsPage: React.FC = () => {
  const { plantId } = useParams();
  const { showToast } = useToast();
  const queryClient = useQueryClient();
  const [nameInput, setNameInput] = useState("");
  const [plantTypeInput, setPlantTypeInput] = useState("");
  const [routeOrderInput, setRouteOrderInput] = useState("");
  const [thresholdInput, setThresholdInput] = useState("");
  const [targetInput, setTargetInput] = useState("");

  const { data, isLoading } = useQuery<PlantHistoryResponse>({
    queryKey: ["plant-history", plantId],
    queryFn: () => apiRequest(`/api/plants/${plantId}/history`),
  });

  const updateMutation = useMutation({
    mutationFn: () =>
      apiRequest(`/api/plants/${plantId}`, {
        method: "PUT",
        body: JSON.stringify({
          ...(nameInput.trim() ? { name: nameInput.trim() } : {}),
          ...(plantTypeInput.trim() ? { plant_type: plantTypeInput.trim() } : {}),
          ...(routeOrderInput ? { route_order: Number(routeOrderInput) } : {}),
          moisture_threshold: thresholdInput ? Number(thresholdInput) : null,
          target_moisture: targetInput ? Number(targetInput) : null,
        }),
      }),
    onSuccess: () => {
      showToast("success", "Plant Information & Thresholds Updated");
      queryClient.invalidateQueries({ queryKey: ["plant-history", plantId] });
      queryClient.invalidateQueries({ queryKey: ["plants"] });
    },
    onError: (e: Error) => showToast("error", "Update Failed", e.message),
  });

  if (isLoading || !data) return <SkeletonCard lines={6} />;

  const p = data.plant;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <Link to="/farms" className="p-2 rounded-lg border border-slate-200 bg-white hover:bg-slate-50">
            <ArrowLeft className="w-4 h-4" />
          </Link>
          <div>
            <div className="flex items-center gap-2">
              <h1 className="text-xl font-bold text-slate-900 font-mono">{p.plant_code}</h1>
              <StatusBadge status={p.current_status} />
            </div>
            <p className="text-sm text-slate-500">
              {p.name} • {p.plant_type} • Route #{p.route_order}
            </p>
          </div>
        </div>
      </div>

      {/* Latest Readings & Water Totals */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="card-surface p-4">
          <p className="text-xs text-slate-500">Latest Soil Moisture</p>
          <p className="text-2xl font-bold mt-1">{p.latest_moisture !== null ? `${p.latest_moisture}%` : "Unavailable"}</p>
        </div>
        <div className="card-surface p-4">
          <p className="text-xs text-slate-500">Soil Temp / Salinity</p>
          <p className="text-sm font-semibold mt-2 text-slate-700">
            Temp: {p.latest_temperature !== null ? `${p.latest_temperature} °C` : "Not Connected"}
          </p>
          <p className="text-sm font-semibold text-slate-700">
            EC: {p.latest_salinity !== null ? `${p.latest_salinity} mS/cm` : "Not Connected"}
          </p>
        </div>
        <div className="card-surface p-4">
          <p className="text-xs text-slate-500">Measured Water Used</p>
          <p className="text-2xl font-bold mt-1 text-blue-700">{data.water_totals.measured_ml.toFixed(0)} mL</p>
          <p className="text-[11px] text-slate-400">From flow sensor (if installed)</p>
        </div>
        <div className="card-surface p-4">
          <p className="text-xs text-slate-500">Estimated Water Used</p>
          <p className="text-2xl font-bold mt-1 text-emerald-700">{data.water_totals.estimated_ml.toFixed(0)} mL</p>
          <p className="text-[11px] text-slate-400">Calculated from pump flow rate × runtime</p>
        </div>
      </div>

      {/* Moisture History Chart + Threshold Override */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        <div className="lg:col-span-2 card-surface p-5">
          <h2 className="text-base font-semibold mb-3">Moisture History</h2>
          {data.moisture_history.length === 0 ? (
            <p className="text-sm text-slate-500">No moisture measurements recorded for this plant yet.</p>
          ) : (
            <div className="h-60">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart
                  data={data.moisture_history.map((r) => ({
                    time: new Date(r.recorded_at).toLocaleString(),
                    value: r.value,
                  }))}
                >
                  <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                  <XAxis dataKey="time" tick={{ fontSize: 10 }} />
                  <YAxis domain={[0, 100]} tick={{ fontSize: 11 }} />
                  <Tooltip />
                  <Line type="monotone" dataKey="value" name="Moisture (%)" stroke="#14532D" strokeWidth={2} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>

        <div className="card-surface p-5 space-y-3">
          <h2 className="text-base font-semibold">Edit Plant & Thresholds</h2>
          <div>
            <label className="block text-xs text-slate-600 mb-1">Plant Name (current: {p.name})</label>
            <input
              type="text"
              value={nameInput}
              onChange={(e) => setNameInput(e.target.value)}
              placeholder={p.name}
              className="w-full px-3 py-1.5 rounded-lg border border-slate-200 text-sm"
            />
          </div>
          <div className="grid grid-cols-2 gap-2">
            <div>
              <label className="block text-xs text-slate-600 mb-1">Plant Type</label>
              <input
                type="text"
                value={plantTypeInput}
                onChange={(e) => setPlantTypeInput(e.target.value)}
                placeholder={p.plant_type}
                className="w-full px-3 py-1.5 rounded-lg border border-slate-200 text-sm"
              />
            </div>
            <div>
              <label className="block text-xs text-slate-600 mb-1">Route Order (#{p.route_order})</label>
              <input
                type="number"
                min={1}
                value={routeOrderInput}
                onChange={(e) => setRouteOrderInput(e.target.value)}
                placeholder={String(p.route_order)}
                className="w-full px-3 py-1.5 rounded-lg border border-slate-200 text-sm"
              />
            </div>
          </div>
          <div>
            <label className="block text-xs text-slate-600 mb-1">Moisture Trigger (%) ({p.moisture_threshold ?? "Farm Default"})</label>
            <input
              type="number"
              value={thresholdInput}
              onChange={(e) => setThresholdInput(e.target.value)}
              placeholder="Leave blank for farm default"
              className="w-full px-3 py-1.5 rounded-lg border border-slate-200 text-sm"
            />
          </div>
          <div>
            <label className="block text-xs text-slate-600 mb-1">Target Moisture (%) ({p.target_moisture ?? "Farm Default"})</label>
            <input
              type="number"
              value={targetInput}
              onChange={(e) => setTargetInput(e.target.value)}
              placeholder="Leave blank for farm default"
              className="w-full px-3 py-1.5 rounded-lg border border-slate-200 text-sm"
            />
          </div>
          <button
            onClick={() => updateMutation.mutate()}
            className="w-full inline-flex items-center justify-center gap-2 py-2 rounded-lg bg-[#14532D] text-white text-sm font-medium"
          >
            <Save className="w-4 h-4" />
            <span>Save Plant Settings</span>
          </button>
        </div>
      </div>

      {/* Irrigation History */}
      <div className="card-surface p-5">
        <h2 className="text-base font-semibold mb-3 flex items-center gap-2">
          <Droplets className="w-4 h-4 text-blue-600" />
          <span>Plant Irrigation History</span>
        </h2>
        {data.irrigation_history.length === 0 ? (
          <p className="text-sm text-slate-500">No irrigation operations recorded for {p.plant_code}.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="bg-slate-50 text-xs text-slate-600 uppercase border-y border-slate-200">
                <tr>
                  <th className="py-2.5 px-3 text-start">Started</th>
                  <th className="py-2.5 px-3 text-start">Duration</th>
                  <th className="py-2.5 px-3 text-start">Before → After</th>
                  <th className="py-2.5 px-3 text-start">Water Used</th>
                  <th className="py-2.5 px-3 text-start">Status</th>
                  <th className="py-2.5 px-3 text-start">Notes</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {data.irrigation_history.map((ev) => (
                  <tr key={ev.id}>
                    <td className="py-2.5 px-3 text-xs">{new Date(ev.started_at).toLocaleString()}</td>
                    <td className="py-2.5 px-3">{ev.duration_seconds}s</td>
                    <td className="py-2.5 px-3">
                      {ev.moisture_before ?? "—"}% → {ev.moisture_after ?? "—"}%
                    </td>
                    <td className="py-2.5 px-3">
                      {ev.water_amount_ml !== null ? `${ev.water_amount_ml} mL` : "Unavailable"}{" "}
                      <span className="text-xs text-slate-400">({ev.water_amount_type})</span>
                    </td>
                    <td className="py-2.5 px-3"><StatusBadge status={ev.status} /></td>
                    <td className="py-2.5 px-3 text-xs text-red-600">{ev.failure_reason || "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
};
