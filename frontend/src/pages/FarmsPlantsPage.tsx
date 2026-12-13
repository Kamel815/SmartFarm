import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowDown,
  ArrowUp,
  Check,
  ChevronRight,
  GripVertical,
  Plus,
  RotateCcw,
  Save,
  Search,
  Sprout,
  X,
} from "lucide-react";
import { apiRequest } from "../services/api";
import { useLanguage } from "../contexts/LanguageContext";
import { useToast } from "../contexts/ToastContext";
import { Farm, Plant } from "../types";
import { StatusBadge } from "../components/common/StatusBadge";
import { EmptyState, SkeletonCard } from "../components/common/SkeletonCard";

export const FarmsPlantsPage: React.FC = () => {
  const { t } = useLanguage();
  const { showToast } = useToast();
  const queryClient = useQueryClient();
  const [showWizard, setShowWizard] = useState(false);
  const [step, setStep] = useState(1);

  // Wizard fields
  const [farmName, setFarmName] = useState("");
  const [farmDesc, setFarmDesc] = useState("");
  const [totalPlants, setTotalPlants] = useState(30);
  const [plantType, setPlantType] = useState("Tomato");
  const [soilType, setSoilType] = useState("loamy");
  const [farmArea, setFarmArea] = useState("");
  const [rows, setRows] = useState(5);
  const [columns, setColumns] = useState(6);

  const [moistureThreshold, setMoistureThreshold] = useState(35);
  const [targetMoisture, setTargetMoisture] = useState(60);
  const [maxPumpRuntime, setMaxPumpRuntime] = useState(30);
  const [salinityWarn, setSalinityWarn] = useState(2.5);
  const [tempMin, setTempMin] = useState(12);
  const [tempMax, setTempMax] = useState(35);

  const [robotCode, setRobotCode] = useState("");
  const [robotName, setRobotName] = useState("");
  const [robotMode, setRobotMode] = useState<"AUTO" | "MANUAL">("AUTO");
  const [routeMode, setRouteMode] = useState("serpentine_rows");

  // Plant list filters & view mode
  const [selectedFarmId, setSelectedFarmId] = useState<number | undefined>(undefined);
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("all");
  const [viewMode, setViewMode] = useState<"table" | "grid" | "route">("table");

  // Add Plant Modal state
  const [showAddPlant, setShowAddPlant] = useState(false);
  const [newPlantCode, setNewPlantCode] = useState("");
  const [newPlantName, setNewPlantName] = useState("");
  const [newPlantType, setNewPlantType] = useState("");
  const [newPlantRow, setNewPlantRow] = useState("");
  const [newPlantCol, setNewPlantCol] = useState("");
  const [newPlantRouteOrder, setNewPlantRouteOrder] = useState("");
  const [newPlantMoistureMin, setNewPlantMoistureMin] = useState("");
  const [newPlantMoistureTarget, setNewPlantMoistureTarget] = useState("");
  const [newPlantSalinityWarn, setNewPlantSalinityWarn] = useState("");
  const [newPlantTempMin, setNewPlantTempMin] = useState("");
  const [newPlantTempMax, setNewPlantTempMax] = useState("");
  const [newPlantNotes, setNewPlantNotes] = useState("");
  const [addPlantError, setAddPlantError] = useState<string | null>(null);

  // Batch Route Reordering state
  const [routeDraft, setRouteDraft] = useState<Plant[]>([]);
  const [routeDirty, setRouteDirty] = useState(false);
  const [draggedIndex, setDraggedIndex] = useState<number | null>(null);

  const { data: farms = [], isLoading: farmsLoading } = useQuery<Farm[]>({
    queryKey: ["farms"],
    queryFn: () => apiRequest("/api/farms"),
  });

  const activeFarm = farms.find((f) => f.id === selectedFarmId) || farms[0];

  const { data: plants = [], isLoading: plantsLoading } = useQuery<Plant[]>({
    queryKey: ["plants", activeFarm?.id, search, statusFilter],
    enabled: Boolean(activeFarm?.id),
    queryFn: () => {
      const p = new URLSearchParams();
      if (search) p.set("search", search);
      if (statusFilter !== "all") p.set("status", statusFilter);
      return apiRequest(`/api/farms/${activeFarm!.id}/plants?${p.toString()}`);
    },
  });

  // Full unfiltered plant list for accurate batch route reordering
  const { data: fullRoutePlants = [] } = useQuery<Plant[]>({
    queryKey: ["plants", activeFarm?.id, "full-route"],
    enabled: Boolean(activeFarm?.id) && viewMode === "route",
    queryFn: () => apiRequest(`/api/farms/${activeFarm!.id}/plants`),
  });

  useEffect(() => {
    if (viewMode === "route" && !routeDirty) {
      setRouteDraft(fullRoutePlants);
    }
  }, [fullRoutePlants, viewMode, routeDirty]);

  const openAddPlantModal = () => {
    setNewPlantCode("");
    setNewPlantName("");
    setNewPlantType(activeFarm?.plant_type || "Tomato");
    setNewPlantRow("");
    setNewPlantCol("");
    setNewPlantRouteOrder("");
    setNewPlantMoistureMin("");
    setNewPlantMoistureTarget("");
    setNewPlantSalinityWarn("");
    setNewPlantTempMin("");
    setNewPlantTempMax("");
    setNewPlantNotes("");
    setAddPlantError(null);
    setShowAddPlant(true);
  };

  const addPlantMutation = useMutation({
    mutationFn: (payload: Record<string, unknown>) =>
      apiRequest<Plant>(`/api/farms/${activeFarm!.id}/plants`, {
        method: "POST",
        body: JSON.stringify(payload),
      }),
    onSuccess: (created) => {
      showToast("success", "Plant Added", `${created.plant_code} (${created.name}) added to ${activeFarm?.name}.`);
      setShowAddPlant(false);
      setRouteDirty(false);
      queryClient.invalidateQueries({ queryKey: ["plants"] });
      queryClient.invalidateQueries({ queryKey: ["farms"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard"] });
    },
    onError: (err: Error) => {
      setAddPlantError(err.message);
      showToast("error", "Add Plant Failed", err.message);
    },
  });

  const handleAddPlantSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    setAddPlantError(null);

    const trimmedName = newPlantName.trim();
    if (!trimmedName) {
      setAddPlantError("Plant name is required.");
      return;
    }
    const trimmedType = newPlantType.trim() || activeFarm?.plant_type || "Tomato";

    const mMin = newPlantMoistureMin !== "" ? Number(newPlantMoistureMin) : null;
    const mTarget = newPlantMoistureTarget !== "" ? Number(newPlantMoistureTarget) : null;
    if (mMin !== null && (mMin < 0 || mMin > 100)) {
      setAddPlantError("Moisture threshold must be between 0% and 100%.");
      return;
    }
    if (mTarget !== null && (mTarget < 0 || mTarget > 100)) {
      setAddPlantError("Target moisture must be between 0% and 100%.");
      return;
    }
    if (mMin !== null && mTarget !== null && mTarget < mMin) {
      setAddPlantError("Target moisture must be greater than or equal to the moisture threshold.");
      return;
    }

    const tMin = newPlantTempMin !== "" ? Number(newPlantTempMin) : null;
    const tMax = newPlantTempMax !== "" ? Number(newPlantTempMax) : null;
    if (tMin !== null && tMax !== null && tMax < tMin) {
      setAddPlantError("Max soil temperature must be greater than or equal to min temperature.");
      return;
    }

    addPlantMutation.mutate({
      plant_code: newPlantCode.trim() || null,
      name: trimmedName,
      plant_type: trimmedType,
      row_number: newPlantRow !== "" ? Number(newPlantRow) : null,
      column_number: newPlantCol !== "" ? Number(newPlantCol) : null,
      route_order: newPlantRouteOrder !== "" ? Number(newPlantRouteOrder) : null,
      moisture_threshold: mMin,
      target_moisture: mTarget,
      salinity_warning_threshold: newPlantSalinityWarn !== "" ? Number(newPlantSalinityWarn) : null,
      temp_min: tMin,
      temp_max: tMax,
      notes: newPlantNotes.trim() || null,
    });
  };

  const saveRouteMutation = useMutation({
    mutationFn: (plantIds: number[]) =>
      apiRequest<{ status: string; total_plants: number }>(`/api/farms/${activeFarm!.id}/route-order`, {
        method: "PUT",
        body: JSON.stringify(plantIds),
      }),
    onSuccess: (res) => {
      showToast("success", "Route Order Saved", `Updated inspection sequence for ${res.total_plants} plants.`);
      setRouteDirty(false);
      queryClient.invalidateQueries({ queryKey: ["plants"] });
      queryClient.invalidateQueries({ queryKey: ["plant-history"] });
      queryClient.invalidateQueries({ queryKey: ["farms"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard"] });
    },
    onError: (err: Error) => showToast("error", "Route Save Failed", err.message),
  });

  const moveRouteItem = (fromIndex: number, toIndex: number) => {
    if (toIndex < 0 || toIndex >= routeDraft.length || fromIndex === toIndex) return;
    const next = [...routeDraft];
    const [moved] = next.splice(fromIndex, 1);
    next.splice(toIndex, 0, moved);
    setRouteDraft(next);
    setRouteDirty(true);
  };

  const createFarmMutation = useMutation({
    mutationFn: () =>
      apiRequest<Farm>("/api/farms", {
        method: "POST",
        body: JSON.stringify({
          name: farmName,
          description: farmDesc || null,
          total_plants: totalPlants,
          plant_type: plantType,
          soil_type: soilType,
          farm_area_sqm: farmArea ? Number(farmArea) : null,
          rows,
          columns,
          robot_code: robotCode || null,
          robot_name: robotName || null,
          robot_mode: robotMode,
          route_mode: routeMode,
          settings: {
            moisture_threshold: moistureThreshold,
            target_moisture: targetMoisture,
            max_pump_runtime: maxPumpRuntime,
            salinity_warning_threshold: salinityWarn,
            temp_min_threshold: tempMin,
            temp_max_threshold: tempMax,
          },
        }),
      }),
    onSuccess: (farm) => {
      showToast("success", "Farm Created", `Generated ${farm.total_plants} plant records (PLANT_001..PLANT_${String(farm.total_plants).padStart(3, "0")}).`);
      setSelectedFarmId(farm.id);
      setShowWizard(false);
      setStep(1);
      setFarmName("");
      queryClient.invalidateQueries({ queryKey: ["farms"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard"] });
    },
    onError: (err: Error) => showToast("error", "Setup Failed", err.message),
  });

  if (farmsLoading) return <SkeletonCard lines={4} />;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl sm:text-2xl font-bold text-slate-900">{t.pages.farmsTitle}</h1>
          <p className="text-sm text-slate-500">{t.pages.farmsSubtitle}</p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {activeFarm && (
            <button
              type="button"
              onClick={openAddPlantModal}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg border border-[#14532D] text-[#14532D] bg-white text-sm font-semibold hover:bg-green-50"
            >
              <Plus className="w-4 h-4" />
              <span>Add Plant</span>
            </button>
          )}
          <button
            onClick={() => setShowWizard((v) => !v)}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-[#14532D] text-white text-sm font-semibold hover:bg-[#0F3F22]"
          >
            <Plus className="w-4 h-4" />
            <span>{showWizard ? "Close Setup Wizard" : "New Farm Setup Wizard"}</span>
          </button>
        </div>
      </div>

      {/* 4-Step Setup Wizard */}
      {showWizard && (
        <div className="card-surface p-6 space-y-5 border-green-200">
          <div className="flex flex-wrap items-center gap-2 border-b border-slate-100 pb-4">
            {[
              { n: 1, title: "1. Farm Info" },
              { n: 2, title: "2. Irrigation Config" },
              { n: 3, title: "3. Robot & Route" },
              { n: 4, title: "4. Review & Save" },
            ].map((s) => (
              <button
                key={s.n}
                type="button"
                onClick={() => setStep(s.n)}
                className={`px-3 py-1.5 rounded-lg text-xs font-semibold ${
                  step === s.n ? "bg-[#14532D] text-white" : step > s.n ? "bg-green-50 text-green-800" : "bg-slate-100 text-slate-500"
                }`}
              >
                {s.title}
              </button>
            ))}
          </div>

          {step === 1 && (
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">Farm Name *</label>
                <input value={farmName} onChange={(e) => setFarmName(e.target.value)} required placeholder="e.g. North Greenhouse" className="w-full px-3 py-2 rounded-lg border border-slate-200 text-sm" />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">Number of Plants *</label>
                <input type="number" min={1} max={2000} value={totalPlants} onChange={(e) => setTotalPlants(Number(e.target.value))} className="w-full px-3 py-2 rounded-lg border border-slate-200 text-sm" />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">Plant Type</label>
                <input value={plantType} onChange={(e) => setPlantType(e.target.value)} className="w-full px-3 py-2 rounded-lg border border-slate-200 text-sm" />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">Soil Type</label>
                <select value={soilType} onChange={(e) => setSoilType(e.target.value)} className="w-full px-3 py-2 rounded-lg border border-slate-200 text-sm">
                  <option value="loamy">Loamy</option>
                  <option value="sandy_loam">Sandy Loam</option>
                  <option value="clay">Clay</option>
                  <option value="silt">Silt</option>
                  <option value="coco_peat">Coco Peat / Greenhouse</option>
                </select>
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">Rows / Columns Layout</label>
                <div className="grid grid-cols-2 gap-2">
                  <input type="number" min={1} value={rows} onChange={(e) => setRows(Number(e.target.value))} placeholder="Rows" className="px-3 py-2 rounded-lg border border-slate-200 text-sm" />
                  <input type="number" min={1} value={columns} onChange={(e) => setColumns(Number(e.target.value))} placeholder="Cols" className="px-3 py-2 rounded-lg border border-slate-200 text-sm" />
                </div>
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">Farm Area (m², optional)</label>
                <input type="number" value={farmArea} onChange={(e) => setFarmArea(e.target.value)} placeholder="Optional" className="w-full px-3 py-2 rounded-lg border border-slate-200 text-sm" />
              </div>
              <div className="sm:col-span-2">
                <label className="block text-xs font-medium text-slate-700 mb-1">Description (optional)</label>
                <input value={farmDesc} onChange={(e) => setFarmDesc(e.target.value)} className="w-full px-3 py-2 rounded-lg border border-slate-200 text-sm" />
              </div>
            </div>
          )}

          {step === 2 && (
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">Moisture Threshold (%)</label>
                <input type="number" value={moistureThreshold} onChange={(e) => setMoistureThreshold(Number(e.target.value))} className="w-full px-3 py-2 rounded-lg border border-slate-200 text-sm" />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">Target Moisture (%)</label>
                <input type="number" value={targetMoisture} onChange={(e) => setTargetMoisture(Number(e.target.value))} className="w-full px-3 py-2 rounded-lg border border-slate-200 text-sm" />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">Max Pump Runtime (sec)</label>
                <input type="number" value={maxPumpRuntime} onChange={(e) => setMaxPumpRuntime(Number(e.target.value))} className="w-full px-3 py-2 rounded-lg border border-slate-200 text-sm" />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">Salinity Warning (mS/cm, optional)</label>
                <input type="number" step="0.1" value={salinityWarn} onChange={(e) => setSalinityWarn(Number(e.target.value))} className="w-full px-3 py-2 rounded-lg border border-slate-200 text-sm" />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">Min Soil Temp (°C, optional)</label>
                <input type="number" value={tempMin} onChange={(e) => setTempMin(Number(e.target.value))} className="w-full px-3 py-2 rounded-lg border border-slate-200 text-sm" />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">Max Soil Temp (°C, optional)</label>
                <input type="number" value={tempMax} onChange={(e) => setTempMax(Number(e.target.value))} className="w-full px-3 py-2 rounded-lg border border-slate-200 text-sm" />
              </div>
            </div>
          )}

          {step === 3 && (
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">Robot ID (optional)</label>
                <input value={robotCode} onChange={(e) => setRobotCode(e.target.value)} placeholder="e.g. ROBOT_02" className="w-full px-3 py-2 rounded-lg border border-slate-200 text-sm" />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">Robot Name (optional)</label>
                <input value={robotName} onChange={(e) => setRobotName(e.target.value)} placeholder="e.g. Field Rover Beta" className="w-full px-3 py-2 rounded-lg border border-slate-200 text-sm" />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">Initial Operation Mode</label>
                <select value={robotMode} onChange={(e) => setRobotMode(e.target.value as "AUTO" | "MANUAL")} className="w-full px-3 py-2 rounded-lg border border-slate-200 text-sm">
                  <option value="AUTO">AUTO (Autonomous)</option>
                  <option value="MANUAL">MANUAL</option>
                </select>
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">Inspection Route Pattern (No GPS assumed)</label>
                <select value={routeMode} onChange={(e) => setRouteMode(e.target.value)} className="w-full px-3 py-2 rounded-lg border border-slate-200 text-sm">
                  <option value="serpentine_rows">Serpentine Row-by-Row</option>
                  <option value="sequential">Sequential Plant Order</option>
                  <option value="custom">Custom Order</option>
                </select>
              </div>
            </div>
          )}

          {step === 4 && (
            <div className="bg-slate-50 rounded-xl p-4 text-sm space-y-1.5">
              <p><strong>Farm:</strong> {farmName || "—"} ({plantType}, {soilType})</p>
              <p><strong>Plants to Generate:</strong> PLANT_001 through PLANT_{String(totalPlants).padStart(3, "0")} ({rows} rows × {columns} cols)</p>
              <p><strong>Irrigation Rules:</strong> Trigger &lt; {moistureThreshold}%, Target {targetMoisture}%, Max Pump {maxPumpRuntime}s</p>
              <p><strong>Robot & Route:</strong> {robotCode || "Assign later"} • {routeMode}</p>
            </div>
          )}

          <div className="flex justify-between pt-2">
            <button
              type="button"
              disabled={step === 1}
              onClick={() => setStep((s) => s - 1)}
              className="px-4 py-2 rounded-lg border border-slate-200 text-sm disabled:opacity-40"
            >
              Back
            </button>
            {step < 4 ? (
              <button
                type="button"
                onClick={() => setStep((s) => s + 1)}
                className="inline-flex items-center gap-1 px-4 py-2 rounded-lg bg-[#14532D] text-white text-sm font-medium"
              >
                <span>Next</span>
                <ChevronRight className="w-4 h-4" />
              </button>
            ) : (
              <button
                type="button"
                disabled={!farmName.trim() || createFarmMutation.isPending}
                onClick={() => createFarmMutation.mutate()}
                className="inline-flex items-center gap-1.5 px-5 py-2 rounded-lg bg-[#22C55E] text-white text-sm font-semibold hover:bg-green-600 disabled:opacity-50"
              >
                <Check className="w-4 h-4" />
                <span>Save Farm & Generate Plants</span>
              </button>
            )}
          </div>
        </div>
      )}

      {/* Farm Selector & Plant Table */}
      {farms.length === 0 ? (
        <EmptyState
          title="No farms created yet"
          description="Click 'New Farm Setup Wizard' above to configure your first farm and automatically create plant IDs."
        />
      ) : (
        <div className="card-surface p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-wrap items-center gap-2">
              {farms.map((f) => (
                <button
                  key={f.id}
                  onClick={() => {
                    setSelectedFarmId(f.id);
                    setRouteDirty(false);
                  }}
                  className={`px-3.5 py-2 rounded-lg text-sm font-medium border ${
                    activeFarm?.id === f.id
                      ? "bg-[#14532D] text-white border-[#14532D]"
                      : "bg-white text-slate-700 border-slate-200 hover:bg-slate-50"
                  }`}
                >
                  <Sprout className="w-3.5 h-3.5 inline me-1.5" />
                  {f.name} ({f.total_plants})
                </button>
              ))}
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <div className="relative">
                <Search className="w-4 h-4 text-slate-400 absolute start-3 top-2.5" />
                <input
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  placeholder="Search PLANT_001..."
                  className="ps-9 pe-3 py-1.5 rounded-lg border border-slate-200 text-sm"
                />
              </div>
              <select
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}
                className="px-3 py-1.5 rounded-lg border border-slate-200 text-sm bg-white"
              >
                <option value="all">All Statuses</option>
                <option value="healthy">Healthy</option>
                <option value="needs_water">Needs Water</option>
                <option value="irrigated">Irrigated</option>
                <option value="critical">Critical</option>
                <option value="not_inspected">Not Inspected</option>
              </select>
              <div className="inline-flex rounded-lg border border-slate-200 p-0.5 bg-slate-50">
                <button
                  type="button"
                  onClick={() => setViewMode("table")}
                  className={`px-2.5 py-1 text-xs font-medium rounded ${viewMode === "table" ? "bg-[#14532D] text-white" : "text-slate-600"}`}
                >
                  Table
                </button>
                <button
                  type="button"
                  onClick={() => setViewMode("grid")}
                  className={`px-2.5 py-1 text-xs font-medium rounded ${viewMode === "grid" ? "bg-[#14532D] text-white" : "text-slate-600"}`}
                >
                  Route Grid
                </button>
                <button
                  type="button"
                  onClick={() => setViewMode("route")}
                  className={`px-2.5 py-1 text-xs font-medium rounded ${viewMode === "route" ? "bg-[#14532D] text-white" : "text-slate-600"}`}
                >
                  Route Order
                </button>
              </div>
            </div>
          </div>

          {viewMode === "route" ? (
            <div className="space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-3 bg-slate-50 border border-slate-200 rounded-xl p-3.5">
                <div>
                  <h3 className="text-sm font-semibold text-slate-900">Autonomous Inspection Route Order</h3>
                  <p className="text-xs text-slate-500">
                    Drag and drop plants (or use arrows) to customize the rover&apos;s inspection sequence, then save.
                  </p>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <button
                    type="button"
                    onClick={() => {
                      setRouteDraft([...routeDraft].reverse());
                      setRouteDirty(true);
                    }}
                    disabled={routeDraft.length < 2}
                    className="px-3 py-1.5 rounded-lg border border-slate-200 bg-white text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-40"
                  >
                    Reverse Order
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setRouteDraft(fullRoutePlants);
                      setRouteDirty(false);
                    }}
                    disabled={!routeDirty}
                    className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg border border-slate-200 bg-white text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-40"
                  >
                    <RotateCcw className="w-3.5 h-3.5" />
                    Reset
                  </button>
                  <button
                    type="button"
                    disabled={!routeDirty || saveRouteMutation.isPending}
                    onClick={() => saveRouteMutation.mutate(routeDraft.map((p) => p.id))}
                    className="inline-flex items-center gap-1.5 px-4 py-1.5 rounded-lg bg-[#14532D] text-white text-xs font-semibold hover:bg-[#0F3F22] disabled:opacity-40"
                  >
                    <Save className="w-3.5 h-3.5" />
                    {saveRouteMutation.isPending ? "Saving..." : "Save Route Order"}
                  </button>
                </div>
              </div>

              {routeDraft.length === 0 ? (
                <EmptyState title="No plants to order" description="Add plants to this farm to configure its inspection route." />
              ) : (
                <div className="divide-y divide-slate-100 border border-slate-200 rounded-xl overflow-hidden max-h-[540px] overflow-y-auto">
                  {routeDraft.map((p, idx) => {
                    const newPos = idx + 1;
                    const changed = p.route_order !== newPos;
                    return (
                      <div
                        key={p.id}
                        draggable
                        onDragStart={() => setDraggedIndex(idx)}
                        onDragOver={(e) => e.preventDefault()}
                        onDrop={() => {
                          if (draggedIndex !== null && draggedIndex !== idx) {
                            moveRouteItem(draggedIndex, idx);
                          }
                          setDraggedIndex(null);
                        }}
                        onDragEnd={() => setDraggedIndex(null)}
                        className={`flex items-center justify-between gap-3 px-3.5 py-2.5 bg-white hover:bg-slate-50 transition cursor-grab active:cursor-grabbing ${
                          draggedIndex === idx ? "opacity-50 bg-green-50" : ""
                        }`}
                      >
                        <div className="flex items-center gap-3 min-w-0">
                          <GripVertical className="w-4 h-4 text-slate-400 shrink-0" />
                          <span
                            className={`inline-flex items-center justify-center min-w-[2.25rem] px-2 py-0.5 rounded-md text-xs font-bold ${
                              changed ? "bg-amber-100 text-amber-800" : "bg-slate-100 text-slate-700"
                            }`}
                          >
                            #{newPos}
                          </span>
                          <div className="min-w-0">
                            <div className="flex items-center gap-2">
                              <span className="font-mono text-sm font-semibold text-[#14532D]">{p.plant_code}</span>
                              <span className="text-sm text-slate-800 truncate">{p.name}</span>
                              {changed && (
                                <span className="text-[11px] text-amber-700 font-medium">(was #{p.route_order})</span>
                              )}
                            </div>
                            <p className="text-xs text-slate-500">
                              {p.row_number ? `Row ${p.row_number} · Col ${p.column_number}` : "Unassigned grid"} • {p.plant_type}
                            </p>
                          </div>
                        </div>

                        <div className="flex items-center gap-2 shrink-0">
                          <StatusBadge status={p.current_status} />
                          <button
                            type="button"
                            disabled={idx === 0}
                            onClick={() => moveRouteItem(idx, idx - 1)}
                            className="p-1.5 rounded-lg border border-slate-200 text-slate-600 hover:bg-slate-100 disabled:opacity-30"
                            title="Move up"
                          >
                            <ArrowUp className="w-3.5 h-3.5" />
                          </button>
                          <button
                            type="button"
                            disabled={idx === routeDraft.length - 1}
                            onClick={() => moveRouteItem(idx, idx + 1)}
                            className="p-1.5 rounded-lg border border-slate-200 text-slate-600 hover:bg-slate-100 disabled:opacity-30"
                            title="Move down"
                          >
                            <ArrowDown className="w-3.5 h-3.5" />
                          </button>
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          ) : plantsLoading ? (
            <SkeletonCard lines={5} />
          ) : plants.length === 0 ? (
            <EmptyState title="No plants match your filters" description="Try clearing the search query or status filter." />
          ) : viewMode === "grid" ? (
            <div className="space-y-3">
              <p className="text-xs text-slate-500">
                Non-GPS Row/Column & Route Order Layout (click any plant to inspect details or adjust route order):
              </p>
              <div className="grid grid-cols-2 sm:grid-cols-4 md:grid-cols-6 lg:grid-cols-8 gap-2.5">
                {plants.map((p) => {
                  const colorCls =
                    p.current_status === "critical"
                      ? "bg-red-50 border-red-300 text-red-900"
                      : p.current_status === "needs_water"
                      ? "bg-amber-50 border-amber-300 text-amber-900"
                      : p.current_status === "irrigated" || p.current_status === "healthy"
                      ? "bg-emerald-50 border-emerald-300 text-emerald-900"
                      : "bg-slate-50 border-slate-200 text-slate-700";
                  return (
                    <Link
                      key={p.id}
                      to={`/plants/${p.id}`}
                      className={`p-2.5 rounded-xl border text-xs transition hover:shadow-sm ${colorCls}`}
                    >
                      <div className="flex items-center justify-between font-mono font-bold">
                        <span>{p.plant_code}</span>
                        <span className="text-[10px] opacity-70">#{p.route_order}</span>
                      </div>
                      <div className="mt-1 flex items-center justify-between text-[11px]">
                        <span>{p.row_number ? `R${p.row_number}·C${p.column_number}` : "—"}</span>
                        <span>{p.latest_moisture !== null ? `${p.latest_moisture}%` : "N/A"}</span>
                      </div>
                    </Link>
                  );
                })}
              </div>
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm text-start">
                <thead className="bg-slate-50 text-slate-600 text-xs uppercase border-y border-slate-200">
                  <tr>
                    <th className="py-3 px-3 text-start">Plant ID</th>
                    <th className="py-3 px-3 text-start">Name</th>
                    <th className="py-3 px-3 text-start">Row / Col</th>
                    <th className="py-3 px-3 text-start">Moisture</th>
                    <th className="py-3 px-3 text-start">Temp</th>
                    <th className="py-3 px-3 text-start">Salinity</th>
                    <th className="py-3 px-3 text-start">Last Inspection</th>
                    <th className="py-3 px-3 text-start">Status</th>
                    <th className="py-3 px-3 text-end">Details</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {plants.map((p) => (
                    <tr key={p.id} className="hover:bg-slate-50/70">
                      <td className="py-2.5 px-3 font-mono font-semibold text-[#14532D]">{p.plant_code}</td>
                      <td className="py-2.5 px-3">{p.name}</td>
                      <td className="py-2.5 px-3 text-slate-500">
                        {p.row_number ? `R${p.row_number} · C${p.column_number}` : `#${p.route_order}`}
                      </td>
                      <td className="py-2.5 px-3 font-medium">
                        {p.latest_moisture !== null ? `${p.latest_moisture}%` : <span className="text-slate-400">—</span>}
                      </td>
                      <td className="py-2.5 px-3 text-slate-600">
                        {p.latest_temperature !== null ? `${p.latest_temperature} °C` : <span className="text-slate-400">N/C</span>}
                      </td>
                      <td className="py-2.5 px-3 text-slate-600">
                        {p.latest_salinity !== null ? `${p.latest_salinity} mS/cm` : <span className="text-slate-400">N/C</span>}
                      </td>
                      <td className="py-2.5 px-3 text-xs text-slate-500">
                        {p.last_inspected_at ? new Date(p.last_inspected_at).toLocaleString() : "Never"}
                      </td>
                      <td className="py-2.5 px-3">
                        <StatusBadge status={p.current_status} />
                      </td>
                      <td className="py-2.5 px-3 text-end">
                        <Link
                          to={`/plants/${p.id}`}
                          className="text-xs font-semibold text-[#14532D] hover:underline"
                        >
                          Inspect →
                        </Link>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {/* Add Plant Modal */}
      {showAddPlant && activeFarm && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
          <div className="bg-white rounded-2xl max-w-lg w-full p-6 shadow-xl border border-slate-200 max-h-[90vh] overflow-y-auto">
            <div className="flex items-center justify-between pb-3 border-b border-slate-100">
              <div>
                <h2 className="text-base font-bold text-slate-900">Add Plant to {activeFarm.name}</h2>
                <p className="text-xs text-slate-500">Leave Plant Code blank to auto-generate the next sequential ID.</p>
              </div>
              <button
                type="button"
                onClick={() => setShowAddPlant(false)}
                className="p-1.5 rounded-lg text-slate-400 hover:text-slate-600 hover:bg-slate-100"
                aria-label="Close modal"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <form onSubmit={handleAddPlantSubmit} className="mt-4 space-y-4 text-sm">
              {addPlantError && (
                <div className="p-3 rounded-lg bg-red-50 border border-red-200 text-xs text-red-700 font-medium">
                  {addPlantError}
                </div>
              )}

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">Plant Code (optional)</label>
                  <input
                    value={newPlantCode}
                    onChange={(e) => setNewPlantCode(e.target.value)}
                    placeholder={`Auto (e.g. PLANT_${String(activeFarm.total_plants + 1).padStart(3, "0")})`}
                    className="w-full px-3 py-2 rounded-lg border border-slate-200 font-mono text-sm"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">Plant Name *</label>
                  <input
                    required
                    value={newPlantName}
                    onChange={(e) => setNewPlantName(e.target.value)}
                    placeholder="e.g. Tomato North Row"
                    className="w-full px-3 py-2 rounded-lg border border-slate-200 text-sm"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">Plant Type *</label>
                  <input
                    required
                    value={newPlantType}
                    onChange={(e) => setNewPlantType(e.target.value)}
                    className="w-full px-3 py-2 rounded-lg border border-slate-200 text-sm"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">Route Order (optional)</label>
                  <input
                    type="number"
                    min={1}
                    value={newPlantRouteOrder}
                    onChange={(e) => setNewPlantRouteOrder(e.target.value)}
                    placeholder={`Default #${activeFarm.total_plants + 1}`}
                    className="w-full px-3 py-2 rounded-lg border border-slate-200 text-sm"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">Row Number (optional)</label>
                  <input
                    type="number"
                    min={1}
                    value={newPlantRow}
                    onChange={(e) => setNewPlantRow(e.target.value)}
                    className="w-full px-3 py-2 rounded-lg border border-slate-200 text-sm"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">Column Number (optional)</label>
                  <input
                    type="number"
                    min={1}
                    value={newPlantCol}
                    onChange={(e) => setNewPlantCol(e.target.value)}
                    className="w-full px-3 py-2 rounded-lg border border-slate-200 text-sm"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">Moisture Threshold (%)</label>
                  <input
                    type="number"
                    step="0.5"
                    min={0}
                    max={100}
                    value={newPlantMoistureMin}
                    onChange={(e) => setNewPlantMoistureMin(e.target.value)}
                    placeholder="Farm default"
                    className="w-full px-3 py-2 rounded-lg border border-slate-200 text-sm"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">Target Moisture (%)</label>
                  <input
                    type="number"
                    step="0.5"
                    min={0}
                    max={100}
                    value={newPlantMoistureTarget}
                    onChange={(e) => setNewPlantMoistureTarget(e.target.value)}
                    placeholder="Farm default"
                    className="w-full px-3 py-2 rounded-lg border border-slate-200 text-sm"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">Salinity Warning (mS/cm)</label>
                  <input
                    type="number"
                    step="0.1"
                    min={0}
                    max={20}
                    value={newPlantSalinityWarn}
                    onChange={(e) => setNewPlantSalinityWarn(e.target.value)}
                    placeholder="Optional"
                    className="w-full px-3 py-2 rounded-lg border border-slate-200 text-sm"
                  />
                </div>
                <div className="grid grid-cols-2 gap-2">
                  <div>
                    <label className="block text-xs font-medium text-slate-700 mb-1">Min Temp (°C)</label>
                    <input
                      type="number"
                      step="0.5"
                      value={newPlantTempMin}
                      onChange={(e) => setNewPlantTempMin(e.target.value)}
                      className="w-full px-2.5 py-2 rounded-lg border border-slate-200 text-sm"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-medium text-slate-700 mb-1">Max Temp (°C)</label>
                    <input
                      type="number"
                      step="0.5"
                      value={newPlantTempMax}
                      onChange={(e) => setNewPlantTempMax(e.target.value)}
                      className="w-full px-2.5 py-2 rounded-lg border border-slate-200 text-sm"
                    />
                  </div>
                </div>
              </div>

              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">Notes (optional)</label>
                <textarea
                  rows={2}
                  value={newPlantNotes}
                  onChange={(e) => setNewPlantNotes(e.target.value)}
                  placeholder="Any special soil or irrigation notes..."
                  className="w-full px-3 py-2 rounded-lg border border-slate-200 text-sm"
                />
              </div>

              <div className="flex justify-end gap-2 pt-2 border-t border-slate-100">
                <button
                  type="button"
                  onClick={() => setShowAddPlant(false)}
                  className="px-4 py-2 rounded-lg border border-slate-200 text-sm font-medium text-slate-700 hover:bg-slate-50"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={addPlantMutation.isPending}
                  className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-[#14532D] hover:bg-[#0F3F22] text-white text-sm font-semibold disabled:opacity-50"
                >
                  <Plus className="w-4 h-4" />
                  <span>{addPlantMutation.isPending ? "Adding..." : "Create Plant"}</span>
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};
