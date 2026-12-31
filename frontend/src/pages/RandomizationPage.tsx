import React, { useEffect, useState } from 'react';
import { Download, KeyRound, Lock, Printer, ShieldAlert, Shuffle } from 'lucide-react';
import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { apiDownload, apiFetch } from '../api';
import { useApp } from '../context/AppContext';
import { Badge, Button, Card, EmptyState, FieldLabel, Input, Modal, Select } from '../components/ui';

export const RandomizationPage: React.FC = () => {
  const { activeProject, refreshProjects, user, toast, dataVersion } = useApp();
  const [runs, setRuns] = useState<any[]>([]);
  const [selectedRunId, setSelectedRunId] = useState<number | null>(null);
  const [form, setForm] = useState({
    name: 'Primary Cohort Randomization',
    method: 'weight_stratified',
    seed: '202602',
    block_size: '4',
    master_key_password: '',
  });
  const [busy, setBusy] = useState(false);

  // Unblinding modal
  const [unblindOpen, setUnblindOpen] = useState(false);
  const [unblindPw, setUnblindPw] = useState('');
  const [unblindReason, setUnblindReason] = useState('');
  const [decodedKey, setDecodedKey] = useState<any | null>(null);

  const load = async () => {
    if (!activeProject) return;
    try {
      const list = await apiFetch<any[]>(`/randomization/project/${activeProject.id}`);
      setRuns(list);
      if (list.length > 0 && (!selectedRunId || !list.some((r) => r.id === selectedRunId))) {
        setSelectedRunId(list[0].id);
      }
    } catch (err: any) {
      toast(err.message, 'error');
    }
  };

  useEffect(() => {
    setDecodedKey(null);
    load();
  }, [activeProject?.id, dataVersion]);

  const activeRun = runs.find((r) => r.id === selectedRunId) ?? runs[0] ?? null;

  const handleRun = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeProject) return;
    setBusy(true);
    try {
      const created = await apiFetch('/randomization/run', {
        method: 'POST',
        body: JSON.stringify({
          project_id: activeProject.id,
          name: form.name,
          method: form.method,
          seed: Number(form.seed),
          block_size: Number(form.block_size) || null,
          master_key_password: form.master_key_password,
        }),
      });
      toast(`Allocated ${created.allocated_count} animals with seed ${created.seed}`, 'success');
      setForm({ ...form, master_key_password: '' });
      setDecodedKey(null);
      await refreshProjects();
      await load();
      setSelectedRunId(created.id);
    } catch (err: any) {
      toast(err.message, 'error');
    } finally {
      setBusy(false);
    }
  };

  const handleUnblind = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeRun) return;
    try {
      const res = await apiFetch(`/randomization/${activeRun.id}/unblind`, {
        method: 'POST',
        body: JSON.stringify({ master_key_password: unblindPw, reason: unblindReason }),
      });
      setDecodedKey(res);
      setUnblindOpen(false);
      setUnblindPw('');
      setUnblindReason('');
      toast('Master decode key decrypted & unblinding event logged to Audit Trail', 'success');
    } catch (err: any) {
      toast(err.message, 'error');
    }
  };

  const canEdit = user?.role === 'PI' || user?.role === 'Researcher';

  if (!activeProject) {
    return <EmptyState icon={<Shuffle className="w-5 h-5" />} title="Select a project" description="Select a research project to manage randomization and blinding." />;
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-bold text-navy-900 dark:text-white">Randomization & Blinding</h1>
        <p className="text-xs text-slate-500 dark:text-slate-400">
          Reproducible seeded allocation with weight/sex stratification, balance diagnostics (SMD), coded cage cards, and PBKDF2 + Fernet encrypted master keys.
        </p>
      </div>

      {/* New Randomization Run */}
      {canEdit && (
        <Card
          title="Execute New Seeded Randomization"
          subtitle="Runs exactly once with the specified seed — no p-value shopping or automatic re-randomization."
        >
          <form onSubmit={handleRun} className="grid grid-cols-1 md:grid-cols-6 gap-3 items-end">
            <div className="md:col-span-2">
              <FieldLabel required>Run Label</FieldLabel>
              <Input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} required />
            </div>
            <div>
              <FieldLabel>Method</FieldLabel>
              <Select value={form.method} onChange={(e) => setForm({ ...form, method: e.target.value })}>
                <option value="weight_stratified">Weight-Stratified</option>
                <option value="sex_stratified">Sex-Stratified</option>
                <option value="block">Permuted Block</option>
                <option value="simple">Simple Randomization</option>
              </Select>
            </div>
            <div>
              <FieldLabel required>Random Seed</FieldLabel>
              <Input type="number" min={0} value={form.seed} onChange={(e) => setForm({ ...form, seed: e.target.value })} required />
            </div>
            <div>
              <FieldLabel required>Master Key Password</FieldLabel>
              <Input
                type="password"
                minLength={6}
                placeholder="Min 6 chars"
                value={form.master_key_password}
                onChange={(e) => setForm({ ...form, master_key_password: e.target.value })}
                required
              />
            </div>
            <Button type="submit" disabled={busy} className="w-full">
              <Shuffle className="w-3.5 h-3.5" /> {busy ? 'Running…' : 'Randomize'}
            </Button>
          </form>
        </Card>
      )}

      {runs.length === 0 ? (
        <EmptyState
          icon={<Lock className="w-5 h-5" />}
          title="No randomization runs yet"
          description="Register animals in Groups & Animals and execute a seeded randomization above to generate blinded codes and encrypted keys."
        />
      ) : (
        <>
          {/* Run Selector & Actions */}
          <div className="flex flex-wrap items-center justify-between gap-3 bg-white dark:bg-navy-900 border border-slate-200 dark:border-navy-700 rounded-xl p-4">
            <div className="flex flex-wrap items-center gap-3">
              <span className="text-xs font-medium text-slate-500">Randomization Run:</span>
              <Select
                className="w-auto min-w-[260px]"
                value={activeRun?.id ?? ''}
                onChange={(e) => { setSelectedRunId(Number(e.target.value)); setDecodedKey(null); }}
              >
                {runs.map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.name} (Seed {r.seed} — {r.method})
                  </option>
                ))}
              </Select>
              <Badge tone="teal">Max SMD: {activeRun?.balance_metrics?.max_smd ?? '—'}</Badge>
            </div>
            {activeRun && (
              <div className="flex flex-wrap items-center gap-2">
                <Button variant="outline" size="sm" onClick={() => apiDownload(`/randomization/${activeRun.id}/export/xlsx`, `randomization_run_${activeRun.id}.xlsx`).catch((e) => toast(e.message, 'error'))}>
                  <Download className="w-3.5 h-3.5" /> Export Excel
                </Button>
                <Button variant="outline" size="sm" onClick={() => apiDownload(`/randomization/${activeRun.id}/cage-cards/pdf`, `cage_cards_${activeRun.id}.pdf`)}>
                  <Printer className="w-3.5 h-3.5" /> Cage Cards PDF
                </Button>
                <Button variant="outline" size="sm" onClick={() => apiDownload(`/randomization/${activeRun.id}/blinded-allocation/csv`, `blinded_${activeRun.id}.csv`)}>
                  <Download className="w-3.5 h-3.5" /> Blinded CSV
                </Button>
                {canEdit && (
                  <Button variant="outline" size="sm" onClick={() => apiDownload(`/randomization/${activeRun.id}/encrypted-key/download`, `encrypted_key_${activeRun.id}.json`)}>
                    <Lock className="w-3.5 h-3.5" /> Encrypted Key
                  </Button>
                )}
                {user?.role === 'PI' && (
                  <Button variant="danger" size="sm" onClick={() => setUnblindOpen(true)}>
                    <KeyRound className="w-3.5 h-3.5" /> Authorized Unblind
                  </Button>
                )}
              </div>
            )}
          </div>

          {activeRun && (
            <div className="grid grid-cols-1 xl:grid-cols-2 gap-6">
              {/* Group Balance Chart */}
              <Card title="Baseline Body Weight Balance" subtitle="Mean baseline weight (g) per group — descriptive check only">
                <div className="h-64">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={activeRun.balance_metrics.groups}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#cbd5e1" opacity={0.4} />
                      <XAxis dataKey="group_code" tick={{ fontSize: 12 }} />
                      <YAxis tick={{ fontSize: 11 }} domain={['auto', 'auto']} />
                      <Tooltip />
                      <Bar dataKey="mean_weight_g" name="Mean Weight (g)" radius={[4, 4, 0, 0]}>
                        {activeRun.balance_metrics.groups.map((g: any, i: number) => (
                          <Cell key={i} fill={g.color || '#0f766e'} />
                        ))}
                      </Bar>
                    </BarChart>
                  </ResponsiveContainer>
                </div>
                <p className="text-[11px] text-slate-500 mt-2">{activeRun.balance_metrics.note}</p>
              </Card>

              {/* Balance Table + Pairwise SMD */}
              <Card title="Group Balance Summary & Standardized Mean Differences" subtitle="Descriptive baseline comparison">
                <div className="overflow-x-auto">
                  <table className="w-full text-xs">
                    <thead>
                      <tr className="text-left border-b border-slate-200 dark:border-navy-700 text-slate-500">
                        <th className="py-2 pr-2">Group</th>
                        <th className="py-2 pr-2">n</th>
                        <th className="py-2 pr-2">Mean (g)</th>
                        <th className="py-2 pr-2">SD</th>
                        <th className="py-2">Min – Max</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100 dark:divide-navy-800 tabular-nums">
                      {activeRun.balance_metrics.groups.map((g: any) => (
                        <tr key={g.group_id}>
                          <td className="py-2 pr-2 font-semibold">{g.group_name}</td>
                          <td className="py-2 pr-2">{g.n}</td>
                          <td className="py-2 pr-2">{g.mean_weight_g.toFixed(2)}</td>
                          <td className="py-2 pr-2">{g.sd_weight_g.toFixed(2)}</td>
                          <td className="py-2">{g.min_weight_g.toFixed(1)} – {g.max_weight_g.toFixed(1)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>

                {activeRun.balance_metrics.pairwise_smd?.length > 0 && (
                  <div className="mt-4 pt-3 border-t border-slate-100 dark:border-navy-800">
                    <div className="text-xs font-semibold mb-2">Pairwise Standardized Mean Differences (SMD)</div>
                    <div className="flex flex-wrap gap-2">
                      {activeRun.balance_metrics.pairwise_smd.map((p: any) => (
                        <Badge key={p.pair} tone={p.smd > 0.5 ? 'amber' : 'neutral'}>
                          {p.pair}: {p.smd.toFixed(3)}
                        </Badge>
                      ))}
                    </div>
                  </div>
                )}
              </Card>
            </div>
          )}

          {/* Blinded Allocation Sheet */}
          {activeRun && (
            <Card
              title="Blinded Allocation Sheet (Actual Treatment Names Separated)"
              subtitle="Use blinded animal and group codes for dosing and behavioral observation."
            >
              <div className="overflow-x-auto">
                <table className="w-full text-xs">
                  <thead>
                    <tr className="text-left border-b border-slate-200 dark:border-navy-700 text-slate-500">
                      <th className="py-2 pr-3">Blinded Animal Code</th>
                      <th className="py-2 pr-3">Blinded Group Code</th>
                      <th className="py-2 pr-3">Animal ID</th>
                      <th className="py-2 pr-3">Cage</th>
                      <th className="py-2 pr-3">Sex</th>
                      <th className="py-2 pr-3">Baseline Wt (g)</th>
                      <th className="py-2">Stratum / Block</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 dark:divide-navy-800">
                    {activeRun.blinded_allocations.map((a: any) => (
                      <tr key={a.id}>
                        <td className="py-2 pr-3 font-mono font-semibold text-teal-700 dark:text-teal-300">{a.blinded_animal_code}</td>
                        <td className="py-2 pr-3"><Badge tone="navy">{a.blinded_group_code}</Badge></td>
                        <td className="py-2 pr-3">{a.animal_id}</td>
                        <td className="py-2 pr-3">{a.cage_number || '—'}</td>
                        <td className="py-2 pr-3">{a.sex}</td>
                        <td className="py-2 pr-3 tabular-nums">{Number(a.baseline_weight_g).toFixed(1)}</td>
                        <td className="py-2 text-slate-500">{a.stratum_label}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Card>
          )}

          {/* Decrypted Master Key View (Only shown immediately after authorized PI unblinding) */}
          {decodedKey && (
            <Card
              title="Unblinded Master Decode Key (PI Authorized — Logged in Audit Trail)"
              subtitle={`Seed: ${decodedKey.seed} | Method: ${decodedKey.method}`}
              className="border-red-300 dark:border-red-700"
              actions={<Button size="sm" variant="outline" onClick={() => setDecodedKey(null)}>Re-Hide Key</Button>}
            >
              <div className="mb-3 p-3 rounded-lg bg-red-50 border border-red-200 text-red-800 text-xs flex items-center gap-2">
                <ShieldAlert className="w-4 h-4 shrink-0" />
                This unblinding event has been permanently recorded in the Audit Trail. Re-hide once analysis is complete.
              </div>
              <div className="flex flex-wrap gap-2 mb-4">
                {Object.entries(decodedKey.group_map || {}).map(([bCode, actual]) => (
                  <Badge key={bCode} tone="red">{bCode} = {String(actual)}</Badge>
                ))}
              </div>
              <div className="overflow-x-auto max-h-72 overflow-y-auto">
                <table className="w-full text-xs">
                  <thead>
                    <tr className="text-left border-b text-slate-500">
                      <th className="py-1.5 pr-3">Blinded Code</th>
                      <th className="py-1.5 pr-3">Animal ID</th>
                      <th className="py-1.5 pr-3">Blinded Group</th>
                      <th className="py-1.5">Actual Group</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 dark:divide-navy-800">
                    {decodedKey.allocations.map((a: any) => (
                      <tr key={a.blinded_animal_code}>
                        <td className="py-1.5 pr-3 font-mono">{a.blinded_animal_code}</td>
                        <td className="py-1.5 pr-3 font-medium">{a.animal_id}</td>
                        <td className="py-1.5 pr-3">{a.blinded_group_code}</td>
                        <td className="py-1.5 font-semibold text-red-700 dark:text-red-300">{a.actual_group_name} ({a.actual_group_code})</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Card>
          )}
        </>
      )}

      {/* Unblind Modal */}
      <Modal open={unblindOpen} onClose={() => setUnblindOpen(false)} title="Authorized PI Unblinding">
        <form onSubmit={handleUnblind} className="space-y-3">
          <div className="p-3 rounded-lg bg-amber-50 border border-amber-200 text-amber-900 text-xs">
            Decrypting the master decode key is strictly restricted to Principal Investigators and permanently logged in the Audit Trail.
          </div>
          <div>
            <FieldLabel required>Master Key Encryption Password</FieldLabel>
            <Input type="password" value={unblindPw} onChange={(e) => setUnblindPw(e.target.value)} required />
          </div>
          <div>
            <FieldLabel required>Reason for Unblinding</FieldLabel>
            <Input value={unblindReason} onChange={(e) => setUnblindReason(e.target.value)} placeholder="e.g., End-of-study statistical analysis / medical emergency" required minLength={4} />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <Button variant="outline" type="button" onClick={() => setUnblindOpen(false)}>Cancel</Button>
            <Button variant="danger" type="submit">Decrypt & Unblind</Button>
          </div>
        </form>
      </Modal>
    </div>
  );
};
