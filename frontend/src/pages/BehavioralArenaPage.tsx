import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  Download,
  Maximize2,
  Minimize2,
  Pause,
  Play,
  Plus,
  RotateCcw,
  Save,
  Square,
  Volume2,
  VolumeX,
} from 'lucide-react';
import { apiDownload, apiFetch } from '../api';
import { useApp } from '../context/AppContext';
import { AssayParameter, BehavioralAssay, Subject } from '../types';
import { Badge, Button, Card, EmptyState, FieldLabel, Input, Modal, Select } from '../components/ui';

interface LiveEvent {
  event_key: string;
  event_label: string;
  event_type: 'state' | 'count';
  start_time_sec: number;
  end_time_sec: number;
  duration_sec: number;
}

const RECOVERY_KEY = 'prelab_behavioral_arena_recovery_v1';

function playBeep(freq = 660, durationMs = 70) {
  try {
    const ctx = new (window.AudioContext || (window as any).webkitAudioContext)();
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.frequency.value = freq;
    gain.gain.value = 0.08;
    osc.connect(gain);
    gain.connect(ctx.destination);
    osc.start();
    setTimeout(() => {
      osc.stop();
      ctx.close();
    }, durationMs);
  } catch {
    // Web audio blocked or unavailable
  }
}

export const BehavioralArenaPage: React.FC = () => {
  const { activeProject, user, toast, dataVersion, setLocalUndo } = useApp();
  const [assays, setAssays] = useState<BehavioralAssay[]>([]);
  const [subjects, setSubjects] = useState<Subject[]>([]);
  const [sessions, setSessions] = useState<any[]>([]);
  const [selectedAssayId, setSelectedAssayId] = useState<number | null>(null);
  const [selectedSubjectId, setSelectedSubjectId] = useState<string>('');
  const [sessionDurationSec, setSessionDurationSec] = useState<number>(300);
  const [soundOn, setSoundOn] = useState<boolean>(true);
  const [fullscreen, setFullscreen] = useState<boolean>(false);
  const [notes, setNotes] = useState('');

  // High-precision timer state
  const [status, setStatus] = useState<'idle' | 'running' | 'paused' | 'stopped'>('idle');
  const [elapsedSec, setElapsedSec] = useState<number>(0);
  const [events, setEvents] = useState<LiveEvent[]>([]);
  // Map of active state key -> start elapsedSec
  const [activeStates, setActiveStates] = useState<Record<string, number>>({});
  const startPerfRef = useRef<number>(0);
  const accumulatedRef = useRef<number>(0);
  const rafRef = useRef<number | null>(null);
  const arenaRef = useRef<HTMLDivElement>(null);

  // Session detail & amendment modal
  const [detailModal, setDetailModal] = useState<any>(null);
  const [amendReason, setAmendReason] = useState('');
  const [amendEvent, setAmendEvent] = useState<any>(null);
  const [amendEnd, setAmendEnd] = useState('');

  // Custom assay modal
  const [customOpen, setCustomOpen] = useState(false);
  const [customForm, setCustomForm] = useState({ name: '', code: '', default_duration_sec: '300', params_raw: 'exploring:state, grooming:state, rearing:count' });

  const loadMeta = async () => {
    try {
      const aList = await apiFetch<BehavioralAssay[]>(`/behavior/assays${activeProject ? `?project_id=${activeProject.id}` : ''}`);
      setAssays(aList);
      if (aList.length > 0 && !selectedAssayId) {
        setSelectedAssayId(aList[0].id);
        setSessionDurationSec(aList[0].default_duration_sec);
      }
      if (activeProject) {
        const [sList, sessList] = await Promise.all([
          apiFetch<Subject[]>(`/subjects/project/${activeProject.id}`),
          apiFetch<any[]>(`/behavior/project/${activeProject.id}/sessions`),
        ]);
        setSubjects(sList);
        setSessions(sessList);
      }
    } catch (err: any) {
      toast(err.message, 'error');
    }
  };

  useEffect(() => {
    loadMeta();
  }, [activeProject?.id, dataVersion]);

  // Register live in-memory event undo with the single global topbar Undo button
  useEffect(() => {
    if (events.length > 0 && (status === 'running' || status === 'paused' || status === 'stopped')) {
      const last = events[events.length - 1];
      setLocalUndo({
        label: `Last arena event (${last.event_label})`,
        undo: () => {
          setEvents((prev) => prev.slice(0, -1));
        },
      });
    } else {
      setLocalUndo(null);
    }
    return () => setLocalUndo(null);
  }, [events.length, status, setLocalUndo]);

  // Recover unsaved session from localStorage
  useEffect(() => {
    const raw = localStorage.getItem(RECOVERY_KEY);
    if (raw) {
      try {
        const snap = JSON.parse(raw);
        if (snap.events?.length > 0 || snap.elapsedSec > 0) {
          setSelectedAssayId(snap.selectedAssayId);
          setSelectedSubjectId(snap.selectedSubjectId || '');
          setSessionDurationSec(snap.sessionDurationSec || 300);
          setElapsedSec(snap.elapsedSec || 0);
          accumulatedRef.current = snap.elapsedSec || 0;
          setEvents(snap.events || []);
          setStatus('paused');
          toast('Recovered previous unsaved behavioral session', 'info');
        }
      } catch {
        localStorage.removeItem(RECOVERY_KEY);
      }
    }
  }, []);

  // Persist recovery snapshot on changes
  useEffect(() => {
    if (status === 'idle' && events.length === 0) {
      localStorage.removeItem(RECOVERY_KEY);
      return;
    }
    localStorage.setItem(
      RECOVERY_KEY,
      JSON.stringify({ selectedAssayId, selectedSubjectId, sessionDurationSec, elapsedSec, events })
    );
  }, [selectedAssayId, selectedSubjectId, sessionDurationSec, elapsedSec, events, status]);

  const activeAssay = useMemo(
    () => assays.find((a) => a.id === selectedAssayId) ?? assays[0] ?? null,
    [assays, selectedAssayId]
  );

  // Stop timer tick helper
  const stopRaf = () => {
    if (rafRef.current != null) {
      cancelAnimationFrame(rafRef.current);
      rafRef.current = null;
    }
  };

  const closeAllActiveStates = (endTime: number, currentActive: Record<string, number>, currentAssay: BehavioralAssay | null) => {
    const additions: LiveEvent[] = [];
    Object.entries(currentActive).forEach(([key, startT]) => {
      const p = currentAssay?.parameters.find((x) => x.key === key);
      additions.push({
        event_key: key,
        event_label: p?.label || key,
        event_type: 'state',
        start_time_sec: Number(startT.toFixed(3)),
        end_time_sec: Number(endTime.toFixed(3)),
        duration_sec: Number(Math.max(0, endTime - startT).toFixed(3)),
      });
    });
    if (additions.length > 0) setEvents((prev) => [...prev, ...additions]);
    setActiveStates({});
  };

  const tick = () => {
    const nowSec = accumulatedRef.current + (performance.now() - startPerfRef.current) / 1000;
    if (nowSec >= sessionDurationSec) {
      setElapsedSec(sessionDurationSec);
      accumulatedRef.current = sessionDurationSec;
      stopRaf();
      setStatus('stopped');
      setActiveStates((prev) => {
        if (Object.keys(prev).length > 0) {
          closeAllActiveStates(sessionDurationSec, prev, activeAssay);
        }
        return {};
      });
      if (soundOn) playBeep(880, 220);
      return;
    }
    setElapsedSec(nowSec);
    rafRef.current = requestAnimationFrame(tick);
  };

  const startOrResume = () => {
    if (status === 'running') return;
    startPerfRef.current = performance.now();
    setStatus('running');
    if (soundOn) playBeep(520, 90);
    rafRef.current = requestAnimationFrame(tick);
  };

  const pauseTimer = () => {
    if (status !== 'running') return;
    const nowSec = accumulatedRef.current + (performance.now() - startPerfRef.current) / 1000;
    accumulatedRef.current = nowSec;
    setElapsedSec(nowSec);
    stopRaf();
    closeAllActiveStates(nowSec, activeStates, activeAssay);
    setStatus('paused');
  };

  const stopTimer = () => {
    let endT = elapsedSec;
    if (status === 'running') {
      endT = accumulatedRef.current + (performance.now() - startPerfRef.current) / 1000;
      accumulatedRef.current = endT;
      setElapsedSec(endT);
    }
    stopRaf();
    closeAllActiveStates(endT, activeStates, activeAssay);
    setStatus('stopped');
    if (soundOn) playBeep(440, 160);
  };

  const resetTimer = () => {
    if ((events.length > 0 || elapsedSec > 0) && !window.confirm('Discard current unsaved arena session?')) return;
    stopRaf();
    accumulatedRef.current = 0;
    setElapsedSec(0);
    setEvents([]);
    setActiveStates({});
    setStatus('idle');
    localStorage.removeItem(RECOVERY_KEY);
  };

  const triggerParam = (param: AssayParameter) => {
    if (status !== 'running') return;
    const nowSec = Math.min(
      sessionDurationSec,
      accumulatedRef.current + (performance.now() - startPerfRef.current) / 1000
    );

    if (param.type === 'count') {
      setEvents((prev) => [
        ...prev,
        {
          event_key: param.key,
          event_label: param.label,
          event_type: 'count',
          start_time_sec: Number(nowSec.toFixed(3)),
          end_time_sec: Number(nowSec.toFixed(3)),
          duration_sec: 0,
        },
      ]);
      if (soundOn) playBeep(740, 45);
      return;
    }

    // State toggle (respects mutually exclusive mutex_group)
    setActiveStates((prev) => {
      const next = { ...prev };
      const closed: LiveEvent[] = [];

      if (next[param.key] !== undefined) {
        // Turn off this active state
        const startT = next[param.key];
        delete next[param.key];
        closed.push({
          event_key: param.key,
          event_label: param.label,
          event_type: 'state',
          start_time_sec: Number(startT.toFixed(3)),
          end_time_sec: Number(nowSec.toFixed(3)),
          duration_sec: Number(Math.max(0, nowSec - startT).toFixed(3)),
        });
      } else {
        // Close any active state in the same mutex_group
        if (param.mutex_group && activeAssay) {
          for (const other of activeAssay.parameters) {
            if (other.mutex_group === param.mutex_group && next[other.key] !== undefined) {
              const sT = next[other.key];
              delete next[other.key];
              closed.push({
                event_key: other.key,
                event_label: other.label,
                event_type: 'state',
                start_time_sec: Number(sT.toFixed(3)),
                end_time_sec: Number(nowSec.toFixed(3)),
                duration_sec: Number(Math.max(0, nowSec - sT).toFixed(3)),
              });
            }
          }
        }
        next[param.key] = nowSec;
      }

      if (closed.length > 0) {
        setEvents((prevEv) => [...prevEv, ...closed]);
      }
      if (soundOn) playBeep(600, 50);
      return next;
    });
  };

  // Keyboard shortcuts
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement)?.tagName;
      if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') return;
      if (e.code === 'Space') {
        e.preventDefault();
        if (status === 'running') pauseTimer();
        else if (status === 'idle' || status === 'paused') startOrResume();
        return;
      }
      if (!activeAssay || status !== 'running') return;
      const match = activeAssay.parameters.find((p) => p.shortcut && p.shortcut.toLowerCase() === e.key.toLowerCase());
      if (match) {
        e.preventDefault();
        triggerParam(match);
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [status, activeAssay, elapsedSec, activeStates, soundOn]);

  const toggleFullscreen = async () => {
    try {
      if (!document.fullscreenElement && arenaRef.current) {
        await arenaRef.current.requestFullscreen();
        setFullscreen(true);
      } else if (document.fullscreenElement) {
        await document.exitFullscreen();
        setFullscreen(false);
      }
    } catch {
      setFullscreen((f) => !f);
    }
  };

  const handleSaveSession = async () => {
    if (!activeProject || !activeAssay) return;
    if (status === 'running') stopTimer();
    try {
      await apiFetch('/behavior/sessions', {
        method: 'POST',
        body: JSON.stringify({
          project_id: activeProject.id,
          assay_id: activeAssay.id,
          subject_id: selectedSubjectId ? Number(selectedSubjectId) : null,
          duration_sec: sessionDurationSec,
          elapsed_sec: Number(elapsedSec.toFixed(3)),
          notes: notes || null,
          events,
        }),
      });
      toast('Behavioral session saved with immutable raw timestamps', 'success');
      accumulatedRef.current = 0;
      setElapsedSec(0);
      setEvents([]);
      setActiveStates({});
      setStatus('idle');
      setNotes('');
      localStorage.removeItem(RECOVERY_KEY);
      loadMeta();
    } catch (err: any) {
      toast(err.message, 'error');
    }
  };

  const handleCreateCustomAssay = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      const parameters = customForm.params_raw
        .split(',')
        .map((s) => s.trim())
        .filter(Boolean)
        .map((part, idx) => {
          const [rawName, rawType] = part.split(':').map((x) => x.trim());
          return {
            key: rawName.toLowerCase().replace(/[^a-z0-9]+/g, '_'),
            label: rawName,
            type: rawType === 'count' ? 'count' : 'state',
            shortcut: String(idx + 1),
            mutex_group: null,
            color: ['#0f766e', '#0284c7', '#d97706', '#7c3aed', '#dc2626'][idx % 5],
          };
        });
      const created = await apiFetch<BehavioralAssay>('/behavior/assays', {
        method: 'POST',
        body: JSON.stringify({
          project_id: activeProject?.id ?? null,
          name: customForm.name,
          code: customForm.code,
          default_duration_sec: Number(customForm.default_duration_sec) || 300,
          parameters,
        }),
      });
      setCustomOpen(false);
      await loadMeta();
      setSelectedAssayId(created.id);
      setSessionDurationSec(created.default_duration_sec);
      toast('Custom assay created', 'success');
    } catch (err: any) {
      toast(err.message, 'error');
    }
  };

  const liveSummary = useMemo(() => {
    const map: Record<string, { dur: number; freq: number }> = {};
    for (const ev of events) {
      if (!map[ev.event_key]) map[ev.event_key] = { dur: 0, freq: 0 };
      map[ev.event_key].freq += 1;
      map[ev.event_key].dur += ev.duration_sec;
    }
    Object.entries(activeStates).forEach(([k, startT]) => {
      if (!map[k]) map[k] = { dur: 0, freq: 0 };
      map[k].freq += 1;
      map[k].dur += Math.max(0, elapsedSec - startT);
    });
    return map;
  }, [events, activeStates, elapsedSec]);

  const openSessionDetail = async (sid: number) => {
    try {
      const d = await apiFetch(`/behavior/sessions/${sid}`);
      setDetailModal(d);
    } catch (err: any) {
      toast(err.message, 'error');
    }
  };

  const handleAmendSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!amendEvent) return;
    try {
      await apiFetch(`/behavior/events/${amendEvent.id}/amend`, {
        method: 'PATCH',
        body: JSON.stringify({ end_time_sec: Number(amendEnd), reason: amendReason }),
      });
      setAmendEvent(null);
      setAmendReason('');
      toast('Event amended — original preserved in revision history', 'success');
      if (detailModal) openSessionDetail(detailModal.id);
      loadMeta();
    } catch (err: any) {
      toast(err.message, 'error');
    }
  };

  const formatTime = (s: number) => {
    const mins = Math.floor(s / 60);
    const secs = Math.floor(s % 60);
    const tenths = Math.floor((s * 10) % 10);
    return `${String(mins).padStart(2, '0')}:${String(secs).padStart(2, '0')}.${tenths}`;
  };

  const pct = Math.min(100, (elapsedSec / Math.max(1, sessionDurationSec)) * 100);

  if (!activeProject) {
    return <EmptyState icon={<Play className="w-5 h-5" />} title="Select a project" description="Choose a research project to log behavioral observation sessions." />;
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-navy-900 dark:text-white">Behavioral Arena Multi-Timer</h1>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            Touchscreen-ready real-time event logging with keyboard shortcuts (Space = Start/Pause, 1–5 = Events) and auto-recovery.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Button variant="outline" size="sm" onClick={() => setCustomOpen(true)}>
            <Plus className="w-3.5 h-3.5" /> Custom Assay
          </Button>
          <Button variant="outline" size="sm" onClick={() => apiDownload(`/behavior/project/${activeProject.id}/export/csv?format=long`, 'behavior_long.csv')}>
            <Download className="w-3.5 h-3.5" /> CSV Long
          </Button>
          <Button variant="outline" size="sm" onClick={() => apiDownload(`/behavior/project/${activeProject.id}/export/csv?format=wide`, 'behavior_wide.csv')}>
            <Download className="w-3.5 h-3.5" /> CSV Wide
          </Button>
          <Button variant="outline" size="sm" onClick={() => apiDownload(`/behavior/project/${activeProject.id}/export/xlsx`, 'behavior_export.xlsx')}>
            <Download className="w-3.5 h-3.5" /> Excel (Both)
          </Button>
        </div>
      </div>

      {/* Live Arena Surface */}
      <div
        ref={arenaRef}
        className={`bg-white dark:bg-navy-900 border border-slate-200 dark:border-navy-700 rounded-2xl shadow-sm p-5 space-y-5 ${
          fullscreen ? 'overflow-y-auto h-screen rounded-none' : ''
        }`}
      >
        <div className="grid grid-cols-1 md:grid-cols-4 gap-3 items-end">
          <div>
            <FieldLabel>Behavioral Assay</FieldLabel>
            <Select
              value={selectedAssayId ?? ''}
              disabled={status === 'running'}
              onChange={(e) => {
                const id = Number(e.target.value);
                setSelectedAssayId(id);
                const found = assays.find((a) => a.id === id);
                if (found) setSessionDurationSec(found.default_duration_sec);
              }}
            >
              {assays.map((a) => (
                <option key={a.id} value={a.id}>{a.name}</option>
              ))}
            </Select>
          </div>
          <div>
            <FieldLabel>Animal (Blinded Code Shown)</FieldLabel>
            <Select value={selectedSubjectId} onChange={(e) => setSelectedSubjectId(e.target.value)}>
              <option value="">— Select Animal —</option>
              {subjects.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.blinded_code ? `${s.blinded_code} (${s.blinded_group_code || '—'})` : s.animal_id}
                  {user?.role !== 'Observer' && s.blinded_code ? ` — ${s.animal_id}` : ''}
                </option>
              ))}
            </Select>
          </div>
          <div>
            <FieldLabel>Duration (seconds)</FieldLabel>
            <Input type="number" min={10} max={3600} disabled={status === 'running'} value={sessionDurationSec} onChange={(e) => setSessionDurationSec(Number(e.target.value))} />
          </div>
          <div className="flex items-center justify-end gap-2">
            <Button variant="outline" size="sm" onClick={() => setSoundOn((s) => !s)} title="Toggle audio feedback">
              {soundOn ? <Volume2 className="w-4 h-4" /> : <VolumeX className="w-4 h-4" />}
            </Button>
            <Button variant="outline" size="sm" onClick={toggleFullscreen} title="Toggle fullscreen arena mode">
              {fullscreen ? <Minimize2 className="w-4 h-4" /> : <Maximize2 className="w-4 h-4" />}
            </Button>
          </div>
        </div>

        {/* Master Timer Display */}
        <div className="rounded-xl bg-navy-900 text-white p-4 sm:p-6 flex flex-col md:flex-row md:items-center md:justify-between gap-4">
          <div className="min-w-0">
            <div className="text-xs text-teal-300 font-medium uppercase tracking-wider truncate">{activeAssay?.name || 'Behavioral Session'}</div>
            <div className="text-3xl sm:text-5xl font-bold font-mono tracking-tight tabular-nums mt-1">
              {formatTime(elapsedSec)} <span className="text-sm sm:text-lg font-normal text-slate-400">/ {formatTime(sessionDurationSec)}</span>
            </div>
            <div className="w-full md:w-96 h-2 rounded-full bg-navy-800 mt-3 overflow-hidden">
              <div className="h-full bg-teal-500 transition-all duration-100" style={{ width: `${pct}%` }} />
            </div>
          </div>

          <div className="grid grid-cols-3 sm:flex sm:flex-wrap items-center gap-2 sm:gap-2.5">
            {status !== 'running' ? (
              <Button size="lg" onClick={startOrResume} className="bg-teal-600 hover:bg-teal-500 min-h-[46px]">
                <Play className="w-4 h-4" /> {status === 'paused' ? 'Resume' : 'Start'}
              </Button>
            ) : (
              <Button size="lg" variant="secondary" onClick={pauseTimer} className="bg-amber-600 hover:bg-amber-500 min-h-[46px]">
                <Pause className="w-4 h-4" /> Pause
              </Button>
            )}
            <Button size="lg" variant="danger" onClick={stopTimer} disabled={status === 'idle'} className="min-h-[46px]">
              <Square className="w-4 h-4" /> Stop
            </Button>
            <Button size="lg" variant="secondary" onClick={resetTimer} className="border border-navy-600 text-white hover:bg-navy-700 min-h-[46px]">
              <RotateCcw className="w-4 h-4" /> Reset
            </Button>
          </div>
        </div>

        {/* Touchscreen Event Controls */}
        {activeAssay && (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
            {activeAssay.parameters.map((param) => {
              const isActive = activeStates[param.key] !== undefined;
              const stats = liveSummary[param.key] || { dur: 0, freq: 0 };
              return (
                <button
                  key={param.key}
                  type="button"
                  disabled={status !== 'running'}
                  onClick={() => triggerParam(param)}
                  className={`p-4 sm:p-5 min-h-[88px] rounded-xl border-2 text-left transition-all active:scale-[0.98] disabled:opacity-60 touch-manipulation ${
                    isActive
                      ? 'text-white shadow-lg ring-4 ring-teal-500/20'
                      : 'bg-slate-50 dark:bg-navy-950 border-slate-200 dark:border-navy-700 hover:border-teal-500'
                  }`}
                  style={isActive ? { backgroundColor: param.color, borderColor: param.color } : undefined}
                >
                  <div className="flex items-center justify-between">
                    <span className="text-base font-bold">{param.label}</span>
                    <span className={`text-[11px] font-mono px-2 py-0.5 rounded ${isActive ? 'bg-white/20 text-white' : 'bg-slate-200 dark:bg-navy-800 text-slate-700 dark:text-slate-200'}`}>
                      {param.shortcut ? `Key ${param.shortcut}` : param.type}
                    </span>
                  </div>
                  <div className={`flex items-center gap-3 mt-2 text-xs tabular-nums ${isActive ? 'text-white/90' : 'text-slate-500 dark:text-slate-400'}`}>
                    <span className="uppercase font-semibold">{param.type === 'state' ? (isActive ? 'ACTIVE' : 'State') : 'Counter'}</span>
                    {param.type === 'state' && <span>Duration: <strong>{stats.dur.toFixed(1)}s</strong></span>}
                    <span>Count: <strong>{stats.freq}</strong></span>
                  </div>
                  {param.mutex_group && (
                    <div className={`text-[10px] mt-1 ${isActive ? 'text-white/80' : 'text-slate-400'}`}>
                      Mutually exclusive group: {param.mutex_group}
                    </div>
                  )}
                </button>
              );
            })}
          </div>
        )}

        {/* Save Bar */}
        <div className="flex flex-col sm:flex-row items-stretch sm:items-center gap-3 pt-2 border-t border-slate-100 dark:border-navy-800">
          <Input
            placeholder="Session observer notes (optional)…"
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
            className="flex-1"
          />
          <Button onClick={handleSaveSession} disabled={elapsedSec === 0 && events.length === 0}>
            <Save className="w-4 h-4" /> Save Session ({events.length} events)
          </Button>
        </div>
      </div>

      {/* Saved Sessions History */}
      <Card title={`Saved Behavioral Sessions (${sessions.length})`} subtitle="Click a session to inspect raw timestamps or record audited amendments">
        {sessions.length === 0 ? (
          <p className="text-xs text-slate-500 py-6 text-center">No behavioral sessions recorded yet for this project.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead>
                <tr className="text-left border-b border-slate-200 dark:border-navy-700 text-slate-500">
                  <th className="py-2 pr-3">Session ID</th>
                  <th className="py-2 pr-3">Assay</th>
                  <th className="py-2 pr-3">Animal / Blinded Code</th>
                  <th className="py-2 pr-3">Group Code</th>
                  <th className="py-2 pr-3">Elapsed</th>
                  <th className="py-2 pr-3">Events</th>
                  <th className="py-2 pr-3">Status</th>
                  <th className="py-2 text-right">Log</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-navy-800">
                {sessions.map((s) => (
                  <tr key={s.id}>
                    <td className="py-2.5 pr-3 font-mono font-medium">{s.session_code}</td>
                    <td className="py-2.5 pr-3">{s.assay_name}</td>
                    <td className="py-2.5 pr-3 font-mono text-teal-700 dark:text-teal-300">{s.blinded_animal_code || s.animal_id}</td>
                    <td className="py-2.5 pr-3"><Badge tone="navy">{s.blinded_group_code || '—'}</Badge></td>
                    <td className="py-2.5 pr-3 tabular-nums">{s.elapsed_sec.toFixed(1)}s</td>
                    <td className="py-2.5 pr-3 tabular-nums">{s.event_count}</td>
                    <td className="py-2.5 pr-3"><Badge tone={s.status === 'amended' ? 'amber' : 'green'}>{s.status}</Badge></td>
                    <td className="py-2.5 text-right">
                      <Button variant="outline" size="sm" onClick={() => openSessionDetail(s.id)}>Inspect</Button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      {/* Session Event Log & Amendment Modal */}
      <Modal open={Boolean(detailModal)} onClose={() => setDetailModal(null)} title={`Session Log — ${detailModal?.session_code}`} size="xl">
        {detailModal && (
          <div className="space-y-4 text-xs">
            <div className="flex flex-wrap gap-2">
              <Badge tone="teal">{detailModal.assay_name}</Badge>
              <Badge tone="navy">Animal: {detailModal.blinded_animal_code || detailModal.animal_id}</Badge>
              <Badge tone="neutral">Duration: {detailModal.elapsed_sec.toFixed(2)}s</Badge>
            </div>
            <table className="w-full">
              <thead>
                <tr className="text-left border-b text-slate-500">
                  <th className="py-1.5 pr-2">Event</th>
                  <th className="py-1.5 pr-2">Type</th>
                  <th className="py-1.5 pr-2">Start (s)</th>
                  <th className="py-1.5 pr-2">End (s)</th>
                  <th className="py-1.5 pr-2">Duration (s)</th>
                  <th className="py-1.5 pr-2">Origin</th>
                  {(user?.role === 'PI' || user?.role === 'Researcher') && <th className="py-1.5 text-right">Amend</th>}
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-navy-800 tabular-nums">
                {detailModal.events.map((e: any) => (
                  <tr key={e.id}>
                    <td className="py-1.5 pr-2 font-medium">{e.event_label}</td>
                    <td className="py-1.5 pr-2">{e.event_type}</td>
                    <td className="py-1.5 pr-2">{e.start_time_sec.toFixed(2)}</td>
                    <td className="py-1.5 pr-2">{e.end_time_sec.toFixed(2)}</td>
                    <td className="py-1.5 pr-2">{e.duration_sec.toFixed(2)}</td>
                    <td className="py-1.5 pr-2">
                      {e.is_original ? <Badge tone="green">Original</Badge> : <Badge tone="amber">Amended (v{e.revision_count + 1})</Badge>}
                    </td>
                    {(user?.role === 'PI' || user?.role === 'Researcher') && (
                      <td className="py-1.5 text-right">
                        <Button size="sm" variant="ghost" onClick={() => { setAmendEvent(e); setAmendEnd(String(e.end_time_sec)); setAmendReason(''); }}>
                          Edit
                        </Button>
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>

            {amendEvent && (
              <form onSubmit={handleAmendSubmit} className="p-3 rounded-lg bg-amber-50 dark:bg-amber-950/40 border border-amber-200 dark:border-amber-700 space-y-2">
                <div className="font-semibold">Amend Event: {amendEvent.event_label} (Original value preserved in revision log)</div>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                  <div><FieldLabel>New End Time (s)</FieldLabel><Input type="number" step="0.01" value={amendEnd} onChange={(e) => setAmendEnd(e.target.value)} required /></div>
                  <div><FieldLabel required>Correction Reason</FieldLabel><Input value={amendReason} onChange={(e) => setAmendReason(e.target.value)} required minLength={3} placeholder="Verified timestamp on video" /></div>
                </div>
                <div className="flex gap-2 justify-end">
                  <Button size="sm" variant="outline" type="button" onClick={() => setAmendEvent(null)}>Cancel</Button>
                  <Button size="sm" type="submit">Save Audited Amendment</Button>
                </div>
              </form>
            )}
          </div>
        )}
      </Modal>

      {/* Custom Assay Modal */}
      <Modal open={customOpen} onClose={() => setCustomOpen(false)} title="Create User-Defined Behavioral Assay">
        <form onSubmit={handleCreateCustomAssay} className="space-y-3">
          <div className="grid grid-cols-2 gap-3">
            <div><FieldLabel required>Assay Name</FieldLabel><Input value={customForm.name} onChange={(e) => setCustomForm({ ...customForm, name: e.target.value })} placeholder="Hot Plate Test" required /></div>
            <div><FieldLabel required>Short Code</FieldLabel><Input value={customForm.code} onChange={(e) => setCustomForm({ ...customForm, code: e.target.value })} placeholder="HPT" required /></div>
          </div>
          <div><FieldLabel>Default Duration (s)</FieldLabel><Input type="number" min={10} value={customForm.default_duration_sec} onChange={(e) => setCustomForm({ ...customForm, default_duration_sec: e.target.value })} /></div>
          <div>
            <FieldLabel required>Parameters (comma-separated, format: Label:state or Label:count)</FieldLabel>
            <Input value={customForm.params_raw} onChange={(e) => setCustomForm({ ...customForm, params_raw: e.target.value })} required />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <Button variant="outline" type="button" onClick={() => setCustomOpen(false)}>Cancel</Button>
            <Button type="submit">Create Assay</Button>
          </div>
        </form>
      </Modal>
    </div>
  );
};
