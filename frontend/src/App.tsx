import { useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import { Routes, Route, Link, useParams, useNavigate, NavLink, useSearchParams, useLocation } from 'react-router-dom';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { ReactFlow, Background, Controls, MiniMap, ReactFlowProvider, useReactFlow, MarkerType, type Node, type Edge } from '@xyflow/react';
import { PieChart, Pie, Cell, BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer } from 'recharts';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { api, j } from './api';
import type { Repo, FileItem, Profile } from './types';
import { Magnetic } from './components/Magnetic';
import { AnalyseProgressButton } from './components/AnalyseProgressButton';
import { InteractiveConstellation } from './components/InteractiveConstellation';
import { CodeViewer } from './components/CodeViewer';
import { ExplorerSkeleton } from './components/ExplorerSkeleton';

const COLORS = ['#c9864a', '#8fb59a', '#e0b07a', '#d98980', '#9aafbf', '#c4a484', '#a3b18a', '#8a8175'];

const CHART_TIP = {
  background: '#26221c',
  border: '1px solid #5c5348',
  color: '#f4efe6',
  borderRadius: 8,
};

const langColor = (l: string) =>
  l === 'python' ? '#e0b07a' : l === 'typescript' ? '#c9864a' : l === 'javascript' ? '#d98980' : '#8a8175';

function Mark() {
  return (
    <svg className="mark" viewBox="0 0 36 36" aria-hidden>
      <rect x="2.5" y="2.5" width="31" height="31" rx="2" fill="none" stroke="currentColor" strokeWidth="1.4" />
      <path d="M18 6.5 L20.8 18 L18 29.5 L15.2 18 Z" fill="currentColor" />
      <path d="M6.5 18 H29.5" stroke="currentColor" strokeWidth="1.15" opacity="0.65" />
      <circle cx="18" cy="18" r="2.3" fill="#161411" stroke="currentColor" strokeWidth="1.4" />
    </svg>
  );
}

function Stamp({ status }: { status?: string }) {
  const s = (status || 'pending').toLowerCase();
  const tone = s === 'completed' || s === 'parsed' ? 'ok' : s === 'failed' ? 'bad' : 'wait';
  return <span className={`stamp ${tone}`}>{s}</span>;
}

function Shell({ children, cockpit = false, topBar }: { children: ReactNode; cockpit?: boolean; topBar?: ReactNode }) {
  const nav = useNavigate();
  const loc = useLocation();
  const signedIn = !!localStorage.getItem('ca_token');
  const out = () => {
    localStorage.removeItem('ca_token');
    nav('/login');
  };
  return (
    <div>
      <header className="mast">
        <div className="mast-inner">
          <div className="brand-wrap">
            <Link to="/" className="brand">
              <Mark />
              <span>
                Code<em>Atlas</em>
              </span>
            </Link>
            <span className="brand-tag">
              <span className="pulse-dot" />
              repository maps
            </span>
          </div>
          <nav className="mast-nav">
            <Link to="/app" className={loc.pathname.startsWith('/app') ? 'active-link' : ''}>
              Repositories
            </Link>
            {signedIn ? (
              <button className="linkish" onClick={out}>
                Sign out
              </button>
            ) : (
              <Magnetic variant="line">
                <Link to="/login" className="btn-line" style={{ padding: '0.38rem 0.8rem' }}>
                  Sign in
                </Link>
              </Magnetic>
            )}
          </nav>
        </div>
        {topBar}
      </header>
      <main className={`page ${cockpit ? 'page-cockpit' : ''}`}>{children}</main>
    </div>
  );
}

function Landing() {
  const [url, setUrl] = useState('');
  const [branch, setBranch] = useState('main');
  const [aiOn, setAiOn] = useState(true);
  const [msg, setMsg] = useState('');
  const [dragOver, setDragOver] = useState(false);
  const nav = useNavigate();

  const imp = useMutation({
    mutationFn: async () =>
      api('/api/v1/repositories/github', {
        method: 'POST',
        body: j({ repository_url: url, branch, llm_enabled: aiOn }),
      }),
    onMutate: () => setMsg(''),
    onSuccess: (d: any) => nav(`/app/${d.repository_id}`, { state: { handoff: true } }),
    onError: (e: any) => setMsg(e.message),
  });

  const up = useMutation({
    mutationFn: async (f: File) => {
      const fd = new FormData();
      fd.append('file', f);
      fd.append('llm_enabled', String(aiOn));
      return api('/api/v1/repositories/upload', { method: 'POST', body: fd });
    },
    onMutate: () => setMsg(''),
    onSuccess: (d: any) => nav(`/app/${d.repository_id}`, { state: { handoff: true } }),
    onError: (e: any) => setMsg(e.message),
  });

  return (
    <Shell>
      <div>
      <section className="hero">
        <div>
          <p className="kicker">Python, JavaScript, and TypeScript</p>
          <h1 className="display">
            Know which file
            <br />
            actually holds
            <br />
            the <em>structure.</em>
          </h1>
          <p className="lede">
            Built for the moment you open an unfamiliar repository with 400 files and zero docs. CodeAtlas resolves real
            imports from ASTs, exposes cycles honestly, and anchors every AI explanation to exact line ranges. The
            model reads the map — it never invents the edges.
          </p>
          <div className="hero-notes">
            <span className="hero-pill">
              <b>01</b> Zero code execution
            </span>
            <span className="hero-pill">
              <b>02</b> Parser-verified edges
            </span>
            <span className="hand-note">every note points at a real line</span>
          </div>
          <InteractiveConstellation />
        </div>

        <div className="slip">
          <div className="slip-head">
            <div>
              <p className="kicker">Import</p>
              <h2>Open a repository</h2>
            </div>
          </div>

          <label className="slip-label" htmlFor="repo-url">
            Public GitHub URL
          </label>
          <div className="row">
            <input
              id="repo-url"
              className="field"
              placeholder="https://github.com/owner/project"
              value={url}
              onChange={e => setUrl(e.target.value)}
              onKeyDown={e => {
                if (e.key === 'Enter' && url && !imp.isPending) imp.mutate();
              }}
            />
          </div>

          <label className="slip-label" htmlFor="repo-branch">
            Branch &amp; Launch
          </label>
          <div className="row">
            <input
              id="repo-branch"
              className="field branch"
              value={branch}
              onChange={e => setBranch(e.target.value)}
              placeholder="branch"
            />
            <Magnetic
              variant="solid"
              disabled={!url || imp.isPending}
            >
              <button
                type="button"
                className="btn"
                style={{ width: '100%', height: '48px' }}
                disabled={!url || imp.isPending}
                onClick={() => imp.mutate()}
              >
                <span>{imp.isPending ? 'Starting analysis…' : 'Analyse'}</span>
                <span aria-hidden>→</span>
              </button>
            </Magnetic>
          </div>

          <div className="or-row">or drop a zip archive</div>

          <label
            className={`zip-drop ${dragOver ? 'is-drag' : ''}`}
            onDragOver={e => {
              e.preventDefault();
              setDragOver(true);
            }}
            onDragLeave={() => setDragOver(false)}
            onDrop={e => {
              e.preventDefault();
              setDragOver(false);
              const f = e.dataTransfer.files?.[0];
              if (f) up.mutate(f);
            }}
          >
            <div>
              <div className="zip-drop-title">
                {up.isPending ? 'Unpacking the archive' : 'Drop a .zip here, or browse for one'}
              </div>
              <div className="zip-drop-sub">Python, JavaScript &amp; TypeScript · path-traversal guarded</div>
            </div>
            <Magnetic variant="line" disabled={up.isPending}>
              <span className="btn-line" style={{ pointerEvents: 'none' }}>
                {up.isPending ? 'Working…' : 'Select .zip'}
              </span>
            </Magnetic>
            <input
              type="file"
              accept=".zip"
              hidden
              disabled={up.isPending}
              onChange={e => e.target.files?.[0] && up.mutate(e.target.files[0])}
            />
          </label>

          <label
            style={{
              display: 'flex',
              gap: '0.55rem',
              alignItems: 'flex-start',
              marginTop: '1rem',
              fontSize: '0.84rem',
              color: 'var(--soft)',
              cursor: 'pointer',
            }}
          >
            <input
              type="checkbox"
              checked={aiOn}
              onChange={e => setAiOn(e.target.checked)}
              style={{ marginTop: '0.22rem', accentColor: 'var(--cyan)' }}
            />
            <span>
              Enable AI explanations for this repository (code sent to Groq/Gemini). Toggle off anytime for strict
              offline deterministic profiles.
            </span>
          </label>

          {msg && <p className="err">{msg} — sign in first if needed.</p>}
          <p className="fine">
            Repository code is never executed. ZIP archives are unpacked inside strict size and path-traversal guards.
          </p>
        </div>
      </section>

      <section className="index">
        {[
          [
            '01',
            'Deterministic dependency graph',
            'Python AST and line-aware JS/TS parsing resolve internal imports onto real files. Circular dependencies stay visible; third-party packages stay outside.',
          ],
          [
            '02',
            'Evidence-backed file profiles',
            'Purpose, responsibilities, architectural role, and clickable line ranges for every supported file. If parsing fails, we tell you plainly instead of guessing.',
          ],
          [
            '03',
            'Blast radius & grounded Q&A',
            'Reverse graph traversal calculates an explainable impact score before you refactor. The assistant answers strictly from retrieved chunks with file citations.',
          ],
        ].map(([n, t, d]) => (
          <article key={n}>
            <span className="num">[{n}]</span>
            <h3>{t}</h3>
            <p>{d}</p>
          </article>
        ))}
      </section>

      <div className="colophon">
        <span>Code is read, never run · Edges come from the parser, not the model</span>
        <span>Built with care for engineers reading unfamiliar code</span>
      </div>
      </div>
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
        <p className="kicker">{register ? 'Create account' : 'Welcome back'}</p>
        <h2>{register ? 'Create an account' : 'Sign in to CodeAtlas'}</h2>
        <form
          onSubmit={e => {
            e.preventDefault();
            m.mutate();
          }}
        >
          <input
            className="field"
            type="email"
            required
            autoComplete="email"
            placeholder="you@domain.dev"
            value={email}
            onChange={e => setEmail(e.target.value)}
          />
          <input
            className="field"
            type="password"
            required
            autoComplete={register ? 'new-password' : 'current-password'}
            placeholder="Password (8+ chars)"
            value={pw}
            onChange={e => setPw(e.target.value)}
          />
          {err && (
            <p className="err" style={{ marginTop: 0 }}>
              {err}
            </p>
          )}
          <Magnetic variant="solid" disabled={m.isPending} className="w-full">
            <button className="btn" style={{ width: '100%' }} disabled={m.isPending}>
              {m.isPending ? 'Authenticating…' : register ? 'Register account' : 'Sign in'}
            </button>
          </Magnetic>
        </form>
        <p className="switch">
          {register ? (
            <>
              Already have an account? <Link to="/login">Sign in</Link>
            </>
          ) : (
            <>
              New here? <Link to="/register">Create an account</Link>
            </>
          )}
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

  if (q.isLoading)
    return (
      <Shell>
        <p className="wait">Loading your indexed repositories…</p>
      </Shell>
    );
  if (q.isError)
    return (
      <Shell>
        <p className="err">Failed to load repositories: {(q.error as Error).message}</p>
      </Shell>
    );

  return (
    <Shell>
      <div className="page-head">
        <div>
          <p className="kicker">Your work</p>
          <h1>Repositories</h1>
        </div>
        <Magnetic variant="solid">
          <Link to="/" className="btn">
            + Import repository
          </Link>
        </Magnetic>
      </div>

      {!q.data?.length ? (
        <div className="empty">
          <p className="kicker">Nothing here yet</p>
          <p>Nothing indexed yet. Bring in a public GitHub repository or a ZIP archive from the intake screen.</p>
        </div>
      ) : (
        <table className="ledger">
          <thead>
            <tr>
              <th>Repository</th>
              <th>Source</th>
              <th>Files</th>
              <th>Status</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {q.data.map((r: Repo) => (
              <tr key={r.id} onClick={() => nav(`/app/${r.id}`)}>
                <td className="repo-name">{r.name}</td>
                <td className="soft mono" style={{ fontSize: '0.8rem' }}>
                  {r.source_type}
                  {r.branch ? ` · ${r.branch}` : ''}
                </td>
                <td className="mono">{r.file_count ?? '—'}</td>
                <td>
                  <Stamp status={r.status} />
                  {r.error && <p className="err">{r.error}</p>}
                </td>
                <td style={{ textAlign: 'right' }}>
                  <button
                    className="linkish"
                    onClick={e => {
                      e.stopPropagation();
                      del.mutate(r.id);
                    }}
                  >
                    Remove
                  </button>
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
  const loc = useLocation();
  const handoff = Boolean((loc.state as any)?.handoff);
  const [zen, setZen] = useState(false);

  const { data: repo } = useQuery({
    queryKey: ['repo', id],
    queryFn: () => api(`/api/v1/repositories/${id}`),
    refetchInterval: 3000,
  });
  const { data: analysis } = useQuery({
    queryKey: ['analysis', id],
    queryFn: () => api(`/api/v1/repositories/${id}/analysis`),
    refetchInterval: (q: any) => {
      const d = q.state.data;
      const j = d?.jobs?.[0];
      return d?.status === 'completed' || d?.status === 'failed' || !j || ['completed', 'failed', 'cancelled'].includes(j.status)
        ? false
        : 3000;
    },
  });

  const job = analysis?.jobs?.[0];
  const qc = useQueryClient();

  const reanalyse = useMutation({
    mutationFn: () => api(`/api/v1/repositories/${id}/analyze`, { method: 'POST' }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['analysis', id] });
      qc.invalidateQueries({ queryKey: ['repo', id] });
    },
  });

  const busy = reanalyse.isPending || (!!job && job.status !== 'completed' && job.status !== 'failed' && job.status !== 'cancelled');

  const stop = useMutation({
    mutationFn: () => api(`/api/v1/jobs/${job.id}/stop`, { method: 'POST' }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['analysis', id] });
      qc.invalidateQueries({ queryKey: ['repo', id] });
    },
  });

  const aiToggle = useMutation({
    mutationFn: (next: boolean) => api(`/api/v1/repositories/${id}/settings`, { method: 'PATCH', body: j({ llm_enabled: next }) }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['repo', id] });
      qc.invalidateQueries({ queryKey: ['stats', id] });
    },
  });

  const aiEnabled = (repo as any)?.llm_enabled !== false;
  const tabs: [string, string][] = [
    ['', 'Explorer'],
    ['graph', 'Dependency Graph'],
    ['impact', 'Impact'],
    ['chat', 'Assistant'],
    ['report', 'Report'],
  ];

  const showProgressBar =
    busy || (!!job && job.status !== 'completed' && job.status !== 'failed' && job.status !== 'cancelled');
  const barProgress = typeof job?.progress === 'number' ? job.progress : 12;
  const prettyStage = (s?: string) => {
    if (!s) return 'Starting analysis pipeline';
    const m = s.match(/^ai profiling (\d+)\/(\d+)$/);
    if (m) return `Generating AI profiles — file ${m[1]} of ${m[2]}`;
    const labels: Record<string, string> = {
      'cloning repository': 'Cloning repository',
      'discovering files': 'Discovering files',
      'indexing files': 'Building file inventory',
      'parsing': 'Parsing source files',
      'resolving dependencies': 'Resolving dependencies',
      'generating file profiles': 'Generating file profiles',
      'queued': 'Queued',
    };
    return labels[s] ?? (s.charAt(0).toUpperCase() + s.slice(1));
  };
  const barStage = prettyStage(job?.stage);

  const topBar = showProgressBar ? (
    <div className="job" role="progressbar" aria-valuenow={Math.round(barProgress)} aria-valuemin={0} aria-valuemax={100}>
      <div className="job-top">
        <span className="job-stage">
          <span className="pulse-dot" />
          {barStage}
        </span>
        <span className="job-pct">{Math.round(barProgress)}%</span>
      </div>
      <div className="track">
        <div style={{ width: `${Math.max(4, barProgress)}%` }} />
      </div>
    </div>
  ) : null;

  return (
    <Shell cockpit topBar={topBar}>
      <div className="page-head">
        <div>
          <p className="kicker">Repository {repo?.id ? repo.id.slice(0, 8) : ''}</p>
          <h1 className="repo-title">{repo?.name || 'Repository'}</h1>
          <p className="meta">
            <span>{repo?.source_type}</span>
            {repo?.branch && <span>· {repo.branch}</span>}
            {repo?.commit_sha && <span className="mono">· {repo.commit_sha.slice(0, 8)}</span>}
            <span>·</span>
            <Stamp status={repo?.status || analysis?.status || '…'} />
          </p>
          {reanalyse.isError && <p className="err">Re-analysis failed to start: {(reanalyse.error as Error).message}</p>}
        </div>

        <div style={{ display: 'flex', gap: '0.9rem', alignItems: 'center', flexWrap: 'wrap' }}>
          <Magnetic variant="line">
            <button
              className="btn-line"
              onClick={() => setZen(v => !v)}
              title={zen ? 'Show overview metrics & charts' : 'Expand workspace to full screen'}
            >
              {zen ? '◱ Show metrics' : '⛶ Focus mode'}
            </button>
          </Magnetic>

          <Magnetic variant="line" disabled={aiToggle.isPending}>
            <button
              className="btn-line"
              disabled={aiToggle.isPending}
              onClick={() => aiToggle.mutate(!aiEnabled)}
              title={
                aiEnabled
                  ? 'AI explanations ON — code is sent to configured provider. Click to disable.'
                  : 'AI explanations OFF — deterministic profiles only.'
              }
              style={aiEnabled ? undefined : { color: 'var(--amber)', borderColor: 'var(--amber)' }}
            >
              {aiToggle.isPending ? 'Saving…' : aiEnabled ? 'AI: On' : 'AI: Off'}
            </button>
          </Magnetic>

          {busy && job && (
            <Magnetic variant="line" disabled={stop.isPending}>
              <button
                className="btn-line"
                disabled={stop.isPending}
                onClick={() => stop.mutate()}
                style={{ color: 'var(--coral)', borderColor: 'var(--coral)' }}
                title="Stop this analysis (completed profiles remain cached)"
              >
                {stop.isPending ? 'Stopping…' : '■ Stop'}
              </button>
            </Magnetic>
          )}

          <Magnetic variant="line" disabled={busy}>
            <button
              className="btn-line"
              disabled={busy}
              onClick={() => reanalyse.mutate()}
              title={busy ? 'Analysis in progress' : 'Re-run static analysis and regenerate AI profiles'}
            >
              {busy ? 'Analysing…' : '↻ Re-analyse'}
            </button>
          </Magnetic>
        </div>
      </div>

      <div className="tabs-bar">
        <nav className="tabs">
          {tabs.map(([s, l]) => (
            <NavLink key={l} to={`/app/${id}/${s}`} end={s === ''} className={({ isActive }) => (isActive ? 'on' : undefined)}>
              {l}
            </NavLink>
          ))}
        </nav>
        <span className="hand-note">
          Press <span className="mono">/</span> in Explorer to filter files
        </span>
      </div>

      {repo?.status === 'failed' && <p className="err">Analysis failed: {repo.error}</p>}

      <Routes>
        <Route index element={<DashboardStats id={id!} zen={zen} handoff={handoff} />} />
        <Route path="dashboard" element={<DashboardStats id={id!} zen={zen} handoff={handoff} />} />
        <Route path="graph" element={<GraphView id={id!} />} />
        <Route path="impact" element={<ImpactView id={id!} />} />
        <Route path="chat" element={<ChatView id={id!} />} />
        <Route path="report" element={<ReportView id={id!} />} />
      </Routes>
    </Shell>
  );
}

function DashboardStats({ id, zen, handoff = false }: { id: string; zen: boolean; handoff?: boolean }) {
  const [handoffHold, setHandoffHold] = useState(handoff);
  useEffect(() => {
    if (!handoff) return;
    setHandoffHold(true);
    const t = window.setTimeout(() => setHandoffHold(false), 460);
    return () => window.clearTimeout(t);
  }, [handoff, id]);
  const st = useQuery({
    queryKey: ['stats', id],
    queryFn: () => api(`/api/v1/repositories/${id}/statistics`),
    refetchInterval: 3000,
  });
  const files = useQuery({
    queryKey: ['files', id],
    queryFn: () => api(`/api/v1/repositories/${id}/files?page_size=500`),
  });
  const [sel, setSel] = useState<FileItem | null>(null);
  const [highlightRange, setHighlightRange] = useState<[number, number] | null>(null);
  const [params] = useSearchParams();
  const wantedFile = params.get('file');
  const searchInputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === '/' && document.activeElement?.tagName !== 'INPUT' && document.activeElement?.tagName !== 'TEXTAREA') {
        e.preventDefault();
        searchInputRef.current?.focus();
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, []);

  useEffect(() => {
    if (wantedFile && files.data?.files && sel?.path !== wantedFile) {
      const hit = files.data.files.find((f: FileItem) => f.path === wantedFile);
      if (hit) {
        setSel(hit);
        setHighlightRange(null);
      }
    }
  }, [files.data, wantedFile, sel?.path]);

  // Auto-select the first SUPPORTED source file so the workbench is alive on open
  // (not a binary/config file whose source view would be empty)
  useEffect(() => {
    if (!sel && !wantedFile && files.data?.files?.length) {
      const all = files.data.files as FileItem[];
      const preferred = all.find(f => f.is_supported) || all[0];
      setSel(preferred);
    }
  }, [files.data, sel, wantedFile]);

  const [src, setSrc] = useState('');
  const [search, setSearch] = useState('');

  const detail = useQuery({
    queryKey: ['file', sel?.id],
    queryFn: () => api(`/api/v1/repositories/${id}/files/${sel!.id}`),
    enabled: !!sel,
  });

  const analysisQ = useQuery({
    queryKey: ['analysis', id],
    queryFn: () => api(`/api/v1/repositories/${id}/analysis`),
  });
  const analyzing = ['queued', 'processing'].includes(analysisQ.data?.jobs?.[0]?.status || '');

  useEffect(() => {
    if (sel) {
      setHighlightRange(null);
      api(`/api/v1/repositories/${id}/files/${sel.id}/source`)
        .then((d: any) => setSrc(d.content))
        .catch((e: any) => setSrc(`// ${e?.message || 'source unavailable'}`));
    }
  }, [sel, id]);

  const langs = useMemo(
    () => Object.entries(st.data?.language_distribution || {}).map(([name, value]) => ({ name, value })),
    [st.data],
  );
  const filtered = (files.data?.files || []).filter((f: FileItem) =>
    f.path.toLowerCase().includes(search.toLowerCase()),
  );

  if (st.isLoading || files.isLoading || handoffHold) return <ExplorerSkeleton />;

  const stats: [string, any][] = [
    ['Total files', st.data?.total_files],
    ['Supported files', st.data?.supported_files],
    ['Internal edges', st.data?.dependency_count],
    ['Unresolved / external', `${st.data?.unresolved_count || 0} / ${st.data?.external_count || 0}`],
  ];

  return (
    <div className="explorer-shell handoff-reveal">
      {!zen && (
        <>
          <div className="metrics">
            {stats.map(([k, v]) => (
              <article key={k}>
                <div className="l">{k}</div>
                <div className="n">{v ?? '—'}</div>
              </article>
            ))}
          </div>
          <div className="charts">
            <section className="panel">
              <h3>Languages</h3>
              {langs.length ? (
                <div className="lang-split">
                  <ResponsiveContainer>
                    <PieChart>
                      <Pie data={langs} dataKey="value" nameKey="name" innerRadius={38} outerRadius={64} stroke="#0b1018" strokeWidth={2}>
                        {langs.map((_, i) => (
                          <Cell key={i} fill={COLORS[i % COLORS.length]} />
                        ))}
                      </Pie>
                    </PieChart>
                  </ResponsiveContainer>
                  <ul className="legend">
                    {langs.map((l, i) => (
                      <li key={l.name}>
                        <span>
                          <i className="swatch" style={{ background: COLORS[i % COLORS.length] }} />
                          {l.name}
                        </span>
                        <span className="mono">{String(l.value)}</span>
                      </li>
                    ))}
                  </ul>
                </div>
              ) : (
                <p className="soft tiny">No language data yet — analysis may still be running.</p>
              )}
            </section>
            <section className="panel">
              <h3>Most depended-upon files</h3>
              {st.data?.graph?.most_depended_upon?.length ? (
                <div style={{ height: 165 }}>
                  <ResponsiveContainer>
                    <BarChart data={st.data.graph.most_depended_upon.slice(0, 6)} layout="vertical" margin={{ left: 8, right: 14 }}>
                      <XAxis type="number" tick={{ fontSize: 11, fill: '#96a6ba' }} axisLine={{ stroke: '#1a2433' }} tickLine={false} />
                      <YAxis type="category" dataKey="path" width={190} tick={{ fontSize: 10.5, fill: '#e8f0f7' }} axisLine={false} tickLine={false} />
                      <Tooltip contentStyle={{ background: '#101722', border: '1px solid #3e5573', color: '#e8f0f7' }} />
                      <Bar dataKey="in_degree" fill="#22d3ee" radius={[0, 2, 2, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              ) : (
                <p className="soft tiny">No internal dependencies detected yet.</p>
              )}
            </section>
          </div>
        </>
      )}

      <div className={`workbench ${zen ? 'is-zen' : ''}`}>
        <section className="files-pane">
          <div className="file-search">
            <input
              ref={searchInputRef}
              className="field"
              placeholder="Filter files… (/)"
              value={search}
              onChange={e => setSearch(e.target.value)}
            />
          </div>
          <div className="files-scroll">
            {filtered.map((f: FileItem) => (
              <button key={f.id} onClick={() => setSel(f)} title={f.path} className={`filebtn ${sel?.id === f.id ? 'on' : ''}`}>
                <i className="dot" style={{ background: langColor(f.language) }} />
                <span>{f.path}</span>
              </button>
            ))}
            {!filtered.length && <p className="placeholder">No files match "{search}".</p>}
          </div>
        </section>

        <section>
          <div className="pane-head">
            <span>{sel ? sel.path : 'source_viewer'}</span>
            {highlightRange && (
              <button className="linkish" style={{ fontSize: '0.68rem' }} onClick={() => setHighlightRange(null)}>
                clear highlight (L{highlightRange[0]}–{highlightRange[1]})
              </button>
            )}
          </div>
          {src ? <CodeViewer source={src} highlightRange={highlightRange} /> : <p className="placeholder">Select a file from the left tree to inspect source.</p>}
        </section>

        <section className="dossier">
          {!sel ? (
            <p className="soft tiny">Select a file to see its structural dossier.</p>
          ) : detail.isLoading || detail.isFetching ? (
            <div className="profile-pending" aria-busy="true">
              <p className="profile-pending-title">
                <span className="btn-spinner" aria-hidden /> Reading dossier…
              </p>
              <div className="skel" style={{ height: 18, width: '62%', marginTop: '0.9rem' }} />
              <div className="skel" style={{ height: 13, width: '92%', marginTop: '0.55rem' }} />
              <div className="skel" style={{ height: 13, width: '85%', marginTop: '0.45rem' }} />
              <div className="skel" style={{ height: 13, width: '70%', marginTop: '0.45rem' }} />
              <div className="skel" style={{ height: 13, width: '44%', marginTop: '0.9rem' }} />
              <div className="skel" style={{ height: 13, width: '80%', marginTop: '0.45rem' }} />
            </div>
          ) : (
            <FileProfileView f={sel} d={detail.data} analyzing={analyzing} onJump={(start, end) => setHighlightRange([start, end])} />
          )}
        </section>
      </div>
    </div>
  );
}

function FileProfileView({
  f,
  d,
  analyzing = false,
  onJump,
}: {
  f: FileItem;
  d: any;
  analyzing?: boolean;
  onJump: (start: number, end: number) => void;
}) {
  const p: Profile = d?.profile;
  const pending =
    analyzing || ['pending', 'parsed', 'queued', 'processing'].includes(f.analysis_status);
  const noProfile = !p || (!p.purpose && f.analysis_status !== 'completed');

  if (noProfile && pending) {
    return (
      <div className="profile-pending" aria-busy="true">
        <h3>{f.path}</h3>
        <p className="tiny soft mono" style={{ marginTop: '0.3rem' }}>
          {f.language} · {f.analysis_status} · {f.size_bytes} bytes
        </p>
        <p className="profile-pending-title" style={{ marginTop: '1rem' }}>
          <span className="btn-spinner" aria-hidden /> Generating profile…
        </p>
        <div className="skel" style={{ height: 16, width: '58%', marginTop: '0.8rem' }} />
        <div className="skel" style={{ height: 12, width: '90%', marginTop: '0.5rem' }} />
        <div className="skel" style={{ height: 12, width: '78%', marginTop: '0.4rem' }} />
        <p className="tiny soft" style={{ marginTop: '0.9rem' }}>
          This file has been parsed — its explanation is being generated. It will appear here automatically.
        </p>
      </div>
    );
  }

  if (noProfile) {
    const reason = f.parse_error
      ? ` — ${f.parse_error}`
      : f.analysis_status === 'unsupported'
        ? ' — unsupported language'
        : f.analysis_status === 'skipped-large'
          ? ' — file too large to analyse'
          : '';
    return (
      <div className="profile-enter">
        <h3>{f.path}</h3>
        <p className="tiny soft mono" style={{ marginTop: '0.3rem' }}>
          {f.language} · {f.analysis_status} · {f.size_bytes} bytes
        </p>
        <div className="profile-empty-note">
          <strong>No profile available for this file{reason}.</strong>
          <span>It remains fully browsable in the source viewer and dependency graph.</span>
        </div>
      </div>
    );
  }

  return (
    <div className="profile-enter">
      <h3>{f.path}</h3>
      <p className="tiny soft mono" style={{ marginTop: '0.3rem' }}>
        {f.language} · {f.analysis_status} · {f.size_bytes} bytes
      </p>
      <>
          <p className="role">{p.architectural_role || '—'}</p>
          <p>{p.purpose}</p>
          <p className="soft">{p.contribution}</p>

          <h4>Responsibilities</h4>
          <ol>
            {p.responsibilities.map((r: string) => (
              <li key={r}>{r}</li>
            ))}
          </ol>

          <h4>Dependencies ({d.dependencies?.length || 0})</h4>
          <p className="chip-list">{d.dependencies?.join(', ') || 'none'}</p>

          <h4>Dependents ({d.dependents?.length || 0})</h4>
          <p className="chip-list dependents">{d.dependents?.join(', ') || 'none'}</p>

          {(f.external_imports?.length || 0) > 0 && (
            <>
              <h4>External packages</h4>
              <p className="tiny soft mono">{(f.external_imports || []).join(', ')}</p>
            </>
          )}

          <h4>Evidence (click to jump)</h4>
          {p.evidence.map((e: any, i: number) => (
            <button
              type="button"
              className="evidence-btn"
              key={i}
              onClick={() => e.line_start && onJump(e.line_start, e.line_end || e.line_start)}
              title="Highlight these lines in the source viewer"
            >
              • {e.claim} — <span className="mono">{e.source_symbol}</span>{' '}
              <span className="mono" style={{ color: 'var(--amber)' }}>
                L{e.line_start}–{e.line_end}
              </span>
            </button>
          ))}

          <p className="tiny soft mono" style={{ marginTop: '0.9rem' }}>
            method: {p.generation_method} · depth {d.dependency_depth}
          </p>
        </>
    </div>
  );
}

function FolderNode({ data }: any) {
  return (
    <div className="rf-folder">
      <span className="rf-folder-name">📁 {data.label}</span>
      <span className="rf-folder-count">{data.count} files</span>
    </div>
  );
}
const graphNodeTypes = { folder: FolderNode };

function GraphCanvas({ nodes, edges, onSelect }: { nodes: Node[]; edges: Edge[]; onSelect: (n: any) => void }) {
  const rf = useReactFlow();
  return (
    <div style={{ position: 'relative', height: '100%', width: '100%' }}>
      <div className="graph-zoom-btns">
        <button onClick={() => rf.zoomIn()} title="Zoom in">+</button>
        <button onClick={() => rf.zoomOut()} title="Zoom out">−</button>
        <button onClick={() => rf.fitView({ padding: 0.12 })} title="Fit whole tree">⤢</button>
      </div>
      <ReactFlow
        className="atlas-flow"
        nodes={nodes}
        edges={edges}
        nodeTypes={graphNodeTypes}
        onNodeClick={(_, n) => { if (!String(n.id).startsWith('folder:')) onSelect(n); }}
        fitView
        fitViewOptions={{ padding: 0.12 }}
        minZoom={0.08}
        maxZoom={2.5}
        defaultEdgeOptions={{ type: 'smoothstep' }}
      >
        <Background color="#223146" gap={24} size={1.2} />
        <Controls showZoom showFitView />
        <MiniMap maskColor="rgba(7,10,15,0.72)" nodeColor={(n: any) => n.type === 'folder' ? '#c98b3a' : langColor(String((n.data as any)?.language || ''))} />
      </ReactFlow>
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
    queryFn: () =>
      api(
        `/api/v1/repositories/${id}/graph?page_size=500&language=${lang}&relationship_type=${rel}&search=${encodeURIComponent(
          search,
        )}`,
      ),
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

  // ── Directory-tree layout: folder containers nested by depth, files inside ──
  const { nodes, edges } = useMemo(() => {
    const raw: any[] = q.data?.nodes || [];
    const rawEdges: any[] = q.data?.edges || [];
    const byFolder = new Map<string, any[]>();
    for (const n of raw) {
      const f = n.path.includes('/') ? n.path.slice(0, n.path.lastIndexOf('/')) : '(root)';
      if (!byFolder.has(f)) byFolder.set(f, []);
      byFolder.get(f)!.push(n);
    }
    const depthOf = (f: string) => (f === '(root)' ? 0 : f.split('/').length - 1);
    const folders = [...byFolder.entries()].sort(([a], [b]) => depthOf(a) - depthOf(b) || a.localeCompare(b));
    const colY = new Map<number, number>();
    const folderNodes: Node[] = [];
    const fileNodes: Node[] = [];
    const FOLDER_W = 274, ROW_H = 34, HEAD_H = 40;
    for (const [folder, files] of folders) {
      const sorted = [...files].sort((a, b) => a.path.localeCompare(b.path));
      const depth = depthOf(folder);
      const y = colY.get(depth) || 16;
      const h = HEAD_H + sorted.length * ROW_H + 10;
      colY.set(depth, y + h + 26);
      const fid = `folder:${folder}`;
      folderNodes.push({
        id: fid, type: 'folder',
        position: { x: 16 + depth * (FOLDER_W + 44), y },
        data: { label: folder === '(root)' ? 'root' : folder, count: sorted.length },
        style: { width: FOLDER_W, height: h, background: 'rgba(46,32,14,0.55)', border: '1.5px dashed #8a6d3b', borderRadius: 10, zIndex: -1 },
      });
      sorted.forEach((n: any, i: number) => {
        const selected = sel?.id === n.path;
        let opacity = 1;
        fileNodes.push({
          id: n.path, parentId: fid, extent: 'parent', draggable: false,
          position: { x: 12, y: HEAD_H + i * ROW_H },
          data: { label: `${n.path.split('/').pop()} (${n.in_degree}←)`, language: n.language },
          style: {
            width: FOLDER_W - 24, height: 28,
            display: 'flex', alignItems: 'center',
            background: selected ? '#123142' : '#101722',
            color: '#e8f0f7', opacity,
            border: selected ? '1.5px solid #22d3ee' : '1px solid #28374c',
            borderLeft: `5px solid ${langColor(n.language)}`,
            borderRadius: 6, fontSize: 11,
            fontFamily: 'JetBrains Mono, monospace',
            boxShadow: selected ? '0 0 18px rgba(34, 211, 238, 0.35)' : 'none',
          },
        });
      });
    }
    // Neighbour dimming when a file is selected
    if (sel) {
      const keep = new Set<string>([sel.id]);
      for (const e of rawEdges) if (e.source === sel.id || e.target === sel.id) { keep.add(e.source); keep.add(e.target); }
      fileNodes.forEach(n => { if (!keep.has(n.id)) (n.style as any).opacity = 0.16; });
    }
    const edgeStyle = (rel: string, hot: boolean) =>
      rel === 'DYNAMIC_IMPORT'
        ? { stroke: '#fb923c', strokeWidth: hot ? 2.4 : 1.6 }
        : rel === 'REEXPORTS'
          ? { stroke: '#a78bfa', strokeWidth: hot ? 2.2 : 1.4, strokeDasharray: '7 5' }
          : { stroke: hot ? '#22d3ee' : '#8296b3', strokeWidth: hot ? 2.4 : 1.3 };
    const edgeColor = (rel: string, hot: boolean) =>
      hot ? '#22d3ee' : rel === 'DYNAMIC_IMPORT' ? '#fb923c' : rel === 'REEXPORTS' ? '#a78bfa' : '#8296b3';
    const edges: Edge[] = rawEdges.map((e: any, i: number) => {
      const hot = !!sel && (e.source === sel.id || e.target === sel.id);
      return {
        id: String(i), source: e.source, target: e.target,
        label: e.relationship_type === 'DYNAMIC_IMPORT' ? 'dynamic' : undefined,
        animated: e.relationship_type === 'DYNAMIC_IMPORT',
        markerEnd: { type: MarkerType.ArrowClosed, color: edgeColor(e.relationship_type, hot), width: 14, height: 14 },
        style: { ...edgeStyle(e.relationship_type, hot), opacity: sel && !hot ? 0.14 : 1 },
        labelStyle: { fill: '#fb923c', fontSize: 10, fontFamily: 'JetBrains Mono, monospace' },
      };
    });
    return { nodes: [...folderNodes, ...fileNodes], edges };
  }, [q.data, sel]);

  return (
    <div className="graph-shell">
      <div className="filters">
        <input
          className="field"
          style={{ width: '17rem' }}
          placeholder="Search nodes…"
          value={search}
          onChange={e => setSearch(e.target.value)}
        />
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
        <span className="count">
          {q.data?.total_nodes || 0} files · {q.data?.total_edges || 0} edges
        </span>
        <span className="graph-legend">
          <span><i className="sw folder-swatch" /> folder</span>
          <span><i className="sw" style={{ background: langColor('python') }} /> Python</span>
          <span><i className="sw" style={{ background: langColor('typescript') }} /> TypeScript</span>
          <span><i className="sw" style={{ background: langColor('javascript') }} /> JavaScript</span>
          <span className="lg-import">— imports</span>
          <span className="lg-reexport">╌ re-exports</span>
          <span className="lg-dynamic">— dynamic import</span>
        </span>
      </div>

      {q.isLoading ? (
        <p className="wait">Drawing dependency graph…</p>
      ) : !nodes.length ? (
        <div className="empty">
          <p className="kicker">No match</p>
          <p>No nodes match these filters.</p>
        </div>
      ) : (
        <div className="split">
          <div className="canvas">
            <ReactFlowProvider>
              <GraphCanvas nodes={nodes} edges={edges} onSelect={setSel} />
            </ReactFlowProvider>
          </div>
          <aside className="side">
            <p className="kicker">2-Hop Neighbourhood</p>
            <h3>Node Inspector</h3>
            {!sel ? (
              <p className="soft tiny" style={{ marginTop: '0.75rem' }}>
                Click any file node on the canvas to trace its two-hop neighbourhood. Search and filters above keep
                large graphs legible.
              </p>
            ) : (
              <div>
                <p className="path">{sel.id}</p>
                <div style={{ marginTop: '0.65rem' }}>
                  <Link className="cite" to={`/app/${id}?file=${encodeURIComponent(sel.id)}`}>
                    Open in Explorer →
                  </Link>
                </div>
                {nb.isLoading ? (
                  <p className="tiny wait" style={{ marginTop: '0.6rem' }}>
                    Tracing neighbourhood…
                  </p>
                ) : nb.data ? (
                  <>
                    <p className="tiny soft" style={{ marginTop: '0.75rem' }}>
                      {nb.data.nodes.length} files within two hops
                    </p>
                    <ul>
                      {nb.data.nodes.map((n: any) => (
                        <li key={n.id}>{n.path}</li>
                      ))}
                    </ul>
                  </>
                ) : (
                  <p className="tiny soft" style={{ marginTop: '0.6rem' }}>
                    No neighbourhood data.
                  </p>
                )}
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
    <div className="cockpit-scroll">
      <div className="impact">
        <p className="kicker">Reverse Traversal</p>
        <h2 className="repo-title" style={{ fontSize: '2rem' }}>
          Change Blast Radius
        </h2>
        <p className="lede" style={{ marginTop: '0.6rem' }}>
          Walk upstream from any file before editing it. The score is an explicit heuristic — 0.4 direct dependents, 0.4
          transitive reach, 0.2 centrality — never an opaque guess.
        </p>

        <div className="row" style={{ maxWidth: '46rem', marginTop: '1rem' }}>
          <select className="field" value={fid} onChange={e => setFid(e.target.value)}>
            <option value="">Select a target file…</option>
            {(files.data?.files || []).map((f: FileItem) => (
              <option key={f.id} value={f.id}>
                {f.path}
              </option>
            ))}
          </select>
          <AnalyseProgressButton
            label="Analyse impact →"
            isActive={m.isPending}
            disabled={!fid}
            onClick={() => m.mutate()}
            stages={['Walking reverse edges…', 'Scoring transitive reach…', 'Mapping test targets…']}
          />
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
                <div>
                  <div className="l">Direct · {b.weights?.direct}</div>
                  <strong>{b.direct_dependents_normalized}</strong>
                </div>
                <div>
                  <div className="l">Transitive · {b.weights?.transitive}</div>
                  <strong>{b.transitive_normalized}</strong>
                </div>
                <div>
                  <div className="l">Centrality · {b.weights?.centrality}</div>
                  <strong>{b.centrality_normalized}</strong>
                </div>
              </div>
            )}
            <div className="why">
              <h4>Upstream trace</h4>
              {m.data.explanations.map((e: any) => (
                <p key={e.path}>
                  <span className="mono">{e.path}</span> <span className="soft">(depth {e.depth})</span> — {e.reason}
                </p>
              ))}
            </div>
            {!!m.data.suggested_tests?.length && (
              <div className="why">
                <h4>Suggested tests to run</h4>
                <p className="mono" style={{ color: 'var(--mint)' }}>
                  {m.data.suggested_tests.join(', ')}
                </p>
              </div>
            )}
            {!m.data.affected_count && (
              <p className="soft" style={{ marginTop: '1rem' }}>
                Nothing depends on this file within the detected internal imports.
              </p>
            )}
          </div>
        )}
      </div>
    </div>
  );
}

function ChatView({ id }: { id: string }) {
  const aiStatus = useQuery({ queryKey: ['ai-status'], queryFn: () => api('/api/v1/ai/status') });
  const [msgs, setMsgs] = useState<any[]>([]);
  const [q, setQ] = useState('');
  const [sess, setSess] = useState<string | undefined>();

  const m = useMutation({
    mutationFn: async () =>
      api(`/api/v1/repositories/${id}/chat`, { method: 'POST', body: j({ message: q, session_id: sess }) }),
    onSuccess: (d: any) => {
      setSess(d.session_id);
      setMsgs(x => [...x, { role: 'user', content: q }, { role: 'assistant', content: d.content, citations: d.citations }]);
      setQ('');
    },
  });

  return (
    <div className="split" style={{ marginTop: '0.9rem' }}>
      <div className="thread">
        <div className="thread-body">
          {!msgs.length && (
            <div className="letter">
              <div className="who">Atlas · Grounded Engine</div>
              <p className="soft">
                Ask about how this codebase works. Try “Which files depend on models.py?” or “Where is authentication
                enforced?” Every reply stays within retrieved code and cites its sources. If evidence is thin, it says
                so directly.
              </p>
            </div>
          )}
          {msgs.map((x, i) => (
            <div key={i} className={`letter ${x.role === 'user' ? 'you' : ''}`}>
              <div className="who">{x.role === 'user' ? 'You' : 'Atlas'}</div>
              {x.role === 'user' ? (
                <p>{x.content}</p>
              ) : (
                <div className="chat-md">
                  <ReactMarkdown
                    remarkPlugins={[remarkGfm]}
                    components={{
                      a: ({ href, children }) => (
                        <a href={href} target="_blank" rel="noreferrer noopener">{children}</a>
                      ),
                    }}
                  >
                    {x.content}
                  </ReactMarkdown>
                </div>
              )}
              {x.citations?.map((c: any, ci: number) => (
                <Link key={ci} to={`/app/${id}?file=${encodeURIComponent(c.path)}`} className="cite">
                  {c.path}
                  {c.line_start ? ` :${c.line_start}–${c.line_end}` : ''}
                </Link>
              ))}
            </div>
          ))}
          {m.isPending && <p className="wait">Retrieving code passages and verifying citations…</p>}
          {m.isError && <p className="err">{(m.error as Error).message}</p>}
        </div>
        <form
          className="composer"
          onSubmit={e => {
            e.preventDefault();
            if (q.trim()) m.mutate();
          }}
        >
          <input
            className="field"
            value={q}
            onChange={e => setQ(e.target.value)}
            placeholder="Ask a question about this codebase…"
          />
          <Magnetic variant="solid" disabled={m.isPending}>
            <button className="btn" disabled={m.isPending}>
              {m.isPending ? 'Thinking…' : 'Ask →'}
            </button>
          </Magnetic>
        </form>
      </div>

      <aside className="side note">
        <p className="kicker">How answers are built</p>
        <h3>Strict Grounding</h3>
        <p>
          Retrieval queries code chunks, vector embeddings, file profiles, and the deterministic dependency graph.
          Citations link directly to files and line ranges in the Explorer.
        </p>
        <p className="tiny soft mono" style={{ marginTop: '0.9rem' }}>
          {aiStatus.data ? (
            aiStatus.data.configured ? (
              <>
                engine: {aiStatus.data.provider}/{aiStatus.data.chat_model}
                <br />
                embeddings: {aiStatus.data.embedding_model}
              </>
            ) : (
              <>
                engine: deterministic fallback
                <br />
                set AI_PROVIDER=groq + GROQ_API_KEY
              </>
            )
          ) : (
            'Checking AI engine status…'
          )}
        </p>
      </aside>
    </div>
  );
}

function ReportView({ id }: { id: string }) {
  const q = useQuery({ queryKey: ['report', id], queryFn: () => api(`/api/v1/repositories/${id}/report`) });
  const qc = useQueryClient();
  const [aiReport, setAiReport] = useState<any>(null);
  const gen = useMutation({
    mutationFn: () => api(`/api/v1/repositories/${id}/report/generate`, { method: 'POST' }),
    onSuccess: (d: any) => {
      setAiReport(d);
      qc.invalidateQueries({ queryKey: ['stats', id] });
      qc.invalidateQueries({ queryKey: ['repo', id] });
    },
  });

  if (q.isLoading) return <p className="wait">Compiling architecture report…</p>;
  if (q.isError) return <p className="err">{(q.error as Error).message}</p>;

  const r = aiReport ?? q.data;
  const download = () => {
    const a = document.createElement('a');
    a.href = 'data:application/json;charset=utf-8,' + encodeURIComponent(JSON.stringify(r, null, 2));
    a.download = 'architecture-report.json';
    a.click();
  };
  const pairs = (obj: Record<string, unknown> | undefined) =>
    Object.entries(obj || {})
      .map(([k, v]) => `${k}: ${v}`)
      .join(' · ');

  return (
    <div className="cockpit-scroll">
      <div style={{ marginTop: '1rem' }}>
        <div className="page-head">
          <div>
            <p className="kicker">Architecture Report</p>
            <h2 className="repo-title">{r.repository}</h2>
          </div>
          <div style={{ display: 'flex', gap: '0.55rem' }}>
            <Magnetic variant="line" disabled={gen.isPending || r.llm?.enabled === false}>
              <button
                className="btn-line"
                disabled={gen.isPending || r.llm?.enabled === false}
                onClick={() => gen.mutate()}
                title={
                  r.llm?.enabled === false
                    ? 'AI is disabled for this repository'
                    : 'Synthesize overview with the configured AI model (numbers stay deterministic)'
                }
              >
                {gen.isPending ? 'Synthesizing…' : '✦ AI overview'}
              </button>
            </Magnetic>
            <Magnetic variant="solid">
              <button className="btn" onClick={download}>
                Export JSON
              </button>
            </Magnetic>
          </div>
        </div>

        {gen.isError && <p className="err">{(gen.error as Error).message}</p>}
        <p className="report-lead">{r.overview}</p>
        {r.overview_source && r.overview_source !== 'deterministic' && (
          <p className="tiny soft mono" style={{ marginTop: '0.45rem' }}>
            Overview written by {r.overview_source} · counts verified by static analysis
          </p>
        )}

        <div className="facts">
          <p>
            <strong>Languages</strong> {pairs(r.language_distribution) || '—'}
          </p>
          <p>
            <strong>Directories</strong> {pairs(r.directory_structure) || '—'}
          </p>
          <p>
            <strong>Roles</strong> {pairs(r.architectural_roles) || '—'}
          </p>
          {r.llm && (
            <p>
              <strong>AI usage</strong> {r.llm.enabled ? 'enabled' : 'disabled'} · {r.llm.calls_total ?? 0} calls · ~
              {((r.llm.tokens_total ?? 0) / 1000).toFixed(1)}k tokens recorded
            </p>
          )}
        </div>

        {!!r.hotspot_notes?.length && (
          <div className="panel" style={{ marginTop: '0.9rem', minHeight: 0 }}>
            <h3>Hotspot notes</h3>
            {r.hotspot_notes.map((n: string, i: number) => (
              <p key={i} className="tiny soft" style={{ marginTop: '0.4rem' }}>
                • {n}
              </p>
            ))}
          </div>
        )}

        <div className="two">
          <section className="panel">
            <h3>Hotspots</h3>
            <p className="tiny soft">Files most other modules depend on.</p>
            {(r.potential_hotspots || []).map((x: any) => (
              <div className="hot" key={x.path}>
                <span className="mono">{x.path}</span>
                <span>in {x.in_degree}</span>
              </div>
            ))}
            {!r.potential_hotspots?.length && <p className="soft tiny">None recorded.</p>}
          </section>
          <section className="panel">
            <h3>Disconnected</h3>
            {r.disconnected_components?.length ? (
              r.disconnected_components.map((c: any, i: number) => (
                <p className="mono tiny" key={i} style={{ marginTop: '0.55rem' }}>
                  {c.files.join(', ')}
                </p>
              ))
            ) : (
              <p className="soft tiny">No isolated files.</p>
            )}
            <h3 style={{ marginTop: '1.2rem' }}>Cycles</h3>
            <p style={{ marginTop: '0.4rem' }}>
              <span className={`stamp ${r.dependency_statistics.has_cycles ? 'wait' : 'ok'}`}>
                {r.dependency_statistics.has_cycles ? 'present' : 'none'}
              </span>{' '}
              <span className="soft tiny">
                {r.dependency_statistics.has_cycles
                  ? 'The internal dependency graph contains at least one cycle.'
                  : 'No cycles in the internal graph.'}
              </span>
            </p>
          </section>
        </div>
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
