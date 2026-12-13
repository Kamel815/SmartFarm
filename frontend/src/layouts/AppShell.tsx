import React, { useEffect, useState } from "react";
import { Link, Outlet, useLocation } from "react-router-dom";
import {
  Activity,
  Bell,
  Bot,
  Droplets,
  FileBarChart,
  Globe,
  LayoutDashboard,
  LogOut,
  Menu,
  Sprout,
  Wifi,
  WifiOff,
  X,
} from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import { useAuth } from "../contexts/AuthContext";
import { useLanguage } from "../contexts/LanguageContext";
import { useRealtime } from "../contexts/RealtimeContext";
import { apiRequest } from "../services/api";

export const AppShell: React.FC = () => {
  const { user, logout } = useAuth();
  const { lang, setLang, t } = useLanguage();
  const { wsConnected } = useRealtime();
  const location = useLocation();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [clock, setClock] = useState(() => new Date().toLocaleString());

  useEffect(() => {
    const timer = setInterval(() => setClock(new Date().toLocaleString()), 30000);
    return () => clearInterval(timer);
  }, []);

  const { data: dash } = useQuery<{
    active_farm?: { is_demo?: boolean; name?: string } | null;
    robot?: { hardware_mode?: string; connection_status?: string } | null;
    unread_notifications?: number;
  }>({
    queryKey: ["dashboard", "shell"],
    queryFn: () => apiRequest("/api/dashboard/overview?range=24h"),
    refetchInterval: 20000,
  });

  const isDemo = dash?.robot?.hardware_mode === "demo" || dash?.active_farm?.is_demo;
  const unreadCount = dash?.unread_notifications ?? 0;

  const navItems = [
    { path: "/", label: t.nav.dashboard, icon: LayoutDashboard },
    { path: "/farms", label: t.nav.farms, icon: Sprout },
    { path: "/sensors", label: t.nav.sensors, icon: Activity },
    { path: "/robot", label: t.nav.robot, icon: Bot },
    { path: "/irrigation", label: t.nav.irrigation, icon: Droplets },
    { path: "/reports", label: t.nav.reports, icon: FileBarChart },
    { path: "/notifications", label: t.nav.notifications, icon: Bell },
  ];

  const isActive = (p: string) => (p === "/" ? location.pathname === "/" : location.pathname.startsWith(p));

  const sidebarContent = (
    <div className="flex flex-col h-full bg-[#14532D] text-white">
      <div className="px-5 py-5 flex items-center justify-between border-b border-white/10">
        <div className="flex items-center gap-2.5">
          <div className="w-9 h-9 rounded-lg bg-[#22C55E] flex items-center justify-center text-[#14532D] font-bold">
            <Sprout className="w-5 h-5" />
          </div>
          <div>
            <p className="font-bold text-base leading-tight">{t.appName}</p>
            <p className="text-[11px] text-green-200/80">Smart Irrigation IoT</p>
          </div>
        </div>
        <button onClick={() => setMobileOpen(false)} className="lg:hidden text-green-200 hover:text-white">
          <X className="w-5 h-5" />
        </button>
      </div>

      <nav className="flex-1 px-3 py-4 space-y-1 overflow-y-auto">
        {navItems.map((item) => {
          const Icon = item.icon;
          const active = isActive(item.path);
          return (
            <Link
              key={item.path}
              to={item.path}
              onClick={() => setMobileOpen(false)}
              className={`flex items-center gap-3 px-3.5 py-2.5 rounded-lg text-sm font-medium transition-colors ${
                active ? "bg-white/15 text-white" : "text-green-100/80 hover:bg-white/10 hover:text-white"
              }`}
            >
              <Icon className="w-4 h-4 shrink-0" />
              <span className="truncate">{item.label}</span>
              {item.path === "/notifications" && unreadCount > 0 && (
                <span className="ms-auto bg-red-500 text-white text-[11px] font-bold px-1.5 py-0.5 rounded-full">
                  {unreadCount}
                </span>
              )}
            </Link>
          );
        })}
      </nav>

      <div className="p-4 border-t border-white/10 text-xs text-green-100/80 space-y-2">
        <div className="flex items-center justify-between">
          <span>{user?.name}</span>
          <button
            onClick={logout}
            className="inline-flex items-center gap-1 text-green-200 hover:text-white"
            title={t.common.logout}
          >
            <LogOut className="w-4 h-4" />
          </button>
        </div>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen flex bg-[#F8FAFC] text-[#0F172A]">
      {/* Desktop Sidebar */}
      <aside className="hidden lg:block w-64 shrink-0 sticky top-0 h-screen">{sidebarContent}</aside>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 lg:hidden flex">
          <div className="w-64 h-full">{sidebarContent}</div>
          <div className="flex-1 bg-slate-900/50" onClick={() => setMobileOpen(false)} />
        </div>
      )}

      {/* Main area */}
      <div className="flex-1 flex flex-col min-w-0">
        <header className="sticky top-0 z-30 bg-white border-b border-slate-200 px-4 sm:px-6 py-3 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <button
              onClick={() => setMobileOpen(true)}
              className="lg:hidden p-2 rounded-lg border border-slate-200 text-slate-600"
              aria-label="Open menu"
            >
              <Menu className="w-5 h-5" />
            </button>
            <div>
              <p className="text-xs text-slate-500">{clock}</p>
              <div className="flex items-center gap-2 mt-0.5">
                <span
                  className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-semibold border ${
                    isDemo
                      ? "bg-amber-50 text-amber-800 border-amber-200"
                      : "bg-emerald-50 text-emerald-800 border-emerald-200"
                  }`}
                >
                  {isDemo ? t.demoMode : t.realMode}
                </span>
              </div>
            </div>
          </div>

          <div className="flex items-center gap-2.5">
            <div
              className={`hidden sm:inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-medium border ${
                wsConnected ? "bg-green-50 text-green-700 border-green-200" : "bg-slate-100 text-slate-600 border-slate-200"
              }`}
            >
              {wsConnected ? <Wifi className="w-3.5 h-3.5" /> : <WifiOff className="w-3.5 h-3.5" />}
              <span>{wsConnected ? "Live WS" : "WS Reconnecting"}</span>
            </div>

            <Link
              to="/notifications"
              className="relative p-2 rounded-lg border border-slate-200 text-slate-600 hover:bg-slate-50"
              aria-label="Notifications"
            >
              <Bell className="w-4 h-4" />
              {unreadCount > 0 && (
                <span className="absolute -top-1 -end-1 w-4 h-4 bg-red-500 text-white text-[10px] font-bold rounded-full flex items-center justify-center">
                  {unreadCount}
                </span>
              )}
            </Link>

            <button
              onClick={() => setLang(lang === "en" ? "ar" : "en")}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-200 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              <Globe className="w-3.5 h-3.5" />
              <span>{lang === "en" ? "العربية" : "English"}</span>
            </button>

            <div className="hidden md:flex items-center gap-2 ps-2 border-s border-slate-200">
              <div className="w-8 h-8 rounded-full bg-[#14532D] text-white text-xs font-bold flex items-center justify-center">
                {user?.name?.slice(0, 2).toUpperCase() || "SF"}
              </div>
              <div className="text-xs">
                <p className="font-semibold text-slate-800">{user?.name}</p>
                <p className="text-slate-500 capitalize">{user?.role}</p>
              </div>
            </div>
          </div>
        </header>

        <main className="flex-1 p-4 sm:p-6 max-w-7xl w-full mx-auto">
          <Outlet />
        </main>
      </div>
    </div>
  );
};
