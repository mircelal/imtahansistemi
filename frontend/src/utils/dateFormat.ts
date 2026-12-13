/** Bütün imtahan vaxtları Asia/Baku (UTC+4) ilə göstərilir və daxil edilir. */

export const APP_TIMEZONE = "Asia/Baku";
/** Azərbaycan DST istifadə etmir — sabit UTC+4 */
const BAKU_OFFSET = "+04:00";

function pad2(n: number): string {
  return String(n).padStart(2, "0");
}

function parseDate(iso: string): Date | null {
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? null : d;
}

function bakuParts(d: Date): {
  year: string;
  month: string;
  day: string;
  hour: string;
  minute: string;
} {
  const fmt = new Intl.DateTimeFormat("en-GB", {
    timeZone: APP_TIMEZONE,
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  });
  const map: Record<string, string> = {};
  for (const p of fmt.formatToParts(d)) {
    if (p.type !== "literal") map[p.type] = p.value;
  }
  return {
    year: map.year,
    month: map.month,
    day: map.day,
    hour: map.hour === "24" ? "00" : map.hour,
    minute: map.minute,
  };
}

/** 30.04.2026 16:47 — həmişə Azərbaycan vaxtı */
export function formatDateTime(iso: string | null | undefined, empty = "—"): string {
  if (!iso) return empty;
  try {
    const d = parseDate(iso);
    if (!d) return iso;
    const p = bakuParts(d);
    return `${p.day}.${p.month}.${p.year} ${p.hour}:${p.minute}`;
  } catch {
    return iso;
  }
}

/** 30.04 16:47 */
export function formatDateTimeShort(iso: string | null | undefined, empty = ""): string {
  if (!iso) return empty;
  try {
    const d = parseDate(iso);
    if (!d) return iso;
    const p = bakuParts(d);
    return `${p.day}.${p.month} ${p.hour}:${p.minute}`;
  } catch {
    return iso;
  }
}

/** 30.04.2026 */
export function formatDate(iso: string | null | undefined, empty = "—"): string {
  if (!iso) return empty;
  try {
    const d = parseDate(iso);
    if (!d) return iso;
    const p = bakuParts(d);
    return `${p.day}.${p.month}.${p.year}`;
  } catch {
    return iso;
  }
}

/** 30.04 */
export function formatDayMonth(iso: string | null | undefined, empty = "—"): string {
  if (!iso) return empty;
  try {
    const d = parseDate(iso);
    if (!d) return iso;
    const p = bakuParts(d);
    return `${p.day}.${p.month}`;
  } catch {
    return iso;
  }
}

/** ISO → datetime-local (Asia/Baku divarı) */
export function toBakuDatetimeLocal(iso: string | null | undefined): string {
  if (!iso) return "";
  const d = parseDate(iso);
  if (!d) return "";
  const p = bakuParts(d);
  return `${p.year}-${p.month}-${p.day}T${p.hour}:${p.minute}`;
}

/**
 * datetime-local dəyərini Azərbaycan divar saatı kimi qəbul edib UTC ISO qaytarır.
 * Brauzerin lokal TZ-sindən asılı deyil.
 */
export function bakuDatetimeLocalToIso(local: string): string {
  const raw = local.trim();
  if (!raw) throw new Error("Tarix boşdur");
  const normalized = raw.length === 16 ? `${raw}:00` : raw;
  const d = new Date(`${normalized}${BAKU_OFFSET}`);
  if (Number.isNaN(d.getTime())) throw new Error("Tarix düzgün deyil");
  return d.toISOString();
}

/** İndi (Baku) datetime-local üçün */
export function nowBakuDatetimeLocal(): string {
  return toBakuDatetimeLocal(new Date().toISOString());
}
