'use client';

import { type FormEvent, useEffect, useMemo, useRef, useState } from 'react';
import Link from 'next/link';
import { TokenSource, Track } from 'livekit-client';
import { ArrowLeft, Mic, MicOff, PhoneOff, Radio, Send, Volume2 } from 'lucide-react';
import { toast } from 'sonner';
import {
  RoomAudioRenderer,
  SessionProvider,
  useAgent,
  useEnsureRoom,
  useMediaDeviceSelect,
  useMultibandTrackVolume,
  useSession,
  useSessionContext,
  useSessionMessages,
  useStartAudio,
  useTrackToggle,
} from '@livekit/components-react';

interface VoiceConsoleProps {
  tokenServerId?: string;
  tokenEndpoint: string;
  agentName?: string;
}

function StartAudioFallback() {
  const room = useEnsureRoom();
  const { mergedProps } = useStartAudio({
    room,
    props: {
      className:
        'inline-flex items-center gap-2 rounded-sm border border-amber-500/40 bg-amber-500/10 px-3 py-1.5 font-mono text-xs text-amber-300 hover:bg-amber-500/20',
    },
  });

  return (
    <button type="button" {...mergedProps}>
      <Volume2 className="h-3.5 w-3.5" />
      <span>Enable Audio Playback</span>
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
      const agentHungUp = reasons.length > 0 && reasons.every((r) => /left the room/i.test(r));

      if (agentHungUp) {
        toast('Call ended', {
          description: 'Thanks for talking to Ava.',
        });
      } else {
        toast.error('Session ended', {
          description: reasons.length > 0 ? reasons.join(' · ') : 'Connection lost.',
        });
      }
      end();
    }
  }, [agent.state, agent.failureReasons, isConnected, end]);

  return null;
}

function ReactiveVisualizer() {
  const agent = useAgent();
  const bands = useMultibandTrackVolume(agent.microphoneTrack, {
    bands: 16,
    loPass: 100,
    hiPass: 600,
  });

  const isConnecting = !agent.isConnected;
  const isThinking = agent.isConnected && agent.state === 'thinking';

  return (
    <div className="flex h-24 items-center justify-center gap-1.5 rounded-md border border-zinc-800 bg-zinc-900/70 px-6">
      {bands.map((level, idx) => {
        const scaled = Math.min(100, Math.max(14, Math.round(level * 140)));
        const barColor = isConnecting || isThinking ? 'bg-amber-400' : 'bg-emerald-400';
        return (
          <span
            key={idx}
            style={{ height: `${isConnecting ? 20 : scaled}%` }}
            className={`w-1.5 rounded-sm transition-all duration-75 ${barColor} ${
              isConnecting ? 'animate-pulse opacity-60' : 'opacity-90'
            }`}
          />
        );
      })}
    </div>
  );
}

function StatusBadge() {
  const { isConnected } = useSessionContext();
  const agent = useAgent();

  let label = 'Idle';
  let dotClass = 'bg-zinc-500';
  let pillClass = 'border-zinc-800 bg-zinc-900 text-zinc-400';

  if (isConnected) {
    if (!agent.isConnected) {
      label = 'Waking up agent (up to 60s on first call)';
      dotClass = 'bg-amber-400 animate-pulse';
      pillClass = 'border-amber-500/30 bg-amber-500/10 text-amber-300';
    } else if (agent.state === 'thinking') {
      label = 'Thinking';
      dotClass = 'bg-amber-400 animate-pulse';
      pillClass = 'border-amber-500/30 bg-amber-500/10 text-amber-300';
    } else if (agent.state === 'speaking') {
      label = 'Speaking';
      dotClass = 'bg-emerald-400 animate-pulse';
      pillClass = 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300';
    } else {
      label = 'Listening';
      dotClass = 'bg-emerald-400';
      pillClass = 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300';
    }
  }

  return (
    <div
      className={`inline-flex items-center gap-2 rounded-sm border px-2.5 py-1 font-mono text-xs ${pillClass}`}
    >
      <span className={`h-1.5 w-1.5 rounded-full ${dotClass}`} />
      <span>{label}</span>
    </div>
  );
}

function ConsoleInner() {
  const { isConnected, start, end } = useSessionContext();
  const agent = useAgent();
  const { messages, send, isSending } = useSessionMessages();
  const [chatInput, setChatInput] = useState('');
  const [starting, setStarting] = useState(false);
  const transcriptEndRef = useRef<HTMLDivElement>(null);

  const micToggle = useTrackToggle({
    source: Track.Source.Microphone,
    onDeviceError: (err) => {
      toast.error('Microphone error', { description: err.message });
    },
  });

  const {
    devices: audioDevices,
    activeDeviceId,
    setActiveMediaDevice,
  } = useMediaDeviceSelect({
    kind: 'audioinput',
    requestPermissions: isConnected,
  });

  useEffect(() => {
    transcriptEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages.length]);

  const handleStart = async () => {
    setStarting(true);
    try {
      await start();
    } catch (error: unknown) {
      toast.error('Could not start the call', {
        description: error instanceof Error ? error.message : String(error),
      });
    } finally {
      setStarting(false);
    }
  };

  const handleSend = async (e: FormEvent) => {
    e.preventDefault();
    const trimmed = chatInput.trim();
    if (!trimmed || !isConnected || isSending) return;
    setChatInput('');
    try {
      await send(trimmed);
    } catch (error: unknown) {
      toast.error('Message failed', {
        description: error instanceof Error ? error.message : String(error),
      });
    }
  };

  return (
    <div className="flex min-h-screen flex-col bg-zinc-950 text-zinc-100">
      {/* Top Bar */}
      <header className="border-b border-zinc-800 bg-zinc-950/90">
        <div className="mx-auto flex h-14 max-w-5xl items-center justify-between gap-4 px-4 sm:px-6">
          <div className="flex items-center gap-4">
            <Link
              href="/"
              className="inline-flex items-center gap-1.5 rounded-sm border border-zinc-800 bg-zinc-900/70 px-2.5 py-1 font-mono text-xs text-zinc-300 transition-colors hover:border-zinc-700 hover:text-zinc-100"
            >
              <ArrowLeft className="h-3.5 w-3.5" />
              <span>Home</span>
            </Link>
            <span className="hidden font-mono text-xs font-bold tracking-wider text-zinc-300 sm:inline">
              SOCHO BOLO PAO
            </span>
          </div>

          <StatusBadge />

          <div className="flex items-center gap-2 font-mono text-xs">
            <Radio
              className={`h-3.5 w-3.5 ${isConnected ? 'text-emerald-400' : 'text-zinc-600'}`}
            />
            <span className={isConnected ? 'text-emerald-400' : 'text-zinc-500'}>
              {isConnected ? 'CONNECTED' : 'OFFLINE'}
            </span>
          </div>
        </div>
      </header>

      {/* Center Stage */}
      <main className="mx-auto flex w-full max-w-5xl flex-1 flex-col gap-4 px-4 py-6 sm:px-6">
        {!isConnected ? (
          <div className="my-auto flex flex-col items-center justify-center rounded-md border border-zinc-800 bg-zinc-900/70 px-6 py-16 text-center">
            <div className="mb-5 flex h-12 w-12 items-center justify-center rounded-sm border border-emerald-500/30 bg-emerald-500/10 text-emerald-400">
              <Mic className="h-5 w-5" />
            </div>
            <h1 className="text-2xl font-semibold text-zinc-100">Voice Scheduling Console</h1>
            <p className="mt-2 max-w-md text-sm text-zinc-400">
              Talk to Ava in English or Hindi to check availability, book, reschedule, or ask policy
              questions.
            </p>
            <button
              type="button"
              disabled={starting}
              onClick={handleStart}
              className="mt-6 inline-flex items-center gap-2 rounded-sm bg-emerald-500 px-6 py-3 font-mono text-xs font-semibold tracking-wider text-zinc-950 uppercase transition-colors hover:bg-emerald-400 disabled:cursor-not-allowed disabled:opacity-60"
            >
              <Mic className="h-4 w-4" />
              <span>{starting ? 'Connecting...' : 'Start Voice Session'}</span>
            </button>
            <p className="mt-5 font-mono text-xs text-zinc-500">
              Try: &ldquo;I&apos;d like to book a dental checkup tomorrow at 2 PM.&rdquo;
            </p>
          </div>
        ) : (
          <>
            <div className="flex items-center justify-between gap-2">
              <span className="font-mono text-xs text-zinc-500">
                {agent.isConnected ? 'LIVE AUDIO + TRANSCRIPT' : 'INITIALIZING AGENT WORKER...'}
              </span>
              <StartAudioFallback />
            </div>

            <ReactiveVisualizer />

            {/* Live Transcript */}
            <div className="flex-1 overflow-y-auto rounded-md border border-zinc-800 bg-zinc-900/50 p-4">
              {messages.length === 0 ? (
                <div className="flex h-full min-h-48 items-center justify-center font-mono text-xs text-zinc-500">
                  {agent.isConnected
                    ? 'Ava is listening. Speak or type below.'
                    : 'Waiting for Ava to join the room...'}
                </div>
              ) : (
                <div className="space-y-3">
                  {messages.map((msg) => {
                    const isLocal = msg.from?.isLocal ?? false;
                    return (
                      <div
                        key={msg.id}
                        className={`rounded-sm border p-3 text-sm ${
                          isLocal
                            ? 'ml-auto max-w-xl border-zinc-700 bg-zinc-900 text-zinc-100'
                            : 'mr-auto max-w-xl border-emerald-500/30 bg-emerald-500/5 text-zinc-100'
                        }`}
                      >
                        <div className="mb-1 font-mono text-[11px] tracking-wider text-zinc-500 uppercase">
                          {isLocal ? 'You' : 'Ava'}
                        </div>
                        <p className="leading-relaxed whitespace-pre-wrap">{msg.message}</p>
                      </div>
                    );
                  })}
                  <div ref={transcriptEndRef} />
                </div>
              )}
            </div>
          </>
        )}
      </main>

      {/* Bottom Dock */}
      {isConnected && (
        <footer className="border-t border-zinc-800 bg-zinc-950/95">
          <div className="mx-auto flex max-w-5xl flex-col gap-3 px-4 py-3 sm:flex-row sm:items-center sm:px-6">
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => micToggle.toggle()}
                disabled={micToggle.pending}
                className={`inline-flex items-center gap-1.5 rounded-sm border px-3 py-2 font-mono text-xs transition-colors ${
                  micToggle.enabled
                    ? 'border-emerald-500/40 bg-emerald-500/10 text-emerald-300 hover:bg-emerald-500/20'
                    : 'border-red-500/40 bg-red-500/10 text-red-400 hover:bg-red-500/20'
                }`}
              >
                {micToggle.enabled ? (
                  <>
                    <Mic className="h-3.5 w-3.5" />
                    <span>Mic On</span>
                  </>
                ) : (
                  <>
                    <MicOff className="h-3.5 w-3.5" />
                    <span>Muted</span>
                  </>
                )}
              </button>

              {audioDevices.length > 0 && (
                <select
                  aria-label="Microphone device"
                  value={activeDeviceId}
                  onChange={(e) => setActiveMediaDevice(e.target.value)}
                  className="max-w-44 truncate rounded-sm border border-zinc-800 bg-zinc-900 px-2.5 py-2 font-mono text-xs text-zinc-300 focus:border-emerald-500 focus:outline-none"
                >
                  {audioDevices.map((device) => (
                    <option key={device.deviceId} value={device.deviceId}>
                      {device.label || `Mic ${device.deviceId.slice(0, 6)}`}
                    </option>
                  ))}
                </select>
              )}
            </div>

            <form onSubmit={handleSend} className="flex flex-1 items-center gap-2">
              <input
                type="text"
                value={chatInput}
                onChange={(e) => setChatInput(e.target.value)}
                placeholder="Type a message to Ava..."
                className="flex-1 rounded-sm border border-zinc-800 bg-zinc-900 px-3 py-2 text-sm text-zinc-100 placeholder:text-zinc-500 focus:border-emerald-500 focus:outline-none"
              />
              <button
                type="submit"
                disabled={!chatInput.trim() || isSending}
                className="inline-flex items-center gap-1.5 rounded-sm border border-zinc-700 bg-zinc-900 px-3 py-2 font-mono text-xs text-zinc-200 transition-colors hover:border-zinc-600 hover:bg-zinc-800 disabled:cursor-not-allowed disabled:opacity-50"
              >
                <Send className="h-3.5 w-3.5" />
                <span className="hidden sm:inline">Send</span>
              </button>
            </form>

            <button
              type="button"
              onClick={() => end()}
              className="inline-flex items-center justify-center gap-1.5 rounded-sm border border-red-500/40 bg-red-500/15 px-3.5 py-2 font-mono text-xs font-medium text-red-400 transition-colors hover:bg-red-500/25"
            >
              <PhoneOff className="h-3.5 w-3.5" />
              <span>End Call</span>
            </button>
          </div>
        </footer>
      )}
    </div>
  );
}

export function VoiceConsole({ tokenServerId, tokenEndpoint, agentName }: VoiceConsoleProps) {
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
      <ConsoleInner />
      <RoomAudioRenderer />
    </SessionProvider>
  );
}
