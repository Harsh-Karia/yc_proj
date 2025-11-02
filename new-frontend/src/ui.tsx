import React, { useEffect, useMemo, useRef } from "react";
import { motion, useMotionValue, useSpring, useTransform, useReducedMotion } from "framer-motion";

// Hook: mouse glow
export function useMouseGlow() {
  const x = useMotionValue(0);
  const y = useMotionValue(0);
  const r = useSpring(useTransform(x, [0, typeof window !== "undefined" ? window.innerWidth : 1], [120, -120]), { stiffness: 140, damping: 20 });
  const g = useSpring(useTransform(y, [0, typeof window !== "undefined" ? window.innerHeight : 1], [120, -120]), { stiffness: 140, damping: 20 });
  const ref = useRef<HTMLDivElement | null>(null);
  useEffect(() => {
    const handler = (e: MouseEvent) => { x.set(e.clientX); y.set(e.clientY); };
    window.addEventListener("mousemove", handler);
    return () => window.removeEventListener("mousemove", handler);
  }, [x, y]);
  return { x, y, r, g, ref };
}

// Background FX
export const NoiseOverlay = () => (
  <div className="pointer-events-none fixed inset-0 -z-10 opacity-[0.08] [background:repeating-linear-gradient(0deg,rgba(255,255,255,0.25)_0_1px,transparent_1px_2px)]" />
);

export const AuroraVideoBG = () => {
  const rm = useReducedMotion();
  return (
    <div className="pointer-events-none fixed inset-0 -z-20 overflow-hidden">
      {!rm ? (
        <video className="absolute inset-0 h-full w-full object-cover" autoPlay muted loop playsInline poster="/aurora.jpg">
          <source src="/aurora.webm" type="video/webm" />
          <source src="/aurora.mp4" type="video/mp4" />
        </video>
      ) : (
        <div className="absolute inset-0 bg-[radial-gradient(1200px_600px_at_80%_0%,#0b1220_10%,transparent_60%),radial-gradient(1000px_800px_at_10%_100%,#0ea5e9_8%,transparent_60%),radial-gradient(900px_700px_at_90%_60%,#22d3ee_6%,transparent_60%)]" />
      )}
      <div className="absolute inset-0 bg-[radial-gradient(1200px_800px_at_50%_-20%,rgba(2,6,23,0.3),transparent_60%)] mix-blend-soft-light" />
      <div className="absolute inset-0 bg-[radial-gradient(900px_500px_at_50%_120%,rgba(2,6,23,0.55),transparent_60%)]" />
    </div>
  );
};

export const AuroraRibbons = () => (
  <>
    <div className="pointer-events-none fixed -left-24 -top-24 -z-10 h-[520px] w-[520px] rounded-full opacity-50 blur-3xl [background:conic-gradient(from_180deg_at_50%_50%,#22d3ee_0deg,transparent_140deg,#0ea5e9_220deg,transparent_360deg)] animate-[spin_40s_linear_infinite]" />
    <div className="pointer-events-none fixed -right-32 top-1/3 -z-10 h-[620px] w-[620px] rounded-full opacity-40 blur-[72px] [background:conic-gradient(from_45deg_at_50%_50%,#7dd3fc_0deg,transparent_120deg,#22d3ee_240deg,transparent_360deg)] animate-[spin_55s_linear_infinite_reverse]" />
  </>
);

export const CursorTrail = () => {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const rm = useReducedMotion();
  useEffect(() => {
    if (rm) return;
    const canvas = canvasRef.current!;
    const ctx = canvas.getContext("2d")!;
    let w = (canvas.width = window.innerWidth);
    let h = (canvas.height = window.innerHeight);
    const dpr = Math.min(2, window.devicePixelRatio || 1);
    canvas.width = w * dpr; canvas.height = h * dpr; ctx.scale(dpr, dpr);

    const particles: { x: number; y: number; vx: number; vy: number; life: number }[] = [];
    let mx = -9999, my = -9999;

    const onMove = (e: MouseEvent) => {
      mx = e.clientX; my = e.clientY;
      for (let i = 0; i < 6; i++) {
        const a = Math.random() * Math.PI * 2;
        const s = Math.random() * 1.5 + 0.5;
        particles.push({ x: mx, y: my, vx: Math.cos(a) * s, vy: Math.sin(a) * s, life: 1 });
      }
    };
    const onResize = () => {
      w = window.innerWidth; h = window.innerHeight;
      canvas.width = w * dpr; canvas.height = h * dpr; ctx.scale(dpr, dpr);
    };
    window.addEventListener("mousemove", onMove);
    window.addEventListener("resize", onResize);

    let raf = 0;
    const loop = () => {
      raf = requestAnimationFrame(loop);
      ctx.clearRect(0, 0, w, h);
      if (mx > 0) {
        const grd = ctx.createRadialGradient(mx, my, 0, mx, my, 140);
        grd.addColorStop(0, "rgba(56,189,248,0.20)");
        grd.addColorStop(1, "rgba(56,189,248,0)");
        ctx.fillStyle = grd; ctx.beginPath(); ctx.arc(mx, my, 140, 0, Math.PI * 2); ctx.fill();
      }
      for (let i = particles.length - 1; i >= 0; i--) {
        const p = particles[i];
        p.x += p.vx; p.y += p.vy; p.life -= 0.02;
        if (p.life <= 0) { particles.splice(i, 1); continue; }
        ctx.globalAlpha = Math.max(0, p.life);
        ctx.fillStyle = "rgba(165,243,252,0.95)";
        ctx.fillRect(p.x, p.y, 2, 2);
        ctx.globalAlpha = 1;
      }
    };
    loop();
    return () => { cancelAnimationFrame(raf); window.removeEventListener("mousemove", onMove); window.removeEventListener("resize", onResize); };
  }, [rm]);
  return <canvas ref={canvasRef} className="pointer-events-none fixed inset-0 -z-10" />;
};

export const BokehOrbs = () => {
  const rm = useReducedMotion();
  const seeds = useMemo(() => Array.from({ length: 18 }, (_, i) => i), []);
  return (
    <div className="pointer-events-none fixed inset-0 -z-10">
      {seeds.map((i) => (
        <motion.span
          key={i}
          initial={{ opacity: 0.08, scale: 0.9, x: Math.random() * (typeof window !== "undefined" ? window.innerWidth : 1000), y: Math.random() * (typeof window !== "undefined" ? window.innerHeight : 800) }}
          animate={rm ? {} : { opacity: [0.08, 0.2, 0.08], y: ["0%", "-6%", "0%"], x: ["0%", "2%", "0%"], scale: [0.9, 1.1, 0.9] }}
          transition={{ duration: 16 + Math.random() * 10, repeat: Infinity, ease: "easeInOut", delay: Math.random() * 4 }}
          className="absolute h-24 w-24 rounded-full bg-gradient-to-tr from-cyan-400/10 to-sky-300/5 blur-2xl"
          style={{ mixBlendMode: "screen" }}
        />
      ))}
    </div>
  );
};

// Glass + atoms
export const GlassPane: React.FC<{ className?: string; children: React.ReactNode }> = ({ className, children }) => (
  <div className={"relative overflow-hidden rounded-3xl border border-white/10 bg-white/5 backdrop-blur-xl " + (className || "")}>
    <span className="pointer-events-none absolute -inset-px rounded-3xl bg-[conic-gradient(from_var(--a),#ffffff4d_0deg,transparent_120deg,#ffffff33_240deg,transparent_360deg)] [--a:0deg] animate-[spin_14s_linear_infinite] opacity-60" />
    <span className="pointer-events-none absolute inset-0 rounded-3xl bg-gradient-to-b from-white/10 via-transparent to-transparent" />
    <div className="relative z-10">{children}</div>
  </div>
);

export const MagneticButton: React.FC<{ children: React.ReactNode; className?: string; onClick?: () => void; disabled?: boolean }> = ({ children, className, onClick, disabled }) => {
  const ref = useRef<HTMLButtonElement | null>(null);
  const mx = useMotionValue(0);
  const my = useMotionValue(0);
  const rx = useTransform(my, [-50, 50], [8, -8]);
  const ry = useTransform(mx, [-50, 50], [-8, 8]);
  return (
    <motion.button
      ref={ref}
      disabled={disabled}
      onMouseMove={(e) => {
        if (disabled) return;
        const rect = ref.current?.getBoundingClientRect();
        if (!rect) return;
        mx.set(e.clientX - (rect.left + rect.width / 2));
        my.set(e.clientY - (rect.top + rect.height / 2));
      }}
      onMouseLeave={() => { mx.set(0); my.set(0); }}
      onClick={disabled ? undefined : onClick}
      style={{ rotateX: disabled ? 0 : rx, rotateY: disabled ? 0 : ry }}
      className={"group relative inline-flex items-center gap-2 rounded-2xl px-5 py-3 font-medium transition-transform [transform-style:preserve-3d] select-none bg-gradient-to-br from-zinc-900/80 via-zinc-800/80 to-zinc-900/80 border border-white/10 shadow-lg hover:shadow-2xl hover:-translate-y-0.5 active:translate-y-0 disabled:opacity-50 disabled:cursor-not-allowed disabled:hover:shadow-lg disabled:hover:-translate-y-0 " + (className || "")}
    >
      <span className="pointer-events-none absolute -inset-[1px] rounded-2xl bg-[conic-gradient(from_var(--a),#ffffff50_0deg,transparent_60deg,#ffffff50_120deg,transparent_180deg)] [--a:0deg] animate-[spin_3s_linear_infinite] opacity-0 transition-opacity group-hover:opacity-100" />
      <span className="pointer-events-none absolute inset-[2px] rounded-2xl bg-[radial-gradient(#ffffff20,transparent_60%)] opacity-0 transition-opacity group-hover:opacity-100" />
      <span className="relative z-10 flex items-center gap-2">{children}</span>
    </motion.button>
  );
};

export const SectionHeader: React.FC<{ eyebrow?: string; title: string; subtitle?: string }> = ({ eyebrow, title, subtitle }) => (
  <div className="mx-auto mb-8 max-w-3xl text-center">
    {eyebrow && (
      <div className="inline-flex items-center gap-2 rounded-full border border-white/10 bg-white/10 px-3 py-1 text-xs text-zinc-100/80 backdrop-blur">
        {/** you can drop an icon before text in callers */}
        {eyebrow}
      </div>
    )}
    <h2 className="mt-4 text-3xl font-bold tracking-tight md:text-4xl">{title}</h2>
    {subtitle && <p className="mt-2 text-zinc-200/80">{subtitle}</p>}
  </div>
);
