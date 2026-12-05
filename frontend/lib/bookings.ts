import { toast } from 'sonner';

export type BookingStatus = 'Confirmed' | 'Rescheduled' | 'Cancelled';

export interface BookingItem {
  id: string;
  provider: string;
  service: string;
  date: string;
  time: string;
  durationMinutes?: number;
  status: BookingStatus;
  note?: string;
}

export type SbpUiEvent =
  | {
      type: 'booking_updated';
      action: 'created' | 'rescheduled' | 'cancelled';
      booking: BookingItem;
    }
  | {
      type: 'slots_offered';
      date: string;
      provider: string;
      slots: string[];
    }
  | {
      type: 'callback_requested';
      ticket_id: string;
      summary: string;
    };

export function formatFriendlyDate(iso: string): string {
  if (!iso) return '';
  const d = new Date(`${iso}T12:00:00`);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleDateString(undefined, {
    weekday: 'short',
    month: 'short',
    day: 'numeric',
  });
}

export function shortProviderName(full: string): string {
  const parts = full.trim().split(/\s+/);
  return parts.length >= 2 ? `${parts[0]} ${parts[parts.length - 1]}` : full;
}

function parseTimeTo24h(timeStr: string): { h: number; m: number } {
  const match = String(timeStr)
    .trim()
    .match(/^(\d{1,2}):(\d{2})\s*(AM|PM)?$/i);
  if (!match) return { h: 10, m: 0 };
  let h = parseInt(match[1], 10);
  const m = parseInt(match[2], 10);
  const period = (match[3] || '').toUpperCase();
  if (period === 'PM' && h < 12) h += 12;
  if (period === 'AM' && h === 12) h = 0;
  return { h, m };
}

export function downloadIcs(booking: BookingItem): void {
  const { h, m } = parseTimeTo24h(booking.time);
  const dateClean = booking.date.replace(/-/g, '');
  const pad = (n: number) => String(n).padStart(2, '0');
  const startStamp = `${dateClean}T${pad(h)}${pad(m)}00`;
  const endDate = new Date(`${booking.date}T${pad(h)}:${pad(m)}:00`);
  endDate.setMinutes(endDate.getMinutes() + (booking.durationMinutes ?? 30));
  const endStamp = `${endDate.getFullYear()}${pad(endDate.getMonth() + 1)}${pad(endDate.getDate())}T${pad(endDate.getHours())}${pad(endDate.getMinutes())}00`;

  const icsLines = [
    'BEGIN:VCALENDAR',
    'VERSION:2.0',
    'PRODID:-//Socho Bolo Pao//Voice Appointments//EN',
    'BEGIN:VEVENT',
    `UID:${booking.id}@sochobolopao.app`,
    `DTSTAMP:${dateClean}T090000Z`,
    `DTSTART:${startStamp}`,
    `DTEND:${endStamp}`,
    `SUMMARY:${booking.provider} — ${booking.service}`,
    `DESCRIPTION:Reference ${booking.id}. ${booking.note || ''}`,
    `LOCATION:${booking.note ? booking.note.split('·')[0].trim() : 'Socho Bolo Pao Clinic'}`,
    'END:VEVENT',
    'END:VCALENDAR',
  ].join('\r\n');

  const blob = new Blob([icsLines], { type: 'text/calendar;charset=utf-8' });
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = `${booking.id}-${booking.date}.ics`;
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
  URL.revokeObjectURL(url);
  toast(`Calendar invite downloaded (${booking.id}.ics).`);
}

export async function copyForWhatsApp(booking: BookingItem): Promise<void> {
  const text = `Appointment Confirmed — Socho Bolo Pao\nSpecialist: ${booking.provider} (${booking.service})\nDate & Time: ${formatFriendlyDate(booking.date)} at ${booking.time}\nRef: ${booking.id}\nNote: ${booking.note || 'Arrive 10 mins early'}`;
  try {
    if (navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(text);
    } else {
      const ta = document.createElement('textarea');
      ta.value = text;
      ta.style.position = 'fixed';
      ta.style.opacity = '0';
      document.body.appendChild(ta);
      ta.focus();
      ta.select();
      document.execCommand('copy');
      document.body.removeChild(ta);
    }
    toast('Appointment summary copied for WhatsApp.');
  } catch {
    toast('Could not copy to clipboard in this browser.');
  }
}
