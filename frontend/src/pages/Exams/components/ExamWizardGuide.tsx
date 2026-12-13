import type { ExamStep1SubSection } from "../examWizardSteps";

type Props = {
  step: number;
  step1SubSection: ExamStep1SubSection;
  examId: number | null;
  createMode?: "session" | "single";
  plannedQuestionCount: number;
  registeredQuestionCount: number;
  gradingSaved: boolean;
  answerKeyComplete: boolean;
  /** readiness API cavabı gəlib — əks halda açarı natamam sayma */
  readinessKnown?: boolean;
  sheetConfirmed: boolean;
  /** Yalnız bütün hazırlıq bitəndə true — əks halda «Skana keç» göstərmə */
  readyForScan?: boolean;
  canGoToAnswerKey: boolean;
  answerKeyOnlyMode?: boolean;
  onGoToSubSection?: (s: ExamStep1SubSection) => void;
  onGoToStep?: (s: number) => void;
};

function GuideShell({ body }: { body: string }) {
  return (
    <section className="px-0.5 py-1">
      <p className="text-[13px] leading-snug text-[#6e6e73]">{body}</p>
    </section>
  );
}

export default function ExamWizardGuide({
  step,
  step1SubSection,
  examId,
  createMode = "session",
  plannedQuestionCount,
  registeredQuestionCount,
  answerKeyComplete,
  readinessKnown = true,
  sheetConfirmed,
  readyForScan = false,
  answerKeyOnlyMode = false,
}: Props) {
  if (examId == null && step === 0) {
    return (
      <GuideShell
        body={
          createMode === "single"
            ? "Başlıq və sual sayını yazıb «Yarat» basın."
            : "Adı yazın, sinifləri seçin, «Yarat» basın."
        }
      />
    );
  }

  if (step === 0 && examId != null) {
    return (
      <GuideShell
        body={
          answerKeyOnlyMode
            ? "İmtahan yaradıldı. Cavab açarına keçmək üçün aşağıdakı düyməni basın."
            : "İmtahan yaradıldı. Suallara keçmək üçün aşağıdakı düyməni basın."
        }
      />
    );
  }

  if (step === 1 && step1SubSection === "kart") {
    return <GuideShell body="Bu sahələr istəyə bağlıdır — boş saxlamaq da olar." />;
  }

  if (step === 1 && step1SubSection === "suallar" && !answerKeyOnlyMode) {
    const remaining = Math.max(0, plannedQuestionCount - registeredQuestionCount);
    if (remaining > 0) {
      return (
        <GuideShell
          body={`${remaining} sual qalıb (${registeredQuestionCount}/${plannedQuestionCount}). «AI ilə sual yarat» seçin və ya Word / baza istifadə edin.`}
        />
      );
    }
    return <GuideShell body="Suallar tamamdır. Aşağıdan davam edin." />;
  }

  if (step === 1 && step1SubSection === "kitabca") {
    return (
      <GuideShell
        body={
          answerKeyOnlyMode
            ? "Kitabçanı yükləmək olar. Davam etmək üçün aşağıdakı düyməni basın."
            : "Kitabça istəyə bağlıdır. Davam etmək üçün aşağıdakı düyməni basın."
        }
      />
    );
  }

  if (step === 2) {
    if (!readinessKnown) {
      return <GuideShell body="Açar hazırlığı yoxlanır…" />;
    }
    if (!answerKeyComplete) {
      return (
        <GuideShell
          body={
            answerKeyOnlyMode
              ? "Kitabçanı yuxarıya atın, cavabları yazıb saxlayın."
              : `${plannedQuestionCount} sual üçün doğru cavabı seçib saxlayın.`
          }
        />
      );
    }
    return <GuideShell body="Açar hazırdır. Aşağıdan davam edin." />;
  }

  if (step === 3) {
    if (!readinessKnown) {
      return <GuideShell body="Hazırlıq yoxlanır…" />;
    }
    if (readyForScan || (sheetConfirmed && answerKeyComplete)) {
      return <GuideShell body="Kart seçilib. Bitirmə və endirmə aşağıdakı paneldədir." />;
    }
    if (answerKeyComplete) {
      return <GuideShell body="Bir kart seçin, sonra aşağıdan Tamamla basın." />;
    }
    return <GuideShell body="Əvvəlcə cavab açarını tamamlayın, sonra kart seçin." />;
  }

  return null;
}
