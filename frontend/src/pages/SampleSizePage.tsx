import React, { useEffect, useState } from 'react';
import { Calculator, Download, FileCheck, Save, Trash2 } from 'lucide-react';
import { CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { apiDownload, apiFetch } from '../api';
import { useApp } from '../context/AppContext';
import { SampleSizeResult } from '../types';
import { Badge, Button, Card, FieldLabel, Input, Modal, Select, Textarea } from '../components/ui';

export const SampleSizePage: React.FC = () => {
  const { activeProject, refreshProjects, user, toast } = useApp();
  const [params, setParams] = useState({
    test_type: 'one_way_anova',
    mode: 'a_priori',
    effect_size: 0.72,
    n_per_group: 10,
    alpha: 0.05,
    power: 0.80,
    tails: 'two',
    num_groups: 4,
    allocation_ratio: 1.0,
    attrition_rate: 0.15,
    factor_a_levels: 2,
    factor_b_levels: 2,
    two_way_effect: 'interaction',
    experimental_unit: 'individual_animal',
    animals_per_cage: 3,
  });

  const [result, setResult] = useState<SampleSizeResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  // IAEC justification state
  const [primaryOutcome, setPrimaryOutcome] = useState('');
  const [effectSource, setEffectSource] = useState('');
  const [justification, setJustification] = useState('');
  const [saveTitle, setSaveTitle] = useState('Primary Study Sample Size Calculation');
  const [applyToGroups, setApplyToGroups] = useState(true);

  // Saved calculations
  const [saved, setSaved] = useState<any[]>([]);

  // Effect size helper modal
  const [esModal, setEsModal] = useState(false);
  const [esKind, setEsKind] = useState<'two_groups' | 'paired' | 'anova'>('two_groups');
  const [esInputs, setEsInputs] = useState({
    mean1: '100', mean2: '125', sd1: '20', sd2: '22', n1: '10', n2: '10',
    mean_diff: '15', sd_diff: '20', correlation: '0.5',
    group_means: '10, 14, 18, 22', sd_within: '6',
  });
  const [esOutput, setEsOutput] = useState<any>(null);

  const runCalc = async () => {
    setError(null);
    setBusy(true);
    try {
      const payload = {
        ...params,
        effect_size: params.mode === 'sensitivity' ? null : Number(params.effect_size),
        n_per_group: params.mode === 'a_priori' ? null : Number(params.n_per_group),
      };
      const res = await apiFetch<SampleSizeResult>('/sample-size/calculate', {
        method: 'POST',
        body: JSON.stringify(payload),
      });
      setResult(res);
    } catch (err: any) {
      setError(err.message);
      setResult(null);
    } finally {
      setBusy(false);
    }
  };

  const loadSaved = async () => {
    try {
      const q = activeProject ? `?project_id=${activeProject.id}` : '';
      const rows = await apiFetch<any[]>(`/sample-size/saved${q}`);
      setSaved(rows);
    } catch {
      // ignore
    }
  };

  useEffect(() => {
    runCalc();
  }, []);

  useEffect(() => {
    loadSaved();
  }, [activeProject?.id]);

  const handleComputeES = async () => {
    try {
      const body: any = { kind: esKind };
      if (esKind === 'two_groups') {
        body.mean1 = Number(esInputs.mean1);
        body.mean2 = Number(esInputs.mean2);
        body.sd1 = Number(esInputs.sd1);
        body.sd2 = Number(esInputs.sd2);
        body.n1 = Number(esInputs.n1);
        body.n2 = Number(esInputs.n2);
      } else if (esKind === 'paired') {
        body.mean_diff = Number(esInputs.mean_diff);
        body.sd_diff = Number(esInputs.sd_diff);
      } else {
        body.group_means = esInputs.group_means.split(',').map((s) => Number(s.trim())).filter((n) => !Number.isNaN(n));
        body.sd_within = Number(esInputs.sd_within);
      }
      const res = await apiFetch('/sample-size/effect-size', { method: 'POST', body: JSON.stringify(body) });
      setEsOutput(res);
    } catch (err: any) {
      toast(err.message, 'error');
    }
  };

  const handleGenerateJustification = async () => {
    try {
      const res = await apiFetch('/sample-size/justification', {
        method: 'POST',
        body: JSON.stringify({
          parameters: {
            ...params,
            effect_size: params.mode === 'sensitivity' ? result?.effect_size_used : Number(params.effect_size),
            n_per_group: params.mode === 'a_priori' ? null : Number(params.n_per_group),
          },
          primary_outcome: primaryOutcome,
          effect_size_source: effectSource,
          study_title: activeProject?.title,
        }),
      });
      setJustification(res.justification);
      setResult(res.result);
      toast('IAEC/IACUC justification draft generated', 'success');
    } catch (err: any) {
      toast(err.message, 'error');
    }
  };

  const handleSave = async () => {
    if (!result) return;
    try {
      const savedRes = await apiFetch('/sample-size/save', {
        method: 'POST',
        body: JSON.stringify({
          project_id: activeProject?.id ?? null,
          title: saveTitle,
          primary_outcome: primaryOutcome || null,
          effect_size_source: effectSource || null,
          parameters: {
            ...params,
            effect_size: params.mode === 'sensitivity' ? result.effect_size_used : Number(params.effect_size),
            n_per_group: params.mode === 'a_priori' ? null : Number(params.n_per_group),
          },
          justification_text: justification || null,
          apply_to_project_groups: applyToGroups && Boolean(activeProject),
        }),
      });
      await loadSaved();
      if (savedRes.applied_to_groups > 0) await refreshProjects();
      toast(
        savedRes.applied_to_groups > 0
          ? `Saved & transferred target n=${result.attrition_adjusted_per_group} to ${savedRes.applied_to_groups} project groups`
          : 'Calculation saved to project',
        'success'
      );
    } catch (err: any) {
      toast(err.message, 'error');
    }
  };

  const isAnova = params.test_type === 'one_way_anova' || params.test_type === 'two_way_anova';
  const canEdit = user?.role === 'PI' || user?.role === 'Researcher';

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-navy-900 dark:text-white">Sample Size & Power Calculator</h1>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            Exact noncentral t and F distributions validated against SciPy & statsmodels.
          </p>
        </div>
        <Button variant="outline" size="sm" onClick={() => setEsModal(true)}>
          <Calculator className="w-3.5 h-3.5" /> Effect Size Helper
        </Button>
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-12 gap-6">
        {/* Input Controls */}
        <Card title="Study Parameters" subtitle="Select statistical test and design assumptions" className="xl:col-span-4">
          <div className="space-y-3.5">
            <div>
              <FieldLabel>Calculation Mode</FieldLabel>
              <Select value={params.mode} onChange={(e) => setParams({ ...params, mode: e.target.value })}>
                <option value="a_priori">A Priori — Solve minimum sample size</option>
                <option value="power">Post-hoc / Design — Compute achieved power</option>
                <option value="sensitivity">Sensitivity — Minimum detectable effect size</option>
              </Select>
            </div>

            <div>
              <FieldLabel>Statistical Test</FieldLabel>
              <Select value={params.test_type} onChange={(e) => setParams({ ...params, test_type: e.target.value })}>
                <option value="independent_t">Independent Samples Student's t-test</option>
                <option value="paired_t">Paired Samples t-test</option>
                <option value="one_sample_t">One-Sample t-test</option>
                <option value="one_way_anova">One-Way ANOVA</option>
                <option value="two_way_anova">Two-Way Factorial ANOVA</option>
              </Select>
            </div>

            {params.mode !== 'sensitivity' && (
              <div>
                <FieldLabel required>
                  Effect Size ({isAnova ? "Cohen's f" : params.test_type === 'paired_t' ? "Cohen's dz" : "Cohen's d"})
                </FieldLabel>
                <Input
                  type="number"
                  step="0.01"
                  min="0.01"
                  value={params.effect_size}
                  onChange={(e) => setParams({ ...params, effect_size: Number(e.target.value) })}
                />
              </div>
            )}

            {params.mode !== 'a_priori' && (
              <div>
                <FieldLabel required>Sample Size per Group / Cell (n)</FieldLabel>
                <Input
                  type="number"
                  min={2}
                  value={params.n_per_group}
                  onChange={(e) => setParams({ ...params, n_per_group: Number(e.target.value) })}
                />
              </div>
            )}

            <div className="grid grid-cols-2 gap-3">
              <div>
                <FieldLabel>Significance Level (α)</FieldLabel>
                <Input
                  type="number"
                  step="0.005"
                  min="0.001"
                  max="0.5"
                  value={params.alpha}
                  onChange={(e) => setParams({ ...params, alpha: Number(e.target.value) })}
                />
              </div>
              {params.mode !== 'power' && (
                <div>
                  <FieldLabel>Desired Power (1−β)</FieldLabel>
                  <Input
                    type="number"
                    step="0.01"
                    min="0.1"
                    max="0.99"
                    value={params.power}
                    onChange={(e) => setParams({ ...params, power: Number(e.target.value) })}
                  />
                </div>
              )}
            </div>

            {!isAnova && (
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <FieldLabel>Hypothesis Tail</FieldLabel>
                  <Select value={params.tails} onChange={(e) => setParams({ ...params, tails: e.target.value })}>
                    <option value="two">Two-tailed</option>
                    <option value="one">One-tailed</option>
                  </Select>
                </div>
                {params.test_type === 'independent_t' && (
                  <div>
                    <FieldLabel>Allocation Ratio (n₂/n₁)</FieldLabel>
                    <Input
                      type="number"
                      step="0.1"
                      min="0.1"
                      value={params.allocation_ratio}
                      onChange={(e) => setParams({ ...params, allocation_ratio: Number(e.target.value) })}
                    />
                  </div>
                )}
              </div>
            )}

            {params.test_type === 'one_way_anova' && (
              <div>
                <FieldLabel>Number of Experimental Groups (k)</FieldLabel>
                <Input
                  type="number"
                  min={2}
                  max={20}
                  value={params.num_groups}
                  onChange={(e) => setParams({ ...params, num_groups: Number(e.target.value) })}
                />
              </div>
            )}

            {params.test_type === 'two_way_anova' && (
              <div className="space-y-3">
                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <FieldLabel>Factor A Levels</FieldLabel>
                    <Input type="number" min={2} max={10} value={params.factor_a_levels} onChange={(e) => setParams({ ...params, factor_a_levels: Number(e.target.value) })} />
                  </div>
                  <div>
                    <FieldLabel>Factor B Levels</FieldLabel>
                    <Input type="number" min={2} max={10} value={params.factor_b_levels} onChange={(e) => setParams({ ...params, factor_b_levels: Number(e.target.value) })} />
                  </div>
                </div>
                <div>
                  <FieldLabel>Effect of Interest</FieldLabel>
                  <Select value={params.two_way_effect} onChange={(e) => setParams({ ...params, two_way_effect: e.target.value })}>
                    <option value="interaction">A × B Interaction</option>
                    <option value="main_a">Main Effect — Factor A</option>
                    <option value="main_b">Main Effect — Factor B</option>
                  </Select>
                </div>
              </div>
            )}

            <div className="grid grid-cols-2 gap-3">
              <div>
                <FieldLabel>Expected Attrition (%)</FieldLabel>
                <Input
                  type="number"
                  min={0}
                  max={75}
                  value={Math.round(params.attrition_rate * 100)}
                  onChange={(e) => setParams({ ...params, attrition_rate: Number(e.target.value) / 100 })}
                />
              </div>
              <div>
                <FieldLabel>Experimental Unit</FieldLabel>
                <Select value={params.experimental_unit} onChange={(e) => setParams({ ...params, experimental_unit: e.target.value })}>
                  <option value="individual_animal">Individual animal</option>
                  <option value="cage">Cage</option>
                  <option value="other">Other unit</option>
                </Select>
              </div>
            </div>

            {params.experimental_unit === 'cage' && (
              <div>
                <FieldLabel>Animals per Cage</FieldLabel>
                <Input type="number" min={1} max={20} value={params.animals_per_cage} onChange={(e) => setParams({ ...params, animals_per_cage: Number(e.target.value) })} />
              </div>
            )}

            {error && (
              <div className="p-2.5 rounded-lg bg-red-50 border border-red-200 text-red-700 text-xs">{error}</div>
            )}

            <Button className="w-full" onClick={runCalc} disabled={busy}>
              {busy ? 'Computing…' : 'Calculate Exact Sample Size / Power'}
            </Button>
          </div>
        </Card>

        {/* Results & Power Curve */}
        <div className="xl:col-span-8 space-y-6">
          {result && (
            <>
              <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
                <div className="p-4 rounded-xl bg-navy-900 text-white shadow-sm">
                  <div className="text-[11px] text-teal-300 font-medium">Min. n per Group / Cell</div>
                  <div className="text-3xl font-bold mt-1 tabular-nums">{result.min_sample_size_per_group}</div>
                  <div className="text-[11px] text-slate-300 mt-1">Total units: {result.total_experimental_units}</div>
                </div>
                <div className="p-4 rounded-xl bg-teal-700 text-white shadow-sm">
                  <div className="text-[11px] text-teal-100 font-medium">Attrition-Adjusted n</div>
                  <div className="text-3xl font-bold mt-1 tabular-nums">{result.attrition_adjusted_per_group}</div>
                  <div className="text-[11px] text-teal-100 mt-1">
                    {result.attrition_adjusted_total_animals != null
                      ? `${result.attrition_adjusted_total_animals} total animals`
                      : `${result.attrition_adjusted_total_units} total units`}
                  </div>
                </div>
                <div className="p-4 rounded-xl bg-white dark:bg-navy-900 border border-slate-200 dark:border-navy-700">
                  <div className="text-[11px] text-slate-500">Achieved Power</div>
                  <div className="text-2xl font-bold text-navy-900 dark:text-white mt-1 tabular-nums">
                    {(result.achieved_power * 100).toFixed(2)}%
                  </div>
                  <div className="text-[11px] text-slate-500 mt-1">{result.degrees_of_freedom}</div>
                </div>
                <div className="p-4 rounded-xl bg-white dark:bg-navy-900 border border-slate-200 dark:border-navy-700">
                  <div className="text-[11px] text-slate-500">{result.effect_metric}</div>
                  <div className="text-2xl font-bold text-navy-900 dark:text-white mt-1 tabular-nums">
                    {result.effect_size_used}
                  </div>
                  <div className="text-[11px] text-slate-500 mt-1">NCP = {result.noncentrality_parameter}</div>
                </div>
              </div>

              <Card title="Power vs. Sample Size Curve" subtitle={`${result.test_label} | ${result.formula}`}>
                <div className="h-64">
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={result.power_curve} margin={{ top: 10, right: 20, left: -10, bottom: 5 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#cbd5e1" opacity={0.4} />
                      <XAxis dataKey="n_per_group" label={{ value: 'n per group / cell', position: 'insideBottomRight', offset: -2, fontSize: 11 }} tick={{ fontSize: 11 }} />
                      <YAxis domain={[0, 1]} tickFormatter={(v) => `${Math.round(v * 100)}%`} tick={{ fontSize: 11 }} />
                      <Tooltip formatter={(val: any) => [`${(Number(val) * 100).toFixed(2)}%`, 'Power']} labelFormatter={(l) => `n = ${l} per group`} />
                      <ReferenceLine y={result.target_power} stroke="#dc2626" strokeDasharray="4 4" label={{ value: `Target ${Math.round(result.target_power * 100)}%`, fontSize: 10, fill: '#dc2626', position: 'insideTopLeft' }} />
                      <ReferenceLine x={result.min_sample_size_per_group} stroke="#0f766e" strokeDasharray="3 3" />
                      <Line type="monotone" dataKey="power" stroke="#0f766e" strokeWidth={2.5} dot={{ r: 2.5 }} activeDot={{ r: 5 }} />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
                <p className="text-[11px] text-slate-500 dark:text-slate-400 mt-2">
                  <strong>Effect size interpretation:</strong> {result.effect_size_interpretation}
                </p>
              </Card>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <Card title="Alternative Study Designs Comparison" subtitle="Varying desired statistical power">
                  <table className="w-full text-xs">
                    <thead>
                      <tr className="text-left border-b border-slate-200 dark:border-navy-700 text-slate-500">
                        <th className="py-1.5">Power</th>
                        <th className="py-1.5">n / grp</th>
                        <th className="py-1.5">Total</th>
                        <th className="py-1.5">Adj. n / grp</th>
                        <th className="py-1.5 text-right">Achieved</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100 dark:divide-navy-800 tabular-nums">
                      {result.design_comparisons.map((c) => (
                        <tr key={c.target_power} className={Math.abs(c.target_power - result.target_power) < 0.001 ? 'bg-teal-50/70 dark:bg-teal-900/20 font-semibold' : ''}>
                          <td className="py-1.5">{Math.round(c.target_power * 100)}%</td>
                          <td className="py-1.5">{c.n_per_group}</td>
                          <td className="py-1.5">{c.total_units}</td>
                          <td className="py-1.5">{c.attrition_adjusted_per_group}</td>
                          <td className="py-1.5 text-right">{(c.achieved_power * 100).toFixed(1)}%</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </Card>

                <Card title="Assumptions & Limitations" subtitle="Disclosed per selected statistical test">
                  <div className="space-y-2 text-[11px] text-slate-600 dark:text-slate-300">
                    <div>
                      <strong className="text-navy-900 dark:text-slate-100">Assumptions:</strong>
                      <ul className="list-disc pl-4 mt-1 space-y-0.5">
                        {result.assumptions.map((a, i) => <li key={i}>{a}</li>)}
                      </ul>
                    </div>
                    <div>
                      <strong className="text-amber-700 dark:text-amber-300">Limitations:</strong>
                      <ul className="list-disc pl-4 mt-1 space-y-0.5">
                        {result.limitations.map((l, i) => <li key={i}>{l}</li>)}
                      </ul>
                    </div>
                  </div>
                </Card>
              </div>
            </>
          )}
        </div>
      </div>

      {/* IAEC/IACUC Justification Generator */}
      <Card
        title="IAEC / IACUC Sample Size Justification Generator"
        subtitle="Researcher MUST verify and supply the effect size source. Never fabricates references or claims ethics approval."
      >
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div>
            <FieldLabel required>Primary Outcome Measure</FieldLabel>
            <Input
              value={primaryOutcome}
              onChange={(e) => setPrimaryOutcome(e.target.value)}
              placeholder="e.g., Time spent in Open Arms during Elevated Plus Maze (s)"
            />
          </div>
          <div>
            <FieldLabel required>Verified Effect Size Source</FieldLabel>
            <Input
              value={effectSource}
              onChange={(e) => setEffectSource(e.target.value)}
              placeholder="e.g., Internal pilot data (n=4/group) or verified citation DOI"
            />
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-3 mt-3">
          <Button variant="secondary" size="sm" onClick={handleGenerateJustification}>
            <FileCheck className="w-3.5 h-3.5" /> Generate Editable Justification Draft
          </Button>
          {canEdit && (
            <>
              <Input
                className="max-w-xs"
                value={saveTitle}
                onChange={(e) => setSaveTitle(e.target.value)}
                placeholder="Save calculation title"
              />
              <label className="flex items-center gap-1.5 text-xs text-slate-600 dark:text-slate-300">
                <input type="checkbox" checked={applyToGroups} onChange={(e) => setApplyToGroups(e.target.checked)} />
                Transfer target n to project groups
              </label>
              <Button size="sm" onClick={handleSave} disabled={!result}>
                <Save className="w-3.5 h-3.5" /> Save Calculation
              </Button>
            </>
          )}
        </div>
        {justification && (
          <div className="mt-4">
            <FieldLabel>Editable Justification Paragraph</FieldLabel>
            <Textarea rows={7} value={justification} onChange={(e) => setJustification(e.target.value)} className="font-normal leading-relaxed" />
          </div>
        )}
      </Card>

      {/* Saved Calculations */}
      <Card title="Saved Calculations" subtitle="Export formal PDF reports for IAEC/IACUC submission">
        {saved.length === 0 ? (
          <p className="text-xs text-slate-500 py-4 text-center">No saved calculations for this project yet.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead>
                <tr className="text-left border-b border-slate-200 dark:border-navy-700 text-slate-500">
                  <th className="py-2 pr-3">Title</th>
                  <th className="py-2 pr-3">Test</th>
                  <th className="py-2 pr-3">Effect Size</th>
                  <th className="py-2 pr-3">n / grp (Adj.)</th>
                  <th className="py-2 pr-3">Power</th>
                  <th className="py-2 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-navy-800">
                {saved.map((s) => (
                  <tr key={s.id}>
                    <td className="py-2.5 pr-3 font-medium">{s.title}</td>
                    <td className="py-2.5 pr-3"><Badge tone="navy">{s.results.test_label}</Badge></td>
                    <td className="py-2.5 pr-3 tabular-nums">{s.results.effect_metric} = {s.results.effect_size_used}</td>
                    <td className="py-2.5 pr-3 tabular-nums">{s.results.min_sample_size_per_group} ({s.results.attrition_adjusted_per_group})</td>
                    <td className="py-2.5 pr-3 tabular-nums">{(s.results.achieved_power * 100).toFixed(1)}%</td>
                    <td className="py-2.5 text-right space-x-1">
                      <Button variant="outline" size="sm" onClick={() => apiDownload(`/sample-size/saved/${s.id}/pdf`, `sample_size_${s.id}.pdf`).catch((e) => toast(e.message, 'error'))}>
                        <Download className="w-3 h-3" /> PDF
                      </Button>
                      {canEdit && (
                        <Button variant="ghost" size="sm" onClick={async () => { await apiFetch(`/sample-size/saved/${s.id}`, { method: 'DELETE' }); loadSaved(); }}>
                          <Trash2 className="w-3 h-3 text-red-500" />
                        </Button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      {/* Effect Size Helper Modal */}
      <Modal open={esModal} onClose={() => setEsModal(false)} title="Effect Size Calculator (Means & SDs)">
        <div className="space-y-3">
          <div>
            <FieldLabel>Design</FieldLabel>
            <Select value={esKind} onChange={(e) => { setEsKind(e.target.value as any); setEsOutput(null); }}>
              <option value="two_groups">Two Independent Groups (Cohen's d)</option>
              <option value="paired">Paired Differences (Cohen's dz)</option>
              <option value="anova">Multiple Groups / ANOVA (Cohen's f)</option>
            </Select>
          </div>
          {esKind === 'two_groups' && (
            <div className="grid grid-cols-2 gap-3">
              <div><FieldLabel>Mean 1</FieldLabel><Input value={esInputs.mean1} onChange={(e) => setEsInputs({ ...esInputs, mean1: e.target.value })} /></div>
              <div><FieldLabel>Mean 2</FieldLabel><Input value={esInputs.mean2} onChange={(e) => setEsInputs({ ...esInputs, mean2: e.target.value })} /></div>
              <div><FieldLabel>SD 1</FieldLabel><Input value={esInputs.sd1} onChange={(e) => setEsInputs({ ...esInputs, sd1: e.target.value })} /></div>
              <div><FieldLabel>SD 2</FieldLabel><Input value={esInputs.sd2} onChange={(e) => setEsInputs({ ...esInputs, sd2: e.target.value })} /></div>
            </div>
          )}
          {esKind === 'paired' && (
            <div className="grid grid-cols-2 gap-3">
              <div><FieldLabel>Mean Difference (Δμ)</FieldLabel><Input value={esInputs.mean_diff} onChange={(e) => setEsInputs({ ...esInputs, mean_diff: e.target.value })} /></div>
              <div><FieldLabel>SD of Differences (σ_d)</FieldLabel><Input value={esInputs.sd_diff} onChange={(e) => setEsInputs({ ...esInputs, sd_diff: e.target.value })} /></div>
            </div>
          )}
          {esKind === 'anova' && (
            <div className="space-y-3">
              <div><FieldLabel>Group Means (comma-separated)</FieldLabel><Input value={esInputs.group_means} onChange={(e) => setEsInputs({ ...esInputs, group_means: e.target.value })} /></div>
              <div><FieldLabel>Within-Group SD</FieldLabel><Input value={esInputs.sd_within} onChange={(e) => setEsInputs({ ...esInputs, sd_within: e.target.value })} /></div>
            </div>
          )}
          <Button onClick={handleComputeES} className="w-full">Compute Effect Size</Button>
          {esOutput && (
            <div className="p-3 rounded-lg bg-teal-50 dark:bg-teal-900/30 border border-teal-200 dark:border-teal-700 text-xs space-y-1.5">
              <div className="text-sm font-bold text-teal-900 dark:text-teal-200">{esOutput.metric} = {esOutput.value}</div>
              <div className="font-mono text-[11px]">{esOutput.formula}</div>
              <p className="text-slate-600 dark:text-slate-300">{esOutput.interpretation}</p>
              <Button size="sm" onClick={() => { setParams({ ...params, effect_size: esOutput.value }); setEsModal(false); toast('Effect size applied to calculator', 'success'); }}>
                Use {esOutput.value} in Calculator
              </Button>
            </div>
          )}
        </div>
      </Modal>
    </div>
  );
};
