import { useEffect, useState } from "react";

interface BootScreenProps {
  onComplete: () => void;
}

const BOOT_STEPS = [
  { p: 25, t: "Calibrating 3D Holographic Core..." },
  { p: 55, t: "Initializing 5-Agent Neural Mesh..." },
  { p: 85, t: "Synchronizing Local Security Sidecar..." },
  { p: 100, t: "SENTINEL AI Command Centre Online." }
];

export function BootScreen({ onComplete }: BootScreenProps) {
  const [stepIndex, setStepIndex] = useState(0);
  const [fading, setFading] = useState(false);

  useEffect(() => {
    const timer = window.setInterval(() => {
      setStepIndex((prev) => {
        if (prev >= BOOT_STEPS.length - 1) {
          window.clearInterval(timer);
          setFading(true);
          window.setTimeout(onComplete, 450);
          return prev;
        }
        return prev + 1;
      });
    }, 420);
    return () => window.clearInterval(timer);
  }, [onComplete]);

  const current = BOOT_STEPS[stepIndex] ?? BOOT_STEPS[0];

  return (
    <div
      className={`fixed inset-0 z-50 flex flex-col items-center justify-center bg-[#020611] transition-opacity duration-500 ${
        fading ? "pointer-events-none opacity-0" : "opacity-100"
      }`}
    >
      <div className="relative mb-6 flex h-56 w-56 items-center justify-center">
        <div className="boot-ring absolute inset-0 rounded-full border border-sentinel-cyan/60" />
        <div
          className="boot-ring absolute inset-0 rounded-full border border-sentinel-blue/50"
          style={{ animationDelay: "0.6s" }}
        />
        <div
          className="boot-ring absolute inset-0 rounded-full border border-sentinel-cyan/40"
          style={{ animationDelay: "1.2s" }}
        />

        <div className="relative flex h-24 w-24 items-center justify-center rounded-2xl border border-sentinel-cyan/60 bg-navy-900/90 shadow-[0_0_50px_rgba(0,240,255,0.35)]">
          <svg className="h-14 w-14 text-sentinel-cyan" viewBox="0 0 64 64" fill="none">
            <polygon
              points="32,4 56,18 56,46 32,60 8,46 8,18"
              stroke="currentColor"
              strokeWidth="2.5"
              fill="rgba(0,240,255,0.08)"
            />
            <polygon points="32,14 48,23 48,41 32,50 16,41 16,23" stroke="#1a8cff" strokeWidth="1.5" />
            <circle cx="32" cy="32" r="7" stroke="currentColor" strokeWidth="2" fill="rgba(0,240,255,0.3)" />
          </svg>
        </div>
      </div>

      <h1 className="glow-text mb-2 font-display text-3xl font-bold tracking-[0.28em] text-white md:text-4xl">
        SENTINEL AI
      </h1>
      <p className="mb-5 font-mono text-xs uppercase tracking-[0.2em] text-sentinel-cyan">{current.t}</p>

      <div className="mb-8 h-1.5 w-72 overflow-hidden rounded-full border border-sentinel-cyan/20 bg-slate-800/80 md:w-96">
        <div
          className="h-full bg-gradient-to-r from-sentinel-blue via-sentinel-cyan to-sentinel-emerald transition-all duration-300"
          style={{ width: `${current.p}%` }}
        />
      </div>

      <button
        type="button"
        onClick={onComplete}
        className="rounded-full border border-sentinel-cyan/40 px-5 py-2 font-mono text-xs uppercase tracking-widest text-sentinel-cyan transition hover:bg-sentinel-cyan/15"
      >
        Skip Boot Sequence →
      </button>
    </div>
  );
}
