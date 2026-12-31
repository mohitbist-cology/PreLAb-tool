const API_BASE = '/api/v1';

type MutationListener = (path: string, method: string) => void;
let mutationListener: MutationListener | null = null;

export function setMutationListener(fn: MutationListener | null) {
  mutationListener = fn;
}

export function getStoredToken(): string | null {
  return localStorage.getItem('prelab_token');
}

export function setStoredToken(token: string | null) {
  if (token) localStorage.setItem('prelab_token', token);
  else localStorage.removeItem('prelab_token');
}

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

export async function apiFetch<T = any>(
  path: string,
  options: RequestInit = {}
): Promise<T> {
  const token = getStoredToken();
  const headers: Record<string, string> = {
    ...(options.headers as Record<string, string> | undefined),
  };
  if (token) headers['Authorization'] = `Bearer ${token}`;
  if (!(options.body instanceof FormData) && !headers['Content-Type']) {
    headers['Content-Type'] = 'application/json';
  }

  const res = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
  });

  if (!res.ok) {
    let msg = `Request failed (${res.status})`;
    try {
      const err = await res.json();
      msg = typeof err.detail === 'string' ? err.detail : JSON.stringify(err.detail || err);
    } catch {
      // ignore json parse error
    }
    throw new ApiError(msg, res.status);
  }

  if (res.status === 204) {
    const method = (options.method || 'GET').toUpperCase();
    if (mutationListener && ['POST', 'PUT', 'PATCH', 'DELETE'].includes(method)) {
      mutationListener(path, method);
    }
    return undefined as T;
  }
  const data = await res.json();
  const method = (options.method || 'GET').toUpperCase();
  if (mutationListener && ['POST', 'PUT', 'PATCH', 'DELETE'].includes(method)) {
    mutationListener(path, method);
  }
  return data;
}

export async function apiDownload(path: string, fallbackFilename: string): Promise<void> {
  const token = getStoredToken();
  const headers: Record<string, string> = {};
  if (token) headers['Authorization'] = `Bearer ${token}`;
  const res = await fetch(`${API_BASE}${path}`, { headers });
  if (!res.ok) {
    let msg = `Download failed (${res.status})`;
    try {
      const err = await res.json();
      msg = err.detail || msg;
    } catch {
      // ignore
    }
    throw new ApiError(msg, res.status);
  }
  const blob = await res.blob();
  const disposition = res.headers.get('Content-Disposition') || '';
  const match = disposition.match(/filename="?([^"]+)"?/i);
  const filename = match ? match[1] : fallbackFilename;

  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
