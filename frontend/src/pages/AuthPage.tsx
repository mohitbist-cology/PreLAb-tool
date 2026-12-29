import React, { useState } from 'react';
import { Activity, ShieldCheck } from 'lucide-react';
import { useApp } from '../context/AppContext';
import { Button, FieldLabel, Input, Select } from '../components/ui';

export const AuthPage: React.FC = () => {
  const { login, register } = useApp();
  const [mode, setMode] = useState<'login' | 'register'>('login');
  const [email, setEmail] = useState('pi@prelab.demo');
  const [password, setPassword] = useState('prelab123');
  const [fullName, setFullName] = useState('');
  const [role, setRole] = useState<'PI' | 'Researcher' | 'Observer'>('Researcher');
  const [institution, setInstitution] = useState('');
  const [department, setDepartment] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      if (mode === 'login') {
        await login(email, password);
      } else {
        await register({ email, full_name: fullName, password, role, institution, department });
      }
    } catch (err: any) {
      setError(err.message || 'Authentication failed.');
    } finally {
      setBusy(false);
    }
  };

  const quickFill = (demoEmail: string) => {
    setMode('login');
    setEmail(demoEmail);
    setPassword('prelab123');
    setError(null);
  };

  return (
    <div className="min-h-screen flex bg-slate-50 dark:bg-navy-950 scientific-grid">
      {/* Left Hero Panel */}
      <div className="hidden lg:flex lg:w-1/2 bg-navy-900 text-white p-12 flex-col justify-between relative overflow-hidden">
        <div>
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-teal-600 flex items-center justify-center shadow-lg">
              <Activity className="w-5 h-5 text-white" />
            </div>
            <div>
              <h1 className="text-xl font-bold tracking-tight">PreLab Toolkit</h1>
              <p className="text-xs text-teal-300">From Experimental Planning to Data Collection</p>
            </div>
          </div>

          <div className="mt-14 max-w-lg">
            <h2 className="text-3xl font-bold leading-tight">
              Integrated Preclinical Research Management System
            </h2>
            <p className="mt-4 text-sm text-slate-300 leading-relaxed">
              Built for M.Pharm scholars, PhD researchers, pharmacologists, toxicologists, and preclinical facilities.
              Unify animal tracking, daily/weekly body weights, seeded randomization & encrypted blinding, extract dose calculations,
              and real-time behavioral observation in one ALCOA+-oriented workspace.
            </p>
          </div>

          <div className="mt-10 grid grid-cols-2 gap-4 max-w-lg">
            {[
              ['Body Weight Tracking', 'Daily & weekly batch weigh-ins with trend charts and % loss alerts.'],
              ['Encrypted Blinding', 'Seeded weight/sex stratification with PBKDF2 + Fernet master keys.'],
              ['Extract Dose Calculator', 'Simple std dose × kg formula, group plans & C₁V₁ = C₂V₂ dilutions.'],
              ['Behavioral Multi-Timer', 'Touchscreen arena, auto-recovery, long/wide CSV & Excel exports.'],
            ].map(([title, desc]) => (
              <div key={title} className="p-3.5 rounded-lg bg-navy-800/80 border border-navy-700/80">
                <div className="text-xs font-semibold text-teal-300">{title}</div>
                <div className="text-[11px] text-slate-300 mt-1 leading-snug">{desc}</div>
              </div>
            ))}
          </div>
        </div>

        <div className="flex items-center gap-2 text-[11px] text-slate-400">
          <ShieldCheck className="w-4 h-4 text-teal-400 shrink-0" />
          <span>Designed around ALCOA+ data integrity principles. Not claimed as formal GLP/regulatory validated software.</span>
        </div>
      </div>

      {/* Right Auth Form */}
      <div className="flex-1 flex items-center justify-center p-6">
        <div className="w-full max-w-md bg-white dark:bg-navy-900 border border-slate-200 dark:border-navy-700 rounded-2xl shadow-xl p-8">
          <div className="lg:hidden flex items-center gap-2.5 mb-6">
            <div className="w-9 h-9 rounded-lg bg-teal-600 flex items-center justify-center">
              <Activity className="w-4 h-4 text-white" />
            </div>
            <div>
              <div className="font-bold text-navy-900 dark:text-white">PreLab Toolkit</div>
              <div className="text-[11px] text-teal-700 dark:text-teal-300">PRMS Suite v1.0.0</div>
            </div>
          </div>

          <h2 className="text-xl font-bold text-navy-900 dark:text-white">
            {mode === 'login' ? 'Sign in to workspace' : 'Create researcher account'}
          </h2>
          <p className="text-xs text-slate-500 dark:text-slate-400 mt-1">
            {mode === 'login'
              ? 'Access projects, calculations, animal records, and behavioral logs.'
              : 'Select your role to enforce blinding and unblinding permissions.'}
          </p>

          {error && (
            <div className="mt-4 p-3 rounded-lg bg-red-50 border border-red-200 text-red-700 text-xs font-medium dark:bg-red-900/30 dark:border-red-700 dark:text-red-300">
              {error}
            </div>
          )}

          <form onSubmit={handleSubmit} className="mt-5 space-y-3.5">
            {mode === 'register' && (
              <>
                <div>
                  <FieldLabel required>Full Name</FieldLabel>
                  <Input value={fullName} onChange={(e) => setFullName(e.target.value)} placeholder="Dr. Kavita Patel" required />
                </div>
                <div>
                  <FieldLabel required>Role</FieldLabel>
                  <Select value={role} onChange={(e) => setRole(e.target.value as any)}>
                    <option value="PI">Principal Investigator (PI) — Full access + Unblinding</option>
                    <option value="Researcher">Researcher — Manage projects, subjects, dosing</option>
                    <option value="Observer">Observer — Blinded behavioral logging only</option>
                  </Select>
                </div>
                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <FieldLabel>Institution</FieldLabel>
                    <Input value={institution} onChange={(e) => setInstitution(e.target.value)} placeholder="University / Lab" />
                  </div>
                  <div>
                    <FieldLabel>Department</FieldLabel>
                    <Input value={department} onChange={(e) => setDepartment(e.target.value)} placeholder="Pharmacology" />
                  </div>
                </div>
              </>
            )}

            <div>
              <FieldLabel required>Email Address</FieldLabel>
              <Input type="email" value={email} onChange={(e) => setEmail(e.target.value)} required />
            </div>
            <div>
              <FieldLabel required>Password</FieldLabel>
              <Input type="password" value={password} onChange={(e) => setPassword(e.target.value)} required minLength={6} />
            </div>

            <Button type="submit" className="w-full py-2.5" disabled={busy}>
              {busy ? 'Authenticating…' : mode === 'login' ? 'Sign In' : 'Create Account'}
            </Button>
          </form>

          <div className="mt-4 text-center">
            <button
              onClick={() => {
                setMode(mode === 'login' ? 'register' : 'login');
                setError(null);
              }}
              className="text-xs text-teal-700 hover:underline dark:text-teal-400 font-medium"
            >
              {mode === 'login' ? 'Need an account? Register here' : 'Already have an account? Sign in'}
            </button>
          </div>

          {/* Demo Accounts Helper */}
          <div className="mt-6 pt-5 border-t border-slate-200 dark:border-navy-800">
            <div className="text-[11px] font-semibold text-slate-500 dark:text-slate-400 uppercase tracking-wide mb-2">
              Simulated Demo Accounts (password: prelab123)
            </div>
            <div className="grid grid-cols-3 gap-2">
              {[
                ['PI', 'pi@prelab.demo'],
                ['Researcher', 'researcher@prelab.demo'],
                ['Observer', 'observer@prelab.demo'],
              ].map(([label, mail]) => (
                <button
                  key={mail}
                  type="button"
                  onClick={() => quickFill(mail)}
                  className="px-2 py-1.5 text-[11px] font-medium rounded-md border border-slate-200 dark:border-navy-700 hover:bg-teal-50 hover:border-teal-300 dark:hover:bg-navy-800 text-slate-700 dark:text-slate-200 transition-colors"
                >
                  {label}
                </button>
              ))}
            </div>
            <p className="text-[10px] text-slate-400 mt-2">
              Demo study includes a synthetic dataset clearly marked <code className="font-mono">[SIMULATED DEMO DATA]</code>. Master key password for the demo randomization run: <code className="font-mono">demo-master-key</code>.
            </p>
          </div>
        </div>
      </div>
    </div>
  );
};
