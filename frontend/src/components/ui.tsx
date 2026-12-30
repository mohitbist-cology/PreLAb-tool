import React from 'react';
import { X } from 'lucide-react';

export const PreLabLogo: React.FC<{ className?: string }> = ({ className = 'w-8 h-8' }) => (
  <svg
    viewBox="0 0 1024 1024"
    role="img"
    aria-label="PreLab Toolkit logo"
    className={`shrink-0 rounded-lg ${className}`}
  >
    <rect width="1024" height="1024" rx="180" fill="#0F5C63" />
    <g fill="#FFFFFF">
      <circle cx="292" cy="300" r="156" />
      <circle cx="732" cy="300" r="156" />
    </g>
    <g fill="#F4A9B4">
      <circle cx="292" cy="300" r="100" />
      <circle cx="732" cy="300" r="100" />
    </g>
    <path fill="#FFFFFF" stroke="#0F5C63" strokeWidth="14" d="M512 250C702 250 796 390 764 525C732 660 632 730 568 828C542 868 482 868 456 828C392 730 292 660 260 525C228 390 322 250 512 250Z" />
    <g fill="#C8203F">
      <ellipse cx="390" cy="505" rx="42" ry="50" />
      <ellipse cx="634" cy="505" rx="42" ry="50" />
    </g>
    <g fill="#FFFFFF">
      <circle cx="404" cy="486" r="14" />
      <circle cx="648" cy="486" r="14" />
    </g>
    <ellipse cx="512" cy="818" rx="52" ry="36" fill="#E9798C" />
    <g fill="none" stroke="#9CC9CC" strokeWidth="12" strokeLinecap="round">
      <path d="M432 740Q300 690 150 690M434 772Q300 745 165 778M592 740Q724 690 874 690M590 772Q724 745 859 728" />
    </g>
    <circle cx="826" cy="842" r="126" fill="#FFB52E" stroke="#0F5C63" strokeWidth="16" />
    <path fill="none" stroke="#10363A" strokeWidth="18" strokeLinecap="round" strokeLinejoin="round" d="M796 774H856M806 774V824L766 894Q758 912 778 912H874Q894 912 886 894L846 824V774M786 862H866" />
  </svg>
);

export const Card: React.FC<{
  children: React.ReactNode;
  className?: string;
  title?: string;
  subtitle?: string;
  actions?: React.ReactNode;
}> = ({ children, className = '', title, subtitle, actions }) => (
  <div
    className={`bg-white dark:bg-navy-900 border border-slate-200 dark:border-navy-700/80 rounded-xl shadow-sm min-w-0 ${className}`}
  >
    {(title || actions) && (
      <div className="px-4 sm:px-5 py-3.5 border-b border-slate-100 dark:border-navy-800 flex flex-col sm:flex-row sm:items-start sm:justify-between gap-2.5 sm:gap-3">
        <div className="min-w-0">
          {title && <h3 className="text-sm font-semibold text-navy-900 dark:text-slate-100 break-words">{title}</h3>}
          {subtitle && <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5 break-words">{subtitle}</p>}
        </div>
        {actions && <div className="flex flex-wrap items-center gap-2 shrink-0">{actions}</div>}
      </div>
    )}
    <div className="p-4 sm:p-5">{children}</div>
  </div>
);

export const Button: React.FC<
  React.ButtonHTMLAttributes<HTMLButtonElement> & {
    variant?: 'primary' | 'secondary' | 'outline' | 'danger' | 'ghost';
    size?: 'sm' | 'md' | 'lg';
  }
> = ({ variant = 'primary', size = 'md', className = '', ...props }) => {
  const variants = {
    primary: 'bg-teal-700 hover:bg-teal-800 text-white border-transparent shadow-sm',
    secondary: 'bg-navy-800 hover:bg-navy-900 text-white border-transparent shadow-sm dark:bg-navy-700 dark:hover:bg-navy-600',
    outline: 'bg-white hover:bg-slate-50 text-slate-700 border-slate-300 dark:bg-navy-900 dark:text-slate-200 dark:border-navy-600 dark:hover:bg-navy-800',
    danger: 'bg-red-600 hover:bg-red-700 text-white border-transparent shadow-sm',
    ghost: 'bg-transparent hover:bg-slate-100 text-slate-600 border-transparent dark:text-slate-300 dark:hover:bg-navy-800',
  };
  const sizes = {
    sm: 'px-2.5 py-1.5 text-xs',
    md: 'px-3.5 py-2 text-sm',
    lg: 'px-5 py-2.5 text-sm',
  };
  return (
    <button
      {...props}
      className={`inline-flex items-center justify-center gap-1.5 font-medium rounded-lg border transition-colors disabled:opacity-50 disabled:cursor-not-allowed ${variants[variant]} ${sizes[size]} ${className}`}
    />
  );
};

export const FieldLabel: React.FC<{ children: React.ReactNode; htmlFor?: string; required?: boolean }> = ({
  children,
  htmlFor,
  required,
}) => (
  <label
    htmlFor={htmlFor}
    className="block text-xs font-medium text-slate-700 dark:text-slate-300 mb-1"
  >
    {children}
    {required && <span className="text-red-500 ml-0.5">*</span>}
  </label>
);

export const Input: React.FC<React.InputHTMLAttributes<HTMLInputElement>> = ({ className = '', ...props }) => (
  <input
    {...props}
    className={`w-full rounded-lg border border-slate-300 dark:border-navy-600 bg-white dark:bg-navy-950 px-3 py-2 text-sm text-slate-900 dark:text-slate-100 placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-teal-600/40 focus:border-teal-600 ${className}`}
  />
);

export const Select: React.FC<React.SelectHTMLAttributes<HTMLSelectElement>> = ({ className = '', ...props }) => (
  <select
    {...props}
    className={`w-full rounded-lg border border-slate-300 dark:border-navy-600 bg-white dark:bg-navy-950 px-3 py-2 text-sm text-slate-900 dark:text-slate-100 focus:outline-none focus:ring-2 focus:ring-teal-600/40 focus:border-teal-600 ${className}`}
  />
);

export const Textarea: React.FC<React.TextareaHTMLAttributes<HTMLTextAreaElement>> = ({ className = '', ...props }) => (
  <textarea
    {...props}
    className={`w-full rounded-lg border border-slate-300 dark:border-navy-600 bg-white dark:bg-navy-950 px-3 py-2 text-sm text-slate-900 dark:text-slate-100 placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-teal-600/40 focus:border-teal-600 ${className}`}
  />
);

export const Badge: React.FC<{
  children: React.ReactNode;
  tone?: 'neutral' | 'teal' | 'navy' | 'amber' | 'red' | 'green';
  className?: string;
}> = ({ children, tone = 'neutral', className = '' }) => {
  const tones = {
    neutral: 'bg-slate-100 text-slate-700 dark:bg-navy-800 dark:text-slate-300',
    teal: 'bg-teal-50 text-teal-800 border border-teal-200 dark:bg-teal-900/40 dark:text-teal-200 dark:border-teal-700/60',
    navy: 'bg-navy-50 text-navy-800 border border-navy-200 dark:bg-navy-800 dark:text-navy-100 dark:border-navy-600',
    amber: 'bg-amber-50 text-amber-800 border border-amber-200 dark:bg-amber-900/30 dark:text-amber-200 dark:border-amber-700/50',
    red: 'bg-red-50 text-red-700 border border-red-200 dark:bg-red-900/30 dark:text-red-300 dark:border-red-700/50',
    green: 'bg-emerald-50 text-emerald-700 border border-emerald-200 dark:bg-emerald-900/30 dark:text-emerald-300 dark:border-emerald-700/50',
  };
  return (
    <span className={`inline-flex items-center px-2 py-0.5 rounded-md text-xs font-medium ${tones[tone]} ${className}`}>
      {children}
    </span>
  );
};

export const Modal: React.FC<{
  open: boolean;
  onClose: () => void;
  title: string;
  size?: 'md' | 'lg' | 'xl';
  children: React.ReactNode;
}> = ({ open, onClose, title, size = 'md', children }) => {
  if (!open) return null;
  const maxW = { md: 'max-w-lg', lg: 'max-w-2xl', xl: 'max-w-4xl' }[size];
  return (
    <div className="fixed inset-0 z-50 flex items-end sm:items-center justify-center bg-slate-900/60 backdrop-blur-[1px] p-2 sm:p-4">
      <div className={`bg-white dark:bg-navy-900 border border-slate-200 dark:border-navy-700 rounded-t-2xl sm:rounded-xl shadow-2xl w-full ${maxW} max-h-[92dvh] flex flex-col`}>
        <div className="px-4 sm:px-5 py-3.5 border-b border-slate-200 dark:border-navy-800 flex items-center justify-between gap-2">
          <h3 className="text-sm sm:text-base font-semibold text-navy-900 dark:text-slate-100 truncate">{title}</h3>
          <button
            onClick={onClose}
            className="p-1.5 rounded-lg text-slate-400 hover:text-slate-700 hover:bg-slate-100 dark:hover:bg-navy-800 shrink-0"
          >
            <X className="w-4 h-4" />
          </button>
        </div>
        <div className="p-4 sm:p-5 overflow-y-auto">{children}</div>
      </div>
    </div>
  );
};

export const EmptyState: React.FC<{
  icon: React.ReactNode;
  title: string;
  description: string;
  action?: React.ReactNode;
}> = ({ icon, title, description, action }) => (
  <div className="flex flex-col items-center justify-center text-center py-12 px-6 rounded-xl border border-dashed border-slate-300 dark:border-navy-700 bg-slate-50/60 dark:bg-navy-950/40">
    <div className="w-11 h-11 rounded-full bg-navy-50 dark:bg-navy-800 text-navy-700 dark:text-teal-300 flex items-center justify-center mb-3">
      {icon}
    </div>
    <h4 className="text-sm font-semibold text-navy-900 dark:text-slate-100">{title}</h4>
    <p className="text-xs text-slate-500 dark:text-slate-400 mt-1 max-w-md">{description}</p>
    {action && <div className="mt-4">{action}</div>}
  </div>
);

export const MetricCard: React.FC<{
  label: string;
  value: string | number;
  sublabel?: string;
  icon: React.ReactNode;
  accent?: 'teal' | 'navy' | 'amber' | 'red';
}> = ({ label, value, sublabel, icon, accent = 'teal' }) => {
  const accentBg = {
    teal: 'bg-teal-50 text-teal-700 dark:bg-teal-900/40 dark:text-teal-300',
    navy: 'bg-navy-50 text-navy-800 dark:bg-navy-800 dark:text-slate-200',
    amber: 'bg-amber-50 text-amber-700 dark:bg-amber-900/40 dark:text-amber-300',
    red: 'bg-red-50 text-red-700 dark:bg-red-900/40 dark:text-red-300',
  }[accent];
  return (
    <div className="bg-white dark:bg-navy-900 border border-slate-200 dark:border-navy-700/80 rounded-xl p-3.5 sm:p-4 shadow-sm flex items-start justify-between gap-2.5 sm:gap-3 min-w-0">
      <div>
        <p className="text-xs font-medium text-slate-500 dark:text-slate-400">{label}</p>
        <p className="text-2xl font-bold text-navy-900 dark:text-white mt-1 tabular-nums">{value}</p>
        {sublabel && <p className="text-[11px] text-slate-500 dark:text-slate-400 mt-1">{sublabel}</p>}
      </div>
      <div className={`w-9 h-9 rounded-lg flex items-center justify-center shrink-0 ${accentBg}`}>{icon}</div>
    </div>
  );
};

export const GROUP_COLOR_PRESETS = [
  '#64748b', // Slate
  '#dc2626', // Red
  '#ea580c', // Orange
  '#d97706', // Amber
  '#ca8a04', // Ochre
  '#65a30d', // Lime
  '#16a34a', // Green
  '#0f766e', // Teal
  '#0891b2', // Cyan
  '#0284c7', // Sky
  '#2563eb', // Blue
  '#4f46e5', // Indigo
  '#7c3aed', // Violet
  '#db2777', // Pink
];

export const ColorPickerField: React.FC<{
  value: string;
  onChange: (hex: string) => void;
}> = ({ value, onChange }) => {
  const normalized = /^#[0-9a-fA-F]{6}$/.test(value) ? value : '#0f766e';
  const isCustom = !GROUP_COLOR_PRESETS.some((c) => c.toLowerCase() === normalized.toLowerCase());

  return (
    <div className="space-y-2.5 pt-1">
      <div className="flex flex-wrap items-center gap-2">
        {GROUP_COLOR_PRESETS.map((c) => {
          const active = normalized.toLowerCase() === c.toLowerCase();
          return (
            <button
              key={c}
              type="button"
              onClick={() => onChange(c)}
              title={c}
              aria-label={`Select color ${c}`}
              className={`w-7 h-7 rounded-full border-2 transition-transform ${
                active
                  ? 'border-navy-900 dark:border-white scale-110 ring-2 ring-teal-500/40'
                  : 'border-white/60 dark:border-navy-800 hover:scale-105'
              }`}
              style={{ backgroundColor: c }}
            />
          );
        })}

        {/* Custom rainbow color ring wrapping native color picker */}
        <label
          title="Choose any custom color from the color wheel"
          className={`relative w-8 h-8 rounded-full p-[3px] cursor-pointer transition-transform hover:scale-105 shrink-0 ${
            isCustom ? 'ring-2 ring-teal-500/60 scale-110' : ''
          }`}
          style={{
            background:
              'conic-gradient(from 0deg, #ef4444, #f59e0b, #eab308, #22c55e, #06b6d4, #3b82f6, #8b5cf6, #ec4899, #ef4444)',
          }}
        >
          <span
            className="block w-full h-full rounded-full border-2 border-white dark:border-navy-900"
            style={{ backgroundColor: normalized }}
          />
          <input
            type="color"
            value={normalized}
            onChange={(e) => onChange(e.target.value)}
            aria-label="Pick custom group color"
            className="absolute inset-0 w-full h-full opacity-0 cursor-pointer"
          />
        </label>
      </div>

      <div className="flex items-center gap-2">
        <span
          className="w-5 h-5 rounded-md border border-slate-300 dark:border-navy-600 shrink-0"
          style={{ backgroundColor: normalized }}
        />
        <input
          type="text"
          value={value}
          onChange={(e) => {
            const v = e.target.value.trim();
            if (/^#[0-9a-fA-F]{0,6}$/.test(v)) onChange(v);
          }}
          placeholder="#0f766e"
          maxLength={7}
          className="w-28 rounded-lg border border-slate-300 dark:border-navy-600 bg-white dark:bg-navy-950 px-2.5 py-1 text-xs font-mono text-slate-900 dark:text-slate-100 focus:outline-none focus:ring-2 focus:ring-teal-600/40"
        />
        <span className="text-[11px] text-slate-500 dark:text-slate-400">
          Tap the rainbow ring for custom color
        </span>
      </div>
    </div>
  );
};
