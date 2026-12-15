import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { listCourses } from "../../../api/courses";
import { KassaSaleDialog } from "../../CoursePanel/tabs/CourseKassaPanel";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { deleteExamSession, listExamSessions, type ExamSession } from "../../../api/examSessions";
import { deleteExam, listExams, type Exam } from "../../../api/exams";
import { useAuthStore } from "../../../store/authStore";
import PageHeader from "../../../components/ui/PageHeader";
import { formatDate, formatDateTime } from "../../../utils/dateFormat";
import {
  LIFE_LABEL,
  LIFE_PILL,
  SORT_LABELS,
  childShortLabel,
  compareExams,
  compareSessions,
  examLifecycle,
  examOperationalReady,
  examSearchText,
  highlightRanges,
  isSyntheticTitle,
  langLabel,
  matchesTokens,
  sessionLifecycle,
  tokenize,
  type ExamSortKey,
  type Lifecycle,
} from "../examListUtils";
import ExamListRowActions from "./ExamListRowActions";
import { examPrimaryBtn } from "./examUiTokens";

type View = "all" | "sessions" | "exams";
type LifeFilter = "all" | Lifecycle;
type ReadyFilter = "all" | "ready" | "building";

const PAGE_FIRST = 8;
const PAGE_STEP = 24;

const LIFE_ORDER: Lifecycle[] = ["live", "scheduled", "draft", "ended"];

/* ───────────── kiçik UI hissələri ───────────── */

function Hl({ text, tokens }: { text: string; tokens: string[] }) {
  const ranges = useMemo(() => highlightRanges(text, tokens), [text, tokens]);
  if (ranges.length === 0) return <>{text}</>;
  const out: ReactNode[] = [];
  let pos = 0;
  ranges.forEach(([a, b], i) => {
    if (a > pos) out.push(text.slice(pos, a));
    out.push(
      <mark key={i} className="rounded bg-[#ffe58f]/70 px-0.5 text-inherit">
        {text.slice(a, b)}
      </mark>,
    );
    pos = b;
  });
  if (pos < text.length) out.push(text.slice(pos));
  return <>{out}</>;
}

function Chip({
  active,
  onClick,
  children,
  count,
}: {
  active: boolean;
  onClick: () => void;
  children: ReactNode;
  count?: number;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-pressed={active}
      className={`inline-flex h-8 shrink-0 items-center gap-1.5 rounded-full px-3.5 text-[13px] font-medium transition active:scale-[0.97] ${
        active ? "bg-[#1d1d1f] text-white" : "bg-white text-[#1d1d1f] ring-1 ring-slate-200/80 hover:bg-[#f2f2f7]"
      }`}
    >
      {children}
      {count != null ? (
        <span className={`text-[12px] tabular-nums ${active ? "text-white/70" : "text-[#8e8e93]"}`}>{count}</span>
      ) : null}
    </button>
  );
}

function Segmented({
  value,
  onChange,
  items,
}: {
  value: View;
  onChange: (v: View) => void;
  items: Array<{ id: View; label: string; count: number }>;
}) {
  return (
    <div role="tablist" className="inline-flex w-full rounded-[11px] bg-[#e8e8ed] p-0.5 sm:w-auto">
      {items.map((it) => (
        <button
          key={it.id}
          type="button"
          role="tab"
          aria-selected={value === it.id}
          onClick={() => onChange(it.id)}
          className={`flex-1 rounded-[9px] px-4 py-1.5 text-[13px] font-semibold transition sm:flex-none ${
            value === it.id ? "bg-white text-[#1d1d1f] shadow-sm" : "text-[#6e6e73] hover:text-[#1d1d1f]"
          }`}
        >
          {it.label}
          <span className={`ml-1.5 tabular-nums ${value === it.id ? "text-[#6e6e73]" : "text-[#8e8e93]"}`}>
            {it.count}
          </span>
        </button>
      ))}
    </div>
  );
}

function StatusPill({ life }: { life: Lifecycle }) {
  return (
    <span className={`inline-flex shrink-0 rounded-full px-2 py-0.5 text-[11px] font-semibold ${LIFE_PILL[life]}`}>
      {LIFE_LABEL[life]}
    </span>
  );
}

function ReadyDot({ ready }: { ready: boolean }) {
  return (
    <span
      className={`inline-block h-2 w-2 shrink-0 rounded-full ${ready ? "bg-emerald-500" : "bg-amber-400"}`}
      title={ready ? "Skana hazırdır" : "Qurulur — açar və ya kart tamamlanmayıb"}
      aria-label={ready ? "Hazır" : "Qurulur"}
    />
  );
}

function SectionTitle({ title, count, hint }: { title: string; count: number; hint?: string }) {
  return (
    <div className="flex items-baseline justify-between px-1">
      <h2 className="text-[20px] font-semibold tracking-tight text-[#1d1d1f]">
        {title} <span className="text-[15px] font-medium tabular-nums text-[#8e8e93]">{count}</span>
      </h2>
      {hint ? <p className="text-[12px] text-[#8e8e93]">{hint}</p> : null}
    </div>
  );
}

function MoreButton({ shown, total, onMore }: { shown: number; total: number; onMore: () => void }) {
  if (shown >= total) return null;
  return (
    <button
      type="button"
      onClick={onMore}
      className="w-full rounded-2xl bg-white py-3 text-[14px] font-medium text-[#007aff] ring-1 ring-slate-200/70 transition hover:bg-[#f2f2f7]"
    >
      Daha {Math.min(PAGE_STEP, total - shown)} göstər · {total - shown} qalıb
    </button>
  );
}

/* ───────────── sətirlər ───────────── */

function ExamRow({
  exam: e,
  title,
  meta,
  tokens,
  onOpen,
  nested,
  canEdit = true,
  onSell,
  selected,
  onToggleSelect,
}: {
  exam: Exam;
  title: string;
  meta: string;
  tokens: string[];
  onOpen: () => void;
  nested?: boolean;
  canEdit?: boolean;
  onSell?: () => void;
  selected?: boolean;
  onToggleSelect?: () => void;
}) {
  const ready = examOperationalReady(e);
  const life = examLifecycle(e);
  return (
    <div
      className={`group flex cursor-pointer items-center gap-3 px-4 py-3 transition hover:bg-[#f5f5f7] focus-visible:bg-[#f5f5f7] focus-visible:outline-none ${
        nested ? "pl-5 sm:pl-6" : ""
      } ${selected ? "bg-[#007aff]/5" : ""}`}
      onClick={onOpen}
      role="button"
      tabIndex={0}
      onKeyDown={(ev) => {
        if (ev.target !== ev.currentTarget) return;
        if (ev.key === "Enter" || ev.key === " ") {
          ev.preventDefault();
          onOpen();
        }
      }}
    >
      {canEdit && onToggleSelect ? (
        <input
          type="checkbox"
          className="h-5 w-5 shrink-0 accent-[#007aff]"
          checked={Boolean(selected)}
          onClick={(ev) => ev.stopPropagation()}
          onChange={(ev) => {
            ev.stopPropagation();
            onToggleSelect();
          }}
          aria-label={`${title} seç`}
        />
      ) : null}
      <ReadyDot ready={ready} />
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
          <span className="text-[15px] font-semibold leading-tight text-[#1d1d1f]">
            <Hl text={title} tokens={tokens} />
          </span>
          <StatusPill life={life} />
          {!e.is_active ? <span className="text-[11px] font-medium text-amber-700">Deaktiv</span> : null}
          {isSyntheticTitle(e.title) ? (
            <span className="rounded-full bg-violet-100 px-2 py-0.5 text-[11px] font-semibold text-violet-800">Sınaq</span>
          ) : null}
        </div>
        {meta ? <p className="mt-0.5 truncate text-[13px] text-[#6e6e73]">{meta}</p> : null}
      </div>
      <ExamListRowActions exam={e} scanReady={ready} canEdit={canEdit} onSell={onSell} />
    </div>
  );
}

function SessionCard({
  session: s,
  kids,
  matchedOnly,
  expanded,
  onToggle,
  courseName,
  tokens,
  openExam,
  mayEditExam,
  canSelectSession,
  onSell,
  selectedIds,
  onToggleSelect,
  sessionSelected,
  onToggleSessionSelect,
}: {
  session: ExamSession;
  kids: Exam[];
  /** axtarış yalnız uşaqlara düşüb — neçə uyğun */
  matchedOnly: boolean;
  expanded: boolean;
  onToggle: () => void;
  courseName: string;
  tokens: string[];
  openExam: (exam: Exam, sessionId?: number | null) => void;
  mayEditExam: (exam: Exam) => boolean;
  canSelectSession: boolean;
  onSell?: (exam: Exam) => void;
  selectedIds: Set<number>;
  onToggleSelect: (id: number) => void;
  sessionSelected: boolean;
  onToggleSessionSelect: () => void;
}) {
  const life = sessionLifecycle(s);
  const total = s.children_count;
  const ready = s.children_ready;
  const pct = total > 0 ? Math.round((ready / total) * 100) : 0;
  const when = s.scheduled_at ? formatDateTime(s.scheduled_at) : `Yaradılıb ${formatDate(s.created_at)}`;
  const sorted = useMemo(
    () =>
      [...kids].sort(
        (a, b) =>
          (a.grade_level ?? 99) - (b.grade_level ?? 99) ||
          String(a.language_section ?? "").localeCompare(String(b.language_section ?? "")) ||
          a.id - b.id,
      ),
    [kids],
  );

  return (
    <div
      className={`overflow-hidden rounded-2xl bg-white shadow-sm ring-1 ring-slate-200/70 ${
        sessionSelected ? "ring-2 ring-[#007aff]/40" : ""
      }`}
    >
      <div className="flex items-stretch gap-0">
        {canSelectSession ? (
          <label className="flex items-center px-3" onClick={(e) => e.stopPropagation()}>
            <input
              type="checkbox"
              className="h-5 w-5 accent-[#007aff]"
              checked={sessionSelected}
              onChange={onToggleSessionSelect}
              aria-label={`${s.title} sessiyasını seç`}
            />
          </label>
        ) : null}
        <button
          type="button"
          onClick={onToggle}
          aria-expanded={expanded}
          className="flex min-w-0 flex-1 items-center gap-3 px-4 py-3.5 text-left transition hover:bg-[#f5f5f7]"
        >
          <div className="min-w-0 flex-1">
            <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
              <span className="text-[16px] font-semibold leading-tight text-[#1d1d1f]">
                <Hl text={s.title} tokens={tokens} />
              </span>
              <StatusPill life={life} />
              {!s.is_active ? <span className="text-[11px] font-medium text-amber-700">Deaktiv</span> : null}
            </div>
            <p className="mt-0.5 truncate text-[13px] text-[#6e6e73]">
              {[courseName, when, `#${s.id}`].filter(Boolean).join(" · ")}
            </p>
            <div className="mt-2 flex items-center gap-2.5">
              <div className="h-1 w-28 overflow-hidden rounded-full bg-[#e8e8ed] sm:w-40">
                <div
                  className={`h-full rounded-full transition-all ${pct === 100 ? "bg-emerald-500" : "bg-[#007aff]"}`}
                  style={{ width: `${pct}%` }}
                />
              </div>
              <span className="text-[12px] tabular-nums text-[#6e6e73]">
                {ready}/{total} hazır
                {matchedOnly && kids.length > 0 ? ` · ${kids.length} uyğun` : ""}
              </span>
            </div>
          </div>
          <span
            className={`shrink-0 text-[18px] text-[#8e8e93] transition-transform ${expanded ? "rotate-90" : ""}`}
            aria-hidden
          >
            ›
          </span>
        </button>
      </div>
      {expanded && (
        <div className="divide-y divide-slate-100 border-t border-slate-100 bg-[#fbfbfd]">
          {sorted.length === 0 ? (
            <p className="px-4 py-3 text-[13px] text-[#6e6e73]">Bu filtrlərə uyğun sinif imtahanı yoxdur.</p>
          ) : (
            sorted.map((e) => (
              <ExamRow
                key={e.id}
                exam={e}
                nested
                title={childShortLabel(e, s.title)}
                meta={[e.scheduled_at ? formatDateTime(e.scheduled_at) : null, `${e.question_count} sual`]
                  .filter(Boolean)
                  .join(" · ")}
                tokens={tokens}
                onOpen={() => openExam(e, s.id)}
                canEdit={mayEditExam(e)}
                onSell={onSell ? () => onSell(e) : undefined}
                selected={selectedIds.has(e.id)}
                onToggleSelect={mayEditExam(e) ? () => onToggleSelect(e.id) : undefined}
              />
            ))
          )}
        </div>
      )}
    </div>
  );
}

/* ───────────── səhifə ───────────── */

export default function ExamListPage() {
  const user = useAuthStore((s) => s.user);
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [params, setParams] = useSearchParams();
  const [sell, setSell] = useState<{ courseId: number; examId: number } | null>(null);
  const [selectedIds, setSelectedIds] = useState<Set<number>>(() => new Set());
  const [selectedSessionIds, setSelectedSessionIds] = useState<Set<number>>(() => new Set());
  const canSellRole = user?.role === "admin" || user?.role === "manager" || user?.role === "operator";
  const coursesQ = useQuery({
    queryKey: ["courses"],
    queryFn: listCourses,
    enabled: canSellRole,
  });

  const toggleSelect = useCallback((id: number) => {
    setSelectedIds((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }, []);

  const toggleSessionSelect = useCallback((id: number) => {
    setSelectedSessionIds((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }, []);

  const errDetail = (err: unknown) =>
    typeof err === "object" &&
    err &&
    "response" in err &&
    typeof (err as { response?: { data?: { detail?: unknown } } }).response?.data?.detail === "string"
      ? (err as { response: { data: { detail: string } } }).response.data.detail
      : "silinmədi";

  const deleteMut = useMutation({
    mutationFn: async (payload: { examIds: number[]; sessionIds: number[] }) => {
      const errors: string[] = [];
      for (const id of payload.sessionIds) {
        try {
          await deleteExamSession(id);
        } catch (err) {
          errors.push(`Sessiya #${id}: ${errDetail(err)}`);
        }
      }
      for (const id of payload.examIds) {
        try {
          await deleteExam(id);
        } catch (err) {
          errors.push(`İmtahan #${id}: ${errDetail(err)}`);
        }
      }
      if (errors.length) throw new Error(errors.join("\n"));
    },
    onSuccess: async () => {
      setSelectedIds(new Set());
      setSelectedSessionIds(new Set());
      await queryClient.invalidateQueries({ queryKey: ["exams"] });
      await queryClient.invalidateQueries({ queryKey: ["exam-sessions"] });
    },
    onError: (err: unknown) => {
      window.alert(err instanceof Error ? err.message : "Silinmədi");
      void queryClient.invalidateQueries({ queryKey: ["exams"] });
      void queryClient.invalidateQueries({ queryKey: ["exam-sessions"] });
    },
  });

  const confirmBulkDelete = () => {
    const examIds = Array.from(selectedIds);
    const sessionIds = Array.from(selectedSessionIds);
    if (examIds.length === 0 && sessionIds.length === 0) return;
    const parts = [
      sessionIds.length ? `${sessionIds.length} sessiya` : null,
      examIds.length ? `${examIds.length} imtahan` : null,
    ].filter(Boolean);
    if (window.confirm(`${parts.join(" və ")} silinsin?`)) {
      deleteMut.mutate({ examIds, sessionIds });
    }
  };

  const examOpenParam = params.get("exam");
  useEffect(() => {
    if (examOpenParam == null || examOpenParam === "") return;
    const id = Number(String(examOpenParam).trim());
    if (!Number.isFinite(id) || id < 1) return;
    navigate(`/exams/yarat?exam=${id}`, { replace: true });
  }, [examOpenParam, navigate]);

  /* URL-də saxlanan vəziyyət: geri düyməsi və link paylaşımı işləsin */
  const view = (["all", "sessions", "exams"].includes(params.get("view") ?? "") ? params.get("view") : "all") as View;
  const lifeFilter = (["draft", "scheduled", "live", "ended"].includes(params.get("status") ?? "")
    ? params.get("status")
    : "all") as LifeFilter;
  const readyFilter = (["ready", "building"].includes(params.get("ready") ?? "") ? params.get("ready") : "all") as ReadyFilter;
  const sortKey = (Object.keys(SORT_LABELS).includes(params.get("sort") ?? "") ? params.get("sort") : "newest") as ExamSortKey;
  const courseParam = params.get("course") ?? "";
  const showDemo = params.get("demo") === "1";
  const hideInactive = params.get("inactive") === "hide";
  const qUrl = params.get("q") ?? "";

  const patch = useCallback(
    (changes: Record<string, string | null>) => {
      setParams(
        (prev) => {
          const next = new URLSearchParams(prev);
          for (const [k, v] of Object.entries(changes)) {
            if (v == null || v === "" || v === "all") next.delete(k);
            else next.set(k, v);
          }
          return next;
        },
        { replace: true },
      );
    },
    [setParams],
  );

  const [qLocal, setQLocal] = useState(qUrl);
  useEffect(() => setQLocal(qUrl), [qUrl]);
  useEffect(() => {
    const t = window.setTimeout(() => {
      if (qLocal !== qUrl) patch({ q: qLocal.trim() ? qLocal : null });
    }, 180);
    return () => window.clearTimeout(t);
  }, [qLocal, qUrl, patch]);

  const searchRef = useRef<HTMLInputElement>(null);
  useEffect(() => {
    const onKey = (ev: KeyboardEvent) => {
      const el = ev.target as HTMLElement | null;
      const typing = el && (el.tagName === "INPUT" || el.tagName === "TEXTAREA" || el.tagName === "SELECT" || el.isContentEditable);
      if (ev.key === "/" && !typing) {
        ev.preventDefault();
        searchRef.current?.focus();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const [moreOpen, setMoreOpen] = useState(false);
  const [expandedSessions, setExpandedSessions] = useState<Set<number>>(() => new Set());
  const [limits, setLimits] = useState<{ sessions: number; exams: number }>({ sessions: PAGE_FIRST, exams: PAGE_FIRST });

  const examsQuery = useQuery({ queryKey: ["exams", "all"], queryFn: () => listExams() });
  const sessionsQuery = useQuery({ queryKey: ["exam-sessions", "all"], queryFn: () => listExamSessions() });
  const coursesQuery = useQuery({ queryKey: ["courses"], queryFn: listCourses });

  const courseName = useCallback(
    (id: number | null) => {
      if (id == null) return "Ümumi";
      return (coursesQuery.data ?? []).find((x) => x.id === id)?.name ?? `Kurs #${id}`;
    },
    [coursesQuery.data],
  );

  const tokens = useMemo(() => tokenize(qUrl), [qUrl]);
  const searching = tokens.length > 0;

  const sessionsById = useMemo(() => new Map((sessionsQuery.data ?? []).map((s) => [s.id, s])), [sessionsQuery.data]);

  const baseOk = useCallback(
    (e: Exam, skip?: "life") => {
      if (!showDemo && isSyntheticTitle(e.title)) return false;
      if (hideInactive && !e.is_active) return false;
      if (courseParam === "none" && e.course_id != null) return false;
      if (courseParam && courseParam !== "none" && String(e.course_id) !== courseParam) return false;
      const ready = examOperationalReady(e);
      if (readyFilter === "ready" && !ready) return false;
      if (readyFilter === "building" && ready) return false;
      if (skip !== "life" && lifeFilter !== "all" && examLifecycle(e) !== lifeFilter) return false;
      return true;
    },
    [showDemo, hideInactive, courseParam, readyFilter, lifeFilter],
  );

  const textOk = useCallback(
    (e: Exam) => {
      if (!searching) return true;
      const sTitle = e.session_id != null ? sessionsById.get(e.session_id)?.title : undefined;
      return matchesTokens(examSearchText(e, courseName(e.course_id), sTitle), tokens);
    },
    [searching, tokens, courseName, sessionsById],
  );

  const allExams = examsQuery.data ?? [];

  /* status çipləri üçün sayğaclar (status filtri istisna olmaqla digər hər şeyi nəzərə alır) */
  const lifeCounts = useMemo(() => {
    const c: Record<Lifecycle, number> = { live: 0, scheduled: 0, draft: 0, ended: 0 };
    for (const e of allExams) if (baseOk(e, "life") && textOk(e)) c[examLifecycle(e)] += 1;
    return c;
  }, [allExams, baseOk, textOk]);

  const demoCount = useMemo(() => allExams.filter((e) => isSyntheticTitle(e.title)).length, [allExams]);

  /* tək imtahanlar */
  const standalone = useMemo(
    () =>
      allExams
        .filter((e) => e.session_id == null && baseOk(e) && textOk(e))
        .sort((a, b) => compareExams(a, b, sortKey)),
    [allExams, baseOk, textOk, sortKey],
  );

  /* sessiyalar + uyğun sinif imtahanları */
  const sessionRows = useMemo(() => {
    const byS = new Map<number, Exam[]>();
    for (const e of allExams) {
      if (e.session_id == null || !baseOk(e)) continue;
      const arr = byS.get(e.session_id) ?? [];
      arr.push(e);
      byS.set(e.session_id, arr);
    }
    const filtersOn = lifeFilter !== "all" || readyFilter !== "all" || courseParam !== "" || hideInactive;
    const rows: Array<{ session: ExamSession; kids: Exam[]; matchedOnly: boolean }> = [];
    for (const s of sessionsQuery.data ?? []) {
      if (courseParam === "none" && s.course_id != null) continue;
      if (courseParam && courseParam !== "none" && String(s.course_id) !== courseParam) continue;
      if (hideInactive && !s.is_active) continue;
      const all = byS.get(s.id) ?? [];
      const sessionHit = searching && matchesTokens(`${s.title} ${s.city ?? ""} ${s.id}`, tokens);
      const matched = all.filter(textOk);
      if (searching) {
        if (!sessionHit && matched.length === 0) continue;
        if (filtersOn && all.length === 0) continue;
        rows.push({ session: s, kids: sessionHit ? all : matched, matchedOnly: !sessionHit });
      } else {
        if (filtersOn && all.length === 0) continue;
        rows.push({ session: s, kids: all, matchedOnly: false });
      }
    }
    return rows.sort((a, b) => compareSessions(a.session, b.session, sortKey));
  }, [allExams, baseOk, textOk, sessionsQuery.data, searching, tokens, lifeFilter, readyFilter, courseParam, hideInactive, sortKey]);

  const sessionCount = sessionRows.length;
  const standaloneCount = standalone.length;
  const listBusy = examsQuery.isLoading || sessionsQuery.isLoading;
  const loadError = examsQuery.isError || sessionsQuery.isError;
  const totalAll = (examsQuery.data?.length ?? 0) + (sessionsQuery.data?.length ?? 0);

  const filtersActive =
    searching || lifeFilter !== "all" || readyFilter !== "all" || courseParam !== "" || showDemo || hideInactive;

  const resetAll = () => {
    setQLocal("");
    setParams(
      (prev) => {
        const next = new URLSearchParams();
        const v = prev.get("view");
        if (v) next.set("view", v);
        return next;
      },
      { replace: true },
    );
  };

  const mayEditExam = (exam: Exam) => user?.role === "admin" || exam.course_id != null;
  const mayEditSession = (session: ExamSession) =>
    user?.role === "admin" || session.course_id != null;

  const startSell = (exam: Exam) => {
    if (!canSellRole || !exam.is_active || exam.lifecycle_status === "ended") return;
    if (exam.course_id == null && exam.resale_enabled === false && user?.role !== "admin") return;
    const courseId = exam.course_id ?? coursesQ.data?.[0]?.id;
    if (!courseId) return;
    setSell({ courseId, examId: exam.id });
  };

  const openExam = (exam: Exam, sessionId?: number | null) => {
    if (!mayEditExam(exam)) {
      navigate(`/exams/${exam.id}/dashboard`);
      return;
    }
    const q = new URLSearchParams({ exam: String(exam.id), wizardStep: "1" });
    if (sessionId != null) q.set("session", String(sessionId));
    navigate(`/exams/yarat?${q.toString()}`);
  };

  const toggleSession = (id: number) =>
    setExpandedSessions((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });

  if (user?.role === "student") {
    return (
      <div className="page-container">
        <p className="text-slate-600">Bu səhifə şagirdlər üçün mövcud deyil.</p>
      </div>
    );
  }

  if (examOpenParam) {
    return (
      <div className="page-container-wide">
        <p className="text-[13px] text-slate-500">İmtahana yönləndirilir…</p>
      </div>
    );
  }

  const showSessions = view === "all" || view === "sessions";
  const showExams = view === "all" || view === "exams";
  const sessionsLimit = view === "sessions" ? Math.max(limits.sessions, 30) : limits.sessions;
  const examsLimit = view === "exams" ? Math.max(limits.exams, 30) : limits.exams;
  const otherViewHits = view === "sessions" ? standaloneCount : view === "exams" ? sessionCount : 0;
  const nothing = !listBusy && sessionCount === 0 && standaloneCount === 0;
  const visibleNothing =
    (view === "all" && nothing) ||
    (view === "sessions" && !listBusy && sessionCount === 0) ||
    (view === "exams" && !listBusy && standaloneCount === 0);

  const subtitle = listBusy
    ? "Yüklənir…"
    : filtersActive
      ? `${sessionCount} sessiya · ${standaloneCount} tək imtahan uyğun gəlir`
      : `${sessionsQuery.data?.length ?? 0} sessiya · ${standalone.length} tək imtahan`;

  return (
    <div className="page-container-wide space-y-5">
      <PageHeader
        title="İmtahanlar"
        subtitle={subtitle}
        action={
          <Link to="/exams/yarat" className={examPrimaryBtn}>
            Yeni imtahan
          </Link>
        }
        className="!mb-2 !pb-0"
      />

      {/* Axtarış + filtrlər — həmişə görünür */}
      <div className="space-y-3">
        <div className="relative">
          <svg
            className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-[#8e8e93]"
            viewBox="0 0 20 20"
            fill="none"
            stroke="currentColor"
            strokeWidth="2"
            strokeLinecap="round"
            aria-hidden
          >
            <circle cx="9" cy="9" r="6" />
            <path d="m14 14 4 4" />
          </svg>
          <input
            ref={searchRef}
            type="search"
            value={qLocal}
            onChange={(e) => setQLocal(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Escape") {
                setQLocal("");
                (e.target as HTMLInputElement).blur();
              }
            }}
            placeholder="Ad, sinif, şəhər, kurs və ya № ilə axtarın"
            aria-label="Axtarış"
            className="min-h-11 w-full rounded-[12px] border-0 bg-[#e8e8ed] pl-10 pr-10 text-[15px] text-[#1d1d1f] outline-none transition placeholder:text-[#8e8e93] focus:bg-white focus:ring-4 focus:ring-[#007aff]/20"
          />
          {qLocal ? (
            <button
              type="button"
              aria-label="Axtarışı təmizlə"
              onClick={() => {
                setQLocal("");
                searchRef.current?.focus();
              }}
              className="absolute right-2.5 top-1/2 flex h-6 w-6 -translate-y-1/2 items-center justify-center rounded-full bg-[#c7c7cc] text-[12px] font-bold text-white hover:bg-[#8e8e93]"
            >
              ✕
            </button>
          ) : (
            <kbd className="pointer-events-none absolute right-3 top-1/2 hidden -translate-y-1/2 rounded border border-[#c7c7cc] px-1.5 text-[11px] text-[#8e8e93] sm:block">
              /
            </kbd>
          )}
        </div>

        <Segmented
          value={view}
          onChange={(v) => patch({ view: v })}
          items={[
            { id: "all", label: "Hamısı", count: sessionCount + standaloneCount },
            { id: "sessions", label: "Sessiyalar", count: sessionCount },
            { id: "exams", label: "Tək imtahanlar", count: standaloneCount },
          ]}
        />

        <div className="-mx-1 flex items-center gap-2 overflow-x-auto px-1 pb-1 [scrollbar-width:none] [&::-webkit-scrollbar]:hidden">
          <Chip active={lifeFilter === "all"} onClick={() => patch({ status: null })}>
            Bütün statuslar
          </Chip>
          {LIFE_ORDER.map((l) => (
            <Chip key={l} active={lifeFilter === l} count={lifeCounts[l]} onClick={() => patch({ status: lifeFilter === l ? null : l })}>
              {LIFE_LABEL[l]}
            </Chip>
          ))}
          <span className="mx-1 h-5 w-px shrink-0 bg-slate-300" aria-hidden />
          <Chip active={readyFilter === "ready"} onClick={() => patch({ ready: readyFilter === "ready" ? null : "ready" })}>
            ● Hazır
          </Chip>
          <Chip active={readyFilter === "building"} onClick={() => patch({ ready: readyFilter === "building" ? null : "building" })}>
            ● Qurulur
          </Chip>
          <span className="mx-1 h-5 w-px shrink-0 bg-slate-300" aria-hidden />
          <button
            type="button"
            onClick={() => setMoreOpen((v) => !v)}
            aria-expanded={moreOpen}
            className={`inline-flex h-8 shrink-0 items-center gap-1 rounded-full px-3.5 text-[13px] font-medium ring-1 transition ${
              moreOpen || courseParam || showDemo || hideInactive || sortKey !== "newest"
                ? "bg-[#007aff]/10 text-[#007aff] ring-[#007aff]/30"
                : "bg-white text-[#1d1d1f] ring-slate-200/80 hover:bg-[#f2f2f7]"
            }`}
          >
            Daha çox
            <span className={`transition ${moreOpen ? "rotate-90" : ""}`}>›</span>
          </button>
        </div>

        {moreOpen && (
          <div className="grid gap-3 rounded-2xl bg-white p-4 shadow-sm ring-1 ring-slate-200/70 sm:grid-cols-2 lg:grid-cols-4">
            <label className="block text-[13px] font-medium text-[#6e6e73]">
              Kurs
              <select
                value={courseParam}
                onChange={(e) => patch({ course: e.target.value || null })}
                className="mt-1 min-h-10 w-full rounded-[10px] border-0 bg-[#e8e8ed] px-3 text-[15px] text-[#1d1d1f] outline-none focus:bg-white focus:ring-4 focus:ring-[#007aff]/20"
              >
                <option value="">Hamısı</option>
                <option value="none">Kurssuz (ümumi)</option>
                {(coursesQuery.data ?? []).map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}
                  </option>
                ))}
              </select>
            </label>
            <label className="block text-[13px] font-medium text-[#6e6e73]">
              Sıralama
              <select
                value={sortKey}
                onChange={(e) => patch({ sort: e.target.value === "newest" ? null : e.target.value })}
                className="mt-1 min-h-10 w-full rounded-[10px] border-0 bg-[#e8e8ed] px-3 text-[15px] text-[#1d1d1f] outline-none focus:bg-white focus:ring-4 focus:ring-[#007aff]/20"
              >
                {(Object.keys(SORT_LABELS) as ExamSortKey[]).map((k) => (
                  <option key={k} value={k}>
                    {SORT_LABELS[k]}
                  </option>
                ))}
              </select>
            </label>
            <label className="flex min-h-10 items-center gap-2.5 self-end text-[14px] text-[#1d1d1f]">
              <input
                type="checkbox"
                checked={showDemo}
                onChange={(e) => patch({ demo: e.target.checked ? "1" : null })}
                className="h-4 w-4 accent-[#007aff]"
              />
              Sınaq / demo göstər{demoCount ? <span className="text-[#8e8e93]"> ({demoCount})</span> : null}
            </label>
            <label className="flex min-h-10 items-center gap-2.5 self-end text-[14px] text-[#1d1d1f]">
              <input
                type="checkbox"
                checked={hideInactive}
                onChange={(e) => patch({ inactive: e.target.checked ? "hide" : null })}
                className="h-4 w-4 accent-[#007aff]"
              />
              Deaktivləri gizlət
            </label>
          </div>
        )}

        {filtersActive && (
          <div className="flex items-center justify-between text-[13px] text-[#6e6e73]">
            <span>
              {searching ? (
                <>
                  «<span className="font-medium text-[#1d1d1f]">{qUrl}</span>» üçün nəticələr
                </>
              ) : (
                "Filtr tətbiq olunub"
              )}
            </span>
            <button type="button" className="font-medium text-[#007aff] hover:underline" onClick={resetAll}>
              Hamısını sıfırla
            </button>
          </div>
        )}
      </div>

      {selectedIds.size > 0 || selectedSessionIds.size > 0 ? (
        <div className="flex flex-wrap items-center gap-3 rounded-[12px] bg-[#f2f2f7] px-4 py-3">
          <span className="text-[14px] text-[#1d1d1f]">
            {[
              selectedSessionIds.size ? `${selectedSessionIds.size} sessiya` : null,
              selectedIds.size ? `${selectedIds.size} imtahan` : null,
            ]
              .filter(Boolean)
              .join(" · ")}{" "}
            seçildi
          </span>
          <button
            type="button"
            className="text-[13px] font-medium text-[#007aff]"
            onClick={() => {
              setSelectedIds(new Set());
              setSelectedSessionIds(new Set());
            }}
          >
            Seçimi sil
          </button>
          <button
            type="button"
            className="ml-auto inline-flex min-h-10 items-center justify-center rounded-[10px] bg-[#ff3b30] px-3 text-[14px] font-semibold text-white disabled:opacity-40"
            disabled={deleteMut.isPending}
            onClick={confirmBulkDelete}
          >
            {deleteMut.isPending ? "Silinir…" : "Seçilənləri sil"}
          </button>
        </div>
      ) : null}

      {listBusy && (
        <div className="space-y-3" aria-busy>
          {[0, 1, 2].map((i) => (
            <div key={i} className="h-[76px] animate-pulse rounded-2xl bg-white ring-1 ring-slate-200/70" />
          ))}
        </div>
      )}
      {loadError && (
        <div className="rounded-2xl bg-red-50 px-4 py-3 text-[14px] text-red-700">
          Siyahı yüklənmədi.{" "}
          <button
            type="button"
            className="font-semibold underline"
            onClick={() => {
              void examsQuery.refetch();
              void sessionsQuery.refetch();
            }}
          >
            Yenidən cəhd et
          </button>
        </div>
      )}

      {!listBusy && totalAll === 0 && (
        <div className="rounded-2xl bg-white px-4 py-10 text-center shadow-sm ring-1 ring-slate-200/70">
          <p className="text-[17px] font-semibold text-[#1d1d1f]">Hələ imtahan yoxdur</p>
          <p className="mt-1 text-[14px] text-[#6e6e73]">İlk imtahanınızı yaradın — addım-addım bələdçi sizi aparacaq.</p>
          <Link to="/exams/yarat" className={`${examPrimaryBtn} mt-4 inline-flex`}>
            Yeni imtahan
          </Link>
        </div>
      )}

      {!listBusy && totalAll > 0 && visibleNothing && (
        <div className="rounded-2xl bg-white px-4 py-10 text-center shadow-sm ring-1 ring-slate-200/70">
          <p className="text-[17px] font-semibold text-[#1d1d1f]">
            {searching ? `«${qUrl}» tapılmadı` : "Bu filtrlərə uyğun imtahan yoxdur"}
          </p>
          <p className="mt-1 text-[14px] text-[#6e6e73]">
            {otherViewHits > 0
              ? view === "sessions"
                ? `Tək imtahanlarda ${otherViewHits} nəticə var.`
                : `Sessiyalarda ${otherViewHits} nəticə var.`
              : "Yazılışı yoxlayın və ya filtrləri sıfırlayın."}
          </p>
          <div className="mt-4 flex flex-wrap justify-center gap-2">
            {otherViewHits > 0 && (
              <button
                type="button"
                className="rounded-full bg-[#1d1d1f] px-4 py-2 text-[14px] font-semibold text-white"
                onClick={() => patch({ view: view === "sessions" ? "exams" : "sessions" })}
              >
                {view === "sessions" ? "Tək imtahanlara bax" : "Sessiyalara bax"}
              </button>
            )}
            {filtersActive && (
              <button type="button" className="rounded-full bg-[#e8e8ed] px-4 py-2 text-[14px] font-semibold" onClick={resetAll}>
                Sıfırla
              </button>
            )}
          </div>
        </div>
      )}

      {!listBusy && showSessions && sessionCount > 0 && (
        <section className="space-y-2.5" aria-label="Sessiyalar">
          {view === "all" && (
            <SectionTitle title="Sessiyalar" count={sessionCount} hint="Bir neçə sinif imtahanını birləşdirir" />
          )}
          {sessionRows.slice(0, sessionsLimit).map(({ session: s, kids, matchedOnly }) => (
            <SessionCard
              key={s.id}
              session={s}
              kids={kids}
              matchedOnly={matchedOnly}
              expanded={expandedSessions.has(s.id) || (searching && matchedOnly && kids.length > 0 && kids.length <= 12)}
              onToggle={() => toggleSession(s.id)}
              courseName={courseName(s.course_id)}
              tokens={tokens}
              openExam={openExam}
              mayEditExam={mayEditExam}
              canSelectSession={mayEditSession(s)}
              onSell={startSell}
              selectedIds={selectedIds}
              onToggleSelect={toggleSelect}
              sessionSelected={selectedSessionIds.has(s.id)}
              onToggleSessionSelect={() => toggleSessionSelect(s.id)}
            />
          ))}
          <MoreButton
            shown={Math.min(sessionsLimit, sessionCount)}
            total={sessionCount}
            onMore={() => setLimits((l) => ({ ...l, sessions: Math.max(l.sessions, sessionsLimit) + PAGE_STEP }))}
          />
        </section>
      )}

      {!listBusy && showExams && standaloneCount > 0 && (
        <section className="space-y-2.5" aria-label="Tək imtahanlar">
          {view === "all" && <SectionTitle title="Tək imtahanlar" count={standaloneCount} hint="Sessiyaya bağlı olmayanlar" />}
          <div className="divide-y divide-slate-100 overflow-hidden rounded-2xl bg-white shadow-sm ring-1 ring-slate-200/70">
            {standalone.slice(0, examsLimit).map((e) => {
              const badge =
                e.grade_level != null ? `${e.grade_level}-ci sinif${langLabel(e.language_section) ? ` · ${langLabel(e.language_section)}` : ""}` : null;
              const price = e.list_price_amount != null && Number(e.list_price_amount) > 0 ? `${e.list_price_amount} AZN` : null;
              const editable = mayEditExam(e);
              return (
                <ExamRow
                  key={e.id}
                  exam={e}
                  title={e.title}
                  tokens={tokens}
                  meta={[
                    courseName(e.course_id),
                    e.scheduled_at ? formatDateTime(e.scheduled_at) : `Yaradılıb ${formatDate(e.created_at)}`,
                    badge,
                    price,
                    `#${e.id}`,
                  ]
                    .filter(Boolean)
                    .join(" · ")}
                  onOpen={() => openExam(e)}
                  canEdit={editable}
                  onSell={() => startSell(e)}
                  selected={selectedIds.has(e.id)}
                  onToggleSelect={editable ? () => toggleSelect(e.id) : undefined}
                />
              );
            })}
          </div>
          <MoreButton
            shown={Math.min(examsLimit, standaloneCount)}
            total={standaloneCount}
            onMore={() => setLimits((l) => ({ ...l, exams: Math.max(l.exams, examsLimit) + PAGE_STEP }))}
          />
        </section>
      )}
      {sell ? (
        <KassaSaleDialog courseId={sell.courseId} examId={sell.examId} onClose={() => setSell(null)} />
      ) : null}
    </div>
  );
}
