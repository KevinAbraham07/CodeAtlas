import { useEffect, useMemo, useState, type ReactNode } from 'react';
import { Routes, Route, Link, useParams, useNavigate, NavLink, useSearchParams } from 'react-router-dom';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { ReactFlow, Background, Controls, MiniMap, type Node, type Edge } from '@xyflow/react';
import { PieChart, Pie, Cell, BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer } from 'recharts';
import { api, j } from './api';
import type { Repo, FileItem, Profile } from './types';

const COLORS = ['#e38974', '#9ec3d6', '#8fbfa4', '#e4bc74', '#d4a294', '#7f9e90', '#c98b74', '#d7c094'];
const langColor = (l: string) =>
  l === 'python' ? '#e4bc74' : l === 'typescript' ? '#9ec3d6' : l === 'javascript' ? '#e38974' : '#9a8b7b';

function Mark() {
  return (
    <svg className="mark" viewBox="0 0 36 36" aria-hidden>
      <circle cx="18" cy="18" r="16.25" fill="none" stroke="currentColor" strokeWidth="1.25" />
      <path d="M18 4.5 L20.4 18 L18 31.5 L15.6 18 Z" fill="currentColor" />
      <path d="M4.5 18 H31.5" stroke="currentColor" strokeWidth="1" />
      <circle cx="18" cy="18" r="2.15" fill="#0e0d0b" stroke="currentColor" strokeWidth="1" />
    </svg>
  );
}

function Stamp({ status }: { status?: string }) {
  const s = (status || 'pending').toLowerCase();
  const tone = s === 'completed' || s === 'parsed' ? 'ok' : s === 'failed' ? 'bad' : 'wait';
  return <span className={`stamp ${tone}`}>{s}</span>;
}

function Shell({ children }: { children: ReactNode }) {
  const nav = useNavigate();
  const signedIn = !!localStorage.getItem('ca_token');
  const out = () => {
    localStorage.removeItem('ca_token');
    nav('/login');
  };
  return (
    <div>
      <header className="mast">
        <div className="mast-inner">
          <Link to="/" className="brand">
            <Mark />
            <span>Code<em>Atlas</em></span>
          </Link>
          <nav className="mast-nav">
            <Link to="/app">Repositories</Link>
            {signedIn ? (
              <button className="linkish" onClick={out}>Sign out</button>
            ) : (
              <Link to="/login" className="btn-line" style={{ padding: '0.35rem 0.7rem' }}>Sign in</Link>
            )}
          </nav>
        </div>
      </header>
      <main className="page">{children}</main>
    </div>
  );
}

function Constellation() {
  return (
    <svg className="constellation" viewBox="0 0 440 148" aria-hidden>
      <line x1="36" y1="46" x2="150" y2="28" />
      <line x1="150" y1="28" x2="248" y2="96" />
      <line x1="150" y1="28" x2="318" y2="40" />
      <line x1="248" y1="96" x2="392" y2="112" />
      <line x1="318" y1="40" x2="392" y2="112" />
      <circle cx="36" cy="46" r="5" />
      <circle cx="150" cy="28" r="5" />
      <circle cx="248" cy="96" r="5" />
      <circle cx="318" cy="40" r="5" />
      <circle cx="392" cy="112" r="5" />
      <text x="46" y="42">app.py</text>
      <text x="162" y="24">routes.ts</text>
      <text x="214" y="122">models.py</text>
      <text x="330" y="34">db.py</text>
      <text x="338" y="136">cli.js</text>
    </svg>
  );
}

function Landing() {
  const [url, setUrl] = useState('');
  const [branch, setBranch] = useState('main');
  const [aiOn, setAiOn] = useState(true);
  const [msg, setMsg] = useState('');
  const nav = useNavigate();
  const imp = useMutation({
    mutationFn: async () => api('/api/v1/repositories/github', { method: 'POST', body: j({ repository_url: url, branch, llm_enabled: aiOn }) }),
    onSuccess: (d: any) => nav(`/app/${d.repository_id}`),
    onError: (e: any) => setMsg(e.message),
  });
  const up = useMutation({
    mutationFn: async (f: File) => {
      const fd = new FormData();
      fd.append('file', f);
      fd.append('llm_enabled', String(aiOn));
      return api('/api/v1/repositories/upload', { method: 'POST', body: fd });
    },
    onSuccess: (d: any) => nav(`/app/${d.repository_id}`),
    onError: (e: any) => setMsg(e.message),
  });
  return (
    <Shell>
      <section className="hero">
        <div>
          <p className="kicker">Field plate · Python, JavaScript, TypeScript</p>
          <h1 className="display">Know which file<br />actually holds<br />the <em>structure.</em></h1>
          <p className="lede">
            CodeAtlas draws a dependency graph it can defend. Imports are resolved to real files, cycles stay visible,
            and every explanation points at a path and a line range. The model is only allowed to read the map. It does not get to invent edges.
          </p>
          <Constellation />
        </div>
        <div className="slip">
          <p className="kicker">Import</p>
          <h2>Bring a repository in.</h2>
          <label className="slip-label" htmlFor="repo-url">Public GitHub URL</label>
          <div className="row">
            <input id="repo-url" className="field" placeholder="https://github.com/owner/project" value={url} onChange={e => setUrl(e.target.value)} />
          </div>
          <label className="slip-label" htmlFor="repo-branch">Branch</label>
          <div className="row">
            <input id="repo-branch" className="field branch" value={branch} onChange={e => setBranch(e.target.value)} placeholder="branch" />
            <button className="btn" disabled={!url || imp.isPending} onClick={() => imp.mutate()}>{imp.isPending ? 'Importing…' : 'Analyse'}</button>
          </div>
          <div className="or-row">or a zip</div>
          <label className="btn-line" style={{ width: '100%' }}>
            {up.isPending ? 'Uploading…' : 'Upload a ZIP archive'}
            <input type="file" accept=".zip" hidden onChange={e => e.target.files?.[0] && up.mutate(e.target.files[0])} />
          </label>
          <label style={{ display: 'flex', gap: '0.5rem', alignItems: 'flex-start', marginTop: '0.9rem', fontSize: '0.85rem', color: 'var(--soft)' }}>
            <input type="checkbox" checked={aiOn} onChange={e => setAiOn(e.target.checked)} style={{ marginTop: '0.2rem' }} />
            <span>Use AI explanations for this repository — code is sent to the configured AI provider (Groq/Gemini). You can turn this off per repository later.</span>
          </label>
          {msg && <p className="err">{msg} — sign in first if needed.</p>}
          <p className="fine">Repository code is never executed. ZIP archives are extracted with size and path-traversal limits.</p>
        </div>
      </section>
      <section className="index">
        {[
          ['01', 'Deterministic graph', 'Python AST and a line-aware JavaScript / TypeScript parse resolve imports onto real files. Cycles are kept. External packages stay outside the graph.'],
          ['02', 'File intelligence', 'Purpose, responsibilities, architectural role, and the line ranges those claims rest on — for every supported file. If a profile cannot be made, the file is shown without a made-up story.'],
          ['03', 'Impact & answers', 'Reverse traversal produces an explainable score, not a defect probability. The assistant answers from retrieved code and cites the files it used.'],
        ].map(([n, t, d]) => (
          <article key={n}>
            <span className="num">{n}</span>
            <h3>{t}</h3>
            <p>{d}</p>
          </article>
        ))}
      </section>
      <p className="colophon">Code is read, never run · Edges come from the parser, not the model</p>
    </Shell>
  );
}

function Auth({ mode }: { mode: string }) {
  const [email, setEmail] = useState('');
  const [pw, setPw] = useState('');
  const [err, setErr] = useState('');
  const nav = useNavigate();
  const m = useMutation({
    mutationFn: async () => api(`/api/v1/auth/${mode}`, { method: 'POST', body: j({ email, password: pw }) }),
    onSuccess: (d: any) => {
      localStorage.setItem('ca_token', d.access_token);
      nav('/app');
    },
    onError: (e: any) => setErr(e.message),
  });
  const register = mode === 'register';
  return (
    <Shell>
      <div className="auth-wrap slip">
        <p className="kicker">{register ? 'New plate' : 'Return'}</p>
        <h2>{register ? 'Create an account' : 'Sign in'}</h2>
        <form onSubmit={e => { e.preventDefault(); m.mutate(); }}>
          <input className="field" type="email" required autoComplete="email" placeholder="Email" value={email} onChange={e => setEmail(e.target.value)} />
          <input className="field" type="password" required autoComplete={register ? 'new-password' : 'current-password'} placeholder="Password (8+ chars)" value={pw} onChange={e => setPw(e.target.value)} />
          {err && <p className="err" style={{ marginTop: 0 }}>{err}</p>}
          <button className="btn" disabled={m.isPending}>{register ? 'Register' : 'Sign in'}</button>
        </form>
        <p className="switch">
          {register ? <>Already have an account? <Link to="/login">Sign in</Link></> : <>New here? <Link to="/register">Register</Link></>}
        </p>
      </div>
    </Shell>
  );
}

function Dashboard() {
  const q = useQuery({ queryKey: ['repos'], queryFn: () => api('/api/v1/repositories') });
  const nav = useNavigate();
  const qc = useQueryClient();
  const del = useMutation({
    mutationFn: (id: string) => api(`/api/v1/repositories/${id}`, { method: 'DELETE' }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['repos'] }),
  });
  if (q.isLoading) return <Shell><p className="wait">Fetching your repositories…</p></Shell>;
  if (q.isError) return <Shell><p className="err">Failed to load. {(q.error as Error).message}</p></Shell>;
  return (
    <Shell>
      <div className="page-head">
        <div>
          <p className="kicker">Your collection</p>
          <h1>Repositories</h1>
        </div>
        <Link to="/" className="btn">Import a repository</Link>
      </div>
      {!q.data?.length ? (
        <div className="empty">
          <p className="kicker">Empty shelf</p>
          <p>Nothing here yet. Import a public GitHub repository or a ZIP from the front plate.</p>
        </div>
      ) : (
        <table className="ledger">
          <thead>
            <tr>
              <th>Name</th>
              <th>Origin</th>
              <th>Files</th>
              <th>Status</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {q.data.map((r: Repo) => (
              <tr key={r.id} onClick={() => nav(`/app/${r.id}`)}>
                <td className="repo-name">{r.name}</td>
                <td className="soft">{r.source_type}{r.branch ? ` · ${r.branch}` : ''}</td>
                <td className="mono">{r.file_count ?? '—'}</td>
                <td>
                  <Stamp status={r.status} />
                  {r.error && <p className="err">{r.error}</p>}
                </td>
                <td>
                  <button className="linkish" onClick={e => { e.stopPropagation(); del.mutate(r.id); }}>Remove</button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </Shell>
  );
}

function RepoLayout() {
  const { id } = useParams();
  const { data: repo } = useQuery({ queryKey: ['repo', id], queryFn: () => api(`/api/v1/repositories/${id}`), refetchInterval: 3000 });
  const { data: analysis } = useQuery({
    queryKey: ['analysis', id],
    queryFn: () => api(`/api/v1/repositories/${id}/analysis`),
    refetchInterval: (q: any) => { const d = q.state.data; const j = d?.jobs?.[0]; return (d?.status === 'completed' || d?.status === 'failed' || !j || ['completed', 'failed', 'cancelled'].includes(j.status)) ? false : 3000; },
  });
  const job = analysis?.jobs?.[0];
  const qc = useQueryClient();
  const reanalyse = useMutation({
    mutationFn: () => api(`/api/v1/repositories/${id}/analyze`, { method: 'POST' }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['analysis', id] }); qc.invalidateQueries({ queryKey: ['repo', id] }); },
  });
  const busy = reanalyse.isPending || (!!job && job.status !== 'completed' && job.status !== 'failed' && job.status !== 'cancelled');
  const stop = useMutation({
    mutationFn: () => api(`/api/v1/jobs/${job.id}/stop`, { method: 'POST' }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['analysis', id] }); qc.invalidateQueries({ queryKey: ['repo', id] }); },
  });
  const aiToggle = useMutation({
    mutationFn: (next: boolean) => api(`/api/v1/repositories/${id}/settings`, { method: 'PATCH', body: j({ llm_enabled: next }) }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['repo', id] }); qc.invalidateQueries({ queryKey: ['stats', id] }); },
  });
  const aiEnabled = (repo as any)?.llm_enabled !== false;
  const tabs: [string, string][] = [['', 'Explorer'], ['graph', 'Graph'], ['impact', 'Impact'], ['chat', 'Assistant'], ['report', 'Report']];
  return (
    <Shell>
      <div className="page-head">
        <div>
          <p className="kicker">Repository {repo?.id ? repo.id.slice(0, 8) : ''}</p>
          <h1 className="repo-title">{repo?.name || 'Repository'}</h1>
          <p className="meta">
            {repo?.source_type} {repo?.branch && `· ${repo.branch}`} {repo?.commit_sha && <span className="mono">· {repo.commit_sha.slice(0, 8)}</span>}
            {' · '}
            <Stamp status={repo?.status || analysis?.status || '…'} />
          </p>
          {reanalyse.isError && <p className="err">Re-analysis failed to start: {(reanalyse.error as Error).message}</p>}
        </div>
        <div style={{ display: 'flex', gap: '0.5rem' }}>
          <button className="btn-line" disabled={aiToggle.isPending} onClick={() => aiToggle.mutate(!aiEnabled)}
            title={aiEnabled ? 'AI explanations ON — code is sent to the configured provider. Click to disable for this repo.' : 'AI explanations OFF — deterministic profiles only, no code leaves this server. Click to enable.'}
            style={aiEnabled ? undefined : { color: 'var(--rust)', borderColor: 'var(--rust)' }}>
            {aiToggle.isPending ? 'Saving…' : aiEnabled ? 'AI: On' : 'AI: Off'}
          </button>
          {busy && job && (
            <button className="btn-line" disabled={stop.isPending} onClick={() => stop.mutate()} style={{ color: 'var(--rust)', borderColor: 'var(--rust)' }} title="Stop this analysis (completed profiles are kept in cache)">
              {stop.isPending ? 'Stopping…' : '■ Stop analysis'}
            </button>
          )}
          <button className="btn-line" disabled={busy} onClick={() => reanalyse.mutate()} title={busy ? 'Analysis already running' : 'Re-run static analysis and regenerate AI profiles'}>
            {busy ? 'Analysing…' : '↻ Re-analyse'}
          </button>
        </div>
      </div>
      <nav className="tabs">
        {tabs.map(([s, l]) => (
          <NavLink key={l} to={`/app/${id}/${s}`} end={s === ''} className={({ isActive }) => (isActive ? 'on' : undefined)}>{l}</NavLink>
        ))}
      </nav>
      {job && job.status !== 'completed' && job.status !== 'failed' && (
        <div className="job">
          <div className="job-top"><span>{job.stage}…</span><span>{job.progress}%</span></div>
          <div className="track"><div style={{ width: `${job.progress}%` }} /></div>
        </div>
      )}
      {repo?.status === 'failed' && <p className="err">Analysis failed: {repo.error}</p>}
      <Routes>
        <Route index element={<DashboardStats id={id!} />} />
        <Route path="dashboard" element={<DashboardStats id={id!} />} />
        <Route path="graph" element={<GraphView id={id!} />} />
        <Route path="impact" element={<ImpactView id={id!} />} />
        <Route path="chat" element={<ChatView id={id!} />} />
        <Route path="report" element={<ReportView id={id!} />} />
      </Routes>
    </Shell>
  );
}

function DashboardStats({ id }: { id: string }) {
  const st = useQuery({ queryKey: ['stats', id], queryFn: () => api(`/api/v1/repositories/${id}/statistics`), refetchInterval: 3000 });
  const files = useQuery({ queryKey: ['files', id], queryFn: () => api(`/api/v1/repositories/${id}/files?page_size=500`) });
  const [sel, setSel] = useState<FileItem | null>(null);
  const [params] = useSearchParams();
  const wantedFile = params.get('file');
  useEffect(() => {
    if (wantedFile && files.data?.files && sel?.path !== wantedFile) {
      const hit = files.data.files.find((f: FileItem) => f.path === wantedFile);
      if (hit) setSel(hit);
    }
  }, [files.data, wantedFile, sel?.path]);
  const [src, setSrc] = useState('');
  const [search, setSearch] = useState('');
  const detail = useQuery({ queryKey: ['file', sel?.id], queryFn: () => api(`/api/v1/repositories/${id}/files/${sel!.id}`), enabled: !!sel });
  useEffect(() => {
    if (sel) api(`/api/v1/repositories/${id}/files/${sel.id}/source`).then((d: any) => setSrc(d.content)).catch((e: any) => setSrc(`// ${e?.message || 'source unavailable'}`));
  }, [sel, id]);
  const langs = useMemo(() => Object.entries(st.data?.language_distribution || {}).map(([name, value]) => ({ name, value })), [st.data]);
  const filtered = (files.data?.files || []).filter((f: FileItem) => f.path.toLowerCase().includes(search.toLowerCase()));
  if (st.isLoading) return <p className="wait">Reading the analysis…</p>;
  const stats: [string, any][] = [
    ['Total files', st.data?.total_files],
    ['Supported files', st.data?.supported_files],
    ['Internal dependencies', st.data?.dependency_count],
    ['Unresolved / external', `${st.data?.unresolved_count || 0} / ${st.data?.external_count || 0}`],
  ];
  return (
    <div>
      <div className="metrics">
        {stats.map(([k, v]) => (
          <article key={k}><div className="l">{k}</div><div className="n">{v ?? '—'}</div></article>
        ))}
      </div>
      <div className="charts">
        <section className="panel">
          <h3>Languages</h3>
          {langs.length ? (
            <div className="lang-split">
              <ResponsiveContainer>
                <PieChart>
                  <Pie data={langs} dataKey="value" nameKey="name" outerRadius={72} stroke="#181614" strokeWidth={2}>
                    {langs.map((_, i) => <Cell key={i} fill={COLORS[i % COLORS.length]} />)}
                  </Pie>
                  <Tooltip contentStyle={{ background: '#181614', border: '1px solid #6b5f54', color: '#f3ece3' }} />
                </PieChart>
              </ResponsiveContainer>
              <ul className="legend">
                {langs.map((l, i) => (
                  <li key={l.name}><span><i className="swatch" style={{ background: COLORS[i % COLORS.length] }} />{l.name}</span><span className="mono">{String(l.value)}</span></li>
                ))}
              </ul>
            </div>
          ) : <p className="soft tiny">No data yet — analysis may still be running.</p>}
        </section>
        <section className="panel">
          <h3>Most depended-upon files</h3>
          {st.data?.graph?.most_depended_upon?.length ? (
            <div style={{ height: 200 }}>
              <ResponsiveContainer>
                <BarChart data={st.data.graph.most_depended_upon.slice(0, 6)} layout="vertical" margin={{ left: 8, right: 12 }}>
                  <XAxis type="number" tick={{ fontSize: 11, fill: '#c9baa8' }} axisLine={{ stroke: '#342e29' }} tickLine={false} />
                  <YAxis type="category" dataKey="path" width={168} tick={{ fontSize: 10, fill: '#f3ece3' }} axisLine={false} tickLine={false} />
                  <Tooltip contentStyle={{ background: '#181614', border: '1px solid #6b5f54', color: '#f3ece3' }} />
                  <Bar dataKey="in_degree" fill="#9ec3d6" radius={0} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          ) : <p className="soft tiny">No internal dependencies detected yet.</p>}
        </section>
      </div>
      <div className="workbench">
        <section>
          <div className="file-search">
            <input className="field" placeholder="Search files…" value={search} onChange={e => setSearch(e.target.value)} />
          </div>
          {filtered.map((f: FileItem) => (
            <button key={f.id} onClick={() => setSel(f)} className={`filebtn ${sel?.id === f.id ? 'on' : ''}`}>
              <i className="dot" style={{ background: sel?.id === f.id ? '#181614' : langColor(f.language) }} />
              <span>{f.path}</span>
            </button>
          ))}
          {!filtered.length && <p className="placeholder">No files match.</p>}
        </section>
        <section>
          {src ? (
            <pre className="src">{src.split('\n').map((l: string, i: number) => (
              <div className="src-line" key={i}><span className="ln">{i + 1}</span>{l || ' '}</div>
            ))}</pre>
          ) : <p className="placeholder">Select a file to view source.</p>}
        </section>
        <section className="dossier">
          {!sel ? <p className="soft tiny">Select a file to see its intelligence profile.</p> : detail.isLoading ? <p className="wait" style={{ marginTop: 0 }}>Reading the profile…</p> : <FileProfileView f={sel} d={detail.data} />}
        </section>
      </div>
    </div>
  );
}

function FileProfileView({ f, d }: { f: FileItem; d: any }) {
  const p: Profile = d?.profile;
  return (
    <div>
      <h3>{f.path}</h3>
      <p className="tiny soft">{f.language} · {f.analysis_status} · {f.size_bytes} bytes</p>
      {!p || (!p.purpose && f.analysis_status !== 'completed') ? (
        <p className="err">No profile generated ({f.analysis_status}{f.parse_error ? `: ${f.parse_error}` : ''}). This file is shown without fabricated explanation.</p>
      ) : (
        <>
          <p className="role">{p.architectural_role || '—'}</p>
          <p>{p.purpose}</p>
          <p className="soft">{p.contribution}</p>
          <h4>Responsibilities</h4>
          <ol>{p.responsibilities.map((r: string) => <li key={r}>{r}</li>)}</ol>
          <h4>Dependencies ({d.dependencies?.length || 0})</h4>
          <p className="chip-list">{d.dependencies?.join(', ') || 'none'}</p>
          <h4>Dependents ({d.dependents?.length || 0})</h4>
          <p className="chip-list dependents">{d.dependents?.join(', ') || 'none'}</p>
          {(f.external_imports?.length || 0) > 0 && (
            <>
              <h4>External imports</h4>
              <p className="tiny soft mono">{(f.external_imports || []).join(', ')}</p>
            </>
          )}
          <h4>Evidence</h4>
          {p.evidence.map((e: any, i: number) => (
            <p className="evidence" key={i}>• {e.claim} — <span className="mono">{e.source_symbol}</span> lines {e.line_start}–{e.line_end}</p>
          ))}
          <p className="tiny soft" style={{ marginTop: '0.9rem' }}>Generated by {p.generation_method} · depth {d.dependency_depth}</p>
        </>
      )}
    </div>
  );
}

function GraphView({ id }: { id: string }) {
  const [lang, setLang] = useState('');
  const [rel, setRel] = useState('');
  const [search, setSearch] = useState('');
  const [sel, setSel] = useState<any>(null);
  const q = useQuery({
    queryKey: ['graph', id, lang, rel, search],
    queryFn: () => api(`/api/v1/repositories/${id}/graph?page_size=500&language=${lang}&relationship_type=${rel}&search=${encodeURIComponent(search)}`),
  });
  const nb = useQuery({
    queryKey: ['nb', sel?.id],
    queryFn: async () => {
      const path = sel.path || sel.id;
      const files = await api(`/api/v1/repositories/${id}/files?search=${encodeURIComponent(path)}`);
      const f = files.files.find((x: any) => x.path === path);
      return f ? api(`/api/v1/repositories/${id}/graph/neighborhood/${f.id}?depth=2`) : null;
    },
    enabled: !!sel,
  });
  const nodes: Node[] = (q.data?.nodes || []).map((n: any, i: number) => ({
    id: n.path,
    position: { x: (i % 10) * 240, y: Math.floor(i / 10) * 130 },
    data: { label: `${n.path.split('/').pop()} (${n.in_degree}←)`, language: n.language },
    style: {
      background: '#181614',
      color: '#f3ece3',
      border: '1px solid #6b5f54',
      borderLeft: `4px solid ${langColor(n.language)}`,
      borderRadius: 0,
      fontSize: 11,
      fontFamily: 'IBM Plex Sans, sans-serif',
      width: 200,
      padding: '6px 8px',
    },
  }));
  const edges: Edge[] = (q.data?.edges || []).map((e: any, i: number) => ({
    id: String(i),
    source: e.source,
    target: e.target,
    label: e.relationship_type === 'DYNAMIC_IMPORT' ? 'dynamic' : undefined,
    animated: e.relationship_type === 'DYNAMIC_IMPORT',
    style: { stroke: e.relationship_type === 'DYNAMIC_IMPORT' ? '#e38974' : '#a89888', strokeWidth: 1.15 },
    labelStyle: { fill: '#e38974', fontSize: 10, fontFamily: 'IBM Plex Mono, monospace' },
  }));
  return (
    <div>
      <div className="filters">
        <input className="field" style={{ width: '16rem' }} placeholder="Search nodes…" value={search} onChange={e => setSearch(e.target.value)} />
        <select className="field" value={lang} onChange={e => setLang(e.target.value)}>
          <option value="">All languages</option>
          <option>python</option>
          <option>javascript</option>
          <option>typescript</option>
        </select>
        <select className="field" value={rel} onChange={e => setRel(e.target.value)}>
          <option value="">All relationships</option>
          <option>IMPORTS</option>
          <option>REEXPORTS</option>
          <option>DYNAMIC_IMPORT</option>
        </select>
        <span className="count">{q.data?.total_nodes || 0} nodes · {q.data?.total_edges || 0} edges · grid layout</span>
      </div>
      {q.isLoading ? <p className="wait">Drawing the graph…</p> : !nodes.length ? (
        <div className="empty"><p className="kicker">No match</p><p>No nodes match these filters.</p></div>
      ) : (
        <div className="split">
          <div className="canvas">
            <ReactFlow className="atlas-flow" nodes={nodes} edges={edges} onNodeClick={(_, n) => setSel(n)} fitView defaultEdgeOptions={{ type: 'smoothstep' }}>
              <Background color="#3a342c" gap={22} size={1.1} />
              <Controls />
              <MiniMap
                maskColor="rgba(0,0,0,0.55)"
                nodeColor={(n) => langColor(String((n.data as any)?.language || ''))}
              />
            </ReactFlow>
          </div>
          <aside className="side">
            <p className="kicker">Neighbourhood</p>
            <h3>Depth 2</h3>
            {!sel ? (
              <p className="soft tiny" style={{ marginTop: '0.7rem' }}>Select a station on the plate. Search and filters above keep a large graph readable.</p>
            ) : (
              <div>
                <p className="path">{sel.id}</p>
                {nb.isLoading ? <p className="tiny" style={{ marginTop: '0.6rem' }}>Loading neighbourhood…</p> : nb.data ? (
                  <>
                    <p className="tiny soft" style={{ marginTop: '0.6rem' }}>{nb.data.nodes.length} files within two hops</p>
                    <ul>{nb.data.nodes.map((n: any) => <li key={n.id}>{n.path}</li>)}</ul>
                  </>
                ) : <p className="tiny" style={{ marginTop: '0.6rem' }}>No neighbourhood data.</p>}
              </div>
            )}
          </aside>
        </div>
      )}
    </div>
  );
}

function ImpactView({ id }: { id: string }) {
  const files = useQuery({ queryKey: ['files', id], queryFn: () => api(`/api/v1/repositories/${id}/files?page_size=500`) });
  const [fid, setFid] = useState('');
  const m = useMutation({ mutationFn: () => api(`/api/v1/repositories/${id}/files/${fid}/impact`, { method: 'POST' }) });
  const b = m.data?.score_breakdown;
  return (
    <div className="impact">
      <p className="kicker">Reverse traversal</p>
      <h2 className="repo-title" style={{ fontSize: '2.2rem' }}>Impact</h2>
      <p className="lede" style={{ marginTop: '0.7rem' }}>
        Walk upstream from one file. The score is a published heuristic — 0.4 direct dependents, 0.4 transitive reach, 0.2 centrality — not a probability that something is wrong.
      </p>
      <div className="row" style={{ maxWidth: '40rem' }}>
        <select className="field" value={fid} onChange={e => setFid(e.target.value)}>
          <option value="">Select a file…</option>
          {(files.data?.files || []).map((f: FileItem) => <option key={f.id} value={f.id}>{f.path}</option>)}
        </select>
        <button className="btn" disabled={!fid || m.isPending} onClick={() => m.mutate()}>{m.isPending ? 'Walking…' : 'Analyse impact'}</button>
      </div>
      {m.isError && <p className="err">{(m.error as Error).message}</p>}
      {m.data && (
        <div>
          <div className="score-row">
            <article>
              <div className="l">Impact score</div>
              <div className="score">{m.data.impact_score}</div>
            </article>
            <article>
              <div className="l">Affected files</div>
              <div className="n">{m.data.affected_count}</div>
            </article>
            <article>
              <div className="l">Direct dependents</div>
              <div className="n">{m.data.direct_dependents.length}</div>
            </article>
          </div>
          {b && (
            <div className="breakdown">
              <div><div className="l">Direct · {b.weights?.direct}</div><strong>{b.direct_dependents_normalized}</strong></div>
              <div><div className="l">Transitive · {b.weights?.transitive}</div><strong>{b.transitive_normalized}</strong></div>
              <div><div className="l">Centrality · {b.weights?.centrality}</div><strong>{b.centrality_normalized}</strong></div>
            </div>
          )}
          <div className="why">
            <h4>Why each file is included</h4>
            {m.data.explanations.map((e: any) => (
              <p key={e.path}><span className="mono">{e.path}</span> <span className="soft">(depth {e.depth})</span> — {e.reason}</p>
            ))}
          </div>
          {!!m.data.suggested_tests?.length && (
            <div className="why">
              <h4>Suggested tests to run</h4>
              <p className="mono" style={{ color: 'var(--moss)' }}>{m.data.suggested_tests.join(', ')}</p>
            </div>
          )}
          {!m.data.affected_count && <p className="soft" style={{ marginTop: '1rem' }}>Nothing depends on this file within the detected internal imports.</p>}
        </div>
      )}
    </div>
  );
}

function ChatView({ id }: { id: string }) {
  const aiStatus = useQuery({ queryKey: ['ai-status'], queryFn: () => api('/api/v1/ai/status') });
  const [msgs, setMsgs] = useState<any[]>([]);
  const [q, setQ] = useState('');
  const [sess, setSess] = useState<string | undefined>();
  const m = useMutation({
    mutationFn: async () => api(`/api/v1/repositories/${id}/chat`, { method: 'POST', body: j({ message: q, session_id: sess }) }),
    onSuccess: (d: any) => {
      setSess(d.session_id);
      setMsgs(x => [...x, { role: 'user', content: q }, { role: 'assistant', content: d.content, citations: d.citations }]);
      setQ('');
    },
  });
  return (
    <div className="split" style={{ marginTop: '1.1rem' }}>
      <div className="thread">
        <div className="thread-body">
          {!msgs.length && (
            <div className="letter">
              <div className="who">Atlas</div>
              <p className="soft">Ask about this repository. “Which files depend on pkg/models.py?” or “What does this repository do?” Answers stay inside retrieved code and name their sources. If the evidence is thin, the reply says so.</p>
            </div>
          )}
          {msgs.map((x, i) => (
            <div key={i} className={`letter ${x.role === 'user' ? 'you' : ''}`}>
              <div className="who">{x.role === 'user' ? 'You' : 'Atlas'}</div>
              <p>{x.content}</p>
              {x.citations?.map((c: any, ci: number) => (
                <Link key={ci} to={`/app/${id}?file=${encodeURIComponent(c.path)}`} className="cite">{c.path}{c.line_start ? ` :${c.line_start}–${c.line_end}` : ''}</Link>
              ))}
            </div>
          ))}
          {m.isPending && <p className="wait">Composing from the retrieved passages…</p>}
          {m.isError && <p className="err">{(m.error as Error).message}</p>}
        </div>
        <form className="composer" onSubmit={e => { e.preventDefault(); if (q.trim()) m.mutate(); }}>
          <input className="field" value={q} onChange={e => setQ(e.target.value)} placeholder="Ask about this codebase…" />
          <button className="btn" disabled={m.isPending}>Ask</button>
        </form>
      </div>
      <aside className="side note">
        <p className="kicker">How an answer is made</p>
        <h3>Grounding</h3>
        <p>Retrieval uses code chunks and embeddings, file profiles, and the deterministic dependency graph. Citations are files and line ranges already in the repository. Insufficient evidence is reported as such.</p>
        <p className="tiny soft" style={{ marginTop: '0.8rem' }}>
          {aiStatus.data
            ? aiStatus.data.configured
              ? <>AI engine: <span className="mono">{aiStatus.data.provider}/{aiStatus.data.chat_model}</span> · embeddings {aiStatus.data.embedding_model}</>
              : <>AI engine: deterministic fallback (set <span className="mono">AI_PROVIDER=groq</span> + <span className="mono">GROQ_API_KEY</span>) · embeddings {aiStatus.data.embedding_model}</>
            : 'Checking AI engine status…'}
        </p>
      </aside>
    </div>
  );
}

function ReportView({ id }: { id: string }) {
  const q = useQuery({ queryKey: ['report', id], queryFn: () => api(`/api/v1/repositories/${id}/report`) });
  const qc = useQueryClient();
  const [aiReport, setAiReport] = useState<any>(null);  // local state: survives report-query refetches
  const gen = useMutation({
    mutationFn: () => api(`/api/v1/repositories/${id}/report/generate`, { method: 'POST' }),
    onSuccess: (d: any) => { setAiReport(d); qc.invalidateQueries({ queryKey: ['stats', id] }); qc.invalidateQueries({ queryKey: ['repo', id] }); },
  });
  if (q.isLoading) return <p className="wait">Setting the report in type…</p>;
  if (q.isError) return <p className="err">{(q.error as Error).message}</p>;
  const r = aiReport ?? q.data;
  const download = () => {
    const a = document.createElement('a');
    a.href = 'data:application/json;charset=utf-8,' + encodeURIComponent(JSON.stringify(r, null, 2));
    a.download = 'architecture-report.json';
    a.click();
  };
  const pairs = (obj: Record<string, unknown> | undefined) => Object.entries(obj || {}).map(([k, v]) => `${k}: ${v}`).join(' · ');
  return (
    <div style={{ marginTop: '1.15rem' }}>
      <div className="page-head">
        <div>
          <p className="kicker">Architecture report</p>
          <h2 className="repo-title">{r.repository}</h2>
        </div>
        <div style={{ display: 'flex', gap: '0.5rem' }}>
          <button className="btn-line" disabled={gen.isPending || r.llm?.enabled === false} onClick={() => gen.mutate()} title={r.llm?.enabled === false ? 'AI is disabled for this repository' : 'Rewrite the overview with the configured AI model (numbers stay deterministic)'}>
            {gen.isPending ? 'Writing…' : '✦ AI overview'}
          </button>
          <button className="btn-line" onClick={download}>Export JSON</button>
        </div>
      </div>
      {gen.isError && <p className="err">{(gen.error as Error).message}</p>}
      <p className="report-lead">{r.overview}</p>
      {r.overview_source && r.overview_source !== 'deterministic' && (
        <p className="tiny soft mono">Overview written by {r.overview_source} · numbers from static analysis</p>
      )}
      <div className="facts">
        <p><strong>Languages</strong> {pairs(r.language_distribution) || '—'}</p>
        <p><strong>Directories</strong> {pairs(r.directory_structure) || '—'}</p>
        <p><strong>Roles</strong> {pairs(r.architectural_roles) || '—'}</p>
        {r.llm && <p><strong>AI usage</strong> {r.llm.enabled ? 'enabled' : 'disabled for this repo'} · {r.llm.calls_total ?? 0} calls · ~{((r.llm.tokens_total ?? 0) / 1000).toFixed(1)}k tokens recorded</p>}
      </div>
      {!!r.hotspot_notes?.length && (
        <div className="panel" style={{ marginTop: '1rem' }}>
          <h3>Hotspot notes</h3>
          {r.hotspot_notes.map((n: string, i: number) => <p key={i} className="tiny soft" style={{ marginTop: '0.4rem' }}>• {n}</p>)}
        </div>
      )}
      <div className="two">
        <section className="panel">
          <h3>Hotspots</h3>
          <p className="tiny soft">Files most other files depend on.</p>
          {(r.potential_hotspots || []).map((x: any) => (
            <div className="hot" key={x.path}><span className="mono">{x.path}</span><span>in {x.in_degree}</span></div>
          ))}
          {!r.potential_hotspots?.length && <p className="soft tiny">None recorded.</p>}
        </section>
        <section className="panel">
          <h3>Disconnected</h3>
          {r.disconnected_components?.length
            ? r.disconnected_components.map((c: any, i: number) => <p className="mono tiny" key={i} style={{ marginTop: '0.55rem' }}>{c.files.join(', ')}</p>)
            : <p className="soft tiny">No isolated files.</p>}
          <h3 style={{ marginTop: '1.2rem' }}>Cycles</h3>
          <p style={{ marginTop: '0.4rem' }}><span className={`stamp ${r.dependency_statistics.has_cycles ? 'wait' : 'ok'}`}>{r.dependency_statistics.has_cycles ? 'present' : 'none'}</span> <span className="soft tiny">{r.dependency_statistics.has_cycles ? 'The graph contains a cycle.' : 'No cycles in the internal graph.'}</span></p>
        </section>
      </div>
    </div>
  );
}

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<Landing />} />
      <Route path="/login" element={<Auth mode="login" />} />
      <Route path="/register" element={<Auth mode="register" />} />
      <Route path="/app" element={<Dashboard />} />
      <Route path="/app/:id/*" element={<RepoLayout />} />
    </Routes>
  );
}
