import React from "react";

interface StatusBadgeProps {
  status: string;
  label?: string;
}

const STYLE_MAP: Record<string, string> = {
  healthy: "bg-green-50 text-green-700 border-green-200",
  normal: "bg-green-50 text-green-700 border-green-200",
  full: "bg-green-50 text-green-700 border-green-200",
  irrigated: "bg-emerald-50 text-emerald-700 border-emerald-200",
  online: "bg-green-50 text-green-700 border-green-200",
  connected: "bg-green-50 text-green-700 border-green-200",
  completed: "bg-green-50 text-green-700 border-green-200",
  executed: "bg-green-50 text-green-700 border-green-200",

  needs_water: "bg-amber-50 text-amber-700 border-amber-200",
  low: "bg-amber-50 text-amber-700 border-amber-200",
  warning: "bg-amber-50 text-amber-700 border-amber-200",
  high: "bg-amber-50 text-amber-700 border-amber-200",
  paused: "bg-amber-50 text-amber-700 border-amber-200",
  pending: "bg-blue-50 text-blue-700 border-blue-200",
  sent: "bg-blue-50 text-blue-700 border-blue-200",
  running: "bg-blue-50 text-blue-700 border-blue-200",
  inspecting: "bg-blue-50 text-blue-700 border-blue-200",
  irrigating: "bg-blue-50 text-blue-700 border-blue-200",

  critical: "bg-red-50 text-red-700 border-red-200",
  empty: "bg-red-50 text-red-700 border-red-200",
  failed: "bg-red-50 text-red-700 border-red-200",
  aborted: "bg-red-50 text-red-700 border-red-200",
  emergency_stopped: "bg-red-100 text-red-800 border-red-300",
  offline: "bg-red-50 text-red-700 border-red-200",
  error: "bg-red-50 text-red-700 border-red-200",

  not_connected: "bg-slate-100 text-slate-600 border-slate-200",
  not_inspected: "bg-slate-100 text-slate-600 border-slate-200",
  sensor_unavailable: "bg-slate-100 text-slate-600 border-slate-200",
  unavailable: "bg-slate-100 text-slate-600 border-slate-200",
  idle: "bg-slate-100 text-slate-700 border-slate-200",
  expired: "bg-slate-100 text-slate-500 border-slate-200",
};

export const StatusBadge: React.FC<StatusBadgeProps> = ({ status, label }) => {
  const key = status.toLowerCase();
  const cls = STYLE_MAP[key] || "bg-slate-100 text-slate-700 border-slate-200";
  const text = label || status.replace(/_/g, " ");
  return (
    <span className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium border capitalize ${cls}`}>
      {text}
    </span>
  );
};
