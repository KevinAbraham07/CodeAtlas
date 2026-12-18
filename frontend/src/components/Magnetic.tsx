import { useEffect, useRef, type ReactNode } from 'react';

interface MagneticProps {
  children: ReactNode;
  variant?: 'solid' | 'line';
  disabled?: boolean;
  className?: string;
}

type PointerPos = { x: number; y: number };
type Subscriber = (pos: PointerPos) => void;

const subscribers = new Set<Subscriber>();
let globalListening = false;
let pointerPos: PointerPos = { x: -9999, y: -9999 };

function onGlobalPointerMove(e: PointerEvent) {
  pointerPos = { x: e.clientX, y: e.clientY };
  subscribers.forEach(fn => fn(pointerPos));
}

function onGlobalPointerLeave() {
  pointerPos = { x: -9999, y: -9999 };
  subscribers.forEach(fn => fn(pointerPos));
}

function subscribePointer(fn: Subscriber) {
  subscribers.add(fn);
  if (!globalListening && typeof window !== 'undefined') {
    window.addEventListener('pointermove', onGlobalPointerMove, { passive: true });
    document.addEventListener('mouseleave', onGlobalPointerLeave);
    globalListening = true;
  }
  return () => {
    subscribers.delete(fn);
    if (subscribers.size === 0 && globalListening && typeof window !== 'undefined') {
      window.removeEventListener('pointermove', onGlobalPointerMove);
      document.removeEventListener('mouseleave', onGlobalPointerLeave);
      globalListening = false;
    }
  };
}

function clamp(v: number, min: number, max: number) {
  return Math.max(min, Math.min(max, v));
}

const REACH = 72;
const MAX_PULL = 3;

/**
 * Moves a real button a few pixels toward the pointer and lays a soft
 * highlight on it. The control itself stays a normal button.
 */
export function Magnetic({ children, variant = 'line', disabled = false, className = '' }: MagneticProps) {
  const wrapRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const wrap = wrapRef.current;
    if (!wrap) return;

    const reduced =
      typeof window !== 'undefined' && window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;

    const cur = { x: 0, y: 0, g: 0 };
    const tgt = { x: 0, y: 0, g: 0 };
    let raf = 0;

    const paint = () => {
      wrap.style.transform = `translate3d(${cur.x.toFixed(2)}px, ${cur.y.toFixed(2)}px, 0)`;
      wrap.style.setProperty('--glow', cur.g.toFixed(3));
    };

    const step = () => {
      raf = 0;
      let moving = false;
      (['x', 'y', 'g'] as const).forEach(k => {
        const diff = tgt[k] - cur[k];
        if (Math.abs(diff) > 0.04) {
          cur[k] += diff * 0.16;
          moving = true;
        } else {
          cur[k] = tgt[k];
        }
      });
      paint();
      if (moving) raf = window.requestAnimationFrame(step);
    };

    const kick = () => {
      if (!raf) raf = window.requestAnimationFrame(step);
    };

    if (disabled || reduced) {
      tgt.x = 0;
      tgt.y = 0;
      tgt.g = 0;
      kick();
      return () => {
        if (raf) window.cancelAnimationFrame(raf);
      };
    }

    const unsub = subscribePointer(({ x: px, y: py }) => {
      if (px < -9000) {
        tgt.x = 0;
        tgt.y = 0;
        tgt.g = 0;
        kick();
        return;
      }

      const rect = wrap.getBoundingClientRect();
      if (rect.width === 0 || rect.height === 0) return;

      const cx = rect.left + rect.width / 2;
      const cy = rect.top + rect.height / 2;
      const dx = px - cx;
      const dy = py - cy;
      const dist = Math.hypot(dx, dy);

      if (dist > REACH) {
        if (tgt.x !== 0 || tgt.y !== 0 || tgt.g !== 0) {
          tgt.x = 0;
          tgt.y = 0;
          tgt.g = 0;
          kick();
        }
        return;
      }

      const strength = 1 - dist / REACH;
      tgt.x = clamp(dx * 0.12, -MAX_PULL, MAX_PULL);
      tgt.y = clamp(dy * 0.14, -MAX_PULL, MAX_PULL);
      tgt.g = strength;
      wrap.style.setProperty('--mx', `${clamp(((px - rect.left) / rect.width) * 100, 0, 100)}%`);
      wrap.style.setProperty('--my', `${clamp(((py - rect.top) / rect.height) * 100, 0, 100)}%`);
      kick();
    });

    return () => {
      unsub();
      if (raf) window.cancelAnimationFrame(raf);
    };
  }, [disabled]);

  return (
    <div ref={wrapRef} className={`mag-wrap mag-${variant} ${disabled ? 'is-disabled' : ''} ${className}`}>
      <span className="mag-sheen" aria-hidden />
      {children}
    </div>
  );
}
