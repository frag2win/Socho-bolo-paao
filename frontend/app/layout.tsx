import type { Metadata } from 'next';
import {
  DM_Mono,
  DM_Sans,
  Instrument_Serif,
  JetBrains_Mono,
  Playfair_Display,
  Plus_Jakarta_Sans,
} from 'next/font/google';
import { Toaster } from 'sonner';
import './globals.css';

const dmSans = DM_Sans({
  subsets: ['latin'],
  variable: '--font-dm-sans',
});

const dmMono = DM_Mono({
  subsets: ['latin'],
  weight: ['400', '500'],
  variable: '--font-dm-mono',
});

const playfair = Playfair_Display({
  subsets: ['latin'],
  weight: ['500', '600', '700'],
  style: ['normal', 'italic'],
  variable: '--font-playfair',
});

const instrumentSerif = Instrument_Serif({
  subsets: ['latin'],
  weight: ['400'],
  style: ['normal', 'italic'],
  variable: '--font-instrument-serif',
});

const plusJakarta = Plus_Jakarta_Sans({
  subsets: ['latin'],
  variable: '--font-jakarta',
});

const jetbrainsMono = JetBrains_Mono({
  subsets: ['latin'],
  variable: '--font-jetbrains',
});

export const metadata: Metadata = {
  title: 'Socho Bolo Pao — Voice Appointments',
  description: 'Every appointment. One calm voice. Bilingual English & Hindi AI voice scheduling.',
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html
      lang="en"
      className={`${dmSans.variable} ${dmMono.variable} ${playfair.variable} ${instrumentSerif.variable} ${plusJakarta.variable} ${jetbrainsMono.variable} scroll-smooth`}
      suppressHydrationWarning
    >
      <body className="min-h-screen bg-[#f5f0e7] font-sans text-[#252c2a] antialiased selection:bg-[#f0c987]/40 selection:text-[#2b211a]">
        {children}
        <Toaster
          position="bottom-right"
          toastOptions={{
            style: {
              background: '#2f4636',
              color: '#fffdf8',
              border: '1px solid rgba(255,253,248,0.14)',
              borderRadius: '10px',
              fontSize: '12.5px',
            },
          }}
        />
      </body>
    </html>
  );
}
