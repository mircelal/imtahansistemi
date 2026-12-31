import { useMutation, useQuery } from "@tanstack/react-query";
import { Link, useSearchParams } from "react-router-dom";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { getCourseStudentsSummary } from "../../api/courses";
import { getExam, getExamIntegrations, getExamReadiness } from "../../api/exams";
import { ensureScanSession, getScanSession, listScanResults, type ScanQuickUpload } from "../../api/scans";
import ExportPanel from "./ExportPanel";
import ImageUploader from "./ImageUploader";
import ManualCorrection from "./ManualCorrection";
import ProcessingStatus from "./ProcessingStatus";
import ResultsTable from "./ResultsTable";
import ScanBillingStrip from "./ScanBillingStrip";
import ScanExamPickerBar from "./ScanExamPickerBar";
import ScanSessionControls from "./ScanSessionControls";
import ScanTargetCoursesBar from "./ScanTargetCoursesBar";
import PageHeader from "../../components/ui/PageHeader";
import { useAuthStore } from "../../store/authStore";

/** İmtahan seçilibsə oturum avtomatikdir — yalnız 3 addım göstərilir. */
const SCAN_STEPS = ["Yükləmə", "Emal", "Yoxlama"] as const;

function parseExamFromSearch(search: string): number | null {
  const q = new URLSearchParams(search);
  const raw = q.get("exam") ?? q.get("examId") ?? "";
  const n = Number(raw);
  return Number.isFinite(n) && n > 0 ? n : null;
}

/** URL step=1..3 (görünən addım). Köhnə step=2..4 uyğunluğu saxlanılır. */
function parseDisplayStep(raw: string | null): number {
  const n = Number(raw || "1");
  if (n >= 1 && n <= 3) return n;
  if (n === 4) return 3;
  return 1;
}

export default function ScanPanelPage() {
  const user = useAuthStore((s) => s.user);
  const isAdmin = user?.role === "admin";
  const [searchParams, setSearchParams] = useSearchParams();
  const examFilter = parseExamFromSearch(searchParams.toString());
  const sessionFromUrl = Number(searchParams.get("session") || "0");
  const resultFromUrl = Number(searchParams.get("result") || "0");
  const step = parseDisplayStep(searchParams.get("step"));
  const showManualSessions = searchParams.get("sessions") === "1" || searchParams.get("manual") === "1";

  const [sessionId, setSessionId] = useState<number | null>(
    sessionFromUrl > 0 ? sessionFromUrl : null,
  );
  const [selectedResultId, setSelectedResultId] = useState<number | null>(
    resultFromUrl > 0 ? resultFromUrl : null,
  );
  const ensureAttemptedRef = useRef<number | null>(null);

  const syncUrl = useCallback(
    (patch: { step?: number; exam?: number | null; session?: number | null; sessions?: boolean }) => {
      const next = new URLSearchParams(searchParams);
      if (patch.step != null) next.set("step", String(patch.step));
      const exam = patch.exam !== undefined ? patch.exam : examFilter;
      if (exam != null) next.set("exam", String(exam));
      else next.delete("exam");
      const sid = patch.session !== undefined ? patch.session : sessionId;
      if (sid != null) next.set("session", String(sid));
      else next.delete("session");
      if (patch.sessions === true) next.set("sessions", "1");
      else if (patch.sessions === false) next.delete("sessions");
      setSearchParams(next, { replace: true });
    },
    [examFilter, searchParams, sessionId, setSearchParams],
  );

  const goStep = useCallback(
    (n: number, overrides?: { sessionId?: number | null; examId?: number | null }) => {
      syncUrl({
        step: n,
        exam: overrides?.examId !== undefined ? overrides.examId : examFilter,
        session: overrides?.sessionId !== undefined ? overrides.sessionId : sessionId,
      });
    },
    [examFilter, sessionId, syncUrl],
  );

  const handlePickExam = useCallback(
    (nextExamId: number) => {
      ensureAttemptedRef.current = null;
      setSessionId(null);
      setSelectedResultId(null);
      syncUrl({
        exam: nextExamId,
        session: null,
        step: 1,
        sessions: false,
      });
    },
    [syncUrl],
  );

  const handleQuickUpload = useCallback(
    (result: ScanQuickUpload) => {
      setSessionId(result.session.id);
      setSelectedResultId(null);
      syncUrl({
        step: 2,
        exam: result.session.exam_id,
        session: result.session.id,
      });
    },
    [syncUrl],
  );

  const ensureMut = useMutation({
    mutationFn: (examId: number) => ensureScanSession(examId),
    onSuccess: (session) => {
      setSessionId(session.id);
      setSelectedResultId(null);
      // Bitmiş partiyada nəticələr varsa birbaşa yoxlama addımına
      const openReview =
        session.status === "done" ||
        (session.processed_images > 0 && session.status !== "processing");
      goStep(openReview ? 3 : Math.max(step, 1), {
        sessionId: session.id,
        examId: session.exam_id,
      });
    },
  });

  const newBatchMut = useMutation({
    mutationFn: () => ensureScanSession(examFilter!, true),
    onSuccess: (session) => {
      setSessionId(session.id);
      setSelectedResultId(null);
      goStep(1, { sessionId: session.id, examId: session.exam_id });
    },
  });

  const sessionQ = useQuery({
    queryKey: ["scan-session", sessionId],
    queryFn: () => getScanSession(sessionId!),
    enabled: sessionId != null,
    refetchInterval: (query) => {
      const st = query.state.data?.status;
      return st === "pending" || st === "processing" ? 2000 : false;
    },
  });

  const examId = sessionQ.data?.exam_id ?? examFilter;

  const examQ = useQuery({
    queryKey: ["exam", examId],
    queryFn: () => getExam(examId!),
    enabled: examId != null,
  });

  const integrationsQ = useQuery({
    queryKey: ["exam-integrations", examId],
    queryFn: () => getExamIntegrations(examId!),
    enabled: examId != null,
  });

  const readinessQ = useQuery({
    queryKey: ["exam-readiness", examId],
    queryFn: () => getExamReadiness(examId!),
    enabled: examId != null,
  });

  const resultsQ = useQuery({
    queryKey: ["scan-results", sessionId],
    queryFn: () => listScanResults(sessionId!),
    enabled: sessionId != null,
    refetchInterval: () => {
      const st = sessionQ.data?.status;
      return st === "pending" || st === "processing" ? 3000 : false;
    },
  });

  const studentsSummaryQ = useQuery({
    queryKey: ["course-students-summary", examQ.data?.course_id],
    queryFn: () => getCourseStudentsSummary(examQ.data!.course_id!),
    enabled: examQ.data?.course_id != null,
  });

  const scanReady = readinessQ.data?.ready_for_scan ?? false;
  const sessionStatus = sessionQ.data?.status;

  const coverage = useMemo(() => {
    const rows = resultsQ.data ?? [];
    const uniqueStudents = new Set(rows.map((r) => r.student_id).filter((id): id is number => id != null)).size;
    const totalScans = rows.length;
    const courseTotal = studentsSummaryQ.data?.total;
    return { uniqueStudents, totalScans, courseTotal };
  }, [resultsQ.data, studentsSummaryQ.data]);

  const prevStatusRef = useRef<string | null>(null);

  /** Reprocess köhnə ScanResult sətirlərini silir — seçilmiş ID-ni təmizlə. */
  useEffect(() => {
    if (sessionStatus === "pending" || sessionStatus === "processing") {
      setSelectedResultId(null);
    }
    // Emal bitəndə klassik yoxlama: ilk nəticəni aç
    if (
      prevStatusRef.current &&
      (prevStatusRef.current === "pending" || prevStatusRef.current === "processing") &&
      (sessionStatus === "done" || sessionStatus === "error")
    ) {
      goStep(3);
    }
    prevStatusRef.current = sessionStatus ?? null;
  }, [sessionStatus, goStep]);

  useEffect(() => {
    const rows = resultsQ.data;
    if (!rows?.length) return;
    if (resultFromUrl > 0 && rows.some((r) => r.id === resultFromUrl)) {
      if (selectedResultId !== resultFromUrl) setSelectedResultId(resultFromUrl);
      return;
    }
    if (selectedResultId != null && rows.some((r) => r.id === selectedResultId)) return;
    const pending = rows.find((r) => r.status === "manual_review" || r.status === "error");
    setSelectedResultId(pending?.id ?? rows[0]!.id);
  }, [resultsQ.data, selectedResultId, resultFromUrl]);

  useEffect(() => {
    if (sessionFromUrl > 0 && sessionId !== sessionFromUrl) {
      setSessionId(sessionFromUrl);
      setSelectedResultId(null);
    }
  }, [sessionFromUrl, sessionId]);

  useEffect(() => {
    if (examFilter == null || sessionId != null || sessionFromUrl > 0) return;
    if (ensureAttemptedRef.current === examFilter) return;
    if (ensureMut.isPending) return;
    ensureAttemptedRef.current = examFilter;
    ensureMut.mutate(examFilter);
  }, [examFilter, sessionId, sessionFromUrl, ensureMut]);

  const sessionReady = sessionId != null;
  const bootstrapping = examFilter != null && !sessionReady && (ensureMut.isPending || !ensureMut.isError);

  const examTitle =
    examQ.data?.title ?? integrationsQ.data?.exam_title ?? sessionQ.data?.exam_title ?? (examId != null ? `İmtahan #${examId}` : null);

  const headerSubtitle = examTitle
    ? `${examTitle}${sessionId != null ? ` · partiya №${sessionId}` : ""}${
        sessionQ.data?.status ? ` · ${sessionStatusAz(sessionQ.data.status)}` : ""
      }`
    : "Sessiya və imtahanı seçib cavab kartlarını yükləyin.";

  const sessionClosed = sessionStatus === "done" || sessionStatus === "error";
  const canNewBatch = examFilter != null && sessionReady && sessionClosed;

  return (
    <div className="page-container-wide space-y-5">
      <PageHeader
        title="Skan"
        subtitle={headerSubtitle}
        action={
          canNewBatch ? (
            <button
              type="button"
              className="inline-flex min-h-11 items-center justify-center rounded-[12px] bg-[#007aff] px-4 text-[15px] font-semibold text-white hover:bg-[#0066d6] disabled:opacity-40"
              disabled={newBatchMut.isPending}
              onClick={() => newBatchMut.mutate()}
            >
              {newBatchMut.isPending ? "Açılır…" : "Yeni partiya"}
            </button>
          ) : null
        }
      />
      {newBatchMut.isError && (
        <p className="text-[13px] text-[#ff3b30]">Yeni partiya açıla bilmədi.</p>
      )}

      <ScanExamPickerBar examId={examId} onPickExam={handlePickExam} />

      {examQ.data?.stock_sheet_id != null && (
        <div className="rounded-[20px] border border-violet-200 bg-violet-50 px-5 py-4 text-[15px] text-violet-950 shadow-[0_1px_2px_rgb(0_0_0/0.06)]">
          <strong className="font-semibold">Stok cavab kartı</strong>
          <p className="mt-1 text-[13px] text-violet-900/90">
            Bu imtahan universal stok blank istifadə edir. QR kod imtahanı göstərmir — skan partiyasının düzgün imtahan
            üçün açıldığından əmin olun ({examQ.data.stock_sheet?.name ?? "stok kart"}).
          </p>
          {(() => {
            const stockQc = Number(examQ.data.stock_sheet?.max_question_count ?? 0);
            const examQc = Number(examQ.data.question_count ?? 0);
            if (stockQc > 0 && examQc > 0 && stockQc !== examQc) {
              return (
                <p className="mt-2 rounded-[12px] bg-amber-100/80 px-3 py-2 text-[13px] font-medium text-amber-950">
                  Diqqət: stok kartda {stockQc} sual yeri var, imtahanda isə {examQc} sual/açar.
                  Qiymətləndirmə imtahan açarına görə aparılır — artıq balonlar nəzərə alınmır.
                </p>
              );
            }
            return null;
          })()}
        </div>
      )}

      {bootstrapping && (
        <div className="rounded-[20px] bg-white px-5 py-4 text-[15px] text-[#1d1d1f] shadow-[0_1px_2px_rgb(0_0_0/0.06)]">
          <strong className="font-semibold">Skan hazırlanır…</strong>
          <p className="mt-1 text-[13px] text-[#6e6e73]">İmtahan üçün skan partiyası avtomatik açılır.</p>
        </div>
      )}

      {ensureMut.isError && examFilter != null && sessionId == null && (
        <div className="rounded-[20px] bg-white px-5 py-4 text-[15px] text-[#1d1d1f] shadow-[0_1px_2px_rgb(0_0_0/0.06)]">
          <strong className="font-semibold">Skan partiyası açıla bilmədi.</strong>
          <p className="mt-1 text-[13px] text-[#6e6e73]">
            {(ensureMut.error as { response?: { data?: { detail?: string } } })?.response?.data?.detail ??
              "Şəbəkə və ya icazə xətası. Yenidən cəhd edin."}
          </p>
          <button
            type="button"
            className="mt-3 inline-flex min-h-11 items-center rounded-[12px] bg-[#007aff] px-4 text-[15px] font-semibold text-white hover:bg-[#0066d6]"
            onClick={() => {
              ensureAttemptedRef.current = null;
              ensureMut.mutate(examFilter);
            }}
          >
            Yenidən cəhd et
          </button>
        </div>
      )}

      {showManualSessions && !examFilter && (
        <ScanSessionControls
          examFilter={null}
          sessionId={sessionId}
          onSessionChange={(id) => {
            setSessionId(id);
            setSelectedResultId(null);
            if (id != null) goStep(1, { sessionId: id });
          }}
        />
      )}

      {examFilter != null && sessionReady && (
        <details className="group rounded-[20px] bg-white px-4 shadow-[0_1px_2px_rgb(0_0_0/0.06)]">
          <summary className="flex cursor-pointer list-none items-center justify-between gap-3 py-3 text-[15px] font-medium text-[#1d1d1f] [&::-webkit-details-marker]:hidden">
            <span>
              Əvvəlki partiyalar
              {sessionId != null ? <span className="ml-1 font-normal text-[#6e6e73]">· №{sessionId}</span> : null}
            </span>
            <span className="text-[13px] font-normal text-[#007aff] group-open:hidden">Göstər</span>
            <span className="hidden text-[13px] font-normal text-[#007aff] group-open:inline">Gizlət</span>
          </summary>
          <div className="border-t border-[#f2f2f7] pb-4 pt-3">
            <ScanSessionControls
              examFilter={examFilter}
              sessionId={sessionId}
              onSessionChange={(id, meta) => {
                setSessionId(id);
                setSelectedResultId(null);
                if (id == null) return;
                const st = meta?.status;
                const toReview = st === "done" || st === "error";
                goStep(toReview ? 3 : 1, { sessionId: id });
              }}
            />
          </div>
        </details>
      )}

      <nav aria-label="Skan addımları" className="rounded-2xl bg-[#e8e8ed] p-1">
        <div className="flex gap-0.5">
          {SCAN_STEPS.map((label, i) => {
            const n = i + 1;
            const disabled = n > 1 && !sessionReady;
            return (
              <button
                key={label}
                type="button"
                disabled={disabled}
                onClick={() => !disabled && goStep(n)}
                className={`min-h-9 min-w-0 flex-1 whitespace-nowrap rounded-[14px] px-3 text-center text-[13px] font-semibold sm:text-[15px] ${
                  disabled
                    ? "cursor-not-allowed text-[#aeaeb2]"
                    : step === n
                      ? "bg-white text-[#1d1d1f] shadow-[0_1px_2px_rgb(0_0_0/0.08)]"
                      : "text-[#6e6e73] hover:text-[#1d1d1f]"
                }`}
              >
                {label}
              </button>
            );
          })}
        </div>
      </nav>

      {examId != null && readinessQ.data && !scanReady && (
        <div className="rounded-[20px] bg-white px-5 py-4 text-[15px] text-[#1d1d1f] shadow-[0_1px_2px_rgb(0_0_0/0.06)]">
          <strong className="font-semibold">İmtahan skan üçün hazır deyil.</strong>
          <ul className="mt-2 list-inside list-disc text-[13px] text-[#6e6e73]">
            {readinessQ.data.missing.map((m) => (
              <li key={m}>{m}</li>
            ))}
          </ul>
          {isAdmin || examQ.data?.course_id != null ? (
            <Link to={`/exams/yarat?exam=${examId}`} className="mt-2 inline-block text-[15px] font-medium text-[#007aff]">
              İmtahan quruluşuna keç
            </Link>
          ) : (
            <p className="mt-2 text-[13px] text-[#6e6e73]">Administrator cavab açarını tamamlayandan sonra yoxlaya bilərsiniz.</p>
          )}
        </div>
      )}

      {examQ.data?.course_id != null ? <ScanBillingStrip courseId={examQ.data.course_id} /> : null}

      {(step === 1 || step === 3) && sessionReady && isAdmin && examQ.data?.course_id == null ? (
        <ScanTargetCoursesBar
          sessionId={sessionId}
          targetCourseIds={sessionQ.data?.target_course_ids ?? []}
        />
      ) : null}

      {sessionId != null && coverage.totalScans > 0 && (
        <p className="px-1 text-[13px] text-[#6e6e73]">
          {coverage.uniqueStudents} unikal şagird
          {coverage.courseTotal != null ? ` / ${coverage.courseTotal} kurs şagirdi` : ""}
          {" · "}
          {coverage.totalScans} skan sətiri
        </p>
      )}

      {step === 1 && (
        <>
          <div className="rounded-[20px] bg-white p-4 shadow-[0_1px_2px_rgb(0_0_0/0.06)] sm:min-h-[220px] sm:p-6">
            <ImageUploader
              sessionId={sessionId}
              autoDetect={!sessionReady && examFilter == null}
              uploadDisabled={
                (examId != null && !scanReady && sessionReady) ||
                sessionStatus === "done" ||
                sessionStatus === "error"
              }
              sessionClosed={sessionStatus === "done" || sessionStatus === "error"}
              onQuickUpload={handleQuickUpload}
              courseId={examQ.data?.course_id ?? null}
            />
          </div>
          {sessionReady && (
            <div className="flex justify-end">
              <button
                type="button"
                className="inline-flex min-h-11 items-center rounded-[12px] bg-[#007aff] px-4 text-[15px] font-semibold text-white hover:bg-[#0066d6]"
                onClick={() => goStep(2)}
              >
                Emala keç
              </button>
            </div>
          )}
        </>
      )}

      {step === 2 && sessionReady && (
        <>
          <ProcessingStatus sessionId={sessionId} />
          <ResultsTable
            sessionId={sessionId}
            sessionStatus={sessionQ.data?.status ?? null}
            selectedResultId={selectedResultId}
            onSelectResult={(id) => {
              setSelectedResultId(id);
              if (id != null) goStep(3);
            }}
          />
          <div className="flex justify-end">
            <button
              type="button"
              className="inline-flex min-h-11 items-center rounded-[12px] bg-[#007aff] px-4 text-[15px] font-semibold text-white hover:bg-[#0066d6]"
              onClick={() => goStep(3)}
            >
              Yoxlamaya keç
            </button>
          </div>
        </>
      )}

      {step === 3 && sessionReady && (
        <>
          <ManualCorrection
            examId={examId}
            courseId={examQ.data?.course_id ?? null}
            sessionId={sessionId}
            resultId={selectedResultId}
            onSelectResult={setSelectedResultId}
          />
          <ExportPanel sessionId={sessionId} />
          {examId != null && scanReady && (
            <div className="flex justify-end">
              <Link
                to={`/reports?exam=${examId}`}
                className="inline-flex min-h-11 items-center rounded-[12px] bg-[#007aff] px-4 text-[15px] font-semibold text-white hover:bg-[#0066d6]"
              >
                Hesabata keç
              </Link>
            </div>
          )}
        </>
      )}
    </div>
  );
}

function sessionStatusAz(status: string): string {
  switch (status) {
    case "pending":
      return "yükləmə gözləyir";
    case "processing":
      return "emal olunur";
    case "done":
      return "bitib";
    case "error":
      return "xəta";
    default:
      return status;
  }
}
