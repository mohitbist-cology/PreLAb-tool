import React, { useEffect, useRef, useState } from 'react';
import { Download, Plus, Scale, Trash2, Upload, UserPlus } from 'lucide-react';
import { apiDownload, apiFetch } from '../api';
import { useApp } from '../context/AppContext';
import { Subject } from '../types';
import { Badge, Button, Card, EmptyState, FieldLabel, Input, Modal, Select, Textarea } from '../components/ui';

export const SubjectsPage: React.FC = () => {
  const { activeProject, user, toast } = useApp();
  const [subjects, setSubjects] = useState<Subject[]>([]);
  const [search, setSearch] = useState('');
  const [addOpen, setAddOpen] = useState(false);
  const [weightModal, setWeightModal] = useState<Subject | null>(null);
  const [obsModal, setObsModal] = useState<Subject | null>(null);
  const [historyModal, setHistoryModal] = useState<{ subject: Subject; data: any } | null>(null);
  const fileRef = useRef<HTMLInputElement>(null);

  const [newSubj, setNewSubj] = useState({
    animal_id: '',
    species: activeProject?.species_default || 'Rat',
    strain: activeProject?.strain_default || 'Wistar',
    sex: 'Male',
    age_value: '8',
    age_unit: 'weeks',
    baseline_weight_g: '',
    cage_number: '',
    acclimatization_date: '',
    health_status: 'Healthy',
    remarks: '',
  });
  const [weightInput, setWeightInput] = useState({ weight_g: '', notes: '' });
  const [obsInput, setObsInput] = useState({
    observation_type: 'daily',
    severity: 'Low',
    description: '',
    action_taken: '',
  });

  const canEdit = user?.role === 'PI' || user?.role === 'Researcher';

  const load = async () => {
    if (!activeProject) return;
    try {
      const rows = await apiFetch<Subject[]>(`/subjects/project/${activeProject.id}`);
      setSubjects(rows);
    } catch (err: any) {
      toast(err.message, 'error');
    }
  };

  useEffect(() => {
    load();
  }, [activeProject?.id]);

  const handleAdd = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeProject) return;
    try {
      await apiFetch(`/subjects/project/${activeProject.id}`, {
        method: 'POST',
        body: JSON.stringify({
          ...newSubj,
          age_value: newSubj.age_value ? Number(newSubj.age_value) : null,
          baseline_weight_g: Number(newSubj.baseline_weight_g),
          acclimatization_date: newSubj.acclimatization_date || null,
        }),
      });
      setAddOpen(false);
      setNewSubj({ ...newSubj, animal_id: '', baseline_weight_g: '', cage_number: '', remarks: '' });
      toast('Animal registered', 'success');
      load();
    } catch (err: any) {
      toast(err.message, 'error');
    }
  };

  const handleImport = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file || !activeProject) return;
    const fd = new FormData();
    fd.append('file', file);
    try {
      const res = await apiFetch<{ imported: number; errors: string[] }>(`/subjects/project/${activeProject.id}/import`, {
        method: 'POST',
        body: fd,
      });
      toast(`Imported ${res.imported} animal(s)` + (res.errors.length ? ` (${res.errors.length} warning/skipped)` : ''), res.errors.length ? 'info' : 'success');
      if (res.errors.length) {
        console.warn('Import warnings:', res.errors);
      }
      load();
    } catch (err: any) {
      toast(err.message, 'error');
    } finally {
      if (fileRef.current) fileRef.current.value = '';
    }
  };

  const handleRecordWeight = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!weightModal) return;
    try {
      await apiFetch(`/subjects/${weightModal.id}/weights`, {
        method: 'POST',
        body: JSON.stringify({ weight_g: Number(weightInput.weight_g), notes: weightInput.notes || null }),
      });
      setWeightModal(null);
      setWeightInput({ weight_g: '', notes: '' });
      toast('Body weight updated — dose calculations automatically recalculated', 'success');
      load();
    } catch (err: any) {
      toast(err.message, 'error');
    }
  };

  const handleAddObs = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!obsModal) return;
    try {
      await apiFetch(`/subjects/${obsModal.id}/observations`, {
        method: 'POST',
        body: JSON.stringify(obsInput),
      });
      setObsModal(null);
      setObsInput({ observation_type: 'daily', severity: 'Low', description: '', action_taken: '' });
      toast('Observation recorded in audit trail', 'success');
      load();
    } catch (err: any) {
      toast(err.message, 'error');
    }
  };

  const openHistory = async (s: Subject) => {
    try {
      const data = await apiFetch(`/subjects/${s.id}/history`);
      setHistoryModal({ subject: s, data });
    } catch (err: any) {
      toast(err.message, 'error');
    }
  };

  const filtered = subjects.filter((s) => {
    const q = search.trim().toLowerCase();
    if (!q) return true;
    return (
      s.animal_id.toLowerCase().includes(q) ||
      (s.blinded_code || '').toLowerCase().includes(q) ||
      (s.cage_number || '').toLowerCase().includes(q) ||
      (s.group_name || '').toLowerCase().includes(q)
    );
  });

  if (!activeProject) {
    return (
      <EmptyState
        icon={<UserPlus className="w-5 h-5" />}
        title="Select a research project"
        description="Choose or create a project in Research Projects before registering experimental animals."
      />
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-navy-900 dark:text-white">Subject Manager</h1>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            Manage animal profiles, bulk CSV/Excel import, body weights, adverse observations, dropouts & humane endpoints.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Button variant="outline" size="sm" onClick={() => apiDownload('/subjects/template/xlsx', 'prelab_animals_template.xlsx')}>
            <Download className="w-3.5 h-3.5" /> Excel Template
          </Button>
          <Button variant="outline" size="sm" onClick={() => apiDownload('/subjects/template/csv', 'prelab_animals_template.csv')}>
            <Download className="w-3.5 h-3.5" /> CSV Template
          </Button>
          {canEdit && (
            <>
              <input ref={fileRef} type="file" accept=".csv,.xlsx" onChange={handleImport} className="hidden" />
              <Button variant="secondary" size="sm" onClick={() => fileRef.current?.click()}>
                <Upload className="w-3.5 h-3.5" /> Bulk Import
              </Button>
              <Button size="sm" onClick={() => setAddOpen(true)}>
                <Plus className="w-3.5 h-3.5" /> Add Animal
              </Button>
            </>
          )}
        </div>
      </div>

      <Card
        title={`Registered Animals (${filtered.length})`}
        subtitle={user?.role === 'Observer' ? 'Treatment group names are masked (blinded view).' : 'Body weight updates automatically sync with the Dose Calculation Engine.'}
        actions={
          <Input
            className="w-52 py-1.5 text-xs"
            placeholder="Search ID, code, cage…"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        }
      >
        {filtered.length === 0 ? (
          <EmptyState
            icon={<UserPlus className="w-5 h-5" />}
            title="No animals registered"
            description="Add animals manually or upload a CSV / Excel file using the downloadable sample template."
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead>
                <tr className="text-left border-b border-slate-200 dark:border-navy-700 text-slate-500 dark:text-slate-400">
                  <th className="py-2 pr-3">Animal ID</th>
                  <th className="py-2 pr-3">Blinded Code</th>
                  <th className="py-2 pr-3">Species / Strain</th>
                  <th className="py-2 pr-3">Sex</th>
                  <th className="py-2 pr-3">Cage</th>
                  <th className="py-2 pr-3">Baseline (g)</th>
                  <th className="py-2 pr-3">Latest (g)</th>
                  <th className="py-2 pr-3">Group</th>
                  <th className="py-2 pr-3">Status</th>
                  <th className="py-2 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-navy-800">
                {filtered.map((s) => (
                  <tr key={s.id} className={s.is_deceased ? 'opacity-60 bg-red-50/40 dark:bg-red-950/20' : ''}>
                    <td className="py-2.5 pr-3 font-semibold text-navy-900 dark:text-white">{s.animal_id}</td>
                    <td className="py-2.5 pr-3 font-mono text-[11px] text-teal-700 dark:text-teal-300">{s.blinded_code || '—'}</td>
                    <td className="py-2.5 pr-3">{s.species} / {s.strain}</td>
                    <td className="py-2.5 pr-3">{s.sex}</td>
                    <td className="py-2.5 pr-3">{s.cage_number || '—'}</td>
                    <td className="py-2.5 pr-3 tabular-nums">{s.baseline_weight_g.toFixed(1)}</td>
                    <td className="py-2.5 pr-3 tabular-nums font-semibold">{s.latest_weight_g.toFixed(1)}</td>
                    <td className="py-2.5 pr-3">
                      {s.group_name ? <Badge tone="navy">{s.group_name}</Badge> : <span className="text-slate-400">Unassigned</span>}
                    </td>
                    <td className="py-2.5 pr-3">
                      <Badge tone={s.is_deceased ? 'red' : s.is_dropped_out ? 'amber' : s.health_status.includes('Endpoint') ? 'red' : 'green'}>
                        {s.treatment_status}
                      </Badge>
                    </td>
                    <td className="py-2.5 text-right space-x-1 whitespace-nowrap">
                      {canEdit && (
                        <Button variant="outline" size="sm" onClick={() => { setWeightModal(s); setWeightInput({ weight_g: String(s.latest_weight_g), notes: '' }); }}>
                          <Scale className="w-3 h-3" /> Wt
                        </Button>
                      )}
                      <Button variant="outline" size="sm" onClick={() => setObsModal(s)}>Obs</Button>
                      <Button variant="ghost" size="sm" onClick={() => openHistory(s)}>History</Button>
                      {canEdit && (
                        <button
                          onClick={async () => {
                            if (!window.confirm(`Delete ${s.animal_id}?`)) return;
                            await apiFetch(`/subjects/${s.id}`, { method: 'DELETE' });
                            load();
                          }}
                          className="p-1 text-slate-400 hover:text-red-600 align-middle"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      {/* Add Animal Modal */}
      <Modal open={addOpen} onClose={() => setAddOpen(false)} title="Register Experimental Animal" size="lg">
        <form onSubmit={handleAdd} className="space-y-3">
          <div className="grid grid-cols-2 sm:grid-cols-3 gap-3">
            <div><FieldLabel required>Animal ID</FieldLabel><Input value={newSubj.animal_id} onChange={(e) => setNewSubj({ ...newSubj, animal_id: e.target.value })} placeholder="RAT-025" required /></div>
            <div><FieldLabel required>Species</FieldLabel><Input value={newSubj.species} onChange={(e) => setNewSubj({ ...newSubj, species: e.target.value })} required /></div>
            <div><FieldLabel required>Strain</FieldLabel><Input value={newSubj.strain} onChange={(e) => setNewSubj({ ...newSubj, strain: e.target.value })} required /></div>
            <div>
              <FieldLabel required>Sex</FieldLabel>
              <Select value={newSubj.sex} onChange={(e) => setNewSubj({ ...newSubj, sex: e.target.value })}>
                <option value="Male">Male</option>
                <option value="Female">Female</option>
              </Select>
            </div>
            <div><FieldLabel required>Baseline Weight (g)</FieldLabel><Input type="number" step="0.1" min="0.1" value={newSubj.baseline_weight_g} onChange={(e) => setNewSubj({ ...newSubj, baseline_weight_g: e.target.value })} required /></div>
            <div><FieldLabel>Cage Number</FieldLabel><Input value={newSubj.cage_number} onChange={(e) => setNewSubj({ ...newSubj, cage_number: e.target.value })} placeholder="C-09" /></div>
            <div><FieldLabel>Age</FieldLabel><Input type="number" step="0.5" value={newSubj.age_value} onChange={(e) => setNewSubj({ ...newSubj, age_value: e.target.value })} /></div>
            <div>
              <FieldLabel>Age Unit</FieldLabel>
              <Select value={newSubj.age_unit} onChange={(e) => setNewSubj({ ...newSubj, age_unit: e.target.value })}>
                <option value="weeks">weeks</option>
                <option value="days">days</option>
                <option value="months">months</option>
              </Select>
            </div>
            <div><FieldLabel>Acclimatization Date</FieldLabel><Input type="date" value={newSubj.acclimatization_date} onChange={(e) => setNewSubj({ ...newSubj, acclimatization_date: e.target.value })} /></div>
          </div>
          <div><FieldLabel>Remarks</FieldLabel><Input value={newSubj.remarks} onChange={(e) => setNewSubj({ ...newSubj, remarks: e.target.value })} /></div>
          <div className="flex justify-end gap-2 pt-2">
            <Button variant="outline" type="button" onClick={() => setAddOpen(false)}>Cancel</Button>
            <Button type="submit">Register Animal</Button>
          </div>
        </form>
      </Modal>

      {/* Weight Modal */}
      <Modal open={Boolean(weightModal)} onClose={() => setWeightModal(null)} title={`Record Body Weight — ${weightModal?.animal_id}`}>
        <form onSubmit={handleRecordWeight} className="space-y-3">
          <div><FieldLabel required>Body Weight (g)</FieldLabel><Input type="number" step="0.1" min="0.1" value={weightInput.weight_g} onChange={(e) => setWeightInput({ ...weightInput, weight_g: e.target.value })} required /></div>
          <div><FieldLabel>Notes</FieldLabel><Input value={weightInput.notes} onChange={(e) => setWeightInput({ ...weightInput, notes: e.target.value })} placeholder="Day 14 morning weight" /></div>
          <div className="flex justify-end gap-2 pt-2">
            <Button variant="outline" type="button" onClick={() => setWeightModal(null)}>Cancel</Button>
            <Button type="submit">Save Weight</Button>
          </div>
        </form>
      </Modal>

      {/* Observation Modal */}
      <Modal open={Boolean(obsModal)} onClose={() => setObsModal(null)} title={`Log Observation — ${obsModal?.animal_id}`}>
        <form onSubmit={handleAddObs} className="space-y-3">
          <div className="grid grid-cols-2 gap-3">
            <div>
              <FieldLabel>Type</FieldLabel>
              <Select value={obsInput.observation_type} onChange={(e) => setObsInput({ ...obsInput, observation_type: e.target.value })}>
                <option value="daily">Daily Health Check</option>
                <option value="adverse">Adverse Observation</option>
                <option value="humane_endpoint">Humane Endpoint Documentation</option>
                <option value="dropout">Animal Dropout / Exclusion</option>
                <option value="mortality">Mortality Record</option>
              </Select>
            </div>
            <div>
              <FieldLabel>Severity</FieldLabel>
              <Select value={obsInput.severity} onChange={(e) => setObsInput({ ...obsInput, severity: e.target.value })}>
                <option value="Low">Low</option>
                <option value="Moderate">Moderate</option>
                <option value="High">High</option>
                <option value="Critical">Critical</option>
              </Select>
            </div>
          </div>
          <div><FieldLabel required>Description</FieldLabel><Textarea rows={3} value={obsInput.description} onChange={(e) => setObsInput({ ...obsInput, description: e.target.value })} required /></div>
          <div><FieldLabel>Action Taken</FieldLabel><Input value={obsInput.action_taken} onChange={(e) => setObsInput({ ...obsInput, action_taken: e.target.value })} /></div>
          <div className="flex justify-end gap-2 pt-2">
            <Button variant="outline" type="button" onClick={() => setObsModal(null)}>Cancel</Button>
            <Button type="submit">Save Observation</Button>
          </div>
        </form>
      </Modal>

      {/* History Modal */}
      <Modal open={Boolean(historyModal)} onClose={() => setHistoryModal(null)} title={`Tracking History — ${historyModal?.subject.animal_id}`} size="lg">
        {historyModal && (
          <div className="space-y-4 text-xs">
            <div>
              <h4 className="font-semibold text-navy-900 dark:text-white mb-2">Body Weight Records</h4>
              <table className="w-full">
                <thead><tr className="border-b text-left text-slate-500"><th className="py-1">Date</th><th className="py-1">Weight (g)</th><th className="py-1">Notes</th></tr></thead>
                <tbody className="divide-y divide-slate-100 dark:divide-navy-800">
                  {historyModal.data.weights.map((w: any) => (
                    <tr key={w.id}><td className="py-1.5">{w.recorded_at.slice(0, 16).replace('T', ' ')}</td><td className="py-1.5 font-semibold tabular-nums">{w.weight_g.toFixed(1)} g</td><td className="py-1.5 text-slate-500">{w.notes || '—'}</td></tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div>
              <h4 className="font-semibold text-navy-900 dark:text-white mb-2">Clinical / Adverse / Endpoint Observations</h4>
              {historyModal.data.observations.length === 0 ? (
                <p className="text-slate-400">No observations recorded.</p>
              ) : (
                <div className="space-y-2">
                  {historyModal.data.observations.map((o: any) => (
                    <div key={o.id} className="p-2.5 rounded-lg border border-slate-200 dark:border-navy-700">
                      <div className="flex items-center gap-2"><Badge tone={o.observation_type === 'mortality' || o.observation_type === 'humane_endpoint' ? 'red' : 'amber'}>{o.observation_type}</Badge><span className="text-slate-400">{o.observed_at.slice(0, 16).replace('T', ' ')}</span></div>
                      <p className="mt-1">{o.description}</p>
                      {o.action_taken && <p className="text-slate-500 mt-0.5">Action: {o.action_taken}</p>}
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        )}
      </Modal>
    </div>
  );
};
