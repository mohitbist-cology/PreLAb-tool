import React, { useEffect } from 'react';
import { apiFetch } from './api';
import { AppProvider, useApp } from './context/AppContext';
import { Layout } from './components/Layout';
import { AuthPage } from './pages/AuthPage';
import { OverviewPage } from './pages/OverviewPage';
import { ProjectsPage } from './pages/ProjectsPage';
import { GroupsAnimalsPage } from './pages/GroupsAnimalsPage';
import { BodyWeightsPage } from './pages/BodyWeightsPage';
import { EvaluationParametersPage } from './pages/EvaluationParametersPage';
import { SexIdentifierPage } from './pages/SexIdentifierPage';
import { RandomizationPage } from './pages/RandomizationPage';
import { DoseCalculatorPage } from './pages/DoseCalculatorPage';
import { BehavioralArenaPage } from './pages/BehavioralArenaPage';
import { ReportsPage } from './pages/ReportsPage';
import { AuditTrailPage } from './pages/AuditTrailPage';
import { SettingsPage } from './pages/SettingsPage';

const AppShell: React.FC = () => {
  const { user, authLoading, route, refreshProjects, refreshPendingInvites, setActiveProjectId, setRoute, toast } = useApp();

  // If an already-signed-in user opens an ?invite=<token> link, accept & link immediately
  useEffect(() => {
    if (!user) return;
    const params = new URLSearchParams(window.location.search);
    const tok = params.get('invite');
    if (!tok) return;
    const cleanUrl = () => {
      const u = new URL(window.location.href);
      u.searchParams.delete('invite');
      window.history.replaceState({}, '', u.pathname + u.search);
    };
    apiFetch<{ project_id: number }>(`/sharing/invite-link/${encodeURIComponent(tok)}/accept`, { method: 'POST' })
      .then(async (res) => {
        cleanUrl();
        await Promise.all([refreshProjects(), refreshPendingInvites()]);
        setActiveProjectId(res.project_id);
        setRoute('projects');
        toast('Invitation accepted! Project linked to your workspace.', 'success');
      })
      .catch((err: any) => {
        cleanUrl();
        toast(err?.message || 'Could not accept invitation link.', 'error');
      });
  }, [user?.id]);

  if (authLoading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-slate-50 dark:bg-navy-950 text-sm text-slate-500">
        Loading PreLab Toolkit…
      </div>
    );
  }

  if (!user) return <AuthPage />;

  const pages: Record<string, React.ReactNode> = {
    overview: <OverviewPage />,
    projects: <ProjectsPage />,
    subjects: <GroupsAnimalsPage />,
    weights: <BodyWeightsPage />,
    evaluations: <EvaluationParametersPage />,
    'sex-id': <SexIdentifierPage />,
    randomization: <RandomizationPage />,
    dosing: <DoseCalculatorPage />,
    behavior: <BehavioralArenaPage />,
    reports: <ReportsPage />,
    audit: <AuditTrailPage />,
    settings: <SettingsPage />,
  };

  return <Layout>{pages[route] || <OverviewPage />}</Layout>;
};

export default function App() {
  return (
    <AppProvider>
      <AppShell />
    </AppProvider>
  );
}
