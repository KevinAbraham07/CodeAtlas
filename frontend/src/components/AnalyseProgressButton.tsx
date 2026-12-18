import { useEffect, useState, type ReactNode } from 'react';
import { Magnetic } from './Magnetic';

interface AnalyseProgressButtonProps {
  label: ReactNode;
  stages?: string[];
  isActive: boolean;
  isDone?: boolean;
  disabled?: boolean;
  fullWidth?: boolean;
  progress?: number;
  stageLabel?: string;
  title?: string;
  onClick: () => void;
}

const DEFAULT_STAGES = ['Working…'];

/**
 * Clean pending-state button: label swaps to the current stage with a small
 * spinner while active. No morphing, no flying elements — progress that
 * matters (analysis jobs) lives in the docked progress bar.
 */
export function AnalyseProgressButton({
  label,
  stages = DEFAULT_STAGES,
  isActive,
  isDone = false,
  disabled = false,
  fullWidth = false,
  stageLabel,
  title,
  onClick,
}: AnalyseProgressButtonProps) {
  const [stageIdx, setStageIdx] = useState(0);

  useEffect(() => {
    if (!isActive) { setStageIdx(0); return; }
    const t = window.setInterval(() => setStageIdx(i => Math.min(i + 1, stages.length - 1)), 900);
    return () => window.clearInterval(t);
  }, [isActive, stages.length]);

  const text = isDone ? 'Done ✓' : isActive ? (stageLabel || stages[stageIdx] || 'Working…') : label;

  return (
    <Magnetic variant="solid" disabled={disabled || isActive} className={fullWidth ? 'w-full' : ''}>
      <button
        type="button"
        className="btn"
        title={title}
        disabled={disabled || isActive}
        aria-busy={isActive}
        onClick={() => { if (!isActive && !disabled) onClick(); }}
        style={fullWidth ? { width: '100%' } : undefined}
      >
        {isActive && <span className="btn-spinner" aria-hidden />}
        {text}
      </button>
    </Magnetic>
  );
}
