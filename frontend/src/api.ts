const BASE = (import.meta as any).env?.VITE_API_URL || 'http://localhost:8000';
export const token = () => localStorage.getItem('ca_token');
export async function api(path: string, opts: RequestInit = {}) {
  const h: any = { ...(opts.headers || {}) };
  const t = token(); if (t) h.Authorization = `Bearer ${t}`;
  if (opts.body && typeof opts.body === 'string') h['Content-Type'] = 'application/json';
  const r = await fetch(`${BASE}${path}`, { ...opts, headers: h });
  if (!r.ok) { let m = r.statusText; try { const j = await r.json(); m = j.detail || JSON.stringify(j); } catch {} throw new Error(m); }
  return r.json();
}
export const j = (body: any) => JSON.stringify(body);
