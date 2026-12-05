import { readFileSync } from 'node:fs';
import { getKbPath } from '@/lib/server-db';

export interface KbProvider {
  id: string;
  name: string;
  role: string;
}

export interface KbService {
  id: string;
  name: string;
  aliases?: string[];
  description?: string;
  duration_minutes: number;
  price?: number;
  currency?: string;
  provider_ids?: string[];
}

export interface KbConfig {
  businessName: string;
  timezone: string;
  defaultProvider: string;
  defaultService: string;
  providers: KbProvider[];
  services: KbService[];
}

const FALLBACK_KB: KbConfig = {
  businessName: 'Smile Dental Clinic',
  timezone: 'Asia/Kolkata',
  defaultProvider: 'Dr. Anil Sharma',
  defaultService: 'Dental Checkup',
  providers: [
    { id: 'dr-sharma', name: 'Dr. Anil Sharma', role: 'Lead Dentist' },
    { id: 'ms-rao', name: 'Priya Rao', role: 'Dental Hygienist' },
  ],
  services: [
    {
      id: 'dental-checkup',
      name: 'Dental Checkup',
      duration_minutes: 30,
      price: 500,
      currency: 'INR',
    },
  ],
};

export function loadKbConfig(): KbConfig {
  const kbPath = getKbPath();
  if (!kbPath) {
    return {
      ...FALLBACK_KB,
      timezone: process.env.TIMEZONE || FALLBACK_KB.timezone,
      defaultProvider: process.env.DEFAULT_PROVIDER || FALLBACK_KB.defaultProvider,
    };
  }
  try {
    const parsed = JSON.parse(readFileSync(kbPath, 'utf-8')) as {
      business?: { name?: string; timezone?: string };
      providers?: KbProvider[];
      services?: KbService[];
    };
    const providers =
      Array.isArray(parsed.providers) && parsed.providers.length > 0
        ? parsed.providers
        : FALLBACK_KB.providers;
    const services =
      Array.isArray(parsed.services) && parsed.services.length > 0
        ? parsed.services
        : FALLBACK_KB.services;

    return {
      businessName: parsed.business?.name || FALLBACK_KB.businessName,
      timezone: process.env.TIMEZONE || parsed.business?.timezone || FALLBACK_KB.timezone,
      defaultProvider:
        process.env.DEFAULT_PROVIDER || providers[0]?.name || FALLBACK_KB.defaultProvider,
      defaultService: services[0]?.name || FALLBACK_KB.defaultService,
      providers,
      services,
    };
  } catch {
    return {
      ...FALLBACK_KB,
      timezone: process.env.TIMEZONE || FALLBACK_KB.timezone,
      defaultProvider: process.env.DEFAULT_PROVIDER || FALLBACK_KB.defaultProvider,
    };
  }
}

export function getClinicTimezone(): string {
  return loadKbConfig().timezone;
}

export function getServiceDurationMinutes(serviceName: string | undefined | null): number {
  if (!serviceName) return 30;
  const target = serviceName.trim().toLowerCase();
  if (!target) return 30;
  const { services } = loadKbConfig();
  for (const svc of services) {
    if (svc.name.toLowerCase() === target || svc.id.toLowerCase() === target) {
      return svc.duration_minutes > 0 ? svc.duration_minutes : 30;
    }
    if (svc.aliases?.some((a) => a.toLowerCase() === target)) {
      return svc.duration_minutes > 0 ? svc.duration_minutes : 30;
    }
  }
  return 30;
}
