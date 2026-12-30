import React, { useState } from 'react';
import { Download, FolderKanban, Pencil, Plus, Trash2 } from 'lucide-react';
import { apiDownload, apiFetch } from '../api';
import { useApp } from '../context/AppContext';
import { Badge, Button, Card, EmptyState, FieldLabel, Input, Modal, Textarea } from '../components/ui';

const GROUP_COLORS = ['#64748b', '#dc2626', '#0284c7', '#0f766e', '#7c3aed', '#d97706'];

export const ProjectsPage: React.FC = () => {
  const { projects, activeProject, setActiveProjectId, refreshProjects, user, toast } = useApp();
  const [openCreate, setOpenCreate] = useState(false);
  const [openGroupModal, setOpenGroupModal] = useState(false);
  const [editingGroupId, setEditingGroupId] = useState<number | null>(null);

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
          groups: [
            { name: 'Vehicle Control', code: 'VEH', target_sample_size: 6, color: '#64748b' },
            { name: 'Treatment Group', code: 'TRT', target_sample_size: 6, color: '#0f766e' },
          ],
        }),
      });
      await refreshProjects();
      setActiveProjectId(created.id);
      setOpenCreate(false);
      toast('Research project created', 'success');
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
                  <div className="flex items-center gap-2 mt-2">
                    {p.is_demo && <Badge tone="amber">SIMULATED DEMO</Badge>}
                    <span className={`text-[11px] ${selected ? 'text-teal-300' : 'text-slate-400'}`}>
                      {p.groups.length} group(s)
                    </span>
                  </div>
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
                    {canEdit && (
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
                        <th className="py-2 pr-3">Code</th>
                        <th className="py-2 pr-3">Group Name</th>
                        <th className="py-2 pr-3">Blinded Code</th>
                        <th className="py-2 pr-3">Target n</th>
                        <th className="py-2 pr-3">Description</th>
                        {canEdit && <th className="py-2 text-right">Actions</th>}
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100 dark:divide-navy-800">
                      {activeProject.groups.map((g) => (
                        <tr key={g.id}>
                          <td className="py-2.5 pr-3 font-semibold">
                            <span className="inline-flex items-center gap-1.5">
                              <span className="w-2.5 h-2.5 rounded-full" style={{ backgroundColor: g.color }} />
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
          <div className="grid grid-cols-2 gap-3">
            <div>
              <FieldLabel>Target Sample Size (n)</FieldLabel>
              <Input type="number" min={1} value={groupDraft.target_sample_size} onChange={(e) => setGroupDraft({ ...groupDraft, target_sample_size: Number(e.target.value) })} />
            </div>
            <div>
              <FieldLabel>Chart Color</FieldLabel>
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
            <FieldLabel>Description / Treatment Notes</FieldLabel>
            <Input value={groupDraft.description} onChange={(e) => setGroupDraft({ ...groupDraft, description: e.target.value })} />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <Button variant="outline" type="button" onClick={() => { setOpenGroupModal(false); setEditingGroupId(null); }}>Cancel</Button>
            <Button type="submit">{editingGroupId !== null ? 'Save Changes' : 'Add Group'}</Button>
          </div>
        </form>
      </Modal>
    </div>
  );
};
