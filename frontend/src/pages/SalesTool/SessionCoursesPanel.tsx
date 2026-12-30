import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { listCourses, type Course } from "../../api/courses";
import { getSessionCourses, putSessionCourses, type SessionCourse } from "../../api/examSessions";
import { getApiErrorMessage } from "../../api/answerSheets";
import Button from "../../components/ui/Button";
import Badge from "../../components/ui/Badge";
import type { SalesFeePlan } from "./salesFeePlan";

type Props = {
  sessionId: number;
  sessionPlan?: SalesFeePlan;
  hasUnsavedTariff?: boolean;
  onSaveTariffIfNeeded?: () => Promise<void>;
};

type CourseMode = "session_default" | "ticket" | "pdf_and_scan" | "scan_only";

function modeLabel(mode: string | undefined, fallbackMode?: string): string {
  if (mode === "ticket") return "Biletə görə";
  if (mode === "pdf_and_scan") return "PDF + skan";
  if (mode === "scan_only") return "Yalnız skan";
  if (fallbackMode === "ticket") return "Ümumi (Biletə görə)";
  if (fallbackMode === "pdf_and_scan") return "Ümumi (PDF + skan)";
  if (fallbackMode === "scan_only") return "Ümumi (Yalnız skan)";
  return "Ümumi tarif";
}

function saleTypeBadge(st: string) {
  if (st === "ticket") return { text: "Biletə görə", variant: "info" as const };
  if (st === "pdf_and_scan") return { text: "PDF + skan", variant: "success" as const };
  if (st === "scan_only") return { text: "Yalnız skan", variant: "warning" as const };
  return { text: st, variant: "neutral" as const };
}

function inferMode(r: SessionCourse): CourseMode {
  if (r.effective_mode && ["session_default", "ticket", "pdf_and_scan", "scan_only"].includes(r.effective_mode)) {
    return r.effective_mode as CourseMode;
  }
  if (r.per_ticket_amount == null && r.per_scan_amount == null) return "session_default";
  const t = Number(r.per_ticket_amount ?? 0);
  const s = Number(r.per_scan_amount ?? 0);
  if (t > 0 && s > 0) return "pdf_and_scan";
  if (s > 0 && t <= 0) return "scan_only";
  if (t > 0 && s <= 0) return "ticket";
  if (r.per_scan_amount != null && r.per_ticket_amount == null) return "scan_only";
  if (r.per_ticket_amount != null && r.per_scan_amount == null) return "ticket";
  return "pdf_and_scan";
}

export default function SessionCoursesPanel({
  sessionId,
  sessionPlan,
  hasUnsavedTariff,
  onSaveTariffIfNeeded,
}: Props) {
  const qc = useQueryClient();
  const coursesQ = useQuery({ queryKey: ["courses"], queryFn: listCourses });
  const rowsQ = useQuery({
    queryKey: ["exam-session-courses", sessionId],
    queryFn: () => getSessionCourses(sessionId),
  });
  const [draft, setDraft] = useState<SessionCourse[] | null>(null);
  const [expandedIds, setExpandedIds] = useState<number[]>([]);
  const [msg, setMsg] = useState<{ text: string; tone: "ok" | "err" } | null>(null);
  const rows = draft ?? rowsQ.data ?? [];
  const courses = (coursesQ.data ?? []).filter((c: Course) => c.is_active !== false);
  const nameOf = (r: SessionCourse) =>
    (coursesQ.data ?? []).find((c) => c.id === r.course_id)?.name ?? r.course_name ?? `Kurs #${r.course_id}`;
  const available = courses.filter((c) => !rows.some((r) => r.course_id === c.id));

  const saveMut = useMutation({
    mutationFn: async () => {
      if (onSaveTariffIfNeeded) {
        await onSaveTariffIfNeeded();
      }
      return putSessionCourses(
        sessionId,
        rows.map((r) => {
          const m = inferMode(r);
          return {
            course_id: r.course_id,
            per_ticket_amount: m === "ticket" ? r.per_ticket_amount : m === "session_default" ? null : 0,
            per_scan_amount:
              m === "pdf_and_scan" || m === "scan_only"
                ? r.per_scan_amount
                : m === "session_default"
                  ? null
                  : 0,
            effective_mode: m === "session_default" ? undefined : m,
            check_enabled: r.check_enabled !== false,
          };
        }),
      );
    },
    onSuccess: async () => {
      setDraft(null);
      await qc.invalidateQueries({ queryKey: ["exam-session-courses", sessionId] });
      await qc.invalidateQueries({ queryKey: ["exam-session", sessionId] });
      await qc.invalidateQueries({ queryKey: ["course-pricing-summary"] });
      await qc.invalidateQueries({ queryKey: ["admin-sale-exams"] });
      setMsg({
        text: "Tarif və kurslar saxlanıldı — seçilmiş kurslar üçün həm kassada, həm şagirdə satışda aktivdir",
        tone: "ok",
      });
    },
    onError: (e) => setMsg({ text: getApiErrorMessage(e), tone: "err" }),
  });

  const updateRow = (courseId: number, patch: Partial<SessionCourse>) => {
    setMsg(null);
    setDraft(rows.map((x) => (x.course_id === courseId ? { ...x, ...patch } : x)));
  };

  const applyMode = (r: SessionCourse, nextMode: CourseMode) => {
    const defT = sessionPlan?.per_ticket_amount ?? 0;
    const defS = sessionPlan?.per_scan_amount ?? 0;
    const currentSingle =
      r.per_scan_amount != null && r.per_scan_amount > 0
        ? r.per_scan_amount
        : r.per_ticket_amount != null && r.per_ticket_amount > 0
          ? r.per_ticket_amount
          : null;
    if (nextMode === "session_default") {
      updateRow(r.course_id, {
        effective_mode: "session_default",
        per_ticket_amount: null,
        per_scan_amount: null,
      });
    } else if (nextMode === "ticket") {
      updateRow(r.course_id, {
        effective_mode: "ticket",
        per_ticket_amount: currentSingle ?? defT,
        per_scan_amount: 0,
      });
    } else {
      updateRow(r.course_id, {
        effective_mode: nextMode,
        per_ticket_amount: 0,
        per_scan_amount: currentSingle ?? defS,
      });
    }
  };

  const toggleExpand = (cid: number) => {
    setExpandedIds((prev) => (prev.includes(cid) ? prev.filter((x) => x !== cid) : [...prev, cid]));
  };

  return (
    <div className="space-y-3 rounded-[14px] bg-[#f2f2f7] px-4 py-3">
      <div className="flex flex-wrap items-center gap-2">
        <p className="text-[13px] font-semibold text-[#1d1d1f]">Satan kurslar</p>
        <Badge variant={draft ? "warning" : rows.length ? "success" : "neutral"}>
          {draft ? "Dəyişiklik saxlanmayıb" : rows.length ? `${rows.length} kurs` : "Bütün kurslar"}
        </Badge>
      </div>
      <p className="text-[12px] text-[#6e6e73]">
        Kurs seçilməyibsə bütün kurslar satır. Hər kurs üçün ayrıca satış növü (Biletə görə / PDF + skan / Yalnız skan)
        təyin edə və həmin kursa bu sessiyadan hansı imtahanların satıldığını görə bilərsiniz. PDF kitabça yalnız
        «PDF + skan» növündə açılır. Kursun yoxlaması üçün onun «Skan» menyusu da açıq olmalıdır.
      </p>

      {rowsQ.isLoading ? (
        <p className="text-[13px] text-[#6e6e73]">Yüklənir…</p>
      ) : rowsQ.isError ? (
        <p className="text-[13px] text-[#d70015]">Kurslar yüklənmədi.</p>
      ) : (
        <>
          {rows.length ? (
            <div className="space-y-2.5">
              {rows.map((r) => {
                const mode = inferMode(r);
                const soldExams = r.sold_exams ?? [];
                const isExpanded = expandedIds.includes(r.course_id);
                const detected = r.detected_sale_types ?? [];
                const hasActivity = soldExams.length > 0;

                return (
                  <div
                    key={r.course_id}
                    className="space-y-2.5 rounded-[12px] bg-white p-3 shadow-[0_1px_2px_rgb(0_0_0/0.04)]"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-2">
                        <p className="text-[14px] font-semibold text-[#1d1d1f]">{nameOf(r)}</p>
                        <Badge
                          variant={
                            mode === "ticket"
                              ? "info"
                              : mode === "pdf_and_scan"
                                ? "success"
                                : mode === "scan_only"
                                  ? "warning"
                                  : "neutral"
                          }
                        >
                          {modeLabel(mode, sessionPlan?.mode)}
                        </Badge>
                        {detected.map((st) => {
                          const b = saleTypeBadge(st);
                          return (
                            <Badge key={st} variant={b.variant}>
                              Satılıb: {b.text}
                            </Badge>
                          );
                        })}
                        {!hasActivity ? (
                          <span className="text-[12px] text-[#8e8e93]">Hələ faktiki satış yoxdur</span>
                        ) : (
                          <span className="text-[12px] font-medium text-[#248a3d] tabular-nums">
                            {(r.total_platform_revenue ?? 0).toFixed(2)} AZN
                            {r.sold_pdf_count ? ` · ${r.sold_pdf_count} PDF` : ""}
                            {r.sold_ticket_count ? ` · ${r.sold_ticket_count} bilet` : ""}
                            {r.sold_scan_sheets ? ` · ${r.sold_scan_sheets} skan` : ""}
                          </span>
                        )}
                      </div>

                      <div className="flex items-center gap-1.5">
                        {hasActivity ? (
                          <button
                            type="button"
                            onClick={() => toggleExpand(r.course_id)}
                            className="min-h-9 rounded-[9px] bg-[#f2f2f7] px-2.5 text-[12px] font-medium text-[#1d1d1f] hover:bg-[#e5e5ea]"
                          >
                            {isExpanded
                              ? "İmtahanları gizlət ▲"
                              : `Satılan imtahanlar (${soldExams.length}) ▼`}
                          </button>
                        ) : null}
                        <button
                          type="button"
                          className="min-h-9 rounded-[9px] px-2.5 text-[13px] font-medium text-[#d70015] hover:bg-[#ff3b30]/10"
                          onClick={() => {
                            setMsg(null);
                            setDraft(rows.filter((x) => x.course_id !== r.course_id));
                          }}
                        >
                          Sil
                        </button>
                      </div>
                    </div>

                    {/* Kurs üzrə satış növü və fərdi tarif */}
                    <div className="flex flex-wrap items-center gap-2 border-t border-slate-100 pt-2">
                      <label className="flex items-center gap-1.5 text-[12px] text-[#6e6e73]">
                        <span>Satış növü:</span>
                        <select
                          value={mode}
                          onChange={(e) => applyMode(r, e.target.value as CourseMode)}
                          className="min-h-9 rounded-[9px] border border-slate-200 bg-[#f9f9fb] px-2.5 text-[13px] font-medium text-[#1d1d1f]"
                        >
                          <option value="session_default">
                            Ümumi tarif ({modeLabel(sessionPlan?.mode)})
                          </option>
                          <option value="ticket">Biletə görə</option>
                          <option value="pdf_and_scan">PDF + skan</option>
                          <option value="scan_only">Yalnız skan</option>
                        </select>
                      </label>

                      {(() => {
                        const activeMode: "ticket" | "pdf_and_scan" | "scan_only" =
                          mode === "session_default"
                            ? (sessionPlan?.mode ?? "ticket")
                            : mode;
                        const isTicket = activeMode === "ticket";
                        const labelText =
                          activeMode === "ticket"
                            ? "Qiymət / bilet (AZN):"
                            : activeMode === "pdf_and_scan"
                              ? "Qiymət / PDF + skan (AZN):"
                              : "Qiymət / skan (AZN):";
                        const defaultVal = isTicket
                          ? (sessionPlan?.per_ticket_amount ?? 0)
                          : (sessionPlan?.per_scan_amount ?? 0);
                        const inputVal =
                          mode === "session_default"
                            ? ""
                            : isTicket
                              ? (r.per_ticket_amount ?? "")
                              : (r.per_scan_amount ?? "");
                        return (
                          <label className="flex items-center gap-1.5 text-[12px] text-[#6e6e73]">
                            <span>{labelText}</span>
                            <input
                              type="number"
                              min={0}
                              step="0.01"
                              placeholder={
                                mode === "session_default"
                                  ? `${defaultVal.toFixed(2)}`
                                  : "0.00"
                              }
                              value={inputVal}
                              onChange={(e) => {
                                const raw = e.target.value;
                                if (raw === "") {
                                  if (mode === "session_default") {
                                    updateRow(r.course_id, {
                                      per_ticket_amount: null,
                                      per_scan_amount: null,
                                    });
                                  } else {
                                    updateRow(r.course_id, {
                                      effective_mode: activeMode,
                                      per_ticket_amount: 0,
                                      per_scan_amount: 0,
                                    });
                                  }
                                  return;
                                }
                                const val = Math.max(0, Number(raw) || 0);
                                updateRow(r.course_id, {
                                  effective_mode: activeMode,
                                  per_ticket_amount: isTicket ? val : 0,
                                  per_scan_amount: isTicket ? 0 : val,
                                });
                              }}
                              className="min-h-9 w-24 rounded-[9px] border border-slate-200 bg-[#f9f9fb] px-2 text-[13px] tabular-nums text-[#1d1d1f]"
                            />
                          </label>
                        );
                      })()}
                      <label className="flex min-h-9 cursor-pointer items-center gap-1.5 text-[12px] text-[#1d1d1f]">
                        <input
                          type="checkbox"
                          checked={r.check_enabled !== false}
                          onChange={(e) => updateRow(r.course_id, { check_enabled: e.target.checked })}
                        />
                        Kurs özü yoxlaya bilər
                      </label>
                    </div>

                    {/* Bu sessiyadan kursa satılan imtahanların siyahısı */}
                    {isExpanded && hasActivity ? (
                      <div className="space-y-1.5 rounded-[10px] bg-[#f9f9fb] p-2.5">
                        {soldExams.map((ex) => (
                          <div
                            key={ex.exam_id}
                            className="flex flex-wrap items-center justify-between gap-2 rounded-[8px] bg-white px-2.5 py-2 text-[12px]"
                          >
                            <div className="flex flex-wrap items-center gap-1.5">
                              <span className="font-semibold text-[#1d1d1f]">{ex.exam_title}</span>
                              {ex.sale_types.map((st) => {
                                const b = saleTypeBadge(st);
                                return (
                                  <Badge key={st} variant={b.variant}>
                                    {b.text}
                                  </Badge>
                                );
                              })}
                            </div>
                            <div className="flex flex-wrap items-center gap-3 tabular-nums text-[#6e6e73]">
                              {ex.has_pdf ? (
                                <span>
                                  PDF: <strong className="text-[#1d1d1f]">{ex.pdf_amount.toFixed(2)} AZN</strong>
                                </span>
                              ) : null}
                              {ex.ticket_count > 0 ? (
                                <span>
                                  Bilet: <strong className="text-[#1d1d1f]">{ex.ticket_count} ədəd</strong> (
                                  {ex.ticket_platform_amount.toFixed(2)} AZN)
                                </span>
                              ) : null}
                              {ex.scan_sheets > 0 ? (
                                <span>
                                  Skan: <strong className="text-[#1d1d1f]">{ex.scan_sheets} vərəq</strong> (
                                  {ex.scan_amount.toFixed(2)} AZN)
                                </span>
                              ) : null}
                              {ex.has_check_grant && !ex.has_pdf && ex.scan_sheets === 0 ? (
                                <span className="text-[#007aff]">Yoxlama icazəsi aktivdir</span>
                              ) : null}
                            </div>
                          </div>
                        ))}
                      </div>
                    ) : null}
                  </div>
                );
              })}
            </div>
          ) : null}

          <div className="flex flex-wrap items-center gap-2">
            <select
              aria-label="Kurs əlavə et"
              className="min-h-10 max-w-sm flex-1 rounded-[10px] border-0 bg-white px-3 text-[14px] outline-none focus:ring-4 focus:ring-[#007aff]/20"
              value=""
              disabled={coursesQ.isLoading || available.length === 0}
              onChange={(e) => {
                const id = Number(e.target.value);
                if (!id) return;
                setMsg(null);
                setDraft([
                  ...rows,
                  {
                    course_id: id,
                    per_ticket_amount: null,
                    per_scan_amount: null,
                    effective_mode: "session_default",
                  },
                ]);
              }}
            >
              <option value="">
                {coursesQ.isLoading
                  ? "Kurslar yüklənir…"
                  : available.length
                    ? "Kurs əlavə et…"
                    : "Bütün kurslar seçilib"}
              </option>
              {available.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </select>
            <Button
              type="button"
              disabled={(!draft && !hasUnsavedTariff) || saveMut.isPending}
              onClick={() => saveMut.mutate()}
            >
              {saveMut.isPending
                ? "Saxlanır…"
                : hasUnsavedTariff
                  ? "Tarifi və kursları saxla"
                  : "Kursları saxla"}
            </Button>
          </div>
        </>
      )}

      {msg ? (
        <p className={`text-[13px] ${msg.tone === "err" ? "text-[#d70015]" : "text-[#007aff]"}`}>{msg.text}</p>
      ) : null}
    </div>
  );
}
