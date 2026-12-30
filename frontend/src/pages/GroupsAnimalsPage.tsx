import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  ChevronDown,
  ChevronRight,
  Download,
  Pencil,
  Plus,
  Scale,
  Trash2,
  Upload,
  Users,
} from 'lucide-react';
import { apiDownload, apiFetch } from '../api';
import { useApp } from '../context/AppContext';
import { Subject } from '../types';
import { Badge, Button, Card, EmptyState, FieldLabel, Input, Modal, Select, Textarea } from '../components/ui';

const GROUP_COLORS = ['#64748b', '#dc2626', '#0284c7', '#0f766e', '#7c3aed', '#d97706'];

export const GroupsAnimalsPage: React.FC = () => {
  const { activeProject, refreshProjects, user, toast } = useApp();
  const [subjects, setSubjects] = useState<Subject[]>([]);
  const [search, setSearch] = useState('');
  const [expanded, setExpanded] = useState<Record<string, boolean>>({});
  const fileRef = useRef<HTMLInputElement>(null);

  // Add / Edit Group Modal
  const [groupModalOpen, setGroupModalOpen] = useState(false);
  const [editingGroupId, setEditingGroupId] = useState<number | null>(null);
  const [groupDraft, setGroupDraft] = useState({ name: '', code: '', target_sample_size: 6, description: '', color: '#0f766e' });

  // Add Animal Modal (auto-selects group!)
  const [addOpen, setAddOpen] = useState(false);
  const [newSubj, setNewSubj] = useState({
    group_id: '',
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

  // Weight / Obs / History Modals
  const [weightModal, setWeightModal] = useState<Subject | null>(null);
  const [obsModal, setObsModal] = useState<Subject | null>(null);
  const [historyModal, setHistoryModal] = useState<{ subject: Subject; data: any } | null>(null);
  const [weightInput, setWeightInput] = useState({ weight_g: '', notes: '' });
  const [obsInput, setObsInput] = useState({ observation_type: 'daily', severity: 'Low', description: '', action_taken: '' });

  const canEdit = user?.role === 'PI' || user?.role === 'Researcher';
  const isObserver = user?.role === 'Observer';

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
    if (activeProject?.groups) {
      const next: Record<string, boolean> = {};
      activeProject.groups.forEach((g) => {
        next[String(g.id)] = true;
      });
      next['UNASSIGNED'] = true;
      setExpanded(next);
    }
  }, [activeProject?.id]);

  const filteredSubjects = useMemo(() => {
    const q = search.trim().toLowerCase();
    if (!q) return subjects;
    return subjects.filter(
      (s) =>
        s.animal_id.toLowerCase().includes(q) ||
        (s.blinded_code || '').toLowerCase().includes(q) ||
        (s.cage_number || '').toLowerCase().includes(q) ||
        (s.group_name || '').toLowerCase().includes(q)
    );
  }, [subjects, search]);

  const openAddAnimalForGroup = (groupId: number | null, groupCode?: string) => {
    const countInGrp = subjects.filter((s) => (groupId === null ? !s.group_id : s.group_id === groupId)).length;
    const prefix = groupCode ? `${groupCode.toUpperCase()}-` : 'RAT-';
    setNewSubj({
      group_id: groupId ? String(groupId) : '',
      animal_id: `${prefix}${String(countInGrp + 1).padStart(2, '0')}`,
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
    setAddOpen(true);
  };

  const openAddGroup = () => {
    setEditingGroupId(null);
    setGroupDraft({ name: '', code: '', target_sample_size: 6, description: '', color: '#0f766e' });
    setGroupModalOpen(true);
  };

  const openEditGroup = (g: any) => {
    setEditingGroupId(g.id);
    setGroupDraft({
      name: g.name || '',
      code: g.code || '',
      target_sample_size: g.target_sample_size || 6,
      description: g.description || '',
      color: g.color || '#0f766e',
    });
    setGroupModalOpen(true);
  };

  const handleSaveGroup = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeProject) return;
    try {
      if (editingGroupId !== null) {
        await apiFetch(`/projects/${activeProject.id}/groups/${editingGroupId}`, {
          method: 'PUT',
          body: JSON.stringify(groupDraft),
        });
        toast('Group details updated', 'success');
      } else {
        await apiFetch(`/projects/${activeProject.id}/groups`, {
          method: 'POST',
          body: JSON.stringify(groupDraft),
        });
        toast('Experimental group added', 'success');
      }
      setGroupModalOpen(false);
      setEditingGroupId(null);
      setGroupDraft({ name: '', code: '', target_sample_size: 6, description: '', color: '#0f766e' });
      await refreshProjects();
      await load();
    } catch (err: any) {
      toast(err.message, 'error');
    }
  };

  const handleDeleteGroup = async (groupId: number, groupName: string) => {
    if (!activeProject || !window.confirm(`Delete group "${groupName}"? Animals in it will become Unassigned.`)) return;
    try {
      await apiFetch(`/projects/${activeProject.id}/groups/${groupId}`, { method: 'DELETE' });
      await refreshProjects();
      await load();
      toast('Group removed', 'info');
    } catch (err: any) {
      toast(err.message, 'error');
    }
  };

  const handleAddAnimal = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeProject) return;
    try {
      await apiFetch(`/subjects/project/${activeProject.id}`, {
        method: 'POST',
        body: JSON.stringify({
          animal_id: newSubj.animal_id,
          species: newSubj.species,
          strain: newSubj.strain,
          sex: newSubj.sex,
          age_value: newSubj.age_value ? Number(newSubj.age_value) : null,
          age_unit: newSubj.age_unit,
          baseline_weight_g: Number(newSubj.baseline_weight_g),
          cage_number: newSubj.cage_number || null,
          group_id: newSubj.group_id ? Number(newSubj.group_id) : null,
          acclimatization_date: newSubj.acclimatization_date || null,
          health_status: newSubj.health_status,
          remarks: newSubj.remarks || null,
        }),
      });
      setAddOpen(false);
      toast(`Animal ${newSubj.animal_id} added & synced across Body Weights and Dosing`, 'success');
      await load();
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
      toast(
        `Imported ${res.imported} animal(s)` + (res.errors.length ? ` (${res.errors.length} warning/skipped)` : ''),
        res.errors.length ? 'info' : 'success'
      );
      await load();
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
      toast('Body weight updated — doses auto-recalculated', 'success');
      await load();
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
      await load();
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

  const renderAnimalTable = (list: Subject[], groupId: number | null, groupCode?: string) => {
    if (list.length === 0) {
      return (
        <div className="py-5 px-4 text-center text-xs text-slate-500 dark:text-slate-400">
          No animals in this group yet.{' '}
          {canEdit && (
            <button
              type="button"
              onClick={() => openAddAnimalForGroup(groupId, groupCode)}
              className="text-teal-700 dark:text-teal-400 font-semibold hover:underline"
            >
              + Add first animal
            </button>
          )}
        </div>
      );
    }
    return (
      <div className="overflow-x-auto">
        <table className="w-full text-xs">
          <thead>
            <tr className="text-left border-b border-slate-200 dark:border-navy-700 text-slate-500 dark:text-slate-400">
              <th className="py-2 pr-3">Animal ID</th>
              <th className="py-2 pr-3">Sex</th>
              <th className="py-2 pr-3">Cage</th>
              <th className="py-2 pr-3">Baseline (g)</th>
              <th className="py-2 pr-3">Latest (g)</th>
              <th className="py-2 pr-3">Blinded Code</th>
              <th className="py-2 pr-3">Status</th>
              <th className="py-2 text-right">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100 dark:divide-navy-800">
            {list.map((s) => (
              <tr key={s.id} className={s.is_deceased ? 'opacity-60 bg-red-50/40 dark:bg-red-950/20' : ''}>
                <td className="py-2 pr-3 font-semibold text-navy-900 dark:text-white whitespace-nowrap">{s.animal_id}</td>
                <td className="py-2 pr-3">{s.sex}</td>
                <td className="py-2 pr-3">{s.cage_number || '—'}</td>
                <td className="py-2 pr-3 tabular-nums">{s.baseline_weight_g.toFixed(1)}</td>
                <td className="py-2 pr-3 tabular-nums font-semibold">{s.latest_weight_g.toFixed(1)}</td>
                <td className="py-2 pr-3 font-mono text-[11px] text-teal-700 dark:text-teal-300">{s.blinded_code || '—'}</td>
                <td className="py-2 pr-3">
                  <Badge tone={s.is_deceased ? 'red' : s.is_dropped_out ? 'amber' : s.health_status.includes('Endpoint') ? 'red' : 'green'}>
                    {s.treatment_status}
                  </Badge>
                </td>
                <td className="py-2 text-right space-x-1 whitespace-nowrap">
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
                      title="Delete animal"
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
    );
  };

  if (!activeProject) {
    return (
      <EmptyState
        icon={<Users className="w-5 h-5" />}
        title="Select a research project"
        description="Choose or create a project in Research Projects to manage experimental groups and animals."
      />
    );
  }

  // Group animals by group_id (for Observers, bucket by blinded_group_code so real group names stay hidden!)
  const unassigned = filteredSubjects.filter((s) => (isObserver ? !s.blinded_group_code : !s.group_id));

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-navy-900 dark:text-white">Groups & Animals</h1>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            Create experimental groups and add animals (ID, sex, cage, weight) directly inside each group — auto-synced to Body Weights, Dose Calculator, Sex Identifier & Arena.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Button
            variant="outline"
            size="sm"
            onClick={() => apiDownload(`/reports/project/${activeProject.id}/subjects/xlsx`, `groups_animals_${activeProject.id}.xlsx`).catch((e) => toast(e.message, 'error'))}
          >
            <Download className="w-3.5 h-3.5" /> Export Excel
          </Button>
          <Button variant="outline" size="sm" onClick={() => apiDownload('/subjects/template/xlsx', 'prelab_animals_template.xlsx')}>
            <Download className="w-3.5 h-3.5" /> Excel Template
          </Button>
          {canEdit && (
            <>
              <input ref={fileRef} type="file" accept=".csv,.xlsx" onChange={handleImport} className="hidden" />
              <Button variant="outline" size="sm" onClick={() => fileRef.current?.click()}>
                <Upload className="w-3.5 h-3.5" /> Import CSV/XLSX
              </Button>
              <Button variant="secondary" size="sm" onClick={() => openAddAnimalForGroup(null)}>
                <Plus className="w-3.5 h-3.5" /> Add Animal
              </Button>
              <Button size="sm" onClick={openAddGroup}>
                <Plus className="w-3.5 h-3.5" /> Add Group
              </Button>
            </>
          )}
        </div>
      </div>

      {/* Summary & Search Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3 bg-white dark:bg-navy-900 border border-slate-200 dark:border-navy-700 rounded-xl p-3.5">
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <Badge tone="navy">{activeProject.groups.length} Group(s)</Badge>
          <Badge tone="teal">{subjects.length} Total Animal(s)</Badge>
          {unassigned.length > 0 && <Badge tone="amber">{unassigned.length} Unassigned</Badge>}
        </div>
        <Input
          className="w-full sm:w-64 py-1.5 text-xs"
          placeholder="Search Animal ID, cage, code…"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
        />
      </div>

      {/* Experimental Group Cards with Nested Animals */}
      {activeProject.groups.length === 0 ? (
        <EmptyState
          icon={<Users className="w-5 h-5" />}
          title="No experimental groups yet"
          description="Click Add Group to create Vehicle Control, Disease Model, Test Extract, etc. Then add animals directly inside each group."
          action={canEdit ? <Button onClick={openAddGroup}>+ Add First Group</Button> : undefined}
        />
      ) : (
        <div className="space-y-4">
          {activeProject.groups.map((g) => {
            const grpAnimals = filteredSubjects.filter((s) =>
              isObserver ? s.blinded_group_code === g.blinded_code && Boolean(g.blinded_code) : s.group_id === g.id
            );
            const activeWts = grpAnimals.filter((s) => !s.is_deceased && !s.is_dropped_out).map((s) => s.latest_weight_g);
            const meanWt = activeWts.length > 0 ? activeWts.reduce((a, b) => a + b, 0) / activeWts.length : null;
            const isOpen = expanded[String(g.id)] ?? true;
            const displayName = isObserver && g.blinded_code ? g.blinded_code : g.name;
            const displayCode = isObserver && g.blinded_code ? g.blinded_code : g.code;

            return (
              <div
                key={g.id}
                className="bg-white dark:bg-navy-900 border border-slate-200 dark:border-navy-700 rounded-xl shadow-sm overflow-hidden"
              >
                <div className="px-4 py-3 border-b border-slate-100 dark:border-navy-800 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2.5 bg-slate-50/70 dark:bg-navy-950/40">
                  <button
                    type="button"
                    onClick={() => setExpanded((prev) => ({ ...prev, [String(g.id)]: !isOpen }))}
                    className="flex items-center gap-2.5 text-left min-w-0"
                  >
                    {isOpen ? <ChevronDown className="w-4 h-4 text-slate-400 shrink-0" /> : <ChevronRight className="w-4 h-4 text-slate-400 shrink-0" />}
                    <span className="w-3 h-3 rounded-full shrink-0" style={{ backgroundColor: g.color || '#0f766e' }} />
                    <div className="min-w-0">
                      <div className="text-sm font-semibold text-navy-900 dark:text-white truncate">
                        {displayName} <span className="text-xs font-normal text-slate-500">({displayCode})</span>
                      </div>
                      <div className="flex flex-wrap items-center gap-2 mt-0.5 text-[11px] text-slate-500 dark:text-slate-400 tabular-nums">
                        <span><strong>{grpAnimals.length}</strong> / {g.target_sample_size} animals</span>
                        {meanWt !== null && <span>• Mean wt: <strong>{meanWt.toFixed(1)} g</strong></span>}
                        {g.blinded_code && <span className="font-mono text-teal-700 dark:text-teal-300">• {g.blinded_code}</span>}
                      </div>
                    </div>
                  </button>

                  {canEdit && (
                    <div className="flex items-center gap-1.5 shrink-0 pl-6 sm:pl-0">
                      <Button size="sm" onClick={() => openAddAnimalForGroup(g.id, g.code)}>
                        <Plus className="w-3.5 h-3.5" /> Add Animal
                      </Button>
                      <button
                        onClick={() => openEditGroup(g)}
                        className="p-1.5 rounded-lg text-slate-400 hover:text-teal-700 hover:bg-teal-50 dark:hover:bg-navy-800"
                        title="Edit group details"
                      >
                        <Pencil className="w-3.5 h-3.5" />
                      </button>
                      <button
                        onClick={() => handleDeleteGroup(g.id, g.name)}
                        className="p-1.5 rounded-lg text-slate-400 hover:text-red-600 hover:bg-red-50 dark:hover:bg-red-950/30"
                        title="Delete group"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  )}
                </div>

                {isOpen && <div className="p-4">{renderAnimalTable(grpAnimals, g.id, g.code)}</div>}
              </div>
            );
          })}
        </div>
      )}

      {/* Unassigned Animals Section (shown only when present or after bulk import) */}
      {unassigned.length > 0 && (
        <Card
          title={`Unassigned Animals (${unassigned.length})`}
          subtitle="Animals not yet assigned to a group (e.g., uploaded before Randomization)"
          actions={
            canEdit ? (
              <Button variant="outline" size="sm" onClick={() => openAddAnimalForGroup(null)}>
                <Plus className="w-3.5 h-3.5" /> Add Unassigned
              </Button>
            ) : null
          }
        >
          {renderAnimalTable(unassigned, null)}
        </Card>
      )}

      {/* Add / Edit Group Modal */}
      <Modal open={groupModalOpen} onClose={() => { setGroupModalOpen(false); setEditingGroupId(null); }} title={editingGroupId !== null ? 'Edit Group Details' : 'Add Experimental Group'}>
        <form onSubmit={handleSaveGroup} className="space-y-3">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <FieldLabel required>Group Name</FieldLabel>
              <Input value={groupDraft.name} onChange={(e) => setGroupDraft({ ...groupDraft, name: e.target.value })} placeholder="e.g., Vehicle Control" required />
            </div>
            <div>
              <FieldLabel required>Short Code</FieldLabel>
              <Input value={groupDraft.code} onChange={(e) => setGroupDraft({ ...groupDraft, code: e.target.value })} placeholder="e.g., VEH" required />
            </div>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <FieldLabel>Target Animals (n)</FieldLabel>
              <Input type="number" min={1} value={groupDraft.target_sample_size} onChange={(e) => setGroupDraft({ ...groupDraft, target_sample_size: Number(e.target.value) })} />
            </div>
            <div>
              <FieldLabel>Color</FieldLabel>
              <div className="flex items-center gap-2 pt-1.5">
                {GROUP_COLORS.map((c) => (
                  <button
                    key={c}
                    type="button"
                    onClick={() => setGroupDraft({ ...groupDraft, color: c })}
                    className={`w-6 h-6 rounded-full border-2 ${groupDraft.color === c ? 'border-navy-900 dark:border-white scale-110' : 'border-transparent'}`}
                    style={{ backgroundColor: c }}
                  />
                ))}
              </div>
            </div>
          </div>
          <div>
            <FieldLabel>Description / Treatment Note</FieldLabel>
            <Input value={groupDraft.description} onChange={(e) => setGroupDraft({ ...groupDraft, description: e.target.value })} placeholder="e.g., 0.9% Normal Saline p.o." />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <Button variant="outline" type="button" onClick={() => { setGroupModalOpen(false); setEditingGroupId(null); }}>Cancel</Button>
            <Button type="submit">{editingGroupId !== null ? 'Save Changes' : 'Add Group'}</Button>
          </div>
        </form>
      </Modal>

      {/* Add Animal Modal (group pre-selected!) */}
      <Modal open={addOpen} onClose={() => setAddOpen(false)} title="Add Animal to Group" size="lg">
        <form onSubmit={handleAddAnimal} className="space-y-3">
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <div className="sm:col-span-2">
              <FieldLabel>Experimental Group</FieldLabel>
              <Select value={newSubj.group_id} onChange={(e) => setNewSubj({ ...newSubj, group_id: e.target.value })}>
                <option value="">— Unassigned (randomize later) —</option>
                {activeProject.groups.map((g) => (
                  <option key={g.id} value={g.id}>{g.name} ({g.code})</option>
                ))}
              </Select>
            </div>
            <div>
              <FieldLabel required>Animal ID</FieldLabel>
              <Input value={newSubj.animal_id} onChange={(e) => setNewSubj({ ...newSubj, animal_id: e.target.value })} placeholder="RAT-01" required />
            </div>
            <div>
              <FieldLabel required>Sex</FieldLabel>
              <Select value={newSubj.sex} onChange={(e) => setNewSubj({ ...newSubj, sex: e.target.value })}>
                <option value="Male">Male</option>
                <option value="Female">Female</option>
              </Select>
            </div>
            <div>
              <FieldLabel required>Body Weight (g)</FieldLabel>
              <Input type="number" step="any" min="0.1" value={newSubj.baseline_weight_g} onChange={(e) => setNewSubj({ ...newSubj, baseline_weight_g: e.target.value })} placeholder="e.g., 200" required />
            </div>
            <div>
              <FieldLabel>Cage Number</FieldLabel>
              <Input value={newSubj.cage_number} onChange={(e) => setNewSubj({ ...newSubj, cage_number: e.target.value })} placeholder="e.g., C-01" />
            </div>
            <div>
              <FieldLabel required>Species</FieldLabel>
              <Input value={newSubj.species} onChange={(e) => setNewSubj({ ...newSubj, species: e.target.value })} required />
            </div>
            <div>
              <FieldLabel required>Strain</FieldLabel>
              <Input value={newSubj.strain} onChange={(e) => setNewSubj({ ...newSubj, strain: e.target.value })} required />
            </div>
            <div>
              <FieldLabel>Acclimatization Date</FieldLabel>
              <Input type="date" value={newSubj.acclimatization_date} onChange={(e) => setNewSubj({ ...newSubj, acclimatization_date: e.target.value })} />
            </div>
          </div>
          <div>
            <FieldLabel>Remarks (optional)</FieldLabel>
            <Input value={newSubj.remarks} onChange={(e) => setNewSubj({ ...newSubj, remarks: e.target.value })} />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <Button variant="outline" type="button" onClick={() => setAddOpen(false)}>Cancel</Button>
            <Button type="submit">Add Animal</Button>
          </div>
        </form>
      </Modal>

      {/* Weight Modal */}
      <Modal open={Boolean(weightModal)} onClose={() => setWeightModal(null)} title={`Record Body Weight — ${weightModal?.animal_id}`}>
        <form onSubmit={handleRecordWeight} className="space-y-3">
          <div><FieldLabel required>Body Weight (g)</FieldLabel><Input type="number" step="any" min="0.1" value={weightInput.weight_g} onChange={(e) => setWeightInput({ ...weightInput, weight_g: e.target.value })} required /></div>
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
