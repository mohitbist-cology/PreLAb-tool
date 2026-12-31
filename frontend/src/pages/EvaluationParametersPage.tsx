import React, { useEffect, useMemo, useState } from 'react';
import { Activity, Check, Download, Plus, Save, Sparkles, Trash2 } from 'lucide-react';
import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { apiDownload, apiFetch } from '../api';
import { useApp } from '../context/AppContext';
import { EvaluationParameterDef } from '../types';
import { Badge, Button, Card, EmptyState, FieldLabel, Input, Select } from '../components/ui';

interface EvalRecord {
  id: number;
  subject_id: number;
  animal_id: string;
  blinded_code?: string | null;
  group_code: string;
  group_name: string;
  group_color: string;
  parameter_key: string;
  parameter_label: string;
  unit: string;
  recorded_date: string;
  day_label?: string | null;
  value_numeric?: number | null;
  value_text?: string | null;
  timepoint_values?: Record<string, number> | null;
  computed_auc?: number | null;
  notes?: string | null;
}

interface EvalSubject {
  id: number;
  animal_id: string;
  blinded_code?: string | null;
  sex: string;
  latest_weight_g: number;
  group_code: string;
  group_name: string;
  group_color: string;
  is_dropped_out: boolean;
  is_deceased: boolean;
}

interface EvalPayload {
  project_id: number;
  detected_disease?: string | null;
  parameters: EvaluationParameterDef[];
  groups: { id: number; code: string; name: string; color: string }[];
  subjects: EvalSubject[];
  records: EvalRecord[];
}

function calcOgttAuc(tps: number[], vals: Record<string, string>): number | null {
  const pts: [number, number][] = [];
  for (const t of tps) {
    const raw = vals[String(t)];
    if (raw !== undefined && raw.trim() !== '' && !Number.isNaN(Number(raw))) {
      pts.push([t, Number(raw)]);
    }
  }
  if (pts.length < 2) return null;
  pts.sort((a, b) => a[0] - b[0]);
  let auc = 0;
  for (let i = 0; i < pts.length - 1; i++) {
    auc += ((pts[i][1] + pts[i + 1][1]) / 2) * (pts[i + 1][0] - pts[i][0]);
  }
  return Number(auc.toFixed(2));
}

export const EvaluationParametersPage: React.FC = () => {
  const { activeProject, refreshProjects, setRoute, user, toast, dataVersion } = useApp();
  const [data, setData] = useState<EvalPayload | null>(null);
  const [selectedKey, setSelectedKey] = useState<string>('');
  const [recordedDate, setRecordedDate] = useState<string>(() => new Date().toISOString().slice(0, 10));
  const [dayLabel, setDayLabel] = useState<string>('Day 0');
  const [groupFilter, setGroupFilter] = useState<string>('ALL');
  const [notes, setNotes] = useState<string>('');

  // Draft values per subject
  const [numDraft, setNumDraft] = useState<Record<number, string>>({});
  const [txtDraft, setTxtDraft] = useState<Record<number, string>>({});
  const [ogttDraft, setOgttDraft] = useState<Record<number, Record<string, string>>>({});
  const [saving, setSaving] = useState(false);

  // Quick-add suggestions when disease detected but no parameters picked yet
  const [suggest, setSuggest] = useState<any>(null);
  const [pickedKeys, setPickedKeys] = useState<string[]>([]);

  const canDelete = user?.role === 'PI' || user?.role === 'Researcher';

  const load = async () => {
    if (!activeProject) return;
    try {
      const res = await apiFetch<EvalPayload>(`/evaluations/project/${activeProject.id}/records`);
      setData(res);
      if (res.parameters.length > 0 && (!selectedKey || !res.parameters.some((p) => p.key === selectedKey))) {
        setSelectedKey(res.parameters[0].key);
      }
      if (res.parameters.length === 0) {
        const s = await apiFetch(`/evaluations/suggest?title=${encodeURIComponent(activeProject.title)}`);
        setSuggest(s);
        if (s.detected && s.suggested_parameters?.length) {
          setPickedKeys(s.suggested_parameters.slice(0, 6).map((p: any) => p.key));
        }
      }
    } catch (err: any) {
      toast(err.message, 'error');
    }
  };

  useEffect(() => {
    setNumDraft({});
    setTxtDraft({});
    setOgttDraft({});
    setGroupFilter('ALL');
    load();
  }, [activeProject?.id, dataVersion]);

  const activeParam = useMemo(
    () => data?.parameters.find((p) => p.key === selectedKey) ?? data?.parameters[0] ?? null,
    [data, selectedKey]
  );

  const ogttTimepoints = activeParam?.timepoints?.length ? activeParam.timepoints : [0, 30, 60, 90, 120];

  const paramRecords = useMemo(
    () => (data?.records || []).filter((r) => activeParam && r.parameter_key === activeParam.key),
    [data, activeParam]
  );

  const filteredSubjects = useMemo(
    () => (data?.subjects || []).filter((s) => groupFilter === 'ALL' || s.group_code === groupFilter),
    [data, groupFilter]
  );

  // Latest group mean chart (for numeric & OGTT AUC)
  const chartData = useMemo(() => {
    if (!data || !activeParam || activeParam.input_type === 'text') return [];
    const byGroup: Record<string, { code: string; name: string; color: string; vals: number[] }> = {};
    for (const g of data.groups) {
      byGroup[g.code] = { code: g.code, name: g.name, color: g.color || '#0f766e', vals: [] };
    }
    // Use latest reading per subject
    const latestBySubj = new Map<number, number>();
    for (const r of paramRecords) {
      const v = activeParam.input_type === 'ogtt' ? r.computed_auc : r.value_numeric;
      if (v !== null && v !== undefined) latestBySubj.set(r.subject_id, v);
    }
    for (const s of data.subjects) {
      const v = latestBySubj.get(s.id);
      if (v !== undefined) {
        if (!byGroup[s.group_code]) {
          byGroup[s.group_code] = { code: s.group_code, name: s.group_name, color: s.group_color, vals: [] };
        }
        byGroup[s.group_code].vals.push(v);
      }
    }
    return Object.values(byGroup)
      .filter((g) => g.vals.length > 0)
      .map((g) => {
        const mean = g.vals.reduce((a, b) => a + b, 0) / g.vals.length;
        const sd =
          g.vals.length > 1
            ? Math.sqrt(g.vals.reduce((a, b) => a + (b - mean) ** 2, 0) / (g.vals.length - 1))
            : 0;
        return {
          code: g.code,
          name: g.name,
          color: g.color,
          mean: Number(mean.toFixed(2)),
          sd: Number(sd.toFixed(2)),
          n: g.vals.length,
        };
      });
  }, [data, activeParam, paramRecords]);

  const handleQuickApplySuggestions = async () => {
    if (!activeProject || !suggest?.suggested_parameters) return;
    const chosen: EvaluationParameterDef[] = suggest.suggested_parameters
      .filter((p: any) => pickedKeys.includes(p.key))
      .map((p: any) => ({
        key: p.key,
        label: p.label,
        unit: p.unit,
        category: p.category,
        input_type: p.input_type || 'numeric',
        timepoints: p.timepoints || [],
      }));
    if (chosen.length === 0) {
      toast('Select at least one parameter.', 'info');
      return;
    }
    try {
      await apiFetch(`/projects/${activeProject.id}`, {
        method: 'PUT',
        body: JSON.stringify({
          detected_disease: suggest.primary_model?.id || activeProject.detected_disease,
          evaluation_parameters: chosen,
        }),
      });
      toast(`Added ${chosen.length} evaluation parameter(s)!`, 'success');
      await refreshProjects();
      await load();
    } catch (err: any) {
      toast(err.message, 'error');
    }
  };

  const handleSaveBatch = async () => {
    if (!activeProject || !activeParam) return;
    const entries: any[] = [];
    for (const s of filteredSubjects) {
      if (activeParam.input_type === 'ogtt') {
        const tpMap = ogttDraft[s.id];
        if (!tpMap) continue;
        const cleanTp: Record<string, number> = {};
        for (const [k, v] of Object.entries(tpMap)) {
          if (v.trim() !== '' && !Number.isNaN(Number(v))) cleanTp[k] = Number(v);
        }
        if (Object.keys(cleanTp).length > 0) {
          entries.push({ subject_id: s.id, timepoint_values: cleanTp });
        }
      } else if (activeParam.input_type === 'text') {
        const v = (txtDraft[s.id] || '').trim();
        if (v) entries.push({ subject_id: s.id, value_text: v });
      } else {
        const v = (numDraft[s.id] || '').trim();
        if (v !== '' && !Number.isNaN(Number(v))) entries.push({ subject_id: s.id, value_numeric: Number(v) });
      }
    }
    if (entries.length === 0) {
      toast('Enter at least one reading before saving.', 'info');
      return;
    }
    setSaving(true);
    try {
      const res = await apiFetch<{ saved: number; auto_homa_ir?: number }>(`/evaluations/project/${activeProject.id}/records/batch`, {
        method: 'POST',
        body: JSON.stringify({
          parameter_key: activeParam.key,
          parameter_label: activeParam.label,
          unit: activeParam.unit,
          recorded_date: recordedDate,
          day_label: dayLabel.trim() || null,
          notes: notes.trim() || null,
          entries,
        }),
      });
      setNumDraft({});
      setTxtDraft({});
      setOgttDraft({});
      setNotes('');
      toast(
        res.auto_homa_ir
          ? `Saved ${res.saved} reading(s) & auto-calculated ${res.auto_homa_ir} HOMA-IR value(s)!`
          : `Saved ${res.saved} reading(s) for ${activeParam.label}!`,
        'success'
      );
      if (res.auto_homa_ir) await refreshProjects();
      await load();
    } catch (err: any) {
      toast(err.message, 'error');
    } finally {
      setSaving(false);
    }
  };

  if (!activeProject) {
    return (
      <EmptyState
        icon={<Activity className="w-5 h-5" />}
        title="Select a project"
        description="Choose a research project to record disease-model evaluation parameters."
      />
    );
  }

  // Detected disease in title, but parameters not yet confirmed
  if (data && data.parameters.length === 0) {
    return (
      <div className="space-y-6">
        <div>
          <h1 className="text-xl font-bold text-navy-900 dark:text-white">Evaluation Parameters</h1>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            Select parameters for <strong>{activeProject.title}</strong> to start logging experimental readings.
          </p>
        </div>

        {suggest?.detected ? (
          <Card
            title={`Suggested Parameters — ${suggest.primary_model?.name}`}
            subtitle={`Source: ${suggest.primary_model?.source}. Click to select/deselect parameters and activate data entry.`}
            actions={
              <Button size="sm" onClick={handleQuickApplySuggestions}>
                <Sparkles className="w-3.5 h-3.5" /> Add {pickedKeys.length} Selected Parameter(s)
              </Button>
            }
          >
            <div className="flex flex-wrap gap-2 mb-3">
              <Button
                variant="outline"
                size="sm"
                onClick={() => setPickedKeys(suggest.suggested_parameters.map((p: any) => p.key))}
              >
                Select All
              </Button>
              <Button variant="ghost" size="sm" onClick={() => setPickedKeys([])}>
                Clear
              </Button>
            </div>
            <div className="flex flex-wrap gap-2">
              {suggest.suggested_parameters.map((p: any) => {
                const on = pickedKeys.includes(p.key);
                return (
                  <button
                    key={p.key}
                    type="button"
                    onClick={() =>
                      setPickedKeys((prev) => (prev.includes(p.key) ? prev.filter((k) => k !== p.key) : [...prev, p.key]))
                    }
                    className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border text-xs font-medium transition-colors ${
                      on
                        ? 'bg-teal-700 text-white border-teal-700'
                        : 'bg-slate-50 dark:bg-navy-950 border-slate-200 dark:border-navy-700 text-slate-700 dark:text-slate-200 hover:border-teal-500'
                    }`}
                  >
                    {on && <Check className="w-3.5 h-3.5" />}
                    <span>{p.label}</span>
                    {p.unit && <span className="opacity-75">({p.unit})</span>}
                  </button>
                );
              })}
            </div>
          </Card>
        ) : (
          <EmptyState
            icon={<Activity className="w-5 h-5" />}
            title="No evaluation parameters added yet"
            description="Open Research Projects and click Edit Parameters to add custom evaluation markers."
            action={<Button onClick={() => setRoute('projects')}>Go to Research Projects</Button>}
          />
        )}
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="text-xl font-bold text-navy-900 dark:text-white">Evaluation Parameters</h1>
            {activeProject.detected_disease && (
              <Badge tone="teal">{activeProject.detected_disease.toUpperCase().replace('_', ' ')}</Badge>
            )}
          </div>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            Record disease-model endpoints, auto-calculate OGTT trapezoidal AUC, visualize group means, and export Excel workbooks.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Button variant="outline" size="sm" onClick={() => setRoute('projects')}>
            <Plus className="w-3.5 h-3.5" /> Manage Parameters
          </Button>
          <Button
            variant="outline"
            size="sm"
            onClick={() =>
              apiDownload(`/evaluations/project/${activeProject.id}/export/xlsx`, `evaluations_${activeProject.id}.xlsx`).catch(
                (e) => toast(e.message, 'error')
              )
            }
          >
            <Download className="w-3.5 h-3.5" /> Export Excel
          </Button>
        </div>
      </div>

      {/* Parameter Switcher Pills */}
      <div className="flex flex-wrap gap-2">
        {(data?.parameters || []).map((p) => {
          const active = activeParam?.key === p.key;
          const count = (data?.records || []).filter((r) => r.parameter_key === p.key).length;
          return (
            <button
              key={p.key}
              type="button"
              onClick={() => {
                setSelectedKey(p.key);
                setNumDraft({});
                setTxtDraft({});
                setOgttDraft({});
              }}
              className={`px-3 py-1.5 rounded-lg border text-xs font-medium transition-colors flex items-center gap-1.5 ${
                active
                  ? 'bg-teal-700 text-white border-teal-700 shadow-sm'
                  : 'bg-white dark:bg-navy-900 border-slate-200 dark:border-navy-700 text-slate-700 dark:text-slate-200 hover:border-teal-500'
              }`}
            >
              <span>{p.label}</span>
              {p.unit && <span className="opacity-75">({p.unit})</span>}
              {count > 0 && (
                <span className={`px-1.5 py-0.5 rounded-full text-[10px] ${active ? 'bg-white/20' : 'bg-slate-100 dark:bg-navy-800'}`}>
                  {count}
                </span>
              )}
            </button>
          );
        })}
      </div>

      {/* Auto HOMA-IR Banner when viewing HOMA-IR parameter */}
      {activeParam?.key === 'homa_ir' && (
        <div className="p-4 rounded-xl bg-teal-50 dark:bg-teal-950/40 border border-teal-200 dark:border-teal-700/70 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 text-xs text-teal-950 dark:text-teal-100">
          <div className="space-y-1">
            <div className="font-bold flex items-center gap-1.5">
              <Sparkles className="w-4 h-4 text-teal-600" />
              Automatic HOMA-IR Calculation
            </div>
            <div className="font-mono text-[12px]">
              HOMA-IR = (FBG [mg/dL] × Fasting Insulin [µIU/mL]) ÷ 405
            </div>
            <p className="text-[11px] opacity-80">
              Automatically updates whenever you save <strong>FBG</strong> (mg/dL or mmol/L) and <strong>Fasting / Serum Insulin (FI)</strong> (µIU/mL) for an animal. (SI equivalent: FBG [mmol/L] × FI [µIU/mL] ÷ 22.5.)
            </p>
          </div>
          <Button
            size="sm"
            className="shrink-0"
            onClick={async () => {
              if (!activeProject) return;
              try {
                const res = await apiFetch<{ computed: number }>(`/evaluations/project/${activeProject.id}/calculate-homa-ir`, {
                  method: 'POST',
                });
                toast(`Auto-calculated HOMA-IR for ${res.computed} animal(s)!`, 'success');
                await refreshProjects();
                await load();
              } catch (err: any) {
                toast(err.message, 'error');
              }
            }}
          >
            <Sparkles className="w-3.5 h-3.5" /> Recalculate from FBG &amp; FI
          </Button>
        </div>
      )}

      {/* Group Mean Chart */}
      {chartData.length > 0 && activeParam && (
        <Card
          title={`Latest Group Mean — ${activeParam.label}${activeParam.input_type === 'ogtt' ? ' (AUC)' : ''}`}
          subtitle={
            activeParam.input_type === 'ogtt'
              ? 'Trapezoidal Area Under Curve (mg·min/dL) from latest OGTT reading per animal'
              : `Unit: ${activeParam.unit || '—'} (latest recorded value per animal)`
          }
        >
          <div className="h-60">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={chartData} margin={{ top: 10, right: 20, left: -10, bottom: 5 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#cbd5e1" opacity={0.4} />
                <XAxis dataKey="code" tick={{ fontSize: 12 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                <Bar dataKey="mean" name={`Mean (${activeParam.input_type === 'ogtt' ? 'AUC' : activeParam.unit})`} radius={[4, 4, 0, 0]}>
                  {chartData.map((g, i) => (
                    <Cell key={i} fill={g.color || '#0f766e'} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
          <div className="flex flex-wrap gap-2 mt-2">
            {chartData.map((g) => (
              <Badge key={g.code} tone="neutral">
                {g.code}: {g.mean} ± {g.sd} (n={g.n})
              </Badge>
            ))}
          </div>
        </Card>
      )}

      {/* Batch Data Entry Card */}
      {activeParam && (
        <Card
          title={`Record Readings — ${activeParam.label}`}
          subtitle={
            activeParam.input_type === 'ogtt'
              ? 'Enter glucose values (mg/dL) at each minute timepoint — trapezoidal AUC is calculated live automatically.'
              : activeParam.input_type === 'text'
              ? 'Enter categorical observation (e.g., Proestrus, Estrus, Metestrus, Diestrus) per animal.'
              : `Enter values in ${activeParam.unit || 'units'} per animal and click Save All Readings.`
          }
          actions={
            <Button size="sm" onClick={handleSaveBatch} disabled={saving}>
              <Save className="w-3.5 h-3.5" /> {saving ? 'Saving…' : 'Save All Readings'}
            </Button>
          }
        >
          <div className="grid grid-cols-1 sm:grid-cols-4 gap-3 mb-4">
            <div>
              <FieldLabel>Date</FieldLabel>
              <Input type="date" value={recordedDate} onChange={(e) => setRecordedDate(e.target.value)} />
            </div>
            <div>
              <FieldLabel>Day / Timepoint Label</FieldLabel>
              <Input value={dayLabel} onChange={(e) => setDayLabel(e.target.value)} placeholder="e.g., Day 0, Day 14, Day 28" />
            </div>
            <div>
              <FieldLabel>Filter Group</FieldLabel>
              <Select value={groupFilter} onChange={(e) => setGroupFilter(e.target.value)}>
                <option value="ALL">All Groups ({data?.subjects.length || 0} animals)</option>
                {(data?.groups || []).map((g) => (
                  <option key={g.id} value={g.code}>
                    {g.name} ({g.code})
                  </option>
                ))}
              </Select>
            </div>
            <div>
              <FieldLabel>Session Notes (optional)</FieldLabel>
              <Input value={notes} onChange={(e) => setNotes(e.target.value)} placeholder="e.g., 12h fasting, tail-vein" />
            </div>
          </div>

          {filteredSubjects.length === 0 ? (
            <EmptyState
              icon={<Activity className="w-5 h-5" />}
              title="No animals registered yet"
              description="Add animals in Groups & Animals to start recording evaluation parameter values."
            />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-xs">
                <thead>
                  <tr className="text-left border-b border-slate-200 dark:border-navy-700 text-slate-500">
                    <th className="py-2 pr-3 sticky left-0 bg-white dark:bg-navy-900 whitespace-nowrap">Animal ID</th>
                    <th className="py-2 pr-3 whitespace-nowrap">Group</th>
                    {activeParam.input_type === 'ogtt' ? (
                      <>
                        {ogttTimepoints.map((tp) => (
                          <th key={tp} className="py-2 pr-2 whitespace-nowrap font-mono">{tp} min</th>
                        ))}
                        <th className="py-2 pl-2 whitespace-nowrap text-teal-700 dark:text-teal-300">Auto AUC</th>
                      </>
                    ) : (
                      <th className="py-2 pr-3 whitespace-nowrap">
                        {activeParam.label} {activeParam.unit ? `(${activeParam.unit})` : ''}
                      </th>
                    )}
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-navy-800">
                  {filteredSubjects.map((s) => {
                    const liveAuc =
                      activeParam.input_type === 'ogtt' ? calcOgttAuc(ogttTimepoints, ogttDraft[s.id] || {}) : null;
                    return (
                      <tr key={s.id} className={s.is_deceased ? 'opacity-60' : ''}>
                        <td className="py-2 pr-3 font-semibold text-navy-900 dark:text-white sticky left-0 bg-white dark:bg-navy-900 whitespace-nowrap">
                          {s.animal_id}
                          {s.blinded_code && <div className="text-[10px] font-mono font-normal text-slate-400">{s.blinded_code}</div>}
                        </td>
                        <td className="py-2 pr-3 whitespace-nowrap">
                          <Badge tone="navy">{s.group_code}</Badge>
                        </td>
                        {activeParam.input_type === 'ogtt' ? (
                          <>
                            {ogttTimepoints.map((tp) => (
                              <td key={tp} className="py-1.5 pr-2 min-w-[76px]">
                                <Input
                                  type="number"
                                  step="any"
                                  placeholder="mg/dL"
                                  value={ogttDraft[s.id]?.[String(tp)] ?? ''}
                                  onChange={(e) =>
                                    setOgttDraft((prev) => ({
                                      ...prev,
                                      [s.id]: { ...(prev[s.id] || {}), [String(tp)]: e.target.value },
                                    }))
                                  }
                                  className="py-1 px-2 text-xs"
                                />
                              </td>
                            ))}
                            <td className="py-2 pl-2 font-bold text-teal-700 dark:text-teal-300 tabular-nums whitespace-nowrap">
                              {liveAuc !== null ? `${liveAuc.toFixed(1)}` : '—'}
                            </td>
                          </>
                        ) : activeParam.input_type === 'text' ? (
                          <td className="py-1.5 pr-3 min-w-[200px]">
                            <Input
                              placeholder="e.g., Proestrus / Estrus / Metestrus / Diestrus"
                              value={txtDraft[s.id] ?? ''}
                              onChange={(e) => setTxtDraft((prev) => ({ ...prev, [s.id]: e.target.value }))}
                              className="py-1 px-2 text-xs"
                            />
                          </td>
                        ) : (
                          <td className="py-1.5 pr-3 min-w-[160px] max-w-[240px]">
                            <Input
                              type="number"
                              step="any"
                              placeholder={activeParam.unit || 'Enter value'}
                              value={numDraft[s.id] ?? ''}
                              onChange={(e) => setNumDraft((prev) => ({ ...prev, [s.id]: e.target.value }))}
                              className="py-1 px-2 text-xs"
                            />
                          </td>
                        )}
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </Card>
      )}

      {/* Recorded History Table */}
      {activeParam && (
        <Card title={`Saved Readings Log — ${activeParam.label} (${paramRecords.length})`} subtitle="Chronological experimental dataset">
          {paramRecords.length === 0 ? (
            <p className="text-xs text-slate-500 py-5 text-center">No readings logged yet for {activeParam.label}.</p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-xs">
                <thead>
                  <tr className="text-left border-b border-slate-200 dark:border-navy-700 text-slate-500">
                    <th className="py-2 pr-3 whitespace-nowrap">Date</th>
                    <th className="py-2 pr-3 whitespace-nowrap">Day</th>
                    <th className="py-2 pr-3 whitespace-nowrap">Animal ID</th>
                    <th className="py-2 pr-3 whitespace-nowrap">Group</th>
                    <th className="py-2 pr-3 whitespace-nowrap">
                      {activeParam.input_type === 'ogtt' ? 'Timepoints & Auto AUC' : 'Value'}
                    </th>
                    <th className="py-2 pr-3">Notes</th>
                    {canDelete && <th className="py-2 text-right">Del</th>}
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-navy-800 tabular-nums">
                  {paramRecords.map((r) => (
                    <tr key={r.id}>
                      <td className="py-2 pr-3 whitespace-nowrap font-mono text-[11px]">{r.recorded_date}</td>
                      <td className="py-2 pr-3 whitespace-nowrap">{r.day_label || '—'}</td>
                      <td className="py-2 pr-3 font-medium whitespace-nowrap">{r.animal_id}</td>
                      <td className="py-2 pr-3 whitespace-nowrap"><Badge tone="navy">{r.group_code}</Badge></td>
                      <td className="py-2 pr-3 font-semibold text-teal-700 dark:text-teal-300">
                        {r.timepoint_values ? (
                          <span>
                            {Object.entries(r.timepoint_values)
                              .sort((a, b) => Number(a[0]) - Number(b[0]))
                              .map(([t, v]) => `${t}m:${v}`)
                              .join(' • ')}{' '}
                            <Badge tone="teal" className="ml-1">AUC: {r.computed_auc}</Badge>
                          </span>
                        ) : r.value_numeric !== null && r.value_numeric !== undefined ? (
                          `${r.value_numeric} ${r.unit}`
                        ) : (
                          r.value_text || '—'
                        )}
                      </td>
                      <td className="py-2 pr-3 text-slate-500">{r.notes || '—'}</td>
                      {canDelete && (
                        <td className="py-2 text-right">
                          <button
                            onClick={async () => {
                              if (!window.confirm('Delete this reading?')) return;
                              await apiFetch(`/evaluations/records/${r.id}`, { method: 'DELETE' });
                              load();
                            }}
                            className="p-1 text-slate-400 hover:text-red-600"
                            title="Delete reading"
                          >
                            <Trash2 className="w-3.5 h-3.5" />
                          </button>
                        </td>
                      )}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>
      )}
    </div>
  );
};
