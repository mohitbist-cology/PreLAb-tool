import React, { useEffect, useState } from 'react';
import { AlertTriangle, Calculator, Download, FlaskConical, Plus, Trash2 } from 'lucide-react';
import { apiDownload, apiFetch } from '../api';
import { useApp } from '../context/AppContext';
import { Badge, Button, Card, EmptyState, FieldLabel, Input, Modal, Select } from '../components/ui';

export const DoseCalculatorPage: React.FC = () => {
  const { activeProject, user, toast } = useApp();
  const [plans, setPlans] = useState<any[]>([]);
  const [openCreate, setOpenCreate] = useState(false);

  // Extract Dose Calculator — simple direct formula by default: Dose (mg) = Std Dose (mg/kg) × Body Weight (kg)
  const [showVehicleOpts, setShowVehicleOpts] = useState(false);
  const [quickMode, setQuickMode] = useState<'vehicle' | 'concentration'>('vehicle');
  const [quick, setQuick] = useState({
    body_weight_g: '200',
    prescribed_dose: '400',
    dose_unit: 'mg/kg',
    vehicle_input_unit: 'mL',
    vehicle_amount: '2',
    vehicle_type: '0.9% Normal Saline / Distilled Water',
    concentration: '50',
    concentration_unit: 'mg/mL',
    max_volume_ml_per_kg: '10',
  });
  const [quickRes, setQuickRes] = useState<any>(null);
  const [quickErr, setQuickErr] = useState<string | null>(null);

  // Quick Group Dose (Avg Weight × Number of Animals) — for bulk powder/stock requirement estimation
  const [avgGrp, setAvgGrp] = useState({
    avg_weight_g: '200',
    num_animals: '6',
    std_dose: '400',
    dose_unit: 'mg/kg',
    freq_per_day: '1',
    duration_days: '14',
    overage_pct: '0',
  });

  // Dilution C1V1 = C2V2 calculator
  const [dil, setDil] = useState({ c1: '100', v1: '', c2: '20', v2: '10', conc_unit: 'mg/mL', vol_unit: 'mL' });
  const [dilRes, setDilRes] = useState<any>(null);

  // New group dose plan form (concentration & max volume are OPTIONAL; supports entering individual animal body weights right in the modal!)
  const [planShowConcOpts, setPlanShowConcOpts] = useState(false);
  const [manualWeightsText, setManualWeightsText] = useState('');
  const [planForm, setPlanForm] = useState({
    group_id: '',
    drug_name: '',
    prescribed_dose: '10',
    dose_unit: 'mg/kg',
    concentration: '',
    concentration_unit: 'mg/mL',
    route: 'Oral (p.o.)',
    frequency_per_day: '1',
    duration_days: '14',
    vehicle_type: '0.9% Normal Saline',
    max_volume_ml_per_kg: '10',
    overage_percent: '10',
    notes: '',
  });

  const canEdit = user?.role === 'PI' || user?.role === 'Researcher';

  const loadPlans = async () => {
    if (!activeProject) return;
    try {
      const list = await apiFetch<any[]>(`/doses/project/${activeProject.id}`);
      setPlans(list);
    } catch (err: any) {
      toast(err.message, 'error');
    }
  };

  useEffect(() => {
    loadPlans();
    if (activeProject?.groups?.length && !planForm.group_id) {
      setPlanForm((f) => ({ ...f, group_id: String(activeProject.groups[0].id) }));
    }
  }, [activeProject?.id]);

  const runQuick = async (overrides?: { showVehicle?: boolean; mode?: 'vehicle' | 'concentration' }) => {
    setQuickErr(null);
    const useVehicle = overrides?.showVehicle ?? showVehicleOpts;
    const mode = overrides?.mode ?? quickMode;

    if (!quick.body_weight_g || Number(quick.body_weight_g) <= 0) {
      setQuickRes(null);
      setQuickErr('Enter a valid Body Weight (> 0 g).');
      return;
    }
    if (quick.prescribed_dose === '' || Number(quick.prescribed_dose) < 0) {
      setQuickRes(null);
      setQuickErr('Enter a valid Std Dose (≥ 0).');
      return;
    }

    const params = new URLSearchParams({
      body_weight_g: quick.body_weight_g,
      prescribed_dose: quick.prescribed_dose,
      dose_unit: quick.dose_unit,
      max_volume_ml_per_kg: quick.max_volume_ml_per_kg,
      vehicle_type: quick.vehicle_type,
    });

    if (useVehicle) {
      if (mode === 'vehicle') {
        if (!quick.vehicle_amount || Number(quick.vehicle_amount) <= 0) {
          setQuickRes(null);
          setQuickErr('Enter a valid vehicle volume (> 0).');
          return;
        }
        if (quick.vehicle_input_unit === 'mL/kg') {
          params.set('vehicle_volume_ml_per_kg', quick.vehicle_amount);
        } else {
          params.set('vehicle_volume_ml', quick.vehicle_amount);
        }
      } else {
        if (!quick.concentration || Number(quick.concentration) <= 0) {
          setQuickRes(null);
          setQuickErr('Enter a valid formulation concentration (> 0).');
          return;
        }
        params.set('concentration', quick.concentration);
        params.set('concentration_unit', quick.concentration_unit);
      }
    }

    try {
      const res = await apiFetch(`/doses/quick-calculate?${params.toString()}`, { method: 'POST' });
      setQuickRes(res);
    } catch (err: any) {
      setQuickRes(null);
      setQuickErr(err.message);
    }
  };

  const runDilution = async () => {
    try {
      const res = await apiFetch('/doses/dilution', {
        method: 'POST',
        body: JSON.stringify({
          c1: dil.c1 === '' ? null : Number(dil.c1),
          v1: dil.v1 === '' ? null : Number(dil.v1),
          c2: dil.c2 === '' ? null : Number(dil.c2),
          v2: dil.v2 === '' ? null : Number(dil.v2),
          conc_unit: dil.conc_unit,
          vol_unit: dil.vol_unit,
        }),
      });
      setDilRes(res);
    } catch (err: any) {
      toast(err.message, 'error');
    }
  };

  useEffect(() => {
    runQuick();
  }, []);

  const handleCreatePlan = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeProject) return;
    const parsedWeights = manualWeightsText
      .split(/[\s,;]+/)
      .map((s) => Number(s.trim()))
      .filter((n) => !Number.isNaN(n) && n > 0);
    try {
      await apiFetch('/doses/plans', {
        method: 'POST',
        body: JSON.stringify({
          project_id: activeProject.id,
          group_id: Number(planForm.group_id),
          drug_name: planForm.drug_name,
          prescribed_dose: Number(planForm.prescribed_dose),
          dose_unit: planForm.dose_unit,
          concentration: planShowConcOpts && planForm.concentration !== '' ? Number(planForm.concentration) : null,
          concentration_unit: planForm.concentration_unit,
          route: planForm.route,
          frequency_per_day: Number(planForm.frequency_per_day),
          duration_days: Number(planForm.duration_days),
          vehicle_type: planForm.vehicle_type,
          max_volume_ml_per_kg: Number(planForm.max_volume_ml_per_kg) || 10,
          overage_percent: Number(planForm.overage_percent) || 0,
          notes: planForm.notes || null,
          manual_weights_g: parsedWeights.length > 0 ? parsedWeights : null,
        }),
      });
      setOpenCreate(false);
      setManualWeightsText('');
      setPlanShowConcOpts(false);
      toast(
        parsedWeights.length > 0
          ? `Group dose plan saved with ${parsedWeights.length} animal body weight(s)!`
          : 'Group dose plan saved!',
        'success'
      );
      loadPlans();
    } catch (err: any) {
      toast(err.message, 'error');
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-navy-900 dark:text-white">Extract Dose Calculator</h1>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            Calculate extract/drug required, vehicle volume needed to dissolve it, resulting concentration, safety ceiling checks, and C₁V₁ = C₂V₂ dilutions.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {activeProject && plans.length > 0 && (
            <Button
              variant="outline"
              size="sm"
              onClick={() => apiDownload(`/reports/project/${activeProject.id}/doses/xlsx`, `dose_plans_${activeProject.id}.xlsx`).catch((e) => toast(e.message, 'error'))}
            >
              <Download className="w-3.5 h-3.5" /> Export All Plans (Excel)
            </Button>
          )}
          {canEdit && activeProject && (
            <Button onClick={() => setOpenCreate(true)}>
              <Plus className="w-4 h-4" /> New Group Dose Plan
            </Button>
          )}
        </div>
      </div>

      {/* Quick Calculator & Dilution Side-by-Side */}
      <div className="grid grid-cols-1 xl:grid-cols-2 gap-6">
        <Card
          title="Extract Dose Calculator"
          subtitle="Formula: Dose (mg) = Std Dose (mg/kg) × Body Weight (kg)"
        >
          {/* Essential inputs only — no clutter */}
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <div>
              <FieldLabel required>Body Weight (g)</FieldLabel>
              <Input
                type="number"
                step="0.1"
                min="0.1"
                placeholder="e.g., 200"
                value={quick.body_weight_g}
                onChange={(e) => setQuick({ ...quick, body_weight_g: e.target.value })}
              />
            </div>
            <div>
              <FieldLabel required>Std Dose</FieldLabel>
              <Input
                type="number"
                step="0.1"
                min="0"
                placeholder="e.g., 400"
                value={quick.prescribed_dose}
                onChange={(e) => setQuick({ ...quick, prescribed_dose: e.target.value })}
              />
            </div>
            <div>
              <FieldLabel>Dose Unit</FieldLabel>
              <Select value={quick.dose_unit} onChange={(e) => setQuick({ ...quick, dose_unit: e.target.value })}>
                <option value="mg/kg">mg/kg</option>
                <option value="µg/kg">µg/kg</option>
              </Select>
            </div>
          </div>

          {/* Optional vehicle / concentration section */}
          <div className="mt-3 pt-3 border-t border-slate-100 dark:border-navy-800">
            <label className="inline-flex items-center gap-2 text-xs font-medium text-slate-600 dark:text-slate-300 cursor-pointer select-none">
              <input
                type="checkbox"
                checked={showVehicleOpts}
                onChange={(e) => {
                  const checked = e.target.checked;
                  setShowVehicleOpts(checked);
                  runQuick({ showVehicle: checked });
                }}
                className="rounded border-slate-300 text-teal-700 focus:ring-teal-600"
              />
              Optional: Calculate vehicle volume to dissolve / check volume limit
            </label>

            {showVehicleOpts && (
              <div className="mt-3 space-y-3">
                <div className="inline-flex rounded-lg border border-slate-200 dark:border-navy-700 p-0.5 bg-slate-100 dark:bg-navy-950 text-[11px] font-medium">
                  <button
                    type="button"
                    onClick={() => { setQuickMode('vehicle'); setQuickErr(null); }}
                    className={`px-2.5 py-1 rounded-md transition-colors ${quickMode === 'vehicle' ? 'bg-teal-700 text-white shadow-sm' : 'text-slate-600 dark:text-slate-300 hover:text-navy-900'}`}
                  >
                    By Vehicle Volume
                  </button>
                  <button
                    type="button"
                    onClick={() => { setQuickMode('concentration'); setQuickErr(null); }}
                    className={`px-2.5 py-1 rounded-md transition-colors ${quickMode === 'concentration' ? 'bg-teal-700 text-white shadow-sm' : 'text-slate-600 dark:text-slate-300 hover:text-navy-900'}`}
                  >
                    By Stock Concentration
                  </button>
                </div>

                <div className="grid grid-cols-2 sm:grid-cols-3 gap-3">
                  {quickMode === 'vehicle' ? (
                    <>
                      <div>
                        <FieldLabel>Vehicle to Dissolve</FieldLabel>
                        <Input
                          type="number"
                          step="0.1"
                          min="0.01"
                          value={quick.vehicle_amount}
                          onChange={(e) => setQuick({ ...quick, vehicle_amount: e.target.value })}
                        />
                      </div>
                      <div>
                        <FieldLabel>Vehicle Unit</FieldLabel>
                        <Select value={quick.vehicle_input_unit} onChange={(e) => setQuick({ ...quick, vehicle_input_unit: e.target.value })}>
                          <option value="mL">mL (per animal)</option>
                          <option value="mL/kg">mL/kg (ratio)</option>
                        </Select>
                      </div>
                    </>
                  ) : (
                    <>
                      <div>
                        <FieldLabel>Stock Concentration</FieldLabel>
                        <Input
                          type="number"
                          step="0.1"
                          min="0.001"
                          value={quick.concentration}
                          onChange={(e) => setQuick({ ...quick, concentration: e.target.value })}
                        />
                      </div>
                      <div>
                        <FieldLabel>Conc. Unit</FieldLabel>
                        <Select value={quick.concentration_unit} onChange={(e) => setQuick({ ...quick, concentration_unit: e.target.value })}>
                          <option value="mg/mL">mg/mL</option>
                          <option value="µg/mL">µg/mL</option>
                          <option value="g/mL">g/mL</option>
                        </Select>
                      </div>
                    </>
                  )}
                  <div>
                    <FieldLabel>Max Limit (mL/kg)</FieldLabel>
                    <Input
                      type="number"
                      step="any"
                      min="0"
                      value={quick.max_volume_ml_per_kg}
                      onChange={(e) => setQuick({ ...quick, max_volume_ml_per_kg: e.target.value })}
                    />
                  </div>
                  <div className="col-span-2 sm:col-span-3">
                    <FieldLabel>Vehicle / Solvent Name</FieldLabel>
                    <Input value={quick.vehicle_type} onChange={(e) => setQuick({ ...quick, vehicle_type: e.target.value })} placeholder="e.g., Distilled Water, 0.9% Normal Saline" />
                  </div>
                </div>
              </div>
            )}
          </div>

          {quickErr && (
            <div className="mt-3 p-2.5 rounded-lg bg-red-50 border border-red-200 text-red-700 text-xs font-medium dark:bg-red-900/30 dark:border-red-700 dark:text-red-300">
              {quickErr}
            </div>
          )}

          <Button className="mt-3" size="sm" onClick={() => runQuick()}>
            <Calculator className="w-3.5 h-3.5" /> Calculate Dose
          </Button>

          {/* Simple dose-only output */}
          {quickRes && quickRes.mode === 'dose_only' && (
            <div className="mt-3 p-4 rounded-lg border bg-teal-50 border-teal-200 text-teal-900 dark:bg-teal-900/30 dark:border-teal-700 dark:text-teal-100 text-xs space-y-2">
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 tabular-nums">
                <div>
                  <div className="text-[11px] opacity-75">Body Weight (kg)</div>
                  <div className="text-lg font-bold">{quickRes.body_weight_kg} kg</div>
                </div>
                <div>
                  <div className="text-[11px] opacity-75">Required Extract / Drug</div>
                  <div className="text-2xl font-bold">{quickRes.drug_dose_mg} mg</div>
                </div>
                <div>
                  <div className="text-[11px] opacity-75">In Micrograms</div>
                  <div className="text-lg font-bold">{quickRes.drug_dose_ug} µg</div>
                </div>
              </div>
              <div className="pt-2 border-t border-current/15 font-mono text-[12px]">
                {quickRes.prescribed_dose} {quickRes.dose_unit} × {quickRes.body_weight_kg} kg = <strong>{quickRes.drug_dose_mg} mg</strong>
              </div>
            </div>
          )}

          {/* Detailed output when optional vehicle/concentration section is enabled */}
          {quickRes && quickRes.mode !== 'dose_only' && quickRes.animal_doses?.[0] && (
            <div className={`mt-3 p-4 rounded-lg border text-xs space-y-2.5 ${quickRes.safety_warning ? 'bg-red-50 border-red-300 text-red-900 dark:bg-red-900/30 dark:border-red-700 dark:text-red-200' : 'bg-teal-50 border-teal-200 text-teal-900 dark:bg-teal-900/30 dark:border-teal-700 dark:text-teal-100'}`}>
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 tabular-nums">
                <div>
                  <div className="text-[11px] opacity-75">Extract / Drug Required</div>
                  <div className="text-lg font-bold">{quickRes.animal_doses[0].drug_dose_mg} mg</div>
                </div>
                <div>
                  <div className="text-[11px] opacity-75">Vehicle to Dissolve</div>
                  <div className="text-lg font-bold">{quickRes.animal_doses[0].admin_volume_ml} mL</div>
                  <div className="text-[10px] opacity-70">{quickRes.animal_doses[0].admin_volume_ul} µL</div>
                </div>
                <div>
                  <div className="text-[11px] opacity-75">Resulting Conc.</div>
                  <div className="text-lg font-bold">{quickRes.resulting_concentration_mg_per_ml ?? quickRes.concentration_mg_per_ml} mg/mL</div>
                </div>
                <div>
                  <div className="text-[11px] opacity-75">Max Permitted</div>
                  <div className="text-lg font-bold">{quickRes.animal_doses[0].max_allowable_volume_ml} mL</div>
                </div>
              </div>
              <div className="pt-2 border-t border-current/15 text-[12px]">
                <strong>Preparation:</strong> Weigh <strong>{quickRes.animal_doses[0].drug_dose_mg} mg</strong> and dissolve in <strong>{quickRes.animal_doses[0].admin_volume_ml} mL</strong> ({quickRes.animal_doses[0].admin_volume_ul} µL) of <strong>{quickRes.vehicle_type || quick.vehicle_type}</strong>.
              </div>
              {quickRes.safety_warning && (
                <div className="font-semibold flex items-center gap-1.5">
                  <AlertTriangle className="w-4 h-4 shrink-0" />
                  NOT APPROVED FOR ADMINISTRATION — Vehicle volume exceeds {quickRes.max_volume_ml_per_kg} mL/kg (max {quickRes.animal_doses[0].max_allowable_volume_ml} mL).
                </div>
              )}
            </div>
          )}
        </Card>

        <Card title="Stock & Dilution Calculator (C₁V₁ = C₂V₂)" subtitle="Leave exactly ONE field blank to solve for it">
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            <div><FieldLabel>C₁ (Stock)</FieldLabel><Input type="number" step="any" placeholder="Solve" value={dil.c1} onChange={(e) => setDil({ ...dil, c1: e.target.value })} /></div>
            <div><FieldLabel>V₁ (Stock Vol)</FieldLabel><Input type="number" step="any" placeholder="Solve" value={dil.v1} onChange={(e) => setDil({ ...dil, v1: e.target.value })} /></div>
            <div><FieldLabel>C₂ (Target)</FieldLabel><Input type="number" step="any" placeholder="Solve" value={dil.c2} onChange={(e) => setDil({ ...dil, c2: e.target.value })} /></div>
            <div><FieldLabel>V₂ (Final Vol)</FieldLabel><Input type="number" step="any" placeholder="Solve" value={dil.v2} onChange={(e) => setDil({ ...dil, v2: e.target.value })} /></div>
          </div>
          <Button className="mt-3" size="sm" variant="secondary" onClick={runDilution}>Solve C₁V₁ = C₂V₂</Button>
          {dilRes && (
            <div className="mt-3 p-3.5 rounded-lg bg-slate-50 dark:bg-navy-950 border border-slate-200 dark:border-navy-700 text-xs space-y-1">
              <div className="font-semibold text-navy-900 dark:text-white">
                Solved {dilRes.solved_for} = {dilRes[dilRes.solved_for.toLowerCase()]} {dilRes.solved_for.startsWith('C') ? dilRes.conc_unit : dilRes.vol_unit}
              </div>
              {dilRes.vehicle_to_add != null && (
                <div>Add <strong>{dilRes.v1} {dilRes.vol_unit}</strong> stock + <strong>{dilRes.vehicle_to_add} {dilRes.vol_unit}</strong> vehicle = <strong>{dilRes.v2} {dilRes.vol_unit}</strong> at {dilRes.c2} {dilRes.conc_unit}.</div>
              )}
              {dilRes.warning && <div className="text-amber-700 dark:text-amber-300 font-medium">{dilRes.warning}</div>}
            </div>
          )}
        </Card>
      </div>

      {/* Quick Group Dose (Avg Weight × Number of Animals) */}
      {(() => {
        const wG = Number(avgGrp.avg_weight_g);
        const n = Number(avgGrp.num_animals);
        const doseRaw = Number(avgGrp.std_dose);
        const freq = Math.max(1, Number(avgGrp.freq_per_day) || 1);
        const days = Math.max(1, Number(avgGrp.duration_days) || 1);
        const overPct = Math.max(0, Number(avgGrp.overage_pct) || 0);
        const valid = wG > 0 && n >= 1 && doseRaw >= 0;
        const wKg = valid ? wG / 1000 : 0;
        const doseMgPerKg = avgGrp.dose_unit === 'µg/kg' ? doseRaw / 1000 : doseRaw;
        const perAnimalMg = valid ? doseMgPerKg * wKg : 0;
        const perAdminGroupMg = valid ? perAnimalMg * n : 0;
        const perDayGroupMg = perAdminGroupMg * freq;
        const totalStudyMg = perDayGroupMg * days;
        const factor = 1 + overPct / 100;
        return (
          <Card
            title="Quick Group Dose (Avg Weight × n)"
            subtitle="Formula: Total Group Dose (mg) = Std Dose (mg/kg) × Avg Body Weight (kg) × Number of Animals"
          >
            <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-7 gap-3">
              <div><FieldLabel>Avg Weight (g)</FieldLabel><Input type="number" step="any" min="0" value={avgGrp.avg_weight_g} onChange={(e) => setAvgGrp({ ...avgGrp, avg_weight_g: e.target.value })} /></div>
              <div><FieldLabel>No. of Animals (n)</FieldLabel><Input type="number" step="1" min="1" value={avgGrp.num_animals} onChange={(e) => setAvgGrp({ ...avgGrp, num_animals: e.target.value })} /></div>
              <div><FieldLabel>Std Dose</FieldLabel><Input type="number" step="any" min="0" value={avgGrp.std_dose} onChange={(e) => setAvgGrp({ ...avgGrp, std_dose: e.target.value })} /></div>
              <div>
                <FieldLabel>Dose Unit</FieldLabel>
                <Select value={avgGrp.dose_unit} onChange={(e) => setAvgGrp({ ...avgGrp, dose_unit: e.target.value })}>
                  <option value="mg/kg">mg/kg</option>
                  <option value="µg/kg">µg/kg</option>
                </Select>
              </div>
              <div><FieldLabel>Freq (/day)</FieldLabel><Input type="number" step="1" min="1" value={avgGrp.freq_per_day} onChange={(e) => setAvgGrp({ ...avgGrp, freq_per_day: e.target.value })} /></div>
              <div><FieldLabel>Days</FieldLabel><Input type="number" step="1" min="1" value={avgGrp.duration_days} onChange={(e) => setAvgGrp({ ...avgGrp, duration_days: e.target.value })} /></div>
              <div><FieldLabel>Overage (%)</FieldLabel><Input type="number" step="any" min="0" value={avgGrp.overage_pct} onChange={(e) => setAvgGrp({ ...avgGrp, overage_pct: e.target.value })} /></div>
            </div>

            {valid ? (
              <div className="mt-4 p-4 rounded-lg border bg-teal-50 border-teal-200 text-teal-900 dark:bg-teal-900/30 dark:border-teal-700 dark:text-teal-100 text-xs space-y-2.5">
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 tabular-nums">
                  <div>
                    <div className="text-[11px] opacity-75">Avg Dose / Animal</div>
                    <div className="text-lg font-bold">{perAnimalMg.toFixed(4)} mg</div>
                  </div>
                  <div>
                    <div className="text-[11px] opacity-75">Group Total / Admin</div>
                    <div className="text-lg font-bold">{perAdminGroupMg.toFixed(4)} mg</div>
                    {overPct > 0 && <div className="text-[10px] opacity-75">+{overPct}%: {(perAdminGroupMg * factor).toFixed(4)} mg</div>}
                  </div>
                  <div>
                    <div className="text-[11px] opacity-75">Group Total / Day ({freq}×)</div>
                    <div className="text-lg font-bold">{perDayGroupMg.toFixed(4)} mg</div>
                    {overPct > 0 && <div className="text-[10px] opacity-75">+{overPct}%: {(perDayGroupMg * factor).toFixed(4)} mg</div>}
                  </div>
                  <div>
                    <div className="text-[11px] opacity-75">Entire Study ({days} days)</div>
                    <div className="text-xl font-bold">{totalStudyMg.toFixed(2)} mg</div>
                    {overPct > 0 && <div className="text-[10px] opacity-75">+{overPct}%: {(totalStudyMg * factor).toFixed(2)} mg</div>}
                  </div>
                </div>
                <div className="pt-2 border-t border-current/15 font-mono text-[12px]">
                  {avgGrp.std_dose} {avgGrp.dose_unit} × {wKg.toFixed(4)} kg × {n} = <strong>{perAdminGroupMg.toFixed(4)} mg / admin</strong>
                </div>
                <p className="text-[11px] opacity-80 italic">
                  Note: Exact for estimating total group drug/powder requirement (mathematically equal to summing individual doses). For administering to each animal, dose using each animal's actual individual body weight when weights vary appreciably.
                </p>
              </div>
            ) : (
              <p className="mt-3 text-xs text-red-600">Enter valid average body weight (&gt; 0 g), number of animals (≥ 1), and std dose (≥ 0).</p>
            )}
          </Card>
        );
      })()}

      {/* Group Dose Plans */}
      {!activeProject ? (
        <EmptyState icon={<FlaskConical className="w-5 h-5" />} title="Select a project" description="Choose a research project to calculate group-wise dosing worksheets." />
      ) : plans.length === 0 ? (
        <EmptyState icon={<FlaskConical className="w-5 h-5" />} title="No group dose plans configured" description="Create a dose plan linked to an experimental group to compute exact per-animal and study-long requirements." />
      ) : (
        <div className="space-y-5">
          {plans.map((p) => {
            const s = p.summary;
            const isDoseOnly = Boolean(s.dose_only_mode);
            return (
              <Card
                key={p.id}
                title={`${p.group_name} — ${s.drug_name} (${s.prescribed_dose} ${s.dose_unit})`}
                subtitle={
                  isDoseOnly
                    ? `${s.frequency_per_day}×/day × ${s.duration_days} days | Formula: Drug (mg) = Std Dose (${s.prescribed_dose} ${s.dose_unit}) × Body Weight (kg)`
                    : `${s.route} | Vehicle: ${s.vehicle_type} | ${s.frequency_per_day}×/day × ${s.duration_days} days | Conc: ${s.concentration} ${s.concentration_unit} | Max Limit: ${s.max_volume_ml_per_kg} mL/kg`
                }
                className={s.safety_warning ? 'border-red-400 dark:border-red-700 ring-1 ring-red-200 dark:ring-red-900' : ''}
                actions={
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge tone={s.safety_warning ? 'red' : isDoseOnly ? 'teal' : 'green'}>
                      {s.safety_warning ? 'NOT APPROVED FOR ADMINISTRATION' : isDoseOnly ? 'Dose-Only Mode' : 'Within Limit'}
                    </Badge>
                    <Button variant="outline" size="sm" onClick={() => apiDownload(`/doses/plans/${p.id}/export/xlsx`, `dosing_${p.id}.xlsx`)}>
                      <Download className="w-3 h-3" /> Excel
                    </Button>
                    <Button variant="outline" size="sm" onClick={() => apiDownload(`/doses/plans/${p.id}/export/pdf`, `dosing_${p.id}.pdf`)}>
                      <Download className="w-3 h-3" /> PDF
                    </Button>
                    {canEdit && (
                      <button
                        onClick={async () => {
                          if (!window.confirm('Delete this dose plan?')) return;
                          await apiFetch(`/doses/plans/${p.id}`, { method: 'DELETE' });
                          loadPlans();
                        }}
                        className="p-1 text-slate-400 hover:text-red-600"
                      >
                        <Trash2 className="w-4 h-4" />
                      </button>
                    )}
                  </div>
                }
              >
                {s.safety_warning && (
                  <div className="mb-4 p-3.5 rounded-lg bg-red-50 border border-red-300 text-red-900 dark:bg-red-950/60 dark:border-red-700 dark:text-red-200 text-xs">
                    <div className="font-bold flex items-center gap-2">
                      <AlertTriangle className="w-4 h-4 text-red-600 shrink-0" />
                      SAFETY WARNING — WORKSHEET NOT APPROVED FOR ADMINISTRATION
                    </div>
                    <p className="mt-1">
                      {s.flagged_animals.length} animal(s) exceed {s.max_volume_ml_per_kg} mL/kg:{' '}
                      {s.flagged_animals.map((f: any) => `${f.animal_id} (${f.calculated_volume_ml} mL vs ${f.permitted_volume_ml} mL max)`).join(', ')}.
                    </p>
                    <p className="mt-1 font-medium">
                      Minimum formulation concentration required to remain within {s.max_volume_ml_per_kg} mL/kg: <strong>{s.min_concentration_required_mg_per_ml} mg/mL</strong>. PreLab Toolkit never reduces prescribed drug doses automatically.
                    </p>
                  </div>
                )}

                <div className={`grid grid-cols-2 ${isDoseOnly ? 'sm:grid-cols-3' : 'sm:grid-cols-4'} gap-3 mb-4 text-xs`}>
                  <div className="p-3 rounded-lg bg-slate-50 dark:bg-navy-950 border border-slate-200 dark:border-navy-800">
                    <div className="text-slate-500">Per Admin (Base / +{s.overage_percent}%)</div>
                    <div className="font-bold text-navy-900 dark:text-white mt-0.5 tabular-nums">{s.totals.drug_per_admin_mg} / {s.totals.drug_per_admin_with_overage_mg} mg</div>
                  </div>
                  <div className="p-3 rounded-lg bg-slate-50 dark:bg-navy-950 border border-slate-200 dark:border-navy-800">
                    <div className="text-slate-500">Per Day (Base / +{s.overage_percent}%)</div>
                    <div className="font-bold text-navy-900 dark:text-white mt-0.5 tabular-nums">{s.totals.drug_per_day_mg} / {s.totals.drug_per_day_with_overage_mg} mg</div>
                  </div>
                  <div className="p-3 rounded-lg bg-slate-50 dark:bg-navy-950 border border-slate-200 dark:border-navy-800">
                    <div className="text-slate-500">Total Study Drug (+Overage)</div>
                    <div className="font-bold text-teal-700 dark:text-teal-300 mt-0.5 tabular-nums">{s.totals.drug_total_study_mg} / {s.totals.drug_total_study_with_overage_mg} mg</div>
                  </div>
                  {!isDoseOnly && (
                    <div className="p-3 rounded-lg bg-slate-50 dark:bg-navy-950 border border-slate-200 dark:border-navy-800">
                      <div className="text-slate-500">Formulation Vol / Admin (+Overage)</div>
                      <div className="font-bold text-navy-900 dark:text-white mt-0.5 tabular-nums">{s.totals.volume_per_admin_ml} / {s.totals.volume_per_admin_with_overage_ml} mL</div>
                    </div>
                  )}
                </div>

                {s.animal_doses.length === 0 ? (
                  <div className="p-4 rounded-lg bg-amber-50 dark:bg-amber-950/30 border border-amber-200 dark:border-amber-700 text-xs text-amber-900 dark:text-amber-200">
                    No animals are assigned to <strong>{p.group_name}</strong> yet — add animal body weights in <strong>Groups & Animals</strong> or click <strong>New Group Dose Plan</strong> to enter individual body weights directly.
                  </div>
                ) : (
                  <div className="overflow-x-auto">
                    <table className="w-full text-xs">
                      <thead>
                        <tr className="text-left border-b border-slate-200 dark:border-navy-700 text-slate-500">
                          <th className="py-2 pr-3">Animal ID</th>
                          <th className="py-2 pr-3">Blinded Code</th>
                          <th className="py-2 pr-3">BW (g)</th>
                          <th className="py-2 pr-3">BW (kg)</th>
                          <th className="py-2 pr-3">Drug (mg)</th>
                          {!isDoseOnly && (
                            <>
                              <th className="py-2 pr-3">Volume (mL)</th>
                              <th className="py-2 pr-3">Volume (µL)</th>
                              <th className="py-2 pr-3">Max Allowed (mL)</th>
                              <th className="py-2">Status</th>
                            </>
                          )}
                          {isDoseOnly && <th className="py-2">Calculation</th>}
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100 dark:divide-navy-800 tabular-nums">
                        {s.animal_doses.map((r: any) => (
                          <tr key={r.animal_id} className={r.exceeds_limit ? 'bg-red-50/70 dark:bg-red-950/30 font-semibold text-red-800 dark:text-red-300' : ''}>
                            <td className="py-2 pr-3">{r.animal_id}</td>
                            <td className="py-2 pr-3 font-mono text-[11px]">{r.blinded_code || '—'}</td>
                            <td className="py-2 pr-3">{r.body_weight_g.toFixed(1)}</td>
                            <td className="py-2 pr-3">{r.body_weight_kg.toFixed(4)}</td>
                            <td className="py-2 pr-3 font-semibold text-teal-700 dark:text-teal-300">{r.drug_dose_mg.toFixed(4)} mg</td>
                            {!isDoseOnly && (
                              <>
                                <td className="py-2 pr-3">{r.admin_volume_ml.toFixed(4)}</td>
                                <td className="py-2 pr-3">{r.admin_volume_ul.toFixed(1)}</td>
                                <td className="py-2 pr-3">{r.max_allowable_volume_ml.toFixed(4)}</td>
                                <td className="py-2">
                                  {r.exceeds_limit ? <Badge tone="red">EXCEEDS ({r.volume_percent_of_limit}%)</Badge> : <Badge tone="green">OK ({r.volume_percent_of_limit}%)</Badge>}
                                </td>
                              </>
                            )}
                            {isDoseOnly && (
                              <td className="py-2 font-mono text-[11px] text-slate-500">
                                {s.dose_mg_per_kg} mg/kg × {r.body_weight_kg.toFixed(4)} kg = {r.drug_dose_mg.toFixed(4)} mg
                              </td>
                            )}
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
                {!isDoseOnly && <p className="text-[11px] text-slate-500 italic mt-3">{s.safety_disclaimer}</p>}
              </Card>
            );
          })}
        </div>
      )}

      {/* New Dose Plan Modal */}
      <Modal open={openCreate} onClose={() => setOpenCreate(false)} title="Create Group Dose Plan" size="lg">
        <form onSubmit={handleCreatePlan} className="space-y-3.5">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <FieldLabel required>Experimental Group</FieldLabel>
              <Select value={planForm.group_id} onChange={(e) => setPlanForm({ ...planForm, group_id: e.target.value })} required>
                {activeProject?.groups.map((g) => (
                  <option key={g.id} value={g.id}>{g.name} ({g.code})</option>
                ))}
              </Select>
            </div>
            <div><FieldLabel required>Drug / Extract Name</FieldLabel><Input value={planForm.drug_name} onChange={(e) => setPlanForm({ ...planForm, drug_name: e.target.value })} placeholder="e.g., Sitagliptin or Plant Extract" required /></div>
            <div><FieldLabel required>Std Dose</FieldLabel><Input type="number" step="any" min="0" value={planForm.prescribed_dose} onChange={(e) => setPlanForm({ ...planForm, prescribed_dose: e.target.value })} required /></div>
            <div>
              <FieldLabel>Dose Unit</FieldLabel>
              <Select value={planForm.dose_unit} onChange={(e) => setPlanForm({ ...planForm, dose_unit: e.target.value })}>
                <option value="mg/kg">mg/kg</option>
                <option value="µg/kg">µg/kg</option>
              </Select>
            </div>
            <div><FieldLabel>Frequency (per day)</FieldLabel><Input type="number" min={1} max={12} value={planForm.frequency_per_day} onChange={(e) => setPlanForm({ ...planForm, frequency_per_day: e.target.value })} /></div>
            <div><FieldLabel>Duration (days)</FieldLabel><Input type="number" min={1} max={365} value={planForm.duration_days} onChange={(e) => setPlanForm({ ...planForm, duration_days: e.target.value })} /></div>
            <div className="sm:col-span-2">
              <FieldLabel>Individual Animal Body Weights (g) — optional</FieldLabel>
              <Input
                value={manualWeightsText}
                onChange={(e) => setManualWeightsText(e.target.value)}
                placeholder="e.g., 180, 195, 200, 210, 205, 190 (comma-separated — auto-creates animals in this group)"
              />
              <p className="text-[11px] text-slate-500 mt-1">
                Calculates each animal's exact dose using <strong>Drug (mg) = Std Dose (mg/kg) × Body Weight (kg)</strong>. Leave blank if animals are already added in Groups & Animals.
              </p>
            </div>
            <div><FieldLabel>Preparation Overage (%)</FieldLabel><Input type="number" step="any" min="0" max="200" value={planForm.overage_percent} onChange={(e) => setPlanForm({ ...planForm, overage_percent: e.target.value })} /></div>
          </div>

          <div className="pt-2 border-t border-slate-100 dark:border-navy-800">
            <label className="inline-flex items-center gap-2 text-xs font-medium text-slate-600 dark:text-slate-300 cursor-pointer select-none">
              <input
                type="checkbox"
                checked={planShowConcOpts}
                onChange={(e) => setPlanShowConcOpts(e.target.checked)}
                className="rounded border-slate-300 text-teal-700 focus:ring-teal-600"
              />
              Optional: Include Formulation Concentration, Vehicle & Max Volume Check
            </label>

            {planShowConcOpts && (
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 mt-3">
                <div><FieldLabel>Formulation Concentration</FieldLabel><Input type="number" step="any" min="0" value={planForm.concentration} onChange={(e) => setPlanForm({ ...planForm, concentration: e.target.value })} placeholder="e.g., 20" /></div>
                <div>
                  <FieldLabel>Conc. Unit</FieldLabel>
                  <Select value={planForm.concentration_unit} onChange={(e) => setPlanForm({ ...planForm, concentration_unit: e.target.value })}>
                    <option value="mg/mL">mg/mL</option>
                    <option value="µg/mL">µg/mL</option>
                    <option value="g/mL">g/mL</option>
                  </Select>
                </div>
                <div>
                  <FieldLabel>Administration Route</FieldLabel>
                  <Select value={planForm.route} onChange={(e) => setPlanForm({ ...planForm, route: e.target.value })}>
                    <option>Oral (p.o.)</option>
                    <option>Intraperitoneal (i.p.)</option>
                    <option>Intravenous (i.v.)</option>
                    <option>Subcutaneous (s.c.)</option>
                    <option>Intramuscular (i.m.)</option>
                  </Select>
                </div>
                <div><FieldLabel>Vehicle Type</FieldLabel><Input value={planForm.vehicle_type} onChange={(e) => setPlanForm({ ...planForm, vehicle_type: e.target.value })} /></div>
                <div><FieldLabel>Approved Max Volume (mL/kg)</FieldLabel><Input type="number" step="any" min="0" value={planForm.max_volume_ml_per_kg} onChange={(e) => setPlanForm({ ...planForm, max_volume_ml_per_kg: e.target.value })} /></div>
              </div>
            )}
          </div>

          <div className="flex justify-end gap-2 pt-2">
            <Button variant="outline" type="button" onClick={() => setOpenCreate(false)}>Cancel</Button>
            <Button type="submit">Save Group Dose Plan</Button>
          </div>
        </form>
      </Modal>
    </div>
  );
};
