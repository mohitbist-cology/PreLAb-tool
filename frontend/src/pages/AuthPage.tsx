import React, { useEffect, useState } from 'react';
import { ShieldCheck } from 'lucide-react';
import { apiFetch } from '../api';
import { useApp } from '../context/AppContext';
import { Button, FieldLabel, Input, PreLabLogo, Select } from '../components/ui';

export const AuthPage: React.FC = () => {
  const { login, register, toast } = useApp();
  const [mode, setMode] = useState<'login' | 'register' | 'forgot' | 'reset'>('login');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [fullName, setFullName] = useState('');
  const [role, setRole] = useState<'PI' | 'Researcher' | 'Observer'>('Researcher');
  const [institution, setInstitution] = useState('');
  const [department, setDepartment] = useState('');
  const [otp, setOtp] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [infoMsg, setInfoMsg] = useState<string | null>(null);
  const [smtpReady, setSmtpReady] = useState<boolean | null>(null);
  const [inviteToken, setInviteToken] = useState<string | null>(null);
  const [inviteMeta, setInviteMeta] = useState<{
    email: string;
    project_title: string;
    invited_by_name: string;
    invited_by_email: string;
    permission: 'view' | 'edit';
    account_exists: boolean;
  } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    apiFetch<{ email_configured: boolean }>('/auth/password-reset/status')
      .then((d) => setSmtpReady(d.email_configured))
      .catch(() => setSmtpReady(null));

    const params = new URLSearchParams(window.location.search);
    const tok = params.get('invite');
    if (tok) {
      setInviteToken(tok);
      apiFetch<any>(`/sharing/invite-link/${encodeURIComponent(tok)}`)
        .then((meta) => {
          setInviteMeta(meta);
          setEmail(meta.email);
          // AUTOMATICALLY lock role to PI when opening via invite link!
          setRole('PI');
          setMode(meta.account_exists ? 'login' : 'register');
        })
        .catch((err: any) => {
          setError(err.message || 'This invitation link is invalid or expired.');
          setInviteToken(null);
        });
    }
  }, []);

  const clearInviteQuery = () => {
    const url = new URL(window.location.href);
    url.searchParams.delete('invite');
    window.history.replaceState({}, '', url.pathname + url.search);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setInfoMsg(null);
    setBusy(true);
    try {
      if (mode === 'login') {
        await login(email, password);
        if (inviteToken) {
          try {
            await apiFetch(`/sharing/invite-link/${encodeURIComponent(inviteToken)}/accept`, { method: 'POST' });
            toast('Invitation accepted! Project linked to your workspace.', 'success');
          } catch {
            // user can also accept from top bar Invite badge
          }
          clearInviteQuery();
        }
      } else if (mode === 'register') {
        await register({
          email,
          full_name: fullName,
          password,
          role: inviteToken ? 'PI' : role,
          institution,
          department,
          invite_token: inviteToken || undefined,
        });
        if (inviteToken) clearInviteQuery();
      } else if (mode === 'forgot') {
        const res = await apiFetch<{ message: string }>('/auth/forgot-password', {
          method: 'POST',
          body: JSON.stringify({ email }),
        });
        setInfoMsg(res.message);
        setOtp('');
        setMode('reset');
        toast('Check your email for the 6-digit OTP', 'success');
      } else if (mode === 'reset') {
        if (newPassword !== confirmPassword) {
          setError('Passwords do not match.');
          setBusy(false);
          return;
        }
        const res = await apiFetch<{ message: string }>('/auth/reset-password', {
          method: 'POST',
          body: JSON.stringify({ email, otp, new_password: newPassword }),
        });
        setMode('login');
        setPassword('');
        setOtp('');
        setNewPassword('');
        setConfirmPassword('');
        setInfoMsg(res.message);
        toast('Password reset successfully!', 'success');
      }
    } catch (err: any) {
      setError(err.message || 'Authentication failed.');
    } finally {
      setBusy(false);
    }
  };

  const handleReset = () => {
    setError(null);
    setInfoMsg(null);
  };

  return (
    <div className="min-h-screen flex bg-slate-50 dark:bg-navy-950 scientific-grid">
      {/* Left Hero Panel */}
      <div className="hidden lg:flex lg:w-1/2 bg-navy-900 text-white p-12 flex-col justify-between relative overflow-hidden">
        <div>
          <div className="flex items-center gap-3">
            <PreLabLogo className="w-11 h-11 rounded-xl shadow-lg" />
            <div>
              <h1 className="text-xl font-bold tracking-tight">PreLab Toolkit</h1>
              <p className="text-xs text-teal-300">Preclinical Research Management System</p>
              <p className="text-[11px] text-slate-400 mt-0.5">by Mohit Bisht</p>
            </div>
          </div>

          <div className="mt-14 max-w-lg">
            <h2 className="text-3xl font-bold leading-tight">
              Integrated Preclinical Research Management System
            </h2>
            <p className="mt-4 text-sm text-slate-300 leading-relaxed">
              Built for M.Pharm scholars, PhD researchers, pharmacologists, toxicologists, and preclinical facilities.
              Unify animal tracking, daily/weekly body weights, seeded randomization & encrypted blinding, dose calculations,
              and real-time behavioral observation in one ALCOA+-oriented workspace.
            </p>
          </div>

          <div className="mt-10 grid grid-cols-2 gap-4 max-w-lg">
            {[
              ['Body Weight Tracking', 'Daily & weekly batch weigh-ins with trend charts and % loss alerts.'],
              ['Encrypted Blinding', 'Seeded weight/sex stratification with PBKDF2 + Fernet master keys.'],
              ['Dose Calculator', 'Simple std dose × kg formula, group plans & C₁V₁ = C₂V₂ dilutions.'],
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
            <PreLabLogo className="w-10 h-10 rounded-xl shadow" />
            <div>
              <div className="font-bold text-navy-900 dark:text-white leading-tight">PreLab Toolkit</div>
              <div className="text-[11px] text-teal-700 dark:text-teal-300 leading-tight">Preclinical Research Management System</div>
              <div className="text-[10px] text-slate-400 leading-tight mt-0.5">by Mohit Bisht</div>
            </div>
          </div>

          <h2 className="text-xl font-bold text-navy-900 dark:text-white">
            {mode === 'login'
              ? 'Sign in to workspace'
              : mode === 'register'
              ? 'Create researcher account'
              : mode === 'forgot'
              ? 'Forgot Password'
              : 'Enter OTP & New Password'}
          </h2>
          <p className="text-xs text-slate-500 dark:text-slate-400 mt-1">
            {mode === 'login'
              ? 'Access projects, calculations, animal records, and behavioral logs.'
              : mode === 'register'
              ? 'Select your role to enforce blinding and unblinding permissions.'
              : mode === 'forgot'
              ? 'Enter your registered email address to receive a 6-digit reset OTP.'
              : 'Enter the 6-digit OTP sent to your email and choose a new password.'}
          </p>

          {(mode === 'forgot' || mode === 'reset') && smtpReady === false && (
            <div className="mt-4 p-3 rounded-lg bg-amber-50 border border-amber-200 text-amber-900 text-xs dark:bg-amber-950/40 dark:border-amber-700 dark:text-amber-200">
              Email OTP is not enabled on the server yet. Add <code>SMTP_USER</code> and <code>SMTP_PASSWORD</code> (Gmail App Password) in Render → Environment Variables.
            </div>
          )}

          {inviteMeta && (
            <div className="mt-4 p-3.5 rounded-xl bg-teal-50 border border-teal-300 text-teal-900 dark:bg-teal-900/30 dark:border-teal-700 dark:text-teal-100 text-xs space-y-1">
              <div className="font-semibold">
                You're invited by {inviteMeta.invited_by_name}
              </div>
              <div>
                Project: <strong>{inviteMeta.project_title}</strong>
              </div>
              <div>
                Access: <strong>{inviteMeta.permission === 'view' ? 'View Only (Safe)' : 'View & Edit'}</strong> • Role:{' '}
                <strong>Principal Investigator (PI)</strong>
              </div>
              <div className="text-[11px] opacity-80 pt-0.5">
                {inviteMeta.account_exists
                  ? 'Sign in below to automatically link this project to your account.'
                  : 'Role is automatically set to PI. Create your password below to accept & link immediately.'}
              </div>
            </div>
          )}

          {infoMsg && (
            <div className="mt-4 p-3 rounded-lg bg-teal-50 border border-teal-200 text-teal-800 text-xs font-medium dark:bg-teal-900/30 dark:border-teal-700 dark:text-teal-200">
              {infoMsg}
            </div>
          )}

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
                  {inviteToken ? (
                    <div className="px-3 py-2 rounded-lg border border-teal-300 bg-teal-50 dark:bg-teal-900/30 dark:border-teal-700 text-xs font-semibold text-teal-900 dark:text-teal-200">
                      Principal Investigator (PI) — Automatically assigned via invite link
                    </div>
                  ) : (
                    <Select value={role} onChange={(e) => setRole(e.target.value as any)}>
                      <option value="PI">Principal Investigator (PI) — Full access + Unblinding</option>
                      <option value="Researcher">Researcher — Manage projects, subjects, dosing</option>
                      <option value="Observer">Observer — Blinded behavioral logging only</option>
                    </Select>
                  )}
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
              <Input
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="you@university.edu"
                required
                readOnly={mode === 'reset' || Boolean(inviteToken)}
              />
            </div>

            {(mode === 'login' || mode === 'register') && (
              <div>
                <div className="flex items-center justify-between">
                  <FieldLabel required>Password</FieldLabel>
                  {mode === 'login' && (
                    <button
                      type="button"
                      onClick={() => {
                        setMode('forgot');
                        setError(null);
                        setInfoMsg(null);
                      }}
                      className="text-[11px] font-medium text-teal-700 hover:underline dark:text-teal-400 mb-1"
                    >
                      Forgot password?
                    </button>
                  )}
                </div>
                <Input type="password" value={password} onChange={(e) => setPassword(e.target.value)} required minLength={6} />
              </div>
            )}

            {mode === 'reset' && (
              <>
                <div>
                  <FieldLabel required>6-Digit OTP (from email)</FieldLabel>
                  <Input
                    inputMode="numeric"
                    maxLength={6}
                    value={otp}
                    onChange={(e) => setOtp(e.target.value.replace(/\D/g, '').slice(0, 6))}
                    placeholder="123456"
                    className="font-mono tracking-[0.35em] text-center text-base"
                    required
                  />
                </div>
                <div>
                  <FieldLabel required>New Password</FieldLabel>
                  <Input type="password" value={newPassword} onChange={(e) => setNewPassword(e.target.value)} required minLength={6} />
                </div>
                <div>
                  <FieldLabel required>Confirm New Password</FieldLabel>
                  <Input type="password" value={confirmPassword} onChange={(e) => setConfirmPassword(e.target.value)} required minLength={6} />
                </div>
              </>
            )}

            <Button type="submit" className="w-full py-2.5" disabled={busy}>
              {busy
                ? 'Please wait…'
                : mode === 'login'
                ? 'Sign In'
                : mode === 'register'
                ? 'Create Account'
                : mode === 'forgot'
                ? 'Send 6-Digit OTP'
                : 'Reset Password'}
            </Button>
          </form>

          <div className="mt-4 flex items-center justify-center gap-4 text-center">
            {mode === 'reset' && (
              <button
                type="button"
                onClick={() => {
                  setMode('forgot');
                  setError(null);
                }}
                className="text-xs text-slate-500 hover:underline dark:text-slate-400 font-medium"
              >
                Resend OTP
              </button>
            )}
            <button
              onClick={() => {
                setMode(mode === 'login' ? 'register' : 'login');
                handleReset();
              }}
              className="text-xs text-teal-700 hover:underline dark:text-teal-400 font-medium"
            >
              {mode === 'login' ? 'Need an account? Register here' : 'Back to Sign in'}
            </button>
          </div>

          <p className="mt-6 pt-4 border-t border-slate-100 dark:border-navy-800 text-[11px] text-slate-400 text-center">
            Every registered account has its own private, isolated research workspace.
          </p>
        </div>
      </div>
    </div>
  );
};
