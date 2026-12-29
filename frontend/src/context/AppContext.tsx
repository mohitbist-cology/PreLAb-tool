import React, { createContext, useCallback, useContext, useEffect, useState } from 'react';
import { apiFetch, getStoredToken, setStoredToken } from '../api';
import { NavRoute, Project, User } from '../types';

interface Toast {
  id: number;
  message: string;
  tone: 'success' | 'error' | 'info';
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
  }) => Promise<void>;
  logout: () => void;
  projects: Project[];
  activeProject: Project | null;
  setActiveProjectId: (id: number) => void;
  refreshProjects: () => Promise<void>;
  route: NavRoute;
  setRoute: (r: NavRoute) => void;
  darkMode: boolean;
  toggleDarkMode: () => void;
  toast: (message: string, tone?: 'success' | 'error' | 'info') => void;
}

const AppContext = createContext<AppContextValue | null>(null);

export const AppProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [user, setUser] = useState<User | null>(null);
  const [authLoading, setAuthLoading] = useState(true);
  const [projects, setProjects] = useState<Project[]>([]);
  const [activeProjectId, setActiveProjectIdState] = useState<number | null>(() => {
    const saved = localStorage.getItem('prelab_active_project_id');
    return saved ? Number(saved) : null;
  });
  const [route, setRoute] = useState<NavRoute>('overview');
  const [darkMode, setDarkMode] = useState<boolean>(() => localStorage.getItem('prelab_theme') === 'dark');
  const [toasts, setToasts] = useState<Toast[]>([]);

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
        await refreshProjects();
      } catch {
        setStoredToken(null);
      } finally {
        setAuthLoading(false);
      }
    };
    init();
  }, [refreshProjects]);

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
    await refreshProjects();
    toast(`Signed in as ${data.user.full_name}`, 'success');
  };

  const register = async (payload: {
    email: string;
    full_name: string;
    password: string;
    role: 'PI' | 'Researcher' | 'Observer';
    institution?: string;
    department?: string;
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
    await refreshProjects();
    toast('Account created successfully', 'success');
  };

  const logout = () => {
    localStorage.removeItem('prelab_active_project_id');
    setStoredToken(null);
    setUser(null);
    setProjects([]);
    setActiveProjectIdState(null);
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
        route,
        setRoute,
        darkMode,
        toggleDarkMode,
        toast,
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
