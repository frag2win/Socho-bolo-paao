import type { Metadata } from 'next';

export const metadata: Metadata = {
  title: 'Privacy · Ava',
  description: 'How the Ava voice scheduling demo handles audio, transcripts and calendar data.',
};

export default function Privacy() {
  return (
    <main className="mx-auto max-w-2xl px-4 py-24 leading-relaxed">
      <h1 className="mb-6 text-2xl font-semibold">Privacy</h1>
      <p className="mb-4">
        Ava is a personal demo project by Nitish Reddy. It books appointments into one Google
        Calendar that the developer owns.
      </p>
      <h2 className="mt-8 mb-2 text-lg font-semibold">What is used</h2>
      <ul className="mb-4 list-disc space-y-2 pl-6">
        <li>
          Your voice is streamed through LiveKit and transcribed so Ava can reply. Audio is not
          recorded.
        </li>
        <li>
          If you book, the name, purpose and time you give become a calendar event, with a short
          summary of the call. If you give an email, Google sends you an invite.
        </li>
        <li>
          Google Calendar access (the calendar.events scope) is used only to read busy times and
          create the events you ask for, on the developer&apos;s own calendar. It is not shared or
          sold, and is used only as described here.
        </li>
        <li>Your IP address is used briefly in memory to rate-limit calls.</li>
      </ul>
      <h2 className="mt-8 mb-2 text-lg font-semibold">Contact</h2>
      <p>
        To have an event removed, open an issue on{' '}
        <a
          className="underline underline-offset-4"
          href="https://github.com/reddynitish/ai-voice-agent-scheduling/issues"
        >
          GitHub
        </a>
        .
      </p>
    </main>
  );
}
