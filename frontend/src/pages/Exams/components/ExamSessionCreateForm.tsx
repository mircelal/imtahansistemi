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

const LANGS = ["az", "rus"] as const;

type ExamKind =
  | "buraxilis_9"
  | "buraxilis_10_11"
  | "blok"
  | "monitorinq_4"
  | "monitorinq_6"
  | "serbest_1_8";

const EXAM_KINDS: { id: ExamKind; label: string; grades: number[] }[] = [
  { id: "buraxilis_9", label: "9-buraxılış", grades: [9] },
  { id: "buraxilis_10_11", label: "10-11 buraxılış", grades: [10, 11] },
  { id: "blok", label: "BLOK", grades: [8, 9, 10, 11] },
  { id: "monitorinq_4", label: "4-monitorinq", grades: [4] },
  { id: "monitorinq_6", label: "6-monitorinq", grades: [6] },
  { id: "serbest_1_8", label: "1-8 sərbəst", grades: [1, 2, 3, 4, 5, 6, 7, 8] },
];

function gradesForKinds(kinds: Set<ExamKind>): number[] {
  const out = new Set<number>();
  for (const k of EXAM_KINDS) {
    if (kinds.has(k.id)) for (const g of k.grades) out.add(g);
  }
  return [...out].sort((a, b) => a - b);
}

function categoryForKinds(kinds: Set<ExamKind>): string {
  if (kinds.has("blok") && kinds.size === 1) return "blok";
  if (
    (kinds.has("buraxilis_9") || kinds.has("buraxilis_10_11")) &&
    !kinds.has("blok") &&
    !kinds.has("serbest_1_8") &&
    !kinds.has("monitorinq_4") &&
    !kinds.has("monitorinq_6")
  ) {
    return "buraxilis";
  }
  return "sinif";
}

function scoringForKinds(kinds: Set<ExamKind>):
  | "manual"
  | "buraxilis"
  | "monitorinq_4"
  | "monitorinq_6" {
  if (kinds.size === 1 && kinds.has("monitorinq_4")) return "monitorinq_4";
  if (kinds.size === 1 && kinds.has("monitorinq_6")) return "monitorinq_6";
  if (
    kinds.size > 0 &&
    [...kinds].every((k) => k === "buraxilis_9" || k === "buraxilis_10_11")
  ) {
    return "buraxilis";
  }
  return "manual";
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
  const [listPrice, setListPrice] = useState(0);
  const [resaleEnabled, setResaleEnabled] = useState(false);
  const [kinds, setKinds] = useState<Set<ExamKind>>(new Set());
  const [err, setErr] = useState<string | null>(null);

  const didAutoEnableResale = useRef(false);
  useEffect(() => {
    if (!canUmumi || didAutoEnableResale.current) return;
    if (!(Number(listPrice) > 0)) return;
    if (!resaleEnabled) setResaleEnabled(true);
    didAutoEnableResale.current = true;
  }, [canUmumi, listPrice, resaleEnabled]);

  const gradesPayload: SessionGradeSpec[] = useMemo(() => {
    const qc = Math.min(200, Math.max(1, questionCount));
    const out: SessionGradeSpec[] = [];
    for (const g of gradesForKinds(kinds)) {
      for (const lang of LANGS) {
        out.push({ grade_level: g, language_section: lang, question_count: qc });
      }
    }
    return out;
  }, [kinds, questionCount]);

  const scoringMode = scoringForKinds(kinds);

  const toggleKind = (id: ExamKind) => {
    setKinds((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  const mut = useMutation({
    mutationFn: () => {
      if (!title.trim()) throw new Error("Ad vacibdir");
      if (kinds.size < 1) throw new Error("Ən azı bir imtahan növü seçin");
      if (gradesPayload.length < 1) throw new Error("Seçilmiş növə uyğun sinif yoxdur");
      if (!canUmumi && (courseId === "" || courseId == null)) {
        throw new Error("Kurs seçin");
      }
      return createExamSession({
        title: title.trim(),
        course_id: canUmumi ? null : Number(courseId),
        exam_category: categoryForKinds(kinds),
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
              Seçilmiş bütün imtahan növlərinə eyni sual sayı tətbiq olunur.
            </p>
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
                <p className={examLabel}>İmtahan növləri</p>
                <p className="mt-0.5 text-[12px] font-normal text-[#8e8e93]">
                  Hər növü ayrı seçin. Seçilmiş növlərə uyğun sinif/bölmə sessiyada yaradılır.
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
                    className={`flex min-h-11 cursor-pointer items-center gap-3 rounded-[12px] px-3 py-2.5 ring-1 ${
                      on ? "bg-white ring-[#007aff]/40" : "bg-[#f2f2f7] ring-transparent"
                    }`}
                  >
                    <input type="checkbox" checked={on} onChange={() => toggleKind(k.id)} />
                    <span className="text-[15px] font-medium text-[#1d1d1f]">{k.label}</span>
                  </label>
                );
              })}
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

          {scoringMode === "manual" ? (
            <label className="flex min-h-11 items-center gap-2 text-[15px] text-[#1d1d1f]">
              <input type="checkbox" checked={useDim} onChange={(e) => setUseDim(e.target.checked)} />
              Sadə xal şablonu (1–20 = 1, 21–30 = 2) — istəyə bağlı
            </label>
          ) : (
            <p className="text-[12px] text-[#6e6e73]">
              Bal hesablaması seçilmiş imtahan növünə görə təyin olunur.
            </p>
          )}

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
