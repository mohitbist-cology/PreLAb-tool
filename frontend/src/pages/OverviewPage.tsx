import React, { useEffect, useState } from 'react';
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  Circle,
  Download,
  FlaskConical,
  FolderKanban,
  Shuffle,
  Timer,
  Users,
} from 'lucide-react';
import { Bar, BarChart, CartesianGrid, Cell, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { apiDownload, apiFetch } from '../api';
import { useApp } from '../context/AppContext';
import { DashboardOverview } from '../types';
import { Badge, Button, Card, MetricCard } from '../components/ui';

export const OverviewPage: React.FC = () => {
  const { activeProject, setRoute, toast, dataVersion } = useApp();
  const [data, setData] = useState<DashboardOverview | null>(null);
  const [loading, setLoading] = useState(true);

  const load = async () => {
    setLoading(true);
    try {
      const q = activeProject ? `?project_id=${activeProject.id}` : '';
      const res = await apiFetch<DashboardOverview>(`/projects/dashboard/overview${q}`);
      setData(res);
    } catch (err: any) {
      toast(err.message, 'error');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, [activeProject?.id, dataVersion]);

  const toggleTask = async (projectId: number, taskId: number) => {
    try {
      await apiFetch(`/projects/${projectId}/tasks/${taskId}/toggle`, { method: 'PATCH' });
      load();
    } catch (err: any) {
      toast(err.message, 'error');
    }
  };

  const m = data?.metrics;

  return (
    <div className="space-y-6">
      {/* Header Banner */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-navy-900 dark:text-white">PreLab Toolkit Overview</h1>
          <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
            From Experimental Planning to Data Collection — unified study status across all modules.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {activeProject && (
            <Button
              variant="outline"
              size="sm"
              onClick={() => apiDownload(`/reports/project/${activeProject.id}/consolidated/xlsx`, `prelab_full_study_${activeProject.id}.xlsx`).catch((e) => toast(e.message, 'error'))}
            >
              <Download className="w-3.5 h-3.5" /> Export Full Excel
            </Button>
          )}
          <Button variant="outline" size="sm" onClick={() => setRoute('dosing')}>
            <FlaskConical className="w-3.5 h-3.5" /> Dose Calculator
          </Button>
          <Button size="sm" onClick={() => setRoute('behavior')}>
            <Timer className="w-3.5 h-3.5" /> Launch Arena
          </Button>
        </div>
      </div>

      {/* Demo Data Notice */}
      {activeProject?.is_demo && (
        <div className="flex items-center justify-between gap-3 p-3.5 rounded-xl bg-amber-50 border border-amber-200 text-amber-900 dark:bg-amber-900/20 dark:border-amber-700/60 dark:text-amber-200 text-xs">
          <div>
            <strong>[SIMULATED DEMO DATA]</strong> — You are viewing synthetic example records generated for platform evaluation. Create a new project under <strong>Research Projects</strong> for actual experimental studies.
          </div>
          <Button variant="outline" size="sm" onClick={() => setRoute('projects')}>
            Manage Projects
          </Button>
        </div>
      )}

      {/* Safety Alert Banner */}
      {(m?.dose_safety_alerts ?? 0) > 0 && (
        <div className="flex items-center justify-between gap-3 p-3.5 rounded-xl bg-red-50 border border-red-200 text-red-800 dark:bg-red-900/25 dark:border-red-700/60 dark:text-red-200 text-xs">
          <div className="flex items-center gap-2">
            <AlertTriangle className="w-4 h-4 shrink-0 text-red-600" />
            <span>
              <strong>{m?.dose_safety_alerts}</strong> dosing plan(s) currently exceed the configured maximum administration volume limit and are marked <strong>NOT APPROVED FOR ADMINISTRATION</strong>.
            </span>
          </div>
          <Button variant="danger" size="sm" onClick={() => setRoute('dosing')}>
            Review Doses
          </Button>
        </div>
      )}

      {/* KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-5 gap-4">
        <MetricCard
          label="Active Research Projects"
          value={loading ? '…' : m?.active_projects ?? 0}
          sublabel={`${m?.total_projects ?? 0} total registered`}
          icon={<FolderKanban className="w-4 h-4" />}
          accent="navy"
        />
        <MetricCard
          label="Registered Animals"
          value={loading ? '…' : m?.registered_animals ?? 0}
          sublabel={`${m?.active_animals ?? 0} active in study`}
          icon={<Users className="w-4 h-4" />}
          accent="teal"
        />
        <MetricCard
          label="Experimental Groups"
          value={loading ? '…' : m?.experimental_groups ?? 0}
          sublabel={`${m?.randomization_runs ?? 0} randomization run(s)`}
          icon={<Shuffle className="w-4 h-4" />}
          accent="navy"
        />
        <MetricCard
          label="Completed Behavioral Sessions"
          value={loading ? '…' : m?.completed_behavioral_sessions ?? 0}
          sublabel="Timestamped arena logs"
          icon={<Timer className="w-4 h-4" />}
          accent="teal"
        />
        <MetricCard
          label="Pending Tasks"
          value={loading ? '…' : m?.pending_tasks ?? 0}
          sublabel={`${m?.dose_safety_alerts ?? 0} dose safety flag(s)`}
          icon={<FlaskConical className="w-4 h-4" />}
          accent={(m?.dose_safety_alerts ?? 0) > 0 ? 'red' : 'amber'}
        />
      </div>

      {/* Charts + Tasks Grid */}
      <div className="grid grid-cols-1 xl:grid-cols-3 gap-6">
        <Card
          title="Group Enrollment vs. Target Sample Size"
          subtitle={activeProject ? activeProject.title : 'All projects'}
          className="xl:col-span-2"
        >
          {data?.group_distribution && data.group_distribution.length > 0 ? (
            <div className="h-72">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={data.group_distribution} margin={{ top: 10, right: 16, left: -10, bottom: 10 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#cbd5e1" opacity={0.4} />
                  <XAxis dataKey="code" tick={{ fontSize: 12 }} />
                  <YAxis allowDecimals={false} tick={{ fontSize: 12 }} />
                  <Tooltip />
                  <Legend wrapperStyle={{ fontSize: 12 }} />
                  <Bar dataKey="target" name="Target n" fill="#94a3b8" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="enrolled" name="Enrolled Active" radius={[4, 4, 0, 0]}>
                    {data.group_distribution.map((g, i) => (
                      <Cell key={i} fill={g.color || '#0f766e'} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <p className="text-xs text-slate-500 py-10 text-center">No experimental groups configured yet for this study.</p>
          )}
        </Card>

        <Card title="Pending Experimental Tasks" subtitle="Action items synced to the active study">
          {data?.pending_task_list && data.pending_task_list.length > 0 ? (
            <ul className="space-y-2.5">
              {data.pending_task_list.map((t) => (
                <li
                  key={t.id}
                  className="flex items-start gap-2.5 p-2.5 rounded-lg bg-slate-50 dark:bg-navy-950/60 border border-slate-200/80 dark:border-navy-800"
                >
                  <button
                    onClick={() => toggleTask(t.project_id, t.id)}
                    className="mt-0.5 text-slate-400 hover:text-teal-600"
                    title="Mark task complete"
                  >
                    {t.status === 'completed' ? (
                      <CheckCircle2 className="w-4 h-4 text-teal-600" />
                    ) : (
                      <Circle className="w-4 h-4" />
                    )}
                  </button>
                  <div className="min-w-0 flex-1">
                    <div className="text-xs font-medium text-slate-800 dark:text-slate-100 leading-snug">{t.title}</div>
                    <div className="flex items-center gap-2 mt-1">
                      <Badge tone="navy">{t.module}</Badge>
                      {t.due_date && <span className="text-[10px] text-slate-500">Due {t.due_date}</span>}
                    </div>
                  </div>
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-xs text-slate-500 py-8 text-center">No pending tasks. Everything is up to date.</p>
          )}
        </Card>
      </div>

      {/* Quick Module Workflow */}
      <Card title="Integrated Preclinical Workflow" subtitle="Jump straight into each linked research module">
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          {[
            { id: 'subjects', title: '1. Groups & Animals', desc: 'Organize experimental groups and add animals (sex, cage, weight) inside each group.' },
            { id: 'weights', title: '2. Body Weight Tracker', desc: 'Daily & weekly weigh-ins with trend charts and % change alerts.' },
            { id: 'dosing', title: '3. Dose Calculator', desc: 'Direct std dose × weight calculation, group plans & C₁V₁=C₂V₂ dilutions.' },
            { id: 'behavior', title: '4. Behavioral Arena', desc: 'Live multi-timer observation with long/wide scientific exports.' },
          ].map((card) => (
            <button
              key={card.id}
              onClick={() => setRoute(card.id as any)}
              className="text-left p-4 rounded-xl border border-slate-200 dark:border-navy-700 hover:border-teal-500 hover:shadow-md bg-slate-50/70 dark:bg-navy-950/50 transition-all group"
            >
              <div className="flex items-center justify-between">
                <span className="text-sm font-semibold text-navy-900 dark:text-white">{card.title}</span>
                <ArrowRight className="w-4 h-4 text-slate-400 group-hover:text-teal-600 transition-colors" />
              </div>
              <p className="text-xs text-slate-500 dark:text-slate-400 mt-1.5 leading-relaxed">{card.desc}</p>
            </button>
          ))}
        </div>
      </Card>
    </div>
  );
};
