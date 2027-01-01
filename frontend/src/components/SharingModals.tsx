import React, { useEffect, useState } from 'react';
import { Check, Copy, KeyRound, Link2, Trash2, UserPlus } from 'lucide-react';
import { apiFetch } from '../api';
import { useApp } from '../context/AppContext';
import { Project } from '../types';
import { Badge, Button, FieldLabel, Input, Modal, Select } from './ui';

interface MemberRow {
  id: number;
  project_id: number;
  user_id: number;
  user_name: string;
  user_email: string;
  user_role: string;
  permission: 'view' | 'edit';
  status: 'pending' | 'accepted';
  created_at?: string | null;
}

interface LabCodeRow {
  id: number;
  code: string;
  permission: 'view' | 'edit';
  is_active: boolean;
  used_by_email?: string | null;
  used_at?: string | null;
  created_at?: string | null;
}

interface EmailInviteRow {
  id: number;
  project_id: number;
  email: string;
  permission: 'view' | 'edit';
  status: string;
  email_sent: boolean;
  invite_url: string;
  expires_at?: string | null;
}

export const ShareProjectModal: React.FC<{
  open: boolean;
  onClose: () => void;
  project: Project | null;
}> = ({ open, onClose, project }) => {
  const { toast } = useApp();
  const [members, setMembers] = useState<MemberRow[]>([]);
  const [emailInvites, setEmailInvites] = useState<EmailInviteRow[]>([]);
  const [lastInviteResult, setLastInviteResult] = useState<{
    email: string;
    email_sent: boolean;
    email_error?: string | null;
    invite_url: string;
    account_exists: boolean;
  } | null>(null);
  const [copiedUrl, setCopiedUrl] = useState<string | null>(null);
  const [ownerInfo, setOwnerInfo] = useState<{ full_name: string; email: string; role: string } | null>(null);
  const [isOwner, setIsOwner] = useState(false);
  const [email, setEmail] = useState('');
  const [permission, setPermission] = useState<'view' | 'edit'>('view');
  const [loading, setLoading] = useState(false);
  const [sending, setSending] = useState(false);

  const loadMembers = async () => {
    if (!project) return;
    setLoading(true);
    try {
      const res = await apiFetch<{
        is_owner: boolean;
        owner: { full_name: string; email: string; role: string };
        members: MemberRow[];
        pending_email_invites?: EmailInviteRow[];
      }>(`/sharing/project/${project.id}/members`);
      setMembers(res.members);
      setEmailInvites(res.pending_email_invites || []);
      setOwnerInfo(res.owner);
      setIsOwner(res.is_owner);
    } catch (err: any) {
      toast(err.message, 'error');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (open && project) {
      loadMembers();
    }
  }, [open, project?.id]);

  const handleInvite = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!project || !email.trim()) return;
    setSending(true);
    try {
      const res = await apiFetch<{
        email: string;
        email_sent: boolean;
        email_error?: string | null;
        invite_url: string;
        account_exists: boolean;
      }>(`/sharing/project/${project.id}/invite`, {
        method: 'POST',
        body: JSON.stringify({ email: email.trim(), permission }),
      });
      setLastInviteResult(res);
      toast(
        res.email_sent
          ? `Invitation email sent to ${res.email}!`
          : `Invite link created for ${res.email} — copy & send on WhatsApp/Email!`,
        'success'
      );
      setEmail('');
      await loadMembers();
    } catch (err: any) {
      toast(err.message, 'error');
    } finally {
      setSending(false);
    }
  };

  const handleRevokeEmailInvite = async (inv: EmailInviteRow) => {
    if (!project) return;
    if (!window.confirm(`Revoke invitation link sent to ${inv.email}?`)) return;
    try {
      await apiFetch(`/sharing/project/${project.id}/invites/${inv.id}`, { method: 'DELETE' });
      toast(`Revoked invite link for ${inv.email}`, 'success');
      await loadMembers();
    } catch (err: any) {
      toast(err.message, 'error');
    }
  };

  const copyInviteUrl = (url: string) => {
    navigator.clipboard?.writeText(url);
    setCopiedUrl(url);
    toast('Invite link copied!', 'success');
    setTimeout(() => setCopiedUrl(null), 2000);
  };

  const handleChangePerm = async (memberId: number, newPerm: 'view' | 'edit') => {
    if (!project) return;
    try {
      await apiFetch(`/sharing/project/${project.id}/members/${memberId}`, {
        method: 'PATCH',
        body: JSON.stringify({ permission: newPerm }),
      });
      toast('Access permission updated', 'success');
      await loadMembers();
    } catch (err: any) {
      toast(err.message, 'error');
    }
  };

  const handleRevoke = async (member: MemberRow) => {
    if (!project) return;
    if (!window.confirm(`Remove ${member.user_name}'s access to "${project.title}"?`)) return;
    try {
      await apiFetch(`/sharing/project/${project.id}/members/${member.id}`, { method: 'DELETE' });
      toast(`Revoked access for ${member.user_email}`, 'success');
      await loadMembers();
    } catch (err: any) {
      toast(err.message, 'error');
    }
  };

  return (
    <Modal open={open} onClose={onClose} title="Share / Link PI & Collaborators" size="lg">
      {project && (
        <div className="space-y-5">
          <div className="p-3 rounded-lg bg-slate-50 dark:bg-navy-950 border border-slate-200 dark:border-navy-700 text-xs">
            <div className="font-semibold text-navy-900 dark:text-white">{project.title}</div>
            <div className="text-slate-500 dark:text-slate-400 mt-0.5">
              Unshared projects stay completely private. Only invited users who accept can view this study.
            </div>
          </div>

          {isOwner && (
            <form onSubmit={handleInvite} className="space-y-3">
              <div className="grid grid-cols-1 sm:grid-cols-12 gap-2.5 items-end">
                <div className="sm:col-span-6">
                  <FieldLabel>PI Email Address (Works even if not registered yet!) *</FieldLabel>
                  <Input
                    type="email"
                    required
                    placeholder="pi@university.edu"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                  />
                </div>
                <div className="sm:col-span-3">
                  <FieldLabel>Access Level</FieldLabel>
                  <Select value={permission} onChange={(e) => setPermission(e.target.value as 'view' | 'edit')}>
                    <option value="view">View Only (Safe)</option>
                    <option value="edit">View &amp; Edit</option>
                  </Select>
                </div>
                <div className="sm:col-span-3">
                  <Button type="submit" disabled={sending} className="w-full">
                    <UserPlus className="w-3.5 h-3.5" /> {sending ? 'Sending…' : 'Send Invite'}
                  </Button>
                </div>
              </div>

              {lastInviteResult && (
                <div className="p-3 rounded-lg border border-teal-300 bg-teal-50 dark:bg-teal-900/25 dark:border-teal-700 text-xs space-y-2">
                  <div className="font-semibold text-teal-900 dark:text-teal-200">
                    {lastInviteResult.email_sent
                      ? `✅ Email sent to ${lastInviteResult.email}!`
                      : `🔗 Invite link ready for ${lastInviteResult.email} (email not sent — copy & share below)`}
                  </div>
                  {!lastInviteResult.email_sent && lastInviteResult.email_error && (
                    <div className="text-[11px] text-amber-800 dark:text-amber-300 bg-amber-50 dark:bg-amber-900/30 border border-amber-200 dark:border-amber-700 rounded px-2.5 py-1.5">
                      <strong>Why email wasn't sent:</strong> {lastInviteResult.email_error}
                    </div>
                  )}
                  <div className="text-[11px] text-teal-800 dark:text-teal-300">
                    When your PI opens this link, their role is <strong>automatically set to PI</strong>.
                  </div>
                  <div className="flex items-center gap-2">
                    <Input readOnly value={lastInviteResult.invite_url} className="font-mono text-[11px] py-1" />
                    <Button type="button" size="sm" variant="secondary" onClick={() => copyInviteUrl(lastInviteResult.invite_url)}>
                      {copiedUrl === lastInviteResult.invite_url ? <Check className="w-3.5 h-3.5" /> : <Copy className="w-3.5 h-3.5" />}
                      {copiedUrl === lastInviteResult.invite_url ? 'Copied' : 'Copy'}
                    </Button>
                  </div>
                </div>
              )}
            </form>
          )}

          <div className="space-y-2">
            <div className="text-xs font-semibold text-slate-600 dark:text-slate-300">Linked People</div>
            {ownerInfo && (
              <div className="flex items-center justify-between gap-2 p-2.5 rounded-lg border border-slate-200 dark:border-navy-700 bg-white dark:bg-navy-900 text-xs">
                <div className="min-w-0">
                  <div className="font-semibold text-navy-900 dark:text-white truncate">{ownerInfo.full_name}</div>
                  <div className="text-[11px] text-slate-500 truncate">{ownerInfo.email}</div>
                </div>
                <Badge tone="teal">Owner · {ownerInfo.role}</Badge>
              </div>
            )}

            {loading ? (
              <div className="text-xs text-slate-400 py-2">Loading members…</div>
            ) : members.length === 0 ? (
              <div className="text-xs text-slate-400 py-2 italic">No PI or collaborators linked yet.</div>
            ) : (
              members.map((m) => (
                <div
                  key={m.id}
                  className="flex flex-wrap items-center justify-between gap-2 p-2.5 rounded-lg border border-slate-200 dark:border-navy-700 bg-white dark:bg-navy-900 text-xs"
                >
                  <div className="min-w-0">
                    <div className="flex items-center gap-1.5 flex-wrap">
                      <span className="font-semibold text-navy-900 dark:text-white">{m.user_name}</span>
                      <Badge tone={m.status === 'accepted' ? 'green' : 'amber'}>
                        {m.status === 'accepted' ? 'Linked' : 'Pending'}
                      </Badge>
                      <Badge tone="neutral">{m.user_role}</Badge>
                    </div>
                    <div className="text-[11px] text-slate-500 truncate">{m.user_email}</div>
                  </div>
                  <div className="flex items-center gap-2">
                    {isOwner ? (
                      <>
                        <Select
                          value={m.permission}
                          onChange={(e) => handleChangePerm(m.id, e.target.value as 'view' | 'edit')}
                          className="py-1 text-[11px] w-32"
                        >
                          <option value="view">View Only</option>
                          <option value="edit">View &amp; Edit</option>
                        </Select>
                        <button
                          type="button"
                          onClick={() => handleRevoke(m)}
                          title="Revoke access"
                          className="p-1.5 rounded text-slate-400 hover:text-red-600 hover:bg-red-50 dark:hover:bg-red-900/30"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                        </button>
                      </>
                    ) : (
                      <Badge tone={m.permission === 'edit' ? 'teal' : 'amber'}>
                        {m.permission === 'edit' ? 'View & Edit' : 'View Only'}
                      </Badge>
                    )}
                  </div>
                </div>
              ))
            )}
            {isOwner && emailInvites.length > 0 && (
              <div className="pt-2 space-y-1.5">
                <div className="text-[11px] font-semibold text-slate-500 uppercase tracking-wide">
                  Pending Email Invite Links ({emailInvites.length})
                </div>
                {emailInvites.map((inv) => (
                  <div
                    key={inv.id}
                    className="flex flex-wrap items-center justify-between gap-2 p-2.5 rounded-lg border border-dashed border-teal-300 dark:border-teal-700 bg-teal-50/40 dark:bg-teal-900/15 text-xs"
                  >
                    <div className="min-w-0">
                      <div className="flex items-center gap-1.5 flex-wrap">
                        <span className="font-medium text-navy-900 dark:text-white">{inv.email}</span>
                        <Badge tone="amber">{inv.email_sent ? 'Email Sent · Waiting' : 'Link Created · Waiting'}</Badge>
                        <Badge tone="neutral">Auto Role: PI</Badge>
                      </div>
                      <div className="text-[10px] text-slate-500">
                        Access: {inv.permission === 'edit' ? 'View & Edit' : 'View Only'}
                      </div>
                    </div>
                    <div className="flex items-center gap-1">
                      <button
                        type="button"
                        onClick={() => copyInviteUrl(inv.invite_url)}
                        title="Copy invite link"
                        className="p-1.5 rounded text-slate-500 hover:text-teal-600 hover:bg-teal-100/60"
                      >
                        {copiedUrl === inv.invite_url ? <Check className="w-3.5 h-3.5 text-emerald-600" /> : <Copy className="w-3.5 h-3.5" />}
                      </button>
                      <button
                        type="button"
                        onClick={() => handleRevokeEmailInvite(inv)}
                        title="Revoke invite link"
                        className="p-1.5 rounded text-slate-400 hover:text-red-600 hover:bg-red-50"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>

          <div className="text-[11px] text-slate-400 leading-relaxed">
            <strong>Security note:</strong> Only the project owner can delete a project or revoke access. Observers linked to a project always see blinded codes only. All invites, accepts &amp; revokes are logged in the ALCOA+ Audit Trail.
          </div>

          <div className="flex justify-end">
            <Button variant="outline" onClick={onClose}>Done</Button>
          </div>
        </div>
      )}
    </Modal>
  );
};

export const LabCodeModal: React.FC<{
  open: boolean;
  onClose: () => void;
}> = ({ open, onClose }) => {
  const { user, projects, refreshProjects, toast } = useApp();
  const isPI = user?.role === 'PI';
  const ownedProjects = projects.filter((p) => !p.is_shared && !p.is_demo);

  // PI generate state
  const [codes, setCodes] = useState<LabCodeRow[]>([]);
  const [newPerm, setNewPerm] = useState<'view' | 'edit'>('view');
  const [copiedId, setCopiedId] = useState<number | null>(null);

  // Researcher redeem state
  const [codeInput, setCodeInput] = useState('');
  const [selectedIds, setSelectedIds] = useState<number[]>([]);
  const [busy, setBusy] = useState(false);

  const loadCodes = async () => {
    if (!isPI) return;
    try {
      const list = await apiFetch<LabCodeRow[]>('/sharing/lab-codes');
      setCodes(list);
    } catch {
      // ignore
    }
  };

  useEffect(() => {
    if (open) {
      if (isPI) loadCodes();
      setSelectedIds(ownedProjects.map((p) => p.id));
    }
  }, [open, isPI]);

  const handleGenerate = async () => {
    setBusy(true);
    try {
      const row = await apiFetch<LabCodeRow>('/sharing/lab-codes', {
        method: 'POST',
        body: JSON.stringify({ permission: newPerm }),
      });
      toast(`Generated Lab Code: ${row.code}`, 'success');
      await loadCodes();
    } catch (err: any) {
      toast(err.message, 'error');
    } finally {
      setBusy(false);
    }
  };

  const handleDeactivate = async (id: number) => {
    try {
      await apiFetch(`/sharing/lab-codes/${id}`, { method: 'DELETE' });
      toast('Lab Code deactivated', 'success');
      await loadCodes();
    } catch (err: any) {
      toast(err.message, 'error');
    }
  };

  const handleRedeem = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!codeInput.trim() || selectedIds.length === 0) {
      toast('Enter a Lab Code and select at least one project.', 'error');
      return;
    }
    setBusy(true);
    try {
      const res = await apiFetch<{ linked_projects: number; pi_name: string; permission: string }>('/sharing/lab-codes/redeem', {
        method: 'POST',
        body: JSON.stringify({ code: codeInput.trim(), project_ids: selectedIds }),
      });
      toast(`Linked ${res.linked_projects} project(s) to PI ${res.pi_name} (${res.permission === 'view' ? 'View Only' : 'View & Edit'})!`, 'success');
      setCodeInput('');
      await refreshProjects();
      onClose();
    } catch (err: any) {
      toast(err.message, 'error');
    } finally {
      setBusy(false);
    }
  };

  const toggleProject = (id: number) => {
    setSelectedIds((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));
  };

  return (
    <Modal open={open} onClose={onClose} title="One-Time PI Lab Code" size="lg">
      <div className="space-y-5">
        {isPI && (
          <div className="space-y-3 pb-4 border-b border-slate-200 dark:border-navy-700">
            <div className="flex items-center gap-2 text-xs font-semibold text-navy-900 dark:text-white">
              <KeyRound className="w-4 h-4 text-teal-600" /> Generate a One-Time Code for a Student / Researcher
            </div>
            <p className="text-[11px] text-slate-500 dark:text-slate-400">
              Share this single-use code with a researcher. Once they enter it and pick their project(s), those studies automatically link to your PI account.
            </p>
            <div className="flex flex-wrap items-end gap-2">
              <div className="w-44">
                <FieldLabel>Granted Access</FieldLabel>
                <Select value={newPerm} onChange={(e) => setNewPerm(e.target.value as 'view' | 'edit')}>
                  <option value="view">View Only (Safe)</option>
                  <option value="edit">View &amp; Edit</option>
                </Select>
              </div>
              <Button size="sm" onClick={handleGenerate} disabled={busy}>
                Generate Lab Code
              </Button>
            </div>
            {codes.length > 0 && (
              <div className="space-y-1.5 pt-2">
                {codes.slice(0, 6).map((c) => (
                  <div
                    key={c.id}
                    className="flex items-center justify-between gap-2 px-3 py-2 rounded-lg border border-slate-200 dark:border-navy-700 bg-slate-50 dark:bg-navy-950 text-xs"
                  >
                    <div className="flex items-center gap-2 flex-wrap">
                      <span className="font-mono font-bold tracking-wider text-navy-900 dark:text-white">{c.code}</span>
                      <Badge tone={c.is_active ? 'green' : 'neutral'}>
                        {c.is_active ? 'Active' : c.used_by_email ? `Used by ${c.used_by_email}` : 'Revoked'}
                      </Badge>
                      <Badge tone={c.permission === 'edit' ? 'teal' : 'amber'}>
                        {c.permission === 'edit' ? 'Edit' : 'View Only'}
                      </Badge>
                    </div>
                    {c.is_active && (
                      <div className="flex items-center gap-1">
                        <button
                          type="button"
                          onClick={() => {
                            navigator.clipboard?.writeText(c.code);
                            setCopiedId(c.id);
                            setTimeout(() => setCopiedId(null), 1500);
                          }}
                          className="p-1 rounded text-slate-500 hover:text-teal-600"
                          title="Copy code"
                        >
                          {copiedId === c.id ? <Check className="w-3.5 h-3.5 text-emerald-600" /> : <Copy className="w-3.5 h-3.5" />}
                        </button>
                        <button
                          type="button"
                          onClick={() => handleDeactivate(c.id)}
                          className="p-1 rounded text-slate-400 hover:text-red-600"
                          title="Revoke code"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                        </button>
                      </div>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        <form onSubmit={handleRedeem} className="space-y-3">
          <div className="flex items-center gap-2 text-xs font-semibold text-navy-900 dark:text-white">
            <Link2 className="w-4 h-4 text-teal-600" /> Link Your Project(s) Using a PI's Lab Code
          </div>
          <div>
            <FieldLabel>Enter Lab Code (e.g., PL-7K4M9X)</FieldLabel>
            <Input
              placeholder="PL-XXXXXX"
              value={codeInput}
              onChange={(e) => setCodeInput(e.target.value.toUpperCase())}
              className="font-mono tracking-wider uppercase"
            />
          </div>
          <div>
            <FieldLabel>Select Your Project(s) to Share</FieldLabel>
            {ownedProjects.length === 0 ? (
              <p className="text-[11px] text-slate-400">Create a research project first before redeeming a Lab Code.</p>
            ) : (
              <div className="space-y-1.5 max-h-40 overflow-y-auto p-2 rounded-lg border border-slate-200 dark:border-navy-700">
                {ownedProjects.map((p) => (
                  <label key={p.id} className="flex items-center gap-2 text-xs cursor-pointer">
                    <input
                      type="checkbox"
                      checked={selectedIds.includes(p.id)}
                      onChange={() => toggleProject(p.id)}
                      className="rounded border-slate-300 text-teal-600"
                    />
                    <span className="truncate">{p.title}</span>
                  </label>
                ))}
              </div>
            )}
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <Button variant="outline" type="button" onClick={onClose}>Close</Button>
            <Button type="submit" disabled={busy || ownedProjects.length === 0}>
              <Link2 className="w-3.5 h-3.5" /> Link Selected Projects
            </Button>
          </div>
        </form>
      </div>
    </Modal>
  );
};
