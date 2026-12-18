import { useState } from 'react';

interface DemoNode {
  id: string;
  label: string;
  x: number;
  y: number;
  lblX: number;
  lblY: number;
  lang: string;
  note: string;
}

const NODES: DemoNode[] = [
  { id: 'app', label: 'app.py', x: 48, y: 46, lblX: 60, lblY: 42, lang: 'PY', note: 'Entrypoint · imports routes.ts & wires middleware' },
  { id: 'routes', label: 'routes.ts', x: 168, y: 30, lblX: 180, lblY: 26, lang: 'TS', note: 'Router hub · 2 outgoing edges (models.py, db.py)' },
  { id: 'models', label: 'models.py', x: 258, y: 98, lblX: 222, lblY: 124, lang: 'PY', note: 'Domain schema · imported by routes.ts, writes to cli.js' },
  { id: 'db', label: 'db.py', x: 332, y: 38, lblX: 344, lblY: 34, lang: 'PY', note: 'Storage adapter · 2 incoming dependencies' },
  { id: 'cli', label: 'cli.js', x: 406, y: 112, lblX: 356, lblY: 136, lang: 'JS', note: 'Task runner · leaf sink (0 dependents)' },
];

const EDGES: [string, string][] = [
  ['app', 'routes'],
  ['routes', 'models'],
  ['routes', 'db'],
  ['models', 'cli'],
  ['db', 'cli'],
];

/**
 * Interactive dependency schematic on the landing plate.
 * Hover or click any node to inspect its real structural edges.
 */
export function InteractiveConstellation() {
  const [activeId, setActiveId] = useState<string>('routes');
  const activeNode = NODES.find(n => n.id === activeId) || NODES[1];

  const isEdgeHot = (a: string, b: string) => a === activeId || b === activeId;

  return (
    <div className="constellation-box">
      <div className="constellation-head">
        <span>live ast blueprint · hover a node</span>
        <span className="hand-note" style={{ fontSize: '1.08rem' }}>real edges, zero hallucination</span>
      </div>
      <svg className="constellation" viewBox="0 0 460 148" role="img" aria-label="Interactive dependency graph preview">
        {EDGES.map(([from, to]) => {
          const a = NODES.find(n => n.id === from)!;
          const b = NODES.find(n => n.id === to)!;
          const hot = isEdgeHot(from, to);
          return (
            <line
              key={`${from}-${to}`}
              className={`edge ${hot ? 'hot' : ''}`}
              x1={a.x}
              y1={a.y}
              x2={b.x}
              y2={b.y}
            />
          );
        })}
        {NODES.map(n => {
          const active = n.id === activeId;
          return (
            <g
              key={n.id}
              className={`node-g ${active ? 'active' : ''}`}
              onMouseEnter={() => setActiveId(n.id)}
              onClick={() => setActiveId(n.id)}
            >
              {active && <circle cx={n.x} cy={n.y} r="13" fill="rgba(34, 211, 238, 0.14)" />}
              <circle className="node-ring" cx={n.x} cy={n.y} r={active ? 6.5 : 5} />
              <text className="node-lbl" x={n.lblX} y={n.lblY}>
                {n.label}
              </text>
            </g>
          );
        })}
      </svg>
      <div className="constellation-foot">
        <span>
          <strong style={{ color: 'var(--cyan)' }}>[{activeNode.lang}] {activeNode.label}</strong> — {activeNode.note}
        </span>
        <span style={{ color: 'var(--faint)', flexShrink: 0 }}>AST_VERIFIED</span>
      </div>
    </div>
  );
}
