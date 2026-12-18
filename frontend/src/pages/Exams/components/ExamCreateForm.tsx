import { useEffect, useMemo, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import type { UseFormRegister, UseFormSetValue, UseFormWatch } from "react-hook-form";
import type { Course } from "../../../api/courses";
import { listScoreRules } from "../../../api/exams";
import { listExamScoringProfiles } from "../../../api/examScoringProfiles";
import { examTypeLabelsMap, listExamTypes } from "../../../api/examTypes";
import type { AnswerSheetPresetOut } from "../../../api/sheetPresets";
import ToggleSwitch from "./ToggleSwitch";
import { findAzTemplate, type AzExamTemplate } from "../examAzTemplates";
import {
  DIM_QEBUL_GROUPS,
  dimSelectionFromFormulaConfig,
  type DimQebulGroupId,
} from "../dimQebulAltqrup";
import {
  collapseKindRuns,
  ensureKindRunCoverage,
  questionMapBySubject,
  remapKindRuns,
  type KindRun,
} from "../kindRuns";
import QuestionKindList from "./QuestionKindList";
import ExamCreateBookletPanel, {
  type ExamCreateContentPack,
} from "./ExamCreateBookletPanel";
import {
  examFieldGrid,
  examInput,
  examLabel,
  examPrimaryBtn,
  examSection,
  examSectionBody,
} from "./examUiTokens";

export type ExamBasicsFormValues = {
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
  /** online/hybrid: planlı | vaxtsız (istəyəndə) */
  schedule_kind: "fixed" | "anytime";
  max_attempts: number;
  shuffle_questions: boolean;
  shuffle_options: boolean;
  navigation_mode: "free" | "no_back";
  results_policy: "immediate" | "after_close" | "manual";
  question_pool_size: number | "";
  content_mode: "questions" | "answer_key_only";
};

type CreateIntent = "booklet" | "questions" | "online" | null;

export type CreateSubjectDraft = {
  code: string;
  title: string;
  count: number;
  is_extra?: boolean;
};

type Props = {
  register: UseFormRegister<ExamBasicsFormValues>;
  watch: UseFormWatch<ExamBasicsFormValues>;
  setValue: UseFormSetValue<ExamBasicsFormValues>;
  courses: Course[];
  /** Kurs siyahısı hələ gəlmir — boş siyahı ilə «tapılmadı» göstərməmək üçün */
  coursesLoading?: boolean;
  sheetPresets?: AnswerSheetPresetOut[];
  umumiExam: boolean;
  onUmumiExamChange: (v: boolean) => void;
  isAdmin: boolean;
  /** Admin və ya menecer — kurs olmadan imtahan yarada bilər */
  canCreateUmumi: boolean;
  /** Course Panel-dən gələndə kurs sabit qalır */
  lockedCourseId?: number | null;
  /** Chooser-dən gələn niyyət — məzmun/online default-ları */
  createIntent?: CreateIntent;
  /** URL ?tpl= — Azərbaycan hazır şablonu */
  templateId?: string | null;
  /** Fənn kodlarının istənilən sırası — kart və yoxlama bununla nömrələnir */
  subjectOrder?: string[];
  onSubjectOrderChange?: (codes: string[]) => void;
  /** Yaratmada redaktə olunan fənnlər (ad, say, sıra) */
  createSubjects?: CreateSubjectDraft[];
  onCreateSubjectsChange?: (rows: CreateSubjectDraft[]) => void;
  kindRuns?: KindRun[];
  onKindRunsChange?: (runs: KindRun[]) => void;
  /** Analiz / AI compose — yaratma sorğusuna suallar, açar və variantlar buradan düşür */
  onBookletPackChange?: (pack: ExamCreateContentPack | null) => void;
  isPending: boolean;
  isError: boolean;
  errorMessage?: string | null;
  onSubmit: () => void;
  onBackToChooser?: () => void;
};

const segTrack = "flex rounded-[12px] bg-[#e8e8ed] p-1";
const segBtn = (active: boolean) =>
  `flex-1 rounded-[10px] py-2 text-[13px] font-semibold transition ${
    active ? "bg-white text-[#1d1d1f] shadow-sm" : "text-[#6e6e73]"
  }`;

const extraDetails =
  "group overflow-hidden rounded-2xl bg-white shadow-sm ring-1 ring-slate-200/70";
const extraSummary =
  "flex cursor-pointer list-none items-center justify-between px-4 py-3 text-[15px] font-medium text-[#1d1d1f] sm:px-5 [&::-webkit-details-marker]:hidden";

export default function ExamCreateForm({
  register,
  watch,
  setValue,
  courses,
  coursesLoading = false,
  sheetPresets = [],
  umumiExam,
  onUmumiExamChange,
  isAdmin,
  canCreateUmumi,
  lockedCourseId = null,
  createIntent = null,
  templateId = null,
  subjectOrder = [],
  onSubjectOrderChange,
  createSubjects,
  onCreateSubjectsChange,
  kindRuns = [],
  onKindRunsChange,
  onBookletPackChange,
  isPending,
  isError,
  errorMessage,
  onSubmit,
  onBackToChooser,
}: Props) {
  const intentLocksContent = createIntent === "booklet" || createIntent === "questions" || createIntent === "online";
  const intentIsOnline = createIntent === "online";
  const addTicket = watch("add_ticket");
  const resaleEnabled = watch("resale_enabled");
  const listPriceAmount = watch("list_price_amount");
  const scheduledAt = watch("scheduled_at");
  const endsAt = watch("ends_at");
  const examCategory = watch("exam_category") || "custom";
  const scoringProfileId = watch("scoring_profile_id");
  const scoreRuleSlug = watch("score_rule_slug") || "";
  const deliveryMode = watch("delivery_mode") || "in_person";
  const isOnline = deliveryMode === "online" || deliveryMode === "hybrid";
  const scheduleKind = watch("schedule_kind") || "fixed";
  const isAnytime = isOnline && scheduleKind === "anytime";
  const contentMode = watch("content_mode") || "answer_key_only";
  const questionCount = watch("question_count");
  const typesQuery = useQuery({
    queryKey: ["exam-types", "active"],
    queryFn: () => listExamTypes({ active_only: true }),
  });
  const examTypes = typesQuery.data ?? [];
  const typeLabels = useMemo(() => examTypeLabelsMap(examTypes), [examTypes]);
  const selectedType = useMemo(
    () => examTypes.find((t) => t.slug === examCategory),
    [examTypes, examCategory],
  );

  // Bütün aktiv profillər — Sərbəst/Blok/Sinif-də DİM builtin-lər də görünməlidir
  const scoreRulesQuery = useQuery({
    queryKey: ["exam-score-rules"],
    queryFn: listScoreRules,
  });
  const scoreRules = scoreRulesQuery.data ?? [];
  const profilesQuery = useQuery({
    queryKey: ["exam-scoring-profiles", "active"],
    queryFn: () => listExamScoringProfiles({ active_only: true }),
  });
  const activeTemplate: AzExamTemplate | null = useMemo(
    () => findAzTemplate(templateId, profilesQuery.data ?? []),
    [templateId, profilesQuery.data],
  );
  const showQuestionCount = !activeTemplate || activeTemplate.allowCustomCount;

  const profilesMerged = useMemo(() => {
    const rows = profilesQuery.data ?? [];
    // Buraxılış / Qəbul: yalnız həmin növün profilləri
    const isStrict = examCategory === "buraxilis" || examCategory === "qebul";
    if (isStrict) {
      return rows.filter((p) => p.category === examCategory);
    }
    // Sərbəst / Blok / Sinif / digər: bütün aktiv profillər (əks halda menyu boş qalırdı)
    return rows;
  }, [profilesQuery.data, examCategory]);

  const selectedProfile = useMemo(
    () => profilesMerged.find((p) => p.id === Number(scoringProfileId)),
    [profilesMerged, scoringProfileId],
  );

  const showCategoryInProfileLabel =
    examCategory !== "buraxilis" && examCategory !== "qebul";

  const profileRanges = useMemo(() => {
    const rows = selectedProfile?.formula_config.subjects ?? [];
    const extraCodes = new Set(
      (selectedProfile?.formula_config.extra_subject_codes ?? []).map((c) => String(c).trim()),
    );
    return rows
      .map((s) => ({
        code: String(s.code || "").trim(),
        title: String(s.title || s.code || "").trim(),
        from_q: Number(s.from_q),
        to_q: Number(s.to_q),
        is_extra: Boolean(s.is_extra) || extraCodes.has(String(s.code || "").trim()),
      }))
      .filter((s) => s.code && Number.isFinite(s.from_q) && Number.isFinite(s.to_q) && s.to_q >= s.from_q)
      .sort((a, b) => a.from_q - b.from_q);
  }, [selectedProfile]);
  const rangeSignature = profileRanges.map((s) => `${s.code}:${s.from_q}-${s.to_q}`).join("|");

  const dimPick = useMemo(
    () => dimSelectionFromFormulaConfig(selectedProfile?.formula_config as Record<string, unknown> | undefined),
    [selectedProfile],
  );
  const dimGroup = useMemo(
    () => DIM_QEBUL_GROUPS.find((g) => g.id === dimPick.groupId) ?? null,
    [dimPick.groupId],
  );

  function applyDimProfile(slug: string) {
    const rows = profilesQuery.data ?? [];
    const hit = rows.find((p) => String(p.formula_config?.slug || "").trim() === slug);
    if (!hit) return;
    setValue("exam_category", "qebul");
    setValue("scoring_profile_id", hit.id);
    setValue("use_dim_preset", false);
    const qc = Number(hit.formula_config?.question_count);
    if (Number.isFinite(qc) && qc > 0) setValue("question_count", qc);
    const opts = Number(hit.formula_config?.options_per_question);
    if (Number.isFinite(opts) && opts > 0) setValue("options_per_question", opts);
  }

  function selectDimGroup(groupId: DimQebulGroupId) {
    const group = DIM_QEBUL_GROUPS.find((g) => g.id === groupId);
    if (!group?.altqrups.length) return;
    const keep =
      dimPick.groupId === groupId
        ? group.altqrups.find((a) => a.id === dimPick.altqrupId)
        : null;
    applyDimProfile((keep ?? group.altqrups[0]).slug);
  }

  function selectDimAltqrup(altId: string) {
    if (!dimGroup) return;
    const alt = dimGroup.altqrups.find((a) => a.id === altId);
    if (alt) applyDimProfile(alt.slug);
  }

  const subjectsEdited = useRef(false);
  const [localSubjects, setLocalSubjects] = useState<CreateSubjectDraft[]>([]);
  const draftSubjects = createSubjects ?? localSubjects;
  const setDraftSubjects = onCreateSubjectsChange ?? setLocalSubjects;

  // Profil/qayda dəyişəndə default fənləri yüklə (istifadəçi redaktə etməyibsə)
  useEffect(() => {
    subjectsEdited.current = false;
  }, [scoringProfileId, templateId, examCategory]);

  useEffect(() => {
    if (scoringProfileId !== "") setExtrasOpen(true);
    setBookletWaiting(false);
    setBookletBusy(false);
    setBookletGate(null);
    onBookletPackChange?.(null);
    // Profil dəyişəndə köhnə analiz imtahana düşməsin
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [scoringProfileId]);

  useEffect(() => {
    if (subjectsEdited.current && draftSubjects.length > 0) return;
    if (profileRanges.length === 0) {
      if (!subjectsEdited.current) setDraftSubjects([]);
      return;
    }
    setDraftSubjects(
      profileRanges.map((s) => ({
        code: s.code,
        title: s.title,
        count: Math.max(1, s.to_q - s.from_q + 1),
        is_extra: s.is_extra,
      })),
    );
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [rangeSignature]);

  useEffect(() => {
    if (!onSubjectOrderChange) return;
    onSubjectOrderChange(draftSubjects.map((s) => s.code));
  }, [draftSubjects, onSubjectOrderChange]);

  const orderedRanges = useMemo(() => {
    let cursor = 1;
    return draftSubjects
      .filter((s) => s.code.trim())
      .map((s) => {
        const length = Math.max(1, Math.floor(Number(s.count) || 1));
        const next = {
          code: s.code.trim(),
          title: (s.title || s.code).trim(),
          from_q: cursor,
          to_q: cursor + length - 1,
          is_extra: Boolean(s.is_extra),
        };
        cursor += length;
        return next;
      });
  }, [draftSubjects]);

  // Fənn sual sayları dəyişəndə ümumi sual sayını uyğunlaşdır
  useEffect(() => {
    if (!subjectsEdited.current || orderedRanges.length === 0) return;
    const total = orderedRanges[orderedRanges.length - 1].to_q;
    if (Number(questionCount) !== total) {
      setValue("question_count", total);
    }
  }, [orderedRanges, questionCount, setValue]);

  function updateDraftSubject(index: number, patch: Partial<CreateSubjectDraft>) {
    subjectsEdited.current = true;
    setDraftSubjects(
      draftSubjects.map((row, i) => (i === index ? { ...row, ...patch } : row)),
    );
  }

  function addDraftSubject() {
    subjectsEdited.current = true;
    const n = draftSubjects.length + 1;
    const codeBase = `fenn_${n}`;
    let code = codeBase;
    let i = n;
    while (draftSubjects.some((s) => s.code === code)) {
      i += 1;
      code = `fenn_${i}`;
    }
    const lastRange = orderedRanges.length > 0 ? orderedRanges[orderedRanges.length - 1] : null;
    const qc = Math.max(1, Number(questionCount) || lastRange?.to_q || 30);
    const even = Math.max(1, Math.floor(qc / (draftSubjects.length + 1)));
    setDraftSubjects([
      ...draftSubjects.map((s) => ({ ...s, count: Math.max(1, s.count) })),
      { code, title: `Fənn ${i}`, count: even },
    ]);
  }

  function removeDraftSubject(index: number) {
    subjectsEdited.current = true;
    setDraftSubjects(draftSubjects.filter((_, i) => i !== index));
  }

  const profileKindRuns = useMemo(() => {
    const raw = selectedProfile?.formula_config.booklet_sections;
    return Array.isArray(raw) ? collapseKindRuns(raw as { from_q: number; to_q: number; qtype?: string }[]) : [];
  }, [selectedProfile]);
  const profileKindSig = profileKindRuns.map((r) => `${r.qtype}:${r.from_q}-${r.to_q}`).join("|");
  const orderSig = orderedRanges.map((r) => `${r.code}:${r.from_q}-${r.to_q}`).join("|");
  const kindEdited = useRef(false);
  const skipKindSync = useRef(false);
  const [extrasOpen, setExtrasOpen] = useState(false);
  const [bookletWaiting, setBookletWaiting] = useState(false);
  const [bookletBusy, setBookletBusy] = useState(false);
  const [bookletGate, setBookletGate] = useState<string | null>(null);
  const kindRunsRef = useRef(kindRuns);
  kindRunsRef.current = kindRuns;
  const prevOrderRef = useRef(profileRanges);

  useEffect(() => {
    kindEdited.current = false;
    prevOrderRef.current = profileRanges;
    if (!onKindRunsChange) return;
    const mapping = questionMapBySubject(profileRanges, orderedRanges);
    const next = mapping ? remapKindRuns(profileKindRuns, mapping) : profileKindRuns;
    const total = orderedRanges.length ? orderedRanges[orderedRanges.length - 1].to_q : 0;
    onKindRunsChange(ensureKindRunCoverage(next, total));
    // Profil dəyişəndə tiplər qaydanın özünə qayıdır, fənn sırasına uyğun nömrələnir.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [profileKindSig]);

  useEffect(() => {
    if (!onKindRunsChange) return;
    if (skipKindSync.current) {
      skipKindSync.current = false;
      prevOrderRef.current = orderedRanges;
      return;
    }
    const prev = prevOrderRef.current;
    prevOrderRef.current = orderedRanges;
    const total = orderedRanges.length ? orderedRanges[orderedRanges.length - 1].to_q : 0;
    if (!kindEdited.current) {
      const mapping = questionMapBySubject(profileRanges, orderedRanges);
      const next = mapping ? remapKindRuns(profileKindRuns, mapping) : profileKindRuns;
      onKindRunsChange(ensureKindRunCoverage(next, total));
      return;
    }
    const mapping = questionMapBySubject(prev, orderedRanges);
    const remapped = mapping ? remapKindRuns(kindRunsRef.current, mapping) : kindRunsRef.current;
    onKindRunsChange(ensureKindRunCoverage(remapped, total));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [orderSig]);

  function moveSubject(index: number, dir: -1 | 1) {
    const target = index + dir;
    if (target < 0 || target >= draftSubjects.length) return;
    subjectsEdited.current = true;
    const next = draftSubjects.slice();
    const [moved] = next.splice(index, 1);
    next.splice(target, 0, moved);
    setDraftSubjects(next);
  }

  const didAutoEnableResale = useRef(false);
  useEffect(() => {
    if (!umumiExam || didAutoEnableResale.current) return;
    if (!(Number(listPriceAmount) > 0)) return;
    if (!resaleEnabled) setValue("resale_enabled", true);
    didAutoEnableResale.current = true;
  }, [umumiExam, listPriceAmount, resaleEnabled, setValue]);

  useEffect(() => {
    if (createIntent !== "questions") return;
    const cur = String(watch("title") || "").trim();
    if (cur) return;
    setValue("title", "AI ilə sual");
    // yalnız intent dəyişəndə
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [createIntent, setValue]);

  useEffect(() => {
    if (!isOnline) {
      if (scheduleKind !== "fixed") setValue("schedule_kind", "fixed");
      return;
    }
    if (contentMode === "answer_key_only") {
      setValue("content_mode", "questions");
    }
    if (scheduleKind === "anytime") {
      setValue("timing_mode", "flexible");
      setValue("scheduled_at", "");
      // ends_at istəyə bağlı cutoff — toxunmuruq
    }
  }, [isOnline, scheduleKind, contentMode, setValue]);

  useEffect(() => {
    if (!scheduledAt || endsAt || isAnytime) return;
    const start = new Date(scheduledAt);
    if (Number.isNaN(start.getTime())) return;
    start.setHours(start.getHours() + 3);
    const pad = (n: number) => String(n).padStart(2, "0");
    const next = `${start.getFullYear()}-${pad(start.getMonth() + 1)}-${pad(start.getDate())}T${pad(start.getHours())}:${pad(start.getMinutes())}`;
    setValue("ends_at", next);
  }, [scheduledAt, endsAt, setValue, isAnytime]);

  useEffect(() => {
    // URL ?tpl= şablon öz profilini verir — növ defaultu (məs. RK) üzərinə yazmasın
    if (templateId) return;
    // Növ dəyişəndə: uyğunsuz seçimi təmizlə; boşdursa növün default profilini tətbiq et
    const currentId =
      scoringProfileId === "" || scoringProfileId == null ? null : Number(scoringProfileId);
    const currentOk =
      currentId != null && profilesMerged.some((p) => p.id === currentId);

    if (currentOk) return;

    if (selectedType?.default_scoring_profile_id) {
      const defId = selectedType.default_scoring_profile_id;
      if (profilesMerged.some((p) => p.id === defId)) {
        setValue("scoring_profile_id", defId);
        return;
      }
    }
    if (currentId != null) {
      setValue("scoring_profile_id", "");
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps -- yalnız növ / profil siyahısı dəyişəndə
  }, [examCategory, selectedType?.default_scoring_profile_id, profilesMerged, setValue, templateId]);

  return (
    <form
      className="space-y-4"
      onSubmit={(e) => {
        e.preventDefault();
        if (bookletBusy) return;
        if (bookletWaiting) {
          setBookletGate("Kitabça seçilib. Əvvəl «AI ilə analiz et» basın — imtahan bu analizlə yaranacaq.");
          return;
        }
        onSubmit();
      }}
      onInvalid={(e) => {
        const details = (e.currentTarget as HTMLFormElement).querySelector("details");
        if (details && !details.open) details.open = true;
      }}
    >
      <div className={examSection}>
        <div className={`${examSectionBody} space-y-3`}>
          {/* AI yolu: Kurs/Ümumi UI gizlidir — state və register qalır. */}
          {createIntent !== "questions" && canCreateUmumi && lockedCourseId == null ? (
            <div>
              <p className={`${examLabel} mb-1.5`}>Kurs</p>
              <div className={segTrack}>
                <button
                  type="button"
                  className={segBtn(!umumiExam)}
                  onClick={() => onUmumiExamChange(false)}
                  disabled={coursesLoading || courses.length === 0}
                >
                  Kurs
                </button>
                <button
                  type="button"
                  className={segBtn(umumiExam)}
                  onClick={() => onUmumiExamChange(true)}
                >
                  Ümumi
                </button>
              </div>
              {coursesLoading ? (
                <p className="mt-2 text-[13px] text-[#6e6e73]">Kurslar yüklənir…</p>
              ) : courses.length === 0 && !umumiExam ? (
                <p className="mt-2 text-[13px] text-amber-800">
                  Aktiv kurs yoxdur — «Ümumi» seçin və ya əvvəlcə kurs yaradın.
                </p>
              ) : null}
            </div>
          ) : null}

          {createIntent !== "questions" && !umumiExam ? (
            <label className={examLabel}>
              Kurs
              <select
                className={examInput}
                disabled={lockedCourseId != null || coursesLoading}
                {...register("course_id", {
                  setValueAs: (v) => (v === "" ? "" : Number(v)),
                })}
              >
                {coursesLoading ? (
                  <option value="">Kurslar yüklənir…</option>
                ) : courses.length === 0 ? (
                  <option value="">Kurs tapılmadı</option>
                ) : lockedCourseId != null ? (
                  (() => {
                    const locked = courses.find((c) => c.id === lockedCourseId);
                    return (
                      <option value={lockedCourseId}>
                        {locked?.name ?? `Kurs №${lockedCourseId}`}
                      </option>
                    );
                  })()
                ) : (
                  courses.map((c) => {
                    const allowed = c.can_create_own_exams !== false || isAdmin;
                    return (
                      <option key={c.id} value={c.id} disabled={!allowed}>
                        {c.name}
                        {!allowed ? " — öz imtahan icazəsi yoxdur" : ""}
                      </option>
                    );
                  })
                )}
              </select>
              {lockedCourseId != null ? (
                <p className="mt-1 text-xs text-slate-500">
                  Kurs panelindən açılıb — imtahan bu kursa aid olacaq.
                </p>
              ) : null}
              {(() => {
                const selected = courses.find((c) => c.id === Number(watch("course_id")));
                if (selected && selected.can_create_own_exams === false && !isAdmin) {
                  return (
                    <p className="mt-1 text-xs text-amber-700">
                      Bu kursun öz imtahan yaratmaq icazəsi yoxdur — administratorla əlaqə saxlayın.
                      Admin platform imtahanlarından bilet sata bilərsiniz.
                    </p>
                  );
                }
                return null;
              })()}
            </label>
          ) : null}

          {/* Hidden register when AI path hides the Kurs select — value hələ submitə gedir. */}
          {createIntent === "questions" && !umumiExam ? (
            <input
              type="hidden"
              {...register("course_id", {
                setValueAs: (v) => (v === "" ? "" : Number(v)),
              })}
            />
          ) : null}

          {isAdmin && createIntent === "questions" ? (
            <div className="rounded-[14px] border border-[#c0176a]/20 bg-[#fff5fa] px-3.5 py-3">
              <p className="text-[11px] font-semibold uppercase tracking-wide text-[#c0176a]">AI ilə sual</p>
              <p className="mt-0.5 text-[14px] font-semibold text-[#1d1d1f]">Aşağıda «AI ilə yarat»ı açın</p>
              <p className="mt-1 text-[13px] leading-snug text-[#6e6e73]">
                Prompt və material verin — AI sualları, tipləri və açarları hazırlayır; yaratmadan sonra sual
                kitabçası PDF avtomatik yığılır.
              </p>
            </div>
          ) : null}

          {activeTemplate ? (
            <div className="rounded-[14px] bg-[#f2f2f7]/80 px-3.5 py-3 ring-1 ring-slate-200/70">
              <p className="text-[11px] font-semibold uppercase tracking-wide text-emerald-700">
                Seçilmiş tip
              </p>
              <p className="mt-0.5 text-[15px] font-semibold text-[#1d1d1f]">{activeTemplate.title}</p>
              <p className="mt-1 text-[13px] text-[#6e6e73]">{activeTemplate.subtitle}</p>
              <p className="mt-2 text-[12px] text-[#6e6e73]">
                {activeTemplate.allowCustomCount
                  ? `Sual sayı: ${questionCount || activeTemplate.question_count} (dəyişilə bilər). Excel ilə açarı yükləyin.`
                  : `${activeTemplate.question_count} sual avtomatik · Excel ilə açarı yükləyin.`}
              </p>
              <p className="mt-1 text-[12px] text-[#6e6e73]">
                {activeTemplate.manual_scoring
                  ? "Bal cədvəli məcburi deyil — fənn və xalları imtahan içində özünüz tənzimləyəcəksiniz."
                  : activeTemplate.score_rule_slug
                    ? "Bal cədvəli və kitabça bölmələri seçilmiş formata görə açılacaq."
                    : null}
              </p>
            </div>
          ) : null}

          {isAdmin ? (
          <ExamCreateBookletPanel
            key={String(scoringProfileId || "none")}
            profileSubjects={(selectedProfile?.formula_config.subjects ?? [])
              .filter((row) => String(row.code || "").trim())
              .map((row) => ({
                code: String(row.code).trim(),
                title: String(row.title || row.code).trim(),
              }))}
            disabled={isPending}
            allowPdfAnalyze={!isOnline && createIntent !== "questions"}
            onPicked={(file) => {
              setBookletGate(null);
              setBookletWaiting(Boolean(file));
              if (file) onBookletPackChange?.(null);
            }}
            onBusyChange={setBookletBusy}
            onPackChange={(pack) => {
              if (!pack) {
                setBookletWaiting(false);
                setBookletGate(null);
                onBookletPackChange?.(null);
                return;
              }
              const draft = pack.draft;
              setBookletWaiting(false);
              setBookletGate(null);
              skipKindSync.current = true;
              subjectsEdited.current = true;
              kindEdited.current = true;
              setValue("question_count", draft.question_count);
              setValue("options_per_question", draft.options_per_question);
              if (createIntent === "questions") {
                const first = draft.subjects[0]?.title?.trim();
                const curTitle = String(watch("title") || "").trim();
                if (!curTitle) {
                  setValue("title", first ? `${first} — AI` : "AI ilə sual");
                }
              }
              setValue(
                "content_mode",
                pack.source === "ai" || isOnline ? "questions" : "answer_key_only",
              );
              setDraftSubjects(
                draft.subjects.map((row) => ({
                  code: row.code,
                  title: row.title,
                  count: Math.max(1, row.to_q - row.from_q + 1),
                })),
              );
              onKindRunsChange?.(
                draft.kind_runs.map((row) => {
                  const qtype =
                    row.qtype === "choice_group" ||
                    row.qtype === "grid_in" ||
                    row.qtype === "essay" ||
                    row.qtype === "tf"
                      ? row.qtype
                      : "mcq";
                  const run: KindRun = { from_q: row.from_q, to_q: row.to_q, qtype };
                  if (qtype === "choice_group") {
                    run.parts = row.parts;
                    run.choices = row.choices;
                  }
                  if (qtype === "essay" && row.lines) run.lines = row.lines;
                  return run;
                }),
              );
              onBookletPackChange?.(pack);
            }}
          />
          ) : null}

          {examCategory === "qebul" ? (
            <div className="rounded-[14px] bg-[#f2f2f7]/80 px-3.5 py-3 ring-1 ring-slate-200/70">
              <p className="text-[11px] font-semibold uppercase tracking-wide text-[#6e6e73]">
                İxtisas qrupu / altqrup
              </p>
              <p className="mt-1 text-[12px] text-[#6e6e73]">
                DİM qəbul II mərhələ: qrup və altqrup fənləri avtomatik gəlir; DT+TC-də əlavə Coğrafiya
                açılır.
              </p>
              <div className={`${segTrack} mt-2 flex-wrap`}>
                {DIM_QEBUL_GROUPS.map((g) => (
                  <button
                    key={g.id}
                    type="button"
                    className={segBtn(dimPick.groupId === g.id)}
                    onClick={() => selectDimGroup(g.id)}
                  >
                    {g.id}
                  </button>
                ))}
              </div>
              {dimGroup?.hasAltqrup ? (
                <div className={`${segTrack} mt-2 flex-wrap`}>
                  {dimGroup.altqrups.map((a) => (
                    <button
                      key={a.id}
                      type="button"
                      className={segBtn(dimPick.altqrupId === a.id)}
                      onClick={() => selectDimAltqrup(a.id)}
                    >
                      {a.label}
                    </button>
                  ))}
                </div>
              ) : dimGroup ? (
                <p className="mt-2 text-[12px] text-[#6e6e73]">Bu qrupda altqrup yoxdur.</p>
              ) : (
                <p className="mt-2 text-[12px] text-amber-700">Yuxarıdan ixtisas qrupunu seçin.</p>
              )}
              {dimGroup?.note ? (
                <p className="mt-2 text-[12px] text-[#6e6e73]">{dimGroup.note}</p>
              ) : null}
              {dimGroup && dimPick.altqrupId
                ? (() => {
                    const alt = dimGroup.altqrups.find((a) => a.id === dimPick.altqrupId);
                    if (!alt) return null;
                    return (
                      <p className="mt-1.5 text-[12px] text-[#1d1d1f]">
                        Fənlər: {alt.subjects.join(", ")}
                        {alt.extraSubjects?.length
                          ? ` · əlavə: ${alt.extraSubjects.join(", ")}`
                          : ""}
                        {alt.hint ? ` — ${alt.hint}` : ""}
                      </p>
                    );
                  })()
                : null}
            </div>
          ) : null}

          {/* AI yolu: Fənlər / sual tipi / başlıq UI gizlidir — state və AI pack yazması qalır. */}
          {createIntent !== "questions" ? (
          <div className="rounded-[14px] bg-[#f2f2f7]/80 px-3.5 py-3 ring-1 ring-slate-200/70">
            <div className="flex items-start justify-between gap-2">
              <div>
                <p className="text-[11px] font-semibold uppercase tracking-wide text-[#6e6e73]">Fənlər</p>
                <p className="mt-1 text-[12px] text-[#6e6e73]">
                  Adı dəyişin, ↑↓ ilə sıralayın, əlavə edin və ya silin. Sual nömrələri avtomatik yığılır.
                </p>
              </div>
              <button
                type="button"
                className="shrink-0 rounded-[10px] bg-white px-2.5 py-1.5 text-[12px] font-semibold text-[#1d1d1f] shadow-sm ring-1 ring-slate-200/80"
                onClick={addDraftSubject}
              >
                + Fənn
              </button>
            </div>
            {draftSubjects.length === 0 ? (
              <p className="mt-2 text-[13px] text-amber-800">
                Hələ fənn yoxdur — «+ Fənn» ilə əlavə edin (və ya yuxarıdan profil/şablon seçin).
              </p>
            ) : (
              <ul className="mt-2 space-y-1.5">
                {draftSubjects.map((row, index) => {
                  const range = orderedRanges[index];
                  return (
                    <li
                      key={`${row.code}-${index}`}
                      className="flex flex-wrap items-center gap-2 rounded-[10px] bg-white px-2 py-1.5"
                    >
                      <span className="flex flex-col">
                        <button
                          type="button"
                          className="px-1 text-[11px] leading-none text-[#6e6e73] disabled:opacity-30"
                          disabled={index === 0}
                          aria-label={`${row.title || row.code} yuxarı`}
                          onClick={() => moveSubject(index, -1)}
                        >
                          ↑
                        </button>
                        <button
                          type="button"
                          className="px-1 text-[11px] leading-none text-[#6e6e73] disabled:opacity-30"
                          disabled={index === draftSubjects.length - 1}
                          aria-label={`${row.title || row.code} aşağı`}
                          onClick={() => moveSubject(index, 1)}
                        >
                          ↓
                        </button>
                      </span>
                      <input
                        className="min-w-0 flex-1 rounded-[8px] border border-slate-200/80 bg-[#fafafa] px-2 py-1 text-[13px] font-medium text-[#1d1d1f]"
                        value={row.title}
                        placeholder="Fənn adı"
                        onChange={(e) => updateDraftSubject(index, { title: e.target.value })}
                      />
                      <input
                        className="w-14 rounded-[8px] border border-slate-200/80 bg-[#fafafa] px-1.5 py-1 text-center font-mono text-[12px] text-[#1d1d1f]"
                        type="number"
                        min={1}
                        title="Sual sayı"
                        value={row.count}
                        onChange={(e) =>
                          updateDraftSubject(index, {
                            count: Math.max(1, Math.floor(Number(e.target.value) || 1)),
                          })
                        }
                      />
                      <span className="shrink-0 font-mono text-[11px] text-[#6e6e73]">
                        {range ? `${range.from_q}–${range.to_q}` : "—"}
                      </span>
                      {row.is_extra ? (
                        <span className="text-[11px] font-semibold text-amber-700">əlavə</span>
                      ) : null}
                      <button
                        type="button"
                        className="rounded-[8px] px-2 py-1 text-[12px] font-semibold text-rose-700 hover:bg-rose-50"
                        onClick={() => removeDraftSubject(index)}
                      >
                        Sil
                      </button>
                    </li>
                  );
                })}
              </ul>
            )}
          </div>
          ) : null}

          {createIntent !== "questions" && onKindRunsChange ? (
            <QuestionKindList
              runs={kindRuns}
              questionCount={
                orderedRanges.length
                  ? orderedRanges[orderedRanges.length - 1].to_q
                  : Number(questionCount) ||
                    (kindRuns.length ? kindRuns[kindRuns.length - 1].to_q : 1)
              }
              onChange={(next) => {
                kindEdited.current = true;
                onKindRunsChange(next);
              }}
            />
          ) : null}

          {createIntent !== "questions" ? (
          <label className={examLabel}>
            Başlıq
            <input className={examInput} placeholder="Riyaziyyat — buraxılış" {...register("title", { required: true })} />
          </label>
          ) : (
            <input type="hidden" {...register("title", { required: true })} />
          )}

          {createIntent !== "questions" && showQuestionCount ? (
            <label className={examLabel}>
              Sual sayı
              <input className={examInput} type="number" min={1} {...register("question_count", { valueAsNumber: true })} />
            </label>
          ) : (
            <input type="hidden" {...register("question_count", { valueAsNumber: true })} />
          )}

          {intentIsOnline || isOnline ? (
            <div className="space-y-3 rounded-[12px] bg-[#f2f2f7]/70 p-3">
              <label className={examLabel}>
                Müddət (dəqiqə)
                <input
                  className={examInput}
                  type="number"
                  min={1}
                  required={isOnline}
                  {...register("duration_minutes", { valueAsNumber: true })}
                />
              </label>
              {!isAnytime ? (
                <div className={examFieldGrid(2)}>
                  <label className={examLabel}>
                    Başlama
                    <input className={examInput} type="datetime-local" required={isOnline} {...register("scheduled_at")} />
                  </label>
                  <label className={examLabel}>
                    Bitmə
                    <input className={examInput} type="datetime-local" required={isOnline} {...register("ends_at")} />
                  </label>
                </div>
              ) : (
                <label className={examLabel}>
                  Son iştirak (istəyə bağlı)
                  <input className={examInput} type="datetime-local" {...register("ends_at")} />
                </label>
              )}
              <p className="text-[12px] text-[#6e6e73]">
                Vaxtsız rejim və digər onlayn seçimlər «Əlavə parametrlər»dədir.
              </p>
            </div>
          ) : null}

          {!isOnline && !intentLocksContent ? (
            <div>
              <p className={`${examLabel} mb-1.5`}>Məzmun</p>
              <div className={segTrack}>
                <button
                  type="button"
                  className={segBtn(contentMode === "answer_key_only")}
                  onClick={() => setValue("content_mode", "answer_key_only")}
                >
                  Hazır kitabça
                </button>
                <button
                  type="button"
                  className={segBtn(contentMode === "questions")}
                  onClick={() => setValue("content_mode", "questions")}
                >
                  Suallar sistemdə
                </button>
              </div>
              <p className="mt-1.5 text-[12px] font-normal text-[#6e6e73]">
                {contentMode === "answer_key_only"
                  ? "Sual mətni lazım deyil — hər sualın düzgün bəndini açarda seçəcəksiniz."
                  : "AI / Word / əl ilə sual əlavə edin."}
              </p>
              <input type="hidden" {...register("content_mode")} />
            </div>
          ) : (
            <input type="hidden" {...register("content_mode")} />
          )}

          <div className="flex flex-wrap items-center gap-3 pt-1">
            <button type="submit" disabled={isPending || bookletBusy} className={examPrimaryBtn}>
              {isPending ? "Yaradılır…" : "Yarat"}
            </button>
            {createIntent !== "questions" && onBackToChooser ? (
              <button
                type="button"
                className="text-[13px] font-medium text-[#007aff] hover:underline"
                onClick={onBackToChooser}
              >
                ← Başqa yol seç
              </button>
            ) : null}
            {bookletGate ? (
              <p className="w-full max-w-xl text-[13px] text-red-600">{bookletGate}</p>
            ) : null}
            {isError ? (
              <p className="w-full max-w-xl whitespace-pre-wrap text-[13px] text-red-600">
                {errorMessage?.trim() || "Yaratma xətası."}
              </p>
            ) : null}
          </div>
        </div>
      </div>

      {/* AI yolu: əlavə parametrlər UI gizlidir — forma field-ləri kodda qalır. */}
      <details
        className={extraDetails}
        open={createIntent === "questions" ? false : extrasOpen}
        hidden={createIntent === "questions"}
        onToggle={(e) => setExtrasOpen(e.currentTarget.open)}
      >
        <summary className={extraSummary}>
          Əlavə parametrlər
          <span className="text-[15px] text-[#8e8e93] transition group-open:rotate-90">›</span>
        </summary>
        <div className={`${examSectionBody} space-y-4 border-t border-slate-100`}>
          <div className={examFieldGrid(2)}>
            <label className={examLabel}>
              Növ
              <select
                className={examInput}
                value={examCategory}
                onChange={(e) => {
                  setValue("exam_category", e.target.value);
                  setValue("scoring_profile_id", "");
                }}
              >
                {examTypes.map((t) => (
                  <option key={t.id} value={t.slug}>
                    {t.label}
                  </option>
                ))}
                {!examTypes.length
                  ? Object.entries(typeLabels).map(([k, label]) => (
                      <option key={k} value={k}>
                        {label}
                      </option>
                    ))
                  : null}
              </select>
            </label>
            <label className={examLabel}>
              Hesablama
              <select
                className={examInput}
                value={scoringProfileId === "" ? "" : String(scoringProfileId)}
                onChange={(e) => {
                  const v = e.target.value;
                  if (v === "") {
                    setValue("scoring_profile_id", "");
                    return;
                  }
                  const id = Number(v);
                  setValue("scoring_profile_id", id);
                  setValue("use_dim_preset", false);
                  const picked = (profilesQuery.data ?? []).find((p) => p.id === id);
                  if (picked?.category && picked.category !== examCategory) {
                    setValue("exam_category", picked.category);
                  }
                }}
                disabled={profilesQuery.isLoading}
              >
                <option value="">
                  {profilesQuery.isLoading
                    ? "Yüklənir…"
                    : profilesMerged.length
                      ? "Sonra seçəcəyəm"
                      : "Profil tapılmadı"}
                </option>
                {profilesMerged.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name}
                    {showCategoryInProfileLabel && typeLabels[p.category]
                      ? ` · ${typeLabels[p.category]}`
                      : ""}
                    {p.is_builtin ? " · standart" : ""}
                  </option>
                ))}
              </select>
              {profilesQuery.isError ? (
                <span className="mt-1 block text-[12px] font-normal text-red-600">
                  Profillər yüklənmədi — səhifəni yeniləyin.
                </span>
              ) : profilesMerged.length === 0 && !profilesQuery.isLoading ? (
                <span className="mt-1 block text-[12px] font-normal text-[#8e8e93]">
                  Aktiv profil yoxdur.
                </span>
              ) : null}
            </label>
            <label className={examLabel}>
              Hesablama kodu
              <select
                className={examInput}
                value={scoreRules.some((r) => r.slug === scoreRuleSlug) ? scoreRuleSlug : ""}
                onChange={(e) => {
                  const slug = e.target.value;
                  setValue("score_rule_slug", slug);
                  if (slug) setValue("manual_scoring", false);
                }}
              >
                <option value="">Əl ilə / kodsuz</option>
                {scoreRules.map((r) => (
                  <option key={r.slug} value={r.slug}>
                    {r.name} ({r.slug})
                    {r.grades.length ? ` · ${r.grades.join(", ")}-ci sinif` : ""}
                  </option>
                ))}
              </select>
              {scoreRuleSlug && !scoreRules.some((r) => r.slug === scoreRuleSlug) ? (
                <span className="mt-1 block text-[12px] font-normal text-red-600">
                  «{scoreRuleSlug}» tanınmır. Siyahıdan seçin.
                </span>
              ) : (
                <span className="mt-1 block text-[12px] font-normal text-[#8e8e93]">
                  Sinif və DİM cədvəli yalnız bu kodlarla açılır.
                </span>
              )}
            </label>
          </div>

          <div>
            <p className={`${examLabel} mb-1.5`}>Keçirilmə</p>
            <div className={segTrack}>
              {(
                [
                  { value: "in_person" as const, title: "Əyani" },
                  ...(isAdmin
                    ? ([
                        { value: "online" as const, title: "Onlayn" },
                        { value: "hybrid" as const, title: "Hibrid" },
                      ] as const)
                    : []),
                ] as const
              ).map((opt) => (
                <button
                  key={opt.value}
                  type="button"
                  className={segBtn(deliveryMode === opt.value)}
                  onClick={() => setValue("delivery_mode", opt.value)}
                >
                  {opt.title}
                </button>
              ))}
            </div>
          </div>

          {isOnline ? (
            <div>
              <p className={`${examLabel} mb-1.5`}>Vaxt</p>
              <div className={segTrack}>
                <button
                  type="button"
                  className={segBtn(scheduleKind === "fixed")}
                  onClick={() => setValue("schedule_kind", "fixed")}
                >
                  Planlı
                </button>
                <button
                  type="button"
                  className={segBtn(scheduleKind === "anytime")}
                  onClick={() => setValue("schedule_kind", "anytime")}
                >
                  Vaxtsız
                </button>
              </div>
            </div>
          ) : null}
          <input type="hidden" {...register("schedule_kind")} />

          {!isAnytime && !isOnline ? (
            <div className="space-y-3">
              <p className="text-[13px] text-[#6e6e73]">
                Tarix burada məcburi deyil — hər kurs öz keçirilmə gününü və saatını bilet tənzimləməsində yazar.
              </p>
              <div className={examFieldGrid(2)}>
                <label className={examLabel}>
                  Ümumi tarix (istəyə bağlı)
                  <input className={examInput} type="datetime-local" {...register("scheduled_at")} />
                </label>
                <label className={examLabel}>
                  Ümumi bitmə (istəyə bağlı)
                  <input className={examInput} type="datetime-local" {...register("ends_at")} />
                </label>
              </div>
            </div>
          ) : (
            <div className={examFieldGrid(2)}>
              {!isAnytime ? (
                <>
                  <label className={examLabel}>
                    Başlama
                    <input
                      className={examInput}
                      type="datetime-local"
                      required
                      {...register("scheduled_at")}
                    />
                  </label>
                  <label className={examLabel}>
                    Bitmə
                    <input
                      className={examInput}
                      type="datetime-local"
                      required
                      {...register("ends_at")}
                    />
                  </label>
                </>
              ) : (
                <label className={`${examLabel} sm:col-span-2`}>
                  Son iştirak (istəyə bağlı)
                  <input className={examInput} type="datetime-local" {...register("ends_at")} />
                </label>
              )}
            </div>
          )}

          <div className="space-y-3 rounded-[12px] bg-[#f2f2f7]/60 p-3">
            <p className="text-[13px] font-medium text-[#1d1d1f]">Məhsul / bilet</p>
            <p className="text-[12px] text-[#6e6e73]">
              Admin tarifi hər satılan bilet üçün kursun sizə ödəyəcəyi məbləğdir; kurslar bundan aşağı
              sata bilməz.
            </p>
            {umumiExam && isAdmin ? (
              <div className="flex items-center justify-between gap-3 rounded-[12px] bg-white px-3 py-2.5">
                <div className="min-w-0">
                  <p className="text-[15px] font-medium text-[#1d1d1f]">Kurslara satışa aç (reseller)</p>
                  <p className="text-[13px] text-[#6e6e73]">
                    Kurslar kassadan bilet satır; admin tarifi kurs formasında görünür.
                  </p>
                </div>
                <ToggleSwitch checked={resaleEnabled} onChange={(v) => setValue("resale_enabled", v)} />
              </div>
            ) : umumiExam && canCreateUmumi ? (
              <p className="text-[13px] text-[#6e6e73]">Ümumi imtahan — admin panelindən idarə olunur.</p>
            ) : null}

            {!umumiExam || isAdmin || canCreateUmumi ? (
              <label className={examLabel}>
                {isOnline
                  ? "Qiymət (AZN, 0 = ödənişsiz)"
                  : umumiExam
                    ? "Admin tarifi — kurs ödəyəcək (AZN)"
                    : "Rəsmi qiymət (AZN)"}
                <input
                  className={examInput}
                  type="number"
                  step="0.01"
                  min={0}
                  placeholder="0"
                  {...register("list_price_amount", { valueAsNumber: true })}
                />
              </label>
            ) : null}

            {umumiExam ? (
              <p className="text-[13px] text-[#6e6e73]">
                Kontingent kurslar bilet satanda təyin olunur — satış qədər kitabça və cavab kartı gedir.
              </p>
            ) : (
              <div className="space-y-3">
                <div className="flex items-center justify-between gap-3 rounded-[12px] bg-white px-3 py-2.5">
                  <p className="text-[15px] font-medium text-[#1d1d1f]">Bilet əlavə et</p>
                  <ToggleSwitch checked={addTicket} onChange={(v) => setValue("add_ticket", v)} aria-label="Bilet yarat" />
                </div>
                {addTicket ? (
                  <div className={examFieldGrid(2)}>
                    <label className={`${examLabel} sm:col-span-2`}>
                      Bilet adı
                      <input
                        className={examInput}
                        {...register("ticket_title", {
                          validate: (v) => !addTicket || (v && v.trim().length > 0) || "Mütləqdir"
                        })}
                      />
                    </label>
                    <label className={examLabel}>
                      Qiymət (AZN)
                      <input className={examInput} type="number" step="0.01" {...register("ticket_price", { valueAsNumber: true })} />
                      <span className="mt-1 block text-[12px] font-normal text-[#8e8e93]">
                        Pərakəndə qiymət rəsmi qiymətdən aşağı olmamalıdır (pərakəndə ≥ rəsmi).
                      </span>
                    </label>
                    <label className={examLabel}>
                      Kontingent
                      <input className={examInput} type="number" min={1} placeholder="Limitsiz" {...register("ticket_quota")} />
                    </label>
                    <label className={`${examLabel} sm:col-span-2`}>
                      Təsvir
                      <input className={examInput} {...register("ticket_description")} />
                    </label>
                  </div>
                ) : null}
              </div>
            )}
          </div>

          <label className={examLabel}>
            Təsvir
            <input className={examInput} placeholder="İstəyə bağlı" {...register("description")} />
          </label>

          {selectedProfile ? (
            <div className="overflow-x-auto rounded-[12px] bg-[#f2f2f7] p-3">
              <p className="text-[13px] font-medium text-[#1d1d1f]">{selectedProfile.name}</p>
              {selectedProfile.description ? (
                <p className="mt-1 text-[12px] text-[#6e6e73]">{selectedProfile.description}</p>
              ) : null}
              <table className="mt-2 w-full min-w-[320px] text-left text-[12px]">
                <thead>
                  <tr className="text-[#6e6e73]">
                    <th className="py-1 pr-2 font-medium">Fənn</th>
                    <th className="py-1 pr-2 font-medium">Çəki</th>
                    <th className="py-1 pr-2 font-medium">Üstünlük</th>
                    <th className="py-1 font-medium">Formula</th>
                  </tr>
                </thead>
                <tbody>
                  {(selectedProfile.formula_config.subjects ?? []).map((s) => (
                    <tr key={s.code} className="border-t border-white/80 text-[#1d1d1f]">
                      <td className="py-1 pr-2">{s.title || s.code}</td>
                      <td className="py-1 pr-2">{s.weight ?? 1}</td>
                      <td className="py-1 pr-2">{s.priority ?? "—"}</td>
                      <td className="py-1">{s.formula === "weighted_linear" ? "Çəkili" : "Sadə cəm"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : null}

          {!isOnline ? (
            <div>
              <button
                type="button"
                className="rounded-[12px] bg-[#e8e8ed] px-3 py-2 text-[13px] font-medium text-[#1d1d1f]"
                onClick={() => {
                  setValue("question_count", 30);
                  setValue("options_per_question", 4);
                  setValue("negative_marking", false);
                  setValue("negative_ratio", 0);
                  setValue("use_dim_preset", true);
                  setValue("exam_category", "buraxilis");
                  setValue("scoring_profile_id", "");
                }}
              >
                Standart buraxılış formatı (30 sual)
              </button>
            </div>
          ) : null}

          <div className={examFieldGrid(isOnline ? 2 : 3)}>
            <label className={examLabel}>
              Variant
              <input className={examInput} type="number" min={2} max={5} {...register("options_per_question", { valueAsNumber: true })} />
            </label>
            {!isOnline ? (
              <label className={examLabel}>
                Sütun
                <input className={examInput} type="number" min={1} max={4} {...register("columns_count", { valueAsNumber: true })} />
              </label>
            ) : (
              <label className={examLabel}>
                Müddət (dəqiqə) *
                <input
                  className={examInput}
                  type="number"
                  min={1}
                  max={600}
                  required={isOnline}
                  placeholder="90"
                  {...register("duration_minutes", {
                    setValueAs: (v) => (v === "" || v == null ? "" : Number(v)),
                  })}
                />
              </label>
            )}
          </div>

          {isOnline ? (
            <>
              <div className={examFieldGrid(2)}>
                <label className={examLabel}>
                  Maksimum tərk sayı
                  <input
                    className={examInput}
                    type="number"
                    min={0}
                    max={50}
                    placeholder="3"
                    {...register("max_leave_count", {
                      setValueAs: (v) => (v === "" || v == null ? "" : Number(v)),
                    })}
                  />
                </label>
                <label className={examLabel}>
                  Taymer
                  <select
                    className={examInput}
                    disabled={isAnytime}
                    {...register("timing_mode")}
                  >
                    <option value="sync">Sinxron — hamı eyni vaxtda</option>
                    <option value="flexible">Çevik — şagird öz startından</option>
                  </select>
                  {isAnytime ? (
                    <span className="mt-1 block text-[12px] font-normal text-[#8e8e93]">
                      Vaxtsız imtahanda avtomatik çevik taymer seçilir.
                    </span>
                  ) : null}
                </label>
                <label className={examLabel}>
                  Cəhd sayı
                  <input
                    className={examInput}
                    type="number"
                    min={1}
                    max={10}
                    {...register("max_attempts", { valueAsNumber: true })}
                  />
                </label>
                <label className={examLabel}>
                  Naviqasiya
                  <select className={examInput} {...register("navigation_mode")}>
                    <option value="free">Sərbəst (geri qayıtmaq olar)</option>
                    <option value="no_back">Geri qadağan (cavab kilidi)</option>
                  </select>
                </label>
                <label className={examLabel}>
                  Nəticə
                  <select className={examInput} {...register("results_policy")}>
                    <option value="immediate">Dərhal</option>
                    <option value="after_close">İmtahan bitəndən sonra</option>
                    <option value="manual">Admin əl ilə yayımla</option>
                  </select>
                </label>
                <label className={examLabel}>
                  Hovuzdan sual sayı
                  <input
                    className={examInput}
                    type="number"
                    min={1}
                    placeholder="Hamısı"
                    {...register("question_pool_size", {
                      setValueAs: (v) => (v === "" || v == null ? "" : Number(v)),
                    })}
                  />
                </label>
              </div>
              <div className="flex flex-wrap gap-4">
                <label className="flex items-center gap-2 text-[15px] text-[#1d1d1f]">
                  <input type="checkbox" {...register("shuffle_questions")} />
                  Sualları qarışdır
                </label>
                <label className="flex items-center gap-2 text-[15px] text-[#1d1d1f]">
                  <input type="checkbox" {...register("shuffle_options")} />
                  Variantları qarışdır
                </label>
              </div>
            </>
          ) : null}

          {!isOnline ? (
            <label className={examLabel}>
              Dizayn şablonu
              <select
                className={examInput}
                {...register("answer_sheet_preset_id", {
                  setValueAs: (v) => (v === "" ? "" : Number(v)),
                })}
              >
                <option value="">Sonradan seçəcəyəm</option>
                {sheetPresets.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name}
                    {p.course_id == null ? " — ümumi" : ""}
                  </option>
                ))}
              </select>
            </label>
          ) : null}

          <div className="flex items-center justify-between gap-3 rounded-[12px] bg-[#f2f2f7] px-3 py-2.5">
            <p className="text-[15px] font-medium text-[#1d1d1f]">Səhv cavab üçün mənfi bal</p>
            <ToggleSwitch
              checked={watch("negative_marking")}
              onChange={(v) => setValue("negative_marking", v)}
            />
          </div>
          {watch("negative_marking") ? (
            <label className={examLabel}>
              Mənfi nisbət (məs. 0.25)
              <input
                className={examInput}
                type="number"
                step="0.05"
                min={0}
                max={1}
                {...register("negative_ratio", { valueAsNumber: true })}
              />
            </label>
          ) : null}

          <div className={examFieldGrid(2)}>
            <label className={examLabel}>
              {umumiExam ? "Platform tavanı" : "Yer limiti"}
              <input className={examInput} type="number" min={1} placeholder="Limitsiz" {...register("seat_quota")} />
              {umumiExam ? (
                <span className="mt-1 block text-[12px] font-normal text-[#8e8e93]">
                  İstəyə bağlı — bütün kursların ümumi satış limiti. Boş = limitsiz.
                </span>
              ) : null}
            </label>
            {!isOnline ? (
              <>
                <label className={examLabel}>
                  Şəhər
                  <input className={examInput} placeholder="Bakı" {...register("city")} />
                </label>
                <label className={examLabel}>
                  Məkan
                  <input className={examInput} placeholder="Mərkəz" {...register("venue")} />
                </label>
              </>
            ) : null}
          </div>
        </div>
      </details>
    </form>
  );
}
