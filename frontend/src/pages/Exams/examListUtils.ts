import type { Exam, ExamReadiness } from "../../api/exams";
import type { ExamSession } from "../../api/examSessions";
import { BLOK_ANSWER_SCOPES } from "./blokAnswerScopes";
import { SESSION_EXAM_KIND_LABEL, kindForExam } from "./sessionExamKinds";

/** Azərbaycan hərflərini sadələşdir: "Payız" ← "payiz", "İmtahan" ← "imtahan". */
export function normalizeText(s: string): string {
  return s
    .replace(/İ/g, "i")
    .replace(/I/g, "i")
    .toLowerCase()
    .replace(/ə/g, "e")
    .replace(/ı/g, "i")
    .replace(/ö/g, "o")
    .replace(/ü/g, "u")
    .replace(/ç/g, "c")
    .replace(/ş/g, "s")
    .replace(/ğ/g, "g")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "");
}

export function tokenize(q: string): string[] {
  return normalizeText(q).split(/[\s,;]+/).filter(Boolean);
}

/** Bütün sözlər (AND) saman içində olmalıdır. */
export function matchesTokens(haystack: string, tokens: string[]): boolean {
  if (tokens.length === 0) return true;
  const hay = normalizeText(haystack);
  // Rəqəm sözü bütöv ədəd kimi uyğunlaşır: "5" → "5-ci sinif" (amma "10" və "35" yox)
  return tokens.every((t) => (/^\d+$/.test(t) ? new RegExp(`(^|\\D)${t}(\\D|$)`).test(hay) : hay.includes(t)));
}

export type ExamSortKey = "newest" | "oldest" | "date" | "title";

export const SORT_LABELS: Record<ExamSortKey, string> = {
  newest: "Ən yeni yaradılan",
  oldest: "Ən köhnə",
  date: "İmtahan tarixi",
  title: "Ada görə (A–Z)",
};

function ts(iso: string | null | undefined): number {
  if (!iso) return 0;
  const t = Date.parse(iso);
  return Number.isFinite(t) ? t : 0;
}

export function compareExams(a: Exam, b: Exam, key: ExamSortKey): number {
  switch (key) {
    case "oldest":
      return ts(a.created_at) - ts(b.created_at) || a.id - b.id;
    case "date": {
      // tarixli əvvəl (gələcək → keçmiş), tarixsizlər sonda
      const ta = a.scheduled_at ? ts(a.scheduled_at) : null;
      const tb = b.scheduled_at ? ts(b.scheduled_at) : null;
      if (ta == null && tb == null) return b.id - a.id;
      if (ta == null) return 1;
      if (tb == null) return -1;
      return tb - ta;
    }
    case "title":
      return a.title.localeCompare(b.title, "az") || b.id - a.id;
    default:
      return ts(b.created_at) - ts(a.created_at) || b.id - a.id;
  }
}

export function compareSessions(a: ExamSession, b: ExamSession, key: ExamSortKey): number {
  switch (key) {
    case "oldest":
      return ts(a.created_at) - ts(b.created_at) || a.id - b.id;
    case "date": {
      const ta = a.scheduled_at ? ts(a.scheduled_at) : null;
      const tb = b.scheduled_at ? ts(b.scheduled_at) : null;
      if (ta == null && tb == null) return b.id - a.id;
      if (ta == null) return 1;
      if (tb == null) return -1;
      return tb - ta;
    }
    case "title":
      return a.title.localeCompare(b.title, "az") || b.id - a.id;
    default:
      return ts(b.created_at) - ts(a.created_at) || b.id - a.id;
  }
}

/** Demo / avtomatik test yazıları gündəlik işi çirkləndirməsin. */
export function isSyntheticTitle(title: string): boolean {
  return /^\s*\[(demo|e2e)/i.test(title) || /e2e|acar-only test/i.test(title);
}

export function examOperationalReady(e: Exam, readiness?: ExamReadiness): boolean {
  if (readiness) return readiness.ready_for_scan;
  const ak = e.answer_key_rows ?? 0;
  return e.question_count > 0 && ak >= e.question_count;
}

export type Lifecycle = "draft" | "scheduled" | "live" | "ended";

export function examLifecycle(e: Exam): Lifecycle {
  const s = e.lifecycle_status;
  if (s === "scheduled" || s === "live" || s === "ended") return s;
  return "draft";
}

/** Sessiyanın statusu yoxdur — tarixdən çıxarılır. */
export function sessionLifecycle(s: ExamSession, now = Date.now()): Lifecycle {
  if (!s.scheduled_at) return "draft";
  const start = ts(s.scheduled_at);
  const end = s.ends_at ? ts(s.ends_at) : start;
  if (now < start) return "scheduled";
  if (now <= end) return "live";
  return "ended";
}

export const LIFE_LABEL: Record<Lifecycle, string> = {
  draft: "Tarixsiz",
  scheduled: "Planlaşdırılıb",
  live: "Keçirilir",
  ended: "Bitib",
};

export const LIFE_PILL: Record<Lifecycle, string> = {
  draft: "bg-[#f2f2f7] text-[#6e6e73]",
  scheduled: "bg-sky-100 text-sky-900",
  live: "bg-emerald-100 text-emerald-800",
  ended: "bg-slate-200 text-slate-700",
};

export function langLabel(section: string | null | undefined): string {
  if (section === "rus") return "Rus";
  if (section === "az") return "Az";
  return "";
}

function blokGroupLabel(e: Exam): string {
  const gc = e.grading_config && typeof e.grading_config === "object" ? e.grading_config : {};
  const fc =
    gc.formula_config && typeof gc.formula_config === "object"
      ? (gc.formula_config as Record<string, unknown>)
      : gc;
  const group = String(fc.ixtisas_qrup ?? gc.ixtisas_qrup ?? "")
    .trim()
    .toUpperCase();
  if (!group) return "";
  const alt = String(fc.altqrup ?? gc.altqrup ?? "").trim();
  return alt && alt !== "-" ? `${group} · ${alt}` : group;
}

/** BLOK imtahanında qrup seçilməyibsə bütün alt bloklar. */
export function childBlokScopeLine(e: Exam): string {
  if (kindForExam(e) !== "blok" || blokGroupLabel(e)) return "";
  return BLOK_ANSWER_SCOPES.map((s) => s.label).join(" · ");
}

/** "Payız imtahanı — 5-ci sinif (Azərbaycan)" → "5-ci sinif · BLOK · Az" (sessiya daxilində başlıq təkrarlanmasın). */
export function childShortLabel(e: Exam, sessionTitle: string): string {
  if (e.grade_level != null) {
    const lang = langLabel(e.language_section);
    const kind = kindForExam(e);
    if (kind === "blok") {
      const group = blokGroupLabel(e);
      return `${e.grade_level}-ci sinif · BLOK${group ? ` ${group}` : ""}${lang ? ` · ${lang}` : ""}`;
    }
    const kindLabel = SESSION_EXAM_KIND_LABEL[kind];
    return `${kindLabel} · ${e.grade_level}-ci sinif${lang ? ` · ${lang}` : ""}`;
  }
  const t = e.title;
  const prefix = sessionTitle.trim();
  if (prefix && t.startsWith(prefix)) {
    const rest = t.slice(prefix.length).replace(/^[\s—–-]+/, "");
    if (rest) return rest;
  }
  return t;
}

export function examSearchText(e: Exam, courseName: string, sessionTitle?: string): string {
  return [
    String(e.id),
    e.title,
    e.city ?? "",
    e.venue ?? "",
    courseName,
    e.grade_level != null ? `${e.grade_level} ${e.grade_level}-ci sinif` : "",
    e.language_section === "rus" ? "rus" : e.language_section === "az" ? "az azerbaycan" : "",
    SESSION_EXAM_KIND_LABEL[kindForExam(e)],
    blokGroupLabel(e),
    childBlokScopeLine(e),
    sessionTitle ?? "",
  ].join(" ");
}

/** Mətndə axtarılan sözlərin ilk uyğunluğunu ayır (vurğulama üçün). */
export function highlightRanges(text: string, tokens: string[]): Array<[number, number]> {
  if (tokens.length === 0) return [];
  // normalizeText uzunluğu dəyişməyə bilər (NFD) — yalnız tək-simvol xəritəsi istifadə edirik
  const norm = Array.from(text)
    .map((ch) => normalizeText(ch) || ch.toLowerCase())
    .join("");
  const ranges: Array<[number, number]> = [];
  if (norm.length !== text.length) return [];
  for (const t of tokens) {
    const numeric = /^\d+$/.test(t);
    let from = 0;
    for (;;) {
      const i = norm.indexOf(t, from);
      if (i < 0) break;
      from = i + t.length;
      if (numeric && (/\d/.test(norm[i - 1] ?? "") || /\d/.test(norm[i + t.length] ?? ""))) continue;
      ranges.push([i, i + t.length]);
    }
  }
  ranges.sort((a, b) => a[0] - b[0]);
  const merged: Array<[number, number]> = [];
  for (const r of ranges) {
    const last = merged[merged.length - 1];
    if (last && r[0] <= last[1]) last[1] = Math.max(last[1], r[1]);
    else merged.push([...r] as [number, number]);
  }
  return merged;
}
