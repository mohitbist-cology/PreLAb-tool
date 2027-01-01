import React, { useEffect, useState } from 'react';
import { Activity, Check, Download, FolderKanban, KeyRound, Pencil, Plus, Share2, Sparkles, Trash2 } from 'lucide-react';
import { apiDownload, apiFetch } from '../api';
import { useApp } from '../context/AppContext';
import { EvaluationParameterDef } from '../types';
import { ShareProjectModal, LabCodeModal } from '../components/SharingModals';
import { Badge, Button, Card, ColorPickerField, EmptyState, FieldLabel, Input, Modal, Select, Textarea } from '../components/ui';

const ParameterBuilder: React.FC<{
  title: string;
  selected: EvaluationParameterDef[];
  onChange: (next: EvaluationParameterDef[]) => void;
  onDetectedDisease?: (diseaseId: string | null) => void;
}> = ({ title, selected, onChange, onDetectedDisease }) => {
  const [suggest, setSuggest] = useState<any>(null);
  const [customLabel, setCustomLabel] = useState('');
  const [customUnit, setCustomUnit] = useState('');
  const [customType, setCustomType] = useState<'numeric' | 'text' | 'ogtt'>('numeric');

  useEffect(() => {
    const t = setTimeout(() => {
      if (!title || title.trim().length < 3) {
        setSuggest(null);
        onDetectedDisease?.(null);
        return;
      }
      apiFetch(`/evaluations/suggest?title=${encodeURIComponent(title.trim())}`)
        .then((res) => {
          setSuggest(res);
          onDetectedDisease?.(res?.detected ? res.primary_model?.id || null : null);
        })
        .catch(() => {});
    }, 250);
    return () => clearTimeout(t);
  }, [title]);

  const toggleParam = (p: any) => {
    const exists = selected.some((x) => x.key === p.key);
    if (exists) {
      onChange(selected.filter((x) => x.key !== p.key));
    } else {
      onChange([
        ...selected,
        {
          key: p.key,
          label: p.label,
          unit: p.unit || '',
          category: p.category || 'General',
          input_type: p.input_type || 'numeric',
          timepoints: p.timepoints || [],
        },
      ]);
    }
  };

  const addCustom = () => {
    const lbl = customLabel.trim();
    if (!lbl) return;
    const key = lbl.toLowerCase().replace(/[^a-z0-9]+/g, '_').replace(/^_|_$/g, '').slice(0, 60) || `param_${Date.now()}`;
    if (selected.some((x) => x.key === key)) return;
    onChange([
      ...selected,
      {
        key,
        label: lbl,
        unit: customUnit.trim() || (customType === 'ogtt' ? 'mg/dL' : ''),
        category: 'Custom',
        input_type: customType,
        timepoints: customType === 'ogtt' ? [0, 30, 60, 90, 120] : [],
      },
    ]);
    setCustomLabel('');
    setCustomUnit('');
  };

  return (
    <div className="space-y-3 pt-2 border-t border-slate-100 dark:border-navy-800">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <div className="text-xs font-semibold text-navy-900 dark:text-white flex items-center gap-1.5">
            <Activity className="w-3.5 h-3.5 text-teal-600" />
            Evaluation Parameters <span className="font-normal text-slate-400">(optional — unlocks dedicated data tab)</span>
          </div>
          {suggest?.detected && (
            <div className="text-[11px] text-teal-700 dark:text-teal-300 mt-0.5 flex items-center gap-1">
              <Sparkles className="w-3 h-3" />
              Detected: <strong>{suggest.models.map((m: any) => m.name).join(' + ')}</strong>
            </div>
          )}
        </div>
        {suggest?.detected && (
          <div className="flex items-center gap-1.5">
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() =>
                onChange(
                  suggest.suggested_parameters.map((p: any) => ({
                    key: p.key,
                    label: p.label,
                    unit: p.unit || '',
                    category: p.category || 'General',
                    input_type: p.input_type || 'numeric',
                    timepoints: p.timepoints || [],
                  }))
                )
              }
            >
              Select All
            </Button>
            <Button type="button" variant="ghost" size="sm" onClick={() => onChange([])}>
              Clear
            </Button>
          </div>
        )}
      </div>

      {suggest?.detected && (
        <div className="p-2.5 rounded-lg bg-teal-50/70 dark:bg-teal-950/30 border border-teal-200 dark:border-teal-800 space-y-2">
          <div className="text-[10px] text-teal-800 dark:text-teal-200">
            Click parameters to include (sourced from {suggest.primary_model?.source}):
          </div>
          <div className="flex flex-wrap gap-1.5">
            {suggest.suggested_parameters.map((p: any) => {
              const on = selected.some((x) => x.key === p.key);
              return (
                <button
                  key={p.key}
                  type="button"
                  onClick={() => toggleParam(p)}
                  className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-md border text-[11px] font-medium transition-colors ${
                    on
                      ? 'bg-teal-700 text-white border-teal-700'
                      : 'bg-white dark:bg-navy-900 border-slate-200 dark:border-navy-700 text-slate-700 dark:text-slate-200 hover:border-teal-500'
                  }`}
                >
                  {on && <Check className="w-3 h-3" />}
                  {p.label} {p.unit ? `(${p.unit})` : ''}
                </button>
              );
            })}
          </div>
        </div>
      )}

      {/* Custom parameter quick add */}
      <div className="grid grid-cols-1 sm:grid-cols-12 gap-2 items-end">
        <div className="sm:col-span-5">
          <FieldLabel>Add Custom Parameter</FieldLabel>
          <Input
            value={customLabel}
            onChange={(e) => setCustomLabel(e.target.value)}
            placeholder="e.g., Serum Cortisol, SGPT"
            onKeyDown={(e) => {
              if (e.key === 'Enter') {
                e.preventDefault();
                addCustom();
              }
            }}
          />
        </div>
        <div className="sm:col-span-3">
          <FieldLabel>Unit</FieldLabel>
          <Input value={customUnit} onChange={(e) => setCustomUnit(e.target.value)} placeholder="e.g., ng/mL" />
        </div>
        <div className="sm:col-span-2">
          <FieldLabel>Type</FieldLabel>
          <Select value={customType} onChange={(e) => setCustomType(e.target.value as any)}>
            <option value="numeric">Number</option>
            <option value="ogtt">OGTT (AUC)</option>
            <option value="text">Text</option>
          </Select>
        </div>
        <div className="sm:col-span-2">
          <Button type="button" variant="secondary" size="sm" className="w-full py-2" onClick={addCustom}>
            <Plus className="w-3.5 h-3.5" /> Add
          </Button>
        </div>
      </div>

      {selected.length > 0 && (
        <div className="flex flex-wrap gap-1.5">
          {selected.map((p) => (
            <span
              key={p.key}
              className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-navy-900 text-white dark:bg-teal-900/60 text-[11px]"
            >
              {p.label} {p.unit ? `(${p.unit})` : ''}
              <button
                type="button"
                onClick={() => onChange(selected.filter((x) => x.key !== p.key))}
                className="ml-0.5 opacity-75 hover:opacity-100"
                title="Remove"
              >
                ×
              </button>
            </span>
          ))}
        </div>
      )}
    </div>
  );
};

export const ProjectsPage: React.FC = () => {
  const { projects, activeProject, setActiveProjectId, setRoute, refreshProjects, pendingInvites, refreshPendingInvites, user, toast } = useApp();
  const [openCreate, setOpenCreate] = useState(false);
  const [shareOpen, setShareOpen] = useState(false);
  const [labCodeOpen, setLabCodeOpen] = useState(false);
  const [openGroupModal, setOpenGroupModal] = useState(false);
  const [editingGroupId, setEditingGroupId] = useState<number | null>(null);
  const [createParams, setCreateParams] = useState<EvaluationParameterDef[]>([]);
  const [createDisease, setCreateDisease] = useState<string | null>(null);
  const [editParamsOpen, setEditParamsOpen] = useState(false);
  const [editParams, setEditParams] = useState<EvaluationParameterDef[]>([]);
  const [editDisease, setEditDisease] = useState<string | null>(null);

  const [form, setForm] = useState({
    title: '',
    objectives: '',
    pi_name: user?.full_name || '',
    researcher_name: user?.full_name || '',
    institution: user?.institution || '',
    department: user?.department || '',
    iaec_reference: '',
    species_default: 'Rat',
    strain_default: 'Wistar',
    start_date: '',
    end_date: '',
  });
  const [groupDraft, setGroupDraft] = useState({ name: '', code: '', target_sample_size: 6, description: '', color: '#0f766e' });

  const handleCreateProject = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      const created = await apiFetch('/projects', {
        method: 'POST',
        body: JSON.stringify({
          ...form,
          start_date: form.start_date || null,
          end_date: form.end_date || null,
          detected_disease: createDisease,
          evaluation_parameters: createParams,
          groups: [
            { name: 'Vehicle Control', code: 'VEH', target_sample_size: 6, color: '#64748b' },
            { name: 'Treatment Group', code: 'TRT', target_sample_size: 6, color: '#0f766e' },
          ],
        }),
      });
      await refreshProjects();
      setActiveProjectId(created.id);
      setOpenCreate(false);
      setCreateParams([]);
      setCreateDisease(null);
      toast(
        createParams.length > 0
          ? `Project created with ${createParams.length} evaluation parameter(s) — check the new sidebar tab!`
          : 'Research project created',
        'success'
      );
    } catch (err: any) {
      toast(err.message, 'error');
    }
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
      await refreshProjects();
      setOpenGroupModal(false);
      setEditingGroupId(null);
      setGroupDraft({ name: '', code: '', target_sample_size: 6, description: '', color: '#0f766e' });
    } catch (err: any) {
      toast(err.message, 'error');
    }
  };

  const handleDeleteGroup = async (groupId: number) => {
    if (!activeProject || !window.confirm('Delete this experimental group?')) return;
    try {
      await apiFetch(`/projects/${activeProject.id}/groups/${groupId}`, { method: 'DELETE' });
      await refreshProjects();
      toast('Group removed', 'info');
    } catch (err: any) {
      toast(err.message, 'error');
    }
  };

  const handleDeleteProject = async () => {
    if (!activeProject) return;
    if (!window.confirm(`Delete project "${activeProject.title}" and all its animals, calculations, and dose plans? This cannot be undone.`)) return;
    try {
      await apiFetch(`/projects/${activeProject.id}`, { method: 'DELETE' });
      toast('Project deleted', 'info');
      await refreshProjects();
    } catch (err: any) {
      toast(err.message, 'error');
    }
  };

  const canEdit = user?.role === 'PI' || user?.role === 'Researcher';
  const isOwnerOfActive = Boolean(activeProject && !activeProject.is_shared);
  const canEditActive = Boolean(canEdit && (!activeProject?.is_shared || activeProject.access_level === 'edit'));

  const handleAcceptInvite = async (memberId: number) => {
    try {
      const res = await apiFetch<{ project_id: number }>(`/sharing/invitations/${memberId}/accept`, { method: 'POST' });
      toast('Invitation accepted! Project linked to your workspace.', 'success');
      await Promise.all([refreshProjects(), refreshPendingInvites()]);
      setActiveProjectId(res.project_id);
    } catch (err: any) {
      toast(err.message, 'error');
    }
  };

  const handleDeclineInvite = async (memberId: number) => {
    try {
      await apiFetch(`/sharing/invitations/${memberId}/decline`, { method: 'POST' });
      toast('Invitation declined', 'info');
      await refreshPendingInvites();
    } catch (err: any) {
      toast(err.message, 'error');
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-navy-900 dark:text-white">Research Projects</h1>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            Centralized study workspace linking animals, body weights, randomization, dosing, and behavioral assays.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Button variant="outline" size="sm" onClick={() => setLabCodeOpen(true)}>
            <KeyRound className="w-3.5 h-3.5" /> {user?.role === 'PI' ? 'Lab Codes' : 'Use Lab Code'}
          </Button>
          {activeProject && (
            <Button
              variant="outline"
              size="sm"
              onClick={() => apiDownload(`/reports/project/${activeProject.id}/projects/xlsx`, `project_${activeProject.id}_groups.xlsx`).catch((e) => toast(e.message, 'error'))}
            >
              <Download className="w-3.5 h-3.5" /> Export Excel
            </Button>
          )}
          {canEdit && (
            <Button onClick={() => setOpenCreate(true)}>
              <Plus className="w-4 h-4" /> New Research Project
            </Button>
          )}
        </div>
      </div>

      {/* Pending PI / Collaborator Invitations */}
      {pendingInvites.length > 0 && (
        <Card
          title={`Pending Project Invitations (${pendingInvites.length})`}
          subtitle="Accept to link a researcher's project to your workspace."
          className="border-teal-300 dark:border-teal-700 bg-teal-50/40 dark:bg-teal-900/15"
        >
          <div className="space-y-2">
            {pendingInvites.map((inv) => (
              <div
                key={inv.id}
                className="flex flex-wrap items-center justify-between gap-3 p-3 rounded-lg bg-white dark:bg-navy-900 border border-teal-200 dark:border-teal-800 text-xs"
              >
                <div className="min-w-0">
                  <div className="font-semibold text-navy-900 dark:text-white">{inv.project_title}</div>
                  <div className="text-[11px] text-slate-500 dark:text-slate-400 mt-0.5">
                    Shared by <strong>{inv.invited_by_name}</strong> ({inv.invited_by_email}) • Access:{' '}
                    <Badge tone={inv.permission === 'edit' ? 'teal' : 'amber'}>
                      {inv.permission === 'edit' ? 'View & Edit' : 'View Only'}
                    </Badge>
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  <Button variant="outline" size="sm" onClick={() => handleDeclineInvite(inv.id)}>
                    Decline
                  </Button>
                  <Button size="sm" onClick={() => handleAcceptInvite(inv.id)}>
                    Accept &amp; Link
                  </Button>
                </div>
              </div>
            ))}
          </div>
        </Card>
      )}

      {projects.length === 0 ? (
        <EmptyState
          icon={<FolderKanban className="w-5 h-5" />}
          title="No research projects yet"
          description="Create your first preclinical study to organize experimental groups, animal cohorts, dosing plans, and behavioral sessions."
          action={canEdit ? <Button onClick={() => setOpenCreate(true)}>Create Project</Button> : undefined}
        />
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          <div className="space-y-3 lg:col-span-1">
            {projects.map((p) => {
              const selected = activeProject?.id === p.id;
              return (
                <button
                  key={p.id}
                  onClick={() => setActiveProjectId(p.id)}
                  className={`w-full text-left p-4 rounded-xl border transition-all ${
                    selected
                      ? 'bg-navy-900 text-white border-navy-900 shadow-md'
                      : 'bg-white dark:bg-navy-900 border-slate-200 dark:border-navy-700 hover:border-teal-500'
                  }`}
                >
                  <div className="flex items-start justify-between gap-2">
                    <span className="text-sm font-semibold leading-snug">{p.title}</span>
                    <Badge tone={selected ? 'teal' : 'neutral'}>{p.status}</Badge>
                  </div>
                  <div className={`text-xs mt-1.5 ${selected ? 'text-slate-300' : 'text-slate-500 dark:text-slate-400'}`}>
                    PI: {p.pi_name}
                  </div>
                  <div className="flex flex-wrap items-center gap-2 mt-2">
                    {p.is_demo && <Badge tone="amber">SIMULATED DEMO</Badge>}
                    {p.is_shared && (
                      <Badge tone={p.access_level === 'edit' ? 'teal' : 'amber'}>
                        Shared · {p.access_level === 'edit' ? 'Edit' : 'View Only'}
                      </Badge>
                    )}
                    <span className={`text-[11px] ${selected ? 'text-teal-300' : 'text-slate-400'}`}>
                      {p.groups.length} group(s)
                    </span>
                  </div>
                  {p.is_shared && p.owner_name && (
                    <div className={`text-[10px] mt-1 ${selected ? 'text-slate-300' : 'text-slate-400'}`}>
                      Shared by {p.owner_name}
                    </div>
                  )}
                </button>
              );
            })}
          </div>

          {activeProject && (
            <div className="lg:col-span-2 space-y-5">
              <Card
                title={activeProject.title}
                subtitle={`IAEC/IACUC Reference: ${activeProject.iaec_reference || 'Not yet entered'}`}
                actions={
                  <div className="flex flex-wrap items-center gap-2">
                    {activeProject.is_demo ? <Badge tone="amber">SIMULATED DEMO DATA</Badge> : <Badge tone="teal">{activeProject.status}</Badge>}
                    <Button variant="secondary" size="sm" onClick={() => setShareOpen(true)} title="Share or link PI / collaborators">
                      <Share2 className="w-3.5 h-3.5" /> {isOwnerOfActive ? 'Share / Link PI' : 'Collaborators'}
                    </Button>
                    {canEditActive && isOwnerOfActive && (
                      <Button variant="danger" size="sm" onClick={handleDeleteProject} title="Delete this research project">
                        <Trash2 className="w-3.5 h-3.5" /> Delete Project
                      </Button>
                    )}
                  </div>
                }
              >
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 text-xs">
                  <div>
                    <span className="text-slate-500 dark:text-slate-400">Principal Investigator</span>
                    <div className="font-semibold text-navy-900 dark:text-white mt-0.5">{activeProject.pi_name}</div>
                  </div>
                  <div>
                    <span className="text-slate-500 dark:text-slate-400">Lead Researcher</span>
                    <div className="font-semibold text-navy-900 dark:text-white mt-0.5">{activeProject.researcher_name || '—'}</div>
                  </div>
                  <div>
                    <span className="text-slate-500 dark:text-slate-400">Institution / Department</span>
                    <div className="font-medium mt-0.5">{activeProject.institution || '—'} {activeProject.department ? `• ${activeProject.department}` : ''}</div>
                  </div>
                  <div>
                    <span className="text-slate-500 dark:text-slate-400">Default Species / Strain</span>
                    <div className="font-medium mt-0.5">{activeProject.species_default || '—'} / {activeProject.strain_default || '—'}</div>
                  </div>
                  <div>
                    <span className="text-slate-500 dark:text-slate-400">Study Dates</span>
                    <div className="font-medium mt-0.5">{activeProject.start_date || 'TBD'} → {activeProject.end_date || 'TBD'}</div>
                  </div>
                </div>
                {activeProject.objectives && (
                  <div className="mt-4 pt-3 border-t border-slate-100 dark:border-navy-800">
                    <span className="text-xs font-medium text-slate-500 dark:text-slate-400">Objectives</span>
                    <p className="text-xs text-slate-700 dark:text-slate-300 mt-1 leading-relaxed">{activeProject.objectives}</p>
                  </div>
                )}

                {/* Evaluation Parameters Summary */}
                <div className="mt-4 pt-3 border-t border-slate-100 dark:border-navy-800 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
                  <div className="min-w-0">
                    <span className="text-xs font-medium text-slate-500 dark:text-slate-400 flex items-center gap-1.5">
                      <Activity className="w-3.5 h-3.5 text-teal-600" />
                      Evaluation Parameters
                      {activeProject.detected_disease && (
                        <Badge tone="teal">{activeProject.detected_disease.toUpperCase().replace('_', ' ')}</Badge>
                      )}
                    </span>
                    {activeProject.evaluation_parameters_json && activeProject.evaluation_parameters_json.length > 0 ? (
                      <div className="flex flex-wrap gap-1.5 mt-1.5">
                        {activeProject.evaluation_parameters_json.map((p) => (
                          <Badge key={p.key} tone="neutral">
                            {p.label} {p.unit ? `(${p.unit})` : ''}
                          </Badge>
                        ))}
                      </div>
                    ) : (
                      <p className="text-[11px] text-slate-400 mt-1">
                        No parameters added yet. Click Edit Parameters to add disease-suggested or custom markers.
                      </p>
                    )}
                  </div>
                  <div className="flex items-center gap-2 shrink-0">
                    {((activeProject.evaluation_parameters_json && activeProject.evaluation_parameters_json.length > 0) ||
                      activeProject.detected_disease) && (
                      <Button variant="outline" size="sm" onClick={() => setRoute('evaluations')}>
                        Open Data Tab
                      </Button>
                    )}
                    {canEdit && (
                      <Button
                        variant="secondary"
                        size="sm"
                        onClick={() => {
                          setEditParams(activeProject.evaluation_parameters_json || []);
                          setEditDisease(activeProject.detected_disease || null);
                          setEditParamsOpen(true);
                        }}
                      >
                        <Sparkles className="w-3.5 h-3.5" /> Edit Parameters
                      </Button>
                    )}
                  </div>
                </div>
              </Card>

              <Card
                title="Experimental Groups"
                subtitle="Shared across Subject Manager, Randomization, Dosing & Behavioral Arena"
                actions={
                  canEdit ? (
                    <Button size="sm" onClick={() => { setEditingGroupId(null); setGroupDraft({ name: '', code: '', target_sample_size: 6, description: '', color: '#0f766e' }); setOpenGroupModal(true); }}>
                      <Plus className="w-3.5 h-3.5" /> Add Group
                    </Button>
                  ) : null
                }
              >
                <div className="overflow-x-auto">
                  <table className="w-full text-xs">
                    <thead>
                      <tr className="text-left border-b border-slate-200 dark:border-navy-700 text-slate-500 dark:text-slate-400">
                        <th className="py-2 pr-3 whitespace-nowrap">Code</th>
                        <th className="py-2 pr-3">Group Name</th>
                        <th className="py-2 pr-3 whitespace-nowrap">Blinded Code</th>
                        <th className="py-2 pr-3 whitespace-nowrap">Target n</th>
                        <th className="py-2 pr-3">Description</th>
                        {canEdit && <th className="py-2 text-right whitespace-nowrap">Actions</th>}
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100 dark:divide-navy-800">
                      {activeProject.groups.map((g) => (
                        <tr key={g.id}>
                          <td className="py-2.5 pr-3 font-semibold whitespace-nowrap">
                            <span className="inline-flex items-center gap-1.5">
                              <span className="w-2.5 h-2.5 rounded-full shrink-0" style={{ backgroundColor: g.color }} />
                              {user?.role === 'Observer' && g.blinded_code ? g.blinded_code : g.code}
                            </span>
                          </td>
                          <td className="py-2.5 pr-3">{user?.role === 'Observer' && g.blinded_code ? g.blinded_code : g.name}</td>
                          <td className="py-2.5 pr-3 font-mono text-[11px]">{g.blinded_code || 'Unblinded'}</td>
                          <td className="py-2.5 pr-3 tabular-nums font-medium">{g.target_sample_size}</td>
                          <td className="py-2.5 pr-3 text-slate-500">{user?.role === 'Observer' ? 'Hidden (blinded)' : g.description || '—'}</td>
                          {canEdit && (
                            <td className="py-2.5 text-right whitespace-nowrap space-x-1">
                              <button
                                onClick={() => {
                                  setEditingGroupId(g.id);
                                  setGroupDraft({
                                    name: g.name || '',
                                    code: g.code || '',
                                    target_sample_size: g.target_sample_size || 6,
                                    description: g.description || '',
                                    color: g.color || '#0f766e',
                                  });
                                  setOpenGroupModal(true);
                                }}
                                className="text-slate-400 hover:text-teal-700 p-1"
                                title="Edit group details"
                              >
                                <Pencil className="w-3.5 h-3.5" />
                              </button>
                              <button onClick={() => handleDeleteGroup(g.id)} className="text-slate-400 hover:text-red-600 p-1" title="Delete group">
                                <Trash2 className="w-3.5 h-3.5" />
                              </button>
                            </td>
                          )}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </Card>
            </div>
          )}
        </div>
      )}

      {/* Create Project Modal */}
      <Modal open={openCreate} onClose={() => setOpenCreate(false)} title="Create Research Project" size="lg">
        <form onSubmit={handleCreateProject} className="space-y-3.5">
          <div>
            <FieldLabel required>Study Title</FieldLabel>
            <Input value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} required />
          </div>
          <div>
            <FieldLabel>Objectives</FieldLabel>
            <Textarea rows={2} value={form.objectives} onChange={(e) => setForm({ ...form, objectives: e.target.value })} />
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <FieldLabel required>Principal Investigator</FieldLabel>
              <Input value={form.pi_name} onChange={(e) => setForm({ ...form, pi_name: e.target.value })} required />
            </div>
            <div>
              <FieldLabel>Researcher Name</FieldLabel>
              <Input value={form.researcher_name} onChange={(e) => setForm({ ...form, researcher_name: e.target.value })} />
            </div>
            <div>
              <FieldLabel>Institution</FieldLabel>
              <Input value={form.institution} onChange={(e) => setForm({ ...form, institution: e.target.value })} />
            </div>
            <div>
              <FieldLabel>Department</FieldLabel>
              <Input value={form.department} onChange={(e) => setForm({ ...form, department: e.target.value })} />
            </div>
            <div>
              <FieldLabel>IAEC / IACUC Reference</FieldLabel>
              <Input value={form.iaec_reference} onChange={(e) => setForm({ ...form, iaec_reference: e.target.value })} placeholder="Leave blank if pending" />
            </div>
            <div className="grid grid-cols-2 gap-2">
              <div>
                <FieldLabel>Species</FieldLabel>
                <Input value={form.species_default} onChange={(e) => setForm({ ...form, species_default: e.target.value })} />
              </div>
              <div>
                <FieldLabel>Strain</FieldLabel>
                <Input value={form.strain_default} onChange={(e) => setForm({ ...form, strain_default: e.target.value })} />
              </div>
            </div>
            <div>
              <FieldLabel>Start Date</FieldLabel>
              <Input type="date" value={form.start_date} onChange={(e) => setForm({ ...form, start_date: e.target.value })} />
            </div>
            <div>
              <FieldLabel>End Date</FieldLabel>
              <Input type="date" value={form.end_date} onChange={(e) => setForm({ ...form, end_date: e.target.value })} />
            </div>
          </div>

          <ParameterBuilder
            title={form.title}
            selected={createParams}
            onChange={setCreateParams}
            onDetectedDisease={setCreateDisease}
          />

          <div className="flex justify-end gap-2 pt-3">
            <Button variant="outline" type="button" onClick={() => setOpenCreate(false)}>Cancel</Button>
            <Button type="submit">Create Project</Button>
          </div>
        </form>
      </Modal>

      {/* Add / Edit Group Modal */}
      <Modal open={openGroupModal} onClose={() => { setOpenGroupModal(false); setEditingGroupId(null); }} title={editingGroupId !== null ? 'Edit Group Details' : 'Add Experimental Group'}>
        <form onSubmit={handleSaveGroup} className="space-y-3">
          <div className="grid grid-cols-2 gap-3">
            <div>
              <FieldLabel required>Group Name</FieldLabel>
              <Input value={groupDraft.name} onChange={(e) => setGroupDraft({ ...groupDraft, name: e.target.value })} placeholder="Positive Control" required />
            </div>
            <div>
              <FieldLabel required>Short Code</FieldLabel>
              <Input value={groupDraft.code} onChange={(e) => setGroupDraft({ ...groupDraft, code: e.target.value })} placeholder="POS" required />
            </div>
          </div>
          <div>
            <FieldLabel>Target Sample Size (n)</FieldLabel>
            <Input type="number" min={1} value={groupDraft.target_sample_size} onChange={(e) => setGroupDraft({ ...groupDraft, target_sample_size: Number(e.target.value) })} />
          </div>
          <div>
            <FieldLabel>Chart Color</FieldLabel>
            <ColorPickerField
              value={groupDraft.color}
              onChange={(color) => setGroupDraft({ ...groupDraft, color })}
            />
          </div>
          <div>
            <FieldLabel>Description / Treatment Notes</FieldLabel>
            <Input value={groupDraft.description} onChange={(e) => setGroupDraft({ ...groupDraft, description: e.target.value })} />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <Button variant="outline" type="button" onClick={() => { setOpenGroupModal(false); setEditingGroupId(null); }}>Cancel</Button>
            <Button type="submit">{editingGroupId !== null ? 'Save Changes' : 'Add Group'}</Button>
          </div>
        </form>
      </Modal>
      {/* Edit Evaluation Parameters Modal */}
      <Modal open={editParamsOpen} onClose={() => setEditParamsOpen(false)} title="Edit Evaluation Parameters" size="lg">
        <div className="space-y-4">
          <ParameterBuilder
            title={activeProject?.title || ''}
            selected={editParams}
            onChange={setEditParams}
            onDetectedDisease={setEditDisease}
          />
          <div className="flex justify-end gap-2 pt-2">
            <Button variant="outline" onClick={() => setEditParamsOpen(false)}>Cancel</Button>
            <Button
              onClick={async () => {
                if (!activeProject) return;
                try {
                  await apiFetch(`/projects/${activeProject.id}`, {
                    method: 'PUT',
                    body: JSON.stringify({
                      detected_disease: editDisease,
                      evaluation_parameters: editParams,
                    }),
                  });
                  await refreshProjects();
                  setEditParamsOpen(false);
                  toast(`Saved ${editParams.length} evaluation parameter(s)!`, 'success');
                } catch (err: any) {
                  toast(err.message, 'error');
                }
              }}
            >
              Save Parameters
            </Button>
          </div>
        </div>
      </Modal>

      <ShareProjectModal open={shareOpen} onClose={() => setShareOpen(false)} project={activeProject} />
      <LabCodeModal open={labCodeOpen} onClose={() => setLabCodeOpen(false)} />
    </div>
  );
};
