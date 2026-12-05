'use client';

import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import Link from 'next/link';
import { TokenSource, Track } from 'livekit-client';
import {
  ArrowLeft,
  Calendar,
  ChevronLeft,
  ChevronRight,
  Menu,
  MessageSquare,
  Mic,
  MicOff,
  Plus,
  Volume2,
  X,
} from 'lucide-react';
import { toast } from 'sonner';
import {
  RoomAudioRenderer,
  SessionProvider,
  useAgent,
  useDataChannel,
  useEnsureRoom,
  useLocalParticipant,
  useMediaDeviceSelect,
  useMultibandTrackVolume,
  useSession,
  useSessionContext,
  useSessionMessages,
  useStartAudio,
  useTrackToggle,
} from '@livekit/components-react';
import {
  type BookingItem,
  type SbpUiEvent,
  copyForWhatsApp,
  downloadIcs,
  formatFriendlyDate,
  shortProviderName,
} from '@/lib/bookings';

interface VoiceConsoleProps {
  tokenServerId?: string;
  tokenEndpoint: string;
  agentName?: string;
  initialView?: ActiveView;
}

type ActiveView = 'live-voice' | 'chat' | 'calendar';

interface InlineCardState {
  slotsOffered: { date: string; provider: string; slots: string[] } | null;
  latestBooking: BookingItem | null;
  callbackRequested: { ticket_id: string; summary: string } | null;
}

type RagSource = {
  kind: 'call' | 'booking' | 'kb';
  label: string;
  excerpt: string;
};

type RagChatMessage = {
  id: string;
  role: 'user' | 'assistant';
  text: string;
  sources?: RagSource[];
};

type StoredCallSummary = {
  session_id: string;
  started_at: string;
  duration_seconds: number;
  summary: string;
  transcript: string;
};

type HandoffTicket = {
  id: string;
  reason: string;
  summary: string;
  priority: 'low' | 'normal' | 'high' | 'urgent';
  callbackContact: string | null;
  status: string;
  createdAt: string;
};

const CHAT_QUICK_PROMPTS = [
  {
    q: 'What did we discuss in my last voice call?',
    sub: 'Search saved call transcripts',
  },
  {
    q: 'What are my upcoming appointments?',
    sub: 'Check SQLite bookings',
  },
  {
    q: 'What are your clinic hours and location?',
    sub: 'Grounded clinic knowledge base',
  },
  {
    q: 'Which providers and services are available?',
    sub: 'Check doctors & services',
  },
];

function StartAudioFallback() {
  const room = useEnsureRoom();
  const { mergedProps } = useStartAudio({
    room,
    props: {
      className:
        'inline-flex items-center gap-1.5 rounded-full border border-[#405b48]/25 bg-[#dfe8dc] px-3 py-1.5 font-mono text-[10.5px] text-[#405b48] hover:bg-[#d3e0cf] transition-colors',
    },
  });

  return (
    <button type="button" {...mergedProps}>
      <Volume2 className="h-3 w-3" />
      <span>Enable Audio</span>
    </button>
  );
}

function AgentErrorWatcher() {
  const agent = useAgent();
  const { isConnected, end } = useSessionContext();
  const handledFailureRef = useRef(false);

  useEffect(() => {
    if (!isConnected) {
      handledFailureRef.current = false;
      return;
    }
    if (agent.state === 'failed' && !handledFailureRef.current) {
      handledFailureRef.current = true;
      const reasons = agent.failureReasons;
      // Ava hangs up on her own at the end of a call (and at the time limit), which the
      // SDK reports as the agent leaving. That's a normal ending, not an error.
      const isNormalHangup = reasons.length > 0 && reasons.every((r) => /left the room/i.test(r));

      if (isNormalHangup) {
        toast('Call ended — Thanks for talking to Ava.');
      } else {
        toast.error(reasons.length > 0 ? reasons.join(' · ') : 'Connection lost.');
      }
      end();
    }
  }, [agent.state, agent.failureReasons, isConnected, end]);

  return null;
}

const TICK_COUNT = 56;

function SignatureWaveform({ micEnabled }: { micEnabled: boolean }) {
  const { isConnected } = useSessionContext();
  const agent = useAgent();
  const { localParticipant, microphoneTrack } = useLocalParticipant();
  const localMicRef = useMemo(
    () =>
      microphoneTrack
        ? {
            participant: localParticipant,
            publication: microphoneTrack,
            source: Track.Source.Microphone,
          }
        : undefined,
    [localParticipant, microphoneTrack]
  );
  const agentBands = useMultibandTrackVolume(agent.microphoneTrack, {
    bands: 28,
    loPass: 100,
    hiPass: 600,
  });
  const localBands = useMultibandTrackVolume(localMicRef, {
    bands: 28,
    loPass: 100,
    hiPass: 600,
  });

  const [tickHeights, setTickHeights] = useState<number[]>(() => Array(TICK_COUNT).fill(4));
  const [activeTone, setActiveTone] = useState<'silent' | 'user' | 'ava'>('silent');
  const agentBandsRef = useRef<number[]>([]);
  const localBandsRef = useRef<number[]>([]);
  agentBandsRef.current = agentBands;
  localBandsRef.current = localBands;

  useEffect(() => {
    let raf = 0;
    let smoothed = 0;

    const tick = (nowMs: number) => {
      const aBands = agentBandsRef.current;
      const lBands = localBandsRef.current;
      const aAvg = aBands.length ? aBands.reduce((acc, v) => acc + v, 0) / aBands.length : 0;
      const lAvg = lBands.length ? lBands.reduce((acc, v) => acc + v, 0) / lBands.length : 0;

      const avaSpeaking =
        isConnected && agent.isConnected && (agent.state === 'speaking' || aAvg > 0.035);
      const userSpeaking = isConnected && micEnabled && !avaSpeaking && lAvg > 0.04;

      let targetEnergy = 0;
      if (avaSpeaking) {
        targetEnergy = Math.min(1, Math.max(0.32, aAvg * 2.4));
      } else if (userSpeaking) {
        targetEnergy = Math.min(1, (lAvg - 0.04) * 3.0);
      }

      smoothed += (targetEnergy - smoothed) * 0.32;

      if (smoothed <= 0.015) {
        setActiveTone('silent');
        setTickHeights((prev) => (prev.every((h) => h === 4) ? prev : Array(TICK_COUNT).fill(4)));
      } else {
        setActiveTone(avaSpeaking ? 'ava' : 'user');
        const t = nowMs * 0.008;
        const sourceBands = avaSpeaking ? aBands : lBands;
        const next = Array.from({ length: TICK_COUNT }, (_, i) => {
          const u = i / (TICK_COUNT - 1);
          const envelope = Math.sin(Math.PI * u);
          const bandIdx = Math.min(
            Math.max(0, sourceBands.length - 1),
            Math.floor(u * sourceBands.length)
          );
          const bandBoost = sourceBands.length ? (sourceBands[bandIdx] ?? 0) * 0.9 : 0;
          const lobe1 = Math.abs(Math.sin(u * Math.PI * 3.0 - t * 1.1));
          const lobe2 = Math.abs(Math.cos(u * Math.PI * 7.0 + t * 1.7)) * 0.65;
          const lobe3 = Math.abs(Math.sin(u * Math.PI * 13.0 - t * 2.3)) * 0.35;
          const shape = Math.min(
            1,
            (lobe1 * 0.55 + lobe2 * 0.3 + lobe3 * 0.15 + bandBoost) * (0.35 + 0.65 * envelope)
          );
          return Math.round(4 + smoothed * shape * 34);
        });
        setTickHeights(next);
      }

      raf = window.requestAnimationFrame(tick);
    };

    raf = window.requestAnimationFrame(tick);
    return () => window.cancelAnimationFrame(raf);
  }, [isConnected, agent.isConnected, agent.state, micEnabled]);

  return (
    <div
      className="flex h-[46px] w-full max-w-[640px] items-center justify-between gap-[3px] overflow-hidden px-2"
      aria-label="Live voice activity indicator"
    >
      {tickHeights.map((height, i) => (
        <span
          key={i}
          style={{
            height: `${height}px`,
            opacity: activeTone === 'silent' ? 0.38 : 0.92,
            backgroundColor: activeTone === 'ava' ? '#405b48' : '#252c2a',
          }}
          className="w-[2px] shrink-0 rounded-full transition-[height,opacity,background-color] duration-75 ease-out"
        />
      ))}
    </div>
  );
}

function ConsoleInner({ initialView = 'live-voice' }: { initialView?: ActiveView }) {
  const { isConnected, start, end } = useSessionContext();
  const agent = useAgent();
  const { messages, send } = useSessionMessages();

  const [activeView, setActiveView] = useState<ActiveView>(initialView);
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [starting, setStarting] = useState(false);
  const [emailInputOpen, setEmailInputOpen] = useState(false);
  const [typedName, setTypedName] = useState('');
  const [typedEmail, setTypedEmail] = useState('');
  const [sendingEmail, setSendingEmail] = useState(false);
  const [contextBanner, setContextBanner] = useState<{
    eyebrow: string;
    title: string;
  } | null>(null);

  const [bookings, setBookings] = useState<BookingItem[]>([]);
  const [kbConfig, setKbConfig] = useState<{
    defaultProvider: string;
    defaultService: string;
    providers: Array<{ id: string; name: string; role: string }>;
    services: Array<{ id: string; name: string; duration_minutes: number }>;
  }>({
    defaultProvider: 'Dr. Anil Sharma',
    defaultService: 'Dental Checkup',
    providers: [{ id: 'dr-sharma', name: 'Dr. Anil Sharma', role: 'Lead Dentist' }],
    services: [{ id: 'dental-checkup', name: 'Dental Checkup', duration_minutes: 30 }],
  });
  const [calMonth, setCalMonth] = useState(() => {
    const now = new Date();
    return new Date(now.getFullYear(), now.getMonth(), 1);
  });
  const [handoffInfo, setHandoffInfo] = useState<{
    count: number;
    humanAgentOnline: boolean;
    fallbackMessage: string | null;
  }>({ count: 0, humanAgentOnline: false, fallbackMessage: null });
  const [handoffTickets, setHandoffTickets] = useState<HandoffTicket[]>([]);
  const [selectedDateIso, setSelectedDateIso] = useState<string | null>(null);
  const [ragMessages, setRagMessages] = useState<RagChatMessage[]>([]);
  const [ragQuery, setRagQuery] = useState('');
  const [ragLoading, setRagLoading] = useState(false);
  const [storedCalls, setStoredCalls] = useState<StoredCallSummary[]>([]);
  const [inlineCards, setInlineCards] = useState<InlineCardState>({
    slotsOffered: null,
    latestBooking: null,
    callbackRequested: null,
  });

  // Modals (Add Booking / Reschedule)
  const [addModalOpen, setAddModalOpen] = useState(false);
  const [rescheduleTarget, setRescheduleTarget] = useState<BookingItem | null>(null);
  const [appointmentsTab, setAppointmentsTab] = useState<'active' | 'cancelled'>('active');

  const transcriptEndRef = useRef<HTMLDivElement>(null);

  const micToggle = useTrackToggle({
    source: Track.Source.Microphone,
    onDeviceError: (err) => toast.error(err.message),
  });

  const {
    devices: audioDevices,
    activeDeviceId,
    setActiveMediaDevice,
  } = useMediaDeviceSelect({
    kind: 'audioinput',
    requestPermissions: isConnected,
  });

  // Initial load from GET /api/bookings, GET /api/handoffs, and GET /api/kb
  useEffect(() => {
    let active = true;
    fetch('/api/kb')
      .then((res) => (res.ok ? res.json() : null))
      .then(
        (
          data: {
            defaultProvider?: string;
            defaultService?: string;
            providers?: Array<{ id: string; name: string; role: string }>;
            services?: Array<{ id: string; name: string; duration_minutes: number }>;
          } | null
        ) => {
          if (active && data && Array.isArray(data.providers) && Array.isArray(data.services)) {
            setKbConfig({
              defaultProvider: data.defaultProvider || data.providers[0]?.name || 'Dr. Anil Sharma',
              defaultService: data.defaultService || data.services[0]?.name || 'Dental Checkup',
              providers: data.providers,
              services: data.services,
            });
          }
        }
      )
      .catch(() => {});
    fetch('/api/bookings')
      .then((res) => (res.ok ? res.json() : { bookings: [] }))
      .then((data: { bookings?: BookingItem[] }) => {
        if (active && Array.isArray(data.bookings)) {
          setBookings(data.bookings);
        }
      })
      .catch(() => {
        // Fallback silently to empty list if route unavailable
      });
    fetch('/api/handoffs')
      .then((res) => (res.ok ? res.json() : null))
      .then(
        (
          data: {
            handoffs?: HandoffTicket[];
            humanAgentOnline?: boolean;
            fallbackMessage?: string | null;
          } | null
        ) => {
          if (active && data) {
            const list = Array.isArray(data.handoffs) ? data.handoffs : [];
            setHandoffTickets(list);
            setHandoffInfo({
              count: list.length,
              humanAgentOnline: Boolean(data.humanAgentOnline),
              fallbackMessage: data.fallbackMessage ?? null,
            });
          }
        }
      )
      .catch(() => {});
    return () => {
      active = false;
    };
  }, []);

  const refreshStoredCalls = useCallback(async () => {
    try {
      const res = await fetch('/api/chat');
      if (!res.ok) return;
      const data = (await res.json()) as { conversations?: StoredCallSummary[] };
      if (Array.isArray(data.conversations)) {
        setStoredCalls(data.conversations);
      }
    } catch {
      // Ignore if DB not initialized yet
    }
  }, []);

  useEffect(() => {
    void refreshStoredCalls();
    if (!isConnected) {
      const t1 = setTimeout(() => {
        void refreshStoredCalls();
      }, 1200);
      const t2 = setTimeout(() => {
        void refreshStoredCalls();
      }, 3500);
      return () => {
        clearTimeout(t1);
        clearTimeout(t2);
      };
    }
  }, [isConnected, refreshStoredCalls]);

  // Subscribe to backend sbp.ui_events over LiveKit data channel
  const handleUiEvent = useCallback((msg: { payload: Uint8Array }) => {
    try {
      const decoded = new TextDecoder().decode(msg.payload);
      const event = JSON.parse(decoded) as SbpUiEvent;

      if (event.type === 'booking_updated') {
        setBookings((prev) => {
          const idx = prev.findIndex((b) => b.id === event.booking.id);
          if (idx >= 0) {
            const copy = [...prev];
            copy[idx] = event.booking;
            return copy;
          }
          return [event.booking, ...prev];
        });
        setInlineCards((prev) => ({
          ...prev,
          latestBooking: event.booking,
          slotsOffered: null,
        }));
        toast(`Appointment ${event.action}: ${event.booking.service} (${event.booking.time}).`);
      } else if (event.type === 'slots_offered') {
        setInlineCards((prev) => ({
          ...prev,
          slotsOffered: {
            date: event.date,
            provider: event.provider,
            slots: event.slots,
          },
        }));
      } else if (event.type === 'callback_requested') {
        setInlineCards((prev) => ({
          ...prev,
          callbackRequested: {
            ticket_id: event.ticket_id,
            summary: event.summary,
          },
        }));
        setHandoffInfo((prev) => ({ ...prev, count: prev.count + 1 }));
        toast('Front desk callback requested.');
      }
    } catch {
      // Ignore malformed non-UI payloads
    }
  }, []);

  useDataChannel('sbp.ui_events', handleUiEvent);

  useEffect(() => {
    transcriptEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages.length, inlineCards]);

  const upcomingCount = useMemo(
    () => bookings.filter((b) => b.status === 'Confirmed' || b.status === 'Rescheduled').length,
    [bookings]
  );

  const groupedCaptions = useMemo(() => {
    const groups: Array<{ id: string; isCaller: boolean; text: string }> = [];
    for (const msg of messages) {
      const text = msg.message.trim();
      if (!text) continue;
      const isCaller = msg.from?.isLocal ?? false;
      const last = groups[groups.length - 1];
      if (last && last.isCaller === isCaller) {
        last.text = `${last.text} ${text}`;
      } else {
        groups.push({ id: msg.id, isCaller, text });
      }
    }
    return groups;
  }, [messages]);

  // Status pill calculation
  let statusText = starting ? 'Connecting...' : 'Ready';
  let statusMode: 'idle' | 'connecting' | 'listening' | 'thinking' | 'speaking' = starting
    ? 'connecting'
    : 'idle';

  if (isConnected) {
    if (!agent.isConnected) {
      statusText = 'Connecting...';
      statusMode = 'connecting';
    } else if (agent.state === 'thinking') {
      statusText = 'Thinking';
      statusMode = 'thinking';
    } else if (agent.state === 'speaking') {
      statusText = 'Speaking';
      statusMode = 'speaking';
    } else {
      statusText = 'Listening';
      statusMode = 'listening';
    }
  }

  const ensureConnectedAndSend = async (text: string) => {
    if (!isConnected) {
      setStarting(true);
      try {
        await start();
      } catch (err: unknown) {
        toast.error(err instanceof Error ? err.message : 'Could not start call.');
        setStarting(false);
        return;
      }
      setStarting(false);
    }
    try {
      await send(text);
    } catch (err: unknown) {
      toast.error(err instanceof Error ? err.message : 'Could not send message.');
    }
  };

  const startVoiceCall = useCallback(async () => {
    if (isConnected || starting) return;
    setStarting(true);
    try {
      await start();
    } catch (err: unknown) {
      toast.error(err instanceof Error ? err.message : 'Could not start call.');
    } finally {
      setStarting(false);
    }
  }, [isConnected, starting, start]);

  const handleToggleCall = async () => {
    if (isConnected) {
      end();
      setInlineCards({ slotsOffered: null, latestBooking: null, callbackRequested: null });
      toast('Voice call ended.');
      return;
    }
    await startVoiceCall();
  };

  const handleAskRagChat = async (promptText?: string) => {
    const query = (promptText ?? ragQuery).trim();
    if (!query || ragLoading) return;
    if (!promptText) {
      setRagQuery('');
    }

    const userMsg: RagChatMessage = {
      id: `rag-u-${Date.now()}`,
      role: 'user',
      text: query,
    };
    setRagMessages((prev) => [...prev, userMsg]);
    setRagLoading(true);

    try {
      const liveTranscript = messages.map((m) => ({
        role: m.from?.isLocal ? 'Caller' : 'Ava',
        text: m.message,
      }));
      const res = await fetch('/api/chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ query, liveTranscript }),
      });
      if (!res.ok) {
        throw new Error(`Request failed (${res.status})`);
      }
      const data = (await res.json()) as { answer?: string; sources?: RagSource[] };
      const assistantMsg: RagChatMessage = {
        id: `rag-a-${Date.now()}`,
        role: 'assistant',
        text: data.answer || "I don't have that information in your saved calls or clinic records.",
        sources: Array.isArray(data.sources) ? data.sources : [],
      };
      setRagMessages((prev) => [...prev, assistantMsg]);
    } catch (err: unknown) {
      toast.error(err instanceof Error ? err.message : 'Could not query conversation RAG.');
    } finally {
      setRagLoading(false);
    }
  };

  const navigateView = (view: ActiveView) => {
    setActiveView(view);
    setSidebarOpen(false);
    if (typeof window !== 'undefined') {
      const targetPath = view === 'chat' ? '/app/chat' : '/app';
      if (window.location.pathname !== targetPath) {
        window.history.pushState(null, '', targetPath);
      }
    }
  };

  const handleManageWithAva = async (b: BookingItem) => {
    navigateView('live-voice');
    setContextBanner({
      eyebrow: 'MANAGING APPOINTMENT',
      title: `${b.provider} — ${b.service} (${formatFriendlyDate(b.date)}, ${b.time})`,
    });
    await ensureConnectedAndSend(
      `I want to reschedule or cancel my appointment #${b.id} with ${b.provider} on ${b.date} at ${b.time}.`
    );
  };

  const handleBookAgainWithAva = async (b: BookingItem) => {
    navigateView('live-voice');
    setContextBanner({
      eyebrow: 'BOOKING FOLLOW-UP WITH',
      title: `${b.provider} — ${b.service}`,
    });
    await ensureConnectedAndSend(
      `I'd like to book a new appointment with ${b.provider} for ${b.service}.`
    );
  };

  // Calendar grid computation (pre-group bookings by date for O(1) cell lookup)
  const calCells = useMemo(() => {
    const byDate = new Map<string, BookingItem[]>();
    for (const b of bookings) {
      const list = byDate.get(b.date);
      if (list) {
        list.push(b);
      } else {
        byDate.set(b.date, [b]);
      }
    }

    const y = calMonth.getFullYear();
    const m = calMonth.getMonth();
    const firstDay = new Date(y, m, 1);
    const lastDay = new Date(y, m + 1, 0);
    const startOffset = (firstDay.getDay() + 6) % 7;

    return Array.from({ length: 42 }, (_, i) => {
      const dayNum = i - startOffset + 1;
      const cellDate = new Date(y, m, dayNum);
      const cellIso = `${cellDate.getFullYear()}-${String(cellDate.getMonth() + 1).padStart(
        2,
        '0'
      )}-${String(cellDate.getDate()).padStart(2, '0')}`;
      return {
        iso: cellIso,
        day: cellDate.getDate(),
        isMuted: dayNum < 1 || dayNum > lastDay.getDate(),
        dayBookings: byDate.get(cellIso) ?? [],
      };
    });
  }, [calMonth, bookings]);

  const visibleBookings = useMemo(
    () =>
      bookings
        .filter((b) => !selectedDateIso || b.date === selectedDateIso)
        .sort((a, b) => b.date.localeCompare(a.date)),
    [bookings, selectedDateIso]
  );

  return (
    <div className="flex min-h-screen bg-[#f5f0e7] text-[#252c2a]">
      {sidebarOpen && (
        <div
          onClick={() => setSidebarOpen(false)}
          className="fixed inset-0 z-25 bg-[#252c2a]/35 md:hidden"
        />
      )}

      {/* STICKY LEFT SIDEBAR — STRICTLY 2 VIEWS */}
      <aside
        aria-label="Appointments Navigation"
        className={`fixed top-0 bottom-0 left-0 z-30 flex h-dvh w-[245px] flex-none flex-col border-r border-[#252c2a]/10 bg-[#eee7da] px-4 py-5 transition-transform duration-200 md:sticky md:h-screen md:translate-x-0 ${
          sidebarOpen ? 'translate-x-0 shadow-2xl' : '-translate-x-full'
        }`}
      >
        <button
          type="button"
          onClick={() => {
            setActiveView('live-voice');
            setSidebarOpen(false);
          }}
          className="flex items-center gap-2.5 px-2 pb-6 text-left"
        >
          <span className="grid h-8 w-8 shrink-0 place-items-center rounded-[10px] border border-[#405b48]/15 bg-[#dfe8dc] text-[#405b48]">
            <svg
              width="18"
              height="18"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="2"
              strokeLinecap="round"
              strokeLinejoin="round"
            >
              <path d="M2 10v4" />
              <path d="M6 6v12" />
              <path d="M10 3v18" />
              <path d="M14 8v8" />
              <path d="M18 5v14" />
              <path d="M22 10v4" />
            </svg>
          </span>
          <span>
            <span className="block font-serif text-[18px] leading-tight font-bold tracking-tight text-[#252c2a]">
              Socho Bolo Pao
            </span>
            <span className="mt-0.5 block font-mono text-[9px] tracking-[0.13em] text-[#77796f] uppercase">
              VOICE APPOINTMENTS
            </span>
          </span>
        </button>

        <div className="px-2.5 pt-2 pb-1.5 font-mono text-[9.5px] tracking-[0.16em] text-[#8f897c] uppercase">
          APPOINTMENTS
        </div>
        <nav className="grid gap-1.5">
          <button
            type="button"
            onClick={() => navigateView('live-voice')}
            className={`flex w-full items-center justify-between gap-2.5 rounded-[9px] px-3 py-2.5 text-left text-[13.5px] transition-colors ${
              activeView === 'live-voice'
                ? 'bg-[#dfe8dc] font-semibold text-[#2c4735]'
                : 'font-medium text-[#5c635b] hover:bg-[#e6dfd2] hover:text-[#252c2a]'
            }`}
          >
            <span className="flex items-center gap-2.5">
              <Mic className="h-4 w-4" />
              <span>Live Voice Call</span>
            </span>
            {isConnected && (
              <span className="rounded-full bg-[#c59557]/25 px-2 py-0.5 font-mono text-[10px] font-medium text-[#8b5b22]">
                LIVE
              </span>
            )}
          </button>

          <button
            type="button"
            onClick={() => navigateView('chat')}
            className={`flex w-full items-center justify-between gap-2.5 rounded-[9px] px-3 py-2.5 text-left text-[13.5px] transition-colors ${
              activeView === 'chat'
                ? 'bg-[#dfe8dc] font-semibold text-[#2c4735]'
                : 'font-medium text-[#5c635b] hover:bg-[#e6dfd2] hover:text-[#252c2a]'
            }`}
          >
            <span className="flex items-center gap-2.5">
              <MessageSquare className="h-4 w-4" />
              <span>Live Conversation</span>
            </span>
            {messages.length > 0 && (
              <span className="rounded-full bg-[#405b48]/15 px-2 py-0.5 font-mono text-[10px] font-medium text-[#405b48]">
                {messages.length}
              </span>
            )}
          </button>

          <button
            type="button"
            onClick={() => navigateView('calendar')}
            className={`flex w-full items-center justify-between gap-2.5 rounded-[9px] px-3 py-2.5 text-left text-[13.5px] transition-colors ${
              activeView === 'calendar'
                ? 'bg-[#dfe8dc] font-semibold text-[#2c4735]'
                : 'font-medium text-[#5c635b] hover:bg-[#e6dfd2] hover:text-[#252c2a]'
            }`}
          >
            <span className="flex items-center gap-2.5">
              <Calendar className="h-4 w-4" />
              <span>Calendar &amp; Bookings</span>
            </span>
            <span className="rounded-full bg-[#405b48]/15 px-2 py-0.5 font-mono text-[10px] font-medium text-[#405b48]">
              {upcomingCount}
            </span>
          </button>
        </nav>

        <div className="mt-auto grid gap-3 pt-4">
          <div className="rounded-[11px] border border-[#d9cfbd] bg-[#e6dfd1] p-3.5">
            <small className="block font-mono text-[9px] tracking-[0.13em] text-[#84735e] uppercase">
              SPEAK NATURALLY
            </small>
            <strong className="mt-1.5 mb-1 block font-serif text-base font-semibold text-[#252c2a]">
              English or Hindi.
            </strong>
            <p className="text-[11.5px] leading-relaxed text-[#6b675c]">
              Ask Ava to book, move, or check clinic timings anytime.
            </p>
          </div>

          <Link
            href="/"
            onClick={() => {
              if (isConnected) end();
            }}
            className="inline-flex w-fit items-center gap-1.5 rounded-[7px] px-1.5 py-1 text-xs font-medium text-[#77796f] transition-colors hover:bg-[#252c2a]/5 hover:text-[#252c2a]"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            <span>Back to Landing</span>
          </Link>

          <div className="flex items-center gap-2.5 border-t border-[#252c2a]/10 px-1.5 pt-3">
            <span className="grid h-8 w-8 shrink-0 place-items-center rounded-full bg-[#405b48] font-serif text-sm font-semibold text-[#fffdf8]">
              S
            </span>
            <div>
              <b className="block text-[12.5px] font-semibold text-[#252c2a]">Patient Desk</b>
              <small className="block font-mono text-[10px] text-[#77796f]">Voice Reception</small>
            </div>
          </div>
        </div>
      </aside>

      {/* MAIN COLUMN */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-20 flex h-16 items-center justify-between gap-3 border-b border-[#252c2a]/10 bg-[#fbf8f1]/90 px-4 backdrop-blur-md sm:px-8">
          <div className="flex min-w-0 items-center gap-2.5">
            <button
              type="button"
              onClick={() => setSidebarOpen(true)}
              aria-label="Open navigation menu"
              className="grid h-9 w-9 place-items-center rounded-[9px] border border-[#252c2a]/10 bg-[#fffdf8] text-[#555e57] md:hidden"
            >
              <Menu className="h-4 w-4" />
            </button>
            <span className="truncate font-mono text-[11px] text-[#77796f]">
              {activeView === 'live-voice'
                ? 'appointments / live-voice'
                : activeView === 'chat'
                  ? 'appointments / live-conversation'
                  : 'appointments / calendar-bookings'}
            </span>
          </div>

          <div className="flex items-center gap-2.5">
            <div
              aria-live="polite"
              className="inline-flex items-center gap-2 rounded-full border border-[#252c2a]/10 bg-[#fffdf8] px-3.5 py-1.5 font-mono text-[11px] text-[#77796f]"
            >
              <span
                className={`h-2 w-2 rounded-full ${
                  statusMode === 'listening'
                    ? 'bg-[#405b48]'
                    : statusMode === 'connecting'
                      ? 'animate-pulse-dot bg-[#c59557]'
                      : statusMode === 'thinking'
                        ? 'animate-pulse-dot bg-[#ad7558]'
                        : statusMode === 'speaking'
                          ? 'bg-[#c59557] shadow-[0_0_0_4px_rgba(197,149,87,0.24)]'
                          : 'bg-[#a4a69d]'
                }`}
              />
              <span>{statusText}</span>
            </div>
          </div>
        </header>

        <main className="mx-auto w-full max-w-[1180px] px-4 pt-8 pb-16 sm:px-8">
          {/* VIEW 1: LIVE VOICE CALL — MIC GOES UP, ANIMATION BELOW MIC, CAPTIONS BELOW THAT */}
          {activeView === 'live-voice' &&
            (() => {
              const isActiveSession = isConnected || starting;
              const micHintText = !isActiveSession
                ? 'Click mic to speak'
                : starting || !agent.isConnected
                  ? 'Connecting...'
                  : agent.state === 'speaking'
                    ? 'Ava is speaking · Click mic to stop'
                    : !micToggle.enabled
                      ? 'Mic muted · Click mic to stop'
                      : 'Listening · Click mic to stop';

              return (
                <div
                  onClick={() => {
                    if (!isActiveSession) {
                      void startVoiceCall();
                    }
                  }}
                  className={`mx-auto flex min-h-[calc(100vh-150px)] w-full max-w-[780px] flex-col items-center transition-[padding] duration-300 ease-out ${
                    isActiveSession
                      ? 'cursor-default justify-start pt-[clamp(20px,4.5vh,44px)]'
                      : 'cursor-pointer justify-center pt-0'
                  }`}
                >
                  {contextBanner && (
                    <div
                      onClick={(e) => e.stopPropagation()}
                      className="mb-6 flex w-full max-w-[640px] items-center justify-between gap-3 rounded-xl border border-[#405b48]/25 bg-[#dfe8dc] px-4 py-3"
                    >
                      <div className="flex min-w-0 items-center gap-2.5">
                        <Calendar className="h-4 w-4 shrink-0 text-[#405b48]" />
                        <div className="min-w-0">
                          <small className="block font-mono text-[9.5px] tracking-[0.1em] text-[#405b48] uppercase">
                            {contextBanner.eyebrow}
                          </small>
                          <strong className="block truncate text-[13.5px] text-[#252c2a]">
                            {contextBanner.title}
                          </strong>
                        </div>
                      </div>
                      <button
                        type="button"
                        onClick={() => setContextBanner(null)}
                        className="rounded-[9px] border border-[#252c2a]/10 bg-[#fffdf8] px-2.5 py-1 text-xs font-medium text-[#252c2a] hover:bg-[#f5f0e7]"
                      >
                        Dismiss
                      </button>
                    </div>
                  )}

                  {/* 1. BIG MIC (Starts centered; glides UP and scales smoothly when active) */}
                  {(inlineCards.slotsOffered ||
                    inlineCards.latestBooking ||
                    inlineCards.callbackRequested ||
                    handoffInfo.count > 0) && (
                    <div
                      onClick={(e) => e.stopPropagation()}
                      className="mb-5 grid w-full max-w-[640px] gap-2.5"
                    >
                      {inlineCards.slotsOffered && (
                        <div className="rounded-xl border border-[#405b48]/20 bg-[#fffdf8] px-4 py-3 text-left">
                          <div className="font-mono text-[10px] tracking-[0.1em] text-[#405b48] uppercase">
                            Open Slots · {inlineCards.slotsOffered.date}
                          </div>
                          <div className="mt-2 flex flex-wrap gap-1.5">
                            {inlineCards.slotsOffered.slots.map((slot) => (
                              <span
                                key={slot}
                                className="rounded-full border border-[#405b48]/25 bg-[#dfe8dc] px-2.5 py-1 font-mono text-[11px] font-medium text-[#2c4735]"
                              >
                                {slot}
                              </span>
                            ))}
                          </div>
                        </div>
                      )}
                      {inlineCards.latestBooking && (
                        <div className="rounded-xl border border-[#405b48]/25 bg-[#dfe8dc]/60 px-4 py-3 text-left">
                          <div className="font-mono text-[10px] tracking-[0.1em] text-[#405b48] uppercase">
                            Latest Booking · {inlineCards.latestBooking.status}
                          </div>
                          <div className="mt-1 text-[13px] font-semibold text-[#252c2a]">
                            {inlineCards.latestBooking.service} — {inlineCards.latestBooking.date}{' '}
                            {inlineCards.latestBooking.time}
                          </div>
                        </div>
                      )}
                      {(inlineCards.callbackRequested || handoffInfo.count > 0) && (
                        <div className="rounded-xl border border-[#c59557]/30 bg-[#fffdf8] px-4 py-3 text-left">
                          <div className="font-mono text-[10px] tracking-[0.1em] text-[#8b5b22] uppercase">
                            Human Handoff Queue ({handoffInfo.count || 1}) ·{' '}
                            {handoffInfo.humanAgentOnline ? 'Online' : 'Offline Fallback'}
                          </div>
                          <div className="mt-1 text-[12.5px] text-[#555e57]">
                            {inlineCards.callbackRequested?.summary ||
                              handoffInfo.fallbackMessage ||
                              'Callback ticket queued for follow-up.'}
                          </div>
                        </div>
                      )}
                    </div>
                  )}
                  <div className="flex flex-col items-center gap-3.5 transition-transform duration-300 ease-out">
                    <button
                      type="button"
                      disabled={starting}
                      onClick={(e) => {
                        e.stopPropagation();
                        void handleToggleCall();
                      }}
                      aria-label="Click microphone to start or stop speaking"
                      className={`grid place-items-center rounded-full transition-all duration-300 ease-out disabled:opacity-75 ${
                        isActiveSession
                          ? 'h-[78px] w-[78px] border border-[#405b48] bg-[#405b48] text-[#fffdf8] shadow-[0_10px_26px_rgba(64,91,72,0.22)] hover:bg-[#324a39]'
                          : 'h-[124px] w-[124px] border border-[#405b48]/25 bg-[#dfe8dc] text-[#405b48] shadow-[0_16px_40px_rgba(67,52,35,0.11)] hover:scale-[1.035] hover:bg-[#d3e0cf]'
                      }`}
                    >
                      <Mic
                        className={isActiveSession ? 'h-[30px] w-[30px]' : 'h-[46px] w-[46px]'}
                      />
                    </button>
                    <span className="font-mono text-[11px] tracking-[0.12em] text-[#77796f] uppercase">
                      {micHintText}
                    </span>
                  </div>

                  {/* 2. ANIMATION BELOW MIC + 3. UNBOXED LIVE CAPTIONS BELOW ANIMATION */}
                  {isActiveSession && (
                    <div
                      onClick={(e) => e.stopPropagation()}
                      className="mt-6 flex w-full flex-col items-center"
                    >
                      <SignatureWaveform micEnabled={micToggle.enabled} />

                      <div className="mt-3.5 flex flex-wrap items-center justify-center gap-2">
                        <button
                          type="button"
                          onClick={() => micToggle.toggle()}
                          disabled={!isConnected || micToggle.pending}
                          className={`inline-flex items-center gap-1.5 rounded-[9px] border px-3 py-1.5 text-xs font-medium transition-colors disabled:opacity-50 ${
                            !micToggle.enabled
                              ? 'border-[#ad7558]/35 bg-[#f2e0d3] text-[#844c33]'
                              : 'border-[#252c2a]/10 bg-[#fffdf8] text-[#252c2a] hover:bg-[#f5f0e7]'
                          }`}
                        >
                          {micToggle.enabled ? (
                            <Mic className="h-3.5 w-3.5" />
                          ) : (
                            <MicOff className="h-3.5 w-3.5" />
                          )}
                          <span>{micToggle.enabled ? 'Mute Mic' : 'Unmute Mic'}</span>
                        </button>

                        {audioDevices.length > 0 && (
                          <select
                            aria-label="Select Microphone"
                            value={activeDeviceId}
                            onChange={(e) => setActiveMediaDevice(e.target.value)}
                            className="max-w-[200px] truncate rounded-[9px] border border-[#252c2a]/10 bg-[#fffefa] px-2.5 py-1.5 text-xs text-[#252c2a] focus:border-[#889e86] focus:outline-none"
                          >
                            {audioDevices.map((d) => (
                              <option key={d.deviceId} value={d.deviceId}>
                                {d.label || `Mic ${d.deviceId.slice(0, 6)}`}
                              </option>
                            ))}
                          </select>
                        )}

                        <StartAudioFallback />

                        {isConnected && (
                          <button
                            type="button"
                            onClick={() => setEmailInputOpen((v) => !v)}
                            className={`inline-flex items-center gap-1.5 rounded-[9px] border px-3 py-1.5 text-xs font-medium transition-colors ${
                              emailInputOpen
                                ? 'border-[#405b48]/35 bg-[#dfe8dc] text-[#2c4735]'
                                : 'border-[#252c2a]/10 bg-[#fffdf8] text-[#252c2a] hover:bg-[#f5f0e7]'
                            }`}
                          >
                            <span>Type Name / Email</span>
                          </button>
                        )}
                      </div>

                      {isConnected &&
                        (emailInputOpen ||
                          groupedCaptions.some(
                            (c) =>
                              !c.isCaller &&
                              /\b(email|calendar invite|type it|gmail)\b/i.test(c.text)
                          )) && (
                          <form
                            onSubmit={async (e) => {
                              e.preventDefault();
                              const nameVal = typedName.trim();
                              const emailVal = typedEmail.trim();
                              if ((!nameVal && !emailVal) || sendingEmail) return;
                              const parts: string[] = [];
                              if (nameVal) parts.push(`My name is ${nameVal}`);
                              if (emailVal) parts.push(`my email is ${emailVal}`);
                              const payload =
                                parts.length === 2
                                  ? `${parts[0]} and ${parts[1]}.`
                                  : `${parts[0].charAt(0).toUpperCase()}${parts[0].slice(1)}.`;
                              setSendingEmail(true);
                              try {
                                await send(payload);
                                setTypedName('');
                                setTypedEmail('');
                                setEmailInputOpen(false);
                                toast(`Sent to Ava: ${payload}`);
                              } catch {
                                toast.error('Could not send details to Ava.');
                              } finally {
                                setSendingEmail(false);
                              }
                            }}
                            className="mt-3 flex w-full max-w-[540px] flex-wrap items-center gap-2 rounded-xl border border-[#252c2a]/12 bg-[#fffdf8] px-3 py-2 shadow-[0_2px_10px_rgba(65,50,32,0.05)]"
                          >
                            <input
                              type="text"
                              value={typedName}
                              onChange={(e) => setTypedName(e.target.value)}
                              placeholder="Name (optional)"
                              className="w-[140px] min-w-0 bg-transparent text-xs text-[#252c2a] placeholder:text-[#77796f] focus:outline-none sm:border-r sm:border-[#252c2a]/10 sm:pr-2"
                            />
                            <input
                              type="email"
                              value={typedEmail}
                              onChange={(e) => setTypedEmail(e.target.value)}
                              placeholder="Email (e.g. name@gmail.com)"
                              className="min-w-[180px] flex-1 bg-transparent text-xs text-[#252c2a] placeholder:text-[#77796f] focus:outline-none"
                            />
                            <button
                              type="submit"
                              disabled={(!typedName.trim() && !typedEmail.trim()) || sendingEmail}
                              className="shrink-0 rounded-[8px] bg-[#405b48] px-3 py-1.5 text-xs font-semibold text-[#fffdf8] transition-colors hover:bg-[#324a39] disabled:opacity-45"
                            >
                              {sendingEmail ? 'Sending...' : 'Send'}
                            </button>
                          </form>
                        )}

                      {/* Unboxed Live Captions Directly Below the Animation */}
                      <div
                        aria-live="polite"
                        className={`mt-[26px] flex w-full max-w-[640px] flex-col gap-3.5 ${
                          groupedCaptions.length > 0
                            ? 'border-t border-[#252c2a]/10 pt-[18px]'
                            : 'pt-0'
                        }`}
                      >
                        {groupedCaptions.map((item) => (
                          <div key={item.id} className="flex flex-col gap-0.5">
                            <span
                              className={`font-mono text-[10px] tracking-[0.1em] uppercase ${
                                item.isCaller ? 'text-[#77796f]' : 'text-[#405b48]'
                              }`}
                            >
                              {item.isCaller ? 'YOU' : 'AVA'}
                            </span>
                            <div
                              className={
                                item.isCaller
                                  ? 'text-[16px] leading-[1.55] text-[#252c2a]'
                                  : 'font-serif text-[18px] leading-[1.48] text-[#252c2a]'
                              }
                            >
                              {item.text}
                            </div>
                          </div>
                        ))}
                        <div ref={transcriptEndRef} />
                      </div>
                    </div>
                  )}
                </div>
              );
            })()}

          {/* VIEW 2: LIVE CONVERSATION (DEDICATED RAG CHAT PAGE) */}
          {activeView === 'chat' && (
            <div className="mx-auto max-w-[860px]">
              <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
                <div>
                  <div className="font-mono text-[10px] tracking-[0.16em] text-[#8f7455] uppercase">
                    VOICE MEMORY &amp; RAG
                  </div>
                  <h1 className="my-1.5 font-serif text-3xl font-semibold tracking-tight text-[#252c2a] sm:text-4xl">
                    Live Conversation.
                  </h1>
                  <p className="text-[13.5px] text-[#77796f]">
                    Ask questions grounded in your saved voice calls, upcoming bookings, and clinic
                    knowledge base.
                  </p>
                </div>

                <div className="flex flex-wrap items-center gap-2">
                  <span className="rounded-full border border-[#405b48]/20 bg-[#dfe8dc] px-3 py-1.5 font-mono text-[10.5px] font-semibold text-[#405b48]">
                    {storedCalls.length} Saved Voice Call{storedCalls.length === 1 ? '' : 's'}
                  </span>
                  <button
                    type="button"
                    onClick={() => navigateView('live-voice')}
                    className="inline-flex items-center gap-2 rounded-[9px] bg-[#405b48] px-4 py-2 text-[13px] font-semibold text-[#fffdf8] transition-colors hover:bg-[#324a39]"
                  >
                    <Mic className="h-4 w-4" />
                    <span>{isConnected ? 'Back to Live Call' : 'Talk to Ava'}</span>
                  </button>
                </div>
              </div>

              {storedCalls.length > 0 && (
                <div className="mb-4 grid grid-cols-1 gap-2.5 sm:grid-cols-2">
                  {storedCalls.slice(0, 4).map((call) => {
                    const parsedStart = call.started_at ? new Date(call.started_at) : null;
                    const timePart =
                      parsedStart && !Number.isNaN(parsedStart.getTime())
                        ? parsedStart.toLocaleTimeString('en-US', {
                            hour: 'numeric',
                            minute: '2-digit',
                            hour12: true,
                          })
                        : '';
                    const dateLabel = call.started_at
                      ? `${call.started_at.slice(0, 10)}${timePart ? ` · ${timePart}` : ''}`
                      : 'Recent';
                    const mins = Math.floor((call.duration_seconds || 0) / 60);
                    const secs = (call.duration_seconds || 0) % 60;
                    const firstLine =
                      call.summary.split('\n').find((l) => l.trim().length > 0) ||
                      'Voice call transcript saved';
                    return (
                      <button
                        key={call.session_id}
                        type="button"
                        disabled={ragLoading}
                        onClick={() =>
                          void handleAskRagChat(
                            `What did we discuss in my voice call on ${dateLabel}?`
                          )
                        }
                        className="rounded-[12px] border border-[#252c2a]/10 bg-[#fffdf8] px-3.5 py-2.5 text-left shadow-[0_2px_8px_rgba(65,50,32,0.03)] transition-colors hover:border-[#405b48]/35 hover:bg-[#f5f0e7] disabled:opacity-60"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-mono text-[10px] font-semibold tracking-[0.06em] text-[#405b48] uppercase">
                            Voice Call · {dateLabel}
                          </span>
                          <span className="font-mono text-[10px] text-[#77796f]">
                            {mins}m {secs}s
                          </span>
                        </div>
                        <p className="mt-1 truncate text-[12.5px] text-[#252c2a]">{firstLine}</p>
                      </button>
                    );
                  })}
                </div>
              )}

              <article className="rounded-[14px] border border-[#252c2a]/10 bg-[#fffdf8] p-5 shadow-[0_3px_12px_rgba(65,50,32,0.045)]">
                <div className="mb-3.5 flex items-center justify-between gap-2">
                  <h2 className="font-serif text-[19px] font-semibold text-[#252c2a]">
                    Conversation Feed
                  </h2>
                  <div className="flex items-center gap-2">
                    {isConnected && (
                      <span className="rounded-full border border-[#405b48]/25 bg-[#dfe8dc] px-2.5 py-1 font-mono text-[10px] tracking-[0.05em] text-[#405b48] uppercase">
                        Live Call Context Active
                      </span>
                    )}
                    <span className="rounded-full border border-[#252c2a]/10 bg-[#f5f0e7] px-2.5 py-1 font-mono text-[10px] tracking-[0.05em] text-[#77796f] uppercase">
                      Grounded RAG
                    </span>
                  </div>
                </div>

                <div
                  aria-live="polite"
                  className="mb-4 flex max-h-[390px] min-h-[210px] flex-col gap-3.5 overflow-y-auto pr-1"
                >
                  {ragMessages.length === 0 ? (
                    <div className="flex flex-col items-start gap-1.5">
                      <span className="font-mono text-[10px] text-[#77796f]">AVA · RAG</span>
                      <div className="max-w-[88%] rounded-xl border border-[#405b48]/15 bg-[#dfe8dc] px-4 py-3 text-[13.5px] leading-relaxed text-[#252c2a]">
                        Namaste! Ask me anything about your past voice calls with Ava, your upcoming
                        appointments, or clinic hours and services. Every answer cites the exact
                        source it came from.
                      </div>
                    </div>
                  ) : (
                    ragMessages.map((msg) => {
                      const isUser = msg.role === 'user';
                      return (
                        <div
                          key={msg.id}
                          className={`flex flex-col gap-1.5 ${
                            isUser ? 'items-end' : 'items-start'
                          }`}
                        >
                          <span className="font-mono text-[10px] text-[#77796f]">
                            {isUser ? 'YOU' : 'AVA · RAG'}
                          </span>
                          <div
                            className={`max-w-[88%] rounded-xl border px-4 py-3 text-[13.5px] leading-relaxed whitespace-pre-line text-[#252c2a] ${
                              isUser
                                ? 'border-[#ad7558]/20 bg-[#f2e0d3]'
                                : 'border-[#405b48]/15 bg-[#dfe8dc]'
                            }`}
                          >
                            {msg.text}
                          </div>
                          {!isUser && msg.sources && msg.sources.length > 0 && (
                            <div className="flex max-w-[88%] flex-wrap gap-1.5 pt-0.5">
                              {msg.sources.map((src, idx) => (
                                <span
                                  key={`${msg.id}-src-${idx}`}
                                  title={src.excerpt}
                                  className={`rounded-full border px-2.5 py-0.5 font-mono text-[10px] ${
                                    src.kind === 'call'
                                      ? 'border-[#405b48]/25 bg-[#dfe8dc]/60 text-[#324a39]'
                                      : src.kind === 'booking'
                                        ? 'border-[#ad7558]/25 bg-[#f2e0d3]/70 text-[#7c462e]'
                                        : 'border-[#252c2a]/10 bg-[#f5f0e7] text-[#8f7455]'
                                  }`}
                                >
                                  {src.label}
                                </span>
                              ))}
                            </div>
                          )}
                        </div>
                      );
                    })
                  )}
                  {ragLoading && (
                    <div className="flex flex-col items-start gap-1.5">
                      <span className="font-mono text-[10px] text-[#77796f]">AVA · RAG</span>
                      <div className="rounded-xl border border-[#405b48]/15 bg-[#dfe8dc] px-4 py-2.5 font-mono text-[12px] text-[#405b48]">
                        Searching voice calls, bookings, and clinic records...
                      </div>
                    </div>
                  )}
                </div>

                {/* Quick-Try RAG Prompts */}
                <div className="mb-2 font-mono text-[10px] tracking-[0.1em] text-[#77796f] uppercase">
                  Ask About Calls, Bookings, or Clinic Info
                </div>
                <div className="mb-3.5 grid grid-cols-1 gap-2 md:grid-cols-2">
                  {CHAT_QUICK_PROMPTS.map((item) => (
                    <button
                      key={item.q}
                      type="button"
                      disabled={ragLoading}
                      onClick={() => void handleAskRagChat(item.q)}
                      className="rounded-[10px] border border-[#252c2a]/10 bg-[#f5f0e7] px-3 py-2.5 text-left transition-colors hover:border-[#405b48]/35 hover:bg-[#efe7d8] disabled:opacity-60"
                    >
                      <span className="block text-[12.5px] font-semibold text-[#252c2a]">
                        &ldquo;{item.q}&rdquo;
                      </span>
                      <span className="mt-0.5 block font-mono text-[10px] text-[#405b48]">
                        {item.sub}
                      </span>
                    </button>
                  ))}
                </div>

                {/* RAG Query Input */}
                <form
                  onSubmit={(e) => {
                    e.preventDefault();
                    void handleAskRagChat();
                  }}
                  className="flex gap-2"
                >
                  <input
                    type="text"
                    value={ragQuery}
                    onChange={(e) => setRagQuery(e.target.value)}
                    placeholder="Ask about a past voice call, booking, or clinic info..."
                    autoComplete="off"
                    className="min-w-0 flex-1 rounded-[9px] border border-[#252c2a]/10 bg-[#fffefa] px-3 py-2 text-[13px] text-[#252c2a] focus:border-[#889e86] focus:outline-none"
                  />
                  <button
                    type="submit"
                    disabled={ragLoading || !ragQuery.trim()}
                    className="rounded-[9px] bg-[#405b48] px-4 py-2 text-[13px] font-semibold text-[#fffdf8] transition-colors hover:bg-[#324a39] disabled:opacity-55"
                  >
                    {ragLoading ? 'Asking...' : 'Ask'}
                  </button>
                </form>
              </article>
            </div>
          )}

          {/* VIEW 2: CALENDAR & BOOKINGS */}
          {activeView === 'calendar' && (
            <div>
              <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
                <div>
                  <div className="font-mono text-[10px] tracking-[0.16em] text-[#8f7455] uppercase">
                    YOUR SCHEDULE
                  </div>
                  <h1 className="my-1.5 font-serif text-3xl font-semibold tracking-tight text-[#252c2a] sm:text-4xl">
                    Calendar &amp; Bookings.
                  </h1>
                  <p className="text-[13.5px] text-[#77796f]">
                    See who you&apos;re booked with, save invites, or reschedule with Ava in one
                    tap.
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() => setAddModalOpen(true)}
                  className="inline-flex items-center gap-2 rounded-[9px] bg-[#405b48] px-4 py-2.5 text-[13px] font-semibold text-[#fffdf8] hover:bg-[#324a39]"
                >
                  <Plus className="h-4 w-4" />
                  <span>Add Booking</span>
                </button>
              </div>

              {/* Monthly Calendar */}
              {storedCalls.length > 0 && (
                <div className="mb-4 grid grid-cols-1 gap-2.5 sm:grid-cols-2">
                  {storedCalls.slice(0, 4).map((call) => {
                    const parsedStart = call.started_at ? new Date(call.started_at) : null;
                    const timePart =
                      parsedStart && !Number.isNaN(parsedStart.getTime())
                        ? parsedStart.toLocaleTimeString('en-US', {
                            hour: 'numeric',
                            minute: '2-digit',
                            hour12: true,
                          })
                        : '';
                    const dateLabel = call.started_at
                      ? `${call.started_at.slice(0, 10)}${timePart ? ` · ${timePart}` : ''}`
                      : 'Recent';
                    const mins = Math.floor((call.duration_seconds || 0) / 60);
                    const secs = (call.duration_seconds || 0) % 60;
                    const firstLine =
                      call.summary.split('\n').find((l) => l.trim().length > 0) ||
                      'Voice call transcript saved';
                    return (
                      <button
                        key={call.session_id}
                        type="button"
                        disabled={ragLoading}
                        onClick={() =>
                          void handleAskRagChat(
                            `What did we discuss in my voice call on ${dateLabel}?`
                          )
                        }
                        className="rounded-[12px] border border-[#252c2a]/10 bg-[#fffdf8] px-3.5 py-2.5 text-left shadow-[0_2px_8px_rgba(65,50,32,0.03)] transition-colors hover:border-[#405b48]/35 hover:bg-[#f5f0e7] disabled:opacity-60"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-mono text-[10px] font-semibold tracking-[0.06em] text-[#405b48] uppercase">
                            Voice Call · {dateLabel}
                          </span>
                          <span className="font-mono text-[10px] text-[#77796f]">
                            {mins}m {secs}s
                          </span>
                        </div>
                        <p className="mt-1 truncate text-[12.5px] text-[#252c2a]">{firstLine}</p>
                      </button>
                    );
                  })}
                </div>
              )}

              <article className="rounded-[14px] border border-[#252c2a]/10 bg-[#fffdf8] p-5 shadow-[0_3px_12px_rgba(65,50,32,0.045)]">
                <div className="mb-3.5 flex items-center justify-between gap-2">
                  <h2 className="font-serif text-[19px] font-semibold text-[#252c2a]">
                    {calMonth.toLocaleDateString(undefined, { month: 'long', year: 'numeric' })}
                  </h2>
                  <div className="flex items-center gap-1.5">
                    <button
                      type="button"
                      aria-label="Previous month"
                      onClick={() =>
                        setCalMonth((d) => new Date(d.getFullYear(), d.getMonth() - 1, 1))
                      }
                      className="rounded-[9px] border border-[#252c2a]/10 bg-[#fffdf8] p-2 hover:bg-[#f5f0e7]"
                    >
                      <ChevronLeft className="h-3.5 w-3.5" />
                    </button>
                    <button
                      type="button"
                      aria-label="Next month"
                      onClick={() =>
                        setCalMonth((d) => new Date(d.getFullYear(), d.getMonth() + 1, 1))
                      }
                      className="rounded-[9px] border border-[#252c2a]/10 bg-[#fffdf8] p-2 hover:bg-[#f5f0e7]"
                    >
                      <ChevronRight className="h-3.5 w-3.5" />
                    </button>
                  </div>
                </div>

                <div className="grid grid-cols-7 gap-1.5">
                  {['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'].map((d) => (
                    <div
                      key={d}
                      className="py-1.5 text-center font-mono text-[10px] text-[#77796f]"
                    >
                      {d}
                    </div>
                  ))}
                  {calCells.map((cell) => {
                    const isSelected = cell.iso === selectedDateIso;
                    return (
                      <button
                        key={cell.iso}
                        type="button"
                        onClick={() =>
                          setSelectedDateIso((prev) => (prev === cell.iso ? null : cell.iso))
                        }
                        className={`flex min-h-[58px] w-full flex-col items-start gap-1 rounded-lg border p-1.5 text-left font-mono text-[11px] transition-colors sm:min-h-[72px] ${
                          isSelected
                            ? 'border-[#405b48] shadow-[0_0_0_2px_rgba(64,91,72,0.2)]'
                            : 'border-[#252c2a]/10'
                        } ${cell.isMuted ? 'bg-[#f5f0e7] opacity-45' : 'bg-[#fffefa] hover:bg-[#f5f0e7]'}`}
                      >
                        <span>{cell.day}</span>
                        {cell.dayBookings
                          .filter((b) => b.status !== 'Cancelled')
                          .slice(0, 2)
                          .map((b) => (
                            <span
                              key={b.id}
                              className={`block w-full truncate rounded px-1 py-0.5 text-[9px] ${
                                b.status === 'Rescheduled'
                                  ? 'bg-[#e0e8e9] text-[#416068]'
                                  : 'bg-[#dfe8dc] text-[#405b48]'
                              }`}
                            >
                              {b.time} {shortProviderName(b.provider)}
                            </span>
                          ))}
                      </button>
                    );
                  })}
                </div>
              </article>

              {/* Appointments List */}
              <article className="mt-5 rounded-[14px] border border-[#252c2a]/10 bg-[#fffdf8] p-5 shadow-[0_3px_12px_rgba(65,50,32,0.045)]">
                {(() => {
                  const activeBookings = visibleBookings.filter((b) => b.status !== 'Cancelled');
                  const cancelledBookings = visibleBookings.filter((b) => b.status === 'Cancelled');
                  const displayedBookings =
                    appointmentsTab === 'active' ? activeBookings : cancelledBookings;

                  return (
                    <>
                      <div className="mb-3.5 flex flex-wrap items-center justify-between gap-2">
                        <div className="flex flex-wrap items-center gap-2">
                          <button
                            type="button"
                            onClick={() => setAppointmentsTab('active')}
                            className={`inline-flex items-center gap-2 rounded-[10px] px-3.5 py-2 font-serif text-[17px] font-semibold transition-colors ${
                              appointmentsTab === 'active'
                                ? 'bg-[#dfe8dc] text-[#324a39]'
                                : 'bg-transparent text-[#77796f] hover:bg-[#f5f0e7] hover:text-[#252c2a]'
                            }`}
                          >
                            <span>Your Appointments</span>
                            <span className="rounded-full bg-[#fffdf8]/80 px-2 py-0.5 font-mono text-[10px] text-[#405b48] uppercase">
                              {activeBookings.length}
                            </span>
                          </button>
                          <button
                            type="button"
                            onClick={() => setAppointmentsTab('cancelled')}
                            className={`inline-flex items-center gap-2 rounded-[10px] px-3.5 py-2 font-serif text-[17px] font-semibold transition-colors ${
                              appointmentsTab === 'cancelled'
                                ? 'bg-[#f2e0d3] text-[#ad7558]'
                                : 'bg-transparent text-[#77796f] hover:bg-[#f5f0e7] hover:text-[#252c2a]'
                            }`}
                          >
                            <span>Cancelled Appointments</span>
                            <span className="rounded-full bg-[#fffdf8]/80 px-2 py-0.5 font-mono text-[10px] text-[#ad7558] uppercase">
                              {cancelledBookings.length}
                            </span>
                          </button>
                        </div>
                        {selectedDateIso && (
                          <span className="inline-flex items-center gap-2 rounded-full border border-[#405b48]/25 bg-[#dfe8dc] px-3 py-1 font-mono text-[11px] text-[#324a39]">
                            <span>Showing {formatFriendlyDate(selectedDateIso)}</span>
                            <span>·</span>
                            <button
                              type="button"
                              onClick={() => setSelectedDateIso(null)}
                              className="font-bold underline underline-offset-2"
                            >
                              Show all
                            </button>
                          </span>
                        )}
                      </div>

                      {displayedBookings.length === 0 ? (
                        <div className="py-8 text-center text-[13px] text-[#77796f]">
                          {appointmentsTab === 'cancelled'
                            ? selectedDateIso
                              ? `No cancelled appointments for ${formatFriendlyDate(selectedDateIso)}.`
                              : 'No cancelled appointments.'
                            : selectedDateIso
                              ? `No appointments scheduled for ${formatFriendlyDate(selectedDateIso)}.`
                              : 'No appointments yet. Start a voice call with Ava to book one.'}
                        </div>
                      ) : (
                        <div>
                          {displayedBookings.map((b, idx) => {
                            const isCancelled = b.status === 'Cancelled';
                            return (
                              <div
                                key={b.id}
                                className={`flex flex-wrap items-start justify-between gap-4 py-4 ${
                                  idx > 0 ? 'border-t border-[#252c2a]/10' : ''
                                } ${isCancelled ? 'opacity-80' : ''}`}
                              >
                                <div className="min-w-[240px] flex-1">
                                  <b className="block font-serif text-[17px] font-semibold text-[#252c2a]">
                                    {b.provider} — {b.service}
                                  </b>
                                  <div className="mt-1 font-mono text-[11.5px] text-[#252c2a]">
                                    {formatFriendlyDate(b.date)} · {b.time} · {b.id}
                                  </div>
                                  <div className="mt-0.5 text-[12.5px] text-[#77796f]">
                                    {b.note || 'Arrive 10 mins early'}
                                  </div>
                                  <div className="mt-2">
                                    <span
                                      className={`inline-flex rounded-full px-2.5 py-0.5 font-mono text-[10px] uppercase ${
                                        isCancelled
                                          ? 'bg-[#f2e0d3] text-[#ad7558]'
                                          : b.status === 'Rescheduled'
                                            ? 'bg-[#e0e8e9] text-[#416068]'
                                            : 'bg-[#dfe8dc] text-[#405b48]'
                                      }`}
                                    >
                                      {b.status}
                                    </span>
                                  </div>
                                </div>

                                <div className="flex flex-wrap items-center gap-2">
                                  {!isCancelled ? (
                                    <>
                                      <button
                                        type="button"
                                        onClick={() => handleManageWithAva(b)}
                                        className="rounded-[9px] border border-[#405b48]/25 bg-[#dfe8dc] px-3 py-1.5 text-xs font-semibold text-[#324a39] hover:bg-[#d2e0ce]"
                                      >
                                        Manage with Ava
                                      </button>
                                      <button
                                        type="button"
                                        onClick={() => downloadIcs(b)}
                                        className="rounded-[9px] border border-[#252c2a]/10 bg-[#fffdf8] px-3 py-1.5 text-xs font-medium text-[#252c2a] hover:bg-[#f5f0e7]"
                                      >
                                        Add to Calendar (.ics)
                                      </button>
                                      <button
                                        type="button"
                                        onClick={() => copyForWhatsApp(b)}
                                        className="rounded-[9px] border border-[#252c2a]/10 bg-[#fffdf8] px-3 py-1.5 text-xs font-medium text-[#252c2a] hover:bg-[#f5f0e7]"
                                      >
                                        Copy for WhatsApp
                                      </button>
                                      <button
                                        type="button"
                                        onClick={() => setRescheduleTarget(b)}
                                        className="rounded-[9px] border border-[#252c2a]/10 bg-[#fffdf8] px-3 py-1.5 text-xs font-medium text-[#252c2a] hover:bg-[#f5f0e7]"
                                      >
                                        Reschedule
                                      </button>
                                      <button
                                        type="button"
                                        onClick={async () => {
                                          const res = await fetch('/api/bookings', {
                                            method: 'DELETE',
                                            headers: { 'Content-Type': 'application/json' },
                                            body: JSON.stringify({ id: b.id }),
                                          }).catch(() => null);
                                          if (!res || !res.ok) {
                                            toast.error('Failed to cancel appointment.');
                                            return;
                                          }
                                          setBookings((prev) =>
                                            prev.map((x) =>
                                              x.id === b.id ? { ...x, status: 'Cancelled' } : x
                                            )
                                          );
                                          toast(`Cancelled appointment with ${b.provider}.`);
                                        }}
                                        className="rounded-[9px] border border-[#252c2a]/10 bg-[#fffdf8] px-3 py-1.5 text-xs font-medium text-[#252c2a] hover:bg-[#f5f0e7]"
                                      >
                                        Cancel
                                      </button>
                                    </>
                                  ) : (
                                    <button
                                      type="button"
                                      onClick={() => handleBookAgainWithAva(b)}
                                      className="rounded-[9px] border border-[#405b48]/25 bg-[#dfe8dc] px-3 py-1.5 text-xs font-semibold text-[#324a39] hover:bg-[#d2e0ce]"
                                    >
                                      Book Again with Ava
                                    </button>
                                  )}
                                </div>
                              </div>
                            );
                          })}
                        </div>
                      )}
                    </>
                  );
                })()}
              </article>

              {handoffTickets.length > 0 && (
                <article className="mt-5 rounded-[14px] border border-[#ad7558]/25 bg-[#fffdf8] p-5 shadow-[0_3px_12px_rgba(65,50,32,0.045)]">
                  <div className="mb-3.5 flex flex-wrap items-center justify-between gap-2">
                    <h2 className="font-serif text-[19px] font-semibold text-[#252c2a]">
                      Front-Desk Callback Queue
                    </h2>
                    <span className="rounded-full bg-[#f2e0d3] px-2.5 py-0.5 font-mono text-[10px] font-semibold text-[#7c462e] uppercase">
                      {handoffTickets.length} Ticket{handoffTickets.length === 1 ? '' : 's'}
                    </span>
                  </div>
                  <div className="grid gap-2.5">
                    {handoffTickets.slice(0, 5).map((ticket) => (
                      <div
                        key={ticket.id}
                        className="rounded-xl border border-[#252c2a]/10 bg-[#fbf8f1] p-3.5"
                      >
                        <div className="mb-1 flex flex-wrap items-center justify-between gap-2">
                          <span className="font-mono text-[10.5px] font-semibold text-[#7c462e] uppercase">
                            {ticket.priority} · {ticket.status}
                          </span>
                          <span className="font-mono text-[10px] text-[#77796f]">
                            {ticket.createdAt.slice(0, 10)}
                          </span>
                        </div>
                        <div className="text-[13.5px] font-semibold text-[#252c2a]">
                          {ticket.reason}
                        </div>
                        <p className="mt-0.5 text-[12.5px] text-[#555c54]">{ticket.summary}</p>
                        {ticket.callbackContact && (
                          <div className="mt-1.5 font-mono text-[11px] text-[#405b48]">
                            Contact: {ticket.callbackContact}
                          </div>
                        )}
                      </div>
                    ))}
                  </div>
                </article>
              )}
            </div>
          )}
        </main>
      </div>

      {/* Add Booking Modal */}
      {addModalOpen && (
        <div
          onClick={() => setAddModalOpen(false)}
          className="fixed inset-0 z-50 flex items-center justify-center bg-[#252c2a]/45 p-4 backdrop-blur-xs"
        >
          <div
            onClick={(e) => e.stopPropagation()}
            className="w-full max-w-[440px] rounded-[14px] border border-[#252c2a]/10 bg-[#fffdf8] p-5 shadow-xl"
          >
            <div className="mb-4 flex items-center justify-between">
              <h3 className="font-serif text-[21px] font-semibold">Add New Appointment</h3>
              <button
                type="button"
                aria-label="Close modal"
                onClick={() => setAddModalOpen(false)}
                className="rounded-[9px] border border-[#252c2a]/10 p-1.5 text-[#555e57] hover:bg-[#f5f0e7]"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <form
              className="grid gap-3"
              onSubmit={async (e) => {
                e.preventDefault();
                const fd = new FormData(e.currentTarget);
                const provider = String(fd.get('provider') || '').trim();
                const service = String(fd.get('service') || '').trim();
                const date = String(fd.get('date') || '').trim();
                const time = String(fd.get('time') || '').trim();
                const note = String(fd.get('note') || '').trim();
                const res = await fetch('/api/bookings', {
                  method: 'POST',
                  headers: { 'Content-Type': 'application/json' },
                  body: JSON.stringify({ provider, service, date, time, note }),
                }).catch(() => null);
                const data = res ? await res.json().catch(() => null) : null;
                if (!res || !res.ok || !data?.booking) {
                  toast.error(data?.error || 'Could not save appointment.');
                  return;
                }
                const newItem: BookingItem = { ...data.booking, note };
                setBookings((prev) => [newItem, ...prev]);
                setAddModalOpen(false);
                toast(`Appointment confirmed with ${provider}.`);
              }}
            >
              <label className="grid gap-1 text-xs font-semibold text-[#555c54]">
                Specialist
                <select
                  name="provider"
                  required
                  defaultValue={kbConfig.defaultProvider}
                  className="rounded-[9px] border border-[#252c2a]/10 bg-[#fffefa] px-3 py-2 text-[13px] font-normal text-[#252c2a]"
                >
                  {kbConfig.providers.map((p) => (
                    <option key={p.id} value={p.name}>
                      {p.name} ({p.role})
                    </option>
                  ))}
                </select>
              </label>
              <label className="grid gap-1 text-xs font-semibold text-[#555c54]">
                Visit Type
                <select
                  name="service"
                  required
                  defaultValue={kbConfig.defaultService}
                  className="rounded-[9px] border border-[#252c2a]/10 bg-[#fffefa] px-3 py-2 text-[13px] font-normal text-[#252c2a]"
                >
                  {kbConfig.services.map((s) => (
                    <option key={s.id} value={s.name}>
                      {s.name} ({s.duration_minutes} min)
                    </option>
                  ))}
                </select>
              </label>
              <label className="grid gap-1 text-xs font-semibold text-[#555c54]">
                Date
                <input
                  name="date"
                  type="date"
                  required
                  defaultValue={new Date(Date.now() + 86_400_000).toISOString().slice(0, 10)}
                  className="rounded-[9px] border border-[#252c2a]/10 bg-[#fffefa] px-3 py-2 text-[13px] font-normal text-[#252c2a]"
                />
              </label>
              <label className="grid gap-1 text-xs font-semibold text-[#555c54]">
                Time
                <input
                  name="time"
                  required
                  defaultValue="10:00 AM"
                  className="rounded-[9px] border border-[#252c2a]/10 bg-[#fffefa] px-3 py-2 text-[13px] font-normal text-[#252c2a]"
                />
              </label>
              <label className="grid gap-1 text-xs font-semibold text-[#555c54]">
                Visit Note
                <input
                  name="note"
                  placeholder="Optional visit note"
                  defaultValue=""
                  className="rounded-[9px] border border-[#252c2a]/10 bg-[#fffefa] px-3 py-2 text-[13px] font-normal text-[#252c2a]"
                />
              </label>
              <div className="mt-2 flex justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setAddModalOpen(false)}
                  className="rounded-[9px] border border-[#252c2a]/10 bg-[#fffdf8] px-3.5 py-2 text-xs font-medium"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="rounded-[9px] bg-[#405b48] px-4 py-2 text-xs font-semibold text-[#fffdf8] hover:bg-[#324a39]"
                >
                  Confirm Booking
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Reschedule Modal */}
      {rescheduleTarget && (
        <div
          onClick={() => setRescheduleTarget(null)}
          className="fixed inset-0 z-50 flex items-center justify-center bg-[#252c2a]/45 p-4 backdrop-blur-xs"
        >
          <div
            onClick={(e) => e.stopPropagation()}
            className="w-full max-w-[440px] rounded-[14px] border border-[#252c2a]/10 bg-[#fffdf8] p-5 shadow-xl"
          >
            <div className="mb-4 flex items-center justify-between">
              <h3 className="font-serif text-[21px] font-semibold">
                Reschedule {rescheduleTarget.provider}
              </h3>
              <button
                type="button"
                aria-label="Close modal"
                onClick={() => setRescheduleTarget(null)}
                className="rounded-[9px] border border-[#252c2a]/10 p-1.5 text-[#555e57] hover:bg-[#f5f0e7]"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <form
              className="grid gap-3"
              onSubmit={async (e) => {
                e.preventDefault();
                const fd = new FormData(e.currentTarget);
                const newDate = String(fd.get('date') || '');
                const newTime = String(fd.get('time') || '').trim();
                const res = await fetch('/api/bookings', {
                  method: 'PATCH',
                  headers: { 'Content-Type': 'application/json' },
                  body: JSON.stringify({
                    id: rescheduleTarget.id,
                    date: newDate,
                    time: newTime,
                    status: 'Rescheduled',
                  }),
                }).catch(() => null);
                if (!res || !res.ok) {
                  toast.error('Failed to reschedule appointment.');
                  return;
                }
                setBookings((prev) =>
                  prev.map((x) =>
                    x.id === rescheduleTarget.id
                      ? { ...x, date: newDate, time: newTime, status: 'Rescheduled' }
                      : x
                  )
                );
                toast(`Rescheduled ${rescheduleTarget.provider} to ${newTime}.`);
                setRescheduleTarget(null);
              }}
            >
              <div className="text-[13px] text-[#77796f]">
                {rescheduleTarget.service} · {rescheduleTarget.id}
              </div>
              <label className="grid gap-1 text-xs font-semibold text-[#555c54]">
                New Date
                <input
                  name="date"
                  type="date"
                  required
                  defaultValue={rescheduleTarget.date}
                  className="rounded-[9px] border border-[#252c2a]/10 bg-[#fffefa] px-3 py-2 text-[13px] font-normal text-[#252c2a]"
                />
              </label>
              <label className="grid gap-1 text-xs font-semibold text-[#555c54]">
                New Time
                <input
                  name="time"
                  required
                  defaultValue={rescheduleTarget.time}
                  className="rounded-[9px] border border-[#252c2a]/10 bg-[#fffefa] px-3 py-2 text-[13px] font-normal text-[#252c2a]"
                />
              </label>
              <div className="mt-2 flex justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setRescheduleTarget(null)}
                  className="rounded-[9px] border border-[#252c2a]/10 bg-[#fffdf8] px-3.5 py-2 text-xs font-medium"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="rounded-[9px] bg-[#405b48] px-4 py-2 text-xs font-semibold text-[#fffdf8] hover:bg-[#324a39]"
                >
                  Save Changes
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}

export function VoiceConsole({
  tokenServerId,
  tokenEndpoint,
  agentName,
  initialView = 'live-voice',
}: VoiceConsoleProps) {
  const tokenSource = useMemo(
    () =>
      tokenServerId
        ? TokenSource.developmentTokenServer(tokenServerId)
        : TokenSource.endpoint(tokenEndpoint),
    [tokenServerId, tokenEndpoint]
  );

  // The hosted agent scales to zero when idle; a cold start can take well over the
  // default 20 s, so wait longer before declaring that the agent didn't join.
  const session = useSession(tokenSource, {
    ...(agentName ? { agentName } : {}),
    agentConnectTimeoutMilliseconds: 90_000,
  });

  return (
    <SessionProvider session={session}>
      <AgentErrorWatcher />
      <ConsoleInner initialView={initialView} />
      <RoomAudioRenderer />
    </SessionProvider>
  );
}
