import React, { useRef, useState } from "react";
import { motion, useTransform, useScroll, useReducedMotion } from "framer-motion";
import { Rocket, Calendar, Mail, CheckCircle2, Sparkles, Wand2, Play, MousePointer2, Zap, TimerReset } from "lucide-react";
import confetti from "canvas-confetti";
import {
  useMouseGlow, AuroraVideoBG, AuroraRibbons, CursorTrail, BokehOrbs, NoiseOverlay,
  GlassPane, MagneticButton, SectionHeader
} from "./ui";
import Dashboard from "./Dashboard";

// ---------- small atoms kept here ----------
const Marquee: React.FC<{ items: string[] }> = ({ items }) => {
  const [paused, setPaused] = useState(false);
  return (
    <div className="relative overflow-hidden" onMouseEnter={() => setPaused(true)} onMouseLeave={() => setPaused(false)}>
      <div className="pointer-events-none absolute inset-y-0 left-0 w-24 bg-gradient-to-r from-zinc-950/80 to-transparent" />
      <div className="pointer-events-none absolute inset-y-0 right-0 w-24 bg-gradient-to-l from-zinc-950/80 to-transparent" />
      <motion.div className="flex gap-10 whitespace-nowrap py-4"
        animate={{ x: paused ? 0 : [0, -600] }}
        transition={{ duration: 16, repeat: Infinity, ease: "linear" }}>
        {[...items, ...items].map((label, i) => (
          <div key={i} className="rounded-xl border border-white/10 bg-white/10 px-4 py-2 text-sm text-zinc-100/90 shadow backdrop-blur">
            {label}
          </div>
        ))}
      </motion.div>
    </div>
  );
};

const TiltCard: React.FC<{ icon: React.ReactNode; title: string; body: string; delay?: number }> = ({ icon, title, body, delay = 0 }) => (
  <motion.div
    initial={{ y: 20, opacity: 0 }}
    whileInView={{ y: 0, opacity: 1 }}
    viewport={{ once: true, margin: "-20%" }}
    transition={{ duration: 0.6, delay }}
    className="relative overflow-hidden rounded-3xl border border-white/10 bg-white/5 p-6 shadow-xl backdrop-blur-xl"
  >
    <div className="relative flex items-center gap-3">
      <div className="grid h-10 w-10 place-items-center rounded-2xl bg-white/10 text-white/90">{icon}</div>
      <h3 className="text-lg font-semibold tracking-tight text-white">{title}</h3>
    </div>
    <p className="relative mt-3 text-sm leading-relaxed text-zinc-100/80">{body}</p>
  </motion.div>
);

const CTAButtons: React.FC<{ onTryDemo: () => void }> = ({ onTryDemo }) => {
  const fire = () => confetti({ particleCount: 140, spread: 70, origin: { y: 0.2 }, scalar: 1.1, ticks: 180, colors: ["#22d3ee", "#67e8f9", "#a5f3fc", "#e2e8f0"] });
  return (
    <>
      <MagneticButton className="px-6 py-3" onClick={() => { fire(); onTryDemo(); }}>
        <Rocket className="h-4 w-4" />
        <span>Try the live demo</span>
      </MagneticButton>
      <MagneticButton className="bg-white/10">
        <Play className="h-4 w-4" />
        <span>Watch 30s preview</span>
      </MagneticButton>
    </>
  );
};
// -------------------------------------------

// Scroll-scrubbed hero (fixed: no .to())
const ScrollHero: React.FC<{ onTryDemo: () => void }> = ({ onTryDemo }) => {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const { scrollYProgress } = useScroll({ target: containerRef, offset: ["start start", "end start"] });
  const rm = useReducedMotion();
  const scale = useTransform(scrollYProgress, [0, 1], [1, 1.12]);
  const blurVal = useTransform(scrollYProgress, [0, 1], [0, 6]);
  const blurFilter = useTransform(blurVal, (b) => `blur(${b}px)`);

  return (
    <header ref={containerRef} className="relative mx-auto mt-2 max-w-7xl px-6">
      <GlassPane className="mx-auto max-w-4xl overflow-hidden p-0 text-center">
        <div className="relative">
          <motion.video
            style={{ scale, filter: blurFilter }}
            className="h-[420px] w-full object-cover"
            autoPlay muted loop playsInline preload="metadata" poster="/aurora.jpg"
          >
            {/* If your /public/reel.mp4 is empty, comment out the next line */}
            <source src="/reel.mp4" type="video/mp4" />
          </motion.video>

          <div className="pointer-events-none absolute inset-0 bg-gradient-to-t from-[#050810] via-transparent to-transparent" />
          <div className="absolute inset-x-0 bottom-0 p-8">
            <div className="inline-flex items-center gap-2 rounded-full border border-white/10 bg-white/10 px-3 py-1 text-xs text-zinc-100/80 backdrop-blur">
              <Wand2 className="h-3.5 w-3.5" /> Supercharged UI with motion
            </div>
            <h1 className="mt-3 text-5xl font-bold leading-[1.1] tracking-tight md:text-6xl">
              Turn chaos into <span className="bg-gradient-to-r from-sky-400 to-cyan-300 bg-clip-text text-transparent">planned focus</span>
            </h1>
            <p className="mx-auto mt-3 max-w-2xl text-lg text-zinc-200/85">
              FlowPilot ingests your inbox and auto-plans deep-work blocks on your calendar. Stunningly fast. Unreasonably clean.
            </p>
            <div className="mt-6 flex flex-col items-center justify-center gap-3 sm:flex-row">
              <CTAButtons onTryDemo={onTryDemo} />
            </div>
          </div>
        </div>
      </GlassPane>
    </header>
  );
};

const MediaTile: React.FC<{ src: string; caption: string }> = ({ src, caption }) => (
  <div className="relative overflow-hidden rounded-3xl border border-white/10 bg-white/5 shadow-xl">
    <video className="h-56 w-full object-cover" muted playsInline loop preload="metadata" poster="/aurora.jpg">
      <source src={src} type="video/mp4" />
    </video>
    <div className="absolute inset-x-0 bottom-0 flex items-center justify-between gap-3 p-3 text-xs">
      <span className="rounded-full border border-white/10 bg-black/30 px-2 py-1 backdrop-blur">{caption}</span>
      <span className="rounded-full border border-white/10 bg-white/10 px-2 py-1 text-[10px] uppercase tracking-wider backdrop-blur">Loop</span>
    </div>
  </div>
);

const MediaGallery: React.FC = () => (
  <section id="showcase" className="mx-auto max-w-7xl px-6 py-16">
    <SectionHeader eyebrow="Showcase" title="Tiny loops that feel magical" subtitle="Delightful micro-moments from the product." />
    <div className="grid gap-6 md:grid-cols-3">
      {[
        { src: "/showcase/clip-1.mp4", caption: "One-tap triage" },
        { src: "/showcase/clip-2.mp4", caption: "Auto-block focus" },
        { src: "/showcase/clip-3.mp4", caption: "Celebrate done" },
      ].map((m, i) => <MediaTile key={i} src={m.src} caption={m.caption} />)}
    </div>
  </section>
);

const PersonaSwitch: React.FC = () => {
  const [p, setP] = useState<"student" | "founder">("student");
  return (
    <section className="mx-auto max-w-7xl px-6">
      <GlassPane className="mx-auto flex max-w-3xl items-center justify-between p-4">
        <div className="text-sm">Optimize for
          <span className="ml-2 rounded-full border border-white/10 bg-white/10 px-2 py-1 text-xs">{p === "student" ? "Deep Study" : "Founder Ops"}</span>
        </div>
        <div className="flex gap-2">
          <MagneticButton className={`text-sm px-3 py-1.5 ${p === "student" ? "bg-white/20" : "bg-white/10"}`} onClick={() => setP("student")}>Student</MagneticButton>
          <MagneticButton className={`text-sm px-3 py-1.5 ${p === "founder" ? "bg-white/20" : "bg-white/10"}`} onClick={() => setP("founder")}>Founder</MagneticButton>
        </div>
      </GlassPane>
    </section>
  );
};

const HowItWorks: React.FC = () => (
  <section id="howitworks" className="mx-auto max-w-7xl px-6 pb-4">
    <SectionHeader eyebrow="How it works" title="Email → Task → Time-blocked Focus" subtitle="Three steps, all automated. You stay in flow." />
    <div className="grid gap-6 md:grid-cols-3">
      {[
        { icon: <MousePointer2 className="h-4 w-4" />, title: "Capture", copy: "FlowPilot watches for actionable emails and flags them for conversion." },
        { icon: <Zap className="h-4 w-4" />, title: "Transform", copy: "We pull intents, durations, and due-dates using on-device models." },
        { icon: <TimerReset className="h-4 w-4" />, title: "Schedule", copy: "Blocks are placed into your calendar with buffers to protect deep work." },
      ].map((s, i) => (
        <GlassPane key={i} className="p-5">
          <div className="mb-2 inline-flex items-center gap-2 rounded-full border border-white/10 bg-white/10 px-3 py-1 text-xs text-zinc-100/80 backdrop-blur">
            {s.icon}
            <span className="font-medium">{s.title}</span>
          </div>
          <p className="text-sm text-zinc-100/80">{s.copy}</p>
        </GlassPane>
      ))}
    </div>
  </section>
);

const Coverflow: React.FC = () => {
  const cards = [
    { q: "It just plans my day for me.", by: "Founder, Series A" },
    { q: "Inbox → focus, without me touching a thing.", by: "Ops lead" },
    { q: "The UI feels like cheating.", by: "Engineer" },
    { q: "Made my week sane again.", by: "Student" },
  ];
  const [active, setActive] = useState(1);
  return (
    <section className="mx-auto max-w-7xl px-6 py-16">
      <SectionHeader eyebrow="What people say" title="Tiny product. Huge vibe." />
      <div className="relative flex items-center justify-center gap-6 overflow-hidden">
        {cards.map((c, i) => {
          const offset = i - active;
          return (
            <motion.div
              key={i}
              onMouseEnter={() => setActive(i)}
              className="relative w-72 cursor-pointer select-none rounded-3xl border border-white/10 bg-white/5 p-6 text-center shadow-xl backdrop-blur"
              animate={{ rotateY: offset * -12, z: -Math.abs(offset) * 60, x: offset * 60, opacity: Math.abs(offset) > 2 ? 0 : 1, scale: i === active ? 1 : 0.9 }}
              transition={{ type: "spring", stiffness: 120, damping: 16 }}
              style={{ transformStyle: "preserve-3d" }}
            >
              <p className="text-zinc-100/90">"{c.q}"</p>
              <p className="mt-3 text-xs text-zinc-200/70">{c.by}</p>
            </motion.div>
          );
        })}
      </div>
    </section>
  );
};

const Footer: React.FC = () => (
  <footer className="mx-auto max-w-7xl px-6 pb-10">
    <GlassPane className="flex flex-col items-center justify-between gap-4 p-6 text-sm text-zinc-200/80 md:flex-row">
      <span>© {new Date().getFullYear()} FlowPilot · Built for YC Hackathon</span>
      <div className="flex items-center gap-3">
        <a className="hover:text-white" href="#">Privacy</a>
        <a className="hover:text-white" href="#">Status</a>
        <a className="hover:text-white" href="#">Changelog</a>
      </div>
    </GlassPane>
  </footer>
);

export default function App() {
  const [showDashboard, setShowDashboard] = useState(false);
  const { x, y, ref } = useMouseGlow();
  const glowX = useTransform(x, (v) => v - 250);
  const glowY = useTransform(y, (v) => v - 250);
  const rm = useReducedMotion();

  // If dashboard is shown, render it
  if (showDashboard) {
    return <Dashboard onGoHome={() => setShowDashboard(false)} />;
  }

  // Otherwise show marketing page
  return (
    <div ref={ref} className="min-h-screen w-full bg-[#050810] text-zinc-100 selection:bg-cyan-400/20">
      {/* FX layers */}
      <AuroraVideoBG />
      <AuroraRibbons />
      <BokehOrbs />
      {!rm && <CursorTrail />}
      <NoiseOverlay />
      {!rm && (
        <motion.div style={{ x: glowX, y: glowY }} className="pointer-events-none fixed -z-10 h-[520px] w-[520px] rounded-full bg-[radial-gradient(circle_at_center,rgba(56,189,248,0.18),rgba(56,189,248,0)_70%)] mix-blend-screen" />
      )}

      {/* Nav */}
      <nav className="mx-auto flex max-w-7xl items-center justify-between px-6 py-6">
        <motion.div initial={{ y: -10, opacity: 0 }} animate={{ y: 0, opacity: 1 }} className="flex items-center gap-3">
          <div className="relative grid h-9 w-9 place-items-center rounded-xl bg-white/10 backdrop-blur">
            <Rocket className="h-5 w-5" />
            <span className="absolute -right-1 -top-1 h-3 w-3 animate-ping rounded-full bg-cyan-400/80" />
          </div>
          <span className="text-lg font-semibold tracking-tight">FlowPilot</span>
        </motion.div>
        <div className="hidden gap-8 md:flex">
          {["Features", "How it works", "Showcase", "Pricing"].map((x) => (
            <a key={x} href={`#${x.replace(/\s+/g, "").toLowerCase()}`} className="text-sm text-zinc-300 hover:text-white">
              {x}
            </a>
          ))}
        </div>
        <MagneticButton onClick={() => setShowDashboard(true)}>
          <Sparkles className="h-4 w-4" />
          <span>Try Demo</span>
        </MagneticButton>
      </nav>

      {/* Sections */}
      <ScrollHero onTryDemo={() => setShowDashboard(true)} />
      <PersonaSwitch />

      <section id="features" className="mx-auto mt-10 max-w-7xl px-6">
        <p className="mb-2 text-center text-xs uppercase tracking-widest text-zinc-200/60">Supported by</p>
        <Marquee items={["Gmail", "Google Calendar", "Groq", "YC Hackathon", "FastAPI", "Uvicorn"]} />
      </section>

      <section className="mx-auto max-w-7xl px-6 py-16">
        <div className="grid gap-6 md:grid-cols-3">
          <TiltCard icon={<Mail className="h-5 w-5" />} title="Inbox Intake" body="Parse signals from emails, extract intents, and create action-ready tasks with one click." />
          <TiltCard icon={<Calendar className="h-5 w-5" />} title="Smart Scheduler" body="Find free focus windows and auto-place deep work blocks without stepping on meetings." delay={0.07} />
          <TiltCard icon={<CheckCircle2 className="h-5 w-5" />} title="One-Tap Done" body="Finish tasks and watch the UI celebrate with delightful micro-interactions (confetti included)." delay={0.14} />
        </div>
      </section>

      <HowItWorks />
      <MediaGallery />
      <Coverflow />
      <Footer />
    </div>
  );
}