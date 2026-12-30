import React from 'react';
import { Database, Download, FileSpreadsheet, FileText, ShieldCheck } from 'lucide-react';
import { apiDownload } from '../api';
import { useApp } from '../context/AppContext';
import { Button, Card, EmptyState } from '../components/ui';

export const ReportsPage: React.FC = () => {
  const { activeProject, user, toast } = useApp();

  if (!activeProject) {
    return (
      <EmptyState
        icon={<FileText className="w-5 h-5" />}
        title="Select a project"
        description="Choose a research project to generate downloadable PDF reports, Excel workbooks, and backups."
      />
    );
  }

  const download = (path: string, fallback: string) =>
    apiDownload(path, fallback).catch((e) => toast(e.message, 'error'));

  const canAdmin = user?.role === 'PI' || user?.role === 'Researcher';

  const items = [
    {
      title: 'Full Study Excel Workbook (All Tabs)',
      desc: 'Single .xlsx file with sheets for Project Details, Groups, Animals, Body Weights, Dose Plans, and Behavioral Sessions.',
      icon: <FileSpreadsheet className="w-5 h-5 text-teal-700" />,
      action: () => download(`/reports/project/${activeProject.id}/consolidated/xlsx`, `prelab_full_study_${activeProject.id}.xlsx`),
      label: 'Download All Tabs (.xlsx)',
    },
    {
      title: 'Consolidated Study Report (PDF)',
      desc: 'Project overview, groups, enrollment summary, module counts, version stamp, and ALCOA+ integrity statement.',
      icon: <FileText className="w-5 h-5 text-teal-700" />,
      action: () => download(`/reports/project/${activeProject.id}/consolidated/pdf`, `study_report_${activeProject.id}.pdf`),
      label: 'Download PDF',
    },
    {
      title: 'Project & Groups (Excel)',
      desc: 'Styled Excel export of study metadata, IAEC reference, experimental groups, targets, and enrolled animal counts.',
      icon: <FileSpreadsheet className="w-5 h-5 text-navy-700" />,
      action: () => download(`/reports/project/${activeProject.id}/projects/xlsx`, `project_${activeProject.id}_groups.xlsx`),
      label: 'Download XLSX',
    },
    {
      title: 'Groups & Animals (Excel)',
      desc: 'Multi-sheet Excel workbook with all animal profiles (masked for Observers) and logged clinical observations.',
      icon: <FileSpreadsheet className="w-5 h-5 text-teal-700" />,
      action: () => download(`/reports/project/${activeProject.id}/subjects/xlsx`, `groups_animals_${activeProject.id}.xlsx`),
      label: 'Download XLSX',
    },
    {
      title: 'Daily / Weekly Body Weights (Excel)',
      desc: 'Excel workbook containing both the matrix table (by date, % change) and the full chronological weigh-in log.',
      icon: <FileSpreadsheet className="w-5 h-5 text-navy-700" />,
      action: () => download(`/reports/project/${activeProject.id}/weights/xlsx`, `body_weights_${activeProject.id}.xlsx`),
      label: 'Download XLSX',
    },
    {
      title: 'All Dose Plans & Animal Doses (Excel)',
      desc: 'Combined workbook of every group dose plan summary plus individual animal doses and safety ceiling status.',
      icon: <FileSpreadsheet className="w-5 h-5 text-teal-700" />,
      action: () => download(`/reports/project/${activeProject.id}/doses/xlsx`, `dose_plans_${activeProject.id}.xlsx`),
      label: 'Download XLSX',
    },
    {
      title: 'Animals & Body Weights Dataset (CSV)',
      desc: 'Full subject table including baseline & latest weights, cages, statuses, and blinded group codes for Observers.',
      icon: <FileSpreadsheet className="w-5 h-5 text-navy-700" />,
      action: () => download(`/reports/project/${activeProject.id}/subjects/csv`, `animals_${activeProject.id}.csv`),
      label: 'Download CSV',
    },
    {
      title: 'Behavioral Observations Workbook (Excel)',
      desc: 'Dual-sheet Excel export containing both Long (raw event timestamps) and Wide (statistical summary) formats.',
      icon: <FileSpreadsheet className="w-5 h-5 text-teal-700" />,
      action: () => download(`/behavior/project/${activeProject.id}/export/xlsx`, `behavioral_${activeProject.id}.xlsx`),
      label: 'Download XLSX',
    },
    {
      title: 'Behavioral Dataset — Wide CSV',
      desc: 'One row per session with per-parameter duration & frequency columns ready for R, SPSS, or Prism.',
      icon: <Download className="w-5 h-5 text-navy-700" />,
      action: () => download(`/behavior/project/${activeProject.id}/export/csv?format=wide`, `behavioral_wide_${activeProject.id}.csv`),
      label: 'Download CSV',
    },
    {
      title: 'Animal Import Template (Excel)',
      desc: 'Formatted Excel spreadsheet template for bulk uploading experimental animal records.',
      icon: <Download className="w-5 h-5 text-slate-600" />,
      action: () => download('/subjects/template/xlsx', 'prelab_animals_template.xlsx'),
      label: 'Download Template',
    },
    ...(canAdmin
      ? [
          {
            title: 'Immutable Audit Trail Report (Excel)',
            desc: 'Styled Excel export of timestamped creations, weight updates, dosing alerts, randomization runs, and unblinding events.',
            icon: <ShieldCheck className="w-5 h-5 text-teal-700" />,
            action: () => download(`/reports/audit/xlsx?project_id=${activeProject.id}`, 'audit_trail.xlsx'),
            label: 'Export Audit XLSX',
          },
          {
            title: 'Immutable Audit Trail Report (CSV)',
            desc: 'Complete timestamped log of creations, weight updates, dosing alerts, randomization runs, and unblinding events.',
            icon: <ShieldCheck className="w-5 h-5 text-slate-600" />,
            action: () => download(`/reports/audit/csv?project_id=${activeProject.id}`, 'audit_trail.csv'),
            label: 'Export Audit CSV',
          },
          {
            title: 'Full Study Backup (JSON)',
            desc: 'Portable JSON archive of project metadata, groups, subjects, calculations, dose plans, and behavioral logs.',
            icon: <Database className="w-5 h-5 text-navy-700" />,
            action: () => download(`/reports/project/${activeProject.id}/backup/json`, `backup_${activeProject.id}.json`),
            label: 'Download Backup',
          },
        ]
      : []),
  ];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-bold text-navy-900 dark:text-white">Reports & Exports</h1>
        <p className="text-xs text-slate-500 dark:text-slate-400">
          Generate documentation, datasets, and backups for <strong>{activeProject.title}</strong>.
        </p>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
        {items.map((item) => (
          <Card key={item.title} className="flex flex-col justify-between">
            <div>
              <div className="w-10 h-10 rounded-lg bg-slate-100 dark:bg-navy-800 flex items-center justify-center mb-3">
                {item.icon}
              </div>
              <h3 className="text-sm font-semibold text-navy-900 dark:text-white">{item.title}</h3>
              <p className="text-xs text-slate-500 dark:text-slate-400 mt-1 leading-relaxed">{item.desc}</p>
            </div>
            <Button variant="outline" size="sm" className="mt-4 w-full" onClick={item.action}>
              <Download className="w-3.5 h-3.5" /> {item.label}
            </Button>
          </Card>
        ))}
      </div>

      <Card title="Module-Specific Documents">
        <p className="text-xs text-slate-600 dark:text-slate-300 leading-relaxed">
          Individual <strong>Blinded Cage Cards PDF</strong>, <strong>Encrypted Master Keys</strong>, and <strong>Daily Dosing Worksheets (PDF & Excel)</strong> are also downloadable directly inside their respective modules so they reflect exact live parameters and safety status.
        </p>
      </Card>
    </div>
  );
};
