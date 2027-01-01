import React, { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react';
import { apiFetch, getStoredToken, setMutationListener, setStoredToken } from '../api';
import { NavRoute, Project, ProjectInvitation, User } from '../types';

interface Toast {
  id: number;
  message: string;
  tone: 'success' | 'error' | 'info';
}

export interface UndoState {
  available: boolean;
  stack_count: number;
  window_seconds?: number;
  entry: {
    id: number;
    tab: string;
    label: string;
    project_id: number | null;
    action_type: string;
    created_at: string;
    expires_in_sec?: number;
  } | null;
}

const UNDO_SESSION_KEY = 'prelab_undo_session_active';

export interface LocalUndoHandler {
  label: string;
  undo: () => void;
}

interface AppContextValue {
  user: User | null;
  authLoading: boolean;
  login: (email: string, password: string) => Promise<void>;
  register: (payload: {
    email: string;
    full_name: string;
    password: string;
    role: 'PI' | 'Researcher' | 'Observer';
    institution?: string;
    department?: string;
    invite_token?: string;
  }) => Promise<void>;
  logout: () => void;
  projects: Project[];
  activeProject: Project | null;
  setActiveProjectId: (id: number) => void;
  refreshProjects: () => Promise<void>;
  pendingInvites: ProjectInvitation[];
  refreshPendingInvites: () => Promise<void>;
  route: NavRoute;
  setRoute: (r: NavRoute) => void;
  darkMode: boolean;
  toggleDarkMode: () => void;
  toast: (message: string, tone?: 'success' | 'error' | 'info') => void;
  undoState: UndoState;
  undoSecondsLeft: number;
  undoBusy: boolean;
  localUndoLabel: string | null;
  triggerUndo: () => Promise<void>;
  refreshUndoState: () => Promise<void>;
  setLocalUndo: (handler: LocalUndoHandler | null) => void;
  dataVersion: number;
}

const AppContext = createContext<AppContextValue | null>(null);

export const AppProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [user, setUser] = useState<User | null>(null);
  const [authLoading, setAuthLoading] = useState(true);
  const [projects, setProjects] = useState<Project[]>([]);
  const [pendingInvites, setPendingInvites] = useState<ProjectInvitation[]>([]);
  const [activeProjectId, setActiveProjectIdState] = useState<number | null>(() => {
    const saved = localStorage.getItem('prelab_active_project_id');
    return saved ? Number(saved) : null;
  });
  const [route, setRoute] = useState<NavRoute>('overview');
  const [darkMode, setDarkMode] = useState<boolean>(() => localStorage.getItem('prelab_theme') === 'dark');
  const [toasts, setToasts] = useState<Toast[]>([]);
  const [undoState, setUndoState] = useState<UndoState>({ available: false, stack_count: 0, entry: null });
  const [undoSecondsLeft, setUndoSecondsLeft] = useState<number>(0);
  const [undoDeadlineMs, setUndoDeadlineMs] = useState<number | null>(null);
  const [undoBusy, setUndoBusy] = useState(false);
  const [dataVersion, setDataVersion] = useState(0);
  const localUndoRef = useRef<LocalUndoHandler | null>(null);
  const [localUndoLabel, setLocalUndoLabel] = useState<string | null>(null);

  const setLocalUndo = useCallback((handler: LocalUndoHandler | null) => {
    localUndoRef.current = handler;
    setLocalUndoLabel(handler ? handler.label : null);
  }, []);

  const resetLocalUndoState = useCallback(() => {
    setUndoState({ available: false, stack_count: 0, entry: null });
    setUndoDeadlineMs(null);
    setUndoSecondsLeft(0);
  }, []);

  const refreshUndoState = useCallback(async () => {
    if (!getStoredToken()) {
      resetLocalUndoState();
      return;
    }
    try {
      const state = await apiFetch<UndoState>('/undo/latest');
      if (state.available && state.entry && (state.entry.expires_in_sec ?? 0) > 0) {
        const secs = state.entry.expires_in_sec ?? 60;
        setUndoState(state);
        setUndoDeadlineMs(Date.now() + secs * 1000);
        setUndoSecondsLeft(secs);
      } else {
        resetLocalUndoState();
      }
    } catch {
      // ignore transient network errors
    }
  }, [resetLocalUndoState]);

  // Live 1-minute countdown: automatically disables Undo the instant 60s expires
  useEffect(() => {
    if (!undoDeadlineMs) return;
    const tick = () => {
      const rem = Math.max(0, Math.ceil((undoDeadlineMs - Date.now()) / 1000));
      setUndoSecondsLeft(rem);
      if (rem <= 0) {
        resetLocalUndoState();
      }
    };
    tick();
    const id = setInterval(tick, 1000);
    return () => clearInterval(id);
  }, [undoDeadlineMs, resetLocalUndoState]);

  const toast = useCallback((message: string, tone: 'success' | 'error' | 'info' = 'info') => {
    const id = Date.now() + Math.random();
    setToasts((prev) => [...prev, { id, message, tone }]);
    setTimeout(() => {
      setToasts((prev) => prev.filter((t) => t.id !== id));
    }, 4200);
  }, []);

  useEffect(() => {
    document.documentElement.classList.toggle('dark', darkMode);
    localStorage.setItem('prelab_theme', darkMode ? 'dark' : 'light');
  }, [darkMode]);

  const toggleDarkMode = () => setDarkMode((d) => !d);

  const setActiveProjectId = (id: number) => {
    setActiveProjectIdState(id);
    localStorage.setItem('prelab_active_project_id', String(id));
  };

  const refreshProjects = useCallback(async () => {
    try {
      const list = await apiFetch<Project[]>('/projects');
      setProjects(list);
      if (list.length > 0) {
        setActiveProjectIdState((curr) => {
          if (curr && list.some((p) => p.id === curr)) return curr;
          localStorage.setItem('prelab_active_project_id', String(list[0].id));
          return list[0].id;
        });
      }
    } catch {
      // handled by caller
    }
  }, []);

  const refreshPendingInvites = useCallback(async () => {
    if (!getStoredToken()) {
      setPendingInvites([]);
      return;
    }
    try {
      const list = await apiFetch<ProjectInvitation[]>('/sharing/invitations');
      setPendingInvites(list);
    } catch {
      // ignore
    }
  }, []);

  useEffect(() => {
    const init = async () => {
      const token = getStoredToken();
      if (!token) {
        setAuthLoading(false);
        return;
      }
      try {
        const me = await apiFetch<User>('/auth/me');
        setUser(me);
        await Promise.all([refreshProjects(), refreshPendingInvites()]);
        // sessionStorage is wiped automatically when the user closes the web tab/window.
        // If reopening after close, clear old undo entries so Undo starts disabled.
        const isSameTabSession = sessionStorage.getItem(UNDO_SESSION_KEY) === '1';
        sessionStorage.setItem(UNDO_SESSION_KEY, '1');
        if (!isSameTabSession) {
          resetLocalUndoState();
          apiFetch('/undo/clear', { method: 'POST' }).catch(() => {});
        } else {
          await refreshUndoState();
        }
      } catch {
        setStoredToken(null);
      } finally {
        setAuthLoading(false);
      }
    };
    init();
  }, [refreshProjects, refreshUndoState, resetLocalUndoState]);

  // Debounced refresh of the global Undo button after any mutating API call (prevents request storms on batch saves)
  useEffect(() => {
    let timer: ReturnType<typeof setTimeout> | null = null;
    setMutationListener((path) => {
      if (
        path.startsWith('/auth') ||
        path.startsWith('/undo') ||
        path.includes('/quick-calculate') ||
        path.includes('/dilution') ||
        path.includes('/convert-unit') ||
        path.includes('/sex-id/analyze')
      ) {
        return;
      }
      if (timer) clearTimeout(timer);
      timer = setTimeout(() => {
        refreshUndoState();
      }, 400);
    });
    return () => {
      if (timer) clearTimeout(timer);
      setMutationListener(null);
    };
  }, [refreshUndoState]);

  const triggerUndo = useCallback(async () => {
    if (undoBusy) return;
    // If active page registered a live in-memory undo (e.g., last event tapped in Behavioral Arena), run it first
    if (localUndoRef.current) {
      const lbl = localUndoRef.current.label;
      localUndoRef.current.undo();
      toast(`Undone: ${lbl}`, 'info');
      return;
    }
    if (!undoState.available || undoSecondsLeft <= 0) {
      resetLocalUndoState();
      toast('Undo window expired (available only for 1 minute after an action).', 'info');
      return;
    }
    setUndoBusy(true);
    try {
      const res = await apiFetch<{ ok: boolean; tab: string; label: string; project_id: number | null; message: string }>(
        '/undo/pop',
        { method: 'POST' }
      );
      toast(res.message || `Undone: ${res.label}`, 'success');
      await refreshProjects();
      if (res.project_id) {
        setActiveProjectIdState(res.project_id);
        localStorage.setItem('prelab_active_project_id', String(res.project_id));
      }
      setDataVersion((v) => v + 1);
      window.dispatchEvent(new CustomEvent('prelab:data-changed', { detail: res }));
      await refreshUndoState();
    } catch (err: any) {
      toast(err?.message || 'Could not undo last action.', 'error');
      await refreshUndoState();
    } finally {
      setUndoBusy(false);
    }
  }, [undoBusy, undoState.available, undoSecondsLeft, refreshProjects, refreshUndoState, resetLocalUndoState, toast]);

  // Global Ctrl+Z / Cmd+Z shortcut (skipped while typing inside form inputs so native text undo works)
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && !e.shiftKey && e.key.toLowerCase() === 'z') {
        const tag = (document.activeElement?.tagName || '').toLowerCase();
        if (tag === 'input' || tag === 'textarea' || tag === 'select' || (document.activeElement as HTMLElement | null)?.isContentEditable) {
          return;
        }
        if (user && (localUndoRef.current || (undoState.available && undoSecondsLeft > 0))) {
          e.preventDefault();
          triggerUndo();
        }
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [user, undoState.available, undoSecondsLeft, triggerUndo]);

  const login = async (email: string, password: string) => {
    localStorage.removeItem('prelab_active_project_id');
    setActiveProjectIdState(null);
    setProjects([]);
    const data = await apiFetch<{ access_token: string; user: User }>('/auth/login', {
      method: 'POST',
      body: JSON.stringify({ email, password }),
    });
    setStoredToken(data.access_token);
    setUser(data.user);
    sessionStorage.setItem(UNDO_SESSION_KEY, '1');
    resetLocalUndoState();
    await Promise.all([refreshProjects(), refreshPendingInvites()]);
    toast(`Signed in as ${data.user.full_name}`, 'success');
  };

  const register = async (payload: {
    email: string;
    full_name: string;
    password: string;
    role: 'PI' | 'Researcher' | 'Observer';
    institution?: string;
    department?: string;
    invite_token?: string;
  }) => {
    localStorage.removeItem('prelab_active_project_id');
    setActiveProjectIdState(null);
    setProjects([]);
    const data = await apiFetch<{ access_token: string; user: User }>('/auth/register', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
    setStoredToken(data.access_token);
    setUser(data.user);
    sessionStorage.setItem(UNDO_SESSION_KEY, '1');
    resetLocalUndoState();
    await Promise.all([refreshProjects(), refreshPendingInvites()]);
    toast('Account created successfully', 'success');
  };

  const logout = () => {
    if (getStoredToken()) {
      apiFetch('/undo/clear', { method: 'POST' }).catch(() => {});
    }
    sessionStorage.removeItem(UNDO_SESSION_KEY);
    localStorage.removeItem('prelab_active_project_id');
    setStoredToken(null);
    setUser(null);
    setProjects([]);
    setPendingInvites([]);
    setActiveProjectIdState(null);
    resetLocalUndoState();
    setLocalUndo(null);
    setRoute('overview');
  };

  const activeProject = projects.find((p) => p.id === activeProjectId) ?? projects[0] ?? null;

  return (
    <AppContext.Provider
      value={{
        user,
        authLoading,
        login,
        register,
        logout,
        projects,
        activeProject,
        setActiveProjectId,
        refreshProjects,
        pendingInvites,
        refreshPendingInvites,
        route,
        setRoute,
        darkMode,
        toggleDarkMode,
        toast,
        undoState,
        undoSecondsLeft,
        undoBusy,
        localUndoLabel,
        triggerUndo,
        refreshUndoState,
        setLocalUndo,
        dataVersion,
      }}
    >
      {children}
      {/* Toast Notifications */}
      <div className="fixed bottom-4 right-4 z-[90] flex flex-col gap-2 max-w-sm no-print">
        {toasts.map((t) => (
          <div
            key={t.id}
            className={`px-4 py-2.5 rounded-lg shadow-lg text-sm font-medium border transition-all ${
              t.tone === 'error'
                ? 'bg-red-600 text-white border-red-700'
                : t.tone === 'success'
                ? 'bg-teal-700 text-white border-teal-800'
                : 'bg-navy-800 text-white border-navy-700'
            }`}
          >
            {t.message}
          </div>
        ))}
      </div>
    </AppContext.Provider>
  );
};

export function useApp() {
  const ctx = useContext(AppContext);
  if (!ctx) throw new Error('useApp must be used within AppProvider');
  return ctx;
}
