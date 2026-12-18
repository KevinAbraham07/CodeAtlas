import { useEffect, useRef, type ReactNode } from 'react';

interface CodeViewerProps {
  source: string;
  highlightRange?: [number, number] | null;
}

const TOKEN_RE =
  /(\/\/.*$|#.*$|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|`(?:\\.|[^`\\])*`|\b(?:import|from|export|default|function|const|let|var|return|async|await|def|class|if|elif|else|for|while|try|except|finally|with|as|raise|yield|type|interface|extends|implements|new|true|false|null|None|True|False)\b|\b\d+(?:\.\d+)?\b)/gm;

function renderHighlightedLine(line: string) {
  if (!line) return ' ';
  const parts: ReactNode[] = [];
  let lastIdx = 0;
  TOKEN_RE.lastIndex = 0;
  let m: RegExpExecArray | null;
  let key = 0;

  while ((m = TOKEN_RE.exec(line)) !== null) {
    if (m.index > lastIdx) {
      parts.push(<span key={key++}>{line.slice(lastIdx, m.index)}</span>);
    }
    const tok = m[0];
    let cls = 'tok-kw';
    if (tok.startsWith('//') || tok.startsWith('#')) cls = 'tok-com';
    else if (tok.startsWith('"') || tok.startsWith("'") || tok.startsWith('`')) cls = 'tok-str';
    else if (/^\d/.test(tok)) cls = 'tok-num';
    parts.push(
      <span key={key++} className={cls}>
        {tok}
      </span>,
    );
    lastIdx = m.index + tok.length;
  }

  if (lastIdx < line.length) {
    parts.push(<span key={key++}>{line.slice(lastIdx)}</span>);
  }
  return parts;
}

/**
 * Displays source code with subtle syntax tinting and supports scrolling
 * to highlighted evidence line ranges from the file dossier.
 */
export function CodeViewer({ source, highlightRange }: CodeViewerProps) {
  const containerRef = useRef<HTMLPreElement>(null);

  useEffect(() => {
    if (!highlightRange || !containerRef.current) return;
    const target = containerRef.current.querySelector(`[data-line="${highlightRange[0]}"]`);
    if (target) {
      target.scrollIntoView({ behavior: 'smooth', block: 'center' });
    }
  }, [highlightRange, source]);

  const lines = source.split('\n');

  return (
    <pre className="src" ref={containerRef}>
      {lines.map((line, i) => {
        const ln = i + 1;
        const isHighlighted =
          !!highlightRange && ln >= highlightRange[0] && ln <= (highlightRange[1] || highlightRange[0]);
        return (
          <div className={`src-line ${isHighlighted ? 'hl' : ''}`} key={ln} data-line={ln}>
            <span className="ln">{ln}</span>
            <span>{renderHighlightedLine(line)}</span>
          </div>
        );
      })}
    </pre>
  );
}
