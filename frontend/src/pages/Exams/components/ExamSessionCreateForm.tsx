import { useEffect, useMemo, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate } from "react-router-dom";
import { listCourses } from "../../../api/courses";
import { createExamSession, type SessionGradeSpec } from "../../../api/examSessions";
import { useAuthStore } from "../../../store/authStore";
import ToggleSwitch from "./ToggleSwitch";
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
  | "serbest_1_8";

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
    summary: "60 sual · hər düzgün 1 bal, mənfi yox · format və cədvəl avtomatik",
    allGrades: [4],
    defaultQuestionCount: 60,
    defaultOptions: 4,
    examCategory: "sinif",
  },
  {
    id: "monitorinq_6",
    label: "6-monitorinq",
    badge: "Monitorinq",
    summary: "60/75 sual · hər düzgün 1 bal, mənfi yox · format və cədvəl avtomatik",
    allGrades: [6],
    defaultQuestionCount: 60,
    defaultOptions: 4,
    examCategory: "sinif",
  },
  {
    id: "serbest_1_8",
    label: "Sərbəst imtahan",
    badge: "Sərbəst",
    summary: "1–11-ci siniflər · hər sinfin sual sayını, variantı və bal cədvəlini ayrıca tənzimləyin",
    allGrades: [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11],
    defaultQuestionCount: 60,
    defaultOptions: 4,
    examCategory: "sinif",
    editableStructure: true,
  },
];

type KindConfig = {
  grades: number[];
  langs: Lang[];
  questionCount: number;
  gradeQuestionCounts?: Record<number, number>;
  options: number;
  useDim: boolean;
  monitorVariant?: "default" | "arti";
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
      monitorVariant: "default",
    },
    monitorinq_6: {
      grades: [6],
      langs: ["az", "rus"],
      questionCount: 60,
      options: 4,
      useDim: false,
      monitorVariant: "default",
    },
    serbest_1_8: {
      grades: [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11],
      langs: ["az", "rus"],
      questionCount: 60,
      gradeQuestionCounts: {},
      options: 4,
      useDim: false,
    },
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
      score_rule_slug: grade === 10 ? "buraxilis_10" : "buraxilis_11_format",
      question_count: 81,
    };
  }
  if (kind === "blok") {
    return { scoring_mode: "manual", score_rule_slug: "blok", question_count: 90 };
  }
  if (kind === "monitorinq_4") {
    const arti = cfg.monitorVariant === "arti";
    return {
      scoring_mode: arti ? "monitorinq_iv" : "monitorinq_4",
      score_rule_slug: arti ? "monitorinq_iv" : "monitorinq_4",
      question_count: 60,
    };
  }
  if (kind === "monitorinq_6") {
    const arti = cfg.monitorVariant === "arti";
    return {
      scoring_mode: arti ? "monitorinq_vi" : "monitorinq_6",
      score_rule_slug: arti ? "monitorinq_vi" : "monitorinq_6",
      question_count: arti ? 75 : 60,
    };
  }
  const perGrade = cfg.gradeQuestionCounts?.[grade];
  return {
    scoring_mode: "manual",
    score_rule_slug: null,
    question_count: Math.min(200, Math.max(1, perGrade ?? (cfg.questionCount || 60))),
  };
}

type Props = {
  onCancel?: () => void;
};

export default function ExamSessionCreateForm({ onCancel }: Props) {
  const user = useAuthStore((s) => s.user);
  const navigate = useNavigate();
  const qc = useQueryClient();
  const canUmumi = user?.role === "admin";
  const isAdmin = user?.role === "admin";

  const coursesQ = useQuery({ queryKey: ["courses"], queryFn: listCourses });
  const courses = coursesQ.data ?? [];

  const [title, setTitle] = useState("Payız imtahanı");
  const [courseId, setCourseId] = useState<number | "">("");
  const [contentMode, setContentMode] = useState<"answer_key_only" | "questions">("answer_key_only");
  const [listPrice, setListPrice] = useState(0);
  const [resaleEnabled, setResaleEnabled] = useState(false);
  const [kinds, setKinds] = useState<Set<ExamKind>>(new Set());
  const [configs, setConfigs] = useState<Record<ExamKind, KindConfig>>(defaultConfigs);
  const [err, setErr] = useState<string | null>(null);

  const didAutoEnableResale = useRef(false);
  useEffect(() => {
    if (!canUmumi || didAutoEnableResale.current) return;
    if (!(Number(listPrice) > 0)) return;
    if (!resaleEnabled) setResaleEnabled(true);
    didAutoEnableResale.current = true;
  }, [canUmumi, listPrice, resaleEnabled]);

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
            use_dim_preset: def.id === "serbest_1_8" ? cfg.useDim : false,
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
      if (!title.trim()) throw new Error("Ad vacibdir");
      if (activeKinds.length < 1) throw new Error("Ən azı bir imtahan növü seçin");
      if (gradesPayload.length < 1) throw new Error("Seçilmiş növ üçün sinif və bölmə seçin");
      if (!canUmumi && (courseId === "" || courseId == null)) {
        throw new Error("Kurs seçin");
      }
      const first = gradesPayload[0];
      return createExamSession({
        title: title.trim(),
        course_id: canUmumi ? null : Number(courseId),
        exam_category: sessionCategory,
        delivery_mode: "in_person",
        grades: gradesPayload,
        scoring_mode: first.scoring_mode ?? "manual",
        use_dim_preset: Boolean(first.use_dim_preset),
        question_count: first.question_count ?? 60,
        options_per_question: first.options_per_question ?? 5,
        columns_count: 4,
        content_mode: contentMode,
        list_price_amount: canUmumi || isAdmin ? Number(listPrice) || 0 : undefined,
        resale_enabled: canUmumi ? resaleEnabled : false,
      });
    },
    onSuccess: async (r) => {
      setErr(null);
      await qc.invalidateQueries({ queryKey: ["exam-sessions"] });
      await qc.invalidateQueries({ queryKey: ["exams"] });
      const first = r.children[0];
      if (first) {
        const step = contentMode === "answer_key_only" ? 2 : 1;
        navigate(`/exams/yarat?exam=${first.id}&wizardStep=${step}&session=${r.session.id}`, { replace: true });
      } else {
        navigate("/exams", { replace: true });
      }
    },
    onError: (e: unknown) => {
      const msg =
        e && typeof e === "object" && "message" in e
          ? String((e as { message: string }).message)
          : "Yaradılmadı";
      setErr(msg);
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

          {!canUmumi ? (
            <label className={examLabel}>
              Kurs
              <select
                className={examInput}
                value={courseId}
                onChange={(e) => setCourseId(e.target.value ? Number(e.target.value) : "")}
              >
                <option value="">Seçin</option>
                {courses.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}
                  </option>
                ))}
              </select>
            </label>
          ) : null}

          <div>
            <p className={`${examLabel} mb-1.5`}>Məzmun</p>
            <div className="flex rounded-[12px] bg-[#e8e8ed] p-1">
              <button
                type="button"
                className={`flex-1 rounded-[10px] py-2 text-[13px] font-semibold transition ${
                  contentMode === "answer_key_only"
                    ? "bg-white text-[#1d1d1f] shadow-sm"
                    : "text-[#6e6e73]"
                }`}
                onClick={() => setContentMode("answer_key_only")}
              >
                Hazır kitabça
              </button>
              <button
                type="button"
                className={`flex-1 rounded-[10px] py-2 text-[13px] font-semibold transition ${
                  contentMode === "questions" ? "bg-white text-[#1d1d1f] shadow-sm" : "text-[#6e6e73]"
                }`}
                onClick={() => setContentMode("questions")}
              >
                Suallar sistemdə
              </button>
            </div>
            <p className="mt-1.5 text-[12px] font-normal text-[#6e6e73]">
              {contentMode === "answer_key_only"
                ? "Sual mətni lazım deyil — hər növ üçün cavab açarını dolduracaqsınız."
                : "Bazadan / Word / PDF / əl ilə sual əlavə edin."}
            </p>
          </div>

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

                    {def.id === "monitorinq_4" || def.id === "monitorinq_6" ? (
                      <div>
                        <p className="mb-1 text-[12px] font-medium text-[#6e6e73]">Format</p>
                        <div className="flex rounded-[10px] bg-[#e8e8ed] p-1">
                          <button
                            type="button"
                            onClick={() => updateKind(def.id, { monitorVariant: "default" })}
                            className={`flex-1 rounded-[8px] py-1.5 text-[12px] font-semibold ${
                              cfg.monitorVariant !== "arti"
                                ? "bg-white text-[#1d1d1f] shadow-sm"
                                : "text-[#6e6e73]"
                            }`}
                          >
                            {def.id === "monitorinq_4" ? "4 fənn × 15 (60 sual)" : "6 fənn × 10 (60 sual)"}
                          </button>
                          <button
                            type="button"
                            onClick={() => updateKind(def.id, { monitorVariant: "arti" })}
                            className={`flex-1 rounded-[8px] py-1.5 text-[12px] font-semibold ${
                              cfg.monitorVariant === "arti"
                                ? "bg-white text-[#1d1d1f] shadow-sm"
                                : "text-[#6e6e73]"
                            }`}
                          >
                            {def.id === "monitorinq_4" ? "ARTİ IV (60 sual)" : "ARTİ VI (75 sual)"}
                          </button>
                        </div>
                      </div>
                    ) : null}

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
                        <label className="flex min-h-9 items-center gap-2 text-[13px] text-[#1d1d1f] sm:col-span-2">
                          <input
                            type="checkbox"
                            checked={cfg.useDim}
                            onChange={(e) => updateKind(def.id, { useDim: e.target.checked })}
                          />
                          Sadə xal şablonu (1–20 = 1, 21–30 = 2) — istəyə bağlı
                        </label>
                      </div>
                    ) : null}
                  </div>
                );
              })}
            </div>
          ) : null}

          {canUmumi || isAdmin ? (
            <label className={examLabel}>
              Rəsmi qiymət (AZN)
              <input
                className={examInput}
                type="number"
                step="0.01"
                min={0}
                placeholder="0"
                value={listPrice}
                onChange={(e) => setListPrice(Math.max(0, Number(e.target.value) || 0))}
              />
            </label>
          ) : null}

          {canUmumi && isAdmin ? (
            <div className="flex items-center justify-between gap-3 rounded-[12px] bg-[#f2f2f7] px-3 py-2.5">
              <div className="min-w-0">
                <p className="text-[15px] font-medium text-[#1d1d1f]">Satışa aç</p>
                <p className="text-[13px] text-[#6e6e73]">Kurslar öz vaxtı və kontingenti ilə bilet sata bilər.</p>
              </div>
              <ToggleSwitch checked={resaleEnabled} onChange={setResaleEnabled} />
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

          <p className="pt-1 text-[13px] text-[#8e8e93]">
            Sadə yol üçün{" "}
            <Link to="/exams/yarat" className="font-medium text-[#007aff] hover:underline">
              başlanğıc seçiminə qayıt
            </Link>
          </p>
        </div>
      </div>
    </form>
  );
}
