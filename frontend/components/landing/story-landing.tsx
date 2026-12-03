'use client';

import { useCallback, useEffect, useRef, useState } from 'react';
import Link from 'next/link';
import { ArrowDown, ArrowUpRight, Check } from 'lucide-react';

interface DragCardSpec {
  id: string;
  tag: string;
  title: string;
  initX: number;
  initY: number;
  initRot: number;
  danger?: boolean;
  tagTone: 'honey' | 'muted' | 'danger';
}

const SCATTERED_CARDS: DragCardSpec[] = [
  {
    id: 'c1',
    tag: 'CALL QUEUE',
    title: '18 min hold — Please stay on the line...',
    initX: 6,
    initY: 8,
    initRot: -4,
    tagTone: 'honey',
  },
  {
    id: 'c2',
    tag: 'IVR TREE',
    title: 'Press 4 for English · Press 2 for Hindi',
    initX: 46,
    initY: 10,
    initRot: 3.5,
    tagTone: 'muted',
  },
  {
    id: 'c3',
    tag: 'CONFLICT',
    title: '4:00 PM slot double-booked by two callers',
    initX: 14,
    initY: 44,
    initRot: 2,
    danger: true,
    tagTone: 'danger',
  },
  {
    id: 'c4',
    tag: 'MID-TURN EDIT',
    title: 'Wait—make it Thursday, not Wednesday',
    initX: 48,
    initY: 48,
    initRot: -3,
    tagTone: 'honey',
  },
  {
    id: 'c5',
    tag: 'UNVERIFIED',
    title: 'Unverified caller — Policy unclear',
    initX: 26,
    initY: 72,
    initRot: -1.5,
    tagTone: 'muted',
  },
];

const PAIN_POINTS = [
  {
    num: '01',
    title: 'Endless IVR menus',
    desc: "Callers shouldn't press five digits just to ask if Thursday afternoon is open.",
  },
  {
    num: '02',
    title: 'Double-booked slots under peak load',
    desc: "Two simultaneous callers asking for 4:00 PM shouldn't turn into an awkward apology at the front desk.",
  },
  {
    num: '03',
    title: 'Agents that break mid-sentence',
    desc: 'Real callers switch from English to Hindi and revise times on the fly. Rigid bots lose the thread immediately.',
  },
  {
    num: '04',
    title: 'Confidently hallucinated clinic policies',
    desc: 'An assistant that invents services or pricing is worse than voicemail. Grounded evidence is non-negotiable.',
  },
];

const CAPABILITIES = [
  {
    num: '01',
    title: 'Bilingual Voice Pipeline',
    desc: 'Deepgram Nova-3 multilingual STT, Groq / Gemini Flash reasoning, and Deepgram Aura TTS handle natural English/Hindi switching and mid-turn corrections.',
    badges: ['LiveKit AgentSession', 'HI-EN'],
    sage: false,
  },
  {
    num: '02',
    title: 'Atomic Scheduling',
    desc: 'Every booking, reschedule, and cancellation runs inside SQLite BEGIN IMMEDIATE transactions with slot uniqueness and idempotency keys.',
    badges: ['BEGIN IMMEDIATE', 'idempotency_key'],
    sage: false,
  },
  {
    num: '03',
    title: 'Verified Access',
    desc: 'Strict RequestContext.is_verified enforcement gates every read or modification of caller appointments before touching SQLite.',
    badges: ['RequestContext.is_verified'],
    sage: true,
  },
  {
    num: '04',
    title: 'Grounded RAG',
    desc: 'KnowledgeService.search() returns strict source citations—and falls back to "I don\'t have that information" instead of guessing.',
    badges: ['KnowledgeService.search'],
    sage: false,
  },
  {
    num: '05',
    title: 'Read-Only MCP Tools',
    desc: 'Standalone MCP server exposing deterministic read-only lookups for clinic hours, service catalogs, and provider schedules.',
    badges: ['get_business_hours', 'get_service_information', 'get_provider_information'],
    sage: false,
  },
  {
    num: '06',
    title: 'Human Handoff & Ops',
    desc: 'Structured SQLite escalation persistence when a caller requests a human coordinator, paired with per-session cost logging.',
    badges: ['HandoffService', 'CostLogger'],
    sage: false,
  },
];

export function StoryLanding() {
  const [scrolled, setScrolled] = useState(false);
  const [parallax, setParallax] = useState({ x: 0, y: 0 });

  // Draggable card playground state
  const arenaRef = useRef<HTMLDivElement>(null);
  const cardRefs = useRef<Record<string, HTMLDivElement | null>>({});
  const [positions, setPositions] = useState<Record<string, { left: number; top: number }>>({});
  const [zIndices, setZIndices] = useState<Record<string, number>>({});
  const topZRef = useRef(10);
  const [draggingId, setDraggingId] = useState<string | null>(null);
  const dragStateRef = useRef<{
    id: string;
    startX: number;
    startY: number;
    origLeft: number;
    origTop: number;
  } | null>(null);
  const [isTidy, setIsTidy] = useState(false);

  // Preview tabs state
  const [previewTab, setPreviewTab] = useState(0);
  const [waveHeights, setWaveHeights] = useState<number[]>(() => Array(28).fill(24));
  const [raceSimulated, setRaceSimulated] = useState(false);
  const [ragMode, setRagMode] = useState<'mcp' | 'fallback'>('mcp');

  const positionCardsScattered = useCallback(() => {
    const arena = arenaRef.current;
    if (!arena) return;
    const rect = arena.getBoundingClientRect();
    const arenaW = rect.width || 600;
    const arenaH = rect.height || 400;

    const next: Record<string, { left: number; top: number }> = {};
    for (const card of SCATTERED_CARDS) {
      const el = cardRefs.current[card.id];
      const w = el?.offsetWidth || 240;
      const h = el?.offsetHeight || 100;
      const maxLeft = Math.max(8, arenaW - w - 12);
      const maxTop = Math.max(8, arenaH - h - 12);
      next[card.id] = {
        left: Math.min(maxLeft, Math.max(8, (card.initX / 100) * arenaW)),
        top: Math.min(maxTop, Math.max(8, (card.initY / 100) * arenaH)),
      };
    }
    setPositions(next);
  }, []);

  useEffect(() => {
    positionCardsScattered();
    const onResize = () => {
      if (!isTidy) positionCardsScattered();
    };
    window.addEventListener('resize', onResize);
    return () => window.removeEventListener('resize', onResize);
  }, [isTidy, positionCardsScattered]);

  useEffect(() => {
    const onScroll = () => {
      setScrolled(window.scrollY > 60);
      if (window.scrollY < window.innerHeight) {
        setParallax((prev) => ({ ...prev, y: window.scrollY * 0.12 }));
      }
    };
    const onMouseMove = (e: MouseEvent) => {
      if (window.scrollY > window.innerHeight) return;
      const mx = (e.clientX / window.innerWidth - 0.5) * 14;
      const my = (e.clientY / window.innerHeight - 0.5) * 10 + window.scrollY * 0.12;
      setParallax({ x: mx, y: my });
    };
    window.addEventListener('scroll', onScroll, { passive: true });
    window.addEventListener('mousemove', onMouseMove, { passive: true });
    return () => {
      window.removeEventListener('scroll', onScroll);
      window.removeEventListener('mousemove', onMouseMove);
    };
  }, []);

  useEffect(() => {
    const id = window.setInterval(() => {
      setWaveHeights(
        Array.from({ length: 28 }, (_, idx) => {
          return 18 + Math.abs(Math.sin(Date.now() * 0.005 + idx * 0.42)) * 74;
        })
      );
    }, 100);
    return () => window.clearInterval(id);
  }, []);

  useEffect(() => {
    const handleMove = (clientX: number, clientY: number) => {
      const ds = dragStateRef.current;
      const arena = arenaRef.current;
      if (!ds || !arena) return;
      const arenaRect = arena.getBoundingClientRect();
      const el = cardRefs.current[ds.id];
      const w = el?.offsetWidth || 240;
      const h = el?.offsetHeight || 100;
      const maxLeft = arenaRect.width - w - 6;
      const maxTop = arenaRect.height - h - 6;
      const nextLeft = Math.min(maxLeft, Math.max(6, ds.origLeft + (clientX - ds.startX)));
      const nextTop = Math.min(maxTop, Math.max(6, ds.origTop + (clientY - ds.startY)));
      setPositions((prev) => ({
        ...prev,
        [ds.id]: { left: nextLeft, top: nextTop },
      }));
    };

    const onMouseMove = (e: MouseEvent) => handleMove(e.clientX, e.clientY);
    const onTouchMove = (e: TouchEvent) => {
      if (dragStateRef.current && e.touches[0]) {
        handleMove(e.touches[0].clientX, e.touches[0].clientY);
      }
    };
    const onEnd = () => {
      if (!dragStateRef.current) return;
      dragStateRef.current = null;
      setDraggingId(null);
    };

    window.addEventListener('mousemove', onMouseMove);
    window.addEventListener('mouseup', onEnd);
    window.addEventListener('touchmove', onTouchMove, { passive: true });
    window.addEventListener('touchend', onEnd);
    return () => {
      window.removeEventListener('mousemove', onMouseMove);
      window.removeEventListener('mouseup', onEnd);
      window.removeEventListener('touchmove', onTouchMove);
      window.removeEventListener('touchend', onEnd);
    };
  }, []);

  const beginDrag = (id: string, clientX: number, clientY: number) => {
    if (isTidy) return;
    topZRef.current += 1;
    setZIndices((prev) => ({ ...prev, [id]: topZRef.current }));
    setDraggingId(id);
    const pos = positions[id] || { left: 20, top: 20 };
    dragStateRef.current = {
      id,
      startX: clientX,
      startY: clientY,
      origLeft: pos.left,
      origTop: pos.top,
    };
  };

  return (
    <div className="font-editorial bg-cream-100 text-espresso-800 min-h-screen">
      {/* STICKY MINIMAL NAVBAR */}
      <header
        className={`fixed top-0 right-0 left-0 z-40 transition-all duration-300 ${
          scrolled
            ? 'hairline-light bg-cream-100/90 text-espresso-800 border-b backdrop-blur-md'
            : 'text-cream-100 bg-transparent'
        }`}
      >
        <div className="mx-auto flex h-16 max-w-7xl items-center justify-between gap-4 px-5 sm:px-8">
          <a
            href="#top"
            className="font-display text-2xl leading-none tracking-tight transition-opacity hover:opacity-85"
          >
            socho.bolo.paao
          </a>

          <nav
            aria-label="Landing Sections"
            className="hidden items-center gap-8 text-sm font-medium md:flex"
          >
            <a href="#section-story" className="transition-opacity hover:opacity-75">
              The story
            </a>
            <a href="#section-capabilities" className="transition-opacity hover:opacity-75">
              Capabilities
            </a>
            <a href="#section-preview" className="transition-opacity hover:opacity-75">
              Preview
            </a>
          </nav>

          <Link
            href="/app"
            className={`inline-flex items-center gap-1.5 rounded-full px-4 py-2 text-xs font-medium transition-all sm:text-sm ${
              scrolled
                ? 'bg-espresso-800 text-cream-100 hover:bg-espresso-950'
                : 'border-cream-100/35 bg-cream-100/15 text-cream-100 hover:bg-cream-100 hover:text-espresso-950 border backdrop-blur-md'
            }`}
          >
            <span>Get started</span>
            <ArrowUpRight className="h-3.5 w-3.5" />
          </Link>
        </div>
      </header>

      {/* 1. FULL-BLEED SUNLIT HERO */}
      <section
        id="top"
        className="hero-sunlit relative flex min-h-screen items-center overflow-hidden pt-16"
      >
        <svg
          style={{ transform: `translate3d(${parallax.x}px, ${parallax.y}px, 0) scale(1.03)` }}
          className="pointer-events-none absolute inset-0 h-full w-full object-cover transition-transform duration-300 ease-out select-none"
          viewBox="0 0 1440 900"
          preserveAspectRatio="xMidYMid slice"
          fill="none"
          xmlns="http://www.w3.org/2000/svg"
        >
          <defs>
            <linearGradient id="sunShaft1" x1="0%" y1="0%" x2="100%" y2="100%">
              <stop offset="0%" stopColor="#FFF5DF" stopOpacity="0.32" />
              <stop offset="100%" stopColor="#F0C987" stopOpacity="0" />
            </linearGradient>
            <linearGradient id="sunShaft2" x1="20%" y1="0%" x2="80%" y2="100%">
              <stop offset="0%" stopColor="#F7F3EB" stopOpacity="0.22" />
              <stop offset="100%" stopColor="#D8A96A" stopOpacity="0" />
            </linearGradient>
            <linearGradient id="deskSurface" x1="0%" y1="0%" x2="100%" y2="0%">
              <stop offset="0%" stopColor="#5B3B1E" stopOpacity="0.55" />
              <stop offset="100%" stopColor="#2B211A" stopOpacity="0.72" />
            </linearGradient>
          </defs>
          <polygon points="820,0 1240,0 740,900 320,900" fill="url(#sunShaft1)" />
          <polygon points="1180,0 1440,0 1120,900 840,900" fill="url(#sunShaft2)" />
          <line
            x1="940"
            y1="0"
            x2="940"
            y2="900"
            stroke="#F7F3EB"
            strokeOpacity="0.09"
            strokeWidth="1.5"
          />
          <line
            x1="0"
            y1="260"
            x2="1440"
            y2="260"
            stroke="#F7F3EB"
            strokeOpacity="0.08"
            strokeWidth="1"
          />
          <path
            d="M-40 610 C 180 540, 340 690, 580 610 C 820 530, 1020 670, 1480 560"
            stroke="#F0C987"
            strokeOpacity="0.35"
            strokeWidth="1.5"
          />
          <path
            d="M-40 645 C 220 590, 410 725, 650 640 C 890 555, 1110 685, 1480 600"
            stroke="#F7F3EB"
            strokeOpacity="0.22"
            strokeWidth="1.2"
          />
          <path
            d="M-40 680 C 260 640, 460 755, 720 675 C 960 600, 1160 710, 1480 645"
            stroke="#F0C987"
            strokeOpacity="0.18"
            strokeWidth="1"
          />
          <g opacity="0.88">
            <path d="M760 760 L1440 680 L1440 900 L720 900 Z" fill="url(#deskSurface)" />
            <line
              x1="760"
              y1="760"
              x2="1440"
              y2="680"
              stroke="#F0C987"
              strokeOpacity="0.35"
              strokeWidth="1.5"
            />
            <path
              d="M1190 710 C 1190 610, 1125 565, 1065 585"
              stroke="#F7F3EB"
              strokeOpacity="0.45"
              strokeWidth="2.5"
              strokeLinecap="round"
            />
            <path d="M1040 590 L1088 575 L1076 608 Z" fill="#F0C987" fillOpacity="0.45" />
            <circle cx="1055" cy="615" r="95" fill="#F0C987" fillOpacity="0.14" />
            <rect
              x="920"
              y="650"
              width="22"
              height="44"
              rx="11"
              stroke="#F7F3EB"
              strokeOpacity="0.5"
              strokeWidth="1.8"
              fill="#2B211A"
              fillOpacity="0.35"
            />
            <path
              d="M910 675 C 910 698, 952 698, 952 675"
              stroke="#F7F3EB"
              strokeOpacity="0.5"
              strokeWidth="1.8"
              fill="none"
            />
            <line
              x1="931"
              y1="696"
              x2="931"
              y2="736"
              stroke="#F7F3EB"
              strokeOpacity="0.5"
              strokeWidth="1.8"
            />
            <ellipse cx="931" cy="738" rx="22" ry="6" fill="#F7F3EB" fillOpacity="0.28" />
          </g>
        </svg>

        <div className="from-espresso-950/55 via-espresso-950/25 pointer-events-none absolute inset-0 bg-gradient-to-r to-transparent" />

        <div className="relative z-10 mx-auto w-full max-w-7xl px-5 py-20 sm:px-8">
          <div className="max-w-2xl">
            <div className="text-cream-100/85 mb-6 font-mono text-[11px] tracking-[0.22em] uppercase sm:text-xs">
              THINK IT · SPEAK IT · BOOKED
            </div>

            <h1 className="font-display text-cream-100 text-5xl leading-[1.02] tracking-tight sm:text-7xl lg:text-[84px]">
              Every appointment.
              <br />
              <span className="text-honey-300 italic">One calm voice.</span>
            </h1>

            <p className="text-cream-100/90 mt-6 max-w-xl text-base leading-relaxed font-normal sm:text-lg">
              Bilingual English &amp; Hindi AI voice scheduling backed by verified caller identity,
              double-booking-proof SQLite transactions, and strictly grounded answers.
            </p>

            <div className="mt-9 flex flex-wrap items-center gap-3.5">
              <Link
                href="/app"
                className="bg-cream-100 text-espresso-950 shadow-espresso-950/20 inline-flex items-center gap-2 rounded-full px-6 py-3.5 text-sm font-semibold shadow-lg transition-all hover:bg-white"
              >
                <span>Get started</span>
                <ArrowUpRight className="h-4 w-4" />
              </Link>
              <a
                href="#section-story"
                className="border-cream-100/40 bg-cream-100/10 text-cream-100 hover:bg-cream-100/20 inline-flex items-center gap-2 rounded-full border px-6 py-3.5 text-sm font-medium backdrop-blur-sm transition-all"
              >
                <span>Read the story</span>
                <ArrowDown className="h-4 w-4" />
              </a>
            </div>
          </div>
        </div>

        <div className="pointer-events-none absolute top-1/2 right-7 z-10 hidden -translate-y-1/2 items-center gap-3 select-none lg:flex">
          <span className="vertical-stamp text-cream-100/70 font-mono text-[10px] tracking-[0.26em] uppercase">
            A CALMER WAY TO BOOK · EST. 2026
          </span>
        </div>
      </section>

      {/* 2. SECTION 01 — "01 / THE FAMILIAR FEELING" */}
      <section id="section-story" className="hairline-light bg-cream-100 border-b py-20 sm:py-28">
        <div className="mx-auto max-w-7xl px-5 sm:px-8">
          <div className="text-espresso-600 font-mono text-xs tracking-[0.18em] uppercase">
            01 / THE FAMILIAR FEELING
          </div>
          <h2 className="font-display text-espresso-800 mt-3 text-4xl leading-[1.06] sm:text-6xl">
            Too many holds. <span className="text-honey-600 italic">Too many callbacks.</span>
          </h2>

          <div className="mt-12 grid grid-cols-1 items-start gap-10 lg:grid-cols-12 lg:gap-12">
            <div className="hairline-light divide-espresso-800/15 divide-y border-t border-b lg:col-span-5">
              {PAIN_POINTS.map((item) => (
                <div key={item.num} className="flex gap-4 py-5">
                  <span className="text-honey-600 pt-1 font-mono text-xs">{item.num}</span>
                  <div>
                    <h3 className="font-display text-espresso-800 text-2xl leading-snug">
                      {item.title}
                    </h3>
                    <p className="text-espresso-600 mt-1.5 text-sm leading-relaxed">{item.desc}</p>
                  </div>
                </div>
              ))}
            </div>

            {/* Interactive Draggable Card Playground */}
            <div className="lg:col-span-7">
              <div className="hairline-light bg-cream-200 rounded-2xl border p-4 sm:p-5">
                <div className="hairline-light mb-4 flex flex-wrap items-center justify-between gap-3 border-b pb-3.5">
                  <div className="text-espresso-600 font-mono text-[11px] tracking-wider uppercase">
                    Interactive Desk · Drag the scattered notes
                  </div>
                  <div className="flex items-center gap-2">
                    {isTidy ? (
                      <button
                        type="button"
                        onClick={() => setIsTidy(false)}
                        className="hairline-light bg-cream-100 text-espresso-800 rounded-full border px-3.5 py-1.5 text-xs font-medium transition-colors hover:bg-white"
                      >
                        Scatter again
                      </button>
                    ) : (
                      <button
                        type="button"
                        onClick={() => setIsTidy(true)}
                        className="bg-espresso-800 text-cream-100 hover:bg-espresso-950 inline-flex items-center gap-1.5 rounded-full px-4 py-1.5 text-xs font-medium transition-colors"
                      >
                        <span>Let&apos;s take the call</span>
                        <ArrowUpRight className="h-3.5 w-3.5" />
                      </button>
                    )}
                  </div>
                </div>

                <div
                  ref={arenaRef}
                  className="hairline-light bg-paper-dots bg-cream-100 relative h-[380px] overflow-hidden rounded-xl border sm:h-[420px]"
                >
                  {SCATTERED_CARDS.map((card) => {
                    const pos = positions[card.id] || { left: 16, top: 16 };
                    const isDrag = draggingId === card.id;
                    const tagClass =
                      card.tagTone === 'danger'
                        ? 'text-red-700'
                        : card.tagTone === 'honey'
                          ? 'text-honey-600'
                          : 'text-espresso-600';

                    return (
                      <div
                        key={card.id}
                        ref={(el) => {
                          cardRefs.current[card.id] = el;
                        }}
                        onMouseDown={(e) => {
                          e.preventDefault();
                          beginDrag(card.id, e.clientX, e.clientY);
                        }}
                        onTouchStart={(e) => {
                          const t = e.touches[0];
                          if (t) beginDrag(card.id, t.clientX, t.clientY);
                        }}
                        style={{
                          left: isTidy ? '50%' : `${pos.left}px`,
                          top: isTidy ? '50%' : `${pos.top}px`,
                          zIndex: zIndices[card.id] || 5,
                          transform: isTidy
                            ? 'translate(-50%, -50%) rotate(0deg) scale(0.72)'
                            : `rotate(${card.initRot}deg) scale(1)`,
                          opacity: isTidy ? 0 : 1,
                          pointerEvents: isTidy ? 'none' : 'auto',
                        }}
                        className={`bg-cream-50 absolute w-56 rounded-xl border p-4 shadow-md select-none sm:w-64 ${
                          card.danger ? 'border-red-800/20' : 'border-espresso-800/15'
                        } ${
                          isDrag
                            ? 'cursor-grabbing shadow-2xl transition-shadow duration-150'
                            : 'cursor-grab transition-all duration-500 ease-out'
                        }`}
                      >
                        <div
                          className={`font-mono text-[10px] tracking-wider uppercase ${tagClass}`}
                        >
                          {card.tag}
                        </div>
                        <div className="font-display text-espresso-800 mt-1 text-lg leading-snug">
                          {card.title}
                        </div>
                      </div>
                    );
                  })}

                  {/* Tidy Verified Booking Card */}
                  <div
                    className={`absolute inset-0 flex items-center justify-center p-5 transition-all duration-500 ${
                      isTidy
                        ? 'pointer-events-auto scale-100 opacity-100'
                        : 'pointer-events-none scale-95 opacity-0'
                    }`}
                  >
                    <div className="border-sage-700/30 bg-cream-50 w-full max-w-md rounded-2xl border p-6 shadow-xl">
                      <div className="hairline-light flex items-center justify-between border-b pb-3.5">
                        <span className="text-sage-700 font-mono text-xs font-semibold">
                          BOOKING #SBP-4092
                        </span>
                        <span className="bg-sage-700/10 text-sage-700 inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 font-mono text-[11px]">
                          <Check className="h-3 w-3" />
                          Verified Caller
                        </span>
                      </div>
                      <h4 className="font-display text-espresso-800 mt-4 text-3xl">
                        Thursday, 4:00 PM IST
                      </h4>
                      <p className="text-espresso-600 mt-1 text-sm">
                        Confirmed cleanly in one bilingual voice turn. No hold music, no
                        double-booking.
                      </p>
                      <div className="hairline-light text-espresso-600 mt-4 flex flex-wrap gap-2 border-t pt-3.5 font-mono text-[11px]">
                        <span className="bg-cream-200 rounded-full px-2.5 py-1">
                          SQLite BEGIN IMMEDIATE Locked
                        </span>
                        <span className="bg-cream-200 rounded-full px-2.5 py-1">
                          idempotency_key: ok
                        </span>
                      </div>
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* 3. SECTION 02 — "02 / EVERYTHING IN ITS PLACE" */}
      <section
        id="section-capabilities"
        className="hairline-light bg-cream-200/60 border-b py-20 sm:py-28"
      >
        <div className="mx-auto max-w-7xl px-5 sm:px-8">
          <div className="text-espresso-600 font-mono text-xs tracking-[0.18em] uppercase">
            02 / EVERYTHING IN ITS PLACE
          </div>
          <h2 className="font-display text-espresso-800 mt-3 text-4xl leading-[1.06] sm:text-6xl">
            Built to hold up <span className="text-honey-600 italic">under real calls.</span>
          </h2>

          <div className="hairline-light mt-12 grid grid-cols-1 border-t border-l md:grid-cols-2 lg:grid-cols-3">
            {CAPABILITIES.map((cap) => (
              <div
                key={cap.num}
                className="hairline-light bg-cream-100/70 flex flex-col justify-between border-r border-b p-7 sm:p-8"
              >
                <div>
                  <div className="text-honey-600 font-mono text-xs">{cap.num}</div>
                  <h3 className="font-display text-espresso-800 mt-3 text-3xl">{cap.title}</h3>
                  <p className="text-espresso-600 mt-2.5 text-sm leading-relaxed">{cap.desc}</p>
                </div>
                <div className="mt-6 flex flex-wrap gap-1.5 font-mono text-[11px]">
                  {cap.badges.map((badge) => (
                    <span
                      key={badge}
                      className={
                        cap.sage
                          ? 'border-sage-700/20 bg-sage-700/10 text-sage-700 rounded-full border px-2.5 py-1'
                          : 'hairline-light bg-cream-200 text-espresso-600 rounded-full border px-2.5 py-1'
                      }
                    >
                      {badge}
                    </span>
                  ))}
                </div>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* 4. SECTION 03 — "03 / TAKE A LOOK AROUND" */}
      <section id="section-preview" className="hairline-light bg-cream-100 border-b py-20 sm:py-28">
        <div className="mx-auto max-w-6xl px-5 sm:px-8">
          <div className="text-espresso-600 font-mono text-xs tracking-[0.18em] uppercase">
            03 / TAKE A LOOK AROUND
          </div>
          <h2 className="font-display text-espresso-800 mt-3 text-4xl leading-[1.06] sm:text-6xl">
            See the console <span className="text-honey-600 italic">before you speak.</span>
          </h2>

          <div className="hairline-light bg-cream-50 mt-10 overflow-hidden rounded-2xl border shadow-xl">
            <div className="hairline-light bg-cream-200 flex flex-wrap items-center justify-between gap-3 border-b px-5 py-3.5">
              <div className="flex items-center gap-2.5">
                <span className="bg-espresso-800/20 h-2.5 w-2.5 rounded-full" />
                <span className="bg-espresso-800/20 h-2.5 w-2.5 rounded-full" />
                <span className="bg-espresso-800/20 h-2.5 w-2.5 rounded-full" />
                <span className="text-espresso-600 ml-2 font-mono text-xs">
                  socho-bolo-paao / console
                </span>
              </div>

              <div className="hairline-light bg-cream-100 flex flex-wrap items-center gap-1 rounded-full border p-1">
                {['Voice Call', 'Transcript', 'Slot Lock', 'RAG & MCP'].map((tab, idx) => (
                  <button
                    key={tab}
                    type="button"
                    onClick={() => setPreviewTab(idx)}
                    className={`rounded-full px-3.5 py-1 text-xs font-medium transition-colors ${
                      previewTab === idx
                        ? 'bg-espresso-800 text-cream-100'
                        : 'text-espresso-600 hover:text-espresso-800'
                    }`}
                  >
                    {tab}
                  </button>
                ))}
              </div>
            </div>

            <div className="flex min-h-[340px] flex-col justify-between p-6 sm:p-9">
              {previewTab === 0 && (
                <div className="space-y-6">
                  <div className="text-espresso-600 flex items-center justify-between font-mono text-xs">
                    <span>LIVEKIT WEBRTC · 48KHZ OPUS</span>
                    <span className="text-sage-700 font-medium">BILINGUAL TURN ACTIVE</span>
                  </div>
                  <div className="hairline-light bg-cream-200/70 flex h-28 items-center justify-between gap-1.5 rounded-xl border px-6">
                    {waveHeights.map((h, i) => (
                      <div
                        key={i}
                        style={{ height: `${h}%` }}
                        className="bg-honey-600/75 flex-1 rounded-full transition-all duration-150"
                      />
                    ))}
                  </div>
                  <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                    <div className="hairline-light bg-cream-100 rounded-xl border p-4">
                      <div className="text-espresso-600 font-mono text-[10px] uppercase">
                        Caller (Hindi + English)
                      </div>
                      <p className="text-espresso-800 mt-1 text-sm">
                        &ldquo;Kal shaam 4 baje ka appointment mil jayega?&rdquo;
                      </p>
                    </div>
                    <div className="border-sage-700/25 bg-cream-100 rounded-xl border p-4">
                      <div className="text-sage-700 font-mono text-[10px] uppercase">
                        Ava (Verified Response)
                      </div>
                      <p className="text-espresso-800 mt-1 text-sm">
                        &ldquo;Ji bilkul, Thursday 4:00 PM open hai. Main aapka slot lock kar rahi
                        hoon.&rdquo;
                      </p>
                    </div>
                  </div>
                </div>
              )}

              {previewTab === 1 && (
                <div className="space-y-4">
                  <div className="text-espresso-600 font-mono text-xs">
                    ENGLISH-TO-HINDI MID-TURN CORRECTION DIALOGUE
                  </div>
                  <div className="space-y-3">
                    <div className="hairline-light bg-cream-100 max-w-xl rounded-xl border p-4">
                      <div className="text-espresso-600 mb-1 font-mono text-[10px]">CALLER</div>
                      <p className="text-espresso-800 text-sm">
                        &ldquo;Book Wednesday 3 PM—
                        <span className="text-honey-600 font-medium">
                          nahi ruko, Thursday 4 baje kar do please.
                        </span>
                        &rdquo;
                      </p>
                    </div>
                    <div className="hairline-light bg-cream-200/70 text-espresso-700 rounded-xl border p-4 font-mono text-xs">
                      state_patch: {'{'} day: &quot;
                      <span className="line-through opacity-50">Wednesday</span> Thursday&quot;,
                      time: &quot;<span className="line-through opacity-50">15:00</span> 16:00&quot;{' '}
                      {'}'}
                    </div>
                    <div className="border-sage-700/25 bg-cream-100 ml-auto max-w-xl rounded-xl border p-4">
                      <div className="text-sage-700 mb-1 font-mono text-[10px]">AVA (AGENT)</div>
                      <p className="text-espresso-800 text-sm">
                        &ldquo;Updated to Thursday at 4:00 PM IST. Shall I confirm this slot for
                        you?&rdquo;
                      </p>
                    </div>
                  </div>
                </div>
              )}

              {previewTab === 2 && (
                <div className="space-y-5">
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <div>
                      <div className="text-espresso-600 font-mono text-xs">
                        SQLITE CONCURRENCY TEST · THURSDAY 4:00 PM
                      </div>
                      <p className="text-espresso-800 mt-0.5 text-sm">
                        Simulate two callers requesting the exact same slot at the same millisecond.
                      </p>
                    </div>
                    <button
                      type="button"
                      onClick={() => setRaceSimulated(true)}
                      className="bg-espresso-800 text-cream-100 hover:bg-espresso-950 rounded-full px-4 py-2 text-xs font-medium transition-colors"
                    >
                      Simulate 2 Simultaneous Callers
                    </button>
                  </div>

                  <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                    <div
                      className={`rounded-xl border p-4 transition-all ${
                        raceSimulated
                          ? 'border-sage-700/35 bg-sage-700/10'
                          : 'hairline-light bg-cream-100'
                      }`}
                    >
                      <div
                        className={`font-mono text-xs ${
                          raceSimulated ? 'text-sage-700 font-semibold' : 'text-espresso-600'
                        }`}
                      >
                        {raceSimulated ? 'CALLER A · GRANTED' : 'CALLER A · REQ #101'}
                      </div>
                      <div className="font-display text-espresso-800 mt-1 text-2xl">
                        {raceSimulated ? 'Thursday, 4:00 PM Locked' : 'Waiting to run...'}
                      </div>
                      <div
                        className={`mt-2 font-mono text-[11px] ${
                          raceSimulated ? 'text-sage-700' : 'text-espresso-600'
                        }`}
                      >
                        {raceSimulated ? 'SQLite BEGIN IMMEDIATE -> COMMIT' : 'Target: Thu 4:00 PM'}
                      </div>
                    </div>

                    <div
                      className={`rounded-xl border p-4 transition-all ${
                        raceSimulated
                          ? 'border-honey-600/35 bg-honey-300/20'
                          : 'hairline-light bg-cream-100'
                      }`}
                    >
                      <div
                        className={`font-mono text-xs ${
                          raceSimulated ? 'text-honey-600 font-semibold' : 'text-espresso-600'
                        }`}
                      >
                        {raceSimulated ? 'CALLER B · GRACEFUL ALTERNATIVE' : 'CALLER B · REQ #102'}
                      </div>
                      <div className="font-display text-espresso-800 mt-1 text-2xl">
                        {raceSimulated ? 'Offered Thursday, 4:30 PM' : 'Waiting to run...'}
                      </div>
                      <div className="text-espresso-600 mt-2 font-mono text-[11px]">
                        {raceSimulated
                          ? 'Active slot constraint prevented double-booking'
                          : 'Target: Thu 4:00 PM'}
                      </div>
                    </div>
                  </div>

                  <div className="hairline-light bg-cream-200/80 text-espresso-700 rounded-xl border p-3.5 font-mono text-xs">
                    {raceSimulated ? (
                      <>
                        <span className="text-sage-700 font-semibold">[TXN #8492]</span> Caller A
                        acquired write lock &amp; committed 16:00.
                        <br />
                        <span className="text-honey-600 font-semibold">[SAFE RETRY]</span> Caller B
                        caught slot conflict cleanly and proposed 16:30.
                      </>
                    ) : (
                      'Click "Simulate 2 Simultaneous Callers" to inspect SQLite BEGIN IMMEDIATE locking.'
                    )}
                  </div>
                </div>
              )}

              {previewTab === 3 && (
                <div className="space-y-5">
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <div className="text-espresso-600 font-mono text-xs">
                      GROUNDED EVIDENCE &amp; READ-ONLY MCP
                    </div>
                    <div className="hairline-light bg-cream-200 flex items-center gap-1.5 rounded-full border p-1">
                      <button
                        type="button"
                        onClick={() => setRagMode('mcp')}
                        className={`rounded-full px-3.5 py-1 text-xs font-medium transition-colors ${
                          ragMode === 'mcp'
                            ? 'bg-espresso-800 text-cream-100'
                            : 'text-espresso-600 hover:text-espresso-800'
                        }`}
                      >
                        MCP: Clinic Hours
                      </button>
                      <button
                        type="button"
                        onClick={() => setRagMode('fallback')}
                        className={`rounded-full px-3.5 py-1 text-xs font-medium transition-colors ${
                          ragMode === 'fallback'
                            ? 'bg-espresso-800 text-cream-100'
                            : 'text-espresso-600 hover:text-espresso-800'
                        }`}
                      >
                        RAG: Dental Implants (Out of Scope)
                      </button>
                    </div>
                  </div>

                  <div className="hairline-light bg-cream-100 space-y-3 rounded-xl border p-5">
                    {ragMode === 'mcp' ? (
                      <>
                        <div className="flex items-center justify-between font-mono text-[11px]">
                          <span className="text-espresso-600">
                            QUERY: &quot;Aapki clinic timing kya hai?&quot;
                          </span>
                          <span className="bg-sage-700/10 text-sage-700 rounded-full px-2.5 py-0.5">
                            MCP: get_business_hours()
                          </span>
                        </div>
                        <p className="font-display text-espresso-800 text-2xl">
                          &ldquo;Our clinic is open Monday to Saturday, 9:00 AM to 7:00 PM IST.
                          Closed on Sundays.&rdquo;
                        </p>
                        <div className="text-espresso-600 font-mono text-[11px]">
                          Source: standalone MCP server (read-only) · 0 hallucination risk
                        </div>
                      </>
                    ) : (
                      <>
                        <div className="flex items-center justify-between font-mono text-[11px]">
                          <span className="text-espresso-600">
                            QUERY: &quot;Do you offer dental implants?&quot;
                          </span>
                          <span className="bg-honey-300/30 text-honey-600 rounded-full px-2.5 py-0.5">
                            RAG: grounded fallback
                          </span>
                        </div>
                        <p className="font-display text-espresso-800 text-2xl">
                          &ldquo;I don&apos;t have that information in our verified clinic records.
                          Would you like me to connect you to a human coordinator?&rdquo;
                        </p>
                        <div className="text-espresso-600 font-mono text-[11px]">
                          KnowledgeService.search(): 0 evidence chunks matched · Strict guardrail
                          enforced
                        </div>
                      </>
                    )}
                  </div>
                </div>
              )}
            </div>
          </div>
        </div>
      </section>

      {/* 5. CLOSING CTA BAND */}
      <section className="bg-espresso-950 text-cream-100 relative overflow-hidden py-24 sm:py-28">
        <div
          className="pointer-events-none absolute inset-0 opacity-35"
          style={{
            background: 'radial-gradient(circle at 75% 25%, #D8A96A 0%, transparent 55%)',
          }}
        />
        <div className="relative z-10 mx-auto max-w-4xl px-5 text-center sm:px-8">
          <div className="text-honey-300 font-mono text-xs tracking-[0.2em] uppercase">
            LIVEKIT VOICE CONSOLE
          </div>
          <h2 className="font-display text-cream-100 mt-4 text-5xl leading-tight sm:text-6xl">
            Ready when <span className="text-honey-300 italic">you speak.</span>
          </h2>
          <p className="text-cream-100/75 mx-auto mt-4 max-w-lg text-sm sm:text-base">
            Step into the voice &amp; calendar console to book, reschedule, ask clinic questions, or
            manage your upcoming appointments.
          </p>
          <div className="mt-8">
            <Link
              href="/app"
              className="bg-cream-100 text-espresso-950 inline-flex items-center gap-2 rounded-full px-7 py-3.5 text-sm font-semibold shadow-lg transition-all hover:bg-white"
            >
              <span>Launch voice console</span>
              <ArrowUpRight className="h-4 w-4" />
            </Link>
          </div>
        </div>
      </section>
    </div>
  );
}
