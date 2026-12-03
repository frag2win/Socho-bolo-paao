'use client';

import { useRef, useState } from 'react';
import Link from 'next/link';
import {
  ArrowDown,
  ArrowRight,
  BookOpen,
  CheckCircle2,
  Database,
  Lock,
  Mic,
  PhoneForwarded,
  ShieldCheck,
  Terminal,
} from 'lucide-react';
import { motion, useMotionValueEvent, useReducedMotion, useScroll, useSpring } from 'motion/react';

interface Chapter {
  id: string;
  index: string;
  tag: string;
  title: string;
  summary: string;
  bullets: string[];
}

const CHAPTERS: Chapter[] = [
  {
    id: 'bolo',
    index: '01',
    tag: 'BOLO · BILINGUAL VOICE',
    title: 'Natural English & Hindi with mid-turn corrections.',
    summary:
      'Speak naturally—even switch between English and Hindi mid-sentence. Changing a time or date mid-turn automatically invalidates stale confirmations before booking.',
    bullets: [
      'Streaming STT + turn detection with natural barge-in',
      'Live English / Hindi (Hinglish) locale switching',
      'Single-sentence read-back confirmation before every mutation',
    ],
  },
  {
    id: 'paao',
    index: '02',
    tag: 'PAAO · ATOMIC SCHEDULING',
    title: 'Verified callers. Zero double-bookings.',
    summary:
      'Every read, reschedule, or cancel requires verified caller identity. Concurrent requests serialize inside SQLite BEGIN IMMEDIATE transactions with idempotency keys.',
    bullets: [
      'RequestContext.is_verified enforced before reading or modifying bookings',
      'SQLite BEGIN IMMEDIATE + active-slot uniqueness constraint',
      'Idempotency-key deduplication + Google Calendar sync',
    ],
  },
  {
    id: 'grounded',
    index: '03',
    tag: 'RAG · MCP · HANDOFF',
    title: 'Grounded answers, read-only tools, clean escalation.',
    summary:
      'Policy and service questions are answered strictly from retrieved sources—never hallucinated. Read-only MCP tools expose hours, services, and providers, with instant human handoff when needed.',
    bullets: [
      'Strict evidence-backed RAG with "I don\'t have that information" guardrail',
      'Read-only MCP toolset: hours, services, providers',
      'Structured human handoff tickets persisted in SQLite',
    ],
  },
];

function WaveformVisual({ reduced }: { reduced: boolean }) {
  const heights = [28, 56, 40, 76, 52, 88, 64, 44, 72, 36, 60, 32];
  return (
    <div className="flex h-16 items-center gap-1.5" aria-hidden="true">
      {heights.map((h, idx) => (
        <motion.span
          key={idx}
          className="w-1.5 rounded-sm bg-emerald-400"
          initial={{ height: `${h}%` }}
          animate={
            reduced
              ? { height: `${h}%` }
              : {
                  height: [`${Math.max(20, h - 25)}%`, `${h}%`, `${Math.max(20, h - 30)}%`],
                }
          }
          transition={{
            duration: 1.4,
            repeat: Infinity,
            delay: idx * 0.08,
            ease: 'easeInOut',
          }}
        />
      ))}
    </div>
  );
}

function StageVisual({ chapterIndex, reduced }: { chapterIndex: number; reduced: boolean }) {
  return (
    <div className="relative overflow-hidden rounded-md border border-zinc-800 bg-zinc-900/70 p-6">
      <div className="mb-5 flex items-center justify-between border-b border-zinc-800 pb-3">
        <div className="flex items-center gap-2 font-mono text-xs text-zinc-400">
          <Terminal className="h-3.5 w-3.5 text-emerald-400" />
          <span>STAGE // 0{chapterIndex + 1}</span>
        </div>
        <span className="inline-flex items-center gap-1.5 rounded-sm border border-emerald-500/30 bg-emerald-500/10 px-2 py-0.5 font-mono text-[11px] text-emerald-400">
          <span className="h-1.5 w-1.5 rounded-full bg-emerald-400" />
          LIVE CONTRACT
        </span>
      </div>

      {chapterIndex === 0 && (
        <motion.div
          key="stage-0"
          initial={reduced ? false : { opacity: 0, y: 12 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.25 }}
          className="space-y-5"
        >
          <div className="flex items-center justify-between rounded-sm border border-zinc-800 bg-zinc-950/80 px-4 py-3">
            <div className="flex items-center gap-3">
              <div className="flex h-8 w-8 items-center justify-center rounded-sm border border-emerald-500/40 bg-emerald-500/10 text-emerald-400">
                <Mic className="h-4 w-4" />
              </div>
              <div>
                <p className="font-mono text-xs text-zinc-200">VOICE STREAM · EN / HI</p>
                <p className="font-mono text-[11px] text-zinc-500">Turn detection active</p>
              </div>
            </div>
            <WaveformVisual reduced={reduced} />
          </div>

          <div className="space-y-2.5 font-mono text-xs">
            <div className="rounded-sm border border-zinc-800 bg-zinc-950 p-3">
              <span className="text-zinc-500">CALLER [EN]: </span>
              <span className="text-zinc-200">
                &ldquo;Book a dental checkup tomorrow at 2 PM.&rdquo;
              </span>
            </div>
            <div className="rounded-sm border border-amber-500/30 bg-amber-500/5 p-3">
              <span className="text-amber-400">CORRECTION [HI]: </span>
              <span className="text-zinc-200">
                &ldquo;Nahi, kal shaam 4 baje kar do. Naam Sam hai.&rdquo;
              </span>
            </div>
            <div className="rounded-sm border border-emerald-500/30 bg-emerald-500/5 p-3">
              <span className="text-emerald-400">AVA [READ-BACK]: </span>
              <span className="text-zinc-200">
                &ldquo;Dental checkup for Sam tomorrow at 4:00 PM. Shall I book it?&rdquo;
              </span>
            </div>
          </div>
        </motion.div>
      )}

      {chapterIndex === 1 && (
        <motion.div
          key="stage-1"
          initial={reduced ? false : { opacity: 0, y: 12 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.25 }}
          className="space-y-4"
        >
          <div className="flex items-center justify-between rounded-sm border border-emerald-500/30 bg-emerald-500/10 px-4 py-3">
            <div className="flex items-center gap-2.5">
              <ShieldCheck className="h-4 w-4 text-emerald-400" />
              <span className="font-mono text-xs font-medium text-emerald-300">
                RequestContext.is_verified === true
              </span>
            </div>
            <span className="font-mono text-[11px] text-emerald-400">AUTHORIZED</span>
          </div>

          <div className="rounded-sm border border-zinc-800 bg-zinc-950 p-4 font-mono text-xs">
            <div className="mb-3 flex items-center gap-2 text-zinc-400">
              <Database className="h-3.5 w-3.5 text-emerald-400" />
              <span>SQLITE TRANSACTION // BEGIN IMMEDIATE</span>
            </div>
            <div className="space-y-2 text-[11px]">
              <div className="flex items-center justify-between border-b border-zinc-800/80 pb-2">
                <span className="text-zinc-400">idempotency_key</span>
                <span className="text-zinc-200">req-9f2a4c1b</span>
              </div>
              <div className="flex items-center justify-between border-b border-zinc-800/80 pb-2">
                <span className="text-zinc-400">slot_lock (start_at, end_at)</span>
                <span className="inline-flex items-center gap-1 text-emerald-400">
                  <Lock className="h-3 w-3" /> ACQUIRED
                </span>
              </div>
              <div className="flex items-center justify-between">
                <span className="text-zinc-400">concurrent_conflict_attempt</span>
                <span className="text-red-400">RESOURCE_CONFLICT (409)</span>
              </div>
            </div>
          </div>

          <div className="flex items-center gap-2 rounded-sm border border-zinc-800 bg-zinc-950/70 px-3 py-2 font-mono text-[11px] text-zinc-300">
            <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400" />
            <span>Booked: bkg-a81c4e · Google Calendar synced</span>
          </div>
        </motion.div>
      )}

      {chapterIndex === 2 && (
        <motion.div
          key="stage-2"
          initial={reduced ? false : { opacity: 0, y: 12 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.25 }}
          className="space-y-4"
        >
          <div className="rounded-sm border border-zinc-800 bg-zinc-950 p-4">
            <div className="mb-2 flex items-center gap-2 font-mono text-xs text-emerald-400">
              <BookOpen className="h-3.5 w-3.5" />
              <span>GROUNDED RAG RESPONSE</span>
            </div>
            <p className="text-xs leading-relaxed text-zinc-300">
              &ldquo;Monday to Friday, 9:00 AM to 5:00 PM. Walk-ins are subject to
              availability.&rdquo;
            </p>
            <div className="mt-2.5 flex items-center justify-between border-t border-zinc-800 pt-2 font-mono text-[11px] text-zinc-500">
              <span>source: kb.json#hours</span>
              <span>fallback: &ldquo;I don&apos;t have that information&rdquo;</span>
            </div>
          </div>

          <div className="space-y-2">
            <p className="font-mono text-[11px] tracking-wider text-zinc-500 uppercase">
              Read-Only MCP Toolset
            </p>
            <div className="flex flex-wrap gap-2 font-mono text-[11px]">
              {['get_business_hours', 'get_service_information', 'get_provider_information'].map(
                (tool) => (
                  <span
                    key={tool}
                    className="rounded-sm border border-zinc-800 bg-zinc-950 px-2.5 py-1 text-zinc-300"
                  >
                    {tool}
                  </span>
                )
              )}
            </div>
          </div>

          <div className="flex items-center justify-between rounded-sm border border-amber-500/30 bg-amber-500/5 px-3 py-2.5 font-mono text-xs">
            <div className="flex items-center gap-2 text-amber-300">
              <PhoneForwarded className="h-3.5 w-3.5" />
              <span>request_handoff(priority=&quot;normal&quot;)</span>
            </div>
            <span className="text-[11px] text-amber-400">TICKET QUEUED</span>
          </div>
        </motion.div>
      )}
    </div>
  );
}

export function StoryLanding() {
  const reduced = useReducedMotion() ?? false;
  const storyRef = useRef<HTMLDivElement>(null);
  const [activeChapter, setActiveChapter] = useState(0);

  const { scrollYProgress } = useScroll();
  const progressScale = useSpring(scrollYProgress, {
    stiffness: 180,
    damping: 30,
    restDelta: 0.001,
  });

  const { scrollYProgress: storyProgress } = useScroll({
    target: storyRef,
    offset: ['start center', 'end center'],
  });

  useMotionValueEvent(storyProgress, 'change', (latest) => {
    if (latest < 0.34) {
      setActiveChapter(0);
    } else if (latest < 0.68) {
      setActiveChapter(1);
    } else {
      setActiveChapter(2);
    }
  });

  return (
    <div className="min-h-screen bg-zinc-950 text-zinc-100">
      {/* Scroll progress bar */}
      <motion.div
        style={{ scaleX: reduced ? 1 : progressScale }}
        className="fixed top-0 right-0 left-0 z-50 h-0.5 origin-left bg-emerald-400"
      />

      {/* Sticky Minimal Navbar */}
      <header className="sticky top-0 z-40 border-b border-zinc-800 bg-zinc-950/90 backdrop-blur-sm">
        <div className="mx-auto flex h-14 max-w-6xl items-center justify-between px-6">
          <Link
            href="/"
            className="flex items-center gap-2.5 font-mono text-sm font-bold tracking-wider"
          >
            <span className="h-2 w-2 rounded-full bg-emerald-400" />
            <span>SOCHO BOLO PAO</span>
          </Link>
          <Link
            href="/app"
            className="inline-flex items-center gap-2 rounded-sm border border-emerald-500/40 bg-emerald-500/10 px-3.5 py-1.5 font-mono text-xs font-medium text-emerald-300 transition-colors hover:border-emerald-400 hover:bg-emerald-500/20"
          >
            <span>Get Started</span>
            <ArrowRight className="h-3.5 w-3.5" />
          </Link>
        </div>
      </header>

      {/* Hero Section */}
      <section className="relative flex min-h-[calc(100vh-3.5rem)] flex-col justify-between border-b border-zinc-800 px-6 py-16">
        <div className="mx-auto my-auto w-full max-w-6xl">
          <motion.div
            initial={reduced ? false : { opacity: 0, y: 16 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.45 }}
            className="max-w-3xl space-y-6"
          >
            <div className="inline-flex items-center gap-2 rounded-sm border border-zinc-800 bg-zinc-900/70 px-3 py-1 font-mono text-xs text-zinc-400">
              <span className="h-1.5 w-1.5 rounded-full bg-emerald-400" />
              <span>LIVEKIT REALTIME VOICE · ENGLISH &amp; HINDI</span>
            </div>

            <h1 className="text-4xl font-semibold tracking-tight text-zinc-100 sm:text-6xl">
              Think it. Speak it. <span className="text-emerald-400">Booked.</span>
            </h1>

            <p className="max-w-xl text-base leading-relaxed text-zinc-400 sm:text-lg">
              A bilingual English &amp; Hindi AI voice receptionist that checks live availability,
              prevents double-bookings atomically, and grounds answers in verified knowledge.
            </p>

            <div className="flex flex-wrap items-center gap-4 pt-2">
              <Link
                href="/app"
                className="inline-flex items-center gap-2 rounded-sm bg-emerald-500 px-5 py-2.5 font-mono text-xs font-semibold tracking-wide text-zinc-950 uppercase transition-colors hover:bg-emerald-400"
              >
                <span>Get Started</span>
                <ArrowRight className="h-4 w-4" />
              </Link>
              <a
                href="#architecture"
                className="inline-flex items-center gap-2 rounded-sm border border-zinc-800 bg-zinc-900/70 px-4 py-2.5 font-mono text-xs text-zinc-300 transition-colors hover:border-zinc-700 hover:text-zinc-100"
              >
                <span>How it works</span>
              </a>
            </div>
          </motion.div>
        </div>

        <div className="mx-auto flex w-full max-w-6xl items-center justify-between border-t border-zinc-900 pt-6 font-mono text-xs text-zinc-500">
          <span>MODULAR MONOLITH · SQLITE + GOOGLE CALENDAR</span>
          <a href="#architecture" className="inline-flex items-center gap-1.5 hover:text-zinc-300">
            <span>Scroll</span>
            <ArrowDown className="h-3.5 w-3.5" />
          </a>
        </div>
      </section>

      {/* Sticky Scrollytelling Showcase */}
      <section id="architecture" ref={storyRef} className="border-b border-zinc-800 px-6 py-24">
        <div className="mx-auto grid max-w-6xl gap-12 lg:grid-cols-12">
          <div className="space-y-16 lg:col-span-6">
            {CHAPTERS.map((chapter, idx) => {
              const isActive = activeChapter === idx;
              return (
                <motion.article
                  key={chapter.id}
                  initial={reduced ? false : { opacity: 0.45, y: 12 }}
                  whileInView={{ opacity: 1, y: 0 }}
                  viewport={{ once: false, amount: 0.4 }}
                  transition={{ duration: 0.35 }}
                  onViewportEnter={() => setActiveChapter(idx)}
                  className={`rounded-md border p-6 transition-colors ${
                    isActive
                      ? 'border-emerald-500/40 bg-zinc-900/70'
                      : 'border-zinc-800/80 bg-zinc-950'
                  }`}
                >
                  <div className="mb-3 flex items-center justify-between font-mono text-xs">
                    <span className="text-emerald-400">{chapter.tag}</span>
                    <span className="text-zinc-500">{chapter.index}</span>
                  </div>
                  <h2 className="mb-3 text-xl font-semibold text-zinc-100 sm:text-2xl">
                    {chapter.title}
                  </h2>
                  <p className="mb-5 text-sm leading-relaxed text-zinc-400">{chapter.summary}</p>
                  <ul className="space-y-2 border-t border-zinc-800 pt-4 text-xs text-zinc-300">
                    {chapter.bullets.map((bullet) => (
                      <li key={bullet} className="flex items-start gap-2">
                        <span className="mt-1 h-1.5 w-1.5 shrink-0 rounded-full bg-emerald-400" />
                        <span>{bullet}</span>
                      </li>
                    ))}
                  </ul>
                </motion.article>
              );
            })}
          </div>

          <div className="lg:col-span-6">
            <div className="lg:sticky lg:top-24">
              <StageVisual chapterIndex={activeChapter} reduced={reduced} />
            </div>
          </div>
        </div>
      </section>

      {/* Final CTA Band */}
      <section className="px-6 py-24">
        <div className="mx-auto flex max-w-6xl flex-col items-start justify-between gap-8 rounded-md border border-zinc-800 bg-zinc-900/70 p-8 sm:flex-row sm:items-center sm:p-12">
          <div className="space-y-2">
            <p className="font-mono text-xs text-emerald-400">READY TO TEST</p>
            <h2 className="text-2xl font-semibold text-zinc-100 sm:text-3xl">
              Start a live voice scheduling session.
            </h2>
            <p className="text-sm text-zinc-400">
              Speak in English or Hindi, switch mid-turn, or type directly into the console.
            </p>
          </div>
          <Link
            href="/app"
            className="inline-flex shrink-0 items-center gap-2 rounded-sm bg-emerald-500 px-6 py-3 font-mono text-xs font-semibold tracking-wide text-zinc-950 uppercase transition-colors hover:bg-emerald-400"
          >
            <span>Launch Voice Agent</span>
            <ArrowRight className="h-4 w-4" />
          </Link>
        </div>
      </section>
    </div>
  );
}
