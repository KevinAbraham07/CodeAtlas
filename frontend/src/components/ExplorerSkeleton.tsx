export function ExplorerSkeleton({ leaving = false }: { leaving?: boolean }) {
  return (
    <div
      className={`explorer-shell skel-wrap ${leaving ? 'is-leaving' : ''}`}
      aria-busy={!leaving}
      aria-hidden={leaving}
      aria-label="Loading workspace"
    >
      <div className="metrics">
        {[0, 1, 2, 3].map(i => (
          <article key={i}>
            <div className="skel skel-label" />
            <div className="skel skel-num" style={{ animationDelay: `${i * 70}ms` }} />
          </article>
        ))}
      </div>

      <div className="charts">
        <section className="panel">
          <div className="skel skel-title" />
          <div className="lang-split" style={{ marginTop: '0.6rem' }}>
            <div className="skel skel-ring" />
            <div style={{ display: 'grid', gap: '0.5rem' }}>
              {[0, 1, 2, 3].map(i => (
                <div key={i} className="skel skel-line" style={{ width: `${85 - i * 10}%`, animationDelay: `${i * 60}ms` }} />
              ))}
            </div>
          </div>
        </section>
        <section className="panel">
          <div className="skel skel-title" />
          <div style={{ display: 'grid', gap: '0.65rem', marginTop: '1rem' }}>
            {[92, 76, 61, 48, 35].map((w, i) => (
              <div key={i} className="skel skel-bar" style={{ width: `${w}%`, animationDelay: `${i * 80}ms` }} />
            ))}
          </div>
        </section>
      </div>

      <div className="workbench">
        <section>
          <div className="file-search">
            <div className="skel skel-input" />
          </div>
          <div style={{ padding: '0.65rem 0.75rem', display: 'grid', gap: '0.55rem' }}>
            {[74, 88, 62, 81, 68, 90, 58, 77, 83, 64].map((w, i) => (
              <div key={i} className="skel skel-line" style={{ width: `${w}%`, animationDelay: `${i * 40}ms` }} />
            ))}
          </div>
        </section>

        <section>
          <div className="pane-head">
            <div className="skel skel-line" style={{ width: '11rem', height: '0.7rem' }} />
          </div>
          <div style={{ padding: '0.9rem 1.1rem', display: 'grid', gap: '0.6rem' }}>
            {[55, 78, 42, 84, 67, 72, 39, 88, 64, 52, 79, 46].map((w, i) => (
              <div key={i} className="skel skel-line" style={{ width: `${w}%`, animationDelay: `${i * 35}ms` }} />
            ))}
          </div>
        </section>

        <section className="dossier">
          <div className="skel skel-line" style={{ width: '70%', height: '0.95rem' }} />
          <div className="skel skel-line" style={{ width: '48%', marginTop: '0.5rem' }} />
          <div className="skel skel-badge" style={{ marginTop: '1rem' }} />
          <div style={{ display: 'grid', gap: '0.55rem', marginTop: '1rem' }}>
            {[95, 88, 76, 91, 62].map((w, i) => (
              <div key={i} className="skel skel-line" style={{ width: `${w}%`, animationDelay: `${i * 55}ms` }} />
            ))}
          </div>
        </section>
      </div>
    </div>
  );
}
