import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import type { Exam } from "../../../api/exams";
import { updateExam } from "../../../api/exams";
import Badge from "../../../components/ui/Badge";
import { bakuDatetimeLocalToIso, formatDateTime, toBakuDatetimeLocal } from "../../../utils/dateFormat";
import { kindForExam, kindIsStructured } from "../sessionExamKinds";
import ToggleSwitch from "./ToggleSwitch";
import {
  examFieldGrid,
  examInput,
  examLabel,
  examPrimaryBtn,
  examSecondaryBtn,
  examSection,
  examSectionBody,
  examSectionHeader,
  examSectionHint,
  examSectionTitle
} from "./examUiTokens";

function lifecycleBadge(status: string | undefined) {
  switch (status) {
    case "scheduled":
      return <Badge variant="info">Planlaşdırılıb</Badge>;
    case "live":
      return <Badge variant="success">Keçirilir</Badge>;
    case "ended":
      return <Badge variant="warning">Bitib · kilidli</Badge>;
    default:
      return <Badge variant="neutral">Tarix yoxdur</Badge>;
  }
}

type Props = {
  examId: number;
  exam: Exam;
  isAdmin: boolean;
  linkedTicketsCount?: number;
  courseId?: number | null;
};

export default function ExamSettingsEditor({ examId, exam }: Props) {
  const qc = useQueryClient();
  const isPlatform = exam.course_id == null;
  const locked = Boolean(exam.is_locked);
  const isOnline =
    (exam.delivery_mode || "").toLowerCase() === "online" ||
    (exam.delivery_mode || "").toLowerCase() === "hybrid";
  const isSerbest = !kindIsStructured(kindForExam(exam));

  const [title, setTitle] = useState(exam.title);
  const [description, setDescription] = useState(exam.description ?? "");
  const [scheduled, setScheduled] = useState("");
  const [endsAt, setEndsAt] = useState("");
  const [quota, setQuota] = useState("");
  const [city, setCity] = useState("");
  const [venue, setVenue] = useState("");
  const [negativeMarking, setNegativeMarking] = useState(Boolean(exam.negative_marking));
  const [negativeRatio, setNegativeRatio] = useState(exam.negative_ratio ?? 0.25);
  const [maxLeaveCount, setMaxLeaveCount] = useState(
    exam.max_leave_count != null ? String(exam.max_leave_count) : "3",
  );
  const [durationMinutes, setDurationMinutes] = useState(
    exam.duration_minutes != null ? String(exam.duration_minutes) : "90",
  );
  const [timingMode, setTimingMode] = useState(exam.timing_mode === "flexible" ? "flexible" : "sync");
  const [scheduleKind, setScheduleKind] = useState<"fixed" | "anytime">(
    isOnline && exam.timing_mode === "flexible" && !exam.scheduled_at ? "anytime" : "fixed",
  );
  const [maxAttempts, setMaxAttempts] = useState(String(exam.max_attempts ?? 1));
  const [shuffleQuestions, setShuffleQuestions] = useState(Boolean(exam.shuffle_questions));
  const [shuffleOptions, setShuffleOptions] = useState(Boolean(exam.shuffle_options));
  const [navigationMode, setNavigationMode] = useState(
    exam.navigation_mode === "no_back" ? "no_back" : "free",
  );
  const [resultsPolicy, setResultsPolicy] = useState(
    exam.results_policy === "after_close" || exam.results_policy === "manual"
      ? exam.results_policy
      : "immediate",
  );
  const [questionPoolSize, setQuestionPoolSize] = useState(
    exam.question_pool_size != null ? String(exam.question_pool_size) : "",
  );

  useEffect(() => {
    setTitle(exam.title);
    setDescription(exam.description ?? "");
    setScheduled(toBakuDatetimeLocal(exam.scheduled_at));
    setEndsAt(toBakuDatetimeLocal(exam.ends_at ?? (exam.scheduled_at ? exam.effective_ends_at : null)));
    setQuota(exam.seat_quota != null ? String(exam.seat_quota) : "");
    setCity(exam.city ?? "");
    setVenue(exam.venue ?? "");
    setNegativeMarking(Boolean(exam.negative_marking));
    setNegativeRatio(exam.negative_ratio ?? 0.25);
    setMaxLeaveCount(exam.max_leave_count != null ? String(exam.max_leave_count) : "3");
    setDurationMinutes(exam.duration_minutes != null ? String(exam.duration_minutes) : "90");
    const anytime =
      isOnline && exam.timing_mode === "flexible" && !exam.scheduled_at;
    setScheduleKind(anytime ? "anytime" : "fixed");
    setTimingMode(anytime ? "flexible" : exam.timing_mode === "flexible" ? "flexible" : "sync");
    setMaxAttempts(String(exam.max_attempts ?? 1));
    setShuffleQuestions(Boolean(exam.shuffle_questions));
    setShuffleOptions(Boolean(exam.shuffle_options));
    setNavigationMode(exam.navigation_mode === "no_back" ? "no_back" : "free");
    setResultsPolicy(
      exam.results_policy === "after_close" || exam.results_policy === "manual"
        ? exam.results_policy
        : "immediate",
    );
    setQuestionPoolSize(exam.question_pool_size != null ? String(exam.question_pool_size) : "");
  }, [exam, isOnline]);

  const saveMut = useMutation({
    mutationFn: () => {
      const anytime = isOnline && scheduleKind === "anytime";
      let scheduled_at: string | null = null;
      let ends_at: string | null = null;
      if (anytime) {
        if (endsAt.trim()) {
          ends_at = bakuDatetimeLocalToIso(endsAt.trim());
          if (new Date(ends_at).getTime() <= Date.now()) {
            throw new Error("Son iştirak tarixi keçmişdə ola bilməz (Azərbaycan vaxtı).");
          }
        }
      } else {
        if (!scheduled.trim() || !endsAt.trim()) {
          throw new Error("Başlama və bitmə tarixi mütləqdir.");
        }
        scheduled_at = bakuDatetimeLocalToIso(scheduled.trim());
        ends_at = bakuDatetimeLocalToIso(endsAt.trim());
        const starts = new Date(scheduled_at);
        const ends = new Date(ends_at);
        if (ends <= starts) {
          throw new Error("Bitmə vaxtı başlama vaxtından sonra olmalıdır.");
        }
        if (ends.getTime() <= Date.now()) {
          throw new Error("Bitmə vaxtı keçmişdə ola bilməz (Azərbaycan vaxtı).");
        }
      }
      const qRaw = quota.trim();
      let seat_quota: number | null = null;
      if (qRaw !== "") {
        const n = Number(qRaw);
        if (!Number.isFinite(n) || n < 1) throw new Error("Yer limiti ən azı 1 olmalıdır.");
        seat_quota = n;
      }
      let max_leave_count: number | null | undefined;
      let duration_minutes: number | undefined;
      let max_attempts: number | undefined;
      let question_pool_size: number | null | undefined;
      if (isOnline) {
        const raw = maxLeaveCount.trim();
        if (raw === "") {
          max_leave_count = 0;
        } else {
          const n = Number(raw);
          if (!Number.isFinite(n) || n < 0 || n > 50) {
            throw new Error("Maksimum tərk sayı 0–50 aralığında olmalıdır.");
          }
          max_leave_count = Math.floor(n);
        }
        const dur = Number(durationMinutes);
        if (!Number.isFinite(dur) || dur < 1) {
          throw new Error("Onlayn imtahan üçün müddət (dəqiqə) mütləqdir.");
        }
        duration_minutes = Math.floor(dur);
        const att = Number(maxAttempts);
        if (!Number.isFinite(att) || att < 1 || att > 10) {
          throw new Error("Cəhd sayı 1–10 aralığında olmalıdır.");
        }
        max_attempts = Math.floor(att);
        const poolRaw = questionPoolSize.trim();
        if (poolRaw === "") {
          question_pool_size = null;
        } else {
          const pn = Number(poolRaw);
          if (!Number.isFinite(pn) || pn < 1) {
            throw new Error("Hovuzdan sual sayı ən azı 1 olmalıdır.");
          }
          question_pool_size = Math.floor(pn);
        }
      }
      if (!isOnline) {
        return updateExam(examId, {
          title: title.trim(),
          ...(isSerbest
            ? {
                negative_marking: negativeMarking,
                negative_ratio: negativeMarking ? negativeRatio : 0,
              }
            : {}),
        });
      }
      return updateExam(examId, {
        title: title.trim(),
        description: description.trim() || undefined,
        scheduled_at,
        ends_at,
        seat_quota,
        city: city.trim() || null,
        venue: venue.trim() || null,
        ...(isSerbest
          ? {
              negative_marking: negativeMarking,
              negative_ratio: negativeMarking ? negativeRatio : 0,
            }
          : {}),
        max_leave_count,
        duration_minutes,
        timing_mode: anytime ? "flexible" : timingMode,
        max_attempts,
        shuffle_questions: shuffleQuestions,
        shuffle_options: shuffleOptions,
        navigation_mode: navigationMode,
        results_policy: resultsPolicy,
        question_pool_size,
      });
    },
    onSuccess: async () => {
      await qc.invalidateQueries({ queryKey: ["exam", examId] });
      await qc.invalidateQueries({ queryKey: ["exams"] });
      await qc.invalidateQueries({ queryKey: ["exam-integrations", examId] });
    }
  });

  const renderSave = () =>
    !locked ? (
      <div className="flex flex-wrap gap-2 pt-1">
        <button
          type="button"
          disabled={saveMut.isPending}
          className={examPrimaryBtn}
          onClick={() =>
            saveMut.mutate(undefined, {
              onError: (e) => window.alert(e instanceof Error ? e.message : "Xəta")
            })
          }
        >
          {saveMut.isPending ? "Saxlanır…" : "Saxla"}
        </button>
        {saveMut.isSuccess ? <span className="self-center text-[13px] text-emerald-600">Saxlandı</span> : null}
      </div>
    ) : null;

  if (!isOnline) {
    return (
      <div className={examSection}>
        <div className={`${examSectionHeader} flex flex-wrap items-center justify-between gap-2`}>
          <div>
            <p className={examSectionTitle}>Parametrlər</p>
            <p className="text-[13px] text-[#6e6e73]">№{examId}</p>
          </div>
          {!exam.is_active ? <Badge variant="warning">Deaktiv</Badge> : null}
        </div>
        <div className={`${examSectionBody} space-y-3`}>
          {locked ? (
            <div className="rounded-[12px] bg-amber-50 px-3 py-2.5 text-[13px] text-amber-950">
              İmtahan parametrləri kilidlidir.
            </div>
          ) : null}
          <label className={examLabel}>
            Başlıq
            <input
              className={examInput}
              value={title}
              disabled={locked}
              onChange={(e) => setTitle(e.target.value)}
            />
          </label>
          {!locked && isSerbest ? (
            <>
              <div className="flex items-center justify-between gap-3 rounded-[12px] bg-[#f2f2f7] px-3 py-2.5">
                <p className="text-[15px] font-medium text-[#1d1d1f]">Səhv cavab üçün mənfi bal</p>
                <ToggleSwitch
                  checked={negativeMarking}
                  onChange={(on) => {
                    setNegativeMarking(on);
                    if (on && (!negativeRatio || negativeRatio <= 0)) {
                      setNegativeRatio(0.25);
                    }
                  }}
                />
              </div>
              {negativeMarking ? (
                <label className={examLabel}>
                  Mənfi nisbət (məs. 0.25 = 4 səhv 1 düzü aparır)
                  <input
                    type="number"
                    step="0.05"
                    min={0}
                    max={1}
                    className={examInput}
                    value={negativeRatio}
                    disabled={locked}
                    onChange={(e) => setNegativeRatio(Number(e.target.value))}
                  />
                </label>
              ) : null}
            </>
          ) : null}
          {renderSave()}
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <div className={examSection}>
        <div className={`${examSectionHeader} flex flex-wrap items-center justify-between gap-2`}>
          <div>
            <p className={examSectionTitle}>Tədbir</p>
            <p className="text-[13px] text-[#6e6e73]">№{examId}</p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {lifecycleBadge(exam.lifecycle_status)}
            {isPlatform ? <Badge variant="info">Ümumi</Badge> : <Badge variant="neutral">Kurs</Badge>}
            {!exam.is_active ? <Badge variant="warning">Deaktiv</Badge> : null}
            <Link to={`/exams/${examId}/dashboard`} className={examSecondaryBtn}>
              Dashboard
            </Link>
          </div>
        </div>
        <div className={`${examSectionBody} space-y-3`}>
          {locked ? (
            <div className="rounded-[12px] bg-amber-50 px-3 py-2.5 text-[13px] text-amber-950">
              İmtahan{" "}
              {exam.effective_ends_at ? formatDateTime(exam.effective_ends_at) : "bitmə vaxtı"}
              -da başa çatıb. Parametrlər kilidlidir.
            </div>
          ) : null}
          <label className={examLabel}>
            Başlıq
            <input
              className={examInput}
              value={title}
              disabled={locked}
              onChange={(e) => setTitle(e.target.value)}
            />
          </label>
          {isOnline ? (
            <div className="flex rounded-[12px] bg-[#e8e8ed] p-1">
              <button
                type="button"
                disabled={locked}
                className={`flex-1 rounded-[10px] py-2 text-[13px] font-semibold ${
                  scheduleKind === "fixed" ? "bg-white text-[#1d1d1f] shadow-sm" : "text-[#6e6e73]"
                }`}
                onClick={() => setScheduleKind("fixed")}
              >
                Planlı
              </button>
              <button
                type="button"
                disabled={locked}
                className={`flex-1 rounded-[10px] py-2 text-[13px] font-semibold ${
                  scheduleKind === "anytime" ? "bg-white text-[#1d1d1f] shadow-sm" : "text-[#6e6e73]"
                }`}
                onClick={() => {
                  setScheduleKind("anytime");
                  setTimingMode("flexible");
                  setScheduled("");
                }}
              >
                Vaxtsız
              </button>
            </div>
          ) : null}
          <div className={examFieldGrid(2)}>
            {scheduleKind !== "anytime" ? (
              <>
                <label className={examLabel}>
                  Başlama
                  <input
                    type="datetime-local"
                    className={examInput}
                    value={scheduled}
                    disabled={locked}
                    onChange={(e) => setScheduled(e.target.value)}
                  />
                </label>
                <label className={examLabel}>
                  Bitmə
                  <input
                    type="datetime-local"
                    className={examInput}
                    value={endsAt}
                    disabled={locked}
                    onChange={(e) => setEndsAt(e.target.value)}
                  />
                </label>
              </>
            ) : (
              <label className={`${examLabel} sm:col-span-2`}>
                Son iştirak (istəyə bağlı)
                <input
                  type="datetime-local"
                  className={examInput}
                  value={endsAt}
                  disabled={locked}
                  onChange={(e) => setEndsAt(e.target.value)}
                />
              </label>
            )}
            <label className={examLabel}>
              Yer limiti
              <input
                type="number"
                min={1}
                className={examInput}
                placeholder="Limitsiz"
                value={quota}
                disabled={locked}
                onChange={(e) => setQuota(e.target.value)}
              />
            </label>
            <label className={examLabel}>
              Şəhər
              <input className={examInput} value={city} disabled={locked} onChange={(e) => setCity(e.target.value)} />
            </label>
            <label className={`${examLabel} sm:col-span-2`}>
              Məkan
              <input className={examInput} value={venue} disabled={locked} onChange={(e) => setVenue(e.target.value)} />
            </label>
          </div>
          {renderSave()}
        </div>
      </div>

      <details className="group overflow-hidden rounded-2xl bg-white shadow-sm ring-1 ring-slate-200/70">
        <summary className="flex cursor-pointer list-none items-center justify-between px-4 py-3 text-[15px] font-medium text-[#1d1d1f] sm:px-5 [&::-webkit-details-marker]:hidden">
          Əlavə parametrlər
          <span className="text-[15px] text-[#8e8e93] transition group-open:rotate-90">›</span>
        </summary>
        <div className={`${examSectionBody} space-y-3 border-t border-slate-100`}>
          <label className={examLabel}>
            Təsvir
            <input
              className={examInput}
              value={description}
              disabled={locked}
              onChange={(e) => setDescription(e.target.value)}
            />
          </label>
          {isOnline ? (
            <div className={examFieldGrid(2)}>
              <label className={examLabel}>
                Müddət (dəqiqə)
                <input
                  type="number"
                  min={1}
                  max={600}
                  className={examInput}
                  value={durationMinutes}
                  disabled={locked}
                  onChange={(e) => setDurationMinutes(e.target.value)}
                />
              </label>
              <label className={examLabel}>
                Maksimum tərk sayı
                <input
                  type="number"
                  min={0}
                  max={50}
                  className={examInput}
                  value={maxLeaveCount}
                  disabled={locked}
                  onChange={(e) => setMaxLeaveCount(e.target.value)}
                />
              </label>
            </div>
          ) : null}
          {isOnline ? (
            <div className="space-y-3">
              <div className={examFieldGrid(2)}>
                <label className={examLabel}>
                  Taymer
                  <select
                    className={examInput}
                    value={scheduleKind === "anytime" ? "flexible" : timingMode}
                    disabled={locked || scheduleKind === "anytime"}
                    onChange={(e) => setTimingMode(e.target.value as "sync" | "flexible")}
                  >
                    <option value="sync">Sinxron</option>
                    <option value="flexible">Çevik</option>
                  </select>
                </label>
                <label className={examLabel}>
                  Cəhd sayı
                  <input
                    type="number"
                    min={1}
                    max={10}
                    className={examInput}
                    value={maxAttempts}
                    disabled={locked}
                    onChange={(e) => setMaxAttempts(e.target.value)}
                  />
                </label>
                <label className={examLabel}>
                  Naviqasiya
                  <select
                    className={examInput}
                    value={navigationMode}
                    disabled={locked}
                    onChange={(e) => setNavigationMode(e.target.value as "free" | "no_back")}
                  >
                    <option value="free">Sərbəst</option>
                    <option value="no_back">Geri qadağan</option>
                  </select>
                </label>
                <label className={examLabel}>
                  Nəticə
                  <select
                    className={examInput}
                    value={resultsPolicy}
                    disabled={locked}
                    onChange={(e) =>
                      setResultsPolicy(e.target.value as "immediate" | "after_close" | "manual")
                    }
                  >
                    <option value="immediate">Dərhal</option>
                    <option value="after_close">Bitəndən sonra</option>
                    <option value="manual">Admin əl ilə</option>
                  </select>
                </label>
                <label className={examLabel}>
                  Hovuzdan sual sayı
                  <input
                    type="number"
                    min={1}
                    className={examInput}
                    placeholder="Hamısı"
                    value={questionPoolSize}
                    disabled={locked}
                    onChange={(e) => setQuestionPoolSize(e.target.value)}
                  />
                </label>
              </div>
              {!locked ? (
                <div className="flex flex-wrap gap-4">
                  <label className="flex items-center gap-2 text-[15px] text-[#1d1d1f]">
                    <input
                      type="checkbox"
                      checked={shuffleQuestions}
                      onChange={(e) => setShuffleQuestions(e.target.checked)}
                    />
                    Sualları qarışdır
                  </label>
                  <label className="flex items-center gap-2 text-[15px] text-[#1d1d1f]">
                    <input
                      type="checkbox"
                      checked={shuffleOptions}
                      onChange={(e) => setShuffleOptions(e.target.checked)}
                    />
                    Variantları qarışdır
                  </label>
                </div>
              ) : null}
              {exam.results_published_at ? (
                <p className="text-[13px] text-emerald-700">
                  Nəticələr yayımlandı: {formatDateTime(exam.results_published_at)}
                </p>
              ) : null}
            </div>
          ) : null}

          {!locked && isSerbest ? (
            <>
              <div className="flex items-center justify-between gap-3 rounded-[12px] bg-[#f2f2f7] px-3 py-2.5">
                <p className="text-[15px] font-medium text-[#1d1d1f]">Səhv cavab üçün mənfi bal</p>
                <ToggleSwitch
                  checked={negativeMarking}
                  onChange={(on) => {
                    setNegativeMarking(on);
                    if (on && (!negativeRatio || negativeRatio <= 0)) {
                      setNegativeRatio(0.25);
                    }
                  }}
                />
              </div>
              {negativeMarking ? (
                <label className={examLabel}>
                  Mənfi nisbət (məs. 0.25 = 4 səhv 1 düzü aparır)
                  <input
                    type="number"
                    step="0.05"
                    min={0}
                    max={1}
                    className={examInput}
                    value={negativeRatio}
                    disabled={locked}
                    onChange={(e) => setNegativeRatio(Number(e.target.value))}
                  />
                </label>
              ) : null}
            </>
          ) : null}
        </div>
      </details>
    </div>
  );
}
