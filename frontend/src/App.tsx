import React from 'react';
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
  const { user, authLoading, route } = useApp();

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
