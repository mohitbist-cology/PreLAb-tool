import React, { useState } from 'react';
import {
  Activity,
  BarChart3,
  ClipboardCheck,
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
  Users,
  X,
} from 'lucide-react';
import { useApp } from '../context/AppContext';
import { NavRoute } from '../types';
import { Badge } from './ui';

const NAV_ITEMS: { id: NavRoute; label: string; icon: React.ComponentType<{ className?: string }> }[] = [
  { id: 'overview', label: 'Overview', icon: LayoutDashboard },
  { id: 'projects', label: 'Research Projects', icon: FolderKanban },
  { id: 'sample-size', label: 'Sample Size & Power', icon: BarChart3 },
  { id: 'subjects', label: 'Subject Manager', icon: Users },
  { id: 'weights', label: 'Body Weights', icon: Scale },
  { id: 'randomization', label: 'Randomization & Blinding', icon: Shuffle },
  { id: 'dosing', label: 'Extract Dose Calculator', icon: FlaskConical },
  { id: 'behavior', label: 'Behavioral Arena', icon: Timer },
  { id: 'reports', label: 'Reports & Exports', icon: FileText },
  { id: 'audit', label: 'Audit Trail', icon: ClipboardCheck },
  { id: 'settings', label: 'Settings', icon: Settings },
];

const MOBILE_TABS: { id: NavRoute; label: string; icon: React.ComponentType<{ className?: string }> }[] = [
  { id: 'overview', label: 'Home', icon: LayoutDashboard },
  { id: 'sample-size', label: 'Power', icon: BarChart3 },
  { id: 'subjects', label: 'Animals', icon: Users },
  { id: 'dosing', label: 'Dose', icon: FlaskConical },
  { id: 'behavior', label: 'Arena', icon: Timer },
];

export const Layout: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const { user, logout, route, setRoute, projects, activeProject, setActiveProjectId, darkMode, toggleDarkMode } = useApp();
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);

  const navContent = (
    <div className="flex flex-col h-full bg-navy-900 text-slate-200 border-r border-navy-800">
      {/* Brand */}
      <div className="h-16 px-4 flex items-center justify-between border-b border-navy-800">
        <div className="flex items-center gap-2.5 overflow-hidden">
          <div className="w-8 h-8 rounded-lg bg-teal-600 flex items-center justify-center shrink-0 shadow">
            <Activity className="w-4.5 h-4.5 text-white" />
          </div>
          {!collapsed && (
            <div className="min-w-0">
              <div className="text-sm font-bold tracking-tight text-white truncate">PreLab Toolkit</div>
              <div className="text-[10px] text-teal-300/90 truncate">PRMS Research Suite</div>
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
        {NAV_ITEMS.map((item) => {
          const Icon = item.icon;
          const active = route === item.id;
          return (
            <button
              key={item.id}
              onClick={() => {
                setRoute(item.id);
                setMobileOpen(false);
              }}
              title={collapsed ? item.label : undefined}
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
            </div>
          </div>

          <div className="flex items-center gap-1.5 sm:gap-2 shrink-0">
            {user?.role === 'Observer' && (
              <Badge tone="teal" className="hidden sm:inline-flex">
                Blinded View Active
              </Badge>
            )}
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
          <div className="max-w-[1440px] mx-auto">{children}</div>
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
