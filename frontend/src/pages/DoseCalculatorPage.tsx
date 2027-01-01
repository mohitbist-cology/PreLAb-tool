import React, { useEffect, useState } from 'react';
import { AlertTriangle, Calculator, Download, FlaskConical, Plus, Sparkles, Trash2 } from 'lucide-react';
import { apiDownload, apiFetch } from '../api';
import { useApp } from '../context/AppContext';
import { Badge, Button, Card, EmptyState, FieldLabel, Input, Modal, Select } from '../components/ui';

interface ParsedDrugComponent {
  drug: string;
  dose: string;
  unit: 'mg/kg' | 'µg/kg';
}

interface ParsedGroupInfo {
  drug_name: string;
  prescribed_dose: string;
  dose_unit: 'mg/kg' | 'µg/kg';
  vehicle_type: string;
  components: ParsedDrugComponent[];
  source: 'parsed' | 'combo' | 'vehicle_only' | 'group_name';
  raw_description: string;
}

function parseGroupTreatment(description?: string | null, groupName?: string | null): ParsedGroupInfo {
  const raw = (description || '').trim();
  const fallbackName = (groupName || '').trim();

  if (!raw) {
    return {
      drug_name: fallbackName,
      prescribed_dose: '',
      dose_unit: 'mg/kg',
      vehicle_type: '0.9% Normal Saline',
      components: [],
      source: 'group_name',
      raw_description: '',
    };
  }

  // Split potential multi-drug descriptions like "Berberine HCL 10.30mg/kg+Lutrolin 10.30mg/kg"
  const parts = raw
    .split(/\s*(?:\+|&|;|,|\band\b)\s*/i)
    .map((p) => p.trim())
    .filter(Boolean);

  const doseRegex = /^(.*?)\s*(\d+(?:\.\d+)?)\s*(mg|µg|ug|mcg)\s*\/\s*kg\b/i;
  const components: ParsedDrugComponent[] = [];
  let detectedVehicle = '';

  for (const part of parts) {
    const m = part.match(doseRegex);
    if (m) {
      const drug = m[1].replace(/^[\s\-:]+|[\s\-:]+$/g, '').trim();
      const dose = m[2];
      const unitRaw = m[3].toLowerCase();
      const unit: 'mg/kg' | 'µg/kg' = unitRaw === 'mg' ? 'mg/kg' : 'µg/kg';
      components.push({ drug: drug || fallbackName || part, dose, unit });
    } else if (/cmc|saline|water|vehicle|dmso|tween|oil|ethanol|peg|%w\/v|%v\/v/i.test(part)) {
      detectedVehicle = part;
    }
  }

  if (components.length === 1) {
    return {
      drug_name: components[0].drug,
      prescribed_dose: components[0].dose,
      dose_unit: components[0].unit,
      vehicle_type: detectedVehicle || '0.9% Normal Saline',
      components,
      source: 'parsed',
      raw_description: raw,
    };
  }

  if (components.length > 1) {
    return {
      drug_name: components.map((c) => c.drug).join(' + '),
      prescribed_dose: components[0].dose,
      dose_unit: components[0].unit,
      vehicle_type: detectedVehicle || '0.9% Normal Saline',
      components,
      source: 'combo',
      raw_description: raw,
    };
  }

  // No mg/kg or µg/kg found — treat as vehicle/control description
  return {
    drug_name: raw,
    prescribed_dose: '0',
    dose_unit: 'mg/kg',
    vehicle_type: detectedVehicle || raw,
    components: [],
    source: 'vehicle_only',
    raw_description: raw,
  };
}

interface BatchPlanRow {
  group_id: number;
  group_name: string;
  group_code: string;
  selected: boolean;
  drug_name: string;
  prescribed_dose: string;
  dose_unit: 'mg/kg' | 'µg/kg';
  vehicle_type: string;
  source: ParsedGroupInfo['source'];
  raw_description: string;
}

export const DoseCalculatorPage: React.FC = () => {
  const { activeProject, user, toast, dataVersion } = useApp();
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

  // Total Drug Required for Target Weight (g) = (Dose × Target BW [kg] × Animals × Duration) / 1000
  const [targetDrug, setTargetDrug] = useState({
    dose: '400',
    dose_unit: 'mg/kg',
    target_weight: '250',
    weight_unit: 'g',
    num_animals: '6',
    duration_days: '14',
    freq_per_day: '1',
    overage_pct: '0',
    group_id: '',
  });

  // Dilution C1V1 = C2V2 calculator
  const [dil, setDil] = useState({ c1: '100', v1: '', c2: '20', v2: '10', conc_unit: 'mg/mL', vol_unit: 'mL' });
  const [dilRes, setDilRes] = useState<any>(null);

  // New group dose plan form (auto-fills from Experimental Groups description!)
  const [planShowConcOpts, setPlanShowConcOpts] = useState(false);
  const [manualWeightsText, setManualWeightsText] = useState('');
  const [parsedHint, setParsedHint] = useState<ParsedGroupInfo | null>(null);
  const [batchOpen, setBatchOpen] = useState(false);
  const [batchRows, setBatchRows] = useState<BatchPlanRow[]>([]);
  const [batchFreq, setBatchFreq] = useState('1');
  const [batchDays, setBatchDays] = useState('14');
  const [batchOverage, setBatchOverage] = useState('10');
  const [batchSaving, setBatchSaving] = useState(false);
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

  const applyGroupToPlanForm = (groupIdStr: string) => {
    const grp = activeProject?.groups.find((g) => String(g.id) === groupIdStr);
    if (!grp) {
      setParsedHint(null);
      setPlanForm((f) => ({ ...f, group_id: groupIdStr }));
      return;
    }
    const info = parseGroupTreatment(grp.description, grp.name);
    setParsedHint(info);
    setPlanForm((f) => ({
      ...f,
      group_id: groupIdStr,
      drug_name: info.drug_name,
      prescribed_dose: info.prescribed_dose || f.prescribed_dose,
      dose_unit: info.dose_unit,
      vehicle_type: info.vehicle_type || f.vehicle_type,
      notes: grp.description ? `Auto-filled from group: ${grp.description}` : '',
    }));
  };

  const openCreateModal = () => {
    const firstId = activeProject?.groups?.length ? String(activeProject.groups[0].id) : '';
    setOpenCreate(true);
    if (firstId) applyGroupToPlanForm(firstId);
  };

  const openBatchModal = () => {
    if (!activeProject) return;
    const rows: BatchPlanRow[] = [];
    for (const g of activeProject.groups) {
      const info = parseGroupTreatment(g.description, g.name);
      if (info.source === 'combo' && info.components.length > 1) {
        // Add one selectable row per drug component so multi-drug groups calculate accurately
        for (const c of info.components) {
          rows.push({
            group_id: g.id,
            group_name: g.name,
            group_code: g.code,
            selected: true,
            drug_name: c.drug,
            prescribed_dose: c.dose,
            dose_unit: c.unit,
            vehicle_type: info.vehicle_type,
            source: 'combo',
            raw_description: info.raw_description,
          });
        }
      } else {
        rows.push({
          group_id: g.id,
          group_name: g.name,
          group_code: g.code,
          selected: info.source === 'parsed',
          drug_name: info.drug_name,
          prescribed_dose: info.prescribed_dose || '0',
          dose_unit: info.dose_unit,
          vehicle_type: info.vehicle_type,
          source: info.source,
          raw_description: info.raw_description,
        });
      }
    }
    setBatchRows(rows);
    setBatchOpen(true);
  };

  const handleBatchCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeProject) return;
    const chosen = batchRows.filter((r) => r.selected && r.drug_name.trim() !== '' && Number(r.prescribed_dose) >= 0);
    if (chosen.length === 0) {
      toast('Select at least one group row to create dose plans.', 'info');
      return;
    }
    setBatchSaving(true);
    let created = 0;
    try {
      for (const r of chosen) {
        await apiFetch('/doses/plans', {
          method: 'POST',
          body: JSON.stringify({
            project_id: activeProject.id,
            group_id: r.group_id,
            drug_name: r.drug_name.trim(),
            prescribed_dose: Number(r.prescribed_dose),
            dose_unit: r.dose_unit,
            concentration: null,
            concentration_unit: 'mg/mL',
            route: 'Oral (p.o.)',
            frequency_per_day: Number(batchFreq) || 1,
            duration_days: Number(batchDays) || 14,
            vehicle_type: r.vehicle_type || '0.9% Normal Saline',
            max_volume_ml_per_kg: 10,
            overage_percent: Number(batchOverage) || 0,
            notes: r.raw_description ? `Auto-filled from group: ${r.raw_description}` : null,
          }),
        });
        created += 1;
      }
      setBatchOpen(false);
      toast(`Created ${created} group dose plan(s) from Experimental Groups!`, 'success');
      await loadPlans();
    } catch (err: any) {
      toast(err.message, 'error');
    } finally {
      setBatchSaving(false);
    }
  };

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
  }, [activeProject?.id, dataVersion]);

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
          <h1 className="text-xl font-bold text-navy-900 dark:text-white">Dose Calculator</h1>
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
            <>
              <Button variant="secondary" size="sm" onClick={openBatchModal}>
                <Sparkles className="w-3.5 h-3.5" /> Auto-Fill All Groups
              </Button>
              <Button onClick={openCreateModal}>
                <Plus className="w-4 h-4" /> New Group Dose Plan
              </Button>
            </>
          )}
        </div>
      </div>

      {/* Quick Calculator & Dilution Side-by-Side */}
      <div className="grid grid-cols-1 xl:grid-cols-2 gap-6">
        <Card
          title="Dose Calculator"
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

      {/* Total Drug Required for Target Weight (in grams) */}
      {(() => {
        const doseRaw = Number(targetDrug.dose);
        const twRaw = Number(targetDrug.target_weight);
        const n = Number(targetDrug.num_animals);
        const days = Number(targetDrug.duration_days);
        const freq = Math.max(1, Number(targetDrug.freq_per_day) || 1);
        const overPct = Math.max(0, Number(targetDrug.overage_pct) || 0);
        const valid =
          targetDrug.dose.trim() !== '' &&
          targetDrug.target_weight.trim() !== '' &&
          doseRaw >= 0 &&
          twRaw > 0 &&
          n >= 1 &&
          days >= 1;
        const doseMgPerKg = targetDrug.dose_unit === 'µg/kg' ? doseRaw / 1000 : doseRaw;
        const twKg = valid ? (targetDrug.weight_unit === 'kg' ? twRaw : twRaw / 1000) : 0;
        const perAnimalDayMg = valid ? doseMgPerKg * twKg * freq : 0;
        const perGroupDayMg = valid ? perAnimalDayMg * n : 0;
        const totalDrugMg = valid ? doseMgPerKg * twKg * n * days * freq : 0;
        const totalDrugG = totalDrugMg / 1000;
        const factor = 1 + overPct / 100;
        const freqLabel = freq > 1 ? ` × ${freq}/day` : '';

        return (
          <Card
            title="Total Drug Required for Target Weight"
            subtitle="Total Drug Required (g) = (Dose × Target Body Weight [kg] × Total Animals in Group × Duration [days]) ÷ 1000"
            actions={
              activeProject && activeProject.groups.length > 0 ? (
                <div className="w-48">
                  <Select
                    value={targetDrug.group_id}
                    onChange={(e) => {
                      const gid = e.target.value;
                      const g = activeProject.groups.find((x) => String(x.id) === gid);
                      if (!g) {
                        setTargetDrug((prev) => ({ ...prev, group_id: '' }));
                        return;
                      }
                      const parsed = parseGroupTreatment(g.description, g.name);
                      setTargetDrug((prev) => ({
                        ...prev,
                        group_id: gid,
                        dose: parsed.prescribed_dose || prev.dose,
                        dose_unit: parsed.dose_unit,
                        num_animals: String(g.target_sample_size || prev.num_animals),
                      }));
                    }}
                  >
                    <option value="">Auto-fill from group…</option>
                    {activeProject.groups.map((g) => (
                      <option key={g.id} value={g.id}>
                        {g.code} — {g.name}
                      </option>
                    ))}
                  </Select>
                </div>
              ) : undefined
            }
          >
            <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-8 gap-3">
              <div>
                <FieldLabel>Dose</FieldLabel>
                <Input
                  type="number"
                  step="any"
                  min="0"
                  value={targetDrug.dose}
                  onChange={(e) => setTargetDrug({ ...targetDrug, dose: e.target.value })}
                />
              </div>
              <div>
                <FieldLabel>Dose Unit</FieldLabel>
                <Select
                  value={targetDrug.dose_unit}
                  onChange={(e) => setTargetDrug({ ...targetDrug, dose_unit: e.target.value })}
                >
                  <option value="mg/kg">mg/kg</option>
                  <option value="µg/kg">µg/kg</option>
                </Select>
              </div>
              <div>
                <FieldLabel>Target Body Weight</FieldLabel>
                <Input
                  type="number"
                  step="any"
                  min="0"
                  value={targetDrug.target_weight}
                  onChange={(e) => setTargetDrug({ ...targetDrug, target_weight: e.target.value })}
                />
              </div>
              <div>
                <FieldLabel>Weight Unit</FieldLabel>
                <Select
                  value={targetDrug.weight_unit}
                  onChange={(e) => setTargetDrug({ ...targetDrug, weight_unit: e.target.value })}
                >
                  <option value="g">g</option>
                  <option value="kg">kg</option>
                </Select>
              </div>
              <div>
                <FieldLabel>Animals in Group</FieldLabel>
                <Input
                  type="number"
                  step="1"
                  min="1"
                  value={targetDrug.num_animals}
                  onChange={(e) => setTargetDrug({ ...targetDrug, num_animals: e.target.value })}
                />
              </div>
              <div>
                <FieldLabel>Duration (days)</FieldLabel>
                <Input
                  type="number"
                  step="1"
                  min="1"
                  value={targetDrug.duration_days}
                  onChange={(e) => setTargetDrug({ ...targetDrug, duration_days: e.target.value })}
                />
              </div>
              <div>
                <FieldLabel>Freq (/day)</FieldLabel>
                <Input
                  type="number"
                  step="1"
                  min="1"
                  value={targetDrug.freq_per_day}
                  onChange={(e) => setTargetDrug({ ...targetDrug, freq_per_day: e.target.value })}
                />
              </div>
              <div>
                <FieldLabel>Overage (%)</FieldLabel>
                <Input
                  type="number"
                  step="any"
                  min="0"
                  value={targetDrug.overage_pct}
                  onChange={(e) => setTargetDrug({ ...targetDrug, overage_pct: e.target.value })}
                />
              </div>
            </div>

            {valid ? (
              <div className="mt-4 p-4 rounded-lg border bg-navy-900/5 border-teal-300 text-navy-900 dark:bg-teal-900/25 dark:border-teal-700 dark:text-teal-50 text-xs space-y-2.5">
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 tabular-nums">
                  <div>
                    <div className="text-[11px] opacity-75">Total Drug Required (g)</div>
                    <div className="text-2xl font-bold text-teal-700 dark:text-teal-300">
                      {totalDrugG.toFixed(4)} g
                    </div>
                    {overPct > 0 && (
                      <div className="text-[10px] opacity-80">
                        +{overPct}% overage: <strong>{(totalDrugG * factor).toFixed(4)} g</strong>
                      </div>
                    )}
                  </div>
                  <div>
                    <div className="text-[11px] opacity-75">Total Drug Required (mg)</div>
                    <div className="text-lg font-bold">
                      {totalDrugMg.toLocaleString(undefined, { maximumFractionDigits: 2 })} mg
                    </div>
                    {overPct > 0 && (
                      <div className="text-[10px] opacity-80">
                        +{overPct}%: {(totalDrugMg * factor).toLocaleString(undefined, { maximumFractionDigits: 2 })} mg
                      </div>
                    )}
                  </div>
                  <div>
                    <div className="text-[11px] opacity-75">Per Animal / Day</div>
                    <div className="text-lg font-bold">{perAnimalDayMg.toFixed(4)} mg</div>
                  </div>
                  <div>
                    <div className="text-[11px] opacity-75">Per Group / Day</div>
                    <div className="text-lg font-bold">{perGroupDayMg.toFixed(4)} mg</div>
                  </div>
                </div>
                <div className="pt-2 border-t border-teal-200 dark:border-teal-800 font-mono text-[12px]">
                  ({doseMgPerKg} mg/kg × {twKg.toFixed(4)} kg × {n} animals × {days} days{freqLabel}) ÷ 1000 ={' '}
                  <strong>{totalDrugG.toFixed(4)} g</strong>
                  {targetDrug.weight_unit === 'g' && (
                    <span className="ml-2 font-sans text-[11px] opacity-75">
                      (target weight {targetDrug.target_weight} g = {twKg.toFixed(4)} kg)
                    </span>
                  )}
                </div>
              </div>
            ) : (
              <p className="mt-3 text-xs text-red-600">
                Enter valid dose (≥ 0), target body weight (&gt; 0), animals in group (≥ 1), and duration (≥ 1 day).
              </p>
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

                <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 mb-4 text-xs">
                  <div className="p-3 rounded-lg bg-slate-50 dark:bg-navy-950 border border-slate-200 dark:border-navy-800">
                    <div className="text-slate-500">Total Drug Today / Group (Base / +{s.overage_percent}%)</div>
                    <div className="font-bold text-teal-700 dark:text-teal-300 mt-0.5 tabular-nums">{s.totals.drug_per_day_mg} / {s.totals.drug_per_day_with_overage_mg} mg</div>
                    <div className="text-[10px] text-slate-400 mt-0.5">{s.active_animal_count} animal(s) × {s.frequency_per_day}×/day</div>
                  </div>
                  <div className="p-3 rounded-lg bg-slate-50 dark:bg-navy-950 border border-slate-200 dark:border-navy-800">
                    <div className="text-slate-500">Avg Drug Today / Animal</div>
                    <div className="font-bold text-navy-900 dark:text-white mt-0.5 tabular-nums">{s.totals.drug_today_avg_per_animal_mg ?? (s.active_animal_count ? (s.totals.drug_per_day_mg / s.active_animal_count).toFixed(4) : '0')} mg</div>
                    <div className="text-[10px] text-slate-400 mt-0.5">Live from latest body weights</div>
                  </div>
                  <div className="p-3 rounded-lg bg-slate-50 dark:bg-navy-950 border border-slate-200 dark:border-navy-800">
                    <div className="text-slate-500">Total Drug / Group (Logged Weights)</div>
                    <div className="font-bold text-teal-700 dark:text-teal-300 mt-0.5 tabular-nums">{s.totals.drug_cumulative_group_mg ?? s.totals.drug_per_day_mg} / {s.totals.drug_cumulative_group_with_overage_mg ?? s.totals.drug_per_day_with_overage_mg} mg</div>
                    <div className="text-[10px] text-slate-400 mt-0.5">Actual sum across {s.totals.logged_weigh_in_days ?? 1} weigh-in day(s)</div>
                  </div>
                  {isDoseOnly ? (
                    <div className="p-3 rounded-lg bg-slate-50 dark:bg-navy-950 border border-slate-200 dark:border-navy-800">
                      <div className="text-slate-500">Est. Study Total ({s.duration_days}d, +{s.overage_percent}%)</div>
                      <div className="font-bold text-navy-900 dark:text-white mt-0.5 tabular-nums">{s.totals.drug_total_study_mg} / {s.totals.drug_total_study_with_overage_mg} mg</div>
                      <div className="text-[10px] text-slate-400 mt-0.5">If current weights stay constant</div>
                    </div>
                  ) : (
                    <div className="p-3 rounded-lg bg-slate-50 dark:bg-navy-950 border border-slate-200 dark:border-navy-800">
                      <div className="text-slate-500">Formulation Vol / Admin (+Overage)</div>
                      <div className="font-bold text-navy-900 dark:text-white mt-0.5 tabular-nums">{s.totals.volume_per_admin_ml} / {s.totals.volume_per_admin_with_overage_ml} mL</div>
                      <div className="text-[10px] text-slate-400 mt-0.5">Est. {s.duration_days}d drug: {s.totals.drug_total_study_mg} mg</div>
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
                          <th className="py-2 pr-3 whitespace-nowrap">Animal ID</th>
                          <th className="py-2 pr-3 whitespace-nowrap">Blinded Code</th>
                          <th className="py-2 pr-3 whitespace-nowrap">BW (g)</th>
                          <th className="py-2 pr-3 whitespace-nowrap">BW (kg)</th>
                          <th className="py-2 pr-3 whitespace-nowrap">Total Drug Today / Animal</th>
                          <th className="py-2 pr-3 whitespace-nowrap">Cumulative / Animal</th>
                          {!isDoseOnly && (
                            <>
                              <th className="py-2 pr-3 whitespace-nowrap">Volume (mL)</th>
                              <th className="py-2 pr-3 whitespace-nowrap">Volume (µL)</th>
                              <th className="py-2 pr-3 whitespace-nowrap">Max Allowed (mL)</th>
                              <th className="py-2 whitespace-nowrap">Status</th>
                            </>
                          )}
                          {isDoseOnly && <th className="py-2 whitespace-nowrap">Calculation</th>}
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100 dark:divide-navy-800 tabular-nums">
                        {s.animal_doses.map((r: any) => (
                          <tr key={r.animal_id} className={r.exceeds_limit ? 'bg-red-50/70 dark:bg-red-950/30 font-semibold text-red-800 dark:text-red-300' : ''}>
                            <td className="py-2 pr-3 font-medium whitespace-nowrap">{r.animal_id}</td>
                            <td className="py-2 pr-3 font-mono text-[11px]">{r.blinded_code || '—'}</td>
                            <td className="py-2 pr-3">{r.body_weight_g.toFixed(1)}</td>
                            <td className="py-2 pr-3">{r.body_weight_kg.toFixed(4)}</td>
                            <td className="py-2 pr-3 font-semibold text-teal-700 dark:text-teal-300 whitespace-nowrap">
                              {Number(r.drug_today_mg ?? r.drug_dose_mg).toFixed(4)} mg
                            </td>
                            <td className="py-2 pr-3 text-slate-700 dark:text-slate-200 whitespace-nowrap">
                              {Number(r.drug_cumulative_mg ?? r.drug_dose_mg).toFixed(4)} mg
                              {r.logged_days > 0 && <span className="text-[10px] text-slate-400 ml-1">({r.logged_days}d)</span>}
                            </td>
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
                              <td className="py-2 font-mono text-[11px] text-slate-500 whitespace-nowrap">
                                {s.dose_mg_per_kg} mg/kg × {r.body_weight_kg.toFixed(4)} kg{s.frequency_per_day > 1 ? ` × ${s.frequency_per_day}` : ''} = {Number(r.drug_today_mg ?? r.drug_dose_mg).toFixed(4)} mg
                              </td>
                            )}
                          </tr>
                        ))}
                      </tbody>
                      <tfoot>
                        <tr className="border-t-2 border-teal-600/40 bg-teal-50/70 dark:bg-teal-950/40 font-bold text-navy-900 dark:text-white tabular-nums">
                          <td className="py-2.5 pr-3 whitespace-nowrap" colSpan={2}>
                            Total / Group ({s.active_animal_count} animals)
                          </td>
                          <td className="py-2.5 pr-3">{Number(s.totals.total_body_weight_g ?? 0).toFixed(1)}</td>
                          <td className="py-2.5 pr-3">{Number(s.totals.total_body_weight_kg ?? 0).toFixed(4)}</td>
                          <td className="py-2.5 pr-3 text-teal-700 dark:text-teal-300 whitespace-nowrap">
                            {Number(s.totals.drug_per_day_mg).toFixed(4)} mg
                          </td>
                          <td className="py-2.5 pr-3 whitespace-nowrap">
                            {Number(s.totals.drug_cumulative_group_mg ?? s.totals.drug_per_day_mg).toFixed(4)} mg
                          </td>
                          {!isDoseOnly && (
                            <>
                              <td className="py-2.5 pr-3">{Number(s.totals.volume_per_admin_ml).toFixed(4)}</td>
                              <td className="py-2.5 pr-3" colSpan={3}></td>
                            </>
                          )}
                          {isDoseOnly && (
                            <td className="py-2.5 font-normal text-[11px] text-slate-500 dark:text-slate-400">
                              Auto-updates when body weights change in Body Weights tab
                            </td>
                          )}
                        </tr>
                      </tfoot>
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
              <Select value={planForm.group_id} onChange={(e) => applyGroupToPlanForm(e.target.value)} required>
                {activeProject?.groups.map((g) => (
                  <option key={g.id} value={g.id}>{g.name} ({g.code})</option>
                ))}
              </Select>
            </div>
            <div><FieldLabel required>Drug / Extract Name</FieldLabel><Input value={planForm.drug_name} onChange={(e) => setPlanForm({ ...planForm, drug_name: e.target.value })} placeholder="e.g., Sitagliptin or Plant Extract" required /></div>

            {parsedHint && parsedHint.raw_description && (
              <div className="sm:col-span-2 p-2.5 rounded-lg bg-teal-50 dark:bg-teal-950/40 border border-teal-200 dark:border-teal-700/60 text-[11px] text-teal-900 dark:text-teal-200 space-y-1.5">
                <div className="flex flex-wrap items-center gap-1.5">
                  <Sparkles className="w-3.5 h-3.5 shrink-0 text-teal-600" />
                  <span>
                    Auto-filled from group description: <strong>{parsedHint.raw_description}</strong>
                  </span>
                </div>
                {parsedHint.source === 'combo' && parsedHint.components.length > 1 && (
                  <div className="flex flex-wrap items-center gap-1.5 pt-0.5">
                    <span className="opacity-80">Multiple drugs detected — click to fill:</span>
                    {parsedHint.components.map((c, idx) => (
                      <button
                        key={idx}
                        type="button"
                        onClick={() => setPlanForm((f) => ({ ...f, drug_name: c.drug, prescribed_dose: c.dose, dose_unit: c.unit }))}
                        className="px-2 py-0.5 rounded bg-white dark:bg-navy-900 border border-teal-300 dark:border-teal-600 font-medium hover:bg-teal-100 dark:hover:bg-teal-900/60"
                      >
                        {c.drug} ({c.dose} {c.unit})
                      </button>
                    ))}
                    {parsedHint.components.every((c) => c.unit === parsedHint.components[0].unit) && (
                      <button
                        type="button"
                        onClick={() => {
                          const total = parsedHint.components.reduce((acc, c) => acc + Number(c.dose), 0);
                          setPlanForm((f) => ({
                            ...f,
                            drug_name: parsedHint.components.map((c) => c.drug).join(' + '),
                            prescribed_dose: String(Number(total.toFixed(4))),
                            dose_unit: parsedHint.components[0].unit,
                          }));
                        }}
                        className="px-2 py-0.5 rounded bg-teal-700 text-white font-medium hover:bg-teal-800"
                      >
                        Combined ({Number(parsedHint.components.reduce((acc, c) => acc + Number(c.dose), 0).toFixed(4))} {parsedHint.components[0].unit})
                      </button>
                    )}
                  </div>
                )}
                {parsedHint.source === 'vehicle_only' && (
                  <div className="text-amber-800 dark:text-amber-300">
                    No mg/kg or µg/kg dose found in description — set to 0 mg/kg (vehicle/control). Edit if needed before saving.
                  </div>
                )}
              </div>
            )}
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

      {/* Auto-Fill All Groups Batch Modal */}
      <Modal open={batchOpen} onClose={() => setBatchOpen(false)} title="Auto-Fill Dose Plans from Experimental Groups" size="xl">
        <form onSubmit={handleBatchCreate} className="space-y-4">
          <p className="text-xs text-slate-500 dark:text-slate-400">
            Review drugs &amp; doses parsed directly from your <strong>Experimental Groups</strong> descriptions. Combination groups (with <code>+</code>) are split into separate rows so every drug is calculated individually. Verify values before creating.
          </p>

          <div className="grid grid-cols-3 gap-3">
            <div><FieldLabel>Frequency (/day)</FieldLabel><Input type="number" min={1} max={12} value={batchFreq} onChange={(e) => setBatchFreq(e.target.value)} /></div>
            <div><FieldLabel>Duration (days)</FieldLabel><Input type="number" min={1} max={365} value={batchDays} onChange={(e) => setBatchDays(e.target.value)} /></div>
            <div><FieldLabel>Overage (%)</FieldLabel><Input type="number" step="any" min={0} max={200} value={batchOverage} onChange={(e) => setBatchOverage(e.target.value)} /></div>
          </div>

          <div className="overflow-x-auto max-h-80 overflow-y-auto border border-slate-200 dark:border-navy-700 rounded-lg">
            <table className="w-full text-xs">
              <thead className="bg-slate-50 dark:bg-navy-950 sticky top-0">
                <tr className="text-left border-b border-slate-200 dark:border-navy-700 text-slate-500">
                  <th className="py-2 px-2 w-8">Use</th>
                  <th className="py-2 pr-2 whitespace-nowrap">Group</th>
                  <th className="py-2 pr-2">Drug / Extract Name</th>
                  <th className="py-2 pr-2 w-24">Std Dose</th>
                  <th className="py-2 pr-2 w-24">Unit</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-navy-800">
                {batchRows.map((row, idx) => (
                  <tr key={`${row.group_id}-${idx}`}>
                    <td className="py-2 px-2">
                      <input
                        type="checkbox"
                        checked={row.selected}
                        onChange={(e) => setBatchRows((prev) => prev.map((r, i) => (i === idx ? { ...r, selected: e.target.checked } : r)))}
                        className="rounded border-slate-300 text-teal-700"
                      />
                    </td>
                    <td className="py-2 pr-2 whitespace-nowrap">
                      <Badge tone="navy">{row.group_code}</Badge>
                      <div className="text-[10px] text-slate-400 max-w-[160px] truncate">{row.group_name}</div>
                    </td>
                    <td className="py-2 pr-2">
                      <Input
                        value={row.drug_name}
                        onChange={(e) => setBatchRows((prev) => prev.map((r, i) => (i === idx ? { ...r, drug_name: e.target.value } : r)))}
                        className="py-1 px-2 text-xs"
                      />
                    </td>
                    <td className="py-2 pr-2">
                      <Input
                        type="number"
                        step="any"
                        min="0"
                        value={row.prescribed_dose}
                        onChange={(e) => setBatchRows((prev) => prev.map((r, i) => (i === idx ? { ...r, prescribed_dose: e.target.value } : r)))}
                        className="py-1 px-2 text-xs"
                      />
                    </td>
                    <td className="py-2 pr-2">
                      <Select
                        value={row.dose_unit}
                        onChange={(e) => setBatchRows((prev) => prev.map((r, i) => (i === idx ? { ...r, dose_unit: e.target.value as any } : r)))}
                        className="py-1 px-2 text-xs"
                      >
                        <option value="mg/kg">mg/kg</option>
                        <option value="µg/kg">µg/kg</option>
                      </Select>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="flex justify-end gap-2 pt-1">
            <Button variant="outline" type="button" onClick={() => setBatchOpen(false)}>Cancel</Button>
            <Button type="submit" disabled={batchSaving}>
              <Sparkles className="w-3.5 h-3.5" /> {batchSaving ? 'Creating…' : `Create ${batchRows.filter((r) => r.selected).length} Dose Plan(s)`}
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
};
