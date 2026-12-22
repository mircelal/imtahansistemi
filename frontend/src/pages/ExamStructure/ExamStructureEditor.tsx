import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { useNavigate } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { createExam, getExam, listScoreRules, updateExam, type Exam } from "../../api/exams";
import {
  applyExamScoringProfile,
  listExamScoringProfiles,
  type ExamScoringProfile,
} from "../../api/examScoringProfiles";
import {
  fetchAnswerSheetPdfBlob,
  generateAnswerSheet,
  getApiErrorMessage,
  listExamSheetTemplates,
} from "../../api/answerSheets";
import { listAnswerSheetPresets } from "../../api/sheetPresets";
import { listExamSessions } from "../../api/examSessions";
import { ensureUniversalStocks, listAnswerSheetStocks, stockConfigForKinds, stockPdfForKinds } from "../../api/sheetStocks";
import { listBankSubjects } from "../../api/questionBank";
import { listScoringFormulaPresets } from "../../api/scoringFormulaPresets";
import Button from "../../components/ui/Button";
import ExamSubjectCodeSelect, {
  slugSubjectCode,
  type SubjectOption,
} from "../Exams/components/ExamSubjectCodeSelect";
import QuestionKindList from "../Exams/components/QuestionKindList";
import ScoringProfileApplyBar from "../Exams/components/ScoringProfileApplyBar";
import { collapseKindRuns, kindRunCoverageError, type KindRun } from "../Exams/kindRuns";
import {
  BIND_ANSWER_SHEET_TO_EXAM,
  freshTemplateFromExam,
  mergeStructureIntoTemplate,
  paperFromConfig,
  SHEET_PAPERS,
  type SheetPaper,
} from "./answerSheetFormat";
import { createAnswerSheetPreset, getAnswerSheetPreset, updateAnswerSheetPreset } from "../../api/sheetPresets";
import {
  buildAnswerSheetRequestPayload,
  buildIdentityFieldsFromSelection,
  defaultAnswerCardIdentity,
  identityForExamCourse,
  type AnswerCardIdentitySelection,
} from "../Exams/buildAnswerCardIdentity";

type SubjectRow = {
  code: string;
  title: string;
  weight: number;
  priority: number;
  formula: "raw_sum" | "weighted_linear";
  closed_coeff: number;
  open_coded_coeff: number;
  open_written_coeff: number;
  relative_max: number;
  round_step: number;
  guess_correction: boolean;
  is_extra?: boolean;
  /** Saxlanmamış əlavə açarlar */
  raw: Record<string, unknown>;
};

function emptySubject(priority: number, code = "", title = ""): SubjectRow {
  return {
    code,
    title: title || code,
    weight: 1,
    priority,
    formula: "raw_sum",
    closed_coeff: 1,
    open_coded_coeff: 1,
    open_written_coeff: 1,
    relative_max: 100,
    round_step: 0.1,
    guess_correction: false,
    raw: {},
  };
}

type BlockRow = {
  subject_code: string;
  from_q: number;
  to_q: number;
};

const IDENTITY_FIELDS = [
  ["student_code", "Şagird nömrəsi (6 rəqəm)"],
  ["school", "Məktəb nömrəsi"],
  ["class_num", "Sinif"],
  ["phone", "Əlaqə nömrəsi"],
  ["first_name", "Ad"],
  ["last_name", "Soyad"],
  ["father_name", "Ata adı"],
  ["foreign_lang", "Xarici dil"],
  ["group", "Qrup (1–5)"],
  ["variant", "Variant (A/B)"],
  ["section", "Bölmə (Az/RU/GÜ)"],
] as const satisfies ReadonlyArray<readonly [keyof AnswerCardIdentitySelection, string]>;

const labelClass = "block text-[12px] font-medium text-[#6e6e73]";
const inputClass =
  "mt-1 min-h-10 w-full rounded-[12px] border-0 bg-[#e8e8ed] px-3 text-[14px] text-[#1d1d1f] outline-none focus:bg-white focus:ring-4 focus:ring-[#007aff]/20";

function isRecord(value: unknown): value is Record<string, unknown> {
  return value != null && typeof value === "object" && !Array.isArray(value);
}

function blockLength(row: BlockRow): number {
  const from = Math.floor(Number(row.from_q));
  const to = Math.floor(Number(row.to_q));
  if (!Number.isFinite(from) || !Number.isFinite(to)) return 1;
  return Math.max(1, Math.abs(to - from) + 1);
}

/** Sıra dəyişəndə hər blokun uzunluğu qalır, nömrələr 1-dən yenidən yığılır. */
export function renumberBlocks(rows: BlockRow[]): BlockRow[] {
  let cursor = 1;
  return rows.map((row) => {
    const length = blockLength(row);
    const next = { ...row, from_q: cursor, to_q: cursor + length - 1 };
    cursor += length;
    return next;
  });
}

function moveBlocks(rows: BlockRow[], index: number, dir: -1 | 1): BlockRow[] {
  const target = index + dir;
  if (target < 0 || target >= rows.length) return rows;
  const next = rows.slice();
  const [moved] = next.splice(index, 1);
  next.splice(target, 0, moved);
  return renumberBlocks(next);
}

function readSubjects(gc: Record<string, unknown>): SubjectRow[] {
  const subs = Array.isArray(gc.subjects) ? gc.subjects : [];
  return subs.filter(isRecord).flatMap((s) => {
    const code = String(s.code ?? "").trim();
    if (!code) return [];
    const formulaRaw = String(s.formula ?? "raw_sum");
    const fp = isRecord(s.formula_params) ? s.formula_params : {};
    return [
      {
        code,
        title: String(s.title ?? code).trim(),
        weight: Number(s.weight) > 0 ? Number(s.weight) : 1,
        priority: Number.isFinite(Number(s.priority)) ? Math.floor(Number(s.priority)) : 0,
        formula: formulaRaw === "weighted_linear" ? "weighted_linear" : "raw_sum",
        closed_coeff: Number(fp.closed_coeff) || 1,
        open_coded_coeff: Number(fp.open_coded_coeff) || 1,
        open_written_coeff: Number(fp.open_written_coeff) || 1,
        relative_max: Number(fp.relative_max) || 100,
        round_step: Number(fp.round_step) || 0.1,
        guess_correction: Boolean(fp.guess_correction),
        is_extra: Boolean(s.is_extra),
        raw: s,
      } satisfies SubjectRow,
    ];
  });
}

function readBlocks(gc: Record<string, unknown>): BlockRow[] {
  const blocks = Array.isArray(gc.question_blocks) ? gc.question_blocks : [];
  return blocks.filter(isRecord).flatMap((b) => {
    const subject_code = String(b.subject_code ?? "").trim();
    if (!subject_code) return [];
    return [
      {
        subject_code,
        from_q: Number(b.from_q) || 1,
        to_q: Number(b.to_q) || 1,
      },
    ];
  });
}

function structureFromExam(ex: Exam) {
  const gc = isRecord(ex.grading_config) ? ex.grading_config : {};
  const ac = gc.answer_card_identity;
  const identity = identityForExamCourse(
    {
      ...defaultAnswerCardIdentity(),
      ...(isRecord(ac) ? (ac as Partial<AnswerCardIdentitySelection>) : {}),
    },
    ex.course_id,
  );
  return {
    title: String(gc.answer_card_title ?? "").trim(),
    subtitle: String(gc.answer_card_subtitle ?? "").trim(),
    identity,
    subjects: readSubjects(gc),
    blocks: readBlocks(gc),
    paper: paperFromConfig(gc.answer_sheet_format),
    kindRuns: collapseKindRuns(
      (Array.isArray(gc.kind_runs) && gc.kind_runs.length
        ? gc.kind_runs
        : Array.isArray(gc.booklet_sections)
          ? gc.booklet_sections
          : []) as {
        from_q: number;
        to_q: number;
        qtype?: string;
        parts?: number;
        choices?: number;
        lines?: number;
      }[],
    ),
  };
}

function subjectIssue(rows: SubjectRow[]): string | null {
  const codes = rows.map((r) => r.code.trim()).filter(Boolean);
  const dup = codes.find((code, index) => codes.indexOf(code) !== index);
  if (dup) return `Fənn kodu təkrarlanır: ${dup}`;
  if (rows.some((r) => !r.code.trim() && r.title.trim())) return "Fənn kodu boşdur.";
  for (const row of rows) {
    if (!row.code.trim()) continue;
    if (!(Number(row.weight) > 0)) return `«${row.code}» çəkisi 0-dan böyük olmalıdır.`;
  }
  return null;
}

function blockIssue(blocks: BlockRow[], questionCount: number, codes: Set<string>): string | null {
  if (questionCount <= 0) {
    return blocks.length > 0 ? "Planlı sual sayı 0-dır — sual bloku saxlanmır." : null;
  }
  const ranges: { from: number; to: number }[] = [];
  for (const row of blocks) {
    const code = row.subject_code.trim();
    if (!code) return "Hər sual blokunda fənn seçin.";
    if (!codes.has(code)) {
      return `Sual bloklarında «${code}» kodu var, amma fənn siyahısında yoxdur — əvvəlcə fənn əlavə edin.`;
    }
    const a = Math.floor(Number(row.from_q));
    const b = Math.floor(Number(row.to_q));
    if (!Number.isFinite(a) || !Number.isFinite(b)) return "Sual aralığı rəqəm olmalıdır.";
    const from = Math.min(a, b);
    const to = Math.max(a, b);
    if (from < 1 || (questionCount > 0 && to > questionCount)) {
      return `Aralıq ${from}–${to} planlı sual sayına (${questionCount}) sığmır.`;
    }
    for (const prev of ranges) {
      if (!(to < prev.from || from > prev.to)) {
        return `Aralıqlar üst-üstə düşür: ${from}–${to} və ${prev.from}–${prev.to}.`;
      }
    }
    ranges.push({ from, to });
  }
  if (ranges.length > 0 && questionCount > 0) {
    const covered = ranges.reduce((sum, range) => sum + (range.to - range.from + 1), 0);
    if (covered !== questionCount) {
      return `Sual blokları cəmi ${covered} sual əhatə edir, planlı sual sayı ${questionCount}-dir.`;
    }
  }
  return null;
}

const FORMAT_SLUGS = [
  "buraxilis_9",
  "buraxilis_11_format",
  "blok",
  "monitorinq_iv",
  "monitorinq_vi",
  "serbest_1",
  "serbest_2",
  "serbest_3",
  "serbest_4",
] as const;

const FORMAT_LABELS: Partial<Record<(typeof FORMAT_SLUGS)[number], string>> = {
  buraxilis_11_format: "10-11",
};

function canonicalFormatSlug(raw: string): (typeof FORMAT_SLUGS)[number] | null {
  const slug = raw.trim().toLowerCase();
  if (slug === "buraxilis_10" || slug === "buraxilis_11_format") return "buraxilis_11_format";
  if (slug === "monitorinq_iv" || slug === "monitorinq_4") return "monitorinq_iv";
  if (slug === "monitorinq_vi" || slug === "monitorinq_6") return "monitorinq_vi";
  if ((FORMAT_SLUGS as readonly string[]).includes(slug)) return slug as (typeof FORMAT_SLUGS)[number];
  return null;
}

function formatSlugForExam(exam: Exam): string | null {
  const gc = isRecord(exam.grading_config) ? exam.grading_config : {};
  const storedRaw = String(gc.score_rule || "").trim().toLowerCase();
  if (storedRaw === "buraxilis_10" || storedRaw === "buraxilis_11_format") return "buraxilis_11_format";
  if ((FORMAT_SLUGS as readonly string[]).includes(storedRaw)) return storedRaw;
  const policy = isRecord(exam.grading_policy) ? exam.grading_policy : {};
  const mode = canonicalFormatSlug(String(policy.session_scoring_mode || policy.scoring_mode || ""));
  if (mode) return mode;
  const category = (exam.exam_category || "").trim().toLowerCase();
  const grade = exam.grade_level;
  if (category === "blok") return "blok";
  if (category === "buraxilis" && grade === 9) return "buraxilis_9";
  if (category === "buraxilis" && (grade === 10 || grade === 11)) return "buraxilis_11_format";
  return null;
}

function paperSizeFromPreset(
  presetId: number | null | undefined,
  presets: { id: number; template_config?: Record<string, unknown> }[] | undefined,
): "A4" | "A3" | "A4L" | "A3L" {
  if (presetId == null || !presets?.length) return "A4";
  const raw = presets.find((item) => item.id === presetId)?.template_config?.paper_size;
  if (raw === "A3" || raw === "A4L" || raw === "A3L" || raw === "A4") return raw;
  return "A4";
}

function Panel({ title, hint, children }: { title: string; hint: string; children: ReactNode }) {
  return (
    <section className="rounded-[12px] bg-[#f5f5f7] p-4">
      <h3 className="text-[15px] font-semibold text-[#1d1d1f]">{title}</h3>
      <p className="mt-1 text-[13px] leading-snug text-[#6e6e73]">{hint}</p>
      <div className="mt-3">{children}</div>
    </section>
  );
}

type Props = {
  examId?: number | null;
  onOpenDesigner?: () => void;
};

export default function ExamStructureEditor({ examId, onOpenDesigner }: Props) {
  const hasExam = examId != null && examId > 0;
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const hydrated = useRef(false);
  const [loaded, setLoaded] = useState(false);
  const [title, setTitle] = useState("");
  const [subtitle, setSubtitle] = useState("");
  const [identity, setIdentity] = useState<AnswerCardIdentitySelection>(() => defaultAnswerCardIdentity());
  const [subjects, setSubjects] = useState<SubjectRow[]>([]);
  const [blocks, setBlocks] = useState<BlockRow[]>([]);
  const [kindRuns, setKindRuns] = useState<KindRun[]>([]);
  const [chosenFormat, setChosenFormat] = useState<string | null>(null);
  const [formatQuestionCount, setFormatQuestionCount] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [savedOk, setSavedOk] = useState(false);
  const [unsaved, setUnsaved] = useState(false);
  const [paperFormat, setPaperFormat] = useState<SheetPaper>("A4");
  const [paperBusy, setPaperBusy] = useState(false);
  const [pdfBusy, setPdfBusy] = useState(false);
  const [cardSheet, setCardSheet] = useState<string | null>(null);
  const [cardPdfUrl, setCardPdfUrl] = useState<string | null>(null);
  const [cardSessionId, setCardSessionId] = useState<number | null>(null);

  const sessionsQ = useQuery({
    queryKey: ["exam-sessions", "card-pick"],
    queryFn: () => listExamSessions(),
  });
  const sheetPresetsQ = useQuery({
    queryKey: ["answer-sheet-presets"],
    queryFn: () => listAnswerSheetPresets(),
    enabled: hasExam,
  });

  const examQ = useQuery({
    queryKey: ["exam", examId],
    queryFn: () => getExam(examId as number),
    enabled: hasExam,
  });
  const bankQ = useQuery({
    queryKey: ["bank-subjects", "exam-structure"],
    queryFn: () => listBankSubjects(true),
  });
  const presetsQ = useQuery({
    queryKey: ["scoring-formula-presets", "exam-structure"],
    queryFn: () => listScoringFormulaPresets({ active_only: true }),
  });
  const rulesQ = useQuery({
    queryKey: ["exam-score-rules"],
    queryFn: listScoreRules,
  });
  const profilesQ = useQuery({
    queryKey: ["exam-scoring-profiles", "structure-formats"],
    queryFn: () => listExamScoringProfiles({ active_only: true }),
  });
  const autoFormat = useRef(false);

  function applyExam(ex: Exam) {
    const next = structureFromExam(ex);
    setTitle(next.title);
    setSubtitle(next.subtitle);
    setIdentity(next.identity);
    setSubjects(next.subjects);
    setBlocks(next.blocks);
    setKindRuns(next.kindRuns);
    setPaperFormat(next.paper);
    setLoaded(true);
  }

  useEffect(() => {
    hydrated.current = false;
    autoFormat.current = false;
    setChosenFormat(null);
    setFormatQuestionCount(null);
    setLoaded(false);
    setError(null);
    setSavedOk(false);
    setUnsaved(false);
    setPaperFormat("A4");
    setCardSheet(null);
    setCardPdfUrl((prev) => {
      if (prev) URL.revokeObjectURL(prev);
      return null;
    });
  }, [examId]);

  useEffect(() => {
    if (!hasExam || examId == null) return;
    if (sessionStorage.getItem("structure-pdf-saved") !== String(examId)) return;
    sessionStorage.removeItem("structure-pdf-saved");
    setSavedOk(true);
  }, [hasExam, examId]);

  useEffect(() => {
    if (!hasExam || examId == null) return;
    let cancel = false;
    void listExamSheetTemplates(examId)
      .then((rows) => {
        if (cancel) return;
        const hit = rows
          .filter((row) => !row.is_draft && row.sheet_uuid && row.pdf_path)
          .sort((a, b) => b.created_at.localeCompare(a.created_at))[0];
        if (hit?.sheet_uuid) setCardSheet(hit.sheet_uuid);
      })
      .catch(() => {});
    return () => {
      cancel = true;
    };
  }, [hasExam, examId, savedOk]);

  const questionCount = formatQuestionCount ?? examQ.data?.question_count ?? 0;
  const readyCardName = (rulesQ.data ?? []).find((rule) => rule.slug === chosenFormat)?.answer_card?.trim() || "";

  useEffect(() => {
    if (!readyCardName) return;
    let cancel = false;
    const timer = window.setTimeout(() => {
      setPdfBusy(true);
      void (async () => {
        try {
          try {
            await ensureUniversalStocks();
          } catch {
            /* siyahı kifayətdir */
          }
          const stocks = await listAnswerSheetStocks({ scope: "global_only", active_only: true });
          const hit = stocks.find((stock) => stock.name === readyCardName);
          if (!hit || cancel) return;
          const blob = await stockPdfForKinds(hit.id, {
            kind_runs: kindRuns,
            question_count: questionCount,
            session_id: cardSessionId,
          });
          if (cancel) return;
          const url = URL.createObjectURL(blob);
          setCardPdfUrl((prev) => {
            if (prev) URL.revokeObjectURL(prev);
            return url;
          });
        } catch {
          /* kart hələ nəşr olunmayıbsa forma açıq qalır */
        } finally {
          if (!cancel) setPdfBusy(false);
        }
      })();
    }, 400);
    return () => {
      cancel = true;
      window.clearTimeout(timer);
    };
  }, [readyCardName, kindRuns, questionCount, cardSessionId]);

  useEffect(() => {
    if (!hasExam || examId == null || !cardSheet || readyCardName) return;
    let cancel = false;
    void fetchAnswerSheetPdfBlob(examId, cardSheet)
      .then((blob) => {
        if (cancel) return;
        const url = URL.createObjectURL(blob);
        setCardPdfUrl((prev) => {
          if (prev) URL.revokeObjectURL(prev);
          return url;
        });
      })
      .catch(() => {});
    return () => {
      cancel = true;
    };
  }, [hasExam, examId, cardSheet, readyCardName]);

  useEffect(() => {
    if (hasExam) return;
    hydrated.current = true;
    setLoaded(true);
  }, [hasExam]);

  useEffect(() => {
    if (!hasExam || hydrated.current) return;
    const ex = examQ.data;
    if (!ex || ex.id !== examId) return;
    applyExam(ex);
    hydrated.current = true;
  }, [examQ.data, examId, hasExam]);

  const courseId = examQ.data?.course_id ?? null;
  const visibleTitle = title.trim() || "CAVAB KARTI";

  const subjectOptions = useMemo((): SubjectOption[] => {
    const byCode = new Map<string, SubjectOption>();
    for (const row of subjects) {
      const code = row.code.trim();
      if (!code) continue;
      byCode.set(code, { code, title: row.title.trim() || code });
    }
    for (const subject of bankQ.data ?? []) {
      const code = (subject.short_code || slugSubjectCode(subject.name)).trim();
      if (!code || byCode.has(code)) continue;
      byCode.set(code, { code, title: subject.name });
    }
    return [...byCode.values()];
  }, [subjects, bankQ.data]);

  const blockSubjectOptions = useMemo(
    () =>
      subjects
        .map((row) => ({ code: row.code.trim(), title: row.title.trim() || row.code.trim() }))
        .filter((row) => row.code.length > 0),
    [subjects],
  );

  const identityPreview = useMemo(
    () => buildIdentityFieldsFromSelection(identityForExamCourse(identity, courseId)),
    [identity, courseId],
  );

  const codes = useMemo(
    () => new Set(subjects.map((row) => row.code.trim()).filter(Boolean)),
    [subjects],
  );
  const kindIssue = kindRuns.length ? kindRunCoverageError(kindRuns, questionCount) : null;
  const issue = subjectIssue(subjects) ?? blockIssue(blocks, questionCount, codes) ?? kindIssue;

  function profileForSlug(slug: string): ExamScoringProfile | undefined {
    const aliases =
      slug === "buraxilis_11_format" ? ["buraxilis_11_format", "buraxilis_11", "buraxilis_10"] : [slug];
    const profiles = profilesQ.data ?? [];
    for (const key of aliases) {
      const hit = profiles.find((profile) => String(profile.formula_config?.slug || "").trim() === key);
      if (hit) return hit;
    }
    return undefined;
  }

  function fillFromProfile(profile: ExamScoringProfile, slug: string) {
    const fc = isRecord(profile.formula_config) ? profile.formula_config : {};
    const subs = Array.isArray(fc.subjects) ? fc.subjects.filter(isRecord) : [];
    const questionBlocks = subs.flatMap((subject) => {
      const code = String(subject.code ?? "").trim();
      if (!code || subject.from_q == null || subject.to_q == null) return [];
      return [{ subject_code: code, from_q: Number(subject.from_q), to_q: Number(subject.to_q) }];
    });
    const gc: Record<string, unknown> = {
      subjects: subs,
      question_blocks: questionBlocks,
    };
    setSubjects(readSubjects(gc));
    setBlocks(readBlocks(gc));
    setKindRuns(
      collapseKindRuns(
        (Array.isArray(fc.kind_runs) ? fc.kind_runs : []) as {
          from_q: number;
          to_q: number;
          qtype?: string;
          parts?: number;
          choices?: number;
          lines?: number;
        }[],
      ),
    );
    const count = Number(fc.question_count);
    if (Number.isFinite(count) && count > 0) setFormatQuestionCount(count);
    setChosenFormat(slug);
    setSavedOk(false);
    setError(null);
  }

  const applyFormat = useMutation({
    mutationFn: async (slug: string) => {
      const profile = profileForSlug(slug);
      if (!profile) throw new Error("Bu formatın profili tapılmadı");
      fillFromProfile(profile, slug);
      if (!hasExam) return null;
      return applyExamScoringProfile(examId as number, profile.id, {
        replace_blocks: true,
        update_exam_fields: true,
      });
    },
    onSuccess: async (saved) => {
      if (!saved || !hasExam) return;
      hydrated.current = false;
      setLoaded(false);
      await queryClient.invalidateQueries({ queryKey: ["exam", examId] });
    },
    onError: (err: unknown) => setError(getApiErrorMessage(err)),
  });

  useEffect(() => {
    if (!loaded || autoFormat.current || chosenFormat || subjects.length > 0 || applyFormat.isPending) return;
    const exam = examQ.data;
    if (!exam || exam.id !== examId) return;
    const slug = formatSlugForExam(exam);
    if (!slug || !profileForSlug(slug)) return;
    autoFormat.current = true;
    applyFormat.mutate(slug);
  }, [applyFormat, chosenFormat, examId, examQ.data, loaded, profilesQ.data, subjects.length]);

  function dirty() {
    setSavedOk(false);
    setUnsaved(true);
  }

  function addSubject(code = "", subjectTitle = "") {
    dirty();
    setSubjects((rows) => {
      if (code && rows.some((row) => row.code.trim() === code)) return rows;
      return [...rows, emptySubject(rows.length + 1, code, subjectTitle)];
    });
  }

  const saveMut = useMutation({
    mutationFn: async (id: number) => {
      const subjectPayload = subjects
        .filter((row) => row.code.trim())
        .map((row) => {
          const { raw, ...rest } = row;
          return {
            ...raw,
            code: rest.code.trim(),
            title: rest.title.trim() || rest.code.trim(),
            weight: Number(rest.weight) > 0 ? Number(rest.weight) : 1,
            priority: Math.max(0, Math.floor(Number(rest.priority) || 0)),
            formula: rest.formula,
            is_extra: Boolean(rest.is_extra),
            formula_params: {
              closed_coeff: rest.closed_coeff,
              open_coded_coeff: rest.open_coded_coeff,
              open_written_coeff: rest.open_written_coeff,
              relative_max: rest.relative_max,
              round_step: rest.round_step,
              guess_correction: rest.guess_correction,
            },
          };
        });
      const question_blocks = blocks.map((row) => {
        const a = Math.max(1, Math.floor(Number(row.from_q)));
        const b = Math.max(1, Math.floor(Number(row.to_q)));
        return {
          subject_code: row.subject_code.trim(),
          from_q: Math.min(a, b),
          to_q: Math.max(a, b),
        };
      });
      const existing = examQ.data?.grading_config;
      const base = isRecord(existing) ? existing : {};
      const span = question_blocks.reduce((max, row) => Math.max(max, row.to_q), 0);
      const nextCount = Math.max(questionCount, span);
      const slug = chosenFormat || (examQ.data ? formatSlugForExam(examQ.data) : null);
      const cardName = (rulesQ.data ?? []).find((rule) => rule.slug === slug)?.answer_card?.trim() || "";
      return updateExam(id, {
        ...(nextCount > 0 ? { question_count: nextCount } : {}),
        grading_config: {
          ...base,
          subjects: subjectPayload,
          question_blocks,
          kind_runs: kindRuns,
          answer_card_identity: identityForExamCourse(identity, courseId),
          answer_card_title: title.trim(),
          answer_card_subtitle: subtitle.trim(),
          answer_sheet_format: paperFormat,
          ...(cardName ? { answer_card: cardName } : {}),
        },
      });
    },
    onSuccess: (saved) => {
      queryClient.setQueryData(["exam", saved.id], saved);
    },
  });

  async function save() {
    setError(null);
    if (issue) {
      setError(issue);
      return;
    }
    let saved: Exam;
    const fresh = !hasExam;
    try {
      let id = examId ?? 0;
      if (fresh) {
        const span = blocks.reduce((max, row) => Math.max(max, Math.floor(Number(row.to_q)) || 0), 0);
        const created = await createExam({
          title: title.trim() || "Cavab kartı",
          question_count: Math.min(200, Math.max(questionCount, span, 1)),
          options_per_question: 5,
          columns_count: 4,
          negative_marking: false,
          negative_ratio: 0,
          is_active: true,
          content_mode: "answer_key_only",
        });
        id = created.id;
      }
      saved = await saveMut.mutateAsync(id);
      applyExam(saved);
      setSavedOk(true);
      setUnsaved(false);
      if (fresh) {
        navigate(`/exam-structure?exam=${saved.id}`, { replace: true });
      }
    } catch (err) {
      setSavedOk(false);
      setError(getApiErrorMessage(err));
    }
  }

  async function createPaper() {
    setError(null);
    if (!hasExam || unsaved || !examQ.data) {
      setError("Əvvəl strukturu saxlayın");
      return;
    }
    const exam = examQ.data;
    const existingId = BIND_ANSWER_SHEET_TO_EXAM ? exam.answer_sheet_preset_id ?? null : null;
    if (existingId) {
      const ok = window.confirm("Bu imtahanın cavab kağızı yenilənsin? Yeni kağız yaradılmayacaq.");
      if (!ok) return;
    }
    setPaperBusy(true);
    try {
      const gc = isRecord(exam.grading_config) ? exam.grading_config : {};
      const slug = formatSlugForExam(exam) || chosenFormat;
      const cardName =
        String(gc.answer_card ?? "").trim() ||
        (rulesQ.data ?? []).find((rule) => rule.slug === slug)?.answer_card?.trim() ||
        "";
      if (cardName) {
        try {
          await ensureUniversalStocks();
        } catch {
          /* menecer siyahıdan istifadə edir */
        }
        const stocks = await listAnswerSheetStocks({ scope: "global_only", active_only: true });
        const hit = stocks.find((stock) => stock.name === cardName);
        if (!hit) throw new Error(`Hazır kart tapılmadı: ${cardName}`);
        const template = await stockConfigForKinds(hit.id, { kind_runs: kindRuns, question_count: questionCount });
        const created = await createAnswerSheetPreset({
          course_id: exam.course_id ?? null,
          name: hit.name.slice(0, 120),
          description: null,
          template_config: template,
        });
        navigate(`/designer?presetId=${created.id}&examId=${exam.id}`);
        return;
      }
      const freshConfig = freshTemplateFromExam(exam);
      const name = (String(exam.grading_config?.answer_card_title ?? "").trim() || exam.title || "Cavab kağızı").slice(0, 120);
      let presetId = existingId;
      if (existingId) {
        const current = await getAnswerSheetPreset(existingId);
        const updated = await updateAnswerSheetPreset(existingId, {
          name,
          template_config: mergeStructureIntoTemplate(current.template_config, freshConfig),
        });
        presetId = updated.id;
      } else {
        const created = await createAnswerSheetPreset({
          course_id: exam.course_id,
          name,
          description: BIND_ANSWER_SHEET_TO_EXAM ? `İmtahan #${exam.id}` : null,
          template_config: freshConfig,
        });
        presetId = created.id;
        if (BIND_ANSWER_SHEET_TO_EXAM) {
          await updateExam(exam.id, { answer_sheet_preset_id: created.id });
        }
      }
      navigate(`/designer?presetId=${presetId}&examId=${exam.id}`);
    } catch (err) {
      setError(getApiErrorMessage(err));
    } finally {
      setPaperBusy(false);
    }
  }

  if (hasExam && examQ.isError) {
    return (
      <p className="text-[14px] text-[#d70015]">
        {getApiErrorMessage(examQ.error)}{" "}
        <button type="button" className="font-semibold text-[#007aff]" onClick={() => void examQ.refetch()}>
          Yenidən yüklə
        </button>
      </p>
    );
  }

  if (hasExam && (!loaded || examQ.data?.id !== examId)) {
    return <p className="text-[14px] text-[#6e6e73]">Yüklənir…</p>;
  }

  const exam = hasExam ? examQ.data : undefined;
  const paperControls = (
    <>
      <select
        aria-label="Cavab kağızının formatı"
        className="rounded-[12px] border border-[#d2d2d7] bg-white px-3 py-2 text-[13px] font-semibold text-[#1d1d1f]"
        value={paperFormat}
        onChange={(event) => {
          dirty();
          setPaperFormat(event.target.value as SheetPaper);
        }}
      >
        {SHEET_PAPERS.map((item) => (
          <option key={item.id} value={item.id}>
            {item.label}
          </option>
        ))}
      </select>
      <Button type="button" size="sm" variant="secondary" disabled={paperBusy || saveMut.isPending} onClick={() => void createPaper()}>
        {paperBusy ? "Yaradılır…" : "CAVAB KAĞIZI YARAT"}
      </Button>
    </>
  );

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-[17px] font-semibold text-[#1d1d1f]">{exam?.title || "Struktur"}</h2>
          {exam ? (
            <p className="mt-1 text-[13px] text-[#6e6e73]">
              #{exam.id}
              {exam.grade_level != null ? ` · ${exam.grade_level}-ci sinif` : ""}
              {exam.language_section ? ` · ${exam.language_section}` : ""}
              {" · "}
              {questionCount} sual
            </p>
          ) : null}
        </div>
        <div className="flex flex-wrap gap-2">
          {onOpenDesigner ? (
            <Button type="button" variant="secondary" size="sm" onClick={onOpenDesigner}>
              Kart dizaynı
            </Button>
          ) : null}
          {paperControls}
          <Button type="button" size="sm" disabled={saveMut.isPending} onClick={() => void save()}>
            {saveMut.isPending ? "Saxlanılır…" : "Strukturu saxla"}
          </Button>
        </div>
      </div>

      <Panel
        title="Format"
        hint="9-cu buraxılış öz formatında qalır. 10 və 11 eyni formatdır — 11-ci sinif kartı, adı 10-11. Blok ayrıdır. 4-cü və 6-cı sinif monitorinqi ARTİ IV və ARTİ VI variantıdır. Sərbəst 1–4: 100 qapalı sual, 100 suallıq kart."
      >
        <div className="flex flex-wrap gap-2">
          {FORMAT_SLUGS.map((slug) => {
            const rule = (rulesQ.data ?? []).find((item) => item.slug === slug);
            const profile = profileForSlug(slug);
            const active = chosenFormat === slug || (!chosenFormat && exam != null && formatSlugForExam(exam) === slug);
            return (
              <button
                key={slug}
                type="button"
                disabled={!profile || applyFormat.isPending}
                className={`rounded-[12px] px-3 py-2 text-[13px] font-semibold disabled:opacity-40 ${
                  active ? "bg-[#007aff] text-white" : "bg-white text-[#1d1d1f]"
                }`}
                onClick={() => {
                  autoFormat.current = true;
                  applyFormat.mutate(slug);
                }}
              >
                {FORMAT_LABELS[slug] || rule?.name || profile?.name || slug}
              </button>
            );
          })}
        </div>
        {applyFormat.isPending ? (
          <p className="mt-2 text-[12px] text-[#6e6e73]">Format yazılır…</p>
        ) : readyCardName ? (
          <p className="mt-2 text-[12px] text-[#6e6e73]">Hazır kart: {readyCardName}</p>
        ) : null}
      </Panel>

      {hasExam && exam ? (
      <ScoringProfileApplyBar
        examId={examId as number}
        examCategory={exam.exam_category}
        onApplied={() => {
          hydrated.current = false;
          setLoaded(false);
          void queryClient.invalidateQueries({ queryKey: ["exam", examId] });
        }}
        onError={(msg) => setError(msg)}
      />
      ) : null}

      {issue ? <p className="text-[13px] text-[#d70015]">{issue}</p> : null}
      {error && error !== issue ? <p className="text-[13px] text-[#d70015]">{error}</p> : null}
      {savedOk ? (
        <p className="text-[13px] font-medium text-[#248a3d]">
          Struktur saxlanıldı.
        </p>
      ) : null}

      <Panel
        title="Cavab kartı — üst başlıq"
        hint="Kartın magenta zolağında görünən mətn. Boş saxlasanız «CAVAB KARTI» yazılır."
      >
        <label className={labelClass}>
          Başlıq
          <input
            className={inputClass}
            maxLength={72}
            placeholder="CAVAB KARTI"
            value={title}
            onChange={(e) => {
              dirty();
              setTitle(e.target.value);
            }}
          />
        </label>
        <p className="mt-2 text-[13px] text-[#6e6e73]">
          Kartda: <span className="font-semibold text-[#1d1d1f]">{visibleTitle}</span>
        </p>
        <label className={`${labelClass} mt-3`}>
          Alt sətir (istəyə bağlı)
          <input
            className={inputClass}
            maxLength={120}
            placeholder="məs. 11-ci sinif buraxılış · dekabr 2026"
            value={subtitle}
            onChange={(e) => {
              dirty();
              setSubtitle(e.target.value);
            }}
          />
        </label>
      </Panel>

      <Panel
        title="Cavab kartı — şəxsiyyət sahələri"
        hint="Ad, soyad və ata adı şaquli A–Z kodu ilə yan-yana durur. İşarələnən sahələr saxlananda kartın şəxsiyyət blokuna düşür."
      >
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            className="rounded-[12px] bg-white px-3 py-1.5 text-[12px] font-semibold text-[#1d1d1f]"
            onClick={() => {
              dirty();
              setIdentity(identityForExamCourse(defaultAnswerCardIdentity(), courseId));
            }}
          >
            Standart seçimlər
          </button>
          <button
            type="button"
            className="rounded-[12px] bg-white px-3 py-1.5 text-[12px] font-semibold text-[#1d1d1f]"
            onClick={() => {
              dirty();
              setIdentity(
                identityForExamCourse(
                  {
                    ...defaultAnswerCardIdentity(),
                    first_name: false,
                    last_name: false,
                    father_name: false,
                    phone: false,
                    foreign_lang: false,
                  },
                  courseId,
                ),
              );
            }}
          >
            Yalnız rəqəm və işarələr
          </button>
        </div>
        <ul className="mt-3 grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
          {IDENTITY_FIELDS.filter(([key]) => courseId != null || key !== "student_code").map(([key, lab]) => (
            <li key={key}>
              <label className="flex min-h-10 cursor-pointer items-center gap-2 rounded-[12px] bg-white px-3 py-2 text-[14px] text-[#1d1d1f]">
                <input
                  type="checkbox"
                  className="h-4 w-4 rounded accent-[#007aff]"
                  checked={identity[key]}
                  onChange={(e) => {
                    dirty();
                    setIdentity((prev) => ({ ...prev, [key]: e.target.checked }));
                  }}
                />
                <span>{lab}</span>
              </label>
            </li>
          ))}
        </ul>
        <p className="mt-2 text-[12px] text-[#6e6e73]">
          {identityPreview.length > 0
            ? `Kartda ${identityPreview.length} şəxsiyyət bloku yığılır.`
            : "Heç bir sahə seçilməyib."}
        </p>
      </Panel>

      <Panel
        title="Fənnlər (çəki, üstünlük, formula)"
        hint="İmtahandakı fənnləri siyahıdan seçin və ya özünüz yazın. Kod (məs. riyaz) bloklarda və balda istifadə olunur."
      >
        {(bankQ.data ?? []).length > 0 ? (
          <div className="mb-3">
            <p className="text-[11px] font-semibold uppercase tracking-wide text-[#6e6e73]">Siyahıdan əlavə et</p>
            <div className="mt-1.5 flex flex-wrap gap-1.5">
              {(bankQ.data ?? []).map((subject) => {
                const code = (subject.short_code || slugSubjectCode(subject.name)).trim();
                const on = subjects.some((row) => row.code.trim() === code);
                return (
                  <button
                    key={subject.id}
                    type="button"
                    disabled={on || !code}
                    className={`rounded-[10px] px-2.5 py-1 text-[12px] font-semibold ring-1 ${
                      on
                        ? "bg-white text-[#248a3d] ring-[#248a3d]/30"
                        : "bg-white text-[#1d1d1f] ring-[#d2d2d7] hover:bg-[#f5f5f7]"
                    } disabled:opacity-50`}
                    onClick={() => addSubject(code, subject.name)}
                  >
                    {on ? "✓ " : "+ "}
                    {subject.name}
                    {subject.short_code ? (
                      <span className="ml-1 font-mono text-[10px] text-[#6e6e73]">{subject.short_code}</span>
                    ) : null}
                  </button>
                );
              })}
            </div>
          </div>
        ) : null}
        <div className="space-y-2">
          {subjects.length === 0 ? (
            <p className="text-[13px] text-[#8e8e93]">Hələ fənn yoxdur — aşağıdan əlavə edin.</p>
          ) : null}
          {subjects.map((row, idx) => (
            <div key={`sub-${idx}`} className="space-y-2 rounded-[12px] bg-white p-3">
            <div className="flex flex-wrap items-end gap-2">
              <ExamSubjectCodeSelect
                className="min-w-[180px] flex-1"
                labelClassName={labelClass}
                inputClassName={inputClass}
                label="Fənn (siyahı / özün)"
                value={row.code}
                options={subjectOptions}
                allowEmpty={false}
                onChange={(code) => {
                  dirty();
                  const hit = subjectOptions.find((option) => option.code === code);
                  setSubjects((rows) =>
                    rows.map((item, i) =>
                      i === idx
                        ? {
                            ...item,
                            code,
                            title:
                              hit?.title && (!item.title.trim() || item.title === item.code)
                                ? hit.title
                                : item.title || hit?.title || code,
                          }
                        : item,
                    ),
                  );
                }}
              />
              <label className={`${labelClass} min-w-[140px] flex-[2]`}>
                Ad
                {row.is_extra ? (
                  <span className="ml-1 text-[11px] font-semibold text-[#b25000]">əlavə altqrup</span>
                ) : null}
                <input
                  className={inputClass}
                  value={row.title}
                  placeholder="Riyaziyyat"
                  onChange={(e) => {
                    dirty();
                    const value = e.target.value;
                    setSubjects((rows) => rows.map((item, i) => (i === idx ? { ...item, title: value } : item)));
                  }}
                />
              </label>
              <label className={`${labelClass} w-24`}>
                Çəki
                <input
                  className={inputClass}
                  type="number"
                  step={0.1}
                  min={0.1}
                  value={row.weight}
                  onChange={(e) => {
                    dirty();
                    const value = Number(e.target.value);
                    setSubjects((rows) =>
                      rows.map((item, i) => (i === idx ? { ...item, weight: Number.isFinite(value) ? value : 1 } : item)),
                    );
                  }}
                />
              </label>
              <label className={`${labelClass} w-24`}>
                Üstünlük
                <input
                  className={inputClass}
                  type="number"
                  min={0}
                  value={row.priority}
                  onChange={(e) => {
                    dirty();
                    const value = Number(e.target.value);
                    setSubjects((rows) =>
                      rows.map((item, i) =>
                        i === idx ? { ...item, priority: Number.isFinite(value) ? value : 0 } : item,
                      ),
                    );
                  }}
                />
              </label>
              <label className={`${labelClass} min-w-[140px]`}>
                Formula
                <select
                  className={inputClass}
                  value={row.formula}
                  onChange={(e) => {
                    dirty();
                    const formula = e.target.value === "weighted_linear" ? "weighted_linear" : "raw_sum";
                    setSubjects((rows) => rows.map((item, i) => (i === idx ? { ...item, formula } : item)));
                  }}
                >
                  <option value="raw_sum">Sadə cəm</option>
                  <option value="weighted_linear">Çəkili (DİM)</option>
                </select>
              </label>
              <label className={`${labelClass} min-w-[180px]`}>
                Şablondan doldur
                <select
                  className={inputClass}
                  defaultValue=""
                  onChange={(e) => {
                    const id = e.target.value;
                    e.target.value = "";
                    if (!id) return;
                    const preset = presetsQ.data?.find((item) => String(item.id) === id);
                    if (!preset) return;
                    dirty();
                    const engine = preset.engine === "weighted_linear" ? "weighted_linear" : "raw_sum";
                    const fp = preset.default_params || {};
                    setSubjects((rows) =>
                      rows.map((item, i) =>
                        i === idx
                          ? {
                              ...item,
                              formula: engine,
                              closed_coeff: Number(fp.closed_coeff ?? item.closed_coeff),
                              open_coded_coeff: Number(fp.open_coded_coeff ?? item.open_coded_coeff),
                              open_written_coeff: Number(fp.open_written_coeff ?? item.open_written_coeff),
                              relative_max: Number(fp.relative_max ?? item.relative_max),
                              round_step: Number(fp.round_step ?? item.round_step),
                              guess_correction: Boolean(fp.guess_correction ?? item.guess_correction),
                            }
                          : item,
                      ),
                    );
                  }}
                >
                  <option value="">— seçin —</option>
                  {(presetsQ.data ?? []).map((preset) => (
                    <option key={preset.id} value={preset.id}>
                      {preset.label}
                    </option>
                  ))}
                </select>
              </label>
              <button
                type="button"
                className="min-h-10 rounded-[12px] px-3 text-[13px] font-semibold text-[#ff3b30] hover:bg-[#ff3b30]/10"
                onClick={() => {
                  dirty();
                  setSubjects((rows) => rows.filter((_, i) => i !== idx));
                }}
              >
                Sil
              </button>
            </div>
              {row.formula === "weighted_linear" ? (
                <div className="grid grid-cols-2 gap-2 rounded-[12px] bg-[#f5f5f7] p-2 sm:grid-cols-3 lg:grid-cols-6">
                  {(
                    [
                      ["closed_coeff", "Qapalı əmsal"],
                      ["open_coded_coeff", "Kod əmsalı"],
                      ["open_written_coeff", "Yazılı əmsal"],
                      ["relative_max", "Maks nisbi"],
                      ["round_step", "Yuvarlaq"],
                    ] as const
                  ).map(([key, lab]) => (
                    <label key={key} className={labelClass}>
                      {lab}
                      <input
                        className={inputClass}
                        type="number"
                        step={0.01}
                        value={row[key]}
                        onChange={(e) => {
                          dirty();
                          const value = Number(e.target.value);
                          setSubjects((rows) =>
                            rows.map((item, i) =>
                              i === idx ? { ...item, [key]: Number.isFinite(value) ? value : item[key] } : item,
                            ),
                          );
                        }}
                      />
                    </label>
                  ))}
                  <label className="flex items-center gap-2 pt-5 text-[12px] text-[#1d1d1f]">
                    <input
                      type="checkbox"
                      checked={row.guess_correction}
                      onChange={(e) => {
                        dirty();
                        const value = e.target.checked;
                        setSubjects((rows) =>
                          rows.map((item, i) => (i === idx ? { ...item, guess_correction: value } : item)),
                        );
                      }}
                    />
                    Təxmin korreksiyası (−Y/4)
                  </label>
                </div>
              ) : null}
            </div>
          ))}
          <button
            type="button"
            className="rounded-[12px] bg-[#e8e8ed] px-3 py-2 text-[13px] font-semibold text-[#1d1d1f] hover:bg-[#dcdcde]"
            onClick={() => addSubject()}
          >
            + Fənn əlavə et
          </button>
        </div>
      </Panel>

      <Panel
        title="Sual blokları (fənnə görə sual aralıqları)"
        hint="Məsələn 1–20 Azərbaycan dili, 31–65 riyaziyyat. Oxlarla sıra dəyişəndə nömrələr yenidən yığılır; saxlayanda cavab kartı və yoxlama həmin sıra ilə uyğunlaşır. Artıq çap olunmuş kartı yenidən çıxarın."
      >
        <p className="mb-2 text-[12px] text-[#6e6e73]">Planlı sual sayı: {questionCount}</p>
        <div className="space-y-2">
          {blocks.length === 0 ? (
            <p className="text-[13px] text-[#8e8e93]">Blok yoxdur — bütün suallar bir aralığa yığıla bilər.</p>
          ) : null}
          {blocks.map((row, idx) => (
            <div key={`blk-${idx}`} className="flex flex-wrap items-end gap-2 rounded-[12px] bg-white p-3">
              <div className="flex flex-col gap-1 pb-1">
                <button
                  type="button"
                  className="h-8 w-8 rounded-[12px] bg-[#e8e8ed] text-[13px] font-semibold text-[#1d1d1f] disabled:opacity-30"
                  disabled={idx === 0}
                  aria-label="Bloku yuxarı"
                  onClick={() => {
                    dirty();
                    setBlocks((rows) => moveBlocks(rows, idx, -1));
                  }}
                >
                  ↑
                </button>
                <button
                  type="button"
                  className="h-8 w-8 rounded-[12px] bg-[#e8e8ed] text-[13px] font-semibold text-[#1d1d1f] disabled:opacity-30"
                  disabled={idx === blocks.length - 1}
                  aria-label="Bloku aşağı"
                  onClick={() => {
                    dirty();
                    setBlocks((rows) => moveBlocks(rows, idx, 1));
                  }}
                >
                  ↓
                </button>
              </div>
              <ExamSubjectCodeSelect
                className="min-w-[180px] flex-1"
                labelClassName={labelClass}
                inputClassName={inputClass}
                label="Fənn"
                value={row.subject_code}
                options={blockSubjectOptions.length > 0 ? blockSubjectOptions : subjectOptions}
                onChange={(code) => {
                  dirty();
                  setBlocks((rows) => rows.map((item, i) => (i === idx ? { ...item, subject_code: code } : item)));
                  if (code && !subjects.some((item) => item.code.trim() === code)) {
                    const hit = subjectOptions.find((option) => option.code === code);
                    addSubject(code, hit?.title || code);
                  }
                }}
              />
              <label className={`${labelClass} w-28`}>
                Başlanğıc (from)
                <input
                  className={inputClass}
                  type="number"
                  min={1}
                  value={row.from_q}
                  onChange={(e) => {
                    dirty();
                    const value = Number(e.target.value);
                    setBlocks((rows) =>
                      rows.map((item, i) => (i === idx ? { ...item, from_q: Number.isFinite(value) ? value : 1 } : item)),
                    );
                  }}
                />
              </label>
              <label className={`${labelClass} w-28`}>
                Son (to)
                <input
                  className={inputClass}
                  type="number"
                  min={1}
                  value={row.to_q}
                  onChange={(e) => {
                    dirty();
                    const value = Number(e.target.value);
                    setBlocks((rows) =>
                      rows.map((item, i) => (i === idx ? { ...item, to_q: Number.isFinite(value) ? value : 1 } : item)),
                    );
                  }}
                />
              </label>
              <button
                type="button"
                className="min-h-10 rounded-[12px] px-3 text-[13px] font-semibold text-[#ff3b30] hover:bg-[#ff3b30]/10"
                onClick={() => {
                  dirty();
                  setBlocks((rows) => rows.filter((_, i) => i !== idx));
                }}
              >
                Sil
              </button>
            </div>
          ))}
          <button
            type="button"
            className="rounded-[12px] bg-[#e8e8ed] px-3 py-2 text-[13px] font-semibold text-[#1d1d1f] hover:bg-[#dcdcde]"
            onClick={() => {
              dirty();
              setBlocks((rows) => {
                const code = subjects.find((item) => item.code.trim())?.code.trim() ?? "";
                if (rows.length === 0 && questionCount > 0) {
                  return [{ subject_code: code, from_q: 1, to_q: questionCount }];
                }
                const lastEnd = rows.reduce((max, item) => Math.max(max, Math.floor(Number(item.to_q)) || 0), 0);
                const from = lastEnd + 1;
                const to = questionCount > 0 ? Math.max(from, questionCount) : from;
                return [...rows, { subject_code: code, from_q: from, to_q: to }];
              });
            }}
          >
            + Blok əlavə et
          </button>
        </div>
        <div className="mt-4">
          <QuestionKindList
            runs={kindRuns}
            questionCount={questionCount || kindRuns.reduce((max, row) => Math.max(max, row.to_q), 0)}
            onChange={(runs) => {
              dirty();
              setKindRuns(runs);
            }}
          />
        </div>
      </Panel>

      {issue ? <p className="text-[13px] text-[#d70015]">{issue}</p> : null}
      {pdfBusy ? (
        <p className="text-[13px] font-medium text-[#6e6e73]">Cavab kartı PDF-i bu quruluşa uyğun hazırlanır və yüklənir…</p>
      ) : null}
      {error && error !== issue ? <p className="text-[13px] text-[#d70015]">{error}</p> : null}
      {savedOk ? (
        <p className="text-[13px] font-medium text-[#248a3d]">
          Struktur saxlanıldı.
        </p>
      ) : null}
      {readyCardName ? (
        <label className="flex flex-wrap items-center gap-2 text-[13px] text-[#1d1d1f]">
          <span className="font-semibold">Sessiya (istəyə bağlı)</span>
          <select
            aria-label="Cavab kartının sessiyası"
            className="rounded-[12px] border border-[#d2d2d7] bg-white px-3 py-2 text-[13px] font-semibold text-[#1d1d1f]"
            value={cardSessionId ?? ""}
            onChange={(e) => setCardSessionId(e.target.value ? Number(e.target.value) : null)}
          >
            <option value="">Ümumi — bütün sessiyalarda keçərli</option>
            {(sessionsQ.data ?? []).map((sess) => (
              <option key={sess.id} value={sess.id}>
                {sess.title}
              </option>
            ))}
          </select>
          <span className="text-[#6e6e73]">Seçilsə, sessiyanın adı kartda çap olunur və QR-ə yazılır.</span>
        </label>
      ) : null}
      {cardPdfUrl ? (
        <iframe
          title="Cavab kartı PDF"
          src={cardPdfUrl}
          className="h-[720px] w-full rounded-[12px] border border-[#d2d2d7] bg-white"
        />
      ) : null}
      <div className="flex flex-wrap items-center justify-end gap-2">
        {paperControls}
        <Button type="button" disabled={saveMut.isPending} onClick={() => void save()}>
          {saveMut.isPending ? "Saxlanılır…" : "Strukturu saxla"}
        </Button>
      </div>
    </div>
  );
}
