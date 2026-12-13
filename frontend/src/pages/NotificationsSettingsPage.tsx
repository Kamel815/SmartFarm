import React, { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bell, CheckCheck, Save, SlidersHorizontal } from "lucide-react";
import { apiRequest } from "../services/api";
import { useLanguage } from "../contexts/LanguageContext";
import { useToast } from "../contexts/ToastContext";
import { FarmSettings, NotificationItem } from "../types";
import { SkeletonCard } from "../components/common/SkeletonCard";
import { StatusBadge } from "../components/common/StatusBadge";

export const NotificationsSettingsPage: React.FC = () => {
  const { t } = useLanguage();
  const { showToast } = useToast();
  const queryClient = useQueryClient();
  const [category, setCategory] = useState("all");
  const [activeTab, setActiveTab] = useState<"alerts" | "settings">("alerts");

  const { data: notifications = [], isLoading } = useQuery<NotificationItem[]>({
    queryKey: ["notifications", category],
    queryFn: () => apiRequest(`/api/notifications?category=${category}`),
  });

  const { data: farmSettings } = useQuery<FarmSettings>({
    queryKey: ["settings"],
    queryFn: () => apiRequest("/api/settings"),
  });

  const [threshForm, setThreshForm] = useState({
    moisture_threshold: 35,
    target_moisture: 60,
    salinity_warning_threshold: 2.5,
    temp_min_threshold: 12,
    temp_max_threshold: 35,
    tank_low_threshold: 20,
    tank_empty_threshold: 8,
    obstacle_stop_distance_cm: 20,
  });

  useEffect(() => {
    if (farmSettings) {
      setThreshForm({
        moisture_threshold: farmSettings.moisture_threshold,
        target_moisture: farmSettings.target_moisture,
        salinity_warning_threshold: farmSettings.salinity_warning_threshold ?? 2.5,
        temp_min_threshold: farmSettings.temp_min_threshold ?? 12,
        temp_max_threshold: farmSettings.temp_max_threshold ?? 35,
        tank_low_threshold: farmSettings.tank_low_threshold,
        tank_empty_threshold: farmSettings.tank_empty_threshold,
        obstacle_stop_distance_cm: farmSettings.obstacle_stop_distance_cm,
      });
    }
  }, [farmSettings]);

  const markReadMutation = useMutation({
    mutationFn: (id: number) => apiRequest(`/api/notifications/${id}/read`, { method: "PATCH" }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["notifications"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard"] });
    },
  });

  const markAllMutation = useMutation({
    mutationFn: () => apiRequest("/api/notifications/read-all", { method: "PATCH" }),
    onSuccess: () => {
      showToast("success", "All notifications marked as read");
      queryClient.invalidateQueries({ queryKey: ["notifications"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard"] });
    },
  });

  const saveSettingsMutation = useMutation({
    mutationFn: () =>
      apiRequest("/api/settings", {
        method: "PUT",
        body: JSON.stringify({
          ...(farmSettings || {}),
          ...threshForm,
        }),
      }),
    onSuccess: () => {
      showToast("success", "Threshold Settings Updated");
      queryClient.invalidateQueries({ queryKey: ["settings"] });
      queryClient.invalidateQueries({ queryKey: ["sensors"] });
    },
    onError: (e: Error) => showToast("error", "Save Failed", e.message),
  });

  if (isLoading) return <SkeletonCard lines={5} />;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl sm:text-2xl font-bold text-slate-900">{t.pages.alertsTitle}</h1>
          <p className="text-sm text-slate-500">{t.pages.alertsSubtitle}</p>
        </div>

        <div className="flex items-center gap-2">
          <div className="inline-flex rounded-xl border border-slate-200 p-1 bg-white">
            <button
              onClick={() => setActiveTab("alerts")}
              className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold ${
                activeTab === "alerts" ? "bg-[#14532D] text-white" : "text-slate-600"
              }`}
            >
              <Bell className="w-3.5 h-3.5" /> Alerts
            </button>
            <button
              onClick={() => setActiveTab("settings")}
              className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold ${
                activeTab === "settings" ? "bg-[#14532D] text-white" : "text-slate-600"
              }`}
            >
              <SlidersHorizontal className="w-3.5 h-3.5" /> Thresholds
            </button>
          </div>

          {activeTab === "alerts" && (
            <button
              onClick={() => markAllMutation.mutate()}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg border border-slate-200 bg-white text-sm font-medium hover:bg-slate-50"
            >
              <CheckCheck className="w-4 h-4 text-[#14532D]" /> Mark All Read
            </button>
          )}
        </div>
      </div>

      {activeTab === "alerts" ? (
        <>
          <div className="inline-flex rounded-xl border border-slate-200 p-1 bg-white">
            {[
              { key: "all", label: "All Alerts" },
              { key: "agricultural", label: "Agricultural" },
              { key: "hardware", label: "Hardware" },
              { key: "system", label: "System" },
            ].map((tab) => (
              <button
                key={tab.key}
                onClick={() => setCategory(tab.key)}
                className={`px-3.5 py-1.5 rounded-lg text-xs font-semibold ${
                  category === tab.key ? "bg-[#14532D] text-white" : "text-slate-600 hover:text-slate-900"
                }`}
              >
                {tab.label}
              </button>
            ))}
          </div>

          <div className="card-surface divide-y divide-slate-100">
            {notifications.length === 0 ? (
              <div className="p-8 text-center text-sm text-slate-500">No alerts in this category.</div>
            ) : (
              notifications.map((n) => (
                <div
                  key={n.id}
                  className={`p-4 flex flex-wrap items-start justify-between gap-3 ${
                    n.is_read ? "bg-white" : "bg-green-50/40"
                  }`}
                >
                  <div className="flex items-start gap-3">
                    <Bell className={`w-4 h-4 mt-1 ${n.severity === "critical" ? "text-red-500" : "text-amber-500"}`} />
                    <div>
                      <div className="flex flex-wrap items-center gap-2">
                        <p className="text-sm font-semibold text-slate-900">{n.title}</p>
                        <StatusBadge status={n.severity} />
                        <span className="text-[11px] uppercase font-medium text-slate-400">{n.category}</span>
                      </div>
                      <p className="text-sm text-slate-600 mt-1">{n.message}</p>
                      <p className="text-xs text-slate-400 mt-1">{new Date(n.created_at).toLocaleString()}</p>
                    </div>
                  </div>
                  {!n.is_read && (
                    <button
                      onClick={() => markReadMutation.mutate(n.id)}
                      className="text-xs font-semibold text-[#14532D] hover:underline"
                    >
                      Mark read
                    </button>
                  )}
                </div>
              ))
            )}
          </div>
        </>
      ) : (
        <div className="card-surface p-6 space-y-4">
          <h2 className="text-base font-semibold">Configurable Agricultural & Safety Thresholds</h2>
          <p className="text-xs text-slate-500">
            Customize sensor classification thresholds according to your specific crop type, soil characteristics, and rover obstacle clearance.
          </p>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 text-sm">
            <div>
              <label className="block text-xs font-medium text-slate-600 mb-1">Moisture Trigger (%)</label>
              <input type="number" value={threshForm.moisture_threshold} onChange={(e) => setThreshForm({ ...threshForm, moisture_threshold: Number(e.target.value) })} className="w-full px-3 py-2 rounded-lg border border-slate-200" />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-600 mb-1">Target Moisture (%)</label>
              <input type="number" value={threshForm.target_moisture} onChange={(e) => setThreshForm({ ...threshForm, target_moisture: Number(e.target.value) })} className="w-full px-3 py-2 rounded-lg border border-slate-200" />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-600 mb-1">Salinity Warning (mS/cm)</label>
              <input type="number" step="0.1" value={threshForm.salinity_warning_threshold} onChange={(e) => setThreshForm({ ...threshForm, salinity_warning_threshold: Number(e.target.value) })} className="w-full px-3 py-2 rounded-lg border border-slate-200" />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-600 mb-1">Obstacle Stop Distance (cm)</label>
              <input type="number" value={threshForm.obstacle_stop_distance_cm} onChange={(e) => setThreshForm({ ...threshForm, obstacle_stop_distance_cm: Number(e.target.value) })} className="w-full px-3 py-2 rounded-lg border border-slate-200" />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-600 mb-1">Min Soil Temp (°C)</label>
              <input type="number" value={threshForm.temp_min_threshold} onChange={(e) => setThreshForm({ ...threshForm, temp_min_threshold: Number(e.target.value) })} className="w-full px-3 py-2 rounded-lg border border-slate-200" />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-600 mb-1">Max Soil Temp (°C)</label>
              <input type="number" value={threshForm.temp_max_threshold} onChange={(e) => setThreshForm({ ...threshForm, temp_max_threshold: Number(e.target.value) })} className="w-full px-3 py-2 rounded-lg border border-slate-200" />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-600 mb-1">Water Tank Low Warning (%)</label>
              <input type="number" value={threshForm.tank_low_threshold} onChange={(e) => setThreshForm({ ...threshForm, tank_low_threshold: Number(e.target.value) })} className="w-full px-3 py-2 rounded-lg border border-slate-200" />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-600 mb-1">Water Tank Empty Lock (%)</label>
              <input type="number" value={threshForm.tank_empty_threshold} onChange={(e) => setThreshForm({ ...threshForm, tank_empty_threshold: Number(e.target.value) })} className="w-full px-3 py-2 rounded-lg border border-slate-200" />
            </div>
          </div>
          <div className="flex justify-end">
            <button
              onClick={() => saveSettingsMutation.mutate()}
              className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-[#14532D] text-white text-sm font-semibold hover:bg-[#0F3F22]"
            >
              <Save className="w-4 h-4" /> Save Thresholds
            </button>
          </div>
        </div>
      )}
    </div>
  );
};
