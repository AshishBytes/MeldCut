import { useEffect, useState } from "react";

interface CountUpProps {
  value: number;
  durationMs?: number;
  suffix?: string;
}

export function CountUp({ value, durationMs = 360, suffix = "" }: CountUpProps) {
  const [display, setDisplay] = useState(value);

  useEffect(() => {
    const start = display;
    if (start === value) return;
    let raf = 0;
    const t0 = performance.now();
    const tick = (now: number) => {
      const p = Math.min(1, (now - t0) / durationMs);
      const eased = 1 - Math.pow(1 - p, 3);
      setDisplay(Math.round(start + (value - start) * eased));
      if (p < 1) raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [value, durationMs]);

  return <span className="tabular-nums">{display}{suffix}</span>;
}

interface TrimWaveformBarProps {
  durationSec: number;
  startSec: number;
  endSec: number;
  bins?: number;
}

export function TrimWaveformBar({
  durationSec,
  startSec,
  endSec,
  bins = 44,
}: TrimWaveformBarProps) {
  const safeTotal = Math.max(durationSec, endSec, 1);
  const startPct = Math.max(0, Math.min(100, (startSec / safeTotal) * 100));
  const endPct = Math.max(startPct, Math.min(100, (endSec / safeTotal) * 100));
  const spanSec = Math.max(0, endSec - startSec);

  return (
    <div className="trim-wave-wrap" aria-label="Clip trim range preview">
      <div className="trim-wave-head">
        <span>Waveform trim window</span>
        <b className="tabular-nums mono-readout">
          {startSec.toFixed(1)}s – {endSec.toFixed(1)}s ({spanSec.toFixed(1)}s)
        </b>
      </div>
      <div className="trim-wave-track">
        <div
          className="trim-wave-window"
          style={{ left: `${startPct}%`, width: `${Math.max(2, endPct - startPct)}%` }}
        />
        <div className="trim-wave-bars" aria-hidden="true">
          {Array.from({ length: bins }).map((_, i) => {
            const pct = (i / bins) * 100;
            const active = pct >= startPct && pct <= endPct;
            const h = 22 + Math.round(Math.abs(Math.sin(i * 0.65) * 50 + Math.cos(i * 1.45) * 20));
            return (
              <span
                key={i}
                className={`trim-bar ${active ? "active" : ""}`}
                style={{ height: `${Math.min(92, h)}%` }}
              />
            );
          })}
        </div>
      </div>
    </div>
  );
}
