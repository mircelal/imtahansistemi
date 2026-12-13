/** Paylaşılan imtahan sihirbazı addım etiketləri və qısa təsvirlər */
export const examWizardStepMeta = [
  {
    label: "İmtahan",
    description: "Ad və əsas parametrlər.",
  },
  {
    label: "Suallar",
    description: "Sualları əlavə edin.",
  },
  {
    label: "Açar",
    description: "Hər sualın düzgün cavabı.",
  },
  {
    label: "Kart",
    description: "Hazır cavab kartı seçin.",
  },
] as const;

/** Hazır kitabça rejimi — sual redaktoru yoxdur; Fənn → Açar → Kart */
export const examWizardStepMetaAnswerKeyOnly = [
  {
    label: "İmtahan",
    description: "Ad və sual sayı.",
  },
  {
    label: "Fənn",
    description: "Fənnlər, sual aralıqları və sual tipləri — bütün imtahanlarda fərdiləşdirilir.",
  },
  {
    label: "Açar",
    description: "Hər sual üçün düzgün bənd.",
  },
  {
    label: "Kart",
    description: "Hazır cavab kartı seçin.",
  },
] as const;

/** AKO stepper-də göstərilən addımlar */
export const examWizardStepMetaAnswerKeyOnlyVisible = [
  examWizardStepMetaAnswerKeyOnly[0],
  examWizardStepMetaAnswerKeyOnly[1],
  examWizardStepMetaAnswerKeyOnly[2],
  examWizardStepMetaAnswerKeyOnly[3],
] as const;

/** Görünən AKO indeks → real wizard step */
export const akoVisibleToRealStep = [0, 1, 2, 3] as const;

export const examWizardSteps = examWizardStepMeta.map((s) => s.label);

export type ExamWizardStepLabel = (typeof examWizardSteps)[number];

/** Step 1 (Suallar və fənnlər) daxili alt-bölmələr */
export type ExamStep1SubSection = "kart" | "suallar" | "kitabca";

export const examStep1SubSections: { id: ExamStep1SubSection; label: string; hint: string }[] = [
  {
    id: "kart",
    label: "Fənn",
    hint: "Fənnlər, sual aralıqları, tiplər və kart başlığı — hər imtahanda dəyişilə bilər.",
  },
  {
    id: "suallar",
    label: "Suallar",
    hint: "Əsas üsulla əlavə edin; digər üsullar istəyə bağlıdır.",
  },
  {
    id: "kitabca",
    label: "Kitabça",
    hint: "PDF və ya Word sual kitabçası (istəyə bağlı).",
  },
];

/** Xarici PDF kitabça rejimi üçün kitabça alt-bölmə izahı */
export const externalBookletSubHint =
  "İstəyə bağlı: hazır sual kitabçası PDF-ini yükləyin. Özünüz çap edirsinizsə keçin.";
