import type { Metadata } from 'next';
import { Inter, JetBrains_Mono } from 'next/font/google';
import { Toaster } from 'sonner';
import './globals.css';

const inter = Inter({
  subsets: ['latin'],
  variable: '--font-inter',
});

const jetbrainsMono = JetBrains_Mono({
  subsets: ['latin'],
  variable: '--font-jetbrains-mono',
});

export const metadata: Metadata = {
  title: 'Socho Bolo Pao · AI Voice Scheduling Agent',
  description:
    'Think it. Speak it. Booked. Bilingual English/Hindi AI voice agent for verified, double-booking-proof appointment scheduling.',
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html
      lang="en"
      className={`${inter.variable} ${jetbrainsMono.variable} scroll-smooth`}
      suppressHydrationWarning
    >
      <body className="min-h-screen bg-zinc-950 font-sans text-zinc-100 antialiased selection:bg-emerald-500/30 selection:text-emerald-200">
        {children}
        <Toaster
          position="top-center"
          toastOptions={{
            classNames: {
              toast:
                'bg-zinc-900 border border-zinc-800 text-zinc-100 rounded-md font-sans shadow-lg',
              title: 'text-sm font-medium text-zinc-100',
              description: 'text-xs text-zinc-400',
            },
          }}
        />
      </body>
    </html>
  );
}
