import React, { useEffect, useState } from 'react';
import { ClipboardCheck, Download, RefreshCw } from 'lucide-react';
import { apiDownload, apiFetch } from '../api';
import { useApp } from '../context/AppContext';
import { Badge, Button, Card, Input } from '../components/ui';

export const AuditTrailPage: React.FC = () => {
  const { activeProject, user, toast, dataVersion } = useApp();
  const [logs, setLogs] = useState<any[]>([]);
  const [filter, setFilter] = useState('');

  const load = async () => {
    try {
      const qs = new URLSearchParams();
      if (activeProject) qs.set('project_id', String(activeProject.id));
      if (filter.trim()) qs.set('action', filter.trim());
      const rows = await apiFetch<any[]>(`/audit?${qs.toString()}`);
      setLogs(rows);
    } catch (err: any) {
      toast(err.message, 'error');
    }
  };

  useEffect(() => {
    load();
  }, [activeProject?.id, dataVersion]);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-navy-900 dark:text-white">ALCOA+ Audit Trail</h1>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            Append-only record of user actions, data updates, randomization runs, dose safety checks, amendments, and unblinding events.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Input
            className="w-48 py-1.5 text-xs"
            placeholder="Filter action (e.g. UNBLIND)"
            value={filter}
            onChange={(e) => setFilter(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && load()}
          />
          <Button variant="outline" size="sm" onClick={load}>
            <RefreshCw className="w-3.5 h-3.5" /> Refresh
          </Button>
          {(user?.role === 'PI' || user?.role === 'Researcher') && (
            <>
              <Button variant="outline" size="sm" onClick={() => apiDownload(`/reports/audit/xlsx${activeProject ? `?project_id=${activeProject.id}` : ''}`, 'audit_trail.xlsx').catch((e) => toast(e.message, 'error'))}>
                <Download className="w-3.5 h-3.5" /> Excel
              </Button>
              <Button variant="outline" size="sm" onClick={() => apiDownload(`/reports/audit/csv${activeProject ? `?project_id=${activeProject.id}` : ''}`, 'audit_trail.csv')}>
                <Download className="w-3.5 h-3.5" /> CSV
              </Button>
            </>
          )}
        </div>
      </div>

      <Card title={`Recorded Events (${logs.length})`} subtitle="System records cannot be altered or deleted through the UI">
        <div className="overflow-x-auto">
          <table className="w-full text-xs">
            <thead>
              <tr className="text-left border-b border-slate-200 dark:border-navy-700 text-slate-500">
                <th className="py-2 pr-3">Timestamp (UTC)</th>
                <th className="py-2 pr-3">User (Role)</th>
                <th className="py-2 pr-3">Action</th>
                <th className="py-2 pr-3">Entity</th>
                <th className="py-2">Details</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-navy-800">
              {logs.map((l) => (
                <tr key={l.id}>
                  <td className="py-2 pr-3 font-mono text-[11px] whitespace-nowrap">{l.timestamp.slice(0, 19).replace('T', ' ')}</td>
                  <td className="py-2 pr-3">
                    <div className="font-medium">{l.user_name}</div>
                    <div className="text-[10px] text-slate-400">{l.user_role}</div>
                  </td>
                  <td className="py-2 pr-3">
                    <Badge tone={l.action.includes('UNBLIND') ? 'red' : l.action.includes('AMEND') ? 'amber' : 'teal'}>
                      {l.action}
                    </Badge>
                  </td>
                  <td className="py-2 pr-3">{l.entity_type} {l.entity_id ? `#${l.entity_id}` : ''}</td>
                  <td className="py-2 font-mono text-[11px] text-slate-500 max-w-md truncate">{JSON.stringify(l.details)}</td>
                </tr>
              ))}
              {logs.length === 0 && (
                <tr>
                  <td colSpan={5} className="py-8 text-center text-slate-400">
                    <ClipboardCheck className="w-5 h-5 mx-auto mb-1 opacity-50" />
                    No audit entries matched.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
};
