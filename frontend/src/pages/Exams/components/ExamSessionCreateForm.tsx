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

const GRADES = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11] as const;
const LANGS = [
  { id: "az" as const, label: "Azərbaycan" },
  { id: "rus" as const, label: "Rus" },
];

function sinifLabel(grade: number): string {
  const suffix: Record<number, string> = {
    1: "ci",
    2: "ci",
    3: "cü",
    4: "cü",
    5: "ci",
    6: "cı",
    7: "ci",
    8: "ci",
    9: "cu",
    10: "cu",
    11: "ci",
  };
  return `${grade}-${suffix[grade] ?? "ci"} sinif`;
}

function gradeKey(g: number, lang: "az" | "rus") {
  return `${g}:${lang}`;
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
  const [questionCount, setQuestionCount] = useState(100);
  const [contentMode, setContentMode] = useState<"answer_key_only" | "questions">("answer_key_only");
  const [useDim, setUseDim] = useState(false);
  const [scoringMode, setScoringMode] = useState<
    "manual" | "buraxilis" | "monitorinq_iv" | "monitorinq_vi" | "monitorinq_4" | "monitorinq_6"
  >("manual");
  const [listPrice, setListPrice] = useState(0);
  const [resaleEnabled, setResaleEnabled] = useState(false);
  const [selected, setSelected] = useState<Set<string>>(() => {
    const s = new Set<string>();
    for (const g of [5, 6, 7, 8, 9, 10, 11]) {
      s.add(gradeKey(g, "az"));
      s.add(gradeKey(g, "rus"));
    }
    return s;
  });
  /** Per seçilmiş sinif×dil sual sayı; boş/yoxdursa default `questionCount`. */
  const [qcByKey, setQcByKey] = useState<Record<string, number>>({});
  const [err, setErr] = useState<string | null>(null);

  const didAutoEnableResale = useRef(false);
  useEffect(() => {
    if (!canUmumi || didAutoEnableResale.current) return;
    if (!(Number(listPrice) > 0)) return;
    if (!resaleEnabled) setResaleEnabled(true);
    didAutoEnableResale.current = true;
  }, [canUmumi, listPrice, resaleEnabled]);

  const gradesPayload: SessionGradeSpec[] = useMemo(() => {
    const out: SessionGradeSpec[] = [];
    for (const key of selected) {
      const [g, lang] = key.split(":");
      const per = qcByKey[key];
      const qc =
        typeof per === "number" && per >= 1
          ? Math.min(200, Math.max(1, per))
          : Math.min(200, Math.max(1, questionCount));
      out.push({
        grade_level: Number(g),
        language_section: lang as "az" | "rus",
        question_count: qc,
      });
    }
    out.sort((a, b) => a.grade_level - b.grade_level || a.language_section.localeCompare(b.language_section));
    return out;
  }, [selected, qcByKey, questionCount]);

  const toggle = (g: number, lang: "az" | "rus") => {
    const k = gradeKey(g, lang);
    setSelected((prev) => {
      const next = new Set(prev);
      if (next.has(k)) {
        next.delete(k);
        setQcByKey((m) => {
          const copy = { ...m };
          delete copy[k];
          return copy;
        });
      } else {
        next.add(k);
        setQcByKey((m) => ({ ...m, [k]: m[k] ?? questionCount }));
      }
      return next;
    });
  };

  const selectAll = () => {
    const s = new Set<string>();
    const nextQc: Record<string, number> = { ...qcByKey };
    for (const g of GRADES) {
      for (const l of LANGS) {
        const k = gradeKey(g, l.id);
        s.add(k);
        if (nextQc[k] == null) nextQc[k] = questionCount;
      }
    }
    setSelected(s);
    setQcByKey(nextQc);
  };

  const clearAll = () => {
    setSelected(new Set());
    setQcByKey({});
  };

  const applyQcToAll = () => {
    const next: Record<string, number> = {};
    for (const key of selected) next[key] = questionCount;
    setQcByKey(next);
  };

  const setCellQc = (g: number, lang: "az" | "rus", value: number) => {
    const k = gradeKey(g, lang);
    setQcByKey((m) => ({ ...m, [k]: Math.min(200, Math.max(1, value || 1)) }));
  };

  const mut = useMutation({
    mutationFn: () => {
      if (!title.trim()) throw new Error("Ad vacibdir");
      if (gradesPayload.length < 1) throw new Error("Ən azı bir sinif/bölmə seçin");
      if (!canUmumi && (courseId === "" || courseId == null)) {
        throw new Error("Kurs seçin");
      }
      return createExamSession({
        title: title.trim(),
        course_id: canUmumi ? null : Number(courseId),
        exam_category: scoringMode === "buraxilis" ? "buraxilis" : "sinif",
        delivery_mode: "in_person",
        grades: gradesPayload,
        scoring_mode: scoringMode,
        use_dim_preset: scoringMode === "manual" && useDim,
        question_count: questionCount,
        options_per_question: 5,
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
        <div className={`${examSectionBody} space-y-3`}>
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

          <div className="space-y-2">
            <label className={examLabel}>
              Default sual sayı
              <input
                type="number"
                min={1}
                max={200}
                className={examInput}
                value={questionCount}
                onChange={(e) => setQuestionCount(Math.max(1, Number(e.target.value) || 1))}
              />
            </label>
            <p className="text-[12px] font-normal text-[#6e6e73]">
              Hər sinif/dil üçün ayrıca dəyişə bilərsiniz. Aşağıdakı cədvəldə boş qalanlar bu dəyəri götürür.
            </p>
            <button type="button" className="text-[13px] font-medium text-[#007aff]" onClick={applyQcToAll}>
              Hamısına tətbiq et ({questionCount})
            </button>
          </div>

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
                ? "Sual mətni lazım deyil — hər sinif üçün cavab açarını dolduracaqsınız."
                : "Bazadan / Word / əl ilə sual əlavə edin."}
            </p>
          </div>

          <div>
            <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
              <div>
                <p className={examLabel}>Hansı siniflər buraxılır</p>
                <p className="mt-0.5 text-[12px] font-normal text-[#8e8e93]">
                  Variantlar — hər sinif/bölmə ayrı imtahan olur. Yer sayı bilet satışında yaranır.
                </p>
              </div>
              <div className="flex flex-wrap gap-3 text-[13px]">
                <button type="button" className="font-medium text-[#007aff]" onClick={selectAll}>
                  Hamısı
                </button>
                <button type="button" className="text-[#6e6e73]" onClick={clearAll}>
                  Təmizlə
                </button>
                <span className="text-[#8e8e93]">{gradesPayload.length}</span>
              </div>
            </div>
            <div className="overflow-x-auto">
              <table className="min-w-full text-left text-[13px]">
                <thead>
                  <tr className="border-b border-slate-200 text-[#6e6e73]">
                    <th className="py-2 pr-3 font-medium">Sinif</th>
                    {LANGS.map((l) => (
                      <th key={l.id} className="py-2 pr-3 font-medium">
                        {l.label}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {GRADES.map((g) => (
                    <tr key={g} className="border-b border-slate-100">
                      <td className="whitespace-nowrap py-1.5 pr-3 font-medium">{sinifLabel(g)}</td>
                      {LANGS.map((l) => {
                        const k = gradeKey(g, l.id);
                        const on = selected.has(k);
                        return (
                          <td key={l.id} className="py-1.5 pr-3">
                            <div className="flex items-center gap-2">
                              <input
                                type="checkbox"
                                checked={on}
                                onChange={() => toggle(g, l.id)}
                                aria-label={`${sinifLabel(g)}, ${l.label}`}
                              />
                              {on ? (
                                <input
                                  type="number"
                                  min={1}
                                  max={200}
                                  className="w-16 rounded-md border border-slate-200 px-1.5 py-0.5 text-[12px]"
                                  value={qcByKey[k] ?? questionCount}
                                  onChange={(e) => setCellQc(g, l.id, Number(e.target.value) || 1)}
                                  aria-label={`${sinifLabel(g)} ${l.label} sual sayı`}
                                  title="Sual sayı"
                                />
                              ) : null}
                            </div>
                          </td>
                        );
                      })}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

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

          <div>
            <p className={`${examLabel} mb-1.5`}>Bal hesablaması</p>
            <div className="grid grid-cols-2 gap-1 rounded-[12px] bg-[#e8e8ed] p-1 sm:grid-cols-3">
              {(
                [
                  ["manual", "Əl ilə"],
                  ["buraxilis", "DİM buraxılış"],
                  ["monitorinq_iv", "IV ARTİ"],
                  ["monitorinq_vi", "VI ARTİ"],
                  ["monitorinq_4", "3–4 (4 fənn)"],
                  ["monitorinq_6", "5–8 (6 fənn)"],
                ] as const
              ).map(([id, label]) => (
                <button
                  key={id}
                  type="button"
                  className={`rounded-[10px] px-2 py-2 text-[13px] font-semibold transition ${
                    scoringMode === id ? "bg-white text-[#1d1d1f] shadow-sm" : "text-[#6e6e73]"
                  }`}
                  onClick={() => setScoringMode(id)}
                >
                  {label}
                </button>
              ))}
            </div>
            <p className="mt-1.5 text-[12px] text-[#6e6e73]">
              {scoringMode === "buraxilis"
                ? "9, 10 və 11-ci sinifdə kart cədvəli sual sayını əvəz edir. 1–8-ci sinifdə bal əl ilə qalır."
                : scoringMode === "monitorinq_iv"
                  ? "ARTİ IV: 60 sual (dil+riyaz), hər düzgün 1 bal, mənfi yox (maks 60)."
                  : scoringMode === "monitorinq_vi"
                    ? "ARTİ VI: 75 sual (dil+təbiət+riyaz), hər düzgün 1 bal, mənfi yox (maks 75)."
                    : scoringMode === "monitorinq_4"
                      ? "3–4-cü sinif: 60 sual, 4 fənn × 15. Hər düzgün 1 bal (maks 60)."
                      : scoringMode === "monitorinq_6"
                        ? "5–8-ci sinif: 60 sual, 6 fənn × 10. Hər düzgün 1 bal (maks 60)."
                        : "Aşağı siniflərdə avtomatik cədvəl yoxdur. İstəsəniz sadə DİM xal şablonunu aça bilərsiniz."}
            </p>
          </div>

          {scoringMode === "manual" ? (
            <label className="flex min-h-11 items-center gap-2 text-[15px] text-[#1d1d1f]">
              <input type="checkbox" checked={useDim} onChange={(e) => setUseDim(e.target.checked)} />
              Sadə xal şablonu (1–20 = 1, 21–30 = 2) — istəyə bağlı
            </label>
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
