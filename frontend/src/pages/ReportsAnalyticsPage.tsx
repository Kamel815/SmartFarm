import React, { useState } from "react";
import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { AlertCircle, BrainCircuit, Download, FileSpreadsheet, FileText } from "lucide-react";
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { apiRequest, downloadReportFile } from "../services/api";
import { useLanguage } from "../contexts/LanguageContext";
import { useToast } from "../contexts/ToastContext";
import { SkeletonCard } from "../components/common/SkeletonCard";
import { StatusBadge } from "../components/common/StatusBadge";

interface ReportData {
  report_type: string;
  farm_id: number;
  farm_name: string;
  is_demo: boolean;
  total_plants: number;
  plants_inspected: number;
  plants_irrigated: number;
  plants_no_irrigation_required: number;
  failed_irrigation_operations: number;
  total_water_consumed_liters: number;
  avg_soil_moisture: number | null;
  avg_soil_temperature: number | null;
  avg_soil_salinity: number | null;
  robot_operating_minutes: number;
  daily_breakdown: Array<{ date: string; irrigations: number; water_liters: number; inspections: number }>;
  most_irrigated_plants: Array<{ plant_code: string; irrigations: number; water_ml: number }>;
  system_errors: Array<{ event_type: string; description: string; severity: string; created_at: string }>;
  plants_table: Array<{
    plant_id: number;
    plant_code: string;
    name: string;
    status: string;
    inspections: number;
    irrigations: number;
    failed_irrigations: number;
    latest_moisture: number | null;
    water_consumed_ml: number;
    water_amount_type: string;
  }>;
}

interface AnalyticsData {
  anomalies: Array<{ reading_id: number; plant_id: number | null; value: number; reason: string; recorded_at: string }>;
  forecasts: Array<{ plant_code: string; predicted_hours_until_needed: number | null; recommendation: string }>;
  ai_module_status: { mode: string; ml_ready: boolean; description: string };
}

export const ReportsAnalyticsPage: React.FC = () => {
  const { t } = useLanguage();
  const { showToast } = useToast();
  const [reportType, setReportType] = useState<"daily" | "weekly" | "monthly">("daily");

  const { data: report, isLoading } = useQuery<ReportData>({
    queryKey: ["reports", reportType],
    queryFn: () => apiRequest(`/api/reports/${reportType}`),
  });

  const { data: analytics } = useQuery<AnalyticsData>({
    queryKey: ["analytics"],
    queryFn: () => apiRequest("/api/analytics/overview?days=30"),
  });

  const handleExport = async (fmt: "pdf" | "excel" | "csv") => {
    try {
      const ext = fmt === "excel" ? "xlsx" : fmt;
      await downloadReportFile(`/api/reports/export/${fmt}?report_type=${reportType}`, `smartfarm_${reportType}_report.${ext}`);
      showToast("success", `Exported ${ext.toUpperCase()} Report`);
    } catch (e: unknown) {
      showToast("error", "Export Failed", e instanceof Error ? e.message : "Download failed");
    }
  };

  if (isLoading || !report) return <SkeletonCard lines={6} />;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl sm:text-2xl font-bold text-slate-900">{t.pages.reportsTitle}</h1>
          <p className="text-sm text-slate-500">
            {report.farm_name} • {report.is_demo ? "Calculated from Simulated Demo Records" : "Calculated from Real Hardware Telemetry"}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            onClick={() => handleExport("pdf")}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-[#14532D] text-white text-xs font-semibold hover:bg-[#0F3F22]"
          >
            <FileText className="w-4 h-4" /> PDF
          </button>
          <button
            onClick={() => handleExport("excel")}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-emerald-600 text-white text-xs font-semibold hover:bg-emerald-700"
          >
            <FileSpreadsheet className="w-4 h-4" /> Excel (.xlsx)
          </button>
          <button
            onClick={() => handleExport("csv")}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg border border-slate-200 bg-white text-slate-700 text-xs font-semibold hover:bg-slate-50"
          >
            <Download className="w-4 h-4" /> CSV
          </button>
        </div>
      </div>

      {/* Period Selector */}
      <div className="inline-flex rounded-xl border border-slate-200 p-1 bg-white">
        {(["daily", "weekly", "monthly"] as const).map((t) => (
          <button
            key={t}
            onClick={() => setReportType(t)}
            className={`px-4 py-1.5 rounded-lg text-sm font-medium capitalize ${
              reportType === t ? "bg-[#14532D] text-white" : "text-slate-600 hover:text-slate-900"
            }`}
          >
            {t} Report
          </button>
        ))}
      </div>

      {/* Summary Metrics */}
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
        {[
          { label: "Total Plants", val: report.total_plants },
          { label: "Inspected", val: report.plants_inspected },
          { label: "Irrigated", val: report.plants_irrigated },
          { label: "No Water Needed", val: report.plants_no_irrigation_required },
          { label: "Failed Ops", val: report.failed_irrigation_operations },
          { label: "Water Consumed", val: `${report.total_water_consumed_liters.toFixed(2)} L` },
        ].map((m) => (
          <div key={m.label} className="card-surface p-4">
            <p className="text-xs text-slate-500">{m.label}</p>
            <p className="text-xl font-bold text-slate-900 mt-1">{m.val}</p>
          </div>
        ))}
      </div>

      {/* Breakdown Chart + Future AI Readiness */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        <div className="lg:col-span-2 card-surface p-5">
          <h2 className="text-base font-semibold mb-3">Irrigation & Water Consumption Breakdown</h2>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={report.daily_breakdown}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                <XAxis dataKey="date" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                <Legend />
                <Bar dataKey="irrigations" name="Irrigations" fill="#14532D" radius={[4, 4, 0, 0]} />
                <Bar dataKey="water_liters" name="Water (L)" fill="#3B82F6" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="card-surface p-5 space-y-3">
          <h2 className="text-base font-semibold flex items-center gap-2">
            <BrainCircuit className="w-4 h-4 text-[#14532D]" />
            <span>Analytics & AI Readiness</span>
          </h2>
          <p className="text-xs text-slate-600">{analytics?.ai_module_status.description}</p>
          <div className="space-y-2 max-h-48 overflow-y-auto text-xs">
            {(analytics?.forecasts || []).slice(0, 6).map((f) => (
              <div key={f.plant_code} className="p-2.5 rounded-lg bg-slate-50 border border-slate-100">
                <span className="font-mono font-semibold text-[#14532D]">{f.plant_code}</span>
                <p className="text-slate-600 mt-0.5">{f.recommendation}</p>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Most Irrigated Plants & System Errors */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <div className="card-surface p-5">
          <h2 className="text-base font-semibold mb-3">Most Frequently Irrigated Plants</h2>
          {report.most_irrigated_plants.length === 0 ? (
            <p className="text-sm text-slate-500">No completed irrigation events in this period.</p>
          ) : (
            <div className="space-y-2 text-xs">
              {report.most_irrigated_plants.map((p) => (
                <div key={p.plant_code} className="flex items-center justify-between py-1.5 border-b border-slate-100">
                  <span className="font-mono font-semibold text-[#14532D]">{p.plant_code}</span>
                  <span>{p.irrigations} cycles • {p.water_ml} mL</span>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="card-surface p-5">
          <h2 className="text-base font-semibold mb-3 flex items-center gap-2">
            <AlertCircle className="w-4 h-4 text-amber-600" />
            <span>System & Hardware Warnings</span>
          </h2>
          {report.system_errors.length === 0 ? (
            <p className="text-sm text-slate-500">No warnings or failures recorded in this period.</p>
          ) : (
            <div className="space-y-2 max-h-48 overflow-y-auto text-xs">
              {report.system_errors.map((err, i) => (
                <div key={i} className="p-2 rounded-lg bg-slate-50 border border-slate-100 flex items-start justify-between gap-2">
                  <div>
                    <p className="font-semibold text-slate-800">{err.description}</p>
                    <p className="text-slate-400 mt-0.5">{new Date(err.created_at).toLocaleString()}</p>
                  </div>
                  <StatusBadge status={err.severity} />
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* Detailed Plant Table */}
      <div className="card-surface p-5">
        <h2 className="text-base font-semibold mb-3">Plant-Level Report Table</h2>
        <div className="overflow-x-auto max-h-96">
          <table className="w-full text-sm">
            <thead className="bg-slate-50 text-xs text-slate-600 uppercase border-y border-slate-200 sticky top-0">
              <tr>
                <th className="py-2.5 px-3 text-start">Plant ID</th>
                <th className="py-2.5 px-3 text-start">Status</th>
                <th className="py-2.5 px-3 text-start">Inspections</th>
                <th className="py-2.5 px-3 text-start">Irrigations</th>
                <th className="py-2.5 px-3 text-start">Failed</th>
                <th className="py-2.5 px-3 text-start">Latest Moisture</th>
                <th className="py-2.5 px-3 text-start">Water (mL)</th>
                <th className="py-2.5 px-3 text-end">Plant Report</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {report.plants_table.map((row) => (
                <tr key={row.plant_id}>
                  <td className="py-2 px-3 font-mono font-semibold">{row.plant_code}</td>
                  <td className="py-2 px-3"><StatusBadge status={row.status} /></td>
                  <td className="py-2 px-3">{row.inspections}</td>
                  <td className="py-2 px-3">{row.irrigations}</td>
                  <td className="py-2 px-3">{row.failed_irrigations}</td>
                  <td className="py-2 px-3">{row.latest_moisture !== null ? `${row.latest_moisture}%` : "N/A"}</td>
                  <td className="py-2 px-3">
                    {row.water_consumed_ml} mL <span className="text-xs text-slate-400">({row.water_amount_type})</span>
                  </td>
                  <td className="py-2 px-3 text-end">
                    <Link to={`/plants/${row.plant_id}`} className="text-xs font-semibold text-[#14532D] hover:underline">
                      View →
                    </Link>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
