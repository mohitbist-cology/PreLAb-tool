import React, { useEffect, useMemo, useState } from 'react';
import {
  Activity,
  Bell,
  Camera,
  ClipboardCheck,
  Eye,
  FileText,
  FlaskConical,
  FolderKanban,
  LayoutDashboard,
  LogOut,
  Menu,
  Moon,
  PanelLeftClose,
  PanelLeftOpen,
  Scale,
  Settings,
  Shuffle,
  Sun,
  Timer,
  Undo2,
  Users,
  X,
} from 'lucide-react';
import { useApp } from '../context/AppContext';
import { NavRoute } from '../types';
import { Badge, PreLabLogo } from './ui';

const DISEASE_TAB_LABELS: Record<string, string> = {
  t2dm: 'T2DM Parameters',
  masld: 'MASLD Parameters',
  liver_fibrosis: 'Fibrosis Parameters',
  pcos: 'PCOS Parameters',
  parkinsons: "Parkinson's Data",
  stress_neuro: 'Stress Parameters',
  ibs: 'IBS-D Parameters',
  psoriasis: 'Psoriasis Data',
  wound_healing: 'Wound Parameters',
  toxicity_oecd: 'Toxicity Parameters',
  alzheimers: "Alzheimer's Data",
  arthritis: 'Arthritis Data',
  nephrotoxicity: 'Renal Parameters',
  peptic_ulcer: 'Ulcer Parameters',
  hypertension: 'BP Parameters',
};

const BASE_NAV_ITEMS: { id: NavRoute; label: string; icon: React.ComponentType<{ className?: string }> }[] = [
  { id: 'overview', label: 'Overview', icon: LayoutDashboard },
  { id: 'projects', label: 'Research Projects', icon: FolderKanban },
  { id: 'subjects', label: 'Groups & Animals', icon: Users },
  { id: 'weights', label: 'Body Weights', icon: Scale },
  { id: 'sex-id', label: 'AI-Assisted Sex Identification', icon: Camera },
  { id: 'randomization', label: 'Randomization & Blinding', icon: Shuffle },
  { id: 'dosing', label: 'Dose Calculator', icon: FlaskConical },
  { id: 'behavior', label: 'Behavioral Arena', icon: Timer },
  { id: 'reports', label: 'Reports & Exports', icon: FileText },
  { id: 'audit', label: 'Audit Trail', icon: ClipboardCheck },
  { id: 'settings', label: 'Settings', icon: Settings },
];

const MOBILE_TABS: { id: NavRoute; label: string; icon: React.ComponentType<{ className?: string }> }[] = [
  { id: 'overview', label: 'Home', icon: LayoutDashboard },
  { id: 'subjects', label: 'Groups', icon: Users },
  { id: 'weights', label: 'Weights', icon: Scale },
  { id: 'dosing', label: 'Dose', icon: FlaskConical },
  { id: 'behavior', label: 'Arena', icon: Timer },
];

export const Layout: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const {
    user,
    logout,
    route,
    setRoute,
    projects,
    activeProject,
    setActiveProjectId,
    pendingInvites,
    darkMode,
    toggleDarkMode,
    undoState,
    undoSecondsLeft,
    undoBusy,
    localUndoLabel,
    triggerUndo,
  } = useApp();
  const serverUndoActive = undoState.available && undoSecondsLeft > 0;
  const canUndo = Boolean(localUndoLabel || serverUndoActive);
  const undoTooltip = localUndoLabel
    ? `Undo: ${localUndoLabel} (Ctrl+Z)`
    : serverUndoActive && undoState.entry
    ? `Undo: ${undoState.entry.label} (${undoSecondsLeft}s left • Ctrl+Z)`
    : 'Undo disabled (available for 1 min after an action; resets on login/close)';
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);

  const hasEvalTab = Boolean(
    activeProject &&
      ((activeProject.evaluation_parameters_json && activeProject.evaluation_parameters_json.length > 0) ||
        activeProject.detected_disease)
  );

  const navItems = useMemo(() => {
    if (!hasEvalTab || !activeProject) return BASE_NAV_ITEMS;
    const label =
      (activeProject.detected_disease && DISEASE_TAB_LABELS[activeProject.detected_disease]) ||
      'Evaluation Data';
    const evalItem = { id: 'evaluations' as NavRoute, label, icon: Activity };
    const idx = BASE_NAV_ITEMS.findIndex((i) => i.id === 'weights');
    return [...BASE_NAV_ITEMS.slice(0, idx + 1), evalItem, ...BASE_NAV_ITEMS.slice(idx + 1)];
  }, [hasEvalTab, activeProject?.detected_disease]);

  useEffect(() => {
    if (route === 'evaluations' && !hasEvalTab) {
      setRoute('overview');
    }
  }, [route, hasEvalTab]);

  const navContent = (
    <div className="flex flex-col h-full bg-navy-900 text-slate-200 border-r border-navy-800">
      {/* Brand */}
      <div className="min-h-16 py-2.5 px-3.5 flex items-center justify-between gap-2 border-b border-navy-800">
        <div className="flex items-center gap-2.5 overflow-hidden min-w-0">
          <PreLabLogo className="w-9 h-9 shadow" />
          {!collapsed && (
            <div className="min-w-0">
              <div className="text-sm font-bold tracking-tight text-white leading-tight truncate">PreLab Toolkit</div>
              <div className="text-[10px] text-teal-300/90 leading-tight mt-0.5">Preclinical Research Management System</div>
            </div>
          )}
        </div>
        <button
          onClick={() => setCollapsed((c) => !c)}
          className="hidden lg:inline-flex p-1.5 rounded-md text-slate-400 hover:text-white hover:bg-navy-800"
          title={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
        >
          {collapsed ? <PanelLeftOpen className="w-4 h-4" /> : <PanelLeftClose className="w-4 h-4" />}
        </button>
        <button
          onClick={() => setMobileOpen(false)}
          className="lg:hidden p-1.5 rounded-md text-slate-400 hover:text-white"
        >
          <X className="w-4 h-4" />
        </button>
      </div>

      {/* Navigation */}
      <nav className="flex-1 overflow-y-auto py-3 px-2 space-y-1">
        {navItems.map((item) => {
          const Icon = item.icon;
          const active = route === item.id;
          return (
            <button
              key={item.id}
              onClick={() => {
                setRoute(item.id);
                setMobileOpen(false);
              }}
              title={item.label}
              className={`w-full flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm font-medium transition-colors ${
                active
                  ? 'bg-teal-700 text-white shadow-sm'
                  : 'text-slate-300 hover:text-white hover:bg-navy-800/80'
              }`}
            >
              <Icon className="w-4 h-4 shrink-0" />
              {!collapsed && <span className="truncate">{item.label}</span>}
            </button>
          );
        })}
      </nav>

      {/* User Card */}
      <div className="p-3 border-t border-navy-800">
        {!collapsed && user && (
          <div className="mb-2 px-2">
            <div className="text-xs font-semibold text-white truncate">{user.full_name}</div>
            <div className="flex items-center justify-between mt-1">
              <span className="text-[11px] text-slate-400 truncate">{user.email}</span>
              <span className="text-[10px] px-1.5 py-0.5 rounded bg-navy-800 text-teal-300 font-semibold">{user.role}</span>
            </div>
          </div>
        )}
        <button
          onClick={logout}
          className="w-full flex items-center justify-center gap-2 px-3 py-2 rounded-lg text-xs font-medium text-slate-300 hover:text-white hover:bg-navy-800 transition-colors"
        >
          <LogOut className="w-3.5 h-3.5" />
          {!collapsed && <span>Sign Out</span>}
        </button>
      </div>
    </div>
  );

  return (
    <div className="flex h-screen overflow-hidden bg-slate-50 dark:bg-navy-950">
      {/* Desktop Sidebar */}
      <aside className={`hidden lg:block shrink-0 transition-all duration-200 ${collapsed ? 'w-[68px]' : 'w-64'} no-print`}>
        {navContent}
      </aside>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 lg:hidden flex no-print">
          <div className="fixed inset-0 bg-slate-900/60" onClick={() => setMobileOpen(false)} />
          <div className="relative w-64 max-w-[80vw] h-full">{navContent}</div>
        </div>
      )}

      {/* Main Content */}
      <div className="flex-1 flex flex-col min-w-0 overflow-hidden">
        {/* Topbar */}
        <header className="h-14 sm:h-16 shrink-0 bg-white dark:bg-navy-900 border-b border-slate-200 dark:border-navy-800 px-3 sm:px-4 lg:px-6 flex items-center justify-between gap-2 sm:gap-3 no-print">
          <div className="flex items-center gap-2 sm:gap-3 min-w-0 flex-1">
            <button
              onClick={() => setMobileOpen(true)}
              className="lg:hidden p-2 rounded-lg text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-navy-800 shrink-0"
              aria-label="Open menu"
            >
              <Menu className="w-5 h-5" />
            </button>
            <div className="flex items-center gap-2 min-w-0 flex-1">
              <span className="hidden sm:inline text-xs font-medium text-slate-500 dark:text-slate-400 shrink-0">Active Study:</span>
              {projects.length > 0 ? (
                <select
                  value={activeProject?.id ?? ''}
                  onChange={(e) => setActiveProjectId(Number(e.target.value))}
                  className="w-full max-w-full sm:max-w-[380px] truncate rounded-lg border border-slate-200 dark:border-navy-700 bg-slate-50 dark:bg-navy-950 px-2.5 py-1.5 text-xs font-medium text-navy-900 dark:text-slate-100 focus:outline-none focus:ring-2 focus:ring-teal-600/30"
                >
                  {projects.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.title}
                      {p.is_shared ? ` [Shared • ${p.access_level === 'edit' ? 'Edit' : 'View Only'}]` : ''}
                    </option>
                  ))}
                </select>
              ) : (
                <span className="text-xs text-slate-400 truncate">No project selected</span>
              )}
              {activeProject?.is_demo && (
                <Badge tone="amber" className="hidden md:inline-flex shrink-0">
                  SIMULATED DEMO
                </Badge>
              )}
              {activeProject?.is_shared && (
                <Badge tone={activeProject.access_level === 'edit' ? 'teal' : 'amber'} className="hidden xl:inline-flex shrink-0">
                  Shared · {activeProject.access_level === 'edit' ? 'Edit' : 'View Only'}
                </Badge>
              )}
            </div>
          </div>

          <div className="flex items-center gap-1.5 sm:gap-2 shrink-0">
            {pendingInvites.length > 0 && (
              <button
                type="button"
                onClick={() => setRoute('projects')}
                className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-xs font-semibold bg-teal-600 text-white hover:bg-teal-700 shadow-sm transition-colors"
                title="View pending project sharing invitations"
              >
                <Bell className="w-3.5 h-3.5" />
                <span className="hidden sm:inline">Invite{pendingInvites.length > 1 ? 's' : ''}</span>
                <span className="inline-flex items-center justify-center min-w-[16px] h-4 px-1 rounded-full bg-white/25 text-[10px]">
                  {pendingInvites.length}
                </span>
              </button>
            )}
            {user?.role === 'Observer' && (
              <Badge tone="teal" className="hidden sm:inline-flex">
                Blinded View Active
              </Badge>
            )}
            <button
              type="button"
              onClick={triggerUndo}
              disabled={!canUndo || undoBusy}
              title={undoTooltip}
              aria-label={undoTooltip}
              className={`inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-xs font-medium border transition-colors ${
                canUndo && !undoBusy
                  ? 'border-teal-300 dark:border-teal-700 bg-teal-50 dark:bg-teal-900/30 text-teal-800 dark:text-teal-200 hover:bg-teal-100 dark:hover:bg-teal-900/50 cursor-pointer'
                  : 'border-slate-200 dark:border-navy-700 bg-slate-50 dark:bg-navy-950 text-slate-400 dark:text-slate-500 cursor-not-allowed opacity-70'
              }`}
            >
              <Undo2 className={`w-3.5 h-3.5 shrink-0 ${undoBusy ? 'animate-spin' : ''}`} />
              <span className="hidden sm:inline">{undoBusy ? 'Undoing...' : 'Undo'}</span>
              {canUndo && !localUndoLabel && undoSecondsLeft > 0 && (
                <span className="inline-flex items-center justify-center min-w-[26px] h-4 px-1 rounded-full bg-teal-600 text-white text-[10px] font-semibold tabular-nums">
                  {undoSecondsLeft}s
                </span>
              )}
            </button>
            <button
              onClick={toggleDarkMode}
              className="p-2 rounded-lg text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-navy-800"
              title="Toggle light/dark theme"
              aria-label="Toggle theme"
            >
              {darkMode ? <Sun className="w-4 h-4" /> : <Moon className="w-4 h-4" />}
            </button>
          </div>
        </header>

        {/* Scrollable page body */}
        <main className="flex-1 overflow-y-auto p-3 sm:p-4 lg:p-6 pb-20 lg:pb-6">
          <div className="max-w-[1440px] mx-auto">
            {activeProject?.is_shared && activeProject.access_level === 'view' && (
              <div className="mb-4 flex items-center gap-2 px-3.5 py-2.5 rounded-xl bg-amber-50 dark:bg-amber-900/20 border border-amber-200 dark:border-amber-700/60 text-amber-900 dark:text-amber-200 text-xs">
                <Eye className="w-4 h-4 shrink-0 text-amber-600 dark:text-amber-400" />
                <span>
                  <strong>View-Only Shared Study</strong> — Shared by{' '}
                  <strong>{activeProject.owner_name || activeProject.researcher_name || 'Researcher'}</strong>.
                  You can inspect all progress, charts, audit logs &amp; download Excel/PDF reports, while edits &amp; deletes are disabled.
                </span>
              </div>
            )}
            {children}
          </div>
        </main>

        {/* Bottom Mobile Quick Navigation */}
        <nav className="lg:hidden fixed bottom-0 inset-x-0 z-30 bg-white/95 dark:bg-navy-900/95 backdrop-blur border-t border-slate-200 dark:border-navy-800 grid grid-cols-5 safe-pb no-print">
          {MOBILE_TABS.map((tab) => {
            const Icon = tab.icon;
            const active = route === tab.id;
            return (
              <button
                key={tab.id}
                onClick={() => setRoute(tab.id)}
                className={`flex flex-col items-center justify-center py-2 px-1 text-[10px] font-medium transition-colors ${
                  active ? 'text-teal-700 dark:text-teal-400' : 'text-slate-500 dark:text-slate-400'
                }`}
              >
                <Icon className={`w-4.5 h-4.5 mb-0.5 ${active ? 'stroke-[2.4]' : ''}`} />
                <span>{tab.label}</span>
              </button>
            );
          })}
        </nav>
      </div>
    </div>
  );
};
