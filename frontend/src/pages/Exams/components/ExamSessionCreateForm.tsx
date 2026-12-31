import { useEffect, useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { listCourses } from "../../../api/courses";
import { getApiErrorMessage } from "../../../api/answerSheets";
import { createExamSession, type SessionGradeSpec } from "../../../api/examSessions";
import { useAuthStore } from "../../../store/authStore";
import { bakuDatetimeLocalToIso } from "../../../utils/dateFormat";
import {
  examInput,
  examLabel,
  examPrimaryBtn,
  examSecondaryBtn,
  examSection,
  examSectionBody,
} from "./examUiTokens";

const LANG_OPTIONS = [
  { id: "az" as const, label: "Azərbaycan" },
  { id: "rus" as const, label: "Rus" },
];

type Lang = "az" | "rus";

type ExamKind =
  | "buraxilis_9"
  | "buraxilis_10_11"
  | "blok"
  | "monitorinq_4"
  | "monitorinq_6"
  | "serbest_1"
  | "serbest_2"
  | "serbest_3"
  | "serbest_4";

const SERBEST_SUMMARY =
  "1–11-ci siniflər · hər sinfin sual sayını, variantı və bal cədvəlini ayrıca tənzimləyin";

function makeSerbestKind(id: ExamKind, label: string): KindDef {
  return {
    id,
    label,
    badge: "Sərbəst",
    summary: SERBEST_SUMMARY,
    allGrades: [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11],
    defaultQuestionCount: 60,
    defaultOptions: 4,
    examCategory: "sinif",
    editableStructure: true,
  };
}

type KindDef = {
  id: ExamKind;
  label: string;
  badge: string;
  summary: string;
  allGrades: number[];
  defaultQuestionCount: number;
  defaultOptions: number;
  examCategory: string;
  editableStructure?: boolean;
};

const EXAM_KINDS: KindDef[] = [
  {
    id: "buraxilis_9",
    label: "9-buraxılış",
    badge: "DİM",
    summary: "81 tapşırıq · Az 30 + Riyaz 25 + Xarici 26 · 5 variant · DİM buraxılış cədvəli avtomatik",
    allGrades: [9],
    defaultQuestionCount: 81,
    defaultOptions: 5,
    examCategory: "buraxilis",
  },
  {
    id: "buraxilis_10_11",
    label: "10-11 buraxılış",
    badge: "DİM",
    summary: "81 tapşırıq · Tədris dili + Riyaziyyat + Xarici dil · 5 variant · DİM buraxılış cədvəli avtomatik",
    allGrades: [10, 11],
    defaultQuestionCount: 81,
    defaultOptions: 5,
    examCategory: "buraxilis",
  },
  {
    id: "blok",
    label: "BLOK",
    badge: "DİM",
    summary: "90 tapşırıq · 3 fənn × 30 · 5 variant · Blok hesablama qaydası avtomatik",
    allGrades: [8, 9, 10, 11],
    defaultQuestionCount: 90,
    defaultOptions: 5,
    examCategory: "blok",
  },
  {
    id: "monitorinq_4",
    label: "4-monitorinq",
    badge: "Monitorinq",
    summary: "ARTİ IV · 60 sual · hər düzgün 1 bal, mənfi yox",
    allGrades: [4],
    defaultQuestionCount: 60,
    defaultOptions: 4,
    examCategory: "sinif",
  },
  {
    id: "monitorinq_6",
    label: "6-monitorinq",
    badge: "Monitorinq",
    summary: "ARTİ VI · 75 sual · hər düzgün 1 bal, mənfi yox",
    allGrades: [6],
    defaultQuestionCount: 75,
    defaultOptions: 4,
    examCategory: "sinif",
  },
  makeSerbestKind("serbest_1", "Sərbəst-1"),
  makeSerbestKind("serbest_2", "Sərbəst-2"),
  makeSerbestKind("serbest_3", "Sərbəst-3"),
  makeSerbestKind("serbest_4", "Sərbəst-4"),
];

type KindConfig = {
  grades: number[];
  langs: Lang[];
  questionCount: number;
  gradeQuestionCounts?: Record<number, number>;
  options: number;
  useDim: boolean;
};

const SERBEST_DEFAULT: KindConfig = {
  grades: [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11],
  langs: ["az", "rus"],
  questionCount: 60,
  gradeQuestionCounts: {},
  options: 4,
  useDim: false,
};

function defaultConfigs(): Record<ExamKind, KindConfig> {
  return {
    buraxilis_9: { grades: [9], langs: ["az", "rus"], questionCount: 81, options: 5, useDim: false },
    buraxilis_10_11: { grades: [10, 11], langs: ["az", "rus"], questionCount: 81, options: 5, useDim: false },
    blok: { grades: [8, 9, 10, 11], langs: ["az", "rus"], questionCount: 90, options: 5, useDim: false },
    monitorinq_4: {
      grades: [4],
      langs: ["az", "rus"],
      questionCount: 60,
      options: 4,
      useDim: false,
    },
    monitorinq_6: {
      grades: [6],
      langs: ["az", "rus"],
      questionCount: 75,
      options: 4,
      useDim: false,
    },
    serbest_1: { ...SERBEST_DEFAULT },
    serbest_2: { ...SERBEST_DEFAULT },
    serbest_3: { ...SERBEST_DEFAULT },
    serbest_4: { ...SERBEST_DEFAULT },
  };
}

function ruleForGrade(kind: ExamKind, grade: number, cfg: KindConfig): {
  scoring_mode: SessionGradeSpec["scoring_mode"];
  score_rule_slug: string | null;
  question_count: number;
} {
  if (kind === "buraxilis_9") {
    return { scoring_mode: "buraxilis", score_rule_slug: "buraxilis_9", question_count: 81 };
  }
  if (kind === "buraxilis_10_11") {
    return {
      scoring_mode: "buraxilis",
      score_rule_slug: "buraxilis_11_format",
      question_count: 81,
    };
  }
  if (kind === "blok") {
    return { scoring_mode: "manual", score_rule_slug: "blok", question_count: 90 };
  }
  if (kind === "monitorinq_4") {
    return { scoring_mode: "monitorinq_iv", score_rule_slug: "monitorinq_iv", question_count: 60 };
  }
  if (kind === "monitorinq_6") {
    return { scoring_mode: "monitorinq_vi", score_rule_slug: "monitorinq_vi", question_count: 75 };
  }
  const perGrade = cfg.gradeQuestionCounts?.[grade];
  return {
    scoring_mode: "manual",
    score_rule_slug: null,
    question_count: Math.min(200, Math.max(1, perGrade ?? (cfg.questionCount || 60))),
  };
}

type CreatedSession = {
  session: { id: number };
  children: { id: number }[];
  targetScope?: {
    all_courses: boolean;
    course_ids: number[];
  };
};

type Props = {
  onCancel?: () => void;
  onCreated?: (created: CreatedSession) => void;
  /** Onlayn sessiya: hər uşaq imtahan onlayn olur, müddət və vaxt pəncərəsi tələb olunur. */
  online?: boolean;
  /** PDF yerləşdirmə rejimi: «Ad» əvəzinə «Kurs əlavə et» seçicisi göstərilir. */
  replaceTitleWithCourses?: boolean;
};

function buildAutoSessionTitle(
  allCourses: boolean,
  selectedIds: number[],
  courses: { id: number; name: string }[],
): string {
  const now = new Date();
  const dd = String(now.getDate()).padStart(2, "0");
  const mm = String(now.getMonth() + 1).padStart(2, "0");
  const yyyy = now.getFullYear();
  const datePart = `${dd}.${mm}.${yyyy}`;
  if (allCourses) return `Bütün kurslar · ${datePart}`;
  const byId = new Map(courses.map((c) => [c.id, c.name]));
  const names = selectedIds.map((id) => byId.get(id)).filter((v): v is string => Boolean(v));
  if (names.length === 0) return `PDF sessiya · ${datePart}`;
  if (names.length === 1) return `${names[0]} · ${datePart}`;
  if (names.length === 2) return `${names[0]}, ${names[1]} · ${datePart}`;
  return `${names[0]}, ${names[1]} +${names.length - 2} kurs · ${datePart}`;
}

export default function ExamSessionCreateForm({
  onCancel,
  onCreated,
  online = false,
  replaceTitleWithCourses = false,
}: Props) {
  const user = useAuthStore((s) => s.user);
  const navigate = useNavigate();
  const qc = useQueryClient();
  const canUmumi = user?.role === "admin";

  const coursesQ = useQuery({ queryKey: ["courses"], queryFn: listCourses });
  const courses = useMemo(
    () => [...(coursesQ.data ?? [])].sort((a, b) => a.name.localeCompare(b.name, "az")),
    [coursesQ.data],
  );

  const [title, setTitle] = useState(online ? "Onlayn imtahan" : "Payız imtahanı");
  const [targetAllCourses, setTargetAllCourses] = useState(false);
  const [targetCourseIds, setTargetCourseIds] = useState<number[]>([]);
  const [durationMin, setDurationMin] = useState(90);
  const [startsAt, setStartsAt] = useState("");
  const [endsAt, setEndsAt] = useState("");
  const [courseId, setCourseId] = useState<number | "">("");
  const [kinds, setKinds] = useState<Set<ExamKind>>(new Set());
  const [configs, setConfigs] = useState<Record<ExamKind, KindConfig>>(defaultConfigs);
  const [err, setErr] = useState<string | null>(null);
  const soleCourseId = !canUmumi && courses.length === 1 ? courses[0].id : null;

  useEffect(() => {
    if (soleCourseId == null) return;
    setCourseId(soleCourseId);
  }, [soleCourseId]);

  const updateKind = (id: ExamKind, patch: Partial<KindConfig>) => {
    setConfigs((prev) => ({ ...prev, [id]: { ...prev[id], ...patch } }));
  };

  const toggleKindGrade = (id: ExamKind, g: number) => {
    setConfigs((prev) => {
      const cur = prev[id].grades;
      const next = cur.includes(g) ? cur.filter((x) => x !== g) : [...cur, g].sort((a, b) => a - b);
      return { ...prev, [id]: { ...prev[id], grades: next } };
    });
  };

  const setKindGradeQc = (id: ExamKind, g: number, value: number) => {
    setConfigs((prev) => ({
      ...prev,
      [id]: {
        ...prev[id],
        gradeQuestionCounts: {
          ...(prev[id].gradeQuestionCounts ?? {}),
          [g]: Math.min(200, Math.max(1, value || 1)),
        },
      },
    }));
  };

  const toggleKindLang = (id: ExamKind, lang: Lang) => {
    setConfigs((prev) => {
      const cur = prev[id].langs;
      const next = cur.includes(lang) ? cur.filter((x) => x !== lang) : [...cur, lang];
      return { ...prev, [id]: { ...prev[id], langs: next } };
    });
  };

  const toggleKind = (id: ExamKind) => {
    setKinds((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  const activeKinds = useMemo(() => EXAM_KINDS.filter((k) => kinds.has(k.id)), [kinds]);

  const gradesPayload: SessionGradeSpec[] = useMemo(() => {
    const out: SessionGradeSpec[] = [];
    for (const def of activeKinds) {
      const cfg = configs[def.id];
      for (const g of cfg.grades) {
        const rule = ruleForGrade(def.id, g, cfg);
        for (const lang of cfg.langs) {
          out.push({
            grade_level: g,
            language_section: lang,
            question_count: rule.question_count,
            exam_category: def.examCategory,
            scoring_mode: rule.scoring_mode,
            score_rule_slug: rule.score_rule_slug,
            options_per_question: cfg.options,
            use_dim_preset: def.editableStructure ? cfg.useDim : false,
            label: def.label,
          });
        }
      }
    }
    return out;
  }, [activeKinds, configs]);

  const sessionCategory = useMemo(() => {
    if (activeKinds.length === 1) return activeKinds[0].examCategory;
    if (activeKinds.length > 0 && activeKinds.every((k) => k.examCategory === "buraxilis")) return "buraxilis";
    return "sinif";
  }, [activeKinds]);

  const mut = useMutation({
    mutationFn: () => {
      if (replaceTitleWithCourses) {
        if (!targetAllCourses && targetCourseIds.length === 0) {
          throw new Error("Ən azı bir kurs əlavə edin");
        }
      } else if (!title.trim()) {
        throw new Error("Ad vacibdir");
      }
      if (activeKinds.length < 1) throw new Error("Ən azı bir imtahan növü seçin");
      if (gradesPayload.length < 1) throw new Error("Seçilmiş növ üçün sinif və bölmə seçin");
      if (gradesPayload.length > 120) {
        throw new Error(
          `Çoxlu sinif/növ seçimi (${gradesPayload.length}). Maksimum 120 hüceyrə — bəzi növləri və ya sinifləri azaldın.`,
        );
      }
      if (!canUmumi && !replaceTitleWithCourses && courseId === "" && soleCourseId == null) {
        throw new Error(courses.length === 0 ? "Kurs tapılmadı" : "Kurs seçin");
      }
      if (online) {
        if (!Number.isFinite(durationMin) || durationMin < 1) throw new Error("Müddət (dəqiqə) mütləqdir");
        if (!startsAt || !endsAt) throw new Error("Başlama və bitmə vaxtı mütləqdir");
      }
      const first = gradesPayload[0];
      const effectiveTitle = replaceTitleWithCourses
        ? buildAutoSessionTitle(targetAllCourses, targetCourseIds, courses)
        : title.trim();
      return createExamSession({
        title: effectiveTitle,
        course_id: canUmumi || replaceTitleWithCourses ? null : Number(courseId === "" ? soleCourseId : courseId),
        exam_category: sessionCategory,
        delivery_mode: online ? "online" : "in_person",
        grades: gradesPayload,
        scoring_mode: first.scoring_mode ?? "manual",
        use_dim_preset: Boolean(first.use_dim_preset),
        question_count: first.question_count ?? 60,
        options_per_question: first.options_per_question ?? 5,
        columns_count: 4,
        content_mode: online ? "questions" : "answer_key_only",
        ...(online
          ? {
              duration_minutes: durationMin,
              scheduled_at: bakuDatetimeLocalToIso(startsAt),
              ends_at: bakuDatetimeLocalToIso(endsAt),
            }
          : {}),
      });
    },
    onSuccess: async (r) => {
      setErr(null);
      await qc.invalidateQueries({ queryKey: ["exam-sessions"] });
      await qc.invalidateQueries({ queryKey: ["exams"] });
      if (onCreated) {
        onCreated({
          ...r,
          ...(replaceTitleWithCourses
            ? {
                targetScope: {
                  all_courses: targetAllCourses,
                  course_ids: targetAllCourses ? [] : [...targetCourseIds],
                },
              }
            : {}),
        });
        return;
      }
      const first = r.children[0];
      if (first) {
        navigate(`/exams/yarat?exam=${first.id}&wizardStep=2&session=${r.session.id}`, {
          replace: true,
        });
      } else {
        navigate("/exams", { replace: true });
      }
    },
    onError: (e: unknown) => {
      setErr(getApiErrorMessage(e) || "Yaradılmadı");
    },
  });

  return (
    <form
      className="space-y-4"
      onSubmit={(e) => {
        e.preventDefault();
        setErr(null);
        mut.mutate();
      }}
    >
      <div className={examSection}>
        <div className={`${examSectionBody} space-y-4`}>
          {replaceTitleWithCourses ? (
            <div className="space-y-2.5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <p className={examLabel}>Kurs əlavə et</p>
                  <p className="mt-0.5 text-[12px] font-normal text-[#8e8e93]">
                    Burada yerləşdirilən PDF-ləri görəcək kursları əlavə edin.
                  </p>
                </div>
                <div className="flex flex-wrap items-center gap-3 text-[13px]">
                  <button
                    type="button"
                    className={`font-medium ${targetAllCourses ? "text-[#1d1d1f]" : "text-[#007aff]"}`}
                    onClick={() => {
                      setTargetAllCourses(true);
                      setTargetCourseIds([]);
                    }}
                  >
                    Bütün kurslar
                  </button>
                  {targetAllCourses || targetCourseIds.length > 0 ? (
                    <button
                      type="button"
                      className="text-[#6e6e73]"
                      onClick={() => {
                        setTargetAllCourses(false);
                        setTargetCourseIds([]);
                      }}
                    >
                      Təmizlə
                    </button>
                  ) : null}
                  <span className="text-[#8e8e93]">
                    {targetAllCourses
                      ? "Bütün kurslar"
                      : `${targetCourseIds.length} kurs`}
                  </span>
                </div>
              </div>

              <select
                className={examInput}
                value=""
                disabled={coursesQ.isLoading}
                onChange={(e) => {
                  const id = Number(e.target.value);
                  if (!Number.isFinite(id) || id <= 0) return;
                  setTargetAllCourses(false);
                  setTargetCourseIds((prev) => (prev.includes(id) ? prev : [...prev, id]));
                }}
              >
                <option value="">
                  {coursesQ.isLoading
                    ? "Kurslar yüklənir…"
                    : "Kurs seçib əlavə edin…"}
                </option>
                {courses
                  .filter((c) => !targetCourseIds.includes(c.id))
                  .map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.name}
                      {c.is_active ? "" : " (deaktiv)"}
                    </option>
                  ))}
              </select>

              {coursesQ.isError ? (
                <p className="text-[13px] text-[#ff3b30]">Kurslar yüklənmədi</p>
              ) : null}

              {targetAllCourses ? (
                <div className="flex flex-wrap gap-2">
                  <span className="inline-flex items-center gap-1.5 rounded-full bg-[#007aff]/10 px-3 py-1 text-[13px] font-medium text-[#007aff]">
                    Bütün kurslar
                    <button
                      type="button"
                      className="ml-0.5 text-[#007aff] hover:text-[#1d1d1f]"
                      aria-label="Bütün kurslar seçimini sil"
                      onClick={() => setTargetAllCourses(false)}
                    >
                      ×
                    </button>
                  </span>
                </div>
              ) : targetCourseIds.length > 0 ? (
                <div className="flex flex-wrap gap-2">
                  {targetCourseIds.map((cid) => {
                    const course = courses.find((c) => c.id === cid);
                    return (
                      <span
                        key={cid}
                        className="inline-flex items-center gap-1.5 rounded-full bg-[#007aff]/10 px-3 py-1 text-[13px] font-medium text-[#007aff]"
                      >
                        {course?.name ?? `Kurs #${cid}`}
                        <button
                          type="button"
                          className="ml-0.5 text-[#007aff] hover:text-[#1d1d1f]"
                          aria-label="Kursu sil"
                          onClick={() =>
                            setTargetCourseIds((prev) => prev.filter((item) => item !== cid))
                          }
                        >
                          ×
                        </button>
                      </span>
                    );
                  })}
                </div>
              ) : null}
            </div>
          ) : (
            <label className={examLabel}>
              Ad
              <input
                className={examInput}
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="Payız imtahanı"
                required
              />
            </label>
          )}

          {!canUmumi && !replaceTitleWithCourses && courses.length !== 1 ? (
            <label className={examLabel}>
              Kurs
              <select
                className={examInput}
                value={courseId}
                onChange={(e) => setCourseId(e.target.value ? Number(e.target.value) : "")}
                disabled={coursesQ.isLoading}
              >
                <option value="">{coursesQ.isLoading ? "Kurslar yüklənir…" : "Seçin"}</option>
                {courses.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}
                  </option>
                ))}
              </select>
            </label>
          ) : null}

          <div>
            <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
              <div>
                <p className={examLabel}>İmtahan növləri</p>
                <p className="mt-0.5 text-[12px] font-normal text-[#8e8e93]">
                  Seçdiyiniz hər növün format və ayarlama forması aşağıda avtomatik açılır.
                </p>
              </div>
              <div className="flex flex-wrap gap-3 text-[13px]">
                <button
                  type="button"
                  className="font-medium text-[#007aff]"
                  onClick={() => setKinds(new Set(EXAM_KINDS.map((k) => k.id)))}
                >
                  Hamısı
                </button>
                <button type="button" className="text-[#6e6e73]" onClick={() => setKinds(new Set())}>
                  Təmizlə
                </button>
                <span className="text-[#8e8e93]">{gradesPayload.length} imtahan</span>
              </div>
            </div>
            <div className="grid gap-2 sm:grid-cols-2">
              {EXAM_KINDS.map((k) => {
                const on = kinds.has(k.id);
                return (
                  <label
                    key={k.id}
                    className={`flex min-h-11 cursor-pointer items-center justify-between gap-3 rounded-[12px] px-3 py-2.5 ring-1 ${
                      on ? "bg-white ring-[#007aff]/40" : "bg-[#f2f2f7] ring-transparent"
                    }`}
                  >
                    <span className="flex items-center gap-3">
                      <input type="checkbox" checked={on} onChange={() => toggleKind(k.id)} />
                      <span className="text-[15px] font-medium text-[#1d1d1f]">{k.label}</span>
                    </span>
                    <span className="rounded-full bg-[#e8e8ed] px-2 py-0.5 text-[11px] font-semibold text-[#6e6e73]">
                      {k.badge}
                    </span>
                  </label>
                );
              })}
            </div>
          </div>

          {activeKinds.length > 0 ? (
            <div className="space-y-3">
              {activeKinds.map((def) => {
                const cfg = configs[def.id];
                const countForKind = cfg.grades.length * cfg.langs.length;
                return (
                  <div
                    key={def.id}
                    className="space-y-3 rounded-[14px] bg-[#f2f2f7]/80 px-3.5 py-3 ring-1 ring-slate-200/70"
                  >
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <div>
                        <p className="text-[11px] font-semibold uppercase tracking-wide text-emerald-700">
                          {def.badge} · avtomatik ayar
                        </p>
                        <p className="mt-0.5 text-[15px] font-semibold text-[#1d1d1f]">{def.label}</p>
                        <p className="mt-0.5 text-[12px] text-[#6e6e73]">{def.summary}</p>
                      </div>
                      <span className="rounded-full bg-white px-2.5 py-1 text-[12px] font-semibold text-[#1d1d1f] ring-1 ring-slate-200">
                        {countForKind} imtahan
                      </span>
                    </div>

                    {def.allGrades.length > 1 ? (
                      <div>
                        <p className="mb-1 text-[12px] font-medium text-[#6e6e73]">
                          {def.editableStructure ? "Siniflər və sual sayı" : "Siniflər"}
                        </p>
                        <div className="flex flex-wrap gap-1.5">
                          {def.allGrades.map((g) => {
                            const active = cfg.grades.includes(g);
                            const gqc = cfg.gradeQuestionCounts?.[g] ?? cfg.questionCount;
                            return (
                              <div
                                key={g}
                                className={`inline-flex items-center gap-1 rounded-lg p-0.5 ring-1 transition ${
                                  active
                                    ? "bg-[#007aff]/10 ring-[#007aff]/40"
                                    : "bg-white ring-slate-200"
                                }`}
                              >
                                <button
                                  type="button"
                                  onClick={() => toggleKindGrade(def.id, g)}
                                  className={`min-h-8 rounded-md px-2 text-[12px] font-semibold transition ${
                                    active ? "bg-[#007aff] text-white" : "text-[#6e6e73]"
                                  }`}
                                >
                                  {g}-ci sinif
                                </button>
                                {def.editableStructure && active ? (
                                  <input
                                    type="number"
                                    min={1}
                                    max={200}
                                    className="h-8 w-14 rounded-md border border-slate-200 bg-white px-1.5 text-center text-[12px] font-medium text-[#1d1d1f]"
                                    value={gqc}
                                    onChange={(e) => setKindGradeQc(def.id, g, Number(e.target.value) || 1)}
                                    aria-label={`${g}-ci sinif sual sayı`}
                                    title={`${g}-ci sinif sual sayı`}
                                  />
                                ) : null}
                              </div>
                            );
                          })}
                        </div>
                      </div>
                    ) : null}

                    <div>
                      <p className="mb-1 text-[12px] font-medium text-[#6e6e73]">Bölmələr</p>
                      <div className="flex flex-wrap gap-2">
                        {LANG_OPTIONS.map((l) => {
                          const active = cfg.langs.includes(l.id);
                          return (
                            <label
                              key={l.id}
                              className={`inline-flex min-h-9 cursor-pointer items-center gap-2 rounded-lg px-3 text-[13px] font-medium ring-1 ${
                                active
                                  ? "bg-white text-[#1d1d1f] ring-[#007aff]/40"
                                  : "bg-[#e8e8ed]/70 text-[#6e6e73] ring-transparent"
                              }`}
                            >
                              <input
                                type="checkbox"
                                checked={active}
                                onChange={() => toggleKindLang(def.id, l.id)}
                              />
                              {l.label}
                            </label>
                          );
                        })}
                      </div>
                    </div>

                    {def.editableStructure ? (
                      <div className="grid gap-3 sm:grid-cols-2">
                        <label className="text-[12px] font-medium text-[#6e6e73]">
                          Ümumi sual sayı
                          <div className="mt-1 flex gap-1.5">
                            <input
                              type="number"
                              min={1}
                              max={200}
                              className={`${examInput} bg-white`}
                              value={cfg.questionCount}
                              onChange={(e) =>
                                updateKind(def.id, { questionCount: Math.max(1, Number(e.target.value) || 1) })
                              }
                            />
                            <button
                              type="button"
                              className="shrink-0 rounded-[10px] bg-white px-2.5 text-[12px] font-semibold text-[#007aff] ring-1 ring-slate-200"
                              onClick={() => updateKind(def.id, { gradeQuestionCounts: {} })}
                            >
                              Hamısına
                            </button>
                          </div>
                        </label>
                        <label className="text-[12px] font-medium text-[#6e6e73]">
                          Variant sayı
                          <select
                            className={`${examInput} mt-1 bg-white`}
                            value={cfg.options}
                            onChange={(e) => updateKind(def.id, { options: Number(e.target.value) || 4 })}
                          >
                            <option value={4}>4 variant (A–D)</option>
                            <option value={5}>5 variant (A–E)</option>
                          </select>
                        </label>
                      </div>
                    ) : null}
                  </div>
                );
              })}
            </div>
          ) : null}

          {online ? (
            <div className="grid gap-3 sm:grid-cols-3">
              <label className={examLabel}>
                Müddət (dəqiqə)
                <input
                  className={examInput}
                  type="number"
                  min={1}
                  max={600}
                  required
                  value={durationMin}
                  onChange={(e) => setDurationMin(Number(e.target.value))}
                />
              </label>
              <label className={examLabel}>
                Başlama
                <input
                  className={examInput}
                  type="datetime-local"
                  required
                  value={startsAt}
                  onChange={(e) => setStartsAt(e.target.value)}
                />
              </label>
              <label className={examLabel}>
                Bitmə
                <input
                  className={examInput}
                  type="datetime-local"
                  required
                  value={endsAt}
                  onChange={(e) => setEndsAt(e.target.value)}
                />
              </label>
            </div>
          ) : null}

          {err ? <p className="text-[13px] text-red-600">{err}</p> : null}

          <div className="flex flex-wrap gap-2 pt-1">
            <button type="submit" disabled={mut.isPending} className={examPrimaryBtn}>
              {mut.isPending ? "Yaradılır…" : "Yarat"}
            </button>
            {onCancel ? (
              <button type="button" className={examSecondaryBtn} onClick={onCancel}>
                Ləğv
              </button>
            ) : null}
          </div>
        </div>
      </div>
    </form>
  );
}
