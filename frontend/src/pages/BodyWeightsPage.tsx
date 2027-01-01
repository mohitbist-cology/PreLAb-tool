import React, { useEffect, useMemo, useState } from 'react';
import { AlertTriangle, Calendar, Download, Pencil, Save, Scale, Trash2 } from 'lucide-react';
import { CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { apiDownload, apiFetch } from '../api';
import { useApp } from '../context/AppContext';
import { Badge, Button, Card, EmptyState, FieldLabel, Input, Modal, Select } from '../components/ui';

interface WeightRow {
  subject_id: number;
  animal_id: string;
  blinded_code?: string | null;
  cage_number?: string | null;
  sex: string;
  group_id?: number | null;
  group_name: string;
  group_code: string;
  group_color: string;
  baseline_weight_g: number;
  latest_weight_g: number;
  delta_g: number;
  pct_change: number;
  is_dropped_out: boolean;
  is_deceased: boolean;
  records: { id: number; weight_g: number; recorded_at: string; date: string; notes?: string | null }[];
}

function getIsoWeekLabel(dateStr: string): string {
  const d = new Date(`${dateStr}T12:00:00Z`);
  if (Number.isNaN(d.getTime())) return dateStr;
  const target = new Date(Date.UTC(d.getUTCFullYear(), d.getUTCMonth(), d.getUTCDate()));
  const dayNr = (target.getUTCDay() + 6) % 7;
  target.setUTCDate(target.getUTCDate() - dayNr + 3);
  const firstThursday = new Date(Date.UTC(target.getUTCFullYear(), 0, 4));
  const weekNum = 1 + Math.round(((target.getTime() - firstThursday.getTime()) / 86400000 - 3 + ((firstThursday.getUTCDay() + 6) % 7)) / 7);
  return `${target.getUTCFullYear()}-W${String(weekNum).padStart(2, '0')}`;
}

export const BodyWeightsPage: React.FC = () => {
  const { activeProject, user, toast, dataVersion } = useApp();
  const [rows, setRows] = useState<WeightRow[]>([]);
  const [viewMode, setViewMode] = useState<'daily' | 'weekly'>('daily');
  const [groupFilter, setGroupFilter] = useState<string>('ALL');
  const [recordedDate, setRecordedDate] = useState<string>(() => new Date().toISOString().slice(0, 10));
  const [sessionLabel, setSessionLabel] = useState<string>('');
  const [draftWeights, setDraftWeights] = useState<Record<number, string>>({});
  const [saving, setSaving] = useState(false);

  // Edit entire date column modal
  const [dateModal, setDateModal] = useState<{ oldDate: string; newDate: string } | null>(null);
  const [renamingDate, setRenamingDate] = useState(false);

  // Edit single weight entry modal (date + weight)
  const [entryModal, setEntryModal] = useState<{
    id: number;
    animalId: string;
    date: string;
    weight_g: string;
    notes: string;
  } | null>(null);
  const [savingEntry, setSavingEntry] = useState(false);

  const canEdit = user?.role === 'PI' || user?.role === 'Researcher';

  const load = async () => {
    if (!activeProject) return;
    try {
      const data = await apiFetch<WeightRow[]>(`/subjects/project/${activeProject.id}/weights`);
      setRows(data);
    } catch (err: any) {
      toast(err.message, 'error');
    }
  };

  useEffect(() => {
    setDraftWeights({});
    setGroupFilter('ALL');
    load();
  }, [activeProject?.id, dataVersion]);

  const groupOptions = useMemo(() => {
    const map = new Map<string, { code: string; name: string; color: string }>();
    for (const r of rows) {
      if (!map.has(r.group_code)) {
        map.set(r.group_code, { code: r.group_code, name: r.group_name, color: r.group_color || '#0f766e' });
      }
    }
    return Array.from(map.values());
  }, [rows]);

  const filtered = useMemo(
    () => rows.filter((r) => groupFilter === 'ALL' || r.group_code === groupFilter),
    [rows, groupFilter]
  );

  // Build unique sorted column buckets (daily dates or ISO weeks)
  const buckets = useMemo(() => {
    const s = new Set<string>();
    for (const r of rows) {
      for (const rec of r.records) {
        s.add(viewMode === 'daily' ? rec.date : getIsoWeekLabel(rec.date));
      }
    }
    return Array.from(s).sort();
  }, [rows, viewMode]);

  // Map (subject_id -> bucket -> latest record in that bucket)
  const matrixRecords = useMemo(() => {
    const out: Record<number, Record<string, { id: number; weight_g: number; date: string; notes?: string | null }>> = {};
    for (const r of rows) {
      const m: Record<string, { id: number; weight_g: number; date: string; notes?: string | null }> = {};
      for (const rec of r.records) {
        const key = viewMode === 'daily' ? rec.date : getIsoWeekLabel(rec.date);
        m[key] = rec;
      }
      out[r.subject_id] = m;
    }
    return out;
  }, [rows, viewMode]);

  // Map (subject_id -> bucket -> latest weight in that bucket)
  const matrix = useMemo(() => {
    const out: Record<number, Record<string, number>> = {};
    for (const [sid, m] of Object.entries(matrixRecords)) {
      const nums: Record<string, number> = {};
      for (const [k, rec] of Object.entries(m)) {
        nums[k] = rec.weight_g;
      }
      out[Number(sid)] = nums;
    }
    return out;
  }, [matrixRecords]);

  const handleRenameDate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeProject || !dateModal) return;
    if (!dateModal.newDate || dateModal.newDate === dateModal.oldDate) {
      setDateModal(null);
      return;
    }
    setRenamingDate(true);
    try {
      const res = await apiFetch<{ updated: number }>(`/subjects/project/${activeProject.id}/weights/rename-date`, {
        method: 'PUT',
        body: JSON.stringify({ old_date: dateModal.oldDate, new_date: dateModal.newDate }),
      });
      toast(`Moved ${res.updated} weight entry(ies) from ${dateModal.oldDate} to ${dateModal.newDate}`, 'success');
      setDateModal(null);
      await load();
    } catch (err: any) {
      toast(err.message, 'error');
    } finally {
      setRenamingDate(false);
    }
  };

  const handleSaveEntry = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!entryModal) return;
    if (!entryModal.weight_g || Number(entryModal.weight_g) <= 0) {
      toast('Enter a valid weight (> 0 g).', 'error');
      return;
    }
    setSavingEntry(true);
    try {
      await apiFetch(`/subjects/weights/${entryModal.id}`, {
        method: 'PUT',
        body: JSON.stringify({
          recorded_date: entryModal.date,
          weight_g: Number(entryModal.weight_g),
          notes: entryModal.notes,
        }),
      });
      toast(`Updated ${entryModal.animalId} weight entry (${entryModal.date})`, 'success');
      setEntryModal(null);
      await load();
    } catch (err: any) {
      toast(err.message, 'error');
    } finally {
      setSavingEntry(false);
    }
  };

  const handleDeleteDate = async () => {
    if (!activeProject || !dateModal) return;
    if (!window.confirm(`Delete ALL body weight readings recorded on ${dateModal.oldDate}? (You can Undo within 1 minute.)`)) {
      return;
    }
    setRenamingDate(true);
    try {
      const res = await apiFetch<{ deleted: number }>(`/subjects/project/${activeProject.id}/weights/date/${dateModal.oldDate}`, {
        method: 'DELETE',
      });
      toast(`Deleted ${res.deleted} weight entry(ies) from ${dateModal.oldDate}`, 'success');
      setDateModal(null);
      await load();
    } catch (err: any) {
      toast(err.message, 'error');
    } finally {
      setRenamingDate(false);
    }
  };

  const handleDeleteEntry = async () => {
    if (!entryModal) return;
    if (!window.confirm(`Delete weight entry (${entryModal.weight_g} g on ${entryModal.date}) for ${entryModal.animalId}?`)) {
      return;
    }
    setSavingEntry(true);
    try {
      await apiFetch(`/subjects/weights/${entryModal.id}`, { method: 'DELETE' });
      toast(`Deleted weight entry for ${entryModal.animalId} (${entryModal.date})`, 'success');
      setEntryModal(null);
      await load();
    } catch (err: any) {
      toast(err.message, 'error');
    } finally {
      setSavingEntry(false);
    }
  };

  // Group mean trend chart data
  const chartData = useMemo(() => {
    return buckets.map((bucket) => {
      const point: Record<string, any> = { period: bucket };
      for (const g of groupOptions) {
        const vals: number[] = [];
        for (const r of rows) {
          if (r.group_code !== g.code) continue;
          const v = matrix[r.subject_id]?.[bucket];
          if (v !== undefined) vals.push(v);
        }
        if (vals.length > 0) {
          point[g.code] = Number((vals.reduce((a, b) => a + b, 0) / vals.length).toFixed(2));
        }
      }
      return point;
    });
  }, [buckets, groupOptions, rows, matrix]);

  const handleSaveBatch = async () => {
    if (!activeProject) return;
    const entries = Object.entries(draftWeights)
      .filter(([, val]) => val.trim() !== '')
      .map(([sid, val]) => ({ subject_id: Number(sid), weight_g: Number(val) }));
    if (entries.length === 0) {
      toast('Enter at least one animal body weight before saving.', 'info');
      return;
    }
    setSaving(true);
    try {
      const res = await apiFetch<{ saved: number; recorded_date: string }>(
        `/subjects/project/${activeProject.id}/weights/batch`,
        {
          method: 'POST',
          body: JSON.stringify({
            recorded_date: recordedDate,
            notes: sessionLabel.trim() || (viewMode === 'weekly' ? `Weekly weigh-in (${getIsoWeekLabel(recordedDate)})` : `Daily weigh-in (${recordedDate})`),
            entries,
          }),
        }
      );
      setDraftWeights({});
      setSessionLabel('');
      toast(`Saved ${res.saved} body weight(s) for ${res.recorded_date} — dosing auto-updated`, 'success');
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
        icon={<Scale className="w-5 h-5" />}
        title="Select a research project"
        description="Choose a project in Research Projects to log and review daily or weekly body weights."
      />
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-navy-900 dark:text-white">Daily / Weekly Body Weight Tracker</h1>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            Batch-record daily or weekly animal weights, track % change from baseline, and auto-sync to the Dose Calculator.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <div className="inline-flex rounded-lg border border-slate-200 dark:border-navy-700 p-0.5 bg-white dark:bg-navy-900 text-xs font-medium">
            <button
              type="button"
              onClick={() => setViewMode('daily')}
              className={`px-3 py-1 rounded-md transition-colors ${viewMode === 'daily' ? 'bg-teal-700 text-white shadow-sm' : 'text-slate-600 dark:text-slate-300'}`}
            >
              Daily
            </button>
            <button
              type="button"
              onClick={() => setViewMode('weekly')}
              className={`px-3 py-1 rounded-md transition-colors ${viewMode === 'weekly' ? 'bg-teal-700 text-white shadow-sm' : 'text-slate-600 dark:text-slate-300'}`}
            >
              Weekly
            </button>
          </div>
          <Button
            variant="outline"
            size="sm"
            onClick={() => apiDownload(`/reports/project/${activeProject.id}/weights/xlsx`, `body_weights_${activeProject.id}.xlsx`).catch((e) => toast(e.message, 'error'))}
          >
            <Download className="w-3.5 h-3.5" /> Export Excel
          </Button>
          <Button
            variant="outline"
            size="sm"
            onClick={() => apiDownload(`/reports/project/${activeProject.id}/subjects/csv`, `body_weights_${activeProject.id}.csv`)}
          >
            <Download className="w-3.5 h-3.5" /> Export CSV
          </Button>
        </div>
      </div>

      {/* Group Mean Body Weight Trend Chart */}
      {chartData.length > 0 && (
        <Card
          title={`Mean Body Weight Trend (${viewMode === 'daily' ? 'Daily' : 'Weekly'})`}
          subtitle={user?.role === 'Observer' ? 'Displayed with blinded group codes' : 'Group averages (g) over recorded weigh-ins'}
        >
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={chartData} margin={{ top: 10, right: 20, left: -10, bottom: 5 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#cbd5e1" opacity={0.4} />
                <XAxis dataKey="period" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} domain={['auto', 'auto']} />
                <Tooltip />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                {groupOptions.map((g) => (
                  <Line
                    key={g.code}
                    type="monotone"
                    dataKey={g.code}
                    name={g.name}
                    stroke={g.color || '#0f766e'}
                    strokeWidth={2.2}
                    dot={{ r: 3 }}
                    connectNulls
                  />
                ))}
              </LineChart>
            </ResponsiveContainer>
          </div>
        </Card>
      )}

      {/* Batch Recording Controls */}
      {canEdit && rows.length > 0 && (
        <Card
          title={`Record New ${viewMode === 'daily' ? 'Daily' : 'Weekly'} Weights`}
          subtitle="Enter weights in the table below and click Save All Weights to update every animal & recalculate doses automatically."
          actions={
            <Button size="sm" onClick={handleSaveBatch} disabled={saving}>
              <Save className="w-3.5 h-3.5" /> {saving ? 'Saving…' : 'Save All Weights'}
            </Button>
          }
        >
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <div>
              <FieldLabel>Recording Date</FieldLabel>
              <Input type="date" value={recordedDate} onChange={(e) => setRecordedDate(e.target.value)} />
            </div>
            <div>
              <FieldLabel>Filter by Group</FieldLabel>
              <Select value={groupFilter} onChange={(e) => setGroupFilter(e.target.value)}>
                <option value="ALL">All Groups ({rows.length} animals)</option>
                {groupOptions.map((g) => (
                  <option key={g.code} value={g.code}>
                    {g.name} ({g.code})
                  </option>
                ))}
              </Select>
            </div>
            <div>
              <FieldLabel>Session Label / Notes (optional)</FieldLabel>
              <Input
                value={sessionLabel}
                onChange={(e) => setSessionLabel(e.target.value)}
                placeholder={viewMode === 'weekly' ? 'e.g., Week 2 Morning Weight' : 'e.g., Day 14 Pre-dose'}
              />
            </div>
          </div>
        </Card>
      )}

      {/* Full Daily / Weekly Body Weight Log Table */}
      <Card
        title={`Body Weight Log — ${filtered.length} Animal(s) (${viewMode === 'daily' ? 'Daily Dates' : 'Weekly Periods'})`}
        subtitle="Flags ≥10% body weight loss (amber) and ≥20% loss (red — review humane endpoint criteria)"
      >
        {filtered.length === 0 ? (
          <EmptyState
            icon={<Scale className="w-5 h-5" />}
            title="No animals registered yet"
            description="Add animals in Groups & Animals or via Create Group Dose Plan to start tracking daily and weekly body weights."
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead>
                <tr className="text-left border-b border-slate-200 dark:border-navy-700 text-slate-500 dark:text-slate-400">
                  <th className="py-2 pr-3 sticky left-0 bg-white dark:bg-navy-900">Animal ID</th>
                  <th className="py-2 pr-3">Group</th>
                  <th className="py-2 pr-3">Baseline (g)</th>
                  <th className="py-2 pr-3">Latest (g)</th>
                  <th className="py-2 pr-3">Δ / % Change</th>
                  {buckets.map((b) => (
                    <th key={b} className="py-2 pr-3 whitespace-nowrap font-mono text-[11px]">
                      <div className="inline-flex items-center gap-1">
                        <span>{b}</span>
                        {canEdit && viewMode === 'daily' && (
                          <button
                            type="button"
                            onClick={() => setDateModal({ oldDate: b, newDate: b })}
                            title={`Edit date column ${b}`}
                            className="p-0.5 rounded text-slate-400 hover:text-teal-600 dark:hover:text-teal-300 hover:bg-slate-100 dark:hover:bg-navy-800"
                          >
                            <Pencil className="w-3 h-3" />
                          </button>
                        )}
                      </div>
                    </th>
                  ))}
                  {canEdit && <th className="py-2 pl-2 whitespace-nowrap text-teal-700 dark:text-teal-300">New Wt (g)</th>}
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-navy-800 tabular-nums">
                {filtered.map((r) => {
                  const severeLoss = r.pct_change <= -20;
                  const modLoss = r.pct_change <= -10 && r.pct_change > -20;
                  return (
                    <tr key={r.subject_id} className={r.is_deceased ? 'opacity-60' : ''}>
                      <td className="py-2 pr-3 font-semibold text-navy-900 dark:text-white sticky left-0 bg-white dark:bg-navy-900 whitespace-nowrap">
                        {r.animal_id}
                        {r.blinded_code && (
                          <div className="font-mono text-[10px] font-normal text-slate-400">{r.blinded_code}</div>
                        )}
                      </td>
                      <td className="py-2 pr-3 whitespace-nowrap">
                        <Badge tone="navy">{r.group_code}</Badge>
                      </td>
                      <td className="py-2 pr-3">{r.baseline_weight_g.toFixed(1)}</td>
                      <td className="py-2 pr-3 font-semibold">{r.latest_weight_g.toFixed(1)}</td>
                      <td className="py-2 pr-3 whitespace-nowrap">
                        <span
                          className={`inline-flex items-center gap-1 font-medium ${
                            severeLoss
                              ? 'text-red-700 dark:text-red-300'
                              : modLoss
                              ? 'text-amber-700 dark:text-amber-300'
                              : r.delta_g >= 0
                              ? 'text-emerald-700 dark:text-emerald-400'
                              : 'text-slate-600 dark:text-slate-300'
                          }`}
                        >
                          {(severeLoss || modLoss) && <AlertTriangle className="w-3 h-3" />}
                          {r.delta_g >= 0 ? '+' : ''}
                          {r.delta_g.toFixed(1)} g ({r.pct_change >= 0 ? '+' : ''}
                          {r.pct_change.toFixed(1)}%)
                        </span>
                      </td>
                      {buckets.map((b) => {
                        const rec = matrixRecords[r.subject_id]?.[b];
                        return (
                          <td key={b} className="py-2 pr-3 text-slate-600 dark:text-slate-300 whitespace-nowrap">
                            {rec ? (
                              canEdit ? (
                                <button
                                  type="button"
                                  onClick={() =>
                                    setEntryModal({
                                      id: rec.id,
                                      animalId: r.animal_id,
                                      date: rec.date,
                                      weight_g: String(rec.weight_g),
                                      notes: rec.notes || '',
                                    })
                                  }
                                  title="Click to edit date or weight"
                                  className="hover:text-teal-600 dark:hover:text-teal-300 hover:underline decoration-dotted underline-offset-2"
                                >
                                  {rec.weight_g.toFixed(1)}
                                </button>
                              ) : (
                                rec.weight_g.toFixed(1)
                              )
                            ) : (
                              '—'
                            )}
                          </td>
                        );
                      })}
                      {canEdit && (
                        <td className="py-1.5 pl-2 min-w-[96px]">
                          <Input
                            type="number"
                            step="any"
                            min="0"
                            disabled={r.is_deceased || r.is_dropped_out}
                            placeholder={String(r.latest_weight_g)}
                            value={draftWeights[r.subject_id] ?? ''}
                            onChange={(e) => setDraftWeights((prev) => ({ ...prev, [r.subject_id]: e.target.value }))}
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

      {/* Edit Date Column Modal */}
      <Modal
        open={Boolean(dateModal)}
        onClose={() => setDateModal(null)}
        title="Edit Body Weight Date"
      >
        {dateModal && (
          <form onSubmit={handleRenameDate} className="space-y-4">
            <p className="text-xs text-slate-500 dark:text-slate-400">
              Move all readings from this date column to a new date (if the target date already exists, columns merge automatically).
            </p>
            <div className="p-3 rounded-lg bg-slate-50 dark:bg-navy-950 border border-slate-200 dark:border-navy-700 text-xs flex items-center gap-2">
              <Calendar className="w-4 h-4 text-teal-600 shrink-0" />
              <span>
                Current date column: <strong className="font-mono">{dateModal.oldDate}</strong>
              </span>
            </div>
            <div>
              <FieldLabel>New Date *</FieldLabel>
              <Input
                type="date"
                required
                value={dateModal.newDate}
                onChange={(e) => setDateModal({ ...dateModal, newDate: e.target.value })}
              />
            </div>
            <div className="flex items-center justify-between gap-2 pt-2">
              <Button
                variant="outline"
                type="button"
                disabled={renamingDate}
                onClick={handleDeleteDate}
                className="text-red-600 border-red-300 hover:bg-red-50 dark:text-red-400 dark:border-red-800 dark:hover:bg-red-900/30"
              >
                <Trash2 className="w-3.5 h-3.5" /> Delete Date
              </Button>
              <div className="flex gap-2">
                <Button variant="outline" type="button" onClick={() => setDateModal(null)}>
                  Cancel
                </Button>
                <Button type="submit" disabled={renamingDate}>
                  {renamingDate ? 'Updating…' : 'Update Date'}
                </Button>
              </div>
            </div>
          </form>
        )}
      </Modal>

      {/* Edit Single Weight Entry Modal */}
      <Modal
        open={Boolean(entryModal)}
        onClose={() => setEntryModal(null)}
        title={entryModal ? `Edit Weight — ${entryModal.animalId}` : 'Edit Weight'}
      >
        {entryModal && (
          <form onSubmit={handleSaveEntry} className="space-y-4">
            <p className="text-xs text-slate-500 dark:text-slate-400">
              Correct this animal's recorded date or body weight. Dose plans recalculate automatically.
            </p>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <FieldLabel>Date *</FieldLabel>
                <Input
                  type="date"
                  required
                  value={entryModal.date}
                  onChange={(e) => setEntryModal({ ...entryModal, date: e.target.value })}
                />
              </div>
              <div>
                <FieldLabel>Body Weight (g) *</FieldLabel>
                <Input
                  type="number"
                  step="any"
                  min="0.01"
                  required
                  value={entryModal.weight_g}
                  onChange={(e) => setEntryModal({ ...entryModal, weight_g: e.target.value })}
                />
              </div>
            </div>
            <div>
              <FieldLabel>Notes (optional)</FieldLabel>
              <Input
                value={entryModal.notes}
                onChange={(e) => setEntryModal({ ...entryModal, notes: e.target.value })}
                placeholder="e.g., Corrected baseline entry date"
              />
            </div>
            <div className="flex items-center justify-between gap-2 pt-2">
              <Button
                variant="outline"
                type="button"
                disabled={savingEntry}
                onClick={handleDeleteEntry}
                className="text-red-600 border-red-300 hover:bg-red-50 dark:text-red-400 dark:border-red-800 dark:hover:bg-red-900/30"
              >
                <Trash2 className="w-3.5 h-3.5" /> Delete Entry
              </Button>
              <div className="flex gap-2">
                <Button variant="outline" type="button" onClick={() => setEntryModal(null)}>
                  Cancel
                </Button>
                <Button type="submit" disabled={savingEntry}>
                  {savingEntry ? 'Saving…' : 'Save Changes'}
                </Button>
              </div>
            </div>
          </form>
        )}
      </Modal>
    </div>
  );
};
