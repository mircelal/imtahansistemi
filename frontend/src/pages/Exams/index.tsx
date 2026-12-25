import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { useForm, Controller } from "react-hook-form";
import { Link, useLocation, useNavigate, useSearchParams } from "react-router-dom";
import {
  downloadAnswerSheetPdf,
  finalizeAnswerSheetDraft,
  generateAnswerSheet,
  getApiErrorMessage,
  listExamSheetTemplates,
  saveAnswerSheetDraft
} from "../../api/answerSheets";
import { listCourses } from "../../api/courses";
import { fetchCourseWallet } from "../../api/finance";
import type { Exam } from "../../api/exams";
import {
  AnswerKeyRow,
  applyDimExamPreset,
  createExam,
  deleteExam,
  downloadExamBookletCover,
  downloadExamQuestionBooklet,
  downloadExamQuestionBookletDocx,
  downloadAnswerKeyTemplate,
  downloadExternalBooklet,
  downloadFilledAnswerKeys,
  uploadExternalBooklet,
  getAnswerKey,
  getExam,
  getExamIntegrations,
  getExamReadiness,
  importAnswerKeyExcel,
  listExams,
  questionBookletPreviewPath,
  saveAnswerKey,
  updateExam,
  type ExamReadiness,
} from "../../api/exams";
import { listBankSubjects, listQuestionBank } from "../../api/questionBank";
import AiQuestionGenerator from "../../components/AiQuestionGenerator";
import { listAnswerSheetPresets } from "../../api/sheetPresets";
import { downloadAnswerSheetStockPdf, listAnswerSheetStocks } from "../../api/sheetStocks";
import { listScoringFormulaPresets } from "../../api/scoringFormulaPresets";
import {
  addQuestionsFromBankBulk,
  createQuestion,
  type Question,
  qtypeLabel,
  deleteQuestion,
  importQuestionsCsv,
  importQuestionsDocx,
  listQuestions,
} from "../../api/questions";
import { api } from "../../api/client";
import { useAuthStore } from "../../store/authStore";
import PageHeader from "../../components/ui/PageHeader";
import { plainTextFromHtml } from "../../utils/html";
import { bakuDatetimeLocalToIso } from "../../utils/dateFormat";
import {
  buildAnswerSheetRequestPayload,
  defaultAnswerCardIdentity,
  type AnswerCardIdentitySelection,
} from "./buildAnswerCardIdentity";
import ExamCreateForm, { type CreateSubjectDraft } from "./components/ExamCreateForm";
import type { ExamCreateContentPack } from "./components/ExamCreateBookletPanel";
import ExamCreateChooser from "./components/ExamCreateChooser";
import {
  findAzTemplate,
  resolveTemplateScoringProfileId,
  templateToFormPatch,
  type AzExamTemplate,
} from "./examAzTemplates";
import { bookletSectionsFromConfig, kindLabel, qtypeForQuestion } from "./bookletSections";
import {
  downloadSessionAnswerKeyTemplate,
  getExamSession,
  importSessionAnswerKeyExcel,
} from "../../api/examSessions";
import {
  SESSION_EXAM_KIND_LABEL,
  childPillLabel,
  groupChildrenByKind,
  kindForExam,
  kindIsStructured,
} from "./sessionExamKinds";
import { listExamScoringProfiles } from "../../api/examScoringProfiles";
import ExamListPage from "./components/ExamListPage";
import ExamSessionCreateForm from "./components/ExamSessionCreateForm";
import ScoringProfileApplyBar from "./components/ScoringProfileApplyBar";
import ExamIntegrationsStrip from "./components/ExamIntegrationsStrip";
import ExamSettingsEditor from "./components/ExamSettingsEditor";
import ExamWizardStepper from "./components/ExamWizardStepper";
import ExamQuestionBankPicker from "./components/ExamQuestionBankPicker";
import ExamQuestionEditor from "./components/ExamQuestionEditor";
import AiBrainPanel from "./components/AiBrainPanel";
import ExamQuestionsPanel, { ExamCsvImportZone, ExamDocxImportZone, type QuestionAddMode } from "./components/ExamQuestionsPanel";
import ExamWizardGuide from "./components/ExamWizardGuide";
import ExamStepSubNav from "./components/ExamStepSubNav";
import ExamAnswerSheetStep from "./components/ExamAnswerSheetStep";
import ExamBookletUploadCard from "./components/ExamBookletUploadCard";
import OnlineBookletImportCard from "./components/OnlineBookletImportCard";
import BlokQebulByGrade, { type GradeQebulSelection } from "./components/BlokQebulByGrade";
import { BLOK_ANSWER_SCOPES, type BlokAnswerScope } from "./blokAnswerScopes";
import QuestionKindList from "./components/QuestionKindList";
import ExamSubjectCodeSelect, {
  slugSubjectCode,
  type SubjectOption,
} from "./components/ExamSubjectCodeSelect";
import { ESSAY_BOX_SIZES, essaySizeIdFromLines } from "./essayBoxSizes";
import {
  choiceMetaForQuestion,
  collapseKindRuns,
  essayLines,
  multiSelectQuestions,
  questionMapBySubject,
  remapKindRuns,
  setEssayLinesForQuestion,
  type KindRun,
} from "./kindRuns";
import ExamWizardActionBar from "./components/ExamWizardActionBar";
import SheetStatusBadge, { sheetStatusFromReadiness } from "./components/SheetStatusBadge";
import { examWizardSteps, type ExamStep1SubSection } from "./examWizardSteps";
import { RichHtmlEditor } from "../../components/RichHtmlEditor";
import { examInput, examLabel, examPrimaryBtn, examSecondaryBtn, examSection, examSectionBody } from "./components/examUiTokens";
import {
  DEFAULT_BOOKLET_VARIANTS,
  defaultBookletConfig,
  resolveBookletConfig,
} from "../../constants/bookletLayoutSpec";

const BOOKLET_VARIANT_LETTERS = ["A", "B", "C", "D", "E", "F"] as const;

type PaperSize = "A4" | "A3" | "A4L" | "A3L";

function paperSizeFromPreset(
  presetId: number | null | undefined,
  presets: { id: number; template_config?: Record<string, unknown> }[] | undefined,
): PaperSize {
  if (presetId == null || !presets?.length) return "A4";
  const p = presets.find((x) => x.id === presetId);
  const raw = p?.template_config?.paper_size;
  if (raw === "A3" || raw === "A4L" || raw === "A3L" || raw === "A4") return raw;
  return "A4";
}

type ExamBasicsForm = {
  course_id: number | "";
  title: string;
  description: string;
  question_count: number;
  options_per_question: number;
  columns_count: number;
  scheduled_at: string;
  ends_at: string;
  seat_quota: string;
  venue: string;
  city: string;
  resale_enabled: boolean;
  add_ticket: boolean;
  ticket_title: string;
  ticket_description: string;
  ticket_price: number;
  ticket_quota: string;
  answer_sheet_preset_id: number | "";
  negative_marking: boolean;
  negative_ratio: number;
  list_price_amount: number;
  use_dim_preset: boolean;
  exam_category: string;
  scoring_profile_id: number | "";
  score_rule_slug: string;
  grade_level: number | "";
  manual_scoring: boolean;
  delivery_mode: "in_person" | "online" | "hybrid";
  duration_minutes: number | "";
  max_leave_count: number | "";
  timing_mode: "sync" | "flexible";
  schedule_kind: "fixed" | "anytime";
  max_attempts: number;
  shuffle_questions: boolean;
  shuffle_options: boolean;
  navigation_mode: "free" | "no_back";
  results_policy: "immediate" | "after_close" | "manual";
  question_pool_size: number | "";
  content_mode: "questions" | "answer_key_only";
};

type GradingSubjectRow = {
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
  /** DİM altqrup əlavə fənni */
  is_extra?: boolean;
};

type QuestionForm = {
  order_index: number;
  qtype: "mcq" | "tf" | "grid_in" | "essay" | "choice_group";
  stem: string;
  points: number;
  subject_id: string;
  difficulty: "" | "easy" | "medium" | "hard";
  choice_a: string;
  choice_b: string;
  choice_c: string;
  choice_d: string;
  correct_key: "A" | "B" | "C" | "D";
  /** Uyğunluq: bənd sayı (kartda 1 2 3 4) */
  choice_parts: number;
  /** Uyğunluq: hər bənddə variant (2=A/B, 3=A–C, 4=A–D) */
  choice_choices: number;
  /** Uyğunluq açarı, məs. ABAA */
  choice_answer: string;
  /** Esse: cavab kartındakı sətir sayı (1–40) */
  essay_max_lines: number;
  /** Esse: söz limiti (0 = limitsiz) */
  essay_max_words: number;
  essay_rubric: string;
  essay_model_answer: string;
};

const steps = examWizardSteps;
const inputClass = examInput;
const labelClass = examLabel;

function correctAnswerFromQuestion(q: {
  qtype: string;
  options?: unknown;
} | undefined): string {
  if (!q) return "A";
  if (q.qtype === "essay") return "";
  const opts =
    q.options && typeof q.options === "object" && !Array.isArray(q.options)
      ? (q.options as Record<string, unknown>)
      : {};
  const ck = String(opts.correct_key ?? opts.correct ?? opts.correct_answer ?? "")
    .trim()
    .toUpperCase();
  if (ck) return ck;
  if (q.qtype === "tf") return "T";
  if (q.qtype === "grid_in") return "0";
  return "A";
}

function answerRowFilled(row: { correct_answer?: string; accepted_answers?: string[] | null }): boolean {
  if (String(row.correct_answer || "").trim()) return true;
  return (row.accepted_answers || []).some((item) => String(item).trim().length > 0);
}

function essayModelText(row: { correct_answer?: string; accepted_answers?: string[] | null }): string {
  const long = (row.accepted_answers || []).map((item) => String(item).trim()).find(Boolean) || "";
  const short = String(row.correct_answer || "").trim();
  const text = long.length >= short.length ? long : short;
  if (/^[A-H]$/i.test(text)) return "";
  return text;
}

function choiceMarks(raw: string, parts: number, choices: number): string {
  const blank = "_".repeat(parts);
  const text = String(raw || "").trim().toUpperCase();
  if (!text) return blank;
  const allowed = "ABCDE".slice(0, choices);
  if (text.length === parts && [...text].every((ch) => allowed.includes(ch) || ch === "_")) {
    return text;
  }
  return blank;
}

function digitAnswer(raw: string): string {
  const text = String(raw || "").trim();
  if (/^[A-H]$/i.test(text)) return "";
  return text;
}

function modelAnswerFromQuestion(q: { options?: unknown } | undefined): string {
  const opts = q?.options;
  if (!opts || typeof opts !== "object" || Array.isArray(opts)) return "";
  return String((opts as { model_answer?: unknown }).model_answer || "").trim();
}

function answerKeyStepBlockedReason(
  plannedQuestionCount: number,
  registered: number,
  readiness: ExamReadiness | undefined,
  answerKeyOnly: boolean,
): string | null {
  if (plannedQuestionCount === 0) {
    return "Planlı sual sayı 0-dır — əvvəlcə imtahan parametrlərində sual sayını təyin edin.";
  }
  if (answerKeyOnly) return null;
  if (registered > 0 && registered < plannedQuestionCount) {
    return `Qeydiyyatdan keçmiş sual sayı (${registered}) planlı saydan (${plannedQuestionCount}) azdır. Bütün sualları əlavə edin və ya planlı sayı düzəldin.`;
  }
  const qOk = readiness?.steps.find((s) => s.id === "questions")?.complete;
  if (!qOk && registered < plannedQuestionCount) {
    return `Cavab açarı üçün ən azı ${plannedQuestionCount} sual sətri lazımdır (hazırda ${registered}).`;
  }
  return null;
}

function ExamsWizardPage() {
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();
  const user = useAuthStore((s) => s.user);
  const [umumiExam, setUmumiExam] = useState(false);
  const canCreateUmumi = user?.role === "admin";
  const [step, setStep] = useState(0);
  const [wizardDone, setWizardDone] = useState(false);
  const [examId, setExamId] = useState<number | null>(null);
  const [answerRows, setAnswerRows] = useState<AnswerKeyRow[]>([]);
  const [answerKeyVariant, setAnswerKeyVariant] = useState("A");
  const [answerKeyScope, setAnswerKeyScope] = useState<BlokAnswerScope>("I-RK");
  const [importMsg, setImportMsg] = useState<string | null>(null);
  const [pdfMsg, setPdfMsg] = useState<string | null>(null);
  const [participantLabel, setParticipantLabel] = useState("");
  const [participantCode, setParticipantCode] = useState("");
  const [institution, setInstitution] = useState("Təhsil müəssisəsi");
  const [examCode, setExamCode] = useState("");
  const [coverLine1, setCoverLine1] = useState("");
  const [coverLine2, setCoverLine2] = useState("");
  const [bookletDurationMinutes, setBookletDurationMinutes] = useState<number | "">("");
  const [bookletVariant, setBookletVariant] = useState("A");
  const [bookletOrganiser, setBookletOrganiser] = useState(defaultBookletConfig().organiser ?? "");
  const [bookletSector, setBookletSector] = useState("");
  const [bookletSeries, setBookletSeries] = useState("");
  /** AKO default: tək A — DİM-də 4 gələ bilər, UI-dan 1–6 dəyişilir */
  const [bookletVariants, setBookletVariants] = useState<string[]>(["A"]);
  const [bookletVariantsSaving, setBookletVariantsSaving] = useState(false);
  const [qebulByGrade, setQebulByGrade] = useState<Record<string, GradeQebulSelection>>({});
  const [bookletColumns, setBookletColumns] = useState<1 | 2>(1);
  const [bookletPreviewHtml, setBookletPreviewHtml] = useState<string | null>(null);
  const [bookletPreviewBusy, setBookletPreviewBusy] = useState(false);
  const [editingQuestion, setEditingQuestion] = useState<Question | null>(null);
  /** İki səhifəli PDF-də şəxsiyyət + MCQ tək şəkil/şablonda OMR üçün (backend `omr_two_page_stitched`). */
  const [omrTwoPageStitched, setOmrTwoPageStitched] = useState(true);
  const [gradingSubjectRows, setGradingSubjectRows] = useState<GradingSubjectRow[]>([]);
  const [gradingBlockRows, setGradingBlockRows] = useState<
    { subject_code: string; from_q: number; to_q: number }[]
  >([]);
  const [subjectOrder, setSubjectOrder] = useState<string[]>([]);
  const [createSubjects, setCreateSubjects] = useState<CreateSubjectDraft[]>([]);
  const [kindRunRows, setKindRunRows] = useState<KindRun[]>([]);
  const [bookletPack, setBookletPack] = useState<ExamCreateContentPack | null>(null);
  const [bookletFileNote, setBookletFileNote] = useState<string | null>(null);
  const [gradingPolicyJson, setGradingPolicyJson] = useState("{}");
  const [showGradingAdvanced, setShowGradingAdvanced] = useState(false);
  const [answerCardIdentity, setAnswerCardIdentity] = useState<AnswerCardIdentitySelection>(() =>
    defaultAnswerCardIdentity(),
  );
  /** Magenta üst zolaq mətni — boşdursa kartda «CAVAB KARTI» qalır */
  const [answerCardTitle, setAnswerCardTitle] = useState("");
  const [answerCardSubtitle, setAnswerCardSubtitle] = useState("");
  const [gradingLoadedForExamId, setGradingLoadedForExamId] = useState<number | null>(null);
  const [csvDragActive, setCsvDragActive] = useState(false);
  const [docxDragActive, setDocxDragActive] = useState(false);
  const [step1SubSection, setStep1SubSection] = useState<ExamStep1SubSection>("suallar");
  const [questionAddMode, setQuestionAddMode] = useState<QuestionAddMode>("ai");
  /** AI yolu: AI Beyni | İmtahan yarat */
  const [gradingSaveError, setGradingSaveError] = useState<string | null>(null);
  const [gradingSavedOk, setGradingSavedOk] = useState(false);
  const [bulkBankMsg, setBulkBankMsg] = useState<string | null>(null);
  const [deleteExamConfirm, setDeleteExamConfirm] = useState(false);

  const { register, handleSubmit, reset, watch, setValue } = useForm<ExamBasicsForm>({
    defaultValues: {
      course_id: "",
      question_count: 20,
      options_per_question: 4,
      columns_count: 2,
      title: "",
      description: "",
      scheduled_at: "",
      ends_at: "",
      seat_quota: "",
      venue: "",
      city: "",
      resale_enabled: true,
      add_ticket: false,
      ticket_title: "",
      ticket_description: "",
      ticket_price: 0,
      ticket_quota: "",
      answer_sheet_preset_id: "",
      negative_marking: false,
      negative_ratio: 0.25,
      list_price_amount: 0,
      delivery_mode: "in_person",
      duration_minutes: 90,
      max_leave_count: 3,
      timing_mode: "sync",
      schedule_kind: "fixed",
      max_attempts: 1,
      shuffle_questions: false,
      shuffle_options: false,
      navigation_mode: "free",
      results_policy: "immediate",
      question_pool_size: "",
      use_dim_preset: false,
      exam_category: "custom",
      scoring_profile_id: "",
      score_rule_slug: "",
      grade_level: "",
      manual_scoring: false,
      content_mode: "answer_key_only",
    }
  });
  const qForm = useForm<QuestionForm>({
    defaultValues: {
      order_index: 1,
      qtype: "mcq",
      stem: "",
      points: 1,
      subject_id: "",
      difficulty: "",
      choice_a: "",
      choice_b: "",
      choice_c: "",
      choice_d: "",
      correct_key: "A",
      choice_parts: 4,
      choice_choices: 2,
      choice_answer: "",
      essay_max_lines: 9,
      essay_max_words: 0,
      essay_rubric: "",
      essay_model_answer: "",
    }
  });
  const qtypeWatch = qForm.watch("qtype");
  const choicePartsWatch = qForm.watch("choice_parts");
  const choiceChoicesWatch = qForm.watch("choice_choices");
  const choiceAnswerWatch = qForm.watch("choice_answer");

  const examParam = searchParams.get("exam");
  const wizardStepParam = searchParams.get("wizardStep");
  const courseParamRaw = searchParams.get("course");
  const lockedCourseId = (() => {
    if (courseParamRaw == null || courseParamRaw === "") return null;
    const n = Number(String(courseParamRaw).trim());
    return Number.isFinite(n) && n > 0 ? n : null;
  })();
  const createIntentRaw = (searchParams.get("intent") || "").trim().toLowerCase();
  const createIntent =
    createIntentRaw === "booklet" ||
    createIntentRaw === "questions" ||
    createIntentRaw === "online" ||
    createIntentRaw === "session"
      ? createIntentRaw
      : null;
  const kindParam = searchParams.get("kind");
  const templateParam = searchParams.get("tpl");
  /** Online / AI / tək — alət və ya köhnə link; əks halda Cavablar sessiyası */
  const useSingleExamForm =
    createIntent === "questions" ||
    kindParam === "single" ||
    Boolean(templateParam) ||
    lockedCourseId != null;
  const useSessionForm =
    kindParam === "session" ||
    createIntent === "session" ||
    (examId == null && !useSingleExamForm);
  const showCreateChooser = false;
  const cavablarMode = !useSingleExamForm;

  const chooserProfilesQuery = useQuery({
    queryKey: ["exam-scoring-profiles", "active", "tpl-resolve"],
    queryFn: () => listExamScoringProfiles({ active_only: true }),
    enabled: Boolean(templateParam) && useSingleExamForm && examId == null,
  });

  /** AI ilə sual / AI Beyni yalnız administrator üçündür. */
  useEffect(() => {
    if (user?.role === "admin") return;
    if (createIntent !== "questions") return;
    const next = new URLSearchParams(searchParams);
    next.set("kind", "single");
    next.set("intent", "booklet");
    setSearchParams(next, { replace: true });
  }, [user?.role, createIntent, searchParams, setSearchParams]);

  useEffect(() => {
    if (!useSingleExamForm || examId != null) return;
    const courseStaff = user?.role !== "admin";
    if (courseStaff && (createIntent === "online" || createIntent === "questions")) {
      setValue("content_mode", "answer_key_only");
      setValue("delivery_mode", "in_person");
    } else if (createIntent === "booklet") {
      setValue("content_mode", "answer_key_only");
      setValue("delivery_mode", "in_person");
    } else if (createIntent === "questions") {
      setValue("content_mode", "questions");
      setValue("delivery_mode", "in_person");
    } else if (createIntent === "online") {
      setValue("content_mode", "questions");
      setValue("delivery_mode", "online");
    } else if (lockedCourseId != null && createIntent == null) {
      // Kurs paneli: default hazır kitabça
      setValue("content_mode", "answer_key_only");
      setValue("delivery_mode", "in_person");
    }
  }, [useSingleExamForm, createIntent, lockedCourseId, examId, setValue, user?.role]);

  /** Şablon tətbiqi: boyanmadan əvvəl (layout) — Sərbəst/custom flaşını kəsir */
  const appliedTemplateKeyRef = useRef<string | null>(null);
  useLayoutEffect(() => {
    if (!useSingleExamForm || examId != null || !templateParam) {
      appliedTemplateKeyRef.current = null;
      return;
    }
    const profiles = chooserProfilesQuery.data ?? [];
    const profilesReady = !chooserProfilesQuery.isLoading && !chooserProfilesQuery.isFetching;
    // Dinamik qəbul şablonları yalnız profil gələndən sonra tapılır
    const tpl = findAzTemplate(templateParam, profiles);
    if (!tpl) return;

    // Explicit id (profile_N şablonları) dərhal; slug həlli üçün profil siyahısı lazımdır
    const hasExplicitProfileId =
      tpl.scoring_profile_id !== "" && tpl.scoring_profile_id != null;
    const needsSlugResolve =
      !tpl.manual_scoring &&
      !hasExplicitProfileId &&
      Boolean(tpl.scoring_profile_slug || tpl.score_rule_slug);
    const resolvedId = resolveTemplateScoringProfileId(tpl, profiles);
    const profileKey = needsSlugResolve
      ? profilesReady
        ? `p:${resolvedId || "none"}`
        : "p:pending"
      : `p:${hasExplicitProfileId ? tpl.scoring_profile_id : resolvedId || "na"}`;
    const applyKey = `${templateParam}|${profileKey}`;
    if (appliedTemplateKeyRef.current === applyKey) return;

    const patch = templateToFormPatch(tpl, watch("title"), profiles);
    setValue("title", patch.title);
    setValue("question_count", patch.question_count);
    setValue("options_per_question", patch.options_per_question);
    setValue("use_dim_preset", patch.use_dim_preset);
    setValue("exam_category", patch.exam_category);
    setValue("score_rule_slug", patch.score_rule_slug);
    setValue("grade_level", patch.grade_level);
    setValue("manual_scoring", patch.manual_scoring);
    setValue("content_mode", patch.content_mode);
    setValue("delivery_mode", patch.delivery_mode);
    setValue("negative_marking", patch.negative_marking);
    setValue("negative_ratio", patch.negative_ratio);
    if (!needsSlugResolve || profilesReady) {
      setValue("scoring_profile_id", patch.manual_scoring ? "" : patch.scoring_profile_id);
      appliedTemplateKeyRef.current = applyKey;
    } else {
      // Kateqoriya artıq düzgün — slug→id gözlənilir
      appliedTemplateKeyRef.current = `${templateParam}|p:pending`;
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps -- yalnız tpl / profil siyahısı
  }, [
    useSingleExamForm,
    examId,
    templateParam,
    chooserProfilesQuery.data,
    chooserProfilesQuery.isLoading,
    chooserProfilesQuery.isFetching,
    setValue,
  ]);

  function chooseCreateIntent(intent: "booklet" | "questions" | "online" | "session") {
    if (user?.role !== "admin" && (intent === "online" || intent === "questions")) {
      intent = "booklet";
    }
    if (intent === "session") {
      setSearchParams({ kind: "session" }, { replace: true });
      return;
    }
    const next = new URLSearchParams();
    next.set("kind", "single");
    next.set("intent", intent);
    setSearchParams(next, { replace: true });
  }

  function chooseAzTemplate(template: AzExamTemplate) {
    const next = new URLSearchParams();
    next.set("kind", "single");
    next.set("intent", template.intent);
    next.set("tpl", template.id);
    setSearchParams(next, { replace: true });
  }

  useEffect(() => {
    if (examParam == null || examParam === "") return;
    const id = Number(String(examParam).trim());
    if (!Number.isFinite(id) || id < 1) return;
    setExamId(id);
    const wsRaw = wizardStepParam != null ? String(wizardStepParam).trim() : "";
    if (wsRaw !== "") {
      const ws = Number(wsRaw);
      if (Number.isFinite(ws) && ws >= 0 && ws <= 3) {
        setStep(ws);
        return;
      }
    }
    setStep(1);
  }, [examParam, wizardStepParam]);

  const coursesQuery = useQuery({ queryKey: ["courses"], queryFn: listCourses });

  useEffect(() => {
    if (lockedCourseId == null) return;
    setUmumiExam(false);
    setValue("course_id", lockedCourseId);
  }, [lockedCourseId, setValue]);

  useEffect(() => {
    if (!canCreateUmumi) return;
    if (lockedCourseId != null) return;
    const cs = coursesQuery.data;
    if (cs == null) return;
    if (cs.length === 0) setUmumiExam(true);
  }, [canCreateUmumi, coursesQuery.data, lockedCourseId]);

  useEffect(() => {
    if (lockedCourseId != null) return;
    const cs = coursesQuery.data;
    if (!cs?.length || umumiExam) return;
    const cur = watch("course_id");
    if (cur === "" || cur == null) {
      setValue("course_id", cs[0].id);
    }
  }, [coursesQuery.data, umumiExam, setValue, watch, lockedCourseId]);

  const createPresetsQuery = useQuery({
    queryKey: ["sheet-presets-create", umumiExam, watch("course_id")],
    queryFn: () => {
      if (umumiExam) return listAnswerSheetPresets({ scope: "global_only" });
      const cid = watch("course_id");
      return listAnswerSheetPresets(cid === "" ? undefined : { course_id: Number(cid) });
    },
    enabled: step === 0 && examId == null,
  });

  useEffect(() => {
    if (!umumiExam) return;
    setAnswerCardIdentity((prev) => ({ ...prev, student_code: false }));
    setValue("answer_sheet_preset_id", "");
  }, [umumiExam, setValue]);

  const examQuery = useQuery({
    queryKey: ["exam", examId],
    queryFn: () => getExam(examId!),
    enabled: examId != null
  });
  const sessionIdParam = searchParams.get("session");
  const sessionIdForBanner =
    examQuery.data?.session_id ??
    (sessionIdParam != null && Number(sessionIdParam) > 0 ? Number(sessionIdParam) : null);
  const sessionQuery = useQuery({
    queryKey: ["exam-session", sessionIdForBanner],
    queryFn: () => getExamSession(sessionIdForBanner!),
    enabled: sessionIdForBanner != null,
  });
  const isOnlineExam =
    user?.role === "admin" &&
    ((examQuery.data?.delivery_mode || watch("delivery_mode") || "in_person") === "online" ||
      (examQuery.data?.delivery_mode || watch("delivery_mode")) === "hybrid");
  /** Onlayn sessiya imtahanı Cavablar kimi formatla açılır, amma suallar olmadan başlaya bilmir. */
  const cavablarStepsOnly = cavablarMode && !isOnlineExam;

  const formulaPresetsQuery = useQuery({
    queryKey: ["scoring-formula-presets", "exam-grading"],
    queryFn: () => listScoringFormulaPresets({ active_only: true }),
  });

  useEffect(() => {
    if (examId == null) {
      setGradingLoadedForExamId(null);
      return;
    }
    const ex = examQuery.data;
    if (!ex || ex.id !== examId) return;
    if (gradingLoadedForExamId === examId) return;
    const gc = (ex.grading_config ?? {}) as Record<string, unknown>;
    const subs = Array.isArray(gc.subjects) ? gc.subjects : [];
    setGradingSubjectRows(
      subs
        .filter((x): x is Record<string, unknown> => x != null && typeof x === "object")
        .map((s) => {
          const fp =
            s.formula_params != null && typeof s.formula_params === "object"
              ? (s.formula_params as Record<string, unknown>)
              : {};
          const formulaRaw = String(s.formula ?? "raw_sum");
          return {
            code: String(s.code ?? "").trim(),
            title: String(s.title ?? s.code ?? "").trim(),
            weight: Number(s.weight) > 0 ? Number(s.weight) : 1,
            priority: Number.isFinite(Number(s.priority)) ? Number(s.priority) : 0,
            formula: formulaRaw === "weighted_linear" ? "weighted_linear" : "raw_sum",
            closed_coeff: Number(fp.closed_coeff) || 1,
            open_coded_coeff: Number(fp.open_coded_coeff) || 1,
            open_written_coeff: Number(fp.open_written_coeff) || 1,
            relative_max: Number(fp.relative_max) || 100,
            round_step: Number(fp.round_step) || 0.1,
            guess_correction: Boolean(fp.guess_correction),
            is_extra: Boolean(s.is_extra),
          } satisfies GradingSubjectRow;
        })
        .filter((r) => r.code.length > 0),
    );
    const blocks = Array.isArray(gc.question_blocks) ? gc.question_blocks : [];
    setGradingBlockRows(
      blocks
        .filter((x): x is Record<string, unknown> => x != null && typeof x === "object")
        .map((b) => ({
          subject_code: String(b.subject_code ?? "").trim(),
          from_q: Number(b.from_q) || 1,
          to_q: Number(b.to_q) || 1,
        }))
        .filter((r) => r.subject_code.length > 0),
    );
    const storedRuns = Array.isArray(gc.kind_runs) ? gc.kind_runs : null;
    const sectionRuns = Array.isArray(gc.booklet_sections) ? gc.booklet_sections : [];
    setKindRunRows(
      storedRuns && storedRuns.length
        ? collapseKindRuns(
            storedRuns as { from_q: number; to_q: number; qtype?: string; parts?: number; choices?: number; lines?: number }[],
          )
        : collapseKindRuns(
            sectionRuns as { from_q: number; to_q: number; qtype?: string; parts?: number; choices?: number; lines?: number }[],
          ),
    );
    setGradingPolicyJson(JSON.stringify(ex.grading_policy ?? {}, null, 2));
    const policy = (ex.grading_policy ?? {}) as Record<string, unknown>;
    const dur = policy.duration_minutes;
    if (typeof dur === "number" && dur > 0) {
      setBookletDurationMinutes(dur);
    } else {
      setBookletDurationMinutes("");
    }
    setExamCode(`IMT-${ex.id}`);
    const bc = resolveBookletConfig(gc as Record<string, unknown>);
    setBookletOrganiser(bc.organiser ?? defaultBookletConfig().organiser ?? "");
    setBookletSector(bc.sector ?? "");
    setBookletSeries(bc.exam_series ?? "");
    const rawBc = gc.booklet_config;
    const explicitVariants =
      rawBc &&
      typeof rawBc === "object" &&
      !Array.isArray(rawBc) &&
      Array.isArray((rawBc as { variants?: unknown }).variants) &&
      ((rawBc as { variants: unknown[] }).variants?.length ?? 0) > 0
        ? (rawBc as { variants: unknown[] }).variants
            .map((v) => String(v).trim().toUpperCase())
            .filter(Boolean)
        : null;
    if (explicitVariants) {
      setBookletVariants(explicitVariants);
      setBookletVariant(explicitVariants[0] ?? "A");
    } else if ((ex.content_mode || "questions") === "answer_key_only") {
      setBookletVariants(["A"]);
      setBookletVariant("A");
    } else {
      setBookletVariants([...(bc.variants ?? DEFAULT_BOOKLET_VARIANTS)]);
      setBookletVariant(bc.variants?.[0] ?? "A");
    }
    const rawQebul = gc.qebul_by_grade;
    if (rawQebul && typeof rawQebul === "object" && !Array.isArray(rawQebul)) {
      const parsed: Record<string, GradeQebulSelection> = {};
      for (const [k, v] of Object.entries(rawQebul as Record<string, unknown>)) {
        if (!v || typeof v !== "object") continue;
        const o = v as { group?: unknown; altqrup?: unknown };
        parsed[k] = {
          group: (String(o.group ?? "") as GradeQebulSelection["group"]) || "",
          altqrup: String(o.altqrup ?? ""),
        };
      }
      setQebulByGrade(parsed);
    } else {
      setQebulByGrade({});
    }
    if (ex.grade_level != null) {
      const lang = ex.language_section === "rus" ? "Rus" : "Azərbaycan";
      setCoverLine1(`${ex.grade_level}-ci sinif (${lang})`);
      setCoverLine2(ex.title);
    }
    const ac = gc.answer_card_identity;
    if (ac && typeof ac === "object" && !Array.isArray(ac)) {
      setAnswerCardIdentity({ ...defaultAnswerCardIdentity(), ...(ac as Partial<AnswerCardIdentitySelection>) });
    } else {
      setAnswerCardIdentity(defaultAnswerCardIdentity());
    }
    setAnswerCardTitle(String(gc.answer_card_title ?? "").trim());
    setAnswerCardSubtitle(String(gc.answer_card_subtitle ?? "").trim());
    setGradingLoadedForExamId(examId);
  }, [examId, examQuery.data, gradingLoadedForExamId]);
  const integrationsQuery = useQuery({
    queryKey: ["exam-integrations", examId],
    queryFn: () => getExamIntegrations(examId!),
    enabled: examId != null
  });
  const readinessQuery = useQuery({
    queryKey: ["exam-readiness", examId],
    queryFn: () => getExamReadiness(examId!),
    enabled: examId != null,
  });

  const examCourseId = examQuery.data?.course_id ?? null;
  const examWalletQuery = useQuery({
    queryKey: ["course-wallet", examCourseId],
    queryFn: () => fetchCourseWallet(examCourseId!),
    enabled: examCourseId != null && examId != null,
  });

  const sheetPresetsQuery = useQuery({
    queryKey: ["sheet-presets-exam", examQuery.data?.course_id],
    queryFn: () =>
      examQuery.data?.course_id == null
        ? listAnswerSheetPresets({ scope: "global_only" })
        : listAnswerSheetPresets({ course_id: examQuery.data!.course_id }),
    /** PDF addımına hazırlıq: cavab açarı mərhələsindən etibarən şablonları yüklə */
    enabled: examId != null && step >= 2 && examQuery.data != null
  });

  const linkSheetPresetMut = useMutation({
    mutationFn: (pid: number | null) => updateExam(examId!, { answer_sheet_preset_id: pid }),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["exam", examId] });
    }
  });

  const sheetStocksQuery = useQuery({
    queryKey: ["sheet-stocks-exam", examId, examQuery.data?.course_id],
    queryFn: () =>
      listAnswerSheetStocks({
        compatible_exam_id: examId!,
        course_id: examQuery.data?.course_id ?? undefined,
      }),
    /** Cavab açarı mərhələsindən etibarən — kart addımına keçəndə siyahı hazır olsun */
    enabled: examId != null && step >= 2 && examQuery.data != null,
  });

  const linkStockMut = useMutation({
    mutationFn: (stockId: number | null) => updateExam(examId!, { stock_sheet_id: stockId }),
    onSuccess: async (_data, stockId) => {
      await queryClient.invalidateQueries({ queryKey: ["exam", examId] });
      await queryClient.invalidateQueries({ queryKey: ["exam-readiness", examId] });
      setPdfMsg(stockId ? "Stok kart bağlandı" : "Stok kart bağlantısı silindi");
    },
  });

  const usesStockSheet = examQuery.data?.stock_sheet_id != null;

  const questionsQuery = useQuery({
    queryKey: ["questions", examId],
    queryFn: () => listQuestions(examId!),
    enabled: examId != null
  });

  const [bankStemSearch, setBankStemSearch] = useState("");
  const [bankFilterSubjectId, setBankFilterSubjectId] = useState("");

  const bankPickQuery = useQuery({
    queryKey: ["question-bank-pick", examId, bankStemSearch, bankFilterSubjectId],
    queryFn: () =>
      listQuestionBank({
        search: bankStemSearch.trim() || undefined,
        limit: 100,
        offset: 0,
        subject_id: bankFilterSubjectId === "" ? undefined : Number(bankFilterSubjectId),
      }).then((page) => page.items),
    enabled: examId != null && step === 1 && (user?.role === "admin" || user?.role === "manager"),
  });

  const bankSubjectsQuery = useQuery({
    queryKey: ["bank-subjects"],
    queryFn: () => listBankSubjects(true),
    enabled: examId != null && (step === 1 || step === 2),
  });

  const examSubjectOptions = useMemo((): SubjectOption[] => {
    const byCode = new Map<string, SubjectOption>();
    for (const row of gradingSubjectRows) {
      const code = row.code.trim();
      if (!code) continue;
      byCode.set(code, { code, title: row.title.trim() || code });
    }
    for (const s of bankSubjectsQuery.data ?? []) {
      const code = (s.short_code || slugSubjectCode(s.name)).trim();
      if (!code || byCode.has(code)) continue;
      byCode.set(code, { code, title: s.name });
    }
    return [...byCode.values()];
  }, [gradingSubjectRows, bankSubjectsQuery.data]);

  function emptyGradingSubject(priority: number): GradingSubjectRow {
    return {
      code: "",
      title: "",
      weight: 1,
      priority,
      formula: "raw_sum",
      closed_coeff: 1,
      open_coded_coeff: 1,
      open_written_coeff: 1,
      relative_max: 100,
      round_step: 0.1,
      guess_correction: false,
    };
  }

  function addGradingSubjectFromOption(opt: SubjectOption) {
    setGradingSubjectRows((rs) => {
      if (rs.some((r) => r.code.trim() === opt.code)) return rs;
      return [
        ...rs,
        {
          ...emptyGradingSubject(rs.length + 1),
          code: opt.code,
          title: opt.title || opt.code,
        },
      ];
    });
  }

  const createExamMut = useMutation({
    mutationFn: async (payload: ExamBasicsForm) => {
      const quotaRaw = payload.ticket_quota.trim();
      const quotaNum = quotaRaw === "" ? null : Number(quotaRaw);
      const bundled =
        !umumiExam &&
        payload.add_ticket &&
        payload.ticket_title.trim().length > 0
          ? {
              title: payload.ticket_title.trim(),
              description: payload.ticket_description.trim() || undefined,
              price_amount: Number(payload.ticket_price) || 0,
              currency: "AZN",
              quota: quotaNum != null && Number.isFinite(quotaNum) && quotaNum >= 1 ? quotaNum : null,
              is_active: true
            }
          : undefined;
      const sq = payload.seat_quota.trim();
      const seatQuotaNum = sq === "" ? NaN : Number(sq);
      const mode =
        user?.role === "admin" ? payload.delivery_mode || "in_person" : "in_person";
      const isOnline = mode === "online" || mode === "hybrid";
      const anytime = isOnline && payload.schedule_kind === "anytime";
      let startsIso: string | null = null;
      let endsIso: string | null = null;
      if (anytime) {
        if (payload.ends_at.trim()) {
          endsIso = bakuDatetimeLocalToIso(payload.ends_at.trim());
          const ends = new Date(endsIso);
          if (ends.getTime() <= Date.now()) {
            throw new Error("Son iştirak tarixi keçmişdə ola bilməz (Azərbaycan vaxtı).");
          }
        }
      } else if (isOnline) {
        if (!payload.scheduled_at.trim() || !payload.ends_at.trim()) {
          throw new Error("Planlı onlayn imtahan üçün başlama və bitmə tarixi mütləqdir.");
        }
        startsIso = bakuDatetimeLocalToIso(payload.scheduled_at.trim());
        endsIso = bakuDatetimeLocalToIso(payload.ends_at.trim());
        const starts = new Date(startsIso);
        const ends = new Date(endsIso);
        if (Number.isNaN(starts.getTime()) || Number.isNaN(ends.getTime()) || ends <= starts) {
          throw new Error("Bitmə vaxtı başlama vaxtından sonra olmalıdır.");
        }
        if (starts.getTime() < Date.now() - 2 * 60 * 1000) {
          throw new Error("Başlama vaxtı keçmişdə ola bilməz (Azərbaycan vaxtı).");
        }
        if (ends.getTime() <= Date.now()) {
          throw new Error("Bitmə vaxtı keçmişdə ola bilməz (Azərbaycan vaxtı).");
        }
      } else {
        const hasStart = Boolean(payload.scheduled_at.trim());
        const hasEnd = Boolean(payload.ends_at.trim());
        if (hasStart !== hasEnd) {
          throw new Error("Əyani imtahan üçün başlama və bitmə birlikdə yazın və ya hər ikisini boş buraxın.");
        }
        if (hasStart && hasEnd) {
          startsIso = bakuDatetimeLocalToIso(payload.scheduled_at.trim());
          endsIso = bakuDatetimeLocalToIso(payload.ends_at.trim());
          const starts = new Date(startsIso);
          const ends = new Date(endsIso);
          if (Number.isNaN(starts.getTime()) || Number.isNaN(ends.getTime()) || ends <= starts) {
            throw new Error("Bitmə vaxtı başlama vaxtından sonra olmalıdır.");
          }
        }
      }
      if (!umumiExam) {
        if (payload.course_id === "" || payload.course_id == null) {
          throw new Error("Kurs seçin və ya «Ümumi (kurs yoxdur)» tipinə keçin.");
        }
        const selectedCourse = (coursesQuery.data ?? []).find((c) => c.id === Number(payload.course_id));
        if (
          selectedCourse &&
          selectedCourse.can_create_own_exams === false &&
          user?.role !== "admin"
        ) {
          throw new Error(
            "Bu kursun öz imtahan yaratmaq icazəsi yoxdur — administratorla əlaqə saxlayın."
          );
        }
      } else if (!canCreateUmumi) {
        throw new Error("Kurssuz imtahan yalnız administrator və ya menecer yarada bilər.");
      }
      if (isOnline) {
        const dur = Number(payload.duration_minutes);
        if (!Number.isFinite(dur) || dur < 1) {
          throw new Error("Onlayn imtahan üçün müddət (dəqiqə) mütləqdir.");
        }
      }
      const pack = user?.role === "admin" ? bookletPack : null;
      const pdfPack = pack?.source === "pdf" ? pack : null;
      const aiPack = pack?.source === "ai" ? pack : null;
      const draft = pack?.draft ?? null;
      const exam = await createExam({
        course_id: umumiExam ? null : Number(payload.course_id),
        title: payload.title,
        description: payload.description || undefined,
        question_count: draft ? draft.question_count : Number(payload.question_count),
        options_per_question: draft
          ? draft.options_per_question
          : Number(payload.options_per_question),
        columns_count: Number(payload.columns_count) || 2,
        negative_marking: payload.negative_marking,
        negative_ratio: payload.negative_marking ? Number(payload.negative_ratio) || 0 : 0,
        is_active: true,
        scheduled_at: startsIso,
        ends_at: endsIso,
        seat_quota:
          sq !== "" && Number.isFinite(seatQuotaNum) && seatQuotaNum >= 1 ? Math.floor(seatQuotaNum) : undefined,
        resale_enabled: umumiExam ? payload.resale_enabled : false,
        delivery_mode: mode,
        duration_minutes: isOnline ? Number(payload.duration_minutes) : undefined,
        max_leave_count: isOnline
          ? payload.max_leave_count === "" || payload.max_leave_count == null
            ? 3
            : Number(payload.max_leave_count)
          : undefined,
        timing_mode: isOnline ? (anytime ? "flexible" : payload.timing_mode || "sync") : undefined,
        max_attempts: isOnline ? Number(payload.max_attempts) || 1 : undefined,
        shuffle_questions: isOnline ? Boolean(payload.shuffle_questions) : undefined,
        shuffle_options: isOnline ? Boolean(payload.shuffle_options) : undefined,
        navigation_mode: isOnline ? payload.navigation_mode || "free" : undefined,
        results_policy: isOnline ? payload.results_policy || "immediate" : undefined,
        question_pool_size: isOnline
          ? payload.question_pool_size === "" || payload.question_pool_size == null
            ? undefined
            : Number(payload.question_pool_size)
          : undefined,
        city: payload.city.trim() || undefined,
        venue: isOnline ? undefined : payload.venue.trim() || undefined,
        answer_sheet_preset_id:
          isOnline || payload.answer_sheet_preset_id === ""
            ? undefined
            : Number(payload.answer_sheet_preset_id),
        list_price_amount:
          user?.role === "admin" || user?.role === "manager"
            ? Number(payload.list_price_amount) || 0
            : undefined,
        list_price_currency:
          user?.role === "admin" || user?.role === "manager" ? "AZN" : undefined,
        bundled_ticket: bundled,
        use_dim_preset: Boolean(payload.use_dim_preset) && !isOnline,
        exam_category: payload.exam_category || "custom",
        grade_level:
          payload.grade_level === "" || payload.grade_level == null
            ? undefined
            : Number(payload.grade_level),
        score_rule_slug: payload.manual_scoring ? undefined : payload.score_rule_slug || undefined,
        content_mode: isOnline || aiPack
          ? "questions"
          : pdfPack
            ? "answer_key_only"
            : payload.content_mode === "answer_key_only"
              ? "answer_key_only"
              : "questions",
        // score_rule_slug varsa backend qaydanı tətbiq edir; əlavə profil id göndərmə
        scoring_profile_id:
          payload.manual_scoring || payload.score_rule_slug
            ? undefined
            : payload.scoring_profile_id === "" || payload.scoring_profile_id == null
              ? undefined
              : Number(payload.scoring_profile_id),
        subject_order: subjectOrder.length >= 1 ? subjectOrder : undefined,
        subjects: draft
          ? draft.subjects.map((s) => ({
              code: s.code,
              title: s.title,
              from_q: s.from_q,
              to_q: s.to_q,
            }))
          : createSubjects.length >= 1
            ? (() => {
                let cursor = 1;
                return createSubjects
                  .filter((s) => s.code.trim())
                  .map((s) => {
                    const length = Math.max(1, Math.floor(Number(s.count) || 1));
                    const from_q = cursor;
                    const to_q = cursor + length - 1;
                    cursor = to_q + 1;
                    return {
                      code: s.code.trim(),
                      title: (s.title || s.code).trim(),
                      from_q,
                      to_q,
                      is_extra: Boolean(s.is_extra),
                    };
                  });
              })()
            : undefined,
        kind_runs: draft?.kind_runs.length
          ? draft.kind_runs
          : kindRunRows.length
            ? kindRunRows
            : undefined,
        booklet_variants: draft?.variants,
        initial_answer_keys:
          !aiPack && draft?.answers_complete && draft.answers.length ? draft.answers : undefined,
        initial_questions: aiPack?.draft.questions?.length
          ? aiPack.draft.questions.map((q) => ({
              order_index: q.order_index,
              qtype: q.qtype,
              stem: q.stem,
              options: q.options ?? null,
              points: q.points ?? 1,
              explanation_text: q.explanation_text ?? null,
              difficulty: q.difficulty ?? "medium",
            }))
          : undefined,
        generate_booklet_pdf: Boolean(aiPack?.draft.questions?.length),
      });
      if (pdfPack?.file) {
        try {
          await uploadExternalBooklet(exam.id, pdfPack.file);
          setBookletFileNote(null);
        } catch (err) {
          setBookletFileNote(
            `Kitabça faylı yazılmadı: ${getApiErrorMessage(err)}. Kitabça addımından yenidən yükləyin.`,
          );
        }
      } else if (aiPack && !exam.external_booklet_object_key) {
        setBookletFileNote(
          "Suallar yaradıldı. Kitabça PDF sonra «Sənədlər» addımından endirilə bilər.",
        );
      }
      return exam;
    },
    onSuccess: (exam) => {
      setExamId(exam.id);
      const isAko = exam.content_mode === "answer_key_only";
      // AKO: Fənn (step 1 / kart) — fənn, aralıq, tip; suallar addımı yoxdur
      const nextStep = 1;
      setStep1SubSection(isAko ? "kart" : "suallar");
      setSearchParams({ exam: String(exam.id), wizardStep: String(nextStep) }, { replace: true });
      queryClient.invalidateQueries({ queryKey: ["exams"] });
      queryClient.invalidateQueries({ queryKey: ["exam-integrations", exam.id] });
      setStep(nextStep);
    }
  });

  const addQuestionMut = useMutation({
    mutationFn: (payload: QuestionForm) => {
      let options: unknown;
      let apiQtype: "mcq" | "tf" | "grid_in" | "essay" = payload.qtype === "choice_group" ? "grid_in" : payload.qtype;
      if (payload.qtype === "choice_group") {
        const parts = Math.max(1, Math.min(12, Math.floor(Number(payload.choice_parts) || 4)));
        const choices = Math.max(2, Math.min(5, Math.floor(Number(payload.choice_choices) || 2)));
        const allowed = "ABCDE".slice(0, choices);
        let key = String(payload.choice_answer || "")
          .trim()
          .toUpperCase()
          .replace(new RegExp(`[^${allowed}]`, "g"), "")
          .slice(0, parts);
        if (key.length < parts) key = key.padEnd(parts, allowed[0] || "A");
        options = {
          answer_length: parts,
          alphabet: `choice_${choices}`,
          correct_key: key,
        };
      } else if (payload.qtype === "grid_in") {
        options = { answer_length: 3, alphabet: "digits" };
      } else if (payload.qtype === "essay") {
        const maxLines = Math.max(1, Math.min(40, Math.floor(Number(payload.essay_max_lines) || 8)));
        const maxWords = Math.max(0, Math.min(5000, Math.floor(Number(payload.essay_max_words) || 0)));
        options = {
          max_lines: maxLines,
          max_words: maxWords,
          rubric: (payload.essay_rubric || "").trim(),
          model_answer: (payload.essay_model_answer || "").trim(),
        };
      } else {
        const asHtml = (t: string) => {
          const s = (t || "").trim();
          if (!s) return "<p></p>";
          return s.startsWith("<") ? s : `<p>${s}</p>`;
        };
        options = {
          choices: [
            { key: "A", html: asHtml(payload.choice_a) },
            { key: "B", html: asHtml(payload.choice_b) },
            { key: "C", html: asHtml(payload.choice_c) },
            { key: "D", html: asHtml(payload.choice_d) },
          ],
          correct_key: payload.correct_key || "A",
        };
      }
      return createQuestion(examId!, {
        order_index: payload.order_index,
        qtype: apiQtype,
        stem: payload.stem,
        points: payload.points,
        options,
        subject_id: payload.subject_id.trim() === "" ? undefined : Number(payload.subject_id),
        difficulty: payload.difficulty === "" ? undefined : payload.difficulty
      });
    },
    onSuccess: async () => {
      qForm.reset({
        order_index: 1,
        qtype: "mcq",
        stem: "",
        points: 1,
        subject_id: "",
        difficulty: "",
        choice_a: "",
        choice_b: "",
        choice_c: "",
        choice_d: "",
        correct_key: "A",
        choice_parts: 4,
        choice_choices: 2,
        choice_answer: "",
        essay_max_lines: 9,
        essay_max_words: 0,
        essay_rubric: "",
        essay_model_answer: "",
      });
      await queryClient.invalidateQueries({ queryKey: ["questions", examId] });
      await queryClient.invalidateQueries({ queryKey: ["exam", examId] });
    }
  });

  const delQuestionMut = useMutation({
    mutationFn: (qid: number) => deleteQuestion(examId!, qid),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["questions", examId] });
      await queryClient.invalidateQueries({ queryKey: ["exam", examId] });
    }
  });

  const delExamMut = useMutation({
    mutationFn: deleteExam,
    onSuccess: async () => {
      setExamId(null);
      setStep(0);
      setUmumiExam(false);
      reset();
      setSearchParams({}, { replace: true });
      await queryClient.invalidateQueries({ queryKey: ["exams"] });
      await queryClient.invalidateQueries({ queryKey: ["exam-integrations"] });
    }
  });

  /** İmtahan yaradılarkən təyin olunan planlı sual sayı — cavab açarı və kart bununla uyğunlaşır. */
  const plannedQuestionCount = Math.max(0, examQuery.data?.question_count ?? 0);

  function wizardStepAllowed(next: number, readiness: ExamReadiness | undefined): boolean {
    if (next < 0 || next > 3) return false;
    if (examId == null && next > 0) return false;
    if (next === 0) return true;
    // Cavablar: Fənn (1) və Kart (3) yoxdur — birbaşa Açar (2)
    if (cavablarStepsOnly && (next === 1 || next === 3)) return false;
    if (next === 1) return examId != null;
    const answerKeyOnly =
      (examQuery.data?.content_mode || readiness?.content_mode || "questions") === "answer_key_only";
    if (next === 2) {
      if (cavablarMode && examId != null) return true;
      if (answerKeyOnly && plannedQuestionCount > 0) return true;
      const registered = questionsQuery.data?.length ?? 0;
      if (registered === 0) return false;
      const qOk = readiness?.steps.find((s) => s.id === "questions")?.complete;
      if (registered > 0 && registered < plannedQuestionCount) {
        return false;
      }
      return Boolean(qOk || (plannedQuestionCount > 0 && registered >= plannedQuestionCount));
    }
    if (next === 3) {
      if (isOnlineExam) return false;
      if (!readiness) return true;
      return Boolean(readiness.steps.find((s) => s.id === "answer_key")?.complete);
    }
    return false;
  }

  useEffect(() => {
    if (examId == null) {
      setWizardDone(false);
      return;
    }
    setWizardDone(sessionStorage.getItem(`bilik-wizard-done-${examId}`) === "1");
  }, [examId]);

  useEffect(() => {
    if (examId == null) return;
    // exam/readiness gəlmədən clamp etmə — create sonrası step 1 sıfırlanmasın;
    // step≥2 üçün readiness gəlmədən açar qapısını «yox» sayma
    if (!examQuery.data && !readinessQuery.data) return;
    if (step >= 2 && !readinessQuery.data) return;
    if (!wizardStepAllowed(step, readinessQuery.data)) {
      let clamp = 0;
      for (let i = Math.min(step, 3); i >= 0; i--) {
        if (wizardStepAllowed(i, readinessQuery.data)) {
          clamp = i;
          break;
        }
      }
      if (clamp !== step) {
        setStep(clamp);
        setSearchParams(
          (prev) => {
            const n = new URLSearchParams(prev);
            n.set("exam", String(examId));
            n.set("wizardStep", String(clamp));
            return n;
          },
          { replace: true },
        );
      }
    }
  }, [examId, step, examQuery.data, readinessQuery.data, questionsQuery.data, plannedQuestionCount]);

  function goToWizardStep(next: number, readinessOverride?: ExamReadiness | null) {
    const readiness = readinessOverride ?? readinessQuery.data;
    if (!wizardStepAllowed(next, readiness)) return;
    setStep(next);
    if (examId != null) {
      setSearchParams(
        (prev) => {
          const n = new URLSearchParams(prev);
          n.set("exam", String(examId));
          n.set("wizardStep", String(next));
          return n;
        },
        { replace: true },
      );
    }
  }

  /** Suallar order_index-ə görə — cavab açarı `question_number` ilə eyni olmalıdır */
  const orderedQuestions = useMemo(() => {
    const qs = [...(questionsQuery.data ?? [])];
    return qs.sort((a, b) => a.order_index - b.order_index);
  }, [questionsQuery.data]);

  const nextQuestionOrder = useMemo(() => {
    if (!orderedQuestions.length) return 1;
    return Math.max(...orderedQuestions.map((q) => q.order_index)) + 1;
  }, [orderedQuestions]);

  useEffect(() => {
    qForm.setValue("order_index", nextQuestionOrder);
  }, [nextQuestionOrder, qForm]);

  const canPickFromBank = user?.role === "admin";

  useEffect(() => {
    if (canPickFromBank) {
      setQuestionAddMode("ai");
    } else {
      setQuestionAddMode("docx");
    }
  }, [canPickFromBank]);

  const addBulkFromBankMut = useMutation({
    mutationFn: (bankIds: number[]) =>
      addQuestionsFromBankBulk(examId!, {
        bank_question_ids: bankIds,
        start_order_index: nextQuestionOrder,
      }),
    onSuccess: async (res) => {
      const parts = [`${res.imported} sual əlavə olundu`];
      if (res.skipped > 0) parts.push(`${res.skipped} keçildi`);
      if (res.errors.length) parts.push(res.errors.slice(0, 3).join("; "));
      setBulkBankMsg(parts.join(" · "));
      await queryClient.invalidateQueries({ queryKey: ["questions", examId] });
      await queryClient.invalidateQueries({ queryKey: ["exam", examId] });
      await queryClient.invalidateQueries({ queryKey: ["question-bank-pick"] });
    },
    onError: () => {
      setBulkBankMsg("Toplu əlavə alınmadı — yenidən cəhd edin.");
    },
  });

  const registeredQuestionCount = questionsQuery.data?.length ?? 0;
  /**
   * Hazır kitabça rejimi. İmtahan yaradılmamışdan əvvəl formadakı seçimdən oxunur
   * (əks halda addım çubuğu əvvəl 4, yaradıldıqdan sonra 3 addım göstərirdi).
   */
  const contentModeFromData = examQuery.data?.content_mode || readinessQuery.data?.content_mode || null;
  const akoRef = useRef(false);
  const answerKeyOnlyMode =
    examId == null
      ? !isOnlineExam && watch("content_mode") === "answer_key_only"
      : contentModeFromData != null
        ? contentModeFromData === "answer_key_only"
        : akoRef.current;
  akoRef.current = answerKeyOnlyMode;
  /** Mövcud imtahan açılır, rejim hələ yüklənməyib */
  const wizardModePending = examId != null && contentModeFromData == null;
  const answerKeyBlockedReason = answerKeyStepBlockedReason(
    plannedQuestionCount,
    registeredQuestionCount,
    readinessQuery.data,
    answerKeyOnlyMode,
  );
  const answerKeyComplete = Boolean(readinessQuery.data?.steps.find((s) => s.id === "answer_key")?.complete);
  const bookletDownloadReady =
    answerKeyOnlyMode
      ? Boolean(examQuery.data?.external_booklet_object_key) || plannedQuestionCount > 0
      : registeredQuestionCount >= plannedQuestionCount && plannedQuestionCount > 0;

  const answerKeyVariants = useMemo(() => {
    if (!answerKeyOnlyMode) return ["A"];
    return bookletVariants.length > 0 ? bookletVariants : ["A"];
  }, [answerKeyOnlyMode, bookletVariants]);

  const blokAnswerScope =
    (examQuery.data?.exam_category || "").toLowerCase() === "blok" ? answerKeyScope : "";

  async function persistBookletVariants(next: string[]) {
    const cleaned = next
      .map((v) => String(v).trim().toUpperCase())
      .filter(Boolean)
      .filter((v, i, arr) => arr.indexOf(v) === i);
    const final = cleaned.length > 0 ? cleaned : ["A"];
    setBookletVariants(final);
    if (!final.includes(answerKeyVariant)) {
      setAnswerKeyVariant(final[0] ?? "A");
    }
    if (examId == null || !examQuery.data) return;
    setBookletVariantsSaving(true);
    try {
      const gc = { ...(examQuery.data.grading_config ?? {}) } as Record<string, unknown>;
      const prevBc =
        gc.booklet_config && typeof gc.booklet_config === "object" && !Array.isArray(gc.booklet_config)
          ? { ...(gc.booklet_config as Record<string, unknown>) }
          : {};
      gc.booklet_config = {
        ...prevBc,
        organiser: bookletOrganiser.trim() || defaultBookletConfig().organiser,
        sector: bookletSector.trim(),
        exam_series: bookletSeries.trim(),
        variants: final,
      };
      await updateExam(examId, { grading_config: gc });
      setGradingLoadedForExamId(null);
      await queryClient.invalidateQueries({ queryKey: ["exam", examId] });
      await queryClient.invalidateQueries({ queryKey: ["exam-readiness", examId] });
      setImportMsg(final.length === 1 ? "1 variant · A" : `${final.length} variant · ${final.join(", ")}`);
    } catch {
      setImportMsg("Saxlanılmadı.");
    } finally {
      setBookletVariantsSaving(false);
    }
  }

  function setBookletVariantCount(count: number) {
    const n = Math.min(BOOKLET_VARIANT_LETTERS.length, Math.max(1, Math.floor(count)));
    void persistBookletVariants([...BOOKLET_VARIANT_LETTERS.slice(0, n)]);
  }

  useEffect(() => {
    if (isOnlineExam && step1SubSection === "kart") {
      setStep1SubSection(answerKeyOnlyMode ? "kitabca" : "suallar");
    }
  }, [isOnlineExam, step1SubSection, answerKeyOnlyMode]);

  useEffect(() => {
    if (!answerKeyOnlyMode) return;
    // AKO-da sual redaktoru yoxdur; Fənn (kart) və Kitabça açıq qalır
    if (step1SubSection === "suallar") {
      setStep1SubSection(isOnlineExam ? "kitabca" : "kart");
    }
  }, [answerKeyOnlyMode, step1SubSection, isOnlineExam]);

  useEffect(() => {
    if (!answerKeyVariants.includes(answerKeyVariant)) {
      setAnswerKeyVariant(answerKeyVariants[0] ?? "A");
    }
  }, [answerKeyVariants, answerKeyVariant]);

  const canGoToAnswerKey = wizardStepAllowed(2, readinessQuery.data);

  const sheetsQuery = useQuery({
    queryKey: ["answerSheets", examId],
    queryFn: () => listExamSheetTemplates(examId!),
    enabled: examId != null,
  });

  useEffect(() => {
    if (step !== 2 || examId == null || plannedQuestionCount === 0) return;
    let cancelled = false;
    (async () => {
      let existing: Awaited<ReturnType<typeof getAnswerKey>> = [];
      try {
        existing = await getAnswerKey(examId, answerKeyVariant, blokAnswerScope);
      } catch {
        existing = [];
      }
      if (cancelled) return;
      const byExisting = new Map(existing.map((r) => [r.question_number, r]));
      const byOrder = new Map(orderedQuestions.map((q) => [q.order_index, q]));
      const keySections = bookletSectionsFromConfig(examQuery.data?.grading_config);
      setAnswerRows(
        Array.from({ length: plannedQuestionCount }, (_, i) => {
          const n = i + 1;
          const ex = byExisting.get(n);
          const q = byOrder.get(n);
          const fromKey = (ex?.accepted_answers || []).map((item) => String(item).trim()).filter(Boolean);
          const fromQuestion = modelAnswerFromQuestion(q);
          const stored = fromKey[0] && fromKey[0].length >= fromQuestion.length ? fromKey : fromQuestion ? [fromQuestion] : fromKey;
          let correct = String(ex?.correct_answer ?? correctAnswerFromQuestion(q) ?? "").trim();
          const qt = qtypeForQuestion(n, keySections, q?.qtype);
          if ((qt === "grid_in" || qt === "choice_group") && /^[A-H]$/i.test(correct)) correct = "";
          return {
            question_number: n,
            correct_answer: correct,
            points: ex?.points ?? (q ? q.points : 1),
            accepted_answers: stored.length ? stored : null,
            tolerance: ex?.tolerance ?? null,
            variant: answerKeyVariant,
          };
        }),
      );
    })();
    return () => {
      cancelled = true;
    };
  }, [step, examId, plannedQuestionCount, orderedQuestions, answerKeyVariant, answerKeyScope, examQuery.data?.grading_config, examQuery.data?.exam_category]);

  const saveGradingMut = useMutation({
    mutationFn: async () => {
      if (examId == null) throw new Error("İmtahan yoxdur");
      const subjects = gradingSubjectRows
        .map((r) => {
          const row: Record<string, unknown> = {
            code: r.code.trim(),
            title: r.title.trim() || r.code.trim(),
            weight: Number(r.weight) > 0 ? Number(r.weight) : 1,
            priority: Math.floor(Number(r.priority) || 0),
            formula: r.formula === "weighted_linear" ? "weighted_linear" : "raw_sum",
          };
          if (r.formula === "weighted_linear") {
            row.formula_params = {
              closed_coeff: Number(r.closed_coeff) || 1,
              open_coded_coeff: Number(r.open_coded_coeff) || 1,
              open_written_coeff: Number(r.open_written_coeff) || 1,
              relative_max: Number(r.relative_max) || 100,
              round_step: Number(r.round_step) || 0.1,
              guess_correction: Boolean(r.guess_correction),
              options_k: 4,
            };
          }
          if (r.is_extra) row.is_extra = true;
          return row;
        })
        .filter((r) => String(r.code).length > 0);
      const codes = new Set(subjects.map((s) => String(s.code)));
      const question_blocks = gradingBlockRows
        .filter((r) => r.subject_code.trim())
        .map((r) => {
          const a = Math.max(1, Math.floor(Number(r.from_q)));
          const b = Math.max(1, Math.floor(Number(r.to_q)));
          return {
            subject_code: r.subject_code.trim(),
            from_q: Math.min(a, b),
            to_q: Math.max(a, b),
          };
        });
      for (const b of question_blocks) {
        if (!codes.has(b.subject_code)) {
          throw new Error(
            `Sual bloklarında «${b.subject_code}» kodu var, amma fənn siyahısında yoxdur — əvvəlcə fənn əlavə edin.`,
          );
        }
      }
      let grading_policy: Record<string, unknown>;
      try {
        grading_policy = JSON.parse(gradingPolicyJson) as Record<string, unknown>;
      } catch {
        throw new Error("Bal siyasəti (JSON) düzgün deyil.");
      }
      const subject_weights: Record<string, number> = {};
      for (const s of subjects) {
        subject_weights[String(s.code)] = Number(s.weight) || 1;
      }
      grading_policy = { ...grading_policy, subject_weights };
      const prevGc = (examQuery.data?.grading_config ?? {}) as Record<string, unknown>;
      const dimMeta: Record<string, unknown> = {};
      if (prevGc.ixtisas_qrup != null) dimMeta.ixtisas_qrup = prevGc.ixtisas_qrup;
      if (prevGc.altqrup != null) dimMeta.altqrup = prevGc.altqrup;
      if (Array.isArray(prevGc.extra_subject_codes)) {
        dimMeta.extra_subject_codes = prevGc.extra_subject_codes;
      } else {
        const extras = gradingSubjectRows
          .filter((r) => r.is_extra && r.code.trim())
          .map((r) => r.code.trim());
        if (extras.length) dimMeta.extra_subject_codes = extras;
      }
      return updateExam(examId, {
        grading_config: {
          subjects,
          question_blocks,
          ...dimMeta,
          ...(kindRunRows.length ? { kind_runs: kindRunRows } : {}),
          qebul_by_grade: qebulByGrade,
          answer_card_identity: answerCardIdentity,
          answer_card_title: answerCardTitle.trim(),
          answer_card_subtitle: answerCardSubtitle.trim(),
          booklet_config: {
            organiser: bookletOrganiser.trim() || defaultBookletConfig().organiser,
            sector: bookletSector.trim(),
            exam_series: bookletSeries.trim(),
            variants:
              bookletVariants.length > 0
                ? bookletVariants
                : answerKeyOnlyMode
                  ? ["A"]
                  : [...DEFAULT_BOOKLET_VARIANTS],
          },
        },
        grading_policy,
      });
    },
    onSuccess: async () => {
      setGradingLoadedForExamId(null);
      setGradingSavedOk(true);
      setGradingSaveError(null);
      await queryClient.invalidateQueries({ queryKey: ["exam", examId] });
      await queryClient.invalidateQueries({ queryKey: ["exam-readiness", examId] });
    },
    onError: (err: Error) => {
      setGradingSaveError(err.message || "Bal/fənn parametrləri saxlanılmadı.");
    },
  });

  const saveKeyMut = useMutation({
    mutationFn: async () => {
      // Hazır PDF kitabça (AKO): sual yaratmadan yazılı zona ölçüsü dəyişilir — tip/sətirləri də saxla.
      if (!isOnlineExam && kindRunRows.length > 0) {
        await saveGradingMut.mutateAsync();
      }
      return saveAnswerKey(examId!, answerRows, answerKeyVariant, blokAnswerScope);
    },
    onSuccess: async () => {
      const ready = await readinessQuery.refetch();
      if (isOnlineExam && examId != null) {
        setImportMsg("Cavab açarı saxlanıldı — onlayn imtahan hazırdır.");
        navigate(`/exams/${examId}/online`);
        return;
      }
      const idx = answerKeyVariants.indexOf(answerKeyVariant);
      const nextVariant =
        answerKeyOnlyMode && idx >= 0 && idx < answerKeyVariants.length - 1
          ? answerKeyVariants[idx + 1]
          : null;
      if (nextVariant) {
        setImportMsg(`Variant ${answerKeyVariant} saxlanıldı — növbəti: ${nextVariant}`);
        setAnswerKeyVariant(nextVariant);
        return;
      }
      const keyOk = Boolean(ready.data?.steps.find((s) => s.id === "answer_key")?.complete);
      if (blokAnswerScope) {
        const scopeIdx = BLOK_ANSWER_SCOPES.findIndex((s) => s.id === answerKeyScope);
        const nextScope = scopeIdx >= 0 ? BLOK_ANSWER_SCOPES[scopeIdx + 1] : undefined;
        if (nextScope) {
          setImportMsg(`${BLOK_ANSWER_SCOPES[scopeIdx].label} saxlanıldı — növbəti: ${nextScope.label}`);
          setAnswerKeyVariant(answerKeyVariants[0] ?? "A");
          setAnswerKeyScope(nextScope.id);
          return;
        }
      }
      if (keyOk) {
        goToWizardStep(3, ready.data);
      } else {
        const detail = ready.data?.steps.find((s) => s.id === "answer_key")?.detail;
        setImportMsg(
          detail
            ? `Saxlanıldı, amma açar natamamdır: ${detail}`
            : "Saxlanıldı — bütün variantların açarını tamamlayın.",
        );
      }
    },
    onError: () => {
      setImportMsg("Cavab açarı saxlanılmadı — bütün sətirləri yoxlayın.");
    },
  });

  function moveGradingBlock(index: number, dir: -1 | 1) {
    setGradingBlockRows((rows) => {
      const target = index + dir;
      if (target < 0 || target >= rows.length) return rows;
      const next = rows.slice();
      const [moved] = next.splice(index, 1);
      next.splice(target, 0, moved);
      let cursor = 1;
      const packed = next.map((row) => {
        const length = Math.max(1, Math.floor(row.to_q) - Math.floor(row.from_q) + 1);
        const item = { ...row, from_q: cursor, to_q: cursor + length - 1 };
        cursor += length;
        return item;
      });
      const mapping = questionMapBySubject(rows, packed);
      if (mapping) setKindRunRows((runs) => remapKindRuns(runs, mapping));
      return packed;
    });
  }

  function buildCurrentAnswerSheetPayload() {
    const exam = examQuery.data;
    if (!exam || examId == null) throw new Error("İmtahan yüklənməyib");
    const qn = plannedQuestionCount > 0 ? plannedQuestionCount : exam.question_count;
    const paperSize = paperSizeFromPreset(exam.answer_sheet_preset_id, sheetPresetsQuery.data);
    return buildAnswerSheetRequestPayload({
      identity: answerCardIdentity,
      paperSize,
      courseId: exam.course_id,
      participantLabel,
      participantCode,
      omrTwoPageStitched,
      questionCount: qn,
      optionsPerQuestion: exam.options_per_question,
      columnsCount: exam.columns_count,
      layoutPresetId: exam.answer_sheet_preset_id,
      answerCardTitle,
      answerCardSubtitle,
    });
  }

  const genPdfMut = useMutation({
    mutationFn: async () => {
      if (examId == null) throw new Error("İmtahan yüklənməyib");
      const payload = buildCurrentAnswerSheetPayload();
      const res = await generateAnswerSheet(examId, payload);
      try {
        await downloadAnswerSheetPdf(examId, res.sheet_uuid);
      } catch (dlErr) {
        const msg = dlErr instanceof Error ? dlErr.message : "PDF endirmə xətası";
        throw new Error(
          `Kart yaradıldı (${res.sheet_uuid.slice(0, 8)}…), amma endirmə uğursuz oldu: ${msg}`,
        );
      }
      return res;
    },
    onSuccess: (res) => {
      const lw = (res.layout_warnings ?? []).filter(Boolean);
      const extra =
        lw.length > 0 ? `\n\nLayout xəbərdarlığı:\n${lw.map((x) => `• ${x}`).join("\n")}` : "";
      setPdfMsg(`PDF yaradıldı və yükləndi. Kart UUID: ${res.sheet_uuid}${extra}`);
      queryClient.invalidateQueries({ queryKey: ["answerSheets", examId] });
      if (examId != null) queryClient.invalidateQueries({ queryKey: ["exam-integrations", examId] });
    }
  });

  const draftPdfMut = useMutation({
    mutationFn: async () => {
      if (examId == null) throw new Error("İmtahan yüklənməyib");
      return saveAnswerSheetDraft(examId, buildCurrentAnswerSheetPayload());
    },
    onSuccess: async () => {
      setPdfMsg("Qaralama saxlanıldı — siyahıdan «PDF təsdiqlə» ilə yaradın.");
      await queryClient.invalidateQueries({ queryKey: ["answerSheets", examId] });
    }
  });

  const finalizePdfMut = useMutation({
    mutationFn: (templateId: number) => finalizeAnswerSheetDraft(examId!, templateId),
    onSuccess: async (res) => {
      setPdfMsg(`Kart təsdiqləndi: ${res.sheet_uuid}`);
      await queryClient.invalidateQueries({ queryKey: ["answerSheets", examId] });
      await queryClient.invalidateQueries({ queryKey: ["exam-integrations", examId] });
      try {
        await downloadAnswerSheetPdf(examId!, res.sheet_uuid);
      } catch (dlErr) {
        const msg = dlErr instanceof Error ? dlErr.message : "PDF endirmə xətası";
        setPdfMsg(`Kart təsdiqləndi (${res.sheet_uuid}), amma endirmə uğursuz: ${msg}`);
      }
    }
  });

  const courseIdForLinks = examQuery.data?.course_id ?? integrationsQuery.data?.course_id ?? null;

  const step3PreviewPayload = useMemo(() => {
    if (examId == null || !examQuery.data) return null;
    const exam = examQuery.data;
    const qn = plannedQuestionCount > 0 ? plannedQuestionCount : exam.question_count;
    const paperSize = paperSizeFromPreset(exam.answer_sheet_preset_id, sheetPresetsQuery.data);
    return buildAnswerSheetRequestPayload({
      identity: answerCardIdentity,
      paperSize,
      courseId: exam.course_id,
      participantLabel,
      participantCode,
      omrTwoPageStitched,
      questionCount: qn,
      optionsPerQuestion: exam.options_per_question,
      columnsCount: exam.columns_count,
      layoutPresetId: exam.answer_sheet_preset_id,
      answerCardTitle,
      answerCardSubtitle,
    });
  }, [
    examId,
    examQuery.data,
    sheetPresetsQuery.data,
    answerCardIdentity,
    answerCardTitle,
    answerCardSubtitle,
    participantLabel,
    participantCode,
    omrTwoPageStitched,
    plannedQuestionCount,
  ]);

  async function handleQuestionsCsvFile(file: File | undefined) {
    if (!file || examId == null) return;
    setImportMsg(null);
    try {
      const r = await importQuestionsCsv(examId, file);
      setImportMsg(`CSV idxal: ${r.imported} əlavə, ${r.skipped} keçildi`);
      await queryClient.invalidateQueries({ queryKey: ["questions", examId] });
      await queryClient.invalidateQueries({ queryKey: ["exam", examId] });
    } catch (e: unknown) {
      setImportMsg(e instanceof Error ? e.message : "CSV idxal alınmadı");
    }
  }

  const lastWizardStep = cavablarMode || isOnlineExam ? 2 : 3;
  const onLastWizardStep = step === lastWizardStep;
  const cardSelected =
    Boolean(examQuery.data?.stock_sheet_id) ||
    (sheetsQuery.data ?? []).some((s) => !s.is_draft && s.pdf_path);
  const canDownloadBooklet =
    Boolean(examQuery.data?.external_booklet_object_key) ||
    (!answerKeyOnlyMode && bookletDownloadReady);

  function continueWizard() {
    if (cavablarStepsOnly) {
      if (step === 0) goToWizardStep(2);
      return;
    }
    if (step === 0) goToWizardStep(1);
    else if (step === 1) goToWizardStep(2);
    else if (step === 2 && !isOnlineExam) goToWizardStep(3);
  }

  function finishWizard() {
    if (examId == null) return;
    sessionStorage.setItem(`bilik-wizard-done-${examId}`, "1");
    setWizardDone(true);
  }

  let wizardHint = step === 0 ? "İmtahan yaradılıb." : step === 1 ? "Bu addım hazırdır." : "Açar hazırdır.";
  let wizardPrimaryDisabled = false;
  if (step === 1 && answerKeyOnlyMode) {
    wizardHint =
      gradingSubjectRows.length === 0
        ? "Fənn əlavə edin (və ya profil/qayda defaultlarını saxlayın), sonra açara keçin."
        : "Fənn, aralıq və tipləri yoxlayıb saxlayın — sonra açara keçin.";
  } else if (step === 1 && !canGoToAnswerKey) {
    wizardPrimaryDisabled = true;
    wizardHint = answerKeyBlockedReason || "Sualları tamamlayın.";
  } else if (step === 2 && !onLastWizardStep && !answerKeyComplete) {
    wizardPrimaryDisabled = true;
    wizardHint = "Açarı saxlayın, sonra davam edin.";
  } else if (onLastWizardStep && !wizardDone) {
    if (cavablarMode || isOnlineExam) {
      wizardPrimaryDisabled = !answerKeyComplete;
      wizardHint = answerKeyComplete
        ? "Açar hazırdır. Tamamla basın."
        : "Açarı saxlayın, sonra tamamlayın.";
    } else if (!cardSelected) {
      wizardPrimaryDisabled = true;
      wizardHint = "Kartı seçin, sonra Tamamla basın.";
    } else {
      wizardHint = "Kart seçilib. Tamamla basın.";
    }
  } else if (onLastWizardStep && wizardDone) {
    wizardHint = "Hazırdır. Faylları endirin.";
  }

  async function downloadWizardCard() {
    if (examId == null) return;
    const stockId = examQuery.data?.stock_sheet_id;
    if (stockId != null) {
      const blob = await downloadAnswerSheetStockPdf(stockId, examId);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `cavab-karti-${examId}.pdf`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
      return;
    }
    await downloadAnswerSheetPdf(examId);
  }

  async function downloadWizardBooklet() {
    if (examId == null) return;
    if (examQuery.data?.external_booklet_object_key) {
      await downloadExternalBooklet(examId);
      return;
    }
    const variants = answerKeyVariants.length > 0 ? answerKeyVariants : ["A"];
    for (const variant of variants) {
      await downloadExamQuestionBooklet(examId, { variant });
    }
  }

  async function handleQuestionsDocxFile(file: File | undefined) {
    if (!file || examId == null) return;
    setImportMsg(null);
    try {
      const r = await importQuestionsDocx(examId, file);
      setImportMsg(`Word idxal: ${r.imported} əlavə, ${r.skipped} keçildi`);
      await queryClient.invalidateQueries({ queryKey: ["questions", examId] });
      await queryClient.invalidateQueries({ queryKey: ["exam", examId] });
    } catch (e: unknown) {
      setImportMsg(getApiErrorMessage(e) || "Word idxal alınmadı");
    }
  }

  return (
    <div className="mx-auto w-full max-w-6xl print:h-auto">
      <div className="space-y-4 pb-4">
      <header className="space-y-3">
        <Link to="/exams" className="inline-flex text-[13px] font-medium text-slate-600 hover:text-slate-900">
          ← Cavablar
        </Link>
        {sessionIdForBanner != null && examQuery.data?.session_id != null ? (
          <div className="rounded-xl border border-indigo-100 bg-indigo-50/70 px-3 py-2.5 text-[13px] text-indigo-950">
            <p className="font-semibold">
              Sessiya: {sessionQuery.data?.title ?? `№${sessionIdForBanner}`}
            </p>
            {(() => {
              const groups = groupChildrenByKind(sessionQuery.data?.children ?? []);
              const active = examQuery.data;
              const activeKind = active ? kindForExam(active) : null;
              const structured = activeKind ? kindIsStructured(activeKind) : false;
              const kindGroup = groups.find((g) => g.kind === activeKind);
              return (
                <>
                  <p className="mt-0.5 text-[12px] text-indigo-800/90">
                    {activeKind ? SESSION_EXAM_KIND_LABEL[activeKind] : "Sessiya"}
                    {structured
                      ? " — format və cavab açarı növə uyğun hazırlanır."
                      : " — imtahan və cavabları sərbəst redaktə edin."}
                  </p>
                  {groups.length > 0 ? (
                    <div className="mt-2 space-y-2">
                      <div className="flex flex-wrap gap-1.5">
                        {groups.map(({ kind, items }) => (
                          <button
                            key={kind}
                            type="button"
                            className={`rounded-lg px-2.5 py-1 text-[11px] font-semibold ${
                              kind === activeKind
                                ? "bg-indigo-700 text-white"
                                : "bg-white text-indigo-800 ring-1 ring-indigo-200 hover:bg-indigo-100"
                            }`}
                            onClick={() => {
                              const first = items[0];
                              if (!first) return;
                              setGradingLoadedForExamId(null);
                              setSearchParams({
                                exam: String(first.id),
                                wizardStep: cavablarMode ? "2" : "1",
                                session: String(sessionIdForBanner),
                              });
                            }}
                          >
                            {SESSION_EXAM_KIND_LABEL[kind]}
                          </button>
                        ))}
                      </div>
                      {kindGroup && kindGroup.items.length > 1 ? (
                        <div className="flex flex-wrap gap-1.5">
                          {kindGroup.items.map((ch) => (
                            <button
                              key={ch.id}
                              type="button"
                              className={`rounded-md px-2 py-0.5 text-[11px] font-medium ${
                                ch.id === examId
                                  ? "bg-indigo-600 text-white"
                                  : "bg-indigo-50 text-indigo-900 ring-1 ring-indigo-100 hover:bg-indigo-100"
                              }`}
                              onClick={() => {
                                setGradingLoadedForExamId(null);
                                setSearchParams({
                                  exam: String(ch.id),
                                  wizardStep: cavablarMode ? "2" : "1",
                                  session: String(sessionIdForBanner),
                                });
                              }}
                            >
                              {childPillLabel(ch)}
                            </button>
                          ))}
                        </div>
                      ) : null}
                    </div>
                  ) : null}
                </>
              );
            })()}
          </div>
        ) : null}
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <h1 className="text-xl font-semibold tracking-tight text-slate-900 sm:text-2xl">
              {examId != null ? "İmtahan redaktəsi" : "Yeni imtahan"}
            </h1>
            <p className="mt-1 text-[13px] text-slate-500">
              {examId != null
                ? `№${examId}${examQuery.data?.title ? ` · ${examQuery.data.title}` : ""}`
                : showCreateChooser
                  ? "AI ilə sual, hazır kitabça və ya onlayn — yolu seçin."
                  : createIntent === "online"
                    ? "Onlayn — növləri, müddəti və vaxtı seçin, sonra suallar."
                    : useSessionForm
                      ? "Ad və sinifləri seçin, sonra davam edin."
                      : createIntent === "questions"
                        ? "AI Beyni — dərsliklər, köhnə testlər və sual dəsti."
                        : "Hazır kitabça — açar və cavab kartı."}
            </p>
          </div>
        </div>
      </header>

      {/* Yol seçilməyibsə (chooser) və ya sessiya formasıdırsa addım çubuğu göstərilmir — sonradan «peyda olub» tullanmasın */}
      {/* AI yolu: addım çubuğu dizayndan gizlidir — wizard məntiqi qalır. */}
      {!(examId == null && (showCreateChooser || useSessionForm)) && createIntent !== "questions" && (
        <ExamWizardStepper
          step={step}
          examId={examId}
          onStep={goToWizardStep}
          stepAllowed={(i) => wizardStepAllowed(i, readinessQuery.data)}
          hideSheetStep={isOnlineExam}
          answerKeyOnlyMode={answerKeyOnlyMode}
          cavablarMode={cavablarStepsOnly}
          pending={wizardModePending}
          showDescription={examId == null}
        />
      )}

      {examId != null && (
      <ExamWizardGuide
        step={step}
        step1SubSection={step1SubSection}
        examId={examId}
        createMode={useSessionForm ? "session" : "single"}
        plannedQuestionCount={plannedQuestionCount}
        registeredQuestionCount={registeredQuestionCount}
        gradingSaved={gradingSavedOk || Boolean(readinessQuery.data?.steps.find((s) => s.id === "grading")?.complete)}
        answerKeyComplete={Boolean(readinessQuery.data?.steps.find((s) => s.id === "answer_key")?.complete)}
        readinessKnown={Boolean(readinessQuery.data)}
        sheetConfirmed={Boolean(readinessQuery.data?.steps.find((s) => s.id === "sheet_template")?.complete)}
        readyForScan={Boolean(readinessQuery.data?.ready_for_scan)}
        canGoToAnswerKey={canGoToAnswerKey}
        answerKeyOnlyMode={answerKeyOnlyMode}
        onGoToSubSection={setStep1SubSection}
        onGoToStep={goToWizardStep}
      />
      )}

      {examId != null && (
        <SheetStatusBadge
          status={sheetStatusFromReadiness(
            readinessQuery.data,
            examQuery.data?.answer_sheet_preset_id,
            (sheetsQuery.data ?? []).filter((s) => s.is_draft).length,
            (sheetsQuery.data ?? []).filter((s) => !s.is_draft && s.pdf_path).length,
          )}
        />
      )}

      {examId != null && readinessQuery.data && step > 0 && !(answerKeyOnlyMode && step === 3) && (
        <section className={examSection} aria-label="Hazırlıq">
          <div className={examSectionBody}>
            <p className="text-[11px] font-semibold uppercase tracking-wide text-slate-400">Hazırlıq</p>
            <div className="mt-2 flex flex-wrap gap-1.5">
              {readinessQuery.data.steps
                .filter((s) => !(answerKeyOnlyMode && s.id === "questions"))
                .map((s) => (
                <span
                  key={s.id}
                  className={`rounded-full px-2.5 py-1 text-[11px] font-medium ${
                    s.complete ? "bg-emerald-100 text-emerald-800" : "bg-slate-100 text-slate-600"
                  }`}
                >
                  {s.label}
                </span>
              ))}
            </div>
            {!readinessQuery.data.ready_for_scan && readinessQuery.data.missing.length > 0 ? (
              <p className="mt-2 text-[11px] text-amber-700">Çatışmayan: {readinessQuery.data.missing.join(" · ")}</p>
            ) : null}
            {examCourseId != null && examWalletQuery.data ? (
              <p className="mt-2 text-[12px] text-slate-600">
                {(examWalletQuery.data.scan_price_per_sheet ?? 0) > 0 ? (
                  <>
                    Yoxlama:{" "}
                    <strong className="font-semibold text-slate-900">
                      {Number(examWalletQuery.data.scan_price_per_sheet).toFixed(2)}{" "}
                      {examWalletQuery.data.currency}/kart
                    </strong>
                    {" · "}
                    balans{" "}
                    <strong className="font-semibold text-slate-900">
                      {examWalletQuery.data.balance.toFixed(2)} {examWalletQuery.data.currency}
                    </strong>
                    {examWalletQuery.data.estimated_sheets_remaining != null ? (
                      <>
                        {" · "}~{examWalletQuery.data.estimated_sheets_remaining} kart
                      </>
                    ) : null}
                    {" · "}
                    <Link to={`/courses/${examCourseId}?tab=finance`} className="font-medium text-indigo-700 hover:underline">
                      Maliyyə
                    </Link>
                  </>
                ) : (
                  <>Cavab kartı yoxlaması hazırda pulsuzdur.</>
                )}
              </p>
            ) : null}
          </div>
        </section>
      )}

      {examId != null && !(answerKeyOnlyMode && step === 3) && (
        <ExamIntegrationsStrip
          examId={examId}
          data={integrationsQuery.data}
          isLoading={integrationsQuery.isLoading}
          courseId={courseIdForLinks}
        />
      )}

      {examId != null && step === 1 && !cavablarMode && (
        <ExamStepSubNav
          active={step1SubSection}
          onChange={setStep1SubSection}
          hideKart={isOnlineExam}
          hideSuallar={answerKeyOnlyMode}
          status={{
            kart: gradingSavedOk || Boolean(readinessQuery.data?.steps.find((s) => s.id === "grading")?.complete),
            suallar:
              plannedQuestionCount > 0 && registeredQuestionCount >= plannedQuestionCount,
            kitabca: Boolean(examQuery.data?.external_booklet_object_key) || !answerKeyOnlyMode,
          }}
        />
      )}

      {examId != null && step === 1 && !cavablarMode && step1SubSection === "kart" && !isOnlineExam && (
        <section className="card border-slate-200 bg-slate-50/50">
          <div className="flex flex-col gap-1 sm:flex-row sm:items-start sm:justify-between">
            <div>
              <h2 className="text-base font-semibold text-slate-900">Fənnlər, sual aralıqları və bal</h2>
              <p className="mt-1 max-w-2xl text-sm text-slate-600">
                Blok, buraxılış, qəbul və digər — eyni redaktor. Fənn əlavə/sil, aralıq və sual tipini dəyişin;
                profil/qayda yalnız başlanğıc default verir. PDF yaradılanda bu seçimlər kartda üstünlük alır.
              </p>
            </div>
            <button
              type="button"
              className="mt-2 shrink-0 rounded-lg bg-slate-900 px-4 py-2 text-sm font-medium text-white transition hover:bg-slate-800 disabled:opacity-50 sm:mt-0"
              disabled={saveGradingMut.isPending}
              onClick={() => {
                setGradingSaveError(null);
                saveGradingMut.mutate(undefined, {
                  onError: (e) =>
                    setGradingSaveError(e instanceof Error ? e.message : "Saxlama xətası"),
                });
              }}
            >
              Saxla
            </button>
          </div>

          <ScoringProfileApplyBar
            examId={examId}
            examCategory={examQuery.data?.exam_category}
            onApplied={() => {
              setGradingLoadedForExamId(null);
              void queryClient.invalidateQueries({ queryKey: ["exam", examId] });
            }}
            onError={(msg) => setGradingSaveError(msg)}
          />

          <div className="mt-5 rounded-xl border border-violet-100 bg-violet-50/50 p-4">
            <h3 className="text-sm font-semibold text-violet-950">Cavab kartı — üst başlıq</h3>
            <p className="mt-1 text-xs text-violet-950/80">
              Kartın magenta zolağında görünən mətn. Boş saxlasanız «CAVAB KARTI» yazılır.
            </p>
            <label className={`${labelClass} mt-3`}>
              Başlıq
              <input
                className={inputClass}
                maxLength={72}
                placeholder="Cavab Kartı — bizim mətn bura gələcək"
                value={answerCardTitle}
                onChange={(e) => setAnswerCardTitle(e.target.value)}
              />
            </label>
            <label className={`${labelClass} mt-2`}>
              Alt sətir (istəyə bağlı)
              <input
                className={inputClass}
                maxLength={120}
                placeholder="məs. 11-ci sinif buraxılış · dekabr 2026"
                value={answerCardSubtitle}
                onChange={(e) => setAnswerCardSubtitle(e.target.value)}
              />
            </label>
          </div>

          <div className="mt-5 rounded-xl border border-indigo-100 bg-indigo-50/40 p-4">
            <h3 className="text-sm font-semibold text-indigo-950">Cavab kartı — şəxsiyyət sahələri</h3>
            <p className="mt-1 text-xs text-indigo-950/80">
              Ad/soyad/ata adı üçün şaquli A–Z kod (PDF-də yan-yana bloklar); rəqəmlər balon ilə. Çox sual olduqda ikinci
              səhifə avtomatik ola bilər.
            </p>
            <div className="mt-3 flex flex-wrap gap-2">
              <button
                type="button"
                className="rounded-lg border border-indigo-200 bg-white px-2.5 py-1 text-xs font-medium text-indigo-900 hover:bg-indigo-50"
                onClick={() => setAnswerCardIdentity(defaultAnswerCardIdentity())}
              >
                Standart seçimlər
              </button>
              <button
                type="button"
                className="rounded-lg border border-indigo-200 bg-white px-2.5 py-1 text-xs font-medium text-indigo-900 hover:bg-indigo-50"
                onClick={() =>
                  setAnswerCardIdentity({
                    ...defaultAnswerCardIdentity(),
                    first_name: false,
                    last_name: false,
                    father_name: false,
                    phone: false,
                    foreign_lang: false,
                  })
                }
              >
                Yalnız rəqəm və işarələr
              </button>
            </div>
            <ul className="mt-4 grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
              {(
                [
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
                ] as const
              )
                .filter(([key]) => !(examQuery.data?.course_id == null && key === "student_code"))
                .map(([key, lab]) => (
                <li key={key}>
                  <label className="flex cursor-pointer items-center gap-2 rounded-lg border border-white/80 bg-white/90 px-3 py-2 text-sm text-slate-800 shadow-sm">
                    <input
                      type="checkbox"
                      className="h-4 w-4 rounded border-slate-300 text-indigo-600 focus:ring-indigo-500"
                      checked={answerCardIdentity[key as keyof AnswerCardIdentitySelection]}
                      onChange={(e) =>
                        setAnswerCardIdentity((prev) => ({ ...prev, [key]: e.target.checked }))
                      }
                    />
                    <span>{lab}</span>
                  </label>
                </li>
              ))}
            </ul>
          </div>

          <div className="mt-6">
            <h3 className="text-sm font-semibold text-slate-900">Fənnlər (çəki, üstünlük, formula)</h3>
            <p className="mt-1 text-xs text-slate-600">
              İmtahandakı fənnləri siyahıdan seçin və ya özünüz yazın. Kod (məs.{" "}
              <code className="rounded bg-slate-100 px-1">riyaz</code>) bloklarda və balda istifadə olunur.
            </p>
            {(bankSubjectsQuery.data ?? []).length > 0 ? (
              <div className="mt-3">
                <p className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">
                  Siyahıdan əlavə et
                </p>
                <div className="mt-1.5 flex flex-wrap gap-1.5">
                  {(bankSubjectsQuery.data ?? []).map((s) => {
                    const code = (s.short_code || slugSubjectCode(s.name)).trim();
                    const on = gradingSubjectRows.some((r) => r.code.trim() === code);
                    return (
                      <button
                        key={s.id}
                        type="button"
                        disabled={on || !code}
                        className={`rounded-lg px-2.5 py-1 text-[12px] font-semibold ring-1 transition ${
                          on
                            ? "bg-emerald-50 text-emerald-800 ring-emerald-200"
                            : "bg-white text-slate-800 ring-slate-200 hover:bg-slate-50"
                        } disabled:opacity-50`}
                        onClick={() => addGradingSubjectFromOption({ code, title: s.name })}
                      >
                        {on ? "✓ " : "+ "}
                        {s.name}
                        {s.short_code ? (
                          <span className="ml-1 font-mono text-[10px] text-slate-500">{s.short_code}</span>
                        ) : null}
                      </button>
                    );
                  })}
                </div>
              </div>
            ) : null}
            <div className="mt-3 space-y-2">
              {gradingSubjectRows.length === 0 && (
                <p className="text-sm text-slate-500">
                  Hələ fənn yoxdur — yuxarıdan seçin və ya «+ Fənn əlavə et» ilə özünüz yazın.
                </p>
              )}
              {gradingSubjectRows.map((row, idx) => (
                <div key={`sub-${idx}`} className="space-y-2 rounded-lg border border-slate-200 bg-white p-3">
                  <div className="flex flex-wrap items-end gap-2">
                    <ExamSubjectCodeSelect
                      className="min-w-[160px] flex-1"
                      labelClassName={labelClass}
                      inputClassName={inputClass}
                      label="Fənn (siyahı / özün yaz)"
                      value={row.code}
                      options={examSubjectOptions}
                      allowEmpty={false}
                      onChange={(code) => {
                        const hit = examSubjectOptions.find((o) => o.code === code);
                        setGradingSubjectRows((rs) =>
                          rs.map((r, i) =>
                            i === idx
                              ? {
                                  ...r,
                                  code,
                                  title: hit?.title && (!r.title.trim() || r.title === r.code) ? hit.title : r.title || hit?.title || code,
                                }
                              : r,
                          ),
                        );
                      }}
                    />
                    <label className={`${labelClass} min-w-[120px] flex-[2]`}>
                      Ad
                      {row.is_extra ? (
                        <span className="ml-1 text-[11px] font-semibold text-amber-700">əlavə altqrup</span>
                      ) : null}
                      <input
                        className={inputClass}
                        value={row.title}
                        onChange={(e) => {
                          const v = e.target.value;
                          setGradingSubjectRows((rs) => rs.map((r, i) => (i === idx ? { ...r, title: v } : r)));
                        }}
                        placeholder="Riyaziyyat"
                      />
                    </label>
                    <label className={`${labelClass} w-20`}>
                      Çəki
                      <input
                        className={inputClass}
                        type="number"
                        step={0.1}
                        min={0.1}
                        value={row.weight}
                        onChange={(e) => {
                          const v = Number(e.target.value);
                          setGradingSubjectRows((rs) =>
                            rs.map((r, i) => (i === idx ? { ...r, weight: Number.isFinite(v) ? v : 1 } : r)),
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
                          const v = Number(e.target.value);
                          setGradingSubjectRows((rs) =>
                            rs.map((r, i) => (i === idx ? { ...r, priority: Number.isFinite(v) ? v : 0 } : r)),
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
                          const v = e.target.value === "weighted_linear" ? "weighted_linear" : "raw_sum";
                          setGradingSubjectRows((rs) => rs.map((r, i) => (i === idx ? { ...r, formula: v } : r)));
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
                          const preset = formulaPresetsQuery.data?.find((p) => String(p.id) === id);
                          if (!preset) return;
                          const eng = preset.engine === "weighted_linear" ? "weighted_linear" : "raw_sum";
                          const fp = preset.default_params || {};
                          setGradingSubjectRows((rs) =>
                            rs.map((r, i) =>
                              i === idx
                                ? {
                                    ...r,
                                    formula: eng,
                                    closed_coeff: Number(fp.closed_coeff ?? r.closed_coeff),
                                    open_coded_coeff: Number(fp.open_coded_coeff ?? r.open_coded_coeff),
                                    open_written_coeff: Number(fp.open_written_coeff ?? r.open_written_coeff),
                                    relative_max: Number(fp.relative_max ?? r.relative_max),
                                    round_step: Number(fp.round_step ?? r.round_step),
                                    guess_correction: Boolean(fp.guess_correction ?? r.guess_correction),
                                  }
                                : r,
                            ),
                          );
                        }}
                      >
                        <option value="">— seçin —</option>
                        {(formulaPresetsQuery.data ?? []).map((p) => (
                          <option key={p.id} value={p.id}>
                            {p.label}
                          </option>
                        ))}
                      </select>
                    </label>
                    <button
                      type="button"
                      className="rounded-lg border border-red-200 px-2 py-2 text-sm text-red-700 hover:bg-red-50"
                      onClick={() => setGradingSubjectRows((rs) => rs.filter((_, i) => i !== idx))}
                    >
                      Sil
                    </button>
                  </div>
                  {row.formula === "weighted_linear" ? (
                    <div className="grid grid-cols-2 gap-2 rounded-lg bg-slate-50 p-2 sm:grid-cols-3 lg:grid-cols-6">
                      {(
                        [
                          ["closed_coeff", "Qapalı əmsal"],
                          ["open_coded_coeff", "Kod əmsalı"],
                          ["open_written_coeff", "Yazılı əmsal"],
                          ["relative_max", "Maks nisbi"],
                          ["round_step", "Yuvarlaq"],
                        ] as const
                      ).map(([key, label]) => (
                        <label key={key} className={`${labelClass} text-[11px]`}>
                          {label}
                          <input
                            className={inputClass}
                            type="number"
                            step={0.01}
                            value={row[key]}
                            onChange={(e) => {
                              const v = Number(e.target.value);
                              setGradingSubjectRows((rs) =>
                                rs.map((r, i) => (i === idx ? { ...r, [key]: Number.isFinite(v) ? v : r[key] } : r)),
                              );
                            }}
                          />
                        </label>
                      ))}
                      <label className="flex items-center gap-2 pt-5 text-[12px] text-slate-700">
                        <input
                          type="checkbox"
                          checked={row.guess_correction}
                          onChange={(e) => {
                            const v = e.target.checked;
                            setGradingSubjectRows((rs) =>
                              rs.map((r, i) => (i === idx ? { ...r, guess_correction: v } : r)),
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
                className="rounded-lg border border-dashed border-slate-300 bg-slate-50 px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-100"
                onClick={() =>
                  setGradingSubjectRows((rs) => [...rs, emptyGradingSubject(rs.length + 1)])
                }
              >
                + Fənn əlavə et (özün yaz)
              </button>
            </div>
          </div>

          <div className="mt-6">
            <h3 className="text-sm font-semibold text-slate-900">Sual blokları (fənnə görə sual aralıqları)</h3>
            <p className="mt-1 text-xs text-slate-600">
              Məsələn 1–20 Azərbaycan dili, 31–65 riyaziyyat. Oxlarla sıra dəyişəndə nömrələr yenidən yığılır;
              saxlayanda cavab kartı və yoxlama həmin sıra ilə uyğunlaşır. Artıq çap olunmuş kartı yenidən çıxarın.
            </p>
            <div className="mt-3 space-y-2">
              {gradingBlockRows.map((row, idx) => (
                <div key={`blk-${idx}`} className="flex flex-wrap items-end gap-2 rounded-lg border border-slate-200 bg-white p-3">
                  <div className="flex flex-col pb-1">
                    <button
                      type="button"
                      className="rounded px-1 text-xs text-slate-500 disabled:opacity-30"
                      disabled={idx === 0}
                      aria-label="Bloku yuxarı"
                      onClick={() => moveGradingBlock(idx, -1)}
                    >
                      ↑
                    </button>
                    <button
                      type="button"
                      className="rounded px-1 text-xs text-slate-500 disabled:opacity-30"
                      disabled={idx === gradingBlockRows.length - 1}
                      aria-label="Bloku aşağı"
                      onClick={() => moveGradingBlock(idx, 1)}
                    >
                      ↓
                    </button>
                  </div>
                  <ExamSubjectCodeSelect
                    className="min-w-[180px]"
                    labelClassName={labelClass}
                    inputClassName={inputClass}
                    label="Fənn"
                    value={row.subject_code}
                    options={
                      gradingSubjectRows
                        .map((r) => ({ code: r.code.trim(), title: r.title.trim() || r.code.trim() }))
                        .filter((o) => o.code.length > 0)
                    }
                    onChange={(code) => {
                      setGradingBlockRows((rs) =>
                        rs.map((r, i) => (i === idx ? { ...r, subject_code: code } : r)),
                      );
                      if (code && !gradingSubjectRows.some((s) => s.code.trim() === code)) {
                        addGradingSubjectFromOption({
                          code,
                          title: examSubjectOptions.find((o) => o.code === code)?.title || code,
                        });
                      }
                    }}
                  />
                  <label className={`${labelClass} w-24`}>
                    Başlanğıc sual
                    <input
                      className={inputClass}
                      type="number"
                      min={1}
                      value={row.from_q}
                      onChange={(e) => {
                        const v = Number(e.target.value);
                        setGradingBlockRows((rs) =>
                          rs.map((r, i) => (i === idx ? { ...r, from_q: Number.isFinite(v) ? v : 1 } : r)),
                        );
                      }}
                    />
                  </label>
                  <label className={`${labelClass} w-24`}>
                    Son sual
                    <input
                      className={inputClass}
                      type="number"
                      min={1}
                      value={row.to_q}
                      onChange={(e) => {
                        const v = Number(e.target.value);
                        setGradingBlockRows((rs) =>
                          rs.map((r, i) => (i === idx ? { ...r, to_q: Number.isFinite(v) ? v : 1 } : r)),
                        );
                      }}
                    />
                  </label>
                  <button
                    type="button"
                    className="rounded-lg border border-red-200 px-2 py-2 text-sm text-red-700 hover:bg-red-50"
                    onClick={() => setGradingBlockRows((rs) => rs.filter((_, i) => i !== idx))}
                  >
                    Sil
                  </button>
                </div>
              ))}
              <button
                type="button"
                className="rounded-lg border border-dashed border-slate-300 bg-slate-50 px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-100"
                onClick={() =>
                  setGradingBlockRows((rs) => [...rs, { subject_code: "", from_q: 1, to_q: 1 }])
                }
              >
                + Blok əlavə et
              </button>
            </div>
            <div className="mt-4">
              <QuestionKindList
                runs={kindRunRows}
                questionCount={plannedQuestionCount || kindRunRows.reduce((max, row) => Math.max(max, row.to_q), 0)}
                onChange={setKindRunRows}
              />
            </div>
          </div>

          <div className="mt-6">
            <button
              type="button"
              className="text-sm font-medium text-slate-700 underline decoration-slate-300 underline-offset-2 hover:text-slate-900"
              onClick={() => setShowGradingAdvanced((x) => !x)}
            >
              {showGradingAdvanced ? "Əlavə JSON-u gizlət" : "Əlavə: bal siyasəti (JSON)"}
            </button>
            {showGradingAdvanced && (
              <div className="mt-3">
                <label className={labelClass}>
                  grading_policy (JSON, istəyə bağlı)
                  <textarea
                    className={`${inputClass} mt-1 min-h-[100px] font-mono text-xs leading-relaxed`}
                    value={gradingPolicyJson}
                    onChange={(e) => setGradingPolicyJson(e.target.value)}
                    spellCheck={false}
                  />
                </label>
                <p className="mt-1 text-xs text-slate-500">
                  Əksər imtahanlar üçün boş <code className="rounded bg-slate-100 px-1">{"{}"}</code> kifayətdir.
                </p>
              </div>
            )}
          </div>

          {gradingSaveError && (
            <p className="mt-3 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800">
              {gradingSaveError}
            </p>
          )}
          {saveGradingMut.isError && !gradingSaveError && (
            <p className="mt-3 text-sm text-red-600">
              Saxlama alınmadı — məlumatları yoxlayın (fənn kodları və blok uyğunluğu).
            </p>
          )}
          {saveGradingMut.isSuccess && (
            <p className="mt-3 text-sm font-medium text-emerald-700">Dəyişikliklər saxlanıldı.</p>
          )}
        </section>
      )}

      {bookletFileNote && examId != null ? (
        <p className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900">
          {bookletFileNote}
        </p>
      ) : null}

      {step === 0 && examId != null && examQuery.data && (
        <ExamSettingsEditor
          examId={examId}
          exam={examQuery.data}
          isAdmin={user?.role === "admin"}
          linkedTicketsCount={integrationsQuery.data?.linked_tickets.length ?? 0}
          courseId={examQuery.data.course_id}
        />
      )}

      {step === 0 && examId == null && showCreateChooser && (
        <ExamCreateChooser
          canCreateSession={canCreateUmumi}
          allowAiOnline={user?.role === "admin"}
          onChooseTemplate={chooseAzTemplate}
          onChoose={chooseCreateIntent}
          onCancel={() => navigate("/exams")}
        />
      )}

      {step === 0 && examId == null && useSessionForm && (
        <ExamSessionCreateForm
          key={createIntent === "online" ? "online" : "in_person"}
          online={createIntent === "online"}
          onCancel={() => {
            if (createIntent === "online") navigate("/exams");
            else setSearchParams({}, { replace: true });
          }}
        />
      )}

      {step === 0 && examId == null && useSingleExamForm && createIntent === "questions" && user?.role === "admin" ? (
        <div className="space-y-4">
          <div className="rounded-2xl bg-white p-4 shadow-sm ring-1 ring-slate-200/70 sm:p-5">
            <AiBrainPanel />
          </div>
        </div>
      ) : null}

      {step === 0 && examId == null && useSingleExamForm && createIntent !== "questions" && (
        (() => {
          const profiles = chooserProfilesQuery.data ?? [];
          const tplMissing =
            Boolean(templateParam) &&
            !findAzTemplate(templateParam, profiles) &&
            (chooserProfilesQuery.isLoading || chooserProfilesQuery.isFetching);
          if (tplMissing) {
            return (
              <div className="rounded-2xl bg-white px-5 py-8 text-center shadow-sm ring-1 ring-slate-200/70">
                <p className="text-[15px] font-medium text-[#1d1d1f]">Şablon yüklənir…</p>
                <p className="mt-1 text-[13px] text-[#6e6e73]">Hesablama profili gələndən sonra forma açılacaq.</p>
              </div>
            );
          }
          return (
        <ExamCreateForm
          register={register}
          watch={watch}
          setValue={setValue}
          courses={coursesQuery.data ?? []}
          coursesLoading={coursesQuery.isPending && !coursesQuery.data}
          sheetPresets={createPresetsQuery.data ?? []}
          umumiExam={umumiExam}
          onUmumiExamChange={setUmumiExam}
          isAdmin={user?.role === "admin"}
          canCreateUmumi={canCreateUmumi}
          lockedCourseId={lockedCourseId}
          createIntent={createIntent === "session" ? null : createIntent}
          templateId={templateParam}
          subjectOrder={subjectOrder}
          onSubjectOrderChange={setSubjectOrder}
          createSubjects={createSubjects}
          onCreateSubjectsChange={setCreateSubjects}
          kindRuns={kindRunRows}
          onKindRunsChange={setKindRunRows}
          onBookletPackChange={setBookletPack}
          isPending={createExamMut.isPending}
          isError={createExamMut.isError}
          errorMessage={createExamMut.error ? getApiErrorMessage(createExamMut.error) : null}
          onSubmit={handleSubmit((v) => createExamMut.mutate(v))}
          onBackToChooser={
            lockedCourseId == null
              ? () => setSearchParams({}, { replace: true })
              : undefined
          }
        />
          );
        })()
      )}

      {step >= 1 && examId != null && (
        <div className="card space-y-6">
          <div className="flex flex-col gap-3 border-b border-slate-100 pb-4 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <p className="text-xs font-medium uppercase tracking-wide text-slate-500">Aktiv imtahan</p>
              <h2 className="mt-0.5 text-lg font-semibold text-slate-900">
                №{examId}
                {examQuery.data?.title ? ` — ${examQuery.data.title}` : ""}
              </h2>
            </div>
            {deleteExamConfirm ? (
              <div className="flex flex-wrap items-center gap-2 self-start sm:self-auto">
                <span className="text-sm text-red-800">Silməyə əminsiniz?</span>
                <button
                  type="button"
                  className="rounded-lg bg-red-600 px-3 py-2 text-sm font-medium text-white hover:bg-red-700 disabled:opacity-50"
                  disabled={delExamMut.isPending}
                  onClick={() => delExamMut.mutate(examId)}
                >
                  {delExamMut.isPending ? "Silinir…" : "Bəli, sil"}
                </button>
                <button
                  type="button"
                  className={examSecondaryBtn}
                  onClick={() => setDeleteExamConfirm(false)}
                >
                  Ləğv et
                </button>
              </div>
            ) : (
              <button
                type="button"
                className="self-start rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm font-medium text-red-800 transition hover:bg-red-100 sm:self-auto"
                onClick={() => setDeleteExamConfirm(true)}
              >
                İmtahanı sil
              </button>
            )}
          </div>


          {step === 1 && step1SubSection === "suallar" && !answerKeyOnlyMode && (
            <ExamQuestionsPanel
              mode={questionAddMode}
              onModeChange={setQuestionAddMode}
              canUseBank={canPickFromBank}
              aiOnly={createIntent === "questions"}
              plannedQuestionCount={plannedQuestionCount}
              registeredQuestionCount={registeredQuestionCount}
              onOpenAdvancedKart={
                isOnlineExam
                  ? undefined
                  : () => setStep1SubSection("kart")
              }
              aiPanel={
                <AiQuestionGenerator
                  asModal={false}
                  subjects={bankSubjectsQuery.data ?? []}
                  examId={examId!}
                  startOrderIndex={nextQuestionOrder}
                  onCommitted={async () => {
                    await queryClient.invalidateQueries({ queryKey: ["questions", examId] });
                    await queryClient.invalidateQueries({ queryKey: ["question-bank"] });
                    await queryClient.invalidateQueries({ queryKey: ["exam-readiness", examId] });
                  }}
                />
              }
              bankPanel={
                <ExamQuestionBankPicker
                  questions={bankPickQuery.data ?? []}
                  isLoading={bankPickQuery.isLoading}
                  isError={bankPickQuery.isError}
                  subjects={bankSubjectsQuery.data ?? []}
                  subjectsLoading={bankSubjectsQuery.isLoading}
                  plannedQuestionCount={plannedQuestionCount}
                  registeredQuestionCount={registeredQuestionCount}
                  nextOrderIndex={nextQuestionOrder}
                  isAdding={addBulkFromBankMut.isPending}
                  bulkResult={bulkBankMsg}
                  search={bankStemSearch}
                  subjectFilterId={bankFilterSubjectId}
                  onSearchChange={setBankStemSearch}
                  onSubjectFilterChange={setBankFilterSubjectId}
                  onBulkAdd={(ids) => {
                    setBulkBankMsg(null);
                    addBulkFromBankMut.mutate(ids);
                  }}
                />
              }
              csvPanel={
                <ExamCsvImportZone
                  csvDragActive={csvDragActive}
                  importMsg={importMsg}
                  onDragActive={setCsvDragActive}
                  onFile={async (f) => {
                    if (f && !f.name.toLowerCase().endsWith(".csv")) {
                      setImportMsg("Yalnız .csv faylı qəbul edilir.");
                      return;
                    }
                    await handleQuestionsCsvFile(f);
                  }}
                />
              }
              docxPanel={
                <ExamDocxImportZone
                  dragActive={docxDragActive}
                  importMsg={importMsg}
                  onDragActive={setDocxDragActive}
                  onFile={async (f) => {
                    if (f && !f.name.toLowerCase().endsWith(".docx")) {
                      setImportMsg("Yalnız .docx (Word) faylı qəbul edilir.");
                      return;
                    }
                    await handleQuestionsDocxFile(f);
                  }}
                />
              }
              manualPanel={
                <form
                  className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm"
                  onSubmit={qForm.handleSubmit((v) => addQuestionMut.mutate(v))}
                >
                  <p className="mb-3 text-sm font-medium text-slate-800">Tək sual əlavə et</p>
                  <div className="grid gap-3 sm:grid-cols-12">
                    <label className={`${labelClass} sm:col-span-2`}>
                      Sıra
                      <input
                        className={inputClass}
                        type="number"
                        {...qForm.register("order_index", { valueAsNumber: true })}
                      />
                    </label>
                    <label className={`${labelClass} sm:col-span-3`}>
                      Növ
                      <select className={inputClass} {...qForm.register("qtype")}>
                        <option value="mcq">Çoxtan seçimli</option>
                        <option value="choice_group">Uyğunluq (bəndli)</option>
                        <option value="tf">Doğru / Yanlış</option>
                        <option value="grid_in">Açıq (ədədi grid)</option>
                        <option value="essay">Sərbəst cavab (essay)</option>
                      </select>
                      <p className="mt-1 text-xs text-slate-500">
                        Uyğunluq: kartda 1 2 3 4 sütun × A/B (və ya A–D). Essay: əl ilə qiymətləndirilir.
                      </p>
                    </label>
                    <label className={`${labelClass} sm:col-span-12`}>
                      Sual mətni
                      <Controller
                        control={qForm.control}
                        name="stem"
                        render={({ field }) => (
                          <RichHtmlEditor
                            value={field.value}
                            onChange={field.onChange}
                            placeholder="Word-dən yapışdıra bilərsiniz. Düstur (∑) və şəkil əlavə edin."
                            minHeightClass="min-h-[120px]"
                          />
                        )}
                      />
                    </label>
                    {qtypeWatch === "mcq" ? (
                      <div className="sm:col-span-12 grid gap-3 sm:grid-cols-2">
                        {(
                          [
                            ["choice_a", "A"],
                            ["choice_b", "B"],
                            ["choice_c", "C"],
                            ["choice_d", "D"],
                          ] as const
                        ).map(([name, key]) => (
                          <label key={name} className={labelClass}>
                            <span className="inline-flex items-center gap-2">
                              Variant {key}
                              <input type="radio" value={key} {...qForm.register("correct_key")} />
                              <span className="text-[11px] font-normal text-slate-500">doğru</span>
                            </span>
                            <Controller
                              control={qForm.control}
                              name={name}
                              render={({ field }) => (
                                <RichHtmlEditor
                                  value={field.value || ""}
                                  onChange={field.onChange}
                                  minHeightClass="min-h-[64px]"
                                  placeholder={`Variant ${key}`}
                                />
                              )}
                            />
                          </label>
                        ))}
                      </div>
                    ) : null}
                    {qtypeWatch === "choice_group" ? (
                      <div className="sm:col-span-12 space-y-3 rounded-xl border border-sky-200 bg-sky-50/70 p-3">
                        <p className="text-[13px] text-sky-950">
                          Kartdakı kimi: yuxarıda bəndlər (1 2 3 4), altda hər sütunda A/B… Hər bənd üçün bir hərf seçin
                          (məs. 1→A, 2→B, 3→A, 4→A → <span className="font-mono font-semibold">ABAA</span>).
                        </p>
                        <div className="flex flex-wrap gap-3">
                          <label className={labelClass}>
                            Bənd sayı
                            <input
                              className={inputClass}
                              type="number"
                              min={1}
                              max={12}
                              {...qForm.register("choice_parts", { valueAsNumber: true })}
                            />
                          </label>
                          <label className={labelClass}>
                            Variant (2=A/B, 3=A–C…)
                            <input
                              className={inputClass}
                              type="number"
                              min={2}
                              max={5}
                              {...qForm.register("choice_choices", { valueAsNumber: true })}
                            />
                          </label>
                        </div>
                        <div className="flex flex-wrap gap-3">
                          {Array.from(
                            { length: Math.max(1, Math.min(12, Math.floor(Number(choicePartsWatch) || 4))) },
                            (_, part) => {
                              const parts = Math.max(1, Math.min(12, Math.floor(Number(choicePartsWatch) || 4)));
                              const choices = Math.max(2, Math.min(5, Math.floor(Number(choiceChoicesWatch) || 2)));
                              const marks = choiceMarks(choiceAnswerWatch || "", parts, choices);
                              return (
                                <div key={part} className="flex flex-col items-center gap-1">
                                  <span className="text-[11px] font-semibold text-slate-500">{part + 1}</span>
                                  {"ABCDE".slice(0, choices).split("").map((letter) => {
                                    const on = marks[part] === letter;
                                    return (
                                      <button
                                        key={letter}
                                        type="button"
                                        aria-pressed={on}
                                        className={`flex h-8 w-8 items-center justify-center rounded-full text-[13px] font-bold ${
                                          on ? "bg-[#007aff] text-white" : "bg-white text-[#1d1d1f] ring-1 ring-slate-200"
                                        }`}
                                        onClick={() => {
                                          const chars = marks.split("");
                                          chars[part] = on ? "_" : letter;
                                          const joined = chars.join("");
                                          qForm.setValue(
                                            "choice_answer",
                                            joined.includes("_") && !/[A-E]/.test(joined) ? "" : joined,
                                          );
                                        }}
                                      >
                                        {letter}
                                      </button>
                                    );
                                  })}
                                </div>
                              );
                            },
                          )}
                        </div>
                      </div>
                    ) : null}
                    {qtypeWatch === "essay" ? (
                      <div className="sm:col-span-12 grid gap-3 rounded-xl border border-amber-200 bg-amber-50/60 p-3 sm:grid-cols-12">
                        <p className="sm:col-span-12 text-[13px] text-amber-950">
                          Esse cavabı kartda yazılı zona kimi çıxır; skandan sonra Sonnet OCR + AI yoxlama
                          (nümunə həll varsa) işləyir.
                        </p>
                        <div className="sm:col-span-6">
                          <p className="text-[12px] font-medium text-slate-700">Yazı kartı ölçüsü</p>
                          <div className="mt-1.5 flex flex-wrap gap-1.5">
                            {ESSAY_BOX_SIZES.map((s) => {
                              const active = Number(qForm.watch("essay_max_lines")) === s.lines;
                              return (
                                <button
                                  key={s.id}
                                  type="button"
                                  className={`rounded-lg px-2.5 py-1.5 text-left text-[12px] font-semibold ring-1 transition ${
                                    active
                                      ? "bg-amber-600 text-white ring-amber-700"
                                      : "bg-white text-slate-800 ring-slate-200 hover:bg-amber-50"
                                  }`}
                                  onClick={() => qForm.setValue("essay_max_lines", s.lines, { shouldDirty: true })}
                                >
                                  <span className="block">{s.label}</span>
                                  <span className={`block text-[10px] font-normal ${active ? "text-amber-100" : "text-slate-500"}`}>
                                    {s.lines} sətir · {s.hint}
                                  </span>
                                </button>
                              );
                            })}
                          </div>
                          <label className={`${labelClass} mt-2 max-w-[9rem]`}>
                            Dəqiq sətir
                            <input
                              className={inputClass}
                              type="number"
                              min={1}
                              max={40}
                              {...qForm.register("essay_max_lines", { valueAsNumber: true })}
                            />
                          </label>
                        </div>
                        <label className={`${labelClass} sm:col-span-3`}>
                          Söz limiti
                          <input
                            className={inputClass}
                            type="number"
                            min={0}
                            max={5000}
                            {...qForm.register("essay_max_words", { valueAsNumber: true })}
                          />
                          <span className="mt-1 text-[11px] font-normal text-slate-500">0 = limitsiz; AI limit aşımını nəzərə alır</span>
                        </label>
                        <label className={`${labelClass} sm:col-span-12`}>
                          Rubrika (qiymətləndirmə meyarları)
                          <textarea
                            className={`${inputClass} min-h-[72px]`}
                            placeholder="Məs: əsas fikir 2xal, nümunə 1xal, dil 1xal…"
                            {...qForm.register("essay_rubric")}
                          />
                        </label>
                        <label className={`${labelClass} sm:col-span-12`}>
                          Nümunə həll (AI üçün)
                          <textarea
                            className={`${inputClass} min-h-[88px]`}
                            placeholder="Gözlənilən cavab / model həll — AI bununla tutuşdurur"
                            {...qForm.register("essay_model_answer")}
                          />
                        </label>
                      </div>
                    ) : null}
                    <label className={`${labelClass} sm:col-span-2`}>
                      Xal
                      <input className={inputClass} type="number" {...qForm.register("points", { valueAsNumber: true })} />
                    </label>
                    <label className={`${labelClass} sm:col-span-6`}>
                      Fənn
                      <select className={inputClass} disabled={bankSubjectsQuery.isLoading} {...qForm.register("subject_id")}>
                        <option value="">— seçilməyə bilər —</option>
                        {(bankSubjectsQuery.data ?? []).map((s) => (
                          <option key={s.id} value={String(s.id)}>
                            {s.name}
                            {s.short_code ? ` (${s.short_code})` : ""}
                          </option>
                        ))}
                      </select>
                    </label>
                    <label className={`${labelClass} sm:col-span-6`}>
                      Çətinlik
                      <select className={inputClass} {...qForm.register("difficulty")}>
                        <option value="">—</option>
                        <option value="easy">Asan</option>
                        <option value="medium">Orta</option>
                        <option value="hard">Çətin</option>
                      </select>
                    </label>
                  </div>
                  <button
                    type="submit"
                    disabled={addQuestionMut.isPending}
                    className={`${examPrimaryBtn} mt-4`}
                  >
                    {addQuestionMut.isPending ? "Əlavə olunur…" : "Sualı əlavə et"}
                  </button>
                </form>
              }
              listPanel={
                <>
                  {questionsQuery.isLoading && <p className="text-sm text-slate-500">Suallar yüklənir…</p>}
                  {!questionsQuery.isLoading && (questionsQuery.data ?? []).length > 0 && (
                    <div className="overflow-hidden rounded-xl border border-slate-200">
                      <table className="w-full text-left text-sm">
                        <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wide text-slate-500">
                          <tr>
                            <th className="px-4 py-3">№</th>
                            <th className="px-4 py-3">Mətn</th>
                            <th className="px-4 py-3">Növ</th>
                            <th className="px-4 py-3">Fənn</th>
                            <th className="px-4 py-3">Xal</th>
                            <th className="px-4 py-3 text-right">Əməl</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-slate-100 bg-white">
                          {(questionsQuery.data ?? []).map((q) => (
                            <tr key={q.id} className="hover:bg-slate-50/80">
                              <td className="whitespace-nowrap px-4 py-3 font-medium text-slate-900">{q.order_index}</td>
                              <td className="max-w-md px-4 py-3 text-slate-700">
                                {plainTextFromHtml(q.stem || "").trim() ? (
                                  plainTextFromHtml(q.stem || "").slice(0, 120) +
                                  (plainTextFromHtml(q.stem || "").length > 120 ? "…" : "")
                                ) : (
                                  <span className="text-slate-400">— boş</span>
                                )}
                              </td>
                              <td className="whitespace-nowrap px-4 py-3 text-slate-600">{qtypeLabel(q.qtype)}</td>
                              <td className="whitespace-nowrap px-4 py-3 text-slate-600">
                                {q.subject_short_code?.trim() || q.subject_name?.trim() || "—"}
                              </td>
                              <td className="whitespace-nowrap px-4 py-3 text-slate-600">{q.points}</td>
                              <td className="px-4 py-3 text-right">
                                <div className="flex justify-end gap-3">
                                  <button
                                    type="button"
                                    className="text-sm font-medium text-indigo-600 hover:text-indigo-800"
                                    onClick={() => setEditingQuestion(q)}
                                  >
                                    Redaktə
                                  </button>
                                  <button
                                    type="button"
                                    className="text-sm font-medium text-red-600 hover:text-red-800"
                                    onClick={() => delQuestionMut.mutate(q.id)}
                                  >
                                    Sil
                                  </button>
                                </div>
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  )}
                  {!questionsQuery.isLoading && (questionsQuery.data ?? []).length === 0 && (
                    <p className="rounded-lg border border-dashed border-slate-200 bg-slate-50 px-4 py-8 text-center text-sm text-slate-600">
                      Hələ sual yoxdur. Yuxarıdan sual bazası, CSV və ya tək sual ilə əlavə edin.
                    </p>
                  )}
                </>
              }
            />
          )}

          {step === 1 && step1SubSection === "kitabca" && (
            <div className="space-y-6">
              {examId != null ? (
                <ExamBookletUploadCard
                  examId={examId}
                  uploaded={Boolean(examQuery.data?.external_booklet_object_key)}
                  hint="PDF-i buraya atın və ya seçin."
                  onChanged={() => queryClient.invalidateQueries({ queryKey: ["exam", examId] })}
                />
              ) : null}
              {answerKeyOnlyMode ? null : (
              <div className="rounded-xl border border-[#c0176a]/25 bg-[#fde8f3]/30 p-4">
                <h4 className="text-sm font-semibold text-[#9b1257]">Sual kitabçası (DİM standartı)</h4>
                <p className="mt-1 text-xs text-slate-700">
                  Process magenta başlıq, fiducial marker, variant kodu (A–D), QR, rəsmi təlimatlar — cavab kartı ilə
                  eyni vizual dil. Sektor və təşkilatçı dövlət səviyyəli imtahanlar üçün.
                </p>
                <div className="mt-3 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                  <label className={labelClass}>
                    Təşkilatçı
                    <input
                      className={inputClass}
                      value={bookletOrganiser}
                      onChange={(e) => setBookletOrganiser(e.target.value)}
                      placeholder="Dövlət İmtahan Mərkəzi"
                    />
                  </label>
                  <label className={labelClass}>
                    Sektor / sahə
                    <input
                      className={inputClass}
                      value={bookletSector}
                      onChange={(e) => setBookletSector(e.target.value)}
                      placeholder="Təhsil, həkimlik, dövlət qulluğu…"
                    />
                  </label>
                  <label className={labelClass}>
                    Müəssisə
                    <input
                      className={inputClass}
                      value={institution}
                      onChange={(e) => setInstitution(e.target.value)}
                    />
                  </label>
                  <label className={labelClass}>
                    İmtahan kodu
                    <input
                      className={inputClass}
                      value={examCode}
                      onChange={(e) => setExamCode(e.target.value)}
                      placeholder={examId != null ? `IMT-${examId}` : "IMT-…"}
                    />
                  </label>
                  <label className={labelClass}>
                    Variant (endirmə)
                    <select className={inputClass} value={bookletVariant} onChange={(e) => setBookletVariant(e.target.value)}>
                      {(bookletVariants.length > 0 ? bookletVariants : [...DEFAULT_BOOKLET_VARIANTS]).map((v) => (
                        <option key={v} value={v}>
                          {v}
                        </option>
                      ))}
                    </select>
                  </label>
                  <label className={labelClass}>
                    Sütun sayı
                    <select
                      className={inputClass}
                      value={bookletColumns}
                      onChange={(e) => setBookletColumns(Number(e.target.value) === 2 ? 2 : 1)}
                    >
                      <option value={1}>1 sütun</option>
                      <option value={2}>2 sütun</option>
                    </select>
                  </label>
                  <label className={labelClass}>
                    Müddət (dəqiqə)
                    <input
                      className={inputClass}
                      type="number"
                      min={1}
                      max={600}
                      value={bookletDurationMinutes}
                      onChange={(e) =>
                        setBookletDurationMinutes(e.target.value === "" ? "" : Number(e.target.value))
                      }
                      placeholder="Məs: 90"
                    />
                  </label>
                  <label className={`${labelClass} sm:col-span-2`}>
                    Aktiv variantlar (cavab kartı ilə uyğun)
                    <input
                      className={inputClass}
                      value={bookletVariants.join(", ")}
                      onChange={(e) =>
                        setBookletVariants(
                          e.target.value
                            .split(/[,;\s]+/)
                            .map((x) => x.trim().toUpperCase())
                            .filter(Boolean),
                        )
                      }
                      onBlur={() => {
                        void persistBookletVariants(
                          bookletVariants.length > 0 ? bookletVariants : ["A"],
                        );
                      }}
                      placeholder="A  və ya  A, B, C, D"
                    />
                  </label>
                  <label className={labelClass}>
                    Seriya
                    <input className={inputClass} value={bookletSeries} onChange={(e) => setBookletSeries(e.target.value)} />
                  </label>
                  <label className={labelClass}>
                    Qeyd 1
                    <input className={inputClass} value={coverLine1} onChange={(e) => setCoverLine1(e.target.value)} />
                  </label>
                  <label className={labelClass}>
                    Qeyd 2
                    <input className={inputClass} value={coverLine2} onChange={(e) => setCoverLine2(e.target.value)} />
                  </label>
                </div>
                <p className="mt-2 text-[11px] text-slate-500">
                  Kitabça parametrləri «Bal / fənn» saxlananda yadda saxlanır. Variant hərfi cavab kartındakı variant
                  sahəsi ilə eyni olmalıdır.
                </p>
                <div className="mt-3 flex flex-wrap gap-2">
                  <button
                    type="button"
                    className="rounded-lg border border-[#c0176a]/30 bg-white px-3 py-2 text-sm font-medium text-[#9b1257] hover:bg-[#fde8f3] disabled:opacity-40"
                    disabled={examId == null}
                    onClick={() =>
                      examId != null &&
                      downloadExamBookletCover(examId, {
                        institution: institution.trim(),
                        subtitle: examQuery.data?.description ?? "",
                        line1: coverLine1.trim(),
                        line2: coverLine2.trim(),
                        exam_code: examCode.trim() || undefined,
                        variant: bookletVariant,
                        duration_minutes:
                          typeof bookletDurationMinutes === "number" ? bookletDurationMinutes : undefined,
                        course_id: examQuery.data?.course_id ?? undefined,
                      })
                    }
                  >
                    Üz qapağı (DİM PDF)
                  </button>
                  <button
                    type="button"
                    className="rounded-lg border border-indigo-200 bg-indigo-50 px-3 py-2 text-sm font-semibold text-indigo-800 hover:bg-indigo-100 disabled:opacity-40"
                    disabled={examId == null || !bookletDownloadReady || bookletPreviewBusy}
                    onClick={async () => {
                      if (examId == null || !bookletDownloadReady) return;
                      setBookletPreviewBusy(true);
                      try {
                        const path = questionBookletPreviewPath(examId, {
                          cover_institution: institution.trim(),
                          cover_subtitle: examQuery.data?.description ?? "",
                          cover_line1: coverLine1.trim(),
                          cover_line2: coverLine2.trim(),
                          exam_code: examCode.trim() || undefined,
                          variant: bookletVariant,
                          duration_minutes:
                            typeof bookletDurationMinutes === "number" ? bookletDurationMinutes : undefined,
                          columns: bookletColumns,
                          shuffle_questions: true,
                          shuffle_choices: true,
                        });
                        const res = await api.get(path, { responseType: "text" });
                        setBookletPreviewHtml(String(res.data ?? ""));
                      } catch (e) {
                        window.alert(e instanceof Error ? e.message : "Preview yüklənmədi");
                      } finally {
                        setBookletPreviewBusy(false);
                      }
                    }}
                  >
                    {bookletPreviewBusy ? "Preview…" : "Canlı preview (HTML)"}
                  </button>
                  <button
                    type="button"
                    className="rounded-lg bg-[#c0176a] px-3 py-2 text-sm font-semibold text-white hover:bg-[#9b1257] disabled:opacity-40"
                    disabled={examId == null || !bookletDownloadReady}
                    title={
                      !bookletDownloadReady
                        ? `Sual kitabçası üçün ən azı ${plannedQuestionCount} qeydiyyatlı sual lazımdır (hazırda ${registeredQuestionCount})`
                        : undefined
                    }
                    onClick={() =>
                      examId != null &&
                      bookletDownloadReady &&
                      downloadExamQuestionBooklet(examId, {
                        cover_institution: institution.trim(),
                        cover_subtitle: examQuery.data?.description ?? "",
                        cover_line1: coverLine1.trim(),
                        cover_line2: coverLine2.trim(),
                        exam_code: examCode.trim() || undefined,
                        variant: bookletVariant,
                        duration_minutes:
                          typeof bookletDurationMinutes === "number" ? bookletDurationMinutes : undefined,
                        columns: bookletColumns,
                        shuffle_questions: true,
                        shuffle_choices: true,
                        engine: "auto",
                      })
                    }
                  >
                    Tam kitabça (enterprise PDF)
                  </button>
                  <button
                    type="button"
                    className="rounded-lg border border-[#c0176a]/40 bg-white px-3 py-2 text-sm font-medium text-[#9b1257] hover:bg-[#fde8f3] disabled:opacity-40"
                    disabled={examId == null || !bookletDownloadReady}
                    title={
                      !bookletDownloadReady
                        ? `Sual kitabçası üçün ən azı ${plannedQuestionCount} qeydiyyatlı sual lazımdır (hazırda ${registeredQuestionCount})`
                        : undefined
                    }
                    onClick={() =>
                      examId != null &&
                      bookletDownloadReady &&
                      downloadExamQuestionBookletDocx(examId, {
                        cover_institution: institution.trim(),
                        cover_subtitle: examQuery.data?.description ?? "",
                        cover_line1: coverLine1.trim(),
                        cover_line2: coverLine2.trim(),
                        exam_code: examCode.trim() || undefined,
                        variant: bookletVariant,
                        duration_minutes:
                          typeof bookletDurationMinutes === "number" ? bookletDurationMinutes : undefined,
                      })
                    }
                  >
                    Word (.docx)
                  </button>
                </div>
                {bookletPreviewHtml ? (
                  <div className="mt-4 overflow-hidden rounded-xl border border-slate-200 bg-white">
                    <div className="flex items-center justify-between border-b border-slate-100 px-3 py-2">
                      <p className="text-xs font-semibold text-slate-700">
                        Preview · variant {bookletVariant} · {bookletColumns} sütun
                      </p>
                      <button
                        type="button"
                        className="text-xs font-medium text-slate-500 hover:text-slate-800"
                        onClick={() => setBookletPreviewHtml(null)}
                      >
                        Bağla
                      </button>
                    </div>
                    <iframe
                      title="Sual kitabçası preview"
                      className="h-[70vh] w-full bg-white"
                      srcDoc={bookletPreviewHtml}
                      sandbox="allow-scripts allow-same-origin"
                    />
                  </div>
                ) : null}
              </div>
              )}
            </div>
          )}

          {editingQuestion && examId != null ? (
            <ExamQuestionEditor
              examId={examId}
              question={editingQuestion}
              onClose={() => setEditingQuestion(null)}
              onSaved={() => {
                void queryClient.invalidateQueries({ queryKey: ["questions", examId] });
              }}
            />
          ) : null}

          {step === 1 && !cavablarStepsOnly && (
            <div className="flex flex-col gap-2 border-t border-slate-100 pt-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <p className="text-sm text-slate-600">
                  Planlı sual sayı: <strong className="text-slate-900">{plannedQuestionCount}</strong>
                  {orderedQuestions.length > 0 && (
                    <span className="text-slate-500">
                      {" "}
                      · DB sətirləri: {orderedQuestions.length}
                    </span>
                  )}
                </p>
              </div>
              {!canGoToAnswerKey && answerKeyBlockedReason ? (
                <p className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-900">
                  {answerKeyBlockedReason}
                </p>
              ) : null}
            </div>
          )}

          {step === 2 && (
            <div className="space-y-5">
              {examId != null && isOnlineExam ? (
                <OnlineBookletImportCard
                  examId={examId}
                  questionCount={plannedQuestionCount}
                  onImported={async () => {
                    await queryClient.invalidateQueries({ queryKey: ["questions", examId] });
                    await readinessQuery.refetch();
                  }}
                />
              ) : null}
              {examId != null && !isOnlineExam ? (
                <ExamBookletUploadCard
                  examId={examId}
                  uploaded={Boolean(examQuery.data?.external_booklet_object_key)}
                  hint={
                    cavablarMode
                      ? `${examQuery.data?.title ?? "Bu imtahan"} üçün PDF yükləyin. Növ və sinfi yuxarıdan dəyişin.`
                      : "PDF-i buraya atın. Cavab açarı aşağıdadır."
                  }
                  onChanged={() => {
                    void queryClient.invalidateQueries({ queryKey: ["exam", examId] });
                    if (sessionIdForBanner != null) {
                      void queryClient.invalidateQueries({ queryKey: ["exam-session", sessionIdForBanner] });
                    }
                  }}
                />
              ) : null}
              <div>
                <h3 className="text-[22px] font-semibold tracking-tight text-[#1d1d1f]">
                  Cavab açarı
                </h3>
                <p className="mt-1 text-[15px] text-[#6e6e73]">
                  {plannedQuestionCount} sual
                  {answerKeyOnlyMode
                    ? ` · ${answerKeyVariants.join(", ")}`
                    : ` · ${examQuery.data?.options_per_question ?? 4} bənd`}
                  {cavablarMode ? " · növə görə avtomatik format" : ""}
                </p>

                {cavablarMode &&
                (examQuery.data?.exam_category || "").toLowerCase() === "blok" ? (
                  <div className="mt-4 space-y-2">
                    <BlokQebulByGrade
                      grades={
                        examQuery.data?.grade_level != null
                          ? [8, 9, 10, 11].includes(examQuery.data.grade_level)
                            ? [8, 9, 10, 11]
                            : [examQuery.data.grade_level]
                          : [8, 9, 10, 11]
                      }
                      value={qebulByGrade}
                      disabled={saveGradingMut.isPending}
                      onChange={setQebulByGrade}
                    />
                    <button
                      type="button"
                      className="inline-flex min-h-9 items-center rounded-[10px] bg-[#007aff] px-3 text-[13px] font-semibold text-white disabled:opacity-40"
                      disabled={saveGradingMut.isPending || examId == null}
                      onClick={() => {
                        setGradingSaveError(null);
                        saveGradingMut.mutate(undefined, {
                          onError: (e) =>
                            setGradingSaveError(e instanceof Error ? e.message : "Saxlama xətası"),
                        });
                      }}
                    >
                      {saveGradingMut.isPending ? "Saxlanır…" : "Qəbul seçimini saxla"}
                    </button>
                  </div>
                ) : null}

                {!isOnlineExam && !cavablarMode ? (
                  <div className="mt-4 rounded-[14px] bg-[#f2f2f7]/80 px-3.5 py-3 ring-1 ring-slate-200/70">
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <div>
                        <p className="text-[11px] font-semibold uppercase tracking-wide text-[#6e6e73]">
                          Fənnlər
                        </p>
                        <p className="mt-1 text-[12px] text-[#6e6e73]">
                          Fənn, sual aralığı və tip — bütün imtahanlarda eyni qaydada dəyişilir. Ətraflı
                          paneli «Fənn» addımındadır.
                        </p>
                      </div>
                      <button
                        type="button"
                        className="inline-flex min-h-9 shrink-0 items-center rounded-[10px] bg-[#007aff] px-3 text-[13px] font-semibold text-white disabled:opacity-40"
                        disabled={saveGradingMut.isPending}
                        onClick={() => {
                          setGradingSaveError(null);
                          saveGradingMut.mutate(undefined, {
                            onError: (e) =>
                              setGradingSaveError(e instanceof Error ? e.message : "Saxlama xətası"),
                          });
                        }}
                      >
                        {saveGradingMut.isPending ? "Saxlanır…" : "Fənləri saxla"}
                      </button>
                    </div>
                    {(bankSubjectsQuery.data ?? []).length > 0 ? (
                      <div className="mt-2 flex flex-wrap gap-1.5">
                        {(bankSubjectsQuery.data ?? []).map((s) => {
                          const code = (s.short_code || slugSubjectCode(s.name)).trim();
                          const on = gradingSubjectRows.some((r) => r.code.trim() === code);
                          return (
                            <button
                              key={`ak-sub-${s.id}`}
                              type="button"
                              disabled={on || !code}
                              className={`rounded-lg px-2 py-1 text-[11px] font-semibold ring-1 ${
                                on
                                  ? "bg-emerald-50 text-emerald-800 ring-emerald-200"
                                  : "bg-white text-slate-800 ring-slate-200 hover:bg-white"
                              } disabled:opacity-50`}
                              onClick={() => addGradingSubjectFromOption({ code, title: s.name })}
                            >
                              {on ? "✓ " : "+ "}
                              {s.name}
                            </button>
                          );
                        })}
                      </div>
                    ) : null}
                    <ul className="mt-2 space-y-1.5">
                      {gradingSubjectRows.length === 0 ? (
                        <li className="text-[12px] text-[#8e8e93]">
                          Fənn yoxdur — yuxarıdan seçin və ya «+ özün yaz».
                        </li>
                      ) : (
                        gradingSubjectRows.map((row, idx) => (
                          <li
                            key={`ak-fenn-${idx}`}
                            className="flex flex-wrap items-end gap-2 rounded-[10px] bg-white px-2 py-1.5"
                          >
                            <ExamSubjectCodeSelect
                              className="min-w-[140px] flex-1"
                              labelClassName="block text-[11px] font-medium text-[#6e6e73]"
                              inputClassName="mt-0.5 w-full rounded-md bg-[#f2f2f7] px-2 py-1 text-[13px] text-[#1d1d1f] outline-none focus:ring-2 focus:ring-[#007aff]/30"
                              label="Fənn"
                              value={row.code}
                              options={examSubjectOptions}
                              allowEmpty={false}
                              onChange={(code) => {
                                const hit = examSubjectOptions.find((o) => o.code === code);
                                setGradingSubjectRows((rs) =>
                                  rs.map((r, i) =>
                                    i === idx
                                      ? {
                                          ...r,
                                          code,
                                          title:
                                            hit?.title && (!r.title.trim() || r.title === r.code)
                                              ? hit.title
                                              : r.title || hit?.title || code,
                                        }
                                      : r,
                                  ),
                                );
                              }}
                            />
                            <label className="min-w-[120px] flex-[2] text-[11px] font-medium text-[#6e6e73]">
                              Ad
                              {row.is_extra ? (
                                <span className="ml-1 font-semibold text-amber-700">əlavə</span>
                              ) : null}
                              <input
                                className="mt-0.5 w-full rounded-md bg-[#f2f2f7] px-2 py-1 text-[13px] text-[#1d1d1f] outline-none focus:ring-2 focus:ring-[#007aff]/30"
                                value={row.title}
                                onChange={(e) => {
                                  const v = e.target.value;
                                  setGradingSubjectRows((rs) =>
                                    rs.map((r, i) => (i === idx ? { ...r, title: v } : r)),
                                  );
                                }}
                              />
                            </label>
                            <button
                              type="button"
                              className="px-1 pb-1 text-[12px] text-rose-700"
                              onClick={() => setGradingSubjectRows((rs) => rs.filter((_, i) => i !== idx))}
                            >
                              Sil
                            </button>
                          </li>
                        ))
                      )}
                    </ul>
                    <button
                      type="button"
                      className="mt-2 text-[12px] font-medium text-[#007aff]"
                      onClick={() =>
                        setGradingSubjectRows((rs) => [...rs, emptyGradingSubject(rs.length + 1)])
                      }
                    >
                      + Fənn əlavə et (özün yaz)
                    </button>
                    <div className="mt-3 border-t border-slate-200/70 pt-3">
                      <p className="text-[11px] font-semibold uppercase tracking-wide text-[#6e6e73]">
                        Sual blokları (aralıqlar)
                      </p>
                      <p className="mt-1 text-[12px] text-[#6e6e73]">
                        Başlanğıc–son sualı dəyişin; fənn kodunu seçin. Boşdursa «+ Blok» ilə əlavə edin.
                      </p>
                      <ul className="mt-1.5 space-y-1.5">
                        {gradingBlockRows.length === 0 ? (
                          <li className="text-[12px] text-[#8e8e93]">Hələ blok yoxdur.</li>
                        ) : (
                          gradingBlockRows.map((row, idx) => (
                            <li
                              key={`ak-blk-${idx}`}
                              className="flex flex-wrap items-end gap-2 rounded-[10px] bg-white px-2 py-1.5"
                            >
                              <ExamSubjectCodeSelect
                                className="min-w-[140px] flex-1"
                                labelClassName="block text-[11px] font-medium text-[#6e6e73]"
                                inputClassName="mt-0.5 w-full rounded-md bg-[#f2f2f7] px-2 py-1 text-[13px] text-[#1d1d1f] outline-none focus:ring-2 focus:ring-[#007aff]/30"
                                label="Fənn"
                                value={row.subject_code}
                                options={gradingSubjectRows
                                  .map((r) => ({
                                    code: r.code.trim(),
                                    title: r.title.trim() || r.code.trim(),
                                  }))
                                  .filter((o) => o.code)}
                                onChange={(code) =>
                                  setGradingBlockRows((rs) =>
                                    rs.map((r, i) => (i === idx ? { ...r, subject_code: code } : r)),
                                  )
                                }
                              />
                              <label className="w-20 text-[11px] font-medium text-[#6e6e73]">
                                Başlanğıc
                                <input
                                  className="mt-0.5 w-full rounded-md bg-[#f2f2f7] px-2 py-1 font-mono text-[12px] text-[#1d1d1f] outline-none focus:ring-2 focus:ring-[#007aff]/30"
                                  type="number"
                                  min={1}
                                  value={row.from_q}
                                  onChange={(e) => {
                                    const v = Number(e.target.value);
                                    setGradingBlockRows((rs) =>
                                      rs.map((r, i) =>
                                        i === idx ? { ...r, from_q: Number.isFinite(v) ? v : 1 } : r,
                                      ),
                                    );
                                  }}
                                />
                              </label>
                              <label className="w-20 text-[11px] font-medium text-[#6e6e73]">
                                Son
                                <input
                                  className="mt-0.5 w-full rounded-md bg-[#f2f2f7] px-2 py-1 font-mono text-[12px] text-[#1d1d1f] outline-none focus:ring-2 focus:ring-[#007aff]/30"
                                  type="number"
                                  min={1}
                                  value={row.to_q}
                                  onChange={(e) => {
                                    const v = Number(e.target.value);
                                    setGradingBlockRows((rs) =>
                                      rs.map((r, i) =>
                                        i === idx ? { ...r, to_q: Number.isFinite(v) ? v : 1 } : r,
                                      ),
                                    );
                                  }}
                                />
                              </label>
                              <button
                                type="button"
                                className="px-1 pb-1 text-[12px] text-rose-700"
                                onClick={() => setGradingBlockRows((rs) => rs.filter((_, i) => i !== idx))}
                              >
                                Sil
                              </button>
                            </li>
                          ))
                        )}
                      </ul>
                      <button
                        type="button"
                        className="mt-2 text-[12px] font-medium text-[#007aff]"
                        onClick={() =>
                          setGradingBlockRows((rs) => [...rs, { subject_code: "", from_q: 1, to_q: 1 }])
                        }
                      >
                        + Blok əlavə et
                      </button>
                    </div>
                    {gradingSaveError ? (
                      <p className="mt-2 text-[12px] text-rose-700">{gradingSaveError}</p>
                    ) : null}
                  </div>
                ) : null}

                {!isOnlineExam && !cavablarMode ? (
                  <div className="mt-4">
                    <QuestionKindList
                      runs={kindRunRows}
                      questionCount={
                        plannedQuestionCount ||
                        kindRunRows.reduce((max, row) => Math.max(max, row.to_q), 0)
                      }
                      onChange={setKindRunRows}
                      savePending={saveGradingMut.isPending}
                      onSave={() => {
                        setGradingSaveError(null);
                        saveGradingMut.mutate(undefined, {
                          onError: (e) =>
                            setGradingSaveError(e instanceof Error ? e.message : "Saxlama xətası"),
                        });
                      }}
                    />
                    {gradingSaveError ? (
                      <p className="mt-2 text-[12px] text-rose-700">{gradingSaveError}</p>
                    ) : null}
                  </div>
                ) : null}

                {cavablarMode && examId != null ? (
                  <div className="mt-4">
                    <button
                      type="button"
                      className="inline-flex min-h-9 items-center rounded-[10px] bg-[#34c759] px-3 text-[13px] font-semibold text-white disabled:opacity-40"
                      onClick={async () => {
                        try {
                          await applyDimExamPreset(examId);
                          await queryClient.invalidateQueries({ queryKey: ["exam", examId] });
                          const existing = await getAnswerKey(examId, answerKeyVariant, blokAnswerScope);
                          if (existing.length) {
                            setAnswerRows(
                              [...existing].sort((a, b) => a.question_number - b.question_number),
                            );
                          }
                          await readinessQuery.refetch();
                          setImportMsg("Növə görə açar tətbiq olundu");
                        } catch (e) {
                          setImportMsg(
                            e instanceof Error ? e.message : "Avtomatik açar alınmadı",
                          );
                        }
                      }}
                    >
                      Növə görə avtomatik açar
                    </button>
                  </div>
                ) : null}

                {(answerKeyOnlyMode || cavablarMode) &&
                (examQuery.data?.exam_category || "").toLowerCase() === "blok" ? (
                  <div className="mt-4 space-y-2">
                    <p className="text-[13px] font-medium text-[#6e6e73]">Cavab siyahısı</p>
                    <p className="text-[12px] text-[#8e8e93]">Hər blok və alt blokun öz cavabı var.</p>
                    <div className="flex flex-wrap gap-2" role="group" aria-label="Blok cavab siyahısı">
                      {BLOK_ANSWER_SCOPES.map((scope) => {
                        const on = answerKeyScope === scope.id;
                        return (
                          <button
                            key={scope.id}
                            type="button"
                            className={`min-h-9 rounded-[10px] px-3 text-[13px] font-semibold ${
                              on ? "bg-[#007aff] text-white" : "bg-[#f2f2f7] text-[#1d1d1f]"
                            }`}
                            onClick={() => setAnswerKeyScope(scope.id)}
                          >
                            {scope.label}
                          </button>
                        );
                      })}
                    </div>
                  </div>
                ) : null}

                {answerKeyOnlyMode || cavablarMode ? (
                  <div className="mt-4 space-y-2">
                    <p className="text-[13px] font-medium text-[#6e6e73]">Variantlar</p>
                    <p className="text-[12px] text-[#8e8e93]">İşarələyərək seçin (ən azı biri).</p>
                    <div className="flex flex-wrap gap-2" role="group" aria-label="Variantlar">
                      {BOOKLET_VARIANT_LETTERS.map((letter) => {
                        const on = answerKeyVariants.includes(letter);
                        return (
                          <label
                            key={letter}
                            className={`inline-flex min-h-9 cursor-pointer items-center gap-2 rounded-[10px] px-3 text-[14px] font-semibold ring-1 transition ${
                              on
                                ? "bg-white text-[#1d1d1f] ring-[#007aff]/40"
                                : "bg-[#e8e8ed] text-[#6e6e73] ring-transparent"
                            }`}
                          >
                            <input
                              type="checkbox"
                              checked={on}
                              disabled={bookletVariantsSaving || examId == null}
                              onChange={() => {
                                const next = on
                                  ? answerKeyVariants.filter((v) => v !== letter)
                                  : [...answerKeyVariants, letter].sort();
                                void persistBookletVariants(next.length ? next : [letter]);
                              }}
                            />
                            {letter}
                          </label>
                        );
                      })}
                    </div>
                  </div>
                ) : null}

                <div className="mt-4 flex flex-wrap items-center gap-2">
                  <button
                    type="button"
                    className={examSecondaryBtn}
                    disabled={examId == null || bookletVariantsSaving}
                    onClick={async () => {
                      if (examId == null) return;
                      try {
                        if (answerKeyOnlyMode) {
                          await persistBookletVariants(answerKeyVariants);
                        }
                        await downloadAnswerKeyTemplate(examId);
                        setImportMsg(
                          answerKeyVariants.length > 1
                            ? `Şablon · ${answerKeyVariants.join(", ")}`
                            : "Şablon endirildi",
                        );
                      } catch {
                        setImportMsg("Şablon endirilmədi");
                      }
                    }}
                  >
                    Excel endir
                  </button>
                  <label
                    className={`cursor-pointer ${examSecondaryBtn} ${examId == null ? "pointer-events-none opacity-40" : ""}`}
                  >
                    Excel yüklə
                    <input
                      type="file"
                      accept=".xlsx,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                      className="hidden"
                      disabled={examId == null}
                      onChange={async (e) => {
                        const f = e.target.files?.[0];
                        e.target.value = "";
                        if (!f || examId == null) return;
                        try {
                          const r = await importAnswerKeyExcel(examId, f);
                          const existing = await getAnswerKey(examId, answerKeyVariant, blokAnswerScope);
                          setAnswerRows(
                            [...existing].sort((a, b) => a.question_number - b.question_number),
                          );
                          const ready = await readinessQuery.refetch();
                          const keyOk = Boolean(
                            r.answer_key_complete ??
                              ready.data?.steps.find((s) => s.id === "answer_key")?.complete,
                          );
                          if (r.errors?.length) {
                            setImportMsg(r.errors.slice(0, 2).join(" · "));
                          } else {
                            setImportMsg(
                              keyOk
                                ? `${r.saved} sətir · hazır`
                                : `${r.saved} sətir · natamam`,
                            );
                          }
                        } catch (err: unknown) {
                          const detail =
                            err && typeof err === "object" && "response" in err
                              ? String(
                                  (err as { response?: { data?: { detail?: string } } }).response
                                    ?.data?.detail ?? "",
                                )
                              : "";
                          setImportMsg(detail || "İdxal alınmadı");
                        }
                      }}
                    />
                  </label>
                  {sessionIdForBanner != null ? (
                    <>
                      <button
                        type="button"
                        className={examSecondaryBtn}
                        onClick={async () => {
                          try {
                            await downloadSessionAnswerKeyTemplate(sessionIdForBanner);
                            setImportMsg("Toplu şablon");
                          } catch {
                            setImportMsg("Toplu şablon alınmadı");
                          }
                        }}
                      >
                        Toplu Excel
                      </button>
                      <label className={`cursor-pointer ${examSecondaryBtn}`}>
                        Toplu yüklə
                        <input
                          type="file"
                          accept=".xlsx,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                          className="hidden"
                          onChange={async (e) => {
                            const f = e.target.files?.[0];
                            e.target.value = "";
                            if (!f || sessionIdForBanner == null) return;
                            try {
                              const r = await importSessionAnswerKeyExcel(sessionIdForBanner, f);
                              if (examId != null) {
                                const existing = await getAnswerKey(examId, answerKeyVariant, blokAnswerScope);
                                setAnswerRows(
                                  [...existing].sort(
                                    (a, b) => a.question_number - b.question_number,
                                  ),
                                );
                              }
                              const n =
                                r.results?.reduce((s, x) => s + (x.saved || 0), 0) ?? 0;
                              setImportMsg(`Toplu · ${n} sətir`);
                              await readinessQuery.refetch();
                            } catch (err: unknown) {
                              const detail =
                                err && typeof err === "object" && "response" in err
                                  ? String(
                                      (err as { response?: { data?: { detail?: string } } })
                                        .response?.data?.detail ?? "",
                                    )
                                  : "";
                              setImportMsg(detail || "Toplu idxal alınmadı");
                            }
                          }}
                        />
                      </label>
                    </>
                  ) : null}
                  {importMsg ? (
                    <span className="text-[13px] font-medium text-[#6e6e73]">{importMsg}</span>
                  ) : null}
                </div>

                {plannedQuestionCount > 0 ? (
                  <div className="mt-4 space-y-3 rounded-2xl bg-white p-4 shadow-sm ring-1 ring-slate-200/70">
                    <div className="flex flex-wrap items-center justify-between gap-3">
                      <div className="min-w-0">
                        <p className="text-[15px] font-semibold text-[#1d1d1f]">
                          {answerKeyVariants.length > 1
                            ? `Variant ${answerKeyVariant}`
                            : "Cavablar"}
                        </p>
                        <p className="mt-0.5 text-[13px] text-[#8e8e93]">
                          {answerRows.filter((r) => answerRowFilled(r)).length}/
                          {plannedQuestionCount} doldurulub
                        </p>
                        <div className="mt-2 h-1.5 w-44 overflow-hidden rounded-full bg-[#e8e8ed]">
                          <div
                            className="h-full rounded-full bg-emerald-500 transition-[width]"
                            style={{
                              width: `${
                                plannedQuestionCount
                                  ? Math.round(
                                      (answerRows.filter((r) => answerRowFilled(r)).length /
                                        plannedQuestionCount) *
                                        100,
                                    )
                                  : 0
                              }%`,
                            }}
                          />
                        </div>
                      </div>
                      <div className="flex flex-wrap gap-2">
                        <button
                          type="button"
                          className={examPrimaryBtn}
                          disabled={
                            saveKeyMut.isPending ||
                            saveGradingMut.isPending ||
                            answerRows.length !== plannedQuestionCount ||
                            plannedQuestionCount === 0
                          }
                          onClick={() => saveKeyMut.mutate()}
                        >
                          {saveKeyMut.isPending || saveGradingMut.isPending
                            ? "Saxlanır…"
                            : isOnlineExam
                              ? "Saxla"
                              : answerKeyOnlyMode &&
                                  answerKeyVariants.indexOf(answerKeyVariant) <
                                    answerKeyVariants.length - 1
                                ? `Saxla → ${answerKeyVariants[answerKeyVariants.indexOf(answerKeyVariant) + 1]}`
                                : "Saxla"}
                        </button>
                      </div>
                    </div>

                    {answerKeyVariants.length > 1 ? (
                      <div className="flex flex-wrap items-center gap-2">
                        <div className="flex gap-1 rounded-[12px] bg-[#e8e8ed] p-1">
                          {answerKeyVariants.map((v) => (
                            <button
                              key={v}
                              type="button"
                              className={`rounded-[10px] px-3 py-1.5 text-[13px] font-semibold transition ${
                                answerKeyVariant === v
                                  ? "bg-white text-[#1d1d1f] shadow-sm"
                                  : "text-[#6e6e73] hover:bg-white/60"
                              }`}
                              onClick={() => setAnswerKeyVariant(v)}
                            >
                              Variant {v}
                            </button>
                          ))}
                        </div>
                        {answerKeyVariant !== "A" ? (
                          <button
                            type="button"
                            className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
                            onClick={async () => {
                              if (examId == null) return;
                              try {
                                const fromA = await getAnswerKey(examId, "A", blokAnswerScope);
                                if (fromA.length === plannedQuestionCount) {
                                  setAnswerRows(
                                    [...fromA]
                                      .sort((a, b) => a.question_number - b.question_number)
                                      .map((r) => ({ ...r, variant: answerKeyVariant })),
                                  );
                                  setImportMsg(`A → ${answerKeyVariant}`);
                                } else {
                                  setImportMsg("Əvvəlcə A-nı doldurun");
                                }
                              } catch {
                                setImportMsg("Kopyalama alınmadı");
                              }
                            }}
                          >
                            A → {answerKeyVariant}
                          </button>
                        ) : null}
                      </div>
                    ) : null}

                    {(() => {
                      const optN = Math.min(
                        5,
                        Math.max(2, examQuery.data?.options_per_question ?? 4),
                      );
                      const letters = ["A", "B", "C", "D", "E"].slice(0, optN);
                      const sections = bookletSectionsFromConfig(examQuery.data?.grading_config);
                      const multiQs = multiSelectQuestions(examQuery.data?.grading_config);
                      const indexed = answerRows.map((r, idx) => ({ r, idx }));
                      const groups = sections.length
                        ? sections
                            .map((sec) => ({
                              sec,
                              rows: indexed.filter(
                                ({ r }) => r.question_number >= sec.from_q && r.question_number <= sec.to_q,
                              ),
                            }))
                            .filter((g) => g.rows.length > 0)
                        : [
                            {
                              sec: null as { title: string; qtype: string; from_q: number; to_q: number } | null,
                              rows: indexed,
                            },
                          ];
                      if (sections.length) {
                        const covered = new Set(groups.flatMap((g) => g.rows.map(({ r }) => r.question_number)));
                        const rest = indexed.filter(({ r }) => !covered.has(r.question_number));
                        if (rest.length) {
                          groups.push({
                            sec: {
                              title: "Bölmədən kənar",
                              qtype: "mcq",
                              from_q: rest[0].r.question_number,
                              to_q: rest[rest.length - 1].r.question_number,
                            },
                            rows: rest,
                          });
                        }
                      }
                      return (
                        <div className="space-y-3">
                          {groups.map((group) => (
                            <section
                              key={group.sec ? `${group.sec.from_q}-${group.sec.to_q}` : "all"}
                              className="rounded-xl bg-[#f5f5f7] p-3"
                            >
                              {group.sec ? (
                                <div className="mb-2 flex items-baseline justify-between gap-2">
                                  <p className="text-[13px] font-semibold text-[#1d1d1f]">
                                    {group.sec.title}
                                  </p>
                                  <p className="shrink-0 text-[12px] tabular-nums text-[#8e8e93]">
                                    {group.sec.from_q}–{group.sec.to_q} · {kindLabel(group.sec.qtype)}
                                  </p>
                                </div>
                              ) : null}
                              <ul className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-4 xl:grid-cols-6">
                          {group.rows.map(({ r, idx }) => {
                            const ans = String(r.correct_answer || "").trim().toUpperCase();
                            const qMeta = questionsQuery.data?.find(
                              (q) => q.order_index === r.question_number,
                            );
                            const liveKind = kindRunRows.find(
                              (row) =>
                                r.question_number >= row.from_q && r.question_number <= row.to_q,
                            )?.qtype;
                            const qt =
                              liveKind ||
                              qtypeForQuestion(r.question_number, sections, qMeta?.qtype);
                            const isEssay = qt === "essay";
                            const isGrid = qt === "grid_in";
                            const isChoice = qt === "choice_group";
                            const isTf = qt === "tf";
                            const choiceMeta = isChoice
                              ? choiceMetaForQuestion(r.question_number, kindRunRows, sections)
                              : { parts: 4, choices: 2 };
                            const choiceAns = choiceMarks(
                              r.correct_answer || "",
                              choiceMeta.parts,
                              choiceMeta.choices,
                            );
                            const choiceFilled =
                              isChoice &&
                              choiceAns.length === choiceMeta.parts &&
                              !choiceAns.includes("_");
                            const digitAns = digitAnswer(r.correct_answer || "");
                            return (
                              <li
                                key={`${r.variant || answerKeyVariant}-${r.question_number}`}
                                className={
                                  isEssay || isChoice
                                    ? `col-span-full rounded-xl bg-white px-3 py-2 shadow-sm ring-1 ${
                                        choiceFilled || (isEssay && answerRowFilled(r))
                                          ? "ring-emerald-200"
                                          : "ring-slate-200"
                                      }`
                                    : `flex items-center gap-2 rounded-xl bg-white px-2 py-1.5 shadow-sm ring-1 ${
                                        (isGrid ? digitAns : ans) ? "ring-emerald-200" : "ring-amber-200/90"
                                      }`
                                }
                              >
                                {isEssay ? (
                                  <div className="block">
                                    <div className="flex flex-wrap items-start justify-between gap-2">
                                      <span className="text-[12px] font-semibold text-[#1d1d1f]">
                                        Sual {r.question_number}
                                        <span className="ml-1 font-normal text-[#8e8e93]">
                                          yazılı · gözlənilən cavab
                                        </span>
                                      </span>
                                      <div
                                        className="flex flex-wrap gap-1"
                                        role="group"
                                        aria-label={`Sual ${r.question_number} yazı kartı ölçüsü`}
                                      >
                                        {ESSAY_BOX_SIZES.map((s) => {
                                          const run = kindRunRows.find(
                                            (row) =>
                                              r.question_number >= row.from_q &&
                                              r.question_number <= row.to_q &&
                                              row.qtype === "essay",
                                          );
                                          const current = essayLines(run);
                                          const active = essaySizeIdFromLines(current) === s.id;
                                          return (
                                            <button
                                              key={s.id}
                                              type="button"
                                              title={`${s.label}: ${s.lines} sətir`}
                                              className={`rounded-md px-2 py-1 text-[11px] font-semibold ring-1 transition ${
                                                active
                                                  ? "bg-[#007aff] text-white ring-[#0066d6]"
                                                  : "bg-[#f5f5f7] text-[#1d1d1f] ring-transparent hover:bg-white"
                                              }`}
                                              onClick={() =>
                                                setKindRunRows((prev) =>
                                                  setEssayLinesForQuestion(prev, r.question_number, s.lines, {
                                                    forceEssay: true,
                                                  }),
                                                )
                                              }
                                            >
                                              {s.label}
                                            </button>
                                          );
                                        })}
                                      </div>
                                    </div>
                                    <textarea
                                      className="mt-1 min-h-20 w-full resize-none overflow-hidden rounded-lg border-0 bg-[#f5f5f7] px-3 py-2 text-[14px] leading-relaxed text-[#1d1d1f] outline-none focus:bg-white focus:ring-2 focus:ring-[#007aff]/35"
                                      rows={3}
                                      ref={(el) => {
                                        if (!el) return;
                                        el.style.height = "auto";
                                        el.style.height = `${el.scrollHeight}px`;
                                      }}
                                      value={essayModelText(r)}
                                      placeholder="Nümunə həll: şagirdin yazısından nə gözlənilir. AI bunu məna və məntiqlə tutuşdurub bal verəcək."
                                      aria-label={`Sual ${r.question_number} nümunə cavab`}
                                      onChange={(e) => {
                                        const text = e.target.value;
                                        const next = [...answerRows];
                                        next[idx] = {
                                          ...next[idx],
                                          correct_answer: text.trim().slice(0, 64),
                                          accepted_answers: text.trim() ? [text] : null,
                                        };
                                        setAnswerRows(next);
                                      }}
                                    />
                                  </div>
                                ) : isChoice ? (
                                  <div>
                                    <p className="text-[12px] font-semibold text-[#1d1d1f]">
                                      Sual {r.question_number}
                                      <span className="ml-1 font-normal text-[#8e8e93]">
                                        {`uyğunluq · ${choiceMeta.parts} bənd × A–${"ABCDE"[choiceMeta.choices - 1]} · hər sütunda bir hərf`}
                                      </span>
                                    </p>
                                    <div className="mt-2 flex flex-wrap gap-3">
                                      {Array.from({ length: choiceMeta.parts }, (_, part) => (
                                        <div key={part} className="flex flex-col items-center gap-1">
                                          <span className="text-[10px] font-semibold text-[#8e8e93]">{part + 1}</span>
                                          {"ABCDE".slice(0, choiceMeta.choices).split("").map((letter) => {
                                            const on = choiceAns[part] === letter;
                                            return (
                                              <button
                                                key={letter}
                                                type="button"
                                                aria-pressed={on}
                                                aria-label={`Sual ${r.question_number}, bənd ${part + 1}, ${letter}`}
                                                className={`flex h-8 w-8 items-center justify-center rounded-full text-[13px] font-bold ${
                                                  on ? "bg-[#007aff] text-white" : "bg-[#f5f5f7] text-[#1d1d1f]"
                                                }`}
                                                onClick={() => {
                                                  const chars = choiceAns.split("");
                                                  chars[part] = on ? "_" : letter;
                                                  const joined = chars.join("");
                                                  const next = [...answerRows];
                                                  next[idx] = {
                                                    ...next[idx],
                                                    correct_answer:
                                                      joined.includes("_") && !/[A-E]/.test(joined) ? "" : joined,
                                                  };
                                                  setAnswerRows(next);
                                                }}
                                              >
                                                {letter}
                                              </button>
                                            );
                                          })}
                                        </div>
                                      ))}
                                    </div>
                                  </div>
                                ) : (
                                  <>
                                <span className="w-7 shrink-0 text-center text-[12px] font-semibold tabular-nums text-slate-500">
                                  {r.question_number}
                                </span>
                                  {isGrid ? (
                                    <input
                                      id={`ak-ans-${r.question_number}`}
                                      className="h-9 min-w-0 flex-1 rounded-lg border-0 bg-[#f5f5f7] px-1 text-center text-[15px] font-bold text-slate-900 outline-none ring-1 ring-transparent focus:bg-white focus:ring-2 focus:ring-[#007aff]/35"
                                      value={digitAns}
                                      placeholder="0–9"
                                      maxLength={6}
                                      inputMode="decimal"
                                      autoComplete="off"
                                      aria-label={`Sual ${r.question_number} rəqəm cavabı`}
                                      onChange={(e) => {
                                        const raw = e.target.value.replace(/[^\d.]/g, "").slice(0, 6);
                                        const next = [...answerRows];
                                        next[idx] = { ...next[idx], correct_answer: raw };
                                        setAnswerRows(next);
                                      }}
                                    />
                                  ) : (
                                    <div className="flex min-w-0 flex-1 justify-end gap-1">
                                      {(isTf ? ["T", "F"] : letters).map((letter) => {
                                        const isMulti = !isTf && multiQs.has(r.question_number);
                                        const on = isMulti ? ans.includes(letter) : ans === letter;
                                        return (
                                          <button
                                            key={letter}
                                            type="button"
                                            aria-pressed={on}
                                            aria-label={`Sual ${r.question_number} cavab ${letter}`}
                                            className={`flex h-8 w-8 items-center justify-center rounded-full text-[13px] font-bold ${
                                              on ? "bg-[#007aff] text-white" : "bg-[#f5f5f7] text-[#1d1d1f]"
                                            }`}
                                            onClick={() => {
                                              const next = [...answerRows];
                                              const picked = isMulti
                                                ? letters.filter((l) => (l === letter ? !on : ans.includes(l))).join("")
                                                : on
                                                  ? ""
                                                  : letter;
                                              next[idx] = { ...next[idx], correct_answer: picked };
                                              setAnswerRows(next);
                                            }}
                                          >
                                            {letter}
                                          </button>
                                        );
                                      })}
                                    </div>
                                  )}
                                  </>
                                )}
                              </li>
                            );
                          })}
                              </ul>
                            </section>
                          ))}
                        </div>
                      );
                    })()}

                    <div className="flex flex-wrap items-center gap-2">
                      {examId != null ? (
                        <button
                          type="button"
                          className="rounded-lg border border-rose-300 bg-rose-50 px-3 py-1.5 text-xs font-semibold text-rose-900 hover:bg-rose-100"
                          onClick={async () => {
                            try {
                              await applyDimExamPreset(examId);
                              await queryClient.invalidateQueries({ queryKey: ["exam", examId] });
                              await queryClient.invalidateQueries({
                                queryKey: ["questions", examId],
                              });
                              const existing = await getAnswerKey(examId, answerKeyVariant, blokAnswerScope);
                              if (existing.length) {
                                const byQn = new Map(existing.map((r) => [r.question_number, r]));
                                setAnswerRows((prev) =>
                                  prev.map((r) => {
                                    const ex = byQn.get(r.question_number);
                                    return ex
                                      ? {
                                          ...r,
                                          correct_answer: ex.correct_answer,
                                          points: ex.points,
                                          accepted_answers: ex.accepted_answers,
                                          tolerance: ex.tolerance,
                                        }
                                      : r;
                                  }),
                                );
                              } else {
                                setAnswerRows((prev) =>
                                  prev.map((r) => {
                                    const qn = r.question_number;
                                    const qMeta = questionsQuery.data?.find(
                                      (q) => q.order_index === qn,
                                    );
                                    const isEssay = qMeta?.qtype === "essay";
                                    let points = r.points;
                                    if (isEssay) {
                                      if (qn >= 31 && qn <= 38) points = 5;
                                      else if (qn >= 39 && qn <= 40) points = 10;
                                    } else if (qn >= 1 && qn <= 20) points = 1;
                                    else if (qn >= 21 && qn <= 30) points = 2;
                                    return { ...r, points };
                                  }),
                                );
                              }
                            } catch {
                              /* ignore */
                            }
                          }}
                        >
                          DİM xalları
                        </button>
                      ) : null}
                    </div>

                    <details className="rounded-xl bg-[#f2f2f7]/80">
                      <summary className="cursor-pointer list-none px-3 py-2 text-[13px] font-medium text-[#6e6e73] [&::-webkit-details-marker]:hidden">
                        Xallar ›
                      </summary>
                      <div className="border-t border-slate-200/70 px-2 pb-2">
                        <table className="w-full text-left text-[13px]">
                          <thead className="sticky top-0 bg-[#f2f2f7] text-[11px] uppercase tracking-wide text-slate-500">
                            <tr>
                              <th className="px-2 py-1.5 font-semibold">Sual</th>
                              <th className="px-2 py-1.5 font-semibold">Cavab</th>
                              <th className="px-2 py-1.5 font-semibold">Xal</th>
                            </tr>
                          </thead>
                          <tbody>
                            {answerRows.map((r, idx) => (
                              <tr
                                key={`detail-${r.question_number}`}
                                className="border-t border-slate-200/60"
                              >
                                <td className="px-2 py-1 tabular-nums text-slate-600">
                                  {r.question_number}
                                </td>
                                <td className="px-2 py-1 font-semibold text-slate-900">
                                  {String(r.correct_answer || "").trim().toUpperCase() || "—"}
                                </td>
                                <td className="px-2 py-1">
                                  <input
                                    className="w-16 rounded-md border-0 bg-white px-2 py-1 text-[13px] tabular-nums ring-1 ring-slate-200"
                                    type="number"
                                    value={r.points}
                                    onChange={(e) => {
                                      const next = [...answerRows];
                                      next[idx] = {
                                        ...next[idx],
                                        points: Number(e.target.value),
                                      };
                                      setAnswerRows(next);
                                    }}
                                  />
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    </details>
                  </div>
                ) : null}

              </div>
            </div>
          )}

          {step === 3 && !cavablarMode && examId != null && (
            <ExamAnswerSheetStep
              examId={examId}
              exam={examQuery.data}
              answerKeyOnlyMode={answerKeyOnlyMode}
              answerKeyComplete={answerKeyComplete}
              readinessKnown={Boolean(readinessQuery.data)}
              readyForScan={Boolean(readinessQuery.data?.ready_for_scan)}
              usesStockSheet={usesStockSheet}
              userRole={user?.role}
              examCourseId={examCourseId}
              wallet={examWalletQuery.data}
              participantLabel={participantLabel}
              participantCode={participantCode}
              onParticipantLabel={setParticipantLabel}
              onParticipantCode={setParticipantCode}
              omrTwoPageStitched={omrTwoPageStitched}
              onOmrTwoPageStitched={setOmrTwoPageStitched}
              answerCardIdentity={answerCardIdentity}
              onAnswerCardIdentity={setAnswerCardIdentity}
              answerCardTitle={answerCardTitle}
              answerCardSubtitle={answerCardSubtitle}
              onAnswerCardTitle={setAnswerCardTitle}
              onAnswerCardSubtitle={setAnswerCardSubtitle}
              onSaveIdentity={() => {
                setGradingSaveError(null);
                saveGradingMut.mutate(undefined, {
                  onError: (e) =>
                    setGradingSaveError(e instanceof Error ? e.message : "Saxlama xətası"),
                });
              }}
              identitySavePending={saveGradingMut.isPending}
              identitySaveError={gradingSaveError}
              presets={sheetPresetsQuery.data ?? []}
              presetsLoading={sheetPresetsQuery.isLoading}
              onLinkPreset={(id) => linkSheetPresetMut.mutate(id)}
              presetLinkPending={linkSheetPresetMut.isPending}
              stocks={sheetStocksQuery.data ?? []}
              stocksLoading={sheetStocksQuery.isLoading}
              onLinkStock={(id) => linkStockMut.mutate(id)}
              stockLinkPending={linkStockMut.isPending}
              stockLinkError={linkStockMut.isError ? linkStockMut.error : null}
              previewPayload={step3PreviewPayload}
              sheets={sheetsQuery.data ?? []}
              sheetsLoading={sheetsQuery.isLoading}
              pdfMsg={pdfMsg}
              genPending={genPdfMut.isPending}
              genError={genPdfMut.isError ? genPdfMut.error : null}
              draftPending={draftPdfMut.isPending}
              draftError={draftPdfMut.isError ? draftPdfMut.error : null}
              finalizePending={finalizePdfMut.isPending}
              finalizeError={finalizePdfMut.isError ? finalizePdfMut.error : null}
              onGenerate={() => genPdfMut.mutate()}
              onDraft={() => draftPdfMut.mutate()}
              onDownloadLatest={() => downloadAnswerSheetPdf(examId)}
              onDownloadSheet={(uuid) => downloadAnswerSheetPdf(examId, uuid)}
              onFinalize={(id) => finalizePdfMut.mutate(id)}
            />
          )}

        </div>
      )}
      </div>
      {examId != null ? (
        <ExamWizardActionBar
          hint={wizardHint}
          primaryLabel={onLastWizardStep ? "Tamamla" : "Davam et"}
          primaryDisabled={wizardPrimaryDisabled}
          onPrimary={onLastWizardStep ? finishWizard : continueWizard}
          downloads={
            onLastWizardStep && wizardDone
              ? [
                  {
                    id: "key",
                    label: "Cavab açarı",
                    run: () => downloadFilledAnswerKeys(examId, answerKeyVariants),
                  },
                  ...(isOnlineExam || cavablarMode
                    ? []
                    : [
                        {
                          id: "card",
                          label: "Cavab kartı",
                          disabled: !cardSelected,
                          run: downloadWizardCard,
                        },
                      ]),
                  ...(cavablarMode
                    ? []
                    : [
                        {
                          id: "booklet",
                          label: "Sual kitabçası",
                          disabled: !canDownloadBooklet,
                          run: downloadWizardBooklet,
                        },
                      ]),
                ]
              : null
          }
        />
      ) : null}
    </div>
  );
}

export default function ExamsPage() {
  const location = useLocation();
  if (location.pathname.endsWith("/yarat")) {
    return <ExamsWizardPage />;
  }
  return <ExamListPage />;
}
