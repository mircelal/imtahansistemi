import type { ExamScoringProfile } from "../../api/examScoringProfiles";

/** UI qrupu — chooser bölmələri. */
export type AzTemplateGroup = "buraxilis" | "sinif" | "kurs" | "qebul" | "other";

/** Azərbaycan kağız/OMR axını üçün hazır şablon. */
export type AzExamTemplate = {
  id: string;
  title: string;
  subtitle: string;
  badge?: string;
  group: AzTemplateGroup;
  /** booklet = hazır kitabça (AKO); questions = sual mətni; online = onlayn */
  intent: "booklet" | "questions" | "online";
  exam_category: string;
  question_count: number;
  options_per_question: number;
  use_dim_preset: boolean;
  /** Builtin profil id — varsa create-də göndərilir (sual sayı profilə görə yenilənə bilər) */
  scoring_profile_id: number | "";
  /** formula_config.slug ilə profil tapılır (id hardcode-dan üstün) */
  scoring_profile_slug?: string;
  /** Kod qaydası — kart quruluşu və bal cədvəli (profil id-dən üstün) */
  score_rule_slug?: string;
  grade_level?: number | null;
  /** true: aşağı sinif / sərbəst — avtomatik cədvəl tətbiq olunmur */
  manual_scoring?: boolean;
  content_mode: "questions" | "answer_key_only";
  delivery_mode: "in_person" | "online";
  suggested_title: string;
  /** Sual sayı əl ilə dəyişilsin */
  allowCustomCount: boolean;
};

/**
 * Statik şablonlar — DİM modelləri + kurs/məktəb praktikası.
 *
 * Mənbə (2024–2026 DİM):
 * - 9-cu buraxılış: 81 (Az 30 + Riyaz 25 + Xarici 26)
 * - 11-ci buraxılış / qəbul I: 85 (Az 30 + Riyaz 25 + Xarici 30)
 * - Blok / qəbul II: 90 (3×30), qapalıda adətən 5 variant
 */
export const AZ_STATIC_TEMPLATES: AzExamTemplate[] = [
  // —— Buraxılış (DİM) ——
  {
    id: "buraxilis_9_81",
    title: "9-cu sinif buraxılış",
    subtitle: "81 tapşırıq · xarici dil 1–26, tədris dili 27–56, riyaziyyat 57–81 · DİM modeli",
    badge: "DİM",
    group: "buraxilis",
    intent: "booklet",
    exam_category: "buraxilis",
    question_count: 81,
    options_per_question: 5,
    use_dim_preset: false,
    scoring_profile_id: "",
    scoring_profile_slug: "buraxilis_9",
    score_rule_slug: "buraxilis_9",
    grade_level: 9,
    content_mode: "answer_key_only",
    delivery_mode: "in_person",
    suggested_title: "9-cu sinif buraxılış sınağı",
    allowCustomCount: false,
  },
  {
    id: "buraxilis_10_dim",
    title: "10-cu sinif DİM",
    subtitle: "81 tapşırıq · 10–11 cavab kartı · xarici dil 1–26, tədris dili 27–56, riyaziyyat 57–81",
    badge: "DİM",
    group: "buraxilis",
    intent: "booklet",
    exam_category: "buraxilis",
    question_count: 81,
    options_per_question: 5,
    use_dim_preset: false,
    scoring_profile_id: "",
    scoring_profile_slug: "buraxilis_10",
    score_rule_slug: "buraxilis_10",
    grade_level: 10,
    content_mode: "answer_key_only",
    delivery_mode: "in_person",
    suggested_title: "10-cu sinif DİM sınağı",
    allowCustomCount: false,
  },
  {
    id: "buraxilis_11_dim",
    title: "11-ci sinif DİM",
    subtitle: "81 tapşırıq · 10–11 cavab kartı · xarici dil 1–26, tədris dili 27–56, riyaziyyat 57–81",
    badge: "DİM",
    group: "buraxilis",
    intent: "booklet",
    exam_category: "buraxilis",
    question_count: 81,
    options_per_question: 5,
    use_dim_preset: false,
    scoring_profile_id: "",
    scoring_profile_slug: "buraxilis_11_format",
    score_rule_slug: "buraxilis_11_format",
    grade_level: 11,
    content_mode: "answer_key_only",
    delivery_mode: "in_person",
    suggested_title: "11-ci sinif DİM sınağı",
    allowCustomCount: false,
  },
  {
    id: "buraxilis_11_85",
    title: "11-ci sinif buraxılış (85)",
    subtitle: "85 tapşırıq · qəbul I cədvəli · kart formatından ayrı",
    badge: "DİM",
    group: "buraxilis",
    intent: "booklet",
    exam_category: "buraxilis",
    question_count: 85,
    options_per_question: 5,
    use_dim_preset: false,
    scoring_profile_id: 1,
    scoring_profile_slug: "buraxilis_11",
    content_mode: "answer_key_only",
    delivery_mode: "in_person",
    suggested_title: "11-ci sinif buraxılış sınağı",
    allowCustomCount: false,
  },
  {
    id: "buraxilis_fenn_30",
    title: "Buraxılış — tək fənn",
    subtitle: "30 sual · bir fənn sınağı · DİM xal cədvəli (OMR)",
    badge: "Tövsiyə",
    group: "buraxilis",
    intent: "booklet",
    exam_category: "buraxilis",
    question_count: 30,
    options_per_question: 5,
    use_dim_preset: true,
    scoring_profile_id: "",
    content_mode: "answer_key_only",
    delivery_mode: "in_person",
    suggested_title: "Buraxılış fənn sınağı",
    allowCustomCount: false,
  },

  // —— Sinif / məktəb ——
  {
    id: "sinif_5_6",
    title: "5–6-cı sinif",
    subtitle: "20 sual · ibtidai/orta mərhələ sınağı",
    group: "sinif",
    intent: "booklet",
    exam_category: "sinif",
    question_count: 20,
    options_per_question: 4,
    use_dim_preset: false,
    scoring_profile_id: "",
    manual_scoring: true,
    content_mode: "answer_key_only",
    delivery_mode: "in_person",
    suggested_title: "5–6-cı sinif sınağı",
    allowCustomCount: true,
  },
  {
    id: "sinif_7_8",
    title: "7–8-ci sinif",
    subtitle: "25 sual · məktəbdaxili / rüb sınağı",
    group: "sinif",
    intent: "booklet",
    exam_category: "sinif",
    question_count: 25,
    options_per_question: 4,
    use_dim_preset: false,
    scoring_profile_id: "",
    manual_scoring: true,
    content_mode: "answer_key_only",
    delivery_mode: "in_person",
    suggested_title: "7–8-ci sinif sınağı",
    allowCustomCount: true,
  },
  {
    id: "sinif_9",
    title: "9-cu sinif sınağı",
    subtitle: "30 sual · buraxılışa hazırlıq (tək fənn / monitorinq)",
    badge: "Sinif",
    group: "sinif",
    intent: "booklet",
    exam_category: "sinif",
    question_count: 30,
    options_per_question: 5,
    use_dim_preset: false,
    scoring_profile_id: "",
    content_mode: "answer_key_only",
    delivery_mode: "in_person",
    suggested_title: "9-cu sinif sınağı",
    allowCustomCount: true,
  },
  {
    id: "sinif_10_11",
    title: "10–11-ci sinif",
    subtitle: "30 sual · lisey / abituriyent hazırlığı",
    group: "sinif",
    intent: "booklet",
    exam_category: "sinif",
    question_count: 30,
    options_per_question: 5,
    use_dim_preset: false,
    scoring_profile_id: "",
    content_mode: "answer_key_only",
    delivery_mode: "in_person",
    suggested_title: "10–11-ci sinif sınağı",
    allowCustomCount: true,
  },
  {
    id: "monitorinq_iv",
    title: "IV sinif monitorinq (ARTİ)",
    subtitle: "60 sual · tədris dili + riyaziyyat · hər düzgün 1 bal (maks 60)",
    badge: "ARTİ",
    group: "sinif",
    intent: "booklet",
    exam_category: "sinif",
    grade_level: 4,
    question_count: 60,
    options_per_question: 4,
    use_dim_preset: false,
    scoring_profile_id: "",
    scoring_profile_slug: "monitorinq_iv",
    score_rule_slug: "monitorinq_iv",
    content_mode: "answer_key_only",
    delivery_mode: "in_person",
    suggested_title: "IV sinif monitorinq",
    allowCustomCount: false,
  },
  {
    id: "monitorinq_vi",
    title: "VI sinif monitorinq (ARTİ)",
    subtitle: "75 sual · dil + təbiət + riyaziyyat · hər düzgün 1 bal (maks 75)",
    badge: "ARTİ",
    group: "sinif",
    intent: "booklet",
    exam_category: "sinif",
    grade_level: 6,
    question_count: 75,
    options_per_question: 4,
    use_dim_preset: false,
    scoring_profile_id: "",
    scoring_profile_slug: "monitorinq_vi",
    score_rule_slug: "monitorinq_vi",
    content_mode: "answer_key_only",
    delivery_mode: "in_person",
    suggested_title: "VI sinif monitorinq",
    allowCustomCount: false,
  },
  {
    id: "monitorinq_4",
    title: "3–4-cü sinif (4 fənn)",
    subtitle: "60 tapşırıq · hər fənn 15 · hər düzgün 1 bal (maks 60)",
    badge: "Sinif",
    group: "sinif",
    intent: "booklet",
    exam_category: "sinif",
    question_count: 60,
    options_per_question: 5,
    use_dim_preset: false,
    scoring_profile_id: "",
    scoring_profile_slug: "monitorinq_4",
    score_rule_slug: "monitorinq_4",
    content_mode: "answer_key_only",
    delivery_mode: "in_person",
    suggested_title: "3–4-cü sinif sınağı",
    allowCustomCount: false,
  },
  {
    id: "monitorinq_6",
    title: "5–8-ci sinif (6 fənn)",
    subtitle: "60 tapşırıq · hər fənn 10 · hər düzgün 1 bal (maks 60)",
    badge: "Sinif",
    group: "sinif",
    intent: "booklet",
    exam_category: "sinif",
    question_count: 60,
    options_per_question: 5,
    use_dim_preset: false,
    scoring_profile_id: "",
    scoring_profile_slug: "monitorinq_6",
    score_rule_slug: "monitorinq_6",
    content_mode: "answer_key_only",
    delivery_mode: "in_person",
    suggested_title: "5–8-ci sinif sınağı",
    allowCustomCount: false,
  },
  {
    id: "sinif_monitorinq",
    title: "Monitorinq / diaqnostika",
    subtitle: "40 sual · öz bal parametrləriniz (avtomatik cədvəl yoxdur)",
    manual_scoring: true,
    group: "sinif",
    intent: "booklet",
    exam_category: "sinif",
    question_count: 40,
    options_per_question: 4,
    use_dim_preset: false,
    scoring_profile_id: "",
    content_mode: "answer_key_only",
    delivery_mode: "in_person",
    suggested_title: "Monitorinq sınağı",
    allowCustomCount: true,
  },

  // —— Kurs / hazırlıq mərkəzi ——
  {
    id: "kurs_fenn_20",
    title: "Kurs — qısa fənn",
    subtitle: "20 sual · həftəlik / mövzu sınağı",
    group: "kurs",
    intent: "booklet",
    exam_category: "custom",
    question_count: 20,
    options_per_question: 4,
    use_dim_preset: false,
    scoring_profile_id: "",
    content_mode: "answer_key_only",
    delivery_mode: "in_person",
    suggested_title: "Kurs fənn sınağı",
    allowCustomCount: true,
  },
  {
    id: "kurs_fenn_30",
    title: "Kurs — fənn sınağı",
    subtitle: "30 sual · ən çox işlədilən kurs formatı",
    badge: "Kurs",
    group: "kurs",
    intent: "booklet",
    exam_category: "custom",
    question_count: 30,
    options_per_question: 5,
    use_dim_preset: false,
    scoring_profile_id: "",
    content_mode: "answer_key_only",
    delivery_mode: "in_person",
    suggested_title: "Kurs fənn sınağı",
    allowCustomCount: true,
  },
  {
    id: "kurs_ayliq_40",
    title: "Kurs — aylıq sınaq",
    subtitle: "40 sual · aylıq və ya mərhələ yekunu",
    group: "kurs",
    intent: "booklet",
    exam_category: "custom",
    question_count: 40,
    options_per_question: 5,
    use_dim_preset: false,
    scoring_profile_id: "",
    content_mode: "answer_key_only",
    delivery_mode: "in_person",
    suggested_title: "Aylıq kurs sınağı",
    allowCustomCount: true,
  },
  {
    id: "kurs_blok_90",
    title: "Blok sınağı (3 fənn)",
    subtitle: "90 sual · 3×30 · qəbul II mərhələ formatı",
    badge: "Blok",
    group: "kurs",
    intent: "booklet",
    exam_category: "blok",
    question_count: 90,
    options_per_question: 5,
    use_dim_preset: false,
    scoring_profile_id: "",
    scoring_profile_slug: "blok",
    score_rule_slug: "blok",
    content_mode: "answer_key_only",
    delivery_mode: "in_person",
    suggested_title: "Blok sınağı",
    allowCustomCount: false,
  },

  // —— Digər ——
  {
    id: "serbest_omr",
    title: "Sərbəst",
    subtitle: "Xüsusi format — sual sayını özünüz seçin",
    group: "other",
    intent: "booklet",
    exam_category: "custom",
    question_count: 25,
    options_per_question: 4,
    use_dim_preset: false,
    scoring_profile_id: "",
    content_mode: "answer_key_only",
    delivery_mode: "in_person",
    suggested_title: "Sınaq imtahanı",
    allowCustomCount: true,
  },
];

export const AZ_TEMPLATE_GROUP_LABELS: Record<AzTemplateGroup, string> = {
  buraxilis: "Buraxılış (DİM)",
  sinif: "Sinif / məktəb",
  kurs: "Kurs / hazırlıq mərkəzi",
  qebul: "Qəbul (ixtisas qrupları)",
  other: "Digər",
};

export function azTemplatesByGroup(group: AzTemplateGroup): AzExamTemplate[] {
  return AZ_STATIC_TEMPLATES.filter((t) => t.group === group);
}

/** Qəbul ixtisas qrupları — scoring profile-lərdən. */
export function azTemplatesFromProfiles(profiles: ExamScoringProfile[]): AzExamTemplate[] {
  return profiles
    .filter((p) => p.is_active && p.category === "qebul")
    .sort((a, b) => a.id - b.id)
    .map((p) => {
      const fc = p.formula_config || {};
      const qc = Number(fc.question_count) > 0 ? Number(fc.question_count) : 90;
      const opts = Number(fc.options_per_question) > 0 ? Number(fc.options_per_question) : 5;
      const subjCount = Array.isArray(fc.subjects) ? fc.subjects.length : 3;
      const extras = Array.isArray(fc.extra_subject_codes) ? fc.extra_subject_codes.length : 0;
      const short =
        p.name
          .replace(/^Qəbul imtahanı\s*[—–-]?\s*/i, "")
          .replace(/\s+/g, " ")
          .trim() || p.name;
      const alt = fc.altqrup ? String(fc.altqrup) : null;
      const groupLabel = fc.ixtisas_qrup ? `${fc.ixtisas_qrup} qrup` : null;
      const bits = [
        `${qc} sual`,
        extras > 0
          ? `${subjCount - extras} əsas + ${extras} əlavə fənn`
          : `${subjCount} fənn × 30`,
        alt ? `altqrup: ${alt}` : groupLabel,
      ].filter(Boolean);
      return {
        id: `profile_${p.id}`,
        title: short.length > 42 ? `${short.slice(0, 40)}…` : short,
        subtitle: bits.join(" · "),
        badge: "Qəbul",
        group: "qebul" as const,
        intent: "booklet" as const,
        exam_category: "qebul",
        question_count: qc,
        options_per_question: opts,
        use_dim_preset: false,
        scoring_profile_id: p.id,
        content_mode: "answer_key_only" as const,
        delivery_mode: "in_person" as const,
        suggested_title: short,
        allowCustomCount: false,
      };
    });
}

export function findAzTemplate(
  id: string | null | undefined,
  profiles: ExamScoringProfile[] = [],
): AzExamTemplate | null {
  if (!id) return null;
  // Köhnə URL-lər
  if (id === "buraxilis_omr_30") {
    return AZ_STATIC_TEMPLATES.find((t) => t.id === "buraxilis_fenn_30") ?? null;
  }
  if (id === "blok_omr") {
    return AZ_STATIC_TEMPLATES.find((t) => t.id === "kurs_blok_90") ?? null;
  }
  if (id === "sinif_omr") {
    return AZ_STATIC_TEMPLATES.find((t) => t.id === "sinif_9") ?? null;
  }
  const staticHit = AZ_STATIC_TEMPLATES.find((t) => t.id === id);
  if (staticHit) return staticHit;
  return azTemplatesFromProfiles(profiles).find((t) => t.id === id) ?? null;
}

export type TemplateFormPatch = {
  title: string;
  question_count: number;
  options_per_question: number;
  use_dim_preset: boolean;
  exam_category: string;
  scoring_profile_id: number | "";
  content_mode: "questions" | "answer_key_only";
  delivery_mode: "in_person" | "online" | "hybrid";
  negative_marking: boolean;
  negative_ratio: number;
  score_rule_slug: string;
  grade_level: number | "";
  manual_scoring: boolean;
};

export function resolveTemplateScoringProfileId(
  t: AzExamTemplate,
  profiles: ExamScoringProfile[] = [],
): number | "" {
  const matchSlug = (slug: string | undefined | null) => {
    if (!slug) return undefined;
    return profiles.find((p) => String(p.formula_config?.slug || "") === slug);
  };
  const byExplicit = matchSlug(t.scoring_profile_slug);
  if (byExplicit) return byExplicit.id;
  // score_rule_slug ilə eyni builtin profil (blok, buraxilis_9, …)
  const byRule = matchSlug(t.score_rule_slug);
  if (byRule) return byRule.id;
  if (t.scoring_profile_id !== "" && t.scoring_profile_id != null) {
    return t.scoring_profile_id;
  }
  return "";
}

export function templateToFormPatch(
  t: AzExamTemplate,
  existingTitle?: string,
  profiles: ExamScoringProfile[] = [],
): TemplateFormPatch {
  const title =
    existingTitle && existingTitle.trim() && existingTitle.trim() !== "Yeni imtahan"
      ? existingTitle
      : t.suggested_title;
  return {
    title,
    question_count: t.question_count,
    options_per_question: t.options_per_question,
    use_dim_preset: t.use_dim_preset,
    exam_category: t.exam_category,
    scoring_profile_id: resolveTemplateScoringProfileId(t, profiles),
    content_mode: t.content_mode,
    delivery_mode: t.delivery_mode,
    negative_marking: false,
    negative_ratio: 0,
    score_rule_slug: t.manual_scoring ? "" : t.score_rule_slug || "",
    grade_level: t.grade_level ?? "",
    manual_scoring: Boolean(t.manual_scoring),
  };
}
