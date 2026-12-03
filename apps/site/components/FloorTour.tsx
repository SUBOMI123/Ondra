"use client";

import { useEffect, useRef, useState } from "react";

import { WALK_VERSION } from "@/lib/config";

/**
 * The walk through the dealership.
 *
 * Cinematic mode (default): a sticky stage that plays a rendered camera walk down the aisle,
 * scrubbed by scroll (never timed). The walk is a 180-frame image sequence (public/walk for
 * landscape, public/walk-portrait for phones) drawn on a canvas. Each desk's label is pinned to
 * its screen position in every frame, from the anchors.json written by design/3d/floor/render_walk.py.
 *
 * Static mode (reduced motion, or before JS runs): stills from the same walk (public/floor, frames
 * 20, 76, 108 and 164) as a plain sequence of figures with the labels listed under each one.
 * Nothing is hidden. There is one walk: the stills are it, held still.
 *
 * The story (founder, 2026-11-28; people walk 2026-12-02): Ondra answers on the reception screen and its
 * blue line hands each customer to a person: sales to Daniel, service to Maria, VIPs to your office.
 * Rendered in Blender (design/3d/README.md); the people are licensed scans, never shown as the AI.
 */

/** person: a member of staff (white, like the owner), not the AI (blue) */
type Label = { u: number; v: number; role: string; name: string; doing: string; vip?: boolean; person?: boolean };
type Scene = {
  src: string;
  alt: string;
  title?: string;
  line?: string;
  vip?: boolean;
  /** Focus point for the dolly, as fractions of the image */
  focus: [number, number];
  /** Horizontal pan on narrow screens: object-position x from, to */
  pan: [number, number];
  labels: Label[];
};

const IMG_W = 1536;
const IMG_H = 864;

const SCENES: Scene[] = [
  {
    src: "/floor/reception",
    alt: "The reception counter of a dealership showroom at night: Ondra answering a call on the monitor, and a blue line leading from it down the aisle to the desks",
    title: "Ondra answers first",
    line: "Calls on the first ring, texts and WhatsApp in seconds, day or night.",
    focus: [0.5, 0.4],
    pan: [0.3, 0.7],
    labels: [{ u: 0.545, v: 0.219, role: "Ondra", name: "Reception", doing: "On a call about the white RAV4" }],
  },
  {
    src: "/floor/sales",
    alt: "A salesperson at his desk with two monitors, where Ondra's blue line ends in a ring on the floor beside his chair",
    title: "Ready buyers go to sales",
    line: "When a buyer wants to come in, the right salesperson gets them with the whole conversation.",
    focus: [0.5, 0.4],
    pan: [0.3, 0.7],
    labels: [{ u: 0.514, v: 0.214, role: "Sales", name: "Daniel", doing: "Has the RAV4 buyer Ondra booked for Saturday", person: true }],
  },
  {
    src: "/floor/service",
    alt: "A service advisor typing at her desk, where Ondra's blue line ends beside her chair",
    title: "Service goes to service",
    line: "Repairs and appointments land with your advisor, already booked into a bay.",
    focus: [0.5, 0.4],
    pan: [0.3, 0.7],
    labels: [{ u: 0.484, v: 0.194, role: "Service", name: "Maria", doing: "Brake job booked into Bay 1 for 7 am", person: true }],
  },
  {
    src: "/floor/office",
    alt: "The owner's glass office at the end of the floor, the owner reaching for the desk phone as Ondra's blue line arrives",
    title: "Your office",
    line: "Your best clients get you, not the AI. Their calls ring straight to your phone.",
    vip: true,
    focus: [0.46, 0.48],
    pan: [0.4, 0.55],
    labels: [{ u: 0.461, v: 0.483, role: "You", name: "Your office", doing: "Robert Hale is calling. It rings your phone.", vip: true }],
  },
];

const srcSet = (s: string) => `${s}-960.jpg 960w, ${s}.jpg 1536w`;
const clamp = (x: number, a = 0, b = 1) => Math.max(a, Math.min(b, x));
const smooth = (x: number) => x * x * (3 - 2 * x);

function LabelCard({ l, className = "", style }: { l: Label; className?: string; style?: React.CSSProperties }) {
  return (
    <div className={`floor-label ${l.vip ? "you" : l.person ? "person" : ""} ${className}`} style={style}>
      <span className="role">
        <i />
        {l.role}
      </span>
      <b>{l.name}</b>
      <span className="doing">{l.doing}</span>
    </div>
  );
}

export default function FloorTour() {
  const [mode, setMode] = useState<"static" | "cinematic">("static");

  useEffect(() => {
    const mq = window.matchMedia("(prefers-reduced-motion: reduce)");
    const set = () => setMode(mq.matches ? "static" : "cinematic");
    set();
    mq.addEventListener("change", set);
    return () => mq.removeEventListener("change", set);
  }, []);

  return mode === "cinematic" ? <Cinematic /> : <StaticTour />;
}

/* ------------------------------------------------------------------ static */

function StaticTour() {
  return (
    <section id="walkthrough" aria-label="Walk the dealership floor" className="on-dark bg-night py-20 text-white sm:py-28">
      <div className="mx-auto w-full max-w-(--container-page) px-4 sm:px-7">
        <h2 className="font-display text-h2 max-w-[14ch]">Walk in. Ondra answers, your people take it from there.</h2>
        <div className="mt-12 space-y-16">
          {SCENES.map((s) => (
            <figure key={s.src}>
              <img
                src={`${s.src}.jpg`}
                srcSet={srcSet(s.src)}
                sizes="(min-width: 1216px) 1216px, 100vw"
                width={IMG_W}
                height={IMG_H}
                loading="lazy"
                alt={s.alt}
                className="aspect-video w-full rounded-panel object-cover"
              />
              <figcaption className="mt-5 grid gap-5 md:grid-cols-[1fr_1.4fr]">
                <div>
                  <p className={`font-display text-h3 ${s.vip ? "text-frost" : ""}`}>{s.title}</p>
                  <p className="mt-2 text-white/70">{s.line}</p>
                </div>
                <ul className="grid gap-3 sm:grid-cols-2">
                  {s.labels.map((l) => (
                    <li key={l.name}>
                      <LabelCard l={l} className="no-stem !max-w-none" />
                    </li>
                  ))}
                </ul>
              </figcaption>
            </figure>
          ))}
        </div>
        <p className="font-display text-h2 mt-20 max-w-[16ch]">Ondra answers. Your people close.</p>
      </div>
    </section>
  );
}

/* ------------------------------------------------------------------ cinematic */

type Anchors = { width: number; height: number; frames: { frame: number; anchors: Record<string, [number, number, boolean]> }[] };
type WalkLabel = { key: string; win: [number, number]; label: Label };
type WalkCaption = { title: string; line: string; win: [number, number]; vip?: boolean };

const N_FRAMES = 180;
// Frame windows come from the camera path and anchors.json: a label shows while its desk is on screen and close, and
// only during its own caption so the two never disagree. Ondra's screen is in view at frames 9-36, Daniel's desk to
// 80, Maria's at 94-113 and the office from 115.
const WALK_LABELS: WalkLabel[] = [
  { key: "Ondra", win: [14, 36], label: SCENES[0].labels[0] },
  { key: "Sales", win: [52, 82], label: SCENES[1].labels[0] },
  { key: "Service", win: [92, 114], label: SCENES[2].labels[0] },
  { key: "Your office", win: [124, 172], label: SCENES[3].labels[0] },
];
const WALK_CAPTIONS: WalkCaption[] = [
  { title: SCENES[0].title!, line: SCENES[0].line!, win: [14, 46] },
  { title: SCENES[1].title!, line: SCENES[1].line!, win: [50, 84] },
  { title: SCENES[2].title!, line: SCENES[2].line!, win: [88, 120] },
  { title: SCENES[3].title!, line: SCENES[3].line!, win: [124, 172], vip: true },
];
const OUTRO_FROM = 170;

const frameUrl = (set: string, f: number) => `/${set}/frame_${String(f).padStart(4, "0")}.jpg?v=${WALK_VERSION}`;
/** 0 outside the window, 1 inside, easing over `ramp` frames at each end */
const windowed = (f: number, [a, b]: [number, number], ramp = 6) => smooth(clamp((f - a) / ramp)) * (1 - smooth(clamp((f - (b - ramp)) / ramp)));

function Cinematic() {
  const sectionRef = useRef<HTMLElement>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const capRefs = useRef<(HTMLDivElement | null)[]>([]);
  const labelRefs = useRef<(HTMLDivElement | null)[]>([]);
  const introRef = useRef<HTMLDivElement>(null);
  const outroRef = useRef<HTMLDivElement>(null);
  const progressRef = useRef<HTMLDivElement>(null);
  const [portrait, setPortrait] = useState(false);

  // Phones get the 9:16 render and every second frame, to keep the download and memory small.
  useEffect(() => {
    const check = () => setPortrait(window.innerWidth / window.innerHeight < 1.2);
    check();
    window.addEventListener("resize", check);
    return () => window.removeEventListener("resize", check);
  }, []);

  useEffect(() => {
    const section = sectionRef.current!;
    const canvas = canvasRef.current!;
    const ctx = canvas.getContext("2d")!;
    const set = portrait ? "walk-portrait" : "walk";
    const stride = portrait ? 2 : 1;
    const imgs: (HTMLImageElement | undefined)[] = new Array(N_FRAMES + 1);
    let anchors: Anchors | null = null;
    let raf = 0;
    let started = false;
    let alive = true;

    // Frame 1 first, then a coarse pass so scrubbing works early, then the rest, a few requests at a time.
    const order: number[] = [1];
    for (let f = 1; f <= N_FRAMES; f += 10) if (f !== 1) order.push(f);
    for (let f = 1; f <= N_FRAMES; f += stride) if (!order.includes(f)) order.push(f);
    const load = () => {
      if (started) return;
      started = true;
      fetch(`/${set}/anchors.json?v=${WALK_VERSION}`)
        .then((r) => r.json())
        .then((a: Anchors) => {
          anchors = a;
          schedule();
        })
        .catch(() => {});
      let next = 0;
      const pump = () => {
        if (!alive || next >= order.length) return;
        const f = order[next++];
        const im = new Image();
        im.decoding = "async";
        im.onload = () => {
          imgs[f] = im;
          schedule();
          pump();
        };
        im.onerror = pump;
        im.src = frameUrl(set, f);
      };
      for (let k = 0; k < 6; k++) pump();
    };
    const io = new IntersectionObserver((e) => e[0].isIntersecting && load(), { rootMargin: "1200px 0px" });
    io.observe(section);

    const nearest = (f: number) => {
      for (let d = 0; d < N_FRAMES; d++) {
        if (imgs[f - d]) return imgs[f - d]!;
        if (imgs[f + d]) return imgs[f + d]!;
      }
      return undefined;
    };

    const render = () => {
      raf = 0;
      const W = window.innerWidth;
      const H = window.innerHeight;
      const r = section.getBoundingClientRect();
      if (r.bottom < 0 || r.top > H) return;
      const p = clamp(-r.top / (section.offsetHeight - H));
      const f = 1 + p * (N_FRAMES - 1);
      if (progressRef.current) progressRef.current.style.transform = `scaleX(${p})`;

      // Draw the frame with object-fit: cover geometry.
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      if (canvas.width !== Math.round(W * dpr) || canvas.height !== Math.round(H * dpr)) {
        canvas.width = Math.round(W * dpr);
        canvas.height = Math.round(H * dpr);
      }
      const im = nearest(Math.round(f));
      const iw = anchors?.width ?? im?.naturalWidth ?? 1600;
      const ih = anchors?.height ?? im?.naturalHeight ?? 900;
      const sc = Math.max(W / iw, H / ih);
      const dw = iw * sc;
      const dh = ih * sc;
      const ox = (W - dw) / 2;
      const oy = (H - dh) / 2;
      if (im) {
        ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
        ctx.drawImage(im, ox, oy, dw, dh);
      }

      const outro = smooth(clamp((f - OUTRO_FROM) / 7));
      WALK_CAPTIONS.forEach((c, i) => {
        const el = capRefs.current[i];
        if (!el) return;
        const v = windowed(f, c.win, 6) * (1 - outro);
        el.style.opacity = String(v);
        el.style.transform = `translateY(${(1 - v) * 10}px)`;
      });

      const fa = anchors?.frames[Math.min(N_FRAMES, Math.max(1, Math.round(f))) - 1]?.anchors;
      WALK_LABELS.forEach((l, j) => {
        const lab = labelRefs.current[j];
        if (!lab) return;
        const a = fa?.[l.key];
        let vis = a && a[2] ? windowed(f, l.win, 6) * (1 - outro) : 0;
        if (a) {
          const x = ox + a[0] * dw;
          const y = oy + a[1] * dh;
          // Fade at the screen edges so a label leaves with its desk.
          vis *= smooth(clamp((x - W * 0.04) / (W * 0.14))) * smooth(clamp((W * 0.96 - x) / (W * 0.14)));
          const lw = lab.offsetWidth;
          const lx = clamp(x - lw / 2, 12, W - lw - 12);
          const ly = Math.max(72, y - lab.offsetHeight - 26);
          lab.style.transform = `translate(${lx}px, ${ly}px)`;
        }
        lab.style.opacity = String(vis);
      });

      if (introRef.current) introRef.current.style.opacity = String(1 - smooth(clamp((f - 3) / 10)));
      if (outroRef.current) {
        outroRef.current.style.opacity = String(outro);
        outroRef.current.style.pointerEvents = outro > 0.5 ? "auto" : "none";
      }
    };

    const schedule = () => {
      if (!raf) raf = requestAnimationFrame(render);
    };
    window.addEventListener("scroll", schedule, { passive: true });
    window.addEventListener("resize", schedule);
    render();
    return () => {
      alive = false;
      io.disconnect();
      window.removeEventListener("scroll", schedule);
      window.removeEventListener("resize", schedule);
      if (raf) cancelAnimationFrame(raf);
    };
  }, [portrait]);

  return (
    <section
      ref={sectionRef}
      id="walkthrough"
      aria-label="Walk the dealership floor"
      className="on-dark relative bg-night text-white"
      style={{ height: "560svh" }}
    >
      <div className="sticky top-0 h-svh overflow-hidden">
        <canvas
          ref={canvasRef}
          role="img"
          aria-label="A walk through a dealership showroom at night: Ondra answers on the reception screen, and a blue line carries each customer to a person: a salesperson, a service advisor, and the owner in the glass office at the end"
          className="absolute inset-0 size-full"
        />
        {/* Scrim for legibility of captions, strongest at the bottom */}
        <div aria-hidden="true" className="pointer-events-none absolute inset-0 bg-linear-to-t from-night/85 via-night/10 to-night/30" />

        {WALK_CAPTIONS.map((c, i) => (
          <div
            key={c.title}
            ref={(el) => {
              capRefs.current[i] = el;
            }}
            className="absolute inset-x-0 bottom-0 mx-auto w-full max-w-(--container-page) px-4 pb-12 opacity-0 sm:px-7 sm:pb-16"
          >
            <p className={`font-display text-h2 max-w-[16ch] ${c.vip ? "text-frost" : ""}`}>{c.title}</p>
            <p className="text-lead mt-3 max-w-[40ch] text-white/80">{c.line}</p>
          </div>
        ))}

        <div aria-hidden="true" className="pointer-events-none absolute inset-0">
          {WALK_LABELS.map((l, j) => (
            <div
              key={l.key}
              ref={(el) => {
                labelRefs.current[j] = el;
              }}
              className="absolute left-0 top-0 opacity-0"
            >
              <LabelCard l={l.label} />
            </div>
          ))}
        </div>

        <div ref={introRef} className="pointer-events-none absolute inset-x-0 bottom-0 mx-auto w-full max-w-(--container-page) px-4 pb-14 sm:px-7 sm:pb-20">
          <h2 className="font-display max-w-[13ch] text-[clamp(2.25rem,1.4rem+3.6vw,4.5rem)] font-normal leading-[1.02] tracking-[-0.04em]">Walk in. The phone's already answered.</h2>
          <p className="text-small mt-4 text-white/60">Keep scrolling to walk the floor</p>
        </div>

        <div ref={outroRef} className="absolute inset-0 flex items-center justify-center bg-night/80 px-4 text-center opacity-0">
          <div>
            <p className="font-display mx-auto max-w-[15ch] text-[clamp(2.25rem,1.4rem+3.8vw,4.75rem)] font-normal leading-[1.02] tracking-[-0.04em]">
              Ondra answers. Your people close.
            </p>
            <p className="text-lead mx-auto mt-5 max-w-[42ch] text-white/75">
              Every call, text and WhatsApp answered in seconds, then handed to the right person on your team.
            </p>
          </div>
        </div>

        {/* Thin progress line: where you are on the floor */}
        <div aria-hidden="true" className="absolute inset-x-0 top-0 h-[2px] bg-white/10">
          <div ref={progressRef} className="h-full origin-left scale-x-0 bg-brand" />
        </div>
      </div>
    </section>
  );
}
