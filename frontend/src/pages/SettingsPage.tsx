import React, { useEffect, useState } from 'react';
import { Moon, ShieldCheck, Sun } from 'lucide-react';
import { apiFetch } from '../api';
import { useApp } from '../context/AppContext';
import { Badge, Button, Card } from '../components/ui';

export const SettingsPage: React.FC = () => {
  const { user, darkMode, toggleDarkMode } = useApp();
  const [health, setHealth] = useState<any>(null);

  useEffect(() => {
    fetch('/health')
      .then((r) => r.json())
      .then(setHealth)
      .catch(() => null);
  }, []);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-bold text-navy-900 dark:text-white">Settings & System Information</h1>
        <p className="text-xs text-slate-500 dark:text-slate-400">Manage preferences, inspect active role permissions, and verify backend runtime status.</p>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        <Card title="Account & RBAC Profile">
          <div className="space-y-2.5 text-xs">
            <div className="flex justify-between"><span className="text-slate-500">Name</span><span className="font-semibold">{user?.full_name}</span></div>
            <div className="flex justify-between"><span className="text-slate-500">Email</span><span>{user?.email}</span></div>
            <div className="flex justify-between"><span className="text-slate-500">Role</span><Badge tone="teal">{user?.role}</Badge></div>
            <div className="flex justify-between"><span className="text-slate-500">Institution</span><span>{user?.institution || '—'}</span></div>
            <div className="flex justify-between"><span className="text-slate-500">Department</span><span>{user?.department || '—'}</span></div>
          </div>
          <div className="mt-4 pt-3 border-t border-slate-100 dark:border-navy-800 text-[11px] text-slate-500 space-y-1">
            <div><strong>PI:</strong> Full study access, project deletion, and password-gated unblinding.</div>
            <div><strong>Researcher:</strong> Create studies, manage subjects, run randomization, configure dosing.</div>
            <div><strong>Observer:</strong> Blinded view of animals/groups; behavioral logging & daily observations.</div>
          </div>
        </Card>

        <Card title="Appearance & Backend Status">
          <div className="space-y-4">
            <div className="flex items-center justify-between">
              <div>
                <div className="text-sm font-medium">Theme Mode</div>
                <div className="text-xs text-slate-500">Switch between clean laboratory light and dark mode.</div>
              </div>
              <Button variant="outline" size="sm" onClick={toggleDarkMode}>
                {darkMode ? <Sun className="w-4 h-4" /> : <Moon className="w-4 h-4" />}
                {darkMode ? 'Light' : 'Dark'}
              </Button>
            </div>
            <div className="pt-3 border-t border-slate-100 dark:border-navy-800 space-y-1.5 text-xs">
              <div className="flex justify-between"><span className="text-slate-500">Application</span><span className="font-semibold">{health?.application || 'PreLab Toolkit'} v{health?.version || '1.0.0'}</span></div>
              <div className="flex justify-between"><span className="text-slate-500">API Status</span><Badge tone={health?.status === 'ok' ? 'green' : 'red'}>{health?.status || 'Connecting…'}</Badge></div>
              <div className="flex justify-between"><span className="text-slate-500">Database Engine</span><span className="font-mono uppercase">{health?.database_dialect || '—'}</span></div>
            </div>
          </div>
        </Card>
      </div>

      <Card title="Research Integrity & Compliance Disclosure">
        <div className="flex items-start gap-3 text-xs text-slate-600 dark:text-slate-300 leading-relaxed">
          <ShieldCheck className="w-5 h-5 text-teal-600 shrink-0 mt-0.5" />
          <p>
            PreLab Toolkit is engineered around <strong>ALCOA+</strong> data integrity principles (Attributable, Legible, Contemporaneous, Original, Accurate, Complete, Consistent, Enduring, Available) using PBKDF2-HMAC-SHA256 + Fernet encryption for randomization master keys, append-only audit logging, and non-destructive behavioral event revisions. However, PreLab Toolkit does <strong>not</strong> claim formal GLP, 21 CFR Part 11, or regulatory certification without independent institutional computer-system validation (CSV).
          </p>
        </div>
      </Card>
    </div>
  );
};
