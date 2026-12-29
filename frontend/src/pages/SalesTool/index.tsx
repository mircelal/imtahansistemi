import { useEffect, useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { getCourseDashboard, listCourses } from "../../api/courses";
import {
  createCourseExamListing,
  listCourseExamApplications,
  listCourseExamListings,
  listEligibleCourseExams,
  patchCourseExamListing,
  type CourseExamEligible,
} from "../../api/courseExamSales";
import { ExamSaleApplicationsPanel } from "../CoursePanel/tabs/ExamSalesTab";
import FinanceTab from "../CoursePanel/tabs/FinanceTab";
import { useAuthStore } from "../../store/authStore";
import { examTypeLabel } from "../bookletSales/hierarchy";
import {
  getExamSession,
  listExamSessions,
  updateExamSession,
  type ExamSession,
} from "../../api/examSessions";
import { getApiErrorMessage } from "../../api/answerSheets";
import { getPublicSettings } from "../../api/settings";
import PageHeader from "../../components/ui/PageHeader";
import Card from "../../components/ui/Card";
import Button from "../../components/ui/Button";
import Badge from "../../components/ui/Badge";
import ExamSalePublishPanel from "../AdminBookletSales/ExamSalePublishPanel";
import AdminExamSalesPage from "../AdminExamSales";
import {
  estimatePlatformDue,
  readSalesFeePlan,
  SALES_FEE_PLAN_KEY,
  type SalesFeeMode,
  type SalesFeePlan,
} from "./salesFeePlan";
import SessionCoursesPanel from "./SessionCoursesPanel";
import CoursePricingSummaryCard from "./CoursePricingSummaryCard";
import CourseExamTime from "./CourseExamTime";

export type { SalesFeeMode, SalesFeePlan };

const MODE_META: { id: SalesFeeMode; label: string; hint: string }[] = [
  {
    id: "ticket",
    label: "Biletə görə",
    hint: "Kurs bilet satdıqca hər biletə görə platformaya ödənilən məbləğ.",
  },
  {
    id: "pdf_and_scan",
    label: "PDF + skan",
    hint: "PDF kitabça ilə skan üçün vahid qiymət (hər yoxlanan vərəqə görə).",
  },
  {
    id: "scan_only",
    label: "Yalnız skan",
    hint: "Yalnız hər skana görə platformaya ödənilən məbləğ.",
  },
];

function money(n: number): string {
  return n.toLocaleString("az-AZ", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

function breakdown(plan: SalesFeePlan, tickets: number, scans: number): string {
  if (plan.mode === "ticket") {
    return `${tickets} bilet × ${money(plan.per_ticket_amount)} AZN`;
  }
  return `${scans} skan × ${money(plan.per_scan_amount)} AZN`;
}

function tariffLine(plan: SalesFeePlan): string {
  if (plan.mode === "ticket") return `Hər bilet ${money(plan.per_ticket_amount)} AZN`;
  if (plan.mode === "scan_only") return `Hər skan ${money(plan.per_scan_amount)} AZN`;
  return `PDF + skan · ${money(plan.per_scan_amount)} AZN`;
}

/**
 * Alət: Satış — üç rejimli platforma tarifi (sessiya üzrə).
 */
export default function SalesToolPage() {
  const role = useAuthStore((s) => s.user?.role);
  if (role === "manager" || role === "operator") return <ManagerSalesPage />;
  return <AdminSalesToolPage />;
}

function adminPriceText(exams: CourseExamEligible[]) {
  const currency = exams[0]?.list_price_currency || "AZN";
  const prices = [...new Set(exams.map((exam) => Number(exam.list_price_amount ?? 0).toFixed(2)))];
  if (prices.length === 0) return `0.00 ${currency}`;
  return `${prices.join(" / ")} ${currency}`;
}

type ManagerSalesTab = "prices" | "applications" | "finance";

function ManagerSalesPage() {
  const qc = useQueryClient();
  const isManager = useAuthStore((s) => s.user?.role === "manager");
  const [params, setParams] = useSearchParams();
  const rawTab = params.get("tab");
  const tab: ManagerSalesTab =
    rawTab === "applications" ? "applications" : rawTab === "finance" ? "finance" : "prices";
  const setTab = (next: ManagerSalesTab) => {
    const copy = new URLSearchParams(params);
    if (next === "prices") copy.delete("tab");
    else copy.set("tab", next);
    setParams(copy, { replace: true });
  };

  const coursesQ = useQuery({ queryKey: ["courses"], queryFn: listCourses });
  const courses = coursesQ.data ?? [];
  const [selectedCourseId, setSelectedCourseId] = useState<number | null>(null);
  const courseId =
    courses.some((c) => c.id === selectedCourseId) ? (selectedCourseId as number) : courses[0]?.id;

  const dashboardQ = useQuery({
    queryKey: ["course-dashboard", courseId],
    queryFn: () => getCourseDashboard(courseId as number),
    enabled: courseId != null && tab === "finance",
    retry: false,
  });

  const eligibleQ = useQuery({
    queryKey: ["course-exam-eligible", courseId],
    queryFn: () => listEligibleCourseExams(courseId as number),
    enabled: courseId != null,
    retry: false,
  });
  const listingsQ = useQuery({
    queryKey: ["course-exam-listings", courseId],
    queryFn: () => listCourseExamListings(courseId as number),
    enabled: courseId != null,
    retry: false,
  });
  const pendingAppsQ = useQuery({
    queryKey: ["course-exam-applications", courseId, "pending"],
    queryFn: () => listCourseExamApplications(courseId as number, "pending"),
    enabled: courseId != null,
    retry: false,
  });
  const pendingCount = (pendingAppsQ.data ?? []).length;

  const [sessionId, setSessionId] = useState<number | null>(null);
  const [priceDraft, setPriceDraft] = useState<Record<number, string>>({});
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const exams = useMemo(() => {
    return [...(eligibleQ.data ?? [])].sort((a, b) => b.session_id - a.session_id || b.exam_id - a.exam_id);
  }, [eligibleQ.data]);
  const sessions = useMemo(() => {
    const map = new Map<number, { title: string; count: number; price: string }>();
    for (const exam of exams) {
      const current = map.get(exam.session_id);
      if (current) current.count += 1;
      else {
        map.set(exam.session_id, {
          title: exam.session_title || `Sessiya #${exam.session_id}`,
          count: 1,
          price: "",
        });
      }
    }
    for (const [id, session] of map) {
      session.price = adminPriceText(exams.filter((exam) => exam.session_id === id));
    }
    return [...map.entries()];
  }, [exams]);
  const sessionExams = exams.filter((exam) => exam.session_id === sessionId);
  const selected = sessions.find(([id]) => id === sessionId)?.[1];
  const saveMut = useMutation({
    mutationFn: async ({ exam, price }: { exam: CourseExamEligible; price: number }) => {
      const listing = (listingsQ.data ?? []).find((row) => row.exam_id === exam.exam_id);
      if (listing) return patchCourseExamListing(listing.id, { default_price_amount: price, is_active: true });
      return createCourseExamListing(courseId as number, {
        exam_id: exam.exam_id,
        default_price_amount: price,
        is_active: true,
      });
    },
    onSuccess: async () => {
      setMsg("Qiymət saxlanıldı — həm kassada, həm şagird vitrinində yeniləndi");
      setErr(null);
      await Promise.all([
        qc.invalidateQueries({ queryKey: ["course-exam-eligible", courseId] }),
        qc.invalidateQueries({ queryKey: ["course-exam-listings", courseId] }),
        qc.invalidateQueries({ queryKey: ["kassa-exams", courseId] }),
      ]);
    },
    onError: (e) => setErr(getApiErrorMessage(e) || "Qiymət saxlanılmadı"),
  });

  return (
    <div className="page-container-wide space-y-5">
      <PageHeader
        title="Satış"
        subtitle={
          tab === "applications"
            ? "Şagirdlərin imtahan müraciətlərini təsdiqləyin, rədd edin və ya iştirakçı siyahısına baxın."
            : tab === "finance"
              ? "Kursun dövriyyəsi, sistemə verilən pul, xalis gəlir və balans tarixçəsi."
              : "Əvvəl sessiyanı seçin. Sonra həmin sessiyanın imtahanları görünür."
        }
      />

      <div className="flex flex-wrap items-center justify-between gap-3">
        <div
          className="inline-flex flex-wrap gap-1 rounded-[12px] bg-[#e8e8ed] p-1"
          role="tablist"
          aria-label="Menecer satış bölmələri"
        >
          <button
            type="button"
            role="tab"
            aria-selected={tab === "prices"}
            onClick={() => setTab("prices")}
            className={`min-h-9 rounded-[10px] px-4 text-[13px] font-semibold transition-colors ${
              tab === "prices"
                ? "bg-white text-[#1d1d1f] shadow-[0_1px_2px_rgb(0_0_0/0.08)]"
                : "text-[#6e6e73] hover:text-[#1d1d1f]"
            }`}
          >
            Qiymətlər
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={tab === "applications"}
            onClick={() => setTab("applications")}
            className={`inline-flex min-h-9 items-center gap-2 rounded-[10px] px-4 text-[13px] font-semibold transition-colors ${
              tab === "applications"
                ? "bg-white text-[#1d1d1f] shadow-[0_1px_2px_rgb(0_0_0/0.08)]"
                : "text-[#6e6e73] hover:text-[#1d1d1f]"
            }`}
          >
            <span>Müraciətlər</span>
            {pendingCount > 0 ? (
              <span className="inline-flex min-w-5 items-center justify-center rounded-full bg-[#ff3b30] px-1.5 py-0.5 text-[11px] font-bold leading-none text-white">
                {pendingCount}
              </span>
            ) : null}
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={tab === "finance"}
            onClick={() => setTab("finance")}
            className={`min-h-9 rounded-[10px] px-4 text-[13px] font-semibold transition-colors ${
              tab === "finance"
                ? "bg-white text-[#1d1d1f] shadow-[0_1px_2px_rgb(0_0_0/0.08)]"
                : "text-[#6e6e73] hover:text-[#1d1d1f]"
            }`}
          >
            Maliyyə
          </button>
        </div>

        {courses.length > 1 ? (
          <select
            aria-label="Kurs seçin"
            className="min-h-10 rounded-[12px] border-0 bg-[#e8e8ed] px-3 text-[14px] text-[#1d1d1f]"
            value={courseId ?? ""}
            onChange={(e) => {
              setSelectedCourseId(Number(e.target.value));
              setSessionId(null);
            }}
          >
            {courses.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </select>
        ) : null}
      </div>

      {msg ? <div className="rounded-[14px] bg-[#34c759]/12 px-4 py-3 text-[14px]">{msg}</div> : null}
      {err ? <div className="rounded-[14px] bg-[#ff3b30]/10 px-4 py-3 text-[14px]">{err}</div> : null}

      {tab === "finance" ? (
        courseId == null || dashboardQ.isLoading || !dashboardQ.data ? (
          <Card>
            <p className="text-[14px] text-[#6e6e73]">
              {coursesQ.isLoading || dashboardQ.isLoading ? "Yüklənir…" : "Maliyyə məlumatı tapılmadı."}
            </p>
          </Card>
        ) : (
          <FinanceTab courseId={courseId} dashboard={dashboardQ.data} />
        )
      ) : tab === "applications" ? (
        courseId == null ? (
          <Card>
            <p className="text-[14px] text-[#6e6e73]">
              {coursesQ.isLoading ? "Yüklənir…" : "Kurs tapılmadı."}
            </p>
          </Card>
        ) : (
          <ExamSaleApplicationsPanel
            courseId={courseId}
            onMessage={(text) => {
              setMsg(text);
              setErr(null);
            }}
            onError={(text) => setErr(text)}
          />
        )
      ) : (
        <Card className="space-y-3">
          {coursesQ.isLoading || eligibleQ.isLoading ? (
            <p className="text-[14px] text-[#6e6e73]">Yüklənir…</p>
          ) : sessions.length === 0 ? (
            <p className="text-[14px] text-[#6e6e73]">Satışa yayımlanmış imtahan yoxdur.</p>
          ) : sessionId == null ? (
            <ul className="divide-y divide-[#f2f2f7]">
              {sessions.map(([id, session]) => (
                <li key={id}>
                  <button
                    type="button"
                    className="flex min-h-11 w-full items-center justify-between gap-3 py-3 text-left"
                    onClick={() => setSessionId(id)}
                  >
                    <span className="text-[15px] font-medium text-[#1d1d1f]">{session.title}</span>
                    <span className="text-[13px] text-[#6e6e73]">
                      Admin tarifi: {session.price} · {session.count} imtahan
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          ) : (
            <div className="space-y-3">
              <button type="button" className="text-[14px] font-medium text-[#007aff]" onClick={() => setSessionId(null)}>
                Sessiyalar
              </button>
              <p className="text-[15px] font-semibold text-[#1d1d1f]">
                {selected?.title}
                {selected ? ` · Admin tarifi: ${selected.price}` : ""}
              </p>
              <ul className="divide-y divide-[#f2f2f7]">
                {sessionExams.map((exam) => {
                  const listing = (listingsQ.data ?? []).find((row) => row.exam_id === exam.exam_id);
                  const fallback = listing
                    ? String(listing.default_price_amount)
                    : String(Number(exam.list_price_amount ?? 0) || "");
                  return (
                    <li key={exam.exam_id} className="space-y-2 py-3">
                      <p className="text-[15px] font-medium text-[#1d1d1f]">{exam.title}</p>
                      <p className="text-[13px] text-[#6e6e73]">
                        {examTypeLabel(exam.exam_type_slug)}
                        {` · Admin tarifi: ${Number(exam.list_price_amount ?? 0).toFixed(2)} ${exam.list_price_currency || "AZN"}`}
                      </p>
                      <div className="flex flex-wrap items-end gap-2">
                        <label className="block">
                          <span className="mb-1 block text-[13px] text-[#6e6e73]">Şagirdə satış qiyməti (AZN)</span>
                          <input
                            className="min-h-11 w-32 rounded-[12px] border-0 bg-[#e8e8ed] px-3 text-[15px]"
                            inputMode="decimal"
                            value={priceDraft[exam.exam_id] ?? fallback}
                            onChange={(e) =>
                              setPriceDraft((prev) => ({ ...prev, [exam.exam_id]: e.target.value }))
                            }
                          />
                        </label>
                        <Button
                          type="button"
                          size="sm"
                          disabled={saveMut.isPending}
                          onClick={() => {
                            const raw = Number(priceDraft[exam.exam_id] ?? fallback);
                            if (!Number.isFinite(raw) || raw < 0) {
                              setErr("Qiymət düzgün deyil");
                              return;
                            }
                            saveMut.mutate({ exam, price: raw });
                          }}
                        >
                          Qiyməti saxla
                        </Button>
                        {courseId != null ? (
                          <CourseExamTime
                            key={courseId}
                            courseId={courseId}
                            examId={exam.exam_id}
                            startsAt={exam.starts_at}
                            canEdit={isManager}
                            onSaved={(text) => {
                              setMsg(text);
                              setErr(null);
                            }}
                            onError={(text) => {
                              setErr(text);
                              setMsg(null);
                            }}
                          />
                        ) : null}
                      </div>
                    </li>
                  );
                })}
              </ul>
            </div>
          )}
        </Card>
      )}
    </div>
  );
}

type AdminSalesTab = "tarif" | "publish" | "b2c";

function AdminSalesToolPage() {
  const qc = useQueryClient();
  const [params, setParams] = useSearchParams();
  const [sessionId, setSessionId] = useState<number | "">("");

  const flagQ = useQuery({
    queryKey: ["settings", "public"],
    queryFn: getPublicSettings,
    staleTime: 60_000,
  });
  const b2cOn = Boolean(flagQ.data?.course_exam_b2c_sales_enabled);

  const tabs = useMemo<{ id: AdminSalesTab; label: string }[]>(() => {
    const out: { id: AdminSalesTab; label: string }[] = [{ id: "tarif", label: "Tarif və kurslar" }];
    if (b2cOn) {
      out.push({ id: "publish", label: "PDF yerləşdir" });
      out.push({ id: "b2c", label: "B2C nəzarət" });
    }
    return out;
  }, [b2cOn]);

  const rawTab = params.get("tab") as AdminSalesTab | null;
  const activeTab: AdminSalesTab = rawTab && tabs.some((t) => t.id === rawTab) ? rawTab : "tarif";

  const setActiveTab = (next: AdminSalesTab) => {
    const p = new URLSearchParams(params);
    if (next === "tarif") p.delete("tab");
    else p.set("tab", next);
    setParams(p, { replace: true });
  };

  useEffect(() => {
    const raw = params.get("session");
    const id = raw ? Number(raw) : NaN;
    if (Number.isFinite(id) && id > 0) setSessionId(id);
  }, [params]);
  const [msg, setMsg] = useState<{ text: string; tone: "ok" | "err" } | null>(null);
  const [previewTickets, setPreviewTickets] = useState(10);
  const [previewScans, setPreviewScans] = useState(10);

  const sessionsQ = useQuery({ queryKey: ["exam-sessions"], queryFn: () => listExamSessions() });
  const detailQ = useQuery({
    queryKey: ["exam-session", sessionId],
    queryFn: () => getExamSession(Number(sessionId)),
    enabled: sessionId !== "",
  });

  const matrix = detailQ.data?.capacity_matrix as Record<string, unknown> | undefined;
  const plan = useMemo(() => readSalesFeePlan(matrix), [matrix]);
  const stored = Boolean(matrix && matrix[SALES_FEE_PLAN_KEY] && typeof matrix[SALES_FEE_PLAN_KEY] === "object");
  const [draft, setDraft] = useState<SalesFeePlan | null>(null);
  const effective = draft ?? plan;
  const due = estimatePlatformDue(effective, previewTickets, previewScans);
  const showTickets = effective.mode === "ticket";
  const showScans = effective.mode !== "ticket";

  const saveMut = useMutation({
    mutationFn: async (next: SalesFeePlan) => {
      if (sessionId === "" || !detailQ.data) throw new Error("Sessiya yoxdur");
      const normalized: SalesFeePlan =
        next.mode === "ticket"
          ? { mode: "ticket", per_ticket_amount: next.per_ticket_amount, per_scan_amount: 0 }
          : { mode: next.mode, per_ticket_amount: 0, per_scan_amount: next.per_scan_amount };
      const active =
        normalized.mode === "ticket"
          ? normalized.per_ticket_amount > 0
          : normalized.per_scan_amount > 0;
      const nextMatrix = {
        ...((detailQ.data.capacity_matrix as Record<string, unknown>) ?? {}),
        [SALES_FEE_PLAN_KEY]: normalized,
      };
      return updateExamSession(Number(sessionId), {
        capacity_matrix: nextMatrix as ExamSession["capacity_matrix"],
        list_price_amount: normalized.mode === "ticket" ? normalized.per_ticket_amount : 0,
        resale_enabled: active,
      });
    },
    onSuccess: async () => {
      setDraft(null);
      await qc.invalidateQueries({ queryKey: ["exam-session", sessionId] });
      await qc.invalidateQueries({ queryKey: ["exam-sessions"] });
      await qc.invalidateQueries({ queryKey: ["exam-session-courses", sessionId] });
      await qc.invalidateQueries({ queryKey: ["course-pricing-summary"] });
      await qc.invalidateQueries({ queryKey: ["admin-sale-exams"] });
      setMsg({ text: "Satış tarifi saxlanıldı və kurslar üçün yayımlandı", tone: "ok" });
    },
    onError: (e) => setMsg({ text: getApiErrorMessage(e), tone: "err" }),
  });

  return (
    <div className="page-container-wide space-y-5">
      <PageHeader
        title="Satış"
        subtitle="Sessiya tarifi, PDF yerləşdirmə və B2C elan/müraciət nəzarəti."
      />

      {tabs.length > 1 ? (
        <nav
          aria-label="Satış bölmələri"
          className="flex flex-wrap gap-1 rounded-[14px] bg-[#e8e8ed] p-1"
        >
          {tabs.map((t) => (
            <button
              key={t.id}
              type="button"
              onClick={() => setActiveTab(t.id)}
              className={`min-h-10 flex-1 whitespace-nowrap rounded-[10px] px-3.5 py-2 text-[14px] font-semibold transition ${
                activeTab === t.id
                  ? "bg-white text-[#1d1d1f] shadow-sm"
                  : "text-[#6e6e73] hover:bg-white/60 hover:text-[#1d1d1f]"
              }`}
            >
              {t.label}
            </button>
          ))}
        </nav>
      ) : null}

      {activeTab === "publish" ? <ExamSalePublishPanel /> : null}
      {activeTab === "b2c" ? <AdminExamSalesPage embedded /> : null}

      {activeTab === "tarif" ? (
      <Card className="space-y-4">
        <label className="block text-[13px] font-medium text-[#6e6e73]">
          Sessiya
          <select
            className="mt-1 min-h-11 w-full max-w-xl rounded-[12px] border-0 bg-[#e8e8ed] px-3 text-[15px] outline-none focus:bg-white focus:ring-4 focus:ring-[#007aff]/20"
            value={sessionId === "" ? "" : String(sessionId)}
            disabled={sessionsQ.isLoading}
            onChange={(e) => {
              setSessionId(e.target.value ? Number(e.target.value) : "");
              setDraft(null);
              setMsg(null);
            }}
          >
            <option value="">{sessionsQ.isLoading ? "Sessiyalar yüklənir…" : "Seçin…"}</option>
            {(sessionsQ.data ?? []).map((s: ExamSession) => (
              <option key={s.id} value={s.id}>
                {s.title}
              </option>
            ))}
          </select>
        </label>

        {sessionsQ.isError ? (
          <p className="text-[14px] text-[#d70015]">Sessiyalar yüklənmədi.</p>
        ) : null}

        {sessionId === "" ? (
          <p className="text-[14px] text-[#8e8e93]">
            {sessionsQ.isLoading
              ? "Sessiyalar yüklənir…"
              : (sessionsQ.data ?? []).length === 0
                ? "Sessiya yoxdur. Əvvəlcə Cavablarda sessiya yaradın."
                : "Tarif təyin etmək üçün sessiya seçin."}
          </p>
        ) : detailQ.isLoading ? (
          <p className="text-[14px] text-[#6e6e73]">Sessiya yüklənir…</p>
        ) : detailQ.isError ? (
          <p className="text-[14px] text-[#d70015]">Sessiya açılmadı.</p>
        ) : (
          <>
            <div className="flex flex-wrap items-center gap-2">
              <Badge variant={draft ? "warning" : stored ? "success" : "neutral"}>
                {draft ? "Dəyişiklik saxlanmayıb" : stored ? "Saxlanılıb" : "Hələ saxlanmayıb"}
              </Badge>
              <span className="text-[13px] text-[#6e6e73]">{tariffLine(effective)}</span>
            </div>

            <div className="grid gap-2 sm:grid-cols-3">
              {MODE_META.map((m) => {
                const on = effective.mode === m.id;
                return (
                  <button
                    key={m.id}
                    type="button"
                    aria-pressed={on}
                    className={`rounded-[14px] px-3.5 py-3 text-left ring-1 transition ${
                      on ? "bg-white ring-[#007aff]/50" : "bg-[#f2f2f7] ring-transparent hover:bg-white"
                    }`}
                    onClick={() => setDraft({ ...effective, mode: m.id })}
                  >
                    <p className="text-[15px] font-semibold text-[#1d1d1f]">{m.label}</p>
                    <p className="mt-1 text-[12px] text-[#6e6e73]">{m.hint}</p>
                  </button>
                );
              })}
            </div>

            <div className="grid gap-3 sm:grid-cols-2">
              {showTickets ? (
                <label className="text-[13px] font-medium text-[#6e6e73]">
                  Hər biletə görə (AZN)
                  <input
                    type="number"
                    min={0}
                    step="0.01"
                    className="mt-1 min-h-11 w-full rounded-[12px] border-0 bg-[#e8e8ed] px-3 text-[15px] outline-none focus:bg-white focus:ring-4 focus:ring-[#007aff]/20"
                    value={effective.per_ticket_amount}
                    onChange={(e) =>
                      setDraft({
                        ...effective,
                        per_ticket_amount: Math.max(0, Number(e.target.value) || 0),
                      })
                    }
                  />
                </label>
              ) : null}
              {showScans ? (
                <label className="text-[13px] font-medium text-[#6e6e73]">
                  {effective.mode === "pdf_and_scan"
                    ? "PDF + skan qiyməti (AZN)"
                    : "Hər skana görə (AZN)"}
                  <input
                    type="number"
                    min={0}
                    step="0.01"
                    className="mt-1 min-h-11 w-full rounded-[12px] border-0 bg-[#e8e8ed] px-3 text-[15px] outline-none focus:bg-white focus:ring-4 focus:ring-[#007aff]/20"
                    value={effective.per_scan_amount}
                    onChange={(e) =>
                      setDraft({
                        ...effective,
                        per_ticket_amount: 0,
                        per_scan_amount: Math.max(0, Number(e.target.value) || 0),
                      })
                    }
                  />
                </label>
              ) : null}
            </div>

            <div className="rounded-[14px] bg-[#f2f2f7] px-4 py-3">
              <p className="text-[13px] font-semibold text-[#1d1d1f]">Təxmini platforma ödənişi</p>
              <p className="mt-0.5 text-[12px] text-[#6e6e73]">
                Nümunə saylarla hesab. Saxlanılan tarif sessiyada qalır.
              </p>
              <div className="mt-3 grid gap-3 sm:grid-cols-2">
                {showTickets ? (
                  <label className="text-[12px] font-medium text-[#6e6e73]">
                    Nümunə bilet sayı
                    <input
                      type="number"
                      min={0}
                      step="1"
                      className="mt-1 min-h-11 w-full rounded-[12px] border-0 bg-white px-3 text-[15px] outline-none focus:ring-4 focus:ring-[#007aff]/20"
                      value={previewTickets}
                      onChange={(e) => setPreviewTickets(Math.max(0, Math.floor(Number(e.target.value) || 0)))}
                    />
                  </label>
                ) : null}
                {showScans ? (
                  <label className="text-[12px] font-medium text-[#6e6e73]">
                    Nümunə skan sayı
                    <input
                      type="number"
                      min={0}
                      step="1"
                      className="mt-1 min-h-11 w-full rounded-[12px] border-0 bg-white px-3 text-[15px] outline-none focus:ring-4 focus:ring-[#007aff]/20"
                      value={previewScans}
                      onChange={(e) => setPreviewScans(Math.max(0, Math.floor(Number(e.target.value) || 0)))}
                    />
                  </label>
                ) : null}
              </div>
              <p className="mt-3 text-[28px] font-semibold tracking-tight text-[#1d1d1f]">
                {money(due)} AZN
              </p>
              <p className="text-[13px] text-[#6e6e73]">{breakdown(effective, previewTickets, previewScans)}</p>
              {due === 0 ? (
                <p className="mt-1 text-[12px] text-[#8e8e93]">Tarif 0-dır — bu nümunədə ödəniş yoxdur.</p>
              ) : null}
            </div>

            <Button type="button" disabled={saveMut.isPending} onClick={() => saveMut.mutate(effective)}>
              {saveMut.isPending ? "Saxlanır…" : "Tarifi saxla"}
            </Button>

            {detailQ.data?.course_id == null ? (
              <SessionCoursesPanel
                key={sessionId}
                sessionId={Number(sessionId)}
                sessionPlan={effective}
                hasUnsavedTariff={Boolean(draft)}
                onSaveTariffIfNeeded={async () => {
                  if (draft) {
                    await saveMut.mutateAsync(effective);
                  }
                }}
              />
            ) : null}
          </>
        )}

        {msg ? (
          <p className={`text-[13px] ${msg.tone === "err" ? "text-[#d70015]" : "text-[#007aff]"}`}>{msg.text}</p>
        ) : null}
      </Card>
      ) : null}

      {activeTab === "tarif" ? (
        <CoursePricingSummaryCard
          onSelectSession={(sid) => {
            setSessionId(sid);
            setDraft(null);
            setMsg(null);
          }}
        />
      ) : null}
    </div>
  );
}
