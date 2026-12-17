import { useEffect, useRef, useState } from "react";
import type { CSSProperties, MouseEvent, ReactNode } from "react";

/**
 * Pointer-tracking obsidian card inspired by React Bits SpotlightCard & MotionSites cards.
 */
export function SpotlightCard({
  children,
  className = "",
  spotlightColor = "rgba(125, 144, 255, 0.16)",
  onClick,
  style,
}: {
  children: ReactNode;
  className?: string;
  spotlightColor?: string;
  onClick?: () => void;
  style?: CSSProperties;
}) {
  const ref = useRef<HTMLDivElement>(null);

  const handleMove = (event: MouseEvent<HTMLDivElement>) => {
    const el = ref.current;
    if (!el) return;
    const rect = el.getBoundingClientRect();
    el.style.setProperty("--mx", `${event.clientX - rect.left}px`);
    el.style.setProperty("--my", `${event.clientY - rect.top}px`);
    el.style.setProperty("--spot-color", spotlightColor);
  };

  return (
    <div
      ref={ref}
      onMouseMove={handleMove}
      onClick={onClick}
      style={style}
      role={onClick ? "button" : undefined}
      tabIndex={onClick ? 0 : undefined}
      onKeyDown={onClick ? (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); onClick(); } } : undefined}
      className={`spotlight-card ${onClick ? "interactive" : ""} ${className}`}
    >
      {children}
    </div>
  );
}

/**
 * Animated gradient highlight text inspired by MotionSites hero & React Bits GradientText.
 */
export function GradientText({ children, className = "" }: { children: ReactNode; className?: string }) {
  return <span className={`gradient-text ${className}`}>{children}</span>;
}

/**
 * Subtle metallic sheen text for live statuses inspired by React Bits ShinyText.
 */
export function ShinyText({ children, className = "" }: { children: ReactNode; className?: string }) {
  return <span className={`shiny-text ${className}`}>{children}</span>;
}

/**
 * Smooth rAF number counter inspired by React Bits CountUp.
 */
export function CountUp({ value, durationMs = 480 }: { value: number; durationMs?: number }) {
  const [display, setDisplay] = useState(value);
  const prevRef = useRef(0);

  useEffect(() => {
    const start = prevRef.current;
    const end = Number.isFinite(value) ? value : 0;
    if (start === end) {
      setDisplay(end);
      return;
    }
    let raf = 0;
    const t0 = performance.now();
    const tick = (now: number) => {
      const p = Math.min(1, (now - t0) / durationMs);
      const eased = 1 - Math.pow(1 - p, 3);
      setDisplay(Math.round(start + (end - start) * eased));
      if (p < 1) {
        raf = requestAnimationFrame(tick);
      } else {
        prevRef.current = end;
      }
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [value, durationMs]);

  return <span className="tabular-nums">{display}</span>;
}

/**
 * Top-lit bevel CTA button with subtle animated border glow (MotionSites + StarBorder).
 */
export function StarBorderButton({
  children,
  icon,
  onClick,
  disabled,
  className = "",
}: {
  children: ReactNode;
  icon?: ReactNode;
  onClick?: () => void;
  disabled?: boolean;
  className?: string;
}) {
  return (
    <button type="button" disabled={disabled} onClick={onClick} className={`star-border-btn ${className}`}>
      <span className="star-border-glow" aria-hidden="true" />
      <span className="star-border-inner">
        {icon}
        <span>{children}</span>
      </span>
    </button>
  );
}

const WAVE_BARS = [
  24, 38, 52, 34, 68, 86, 44, 30, 56, 74, 92, 62, 40, 28, 48, 72,
  88, 95, 66, 50, 36, 42, 64, 78, 54, 32, 46, 70, 84, 60, 38, 26,
  44, 58, 76, 90, 68, 42, 30, 52, 64, 48, 34, 40, 62, 46, 32, 22,
];

/**
 * Interactive-style waveform trim visualizer inspired by React Bits TrimRange.
 */
export function TrimWaveformBar({
  startSec,
  endSec,
  maxSec = 90,
}: {
  startSec: number;
  endSec: number;
  maxSec?: number;
}) {
  const safeMax = Math.max(maxSec, endSec, 10);
  const startPct = Math.max(0, Math.min(100, (startSec / safeMax) * 100));
  const endPct = Math.max(startPct + 2, Math.min(100, (endSec / safeMax) * 100));

  return (
    <div className="trim-wave-wrap" aria-label="Clip trim range preview">
      <div className="trim-wave-head">
        <span>WAVEFORM TRIM WINDOW</span>
        <b className="tabular-nums">{startSec.toFixed(1)}s → {endSec.toFixed(1)}s ({Math.max(0, endSec - startSec).toFixed(1)}s)</b>
      </div>
      <div className="trim-wave-track">
        <div className="trim-wave-window" style={{ left: `${startPct}%`, width: `${endPct - startPct}%` }} />
        <div className="trim-wave-bars">
          {WAVE_BARS.map((h, idx) => {
            const pct = (idx / WAVE_BARS.length) * 100;
            const active = pct >= startPct && pct <= endPct;
            return <span key={idx} className={active ? "active" : ""} style={{ height: `${h}%` }} />;
          })}
        </div>
      </div>
    </div>
  );
}
