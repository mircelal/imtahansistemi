import {
  examWizardStepMeta,
  examWizardStepMetaAnswerKeyOnly,
  examWizardStepMetaCavablar,
  cavablarVisibleToRealStep,
} from "../examWizardSteps";

type Props = {
  step: number;
  examId: number | null;
  onStep: (i: number) => void;
  stepAllowed: (i: number) => boolean;
  /** Onlayn: cavab kartı addımı yoxdur */
  hideSheetStep?: boolean;
  /** Hazır kitabça: Suallar yoxdur, Kitabça PDF isə «İmtahan»ın davamıdır (istəyə bağlı) */
  answerKeyOnlyMode?: boolean;
  /** Cavablar: yalnız Sessiya → Açar */
  cavablarMode?: boolean;
  /** Rejim hələ məlum deyil (imtahan yüklənir) — addım sayı «tullanmasın» deyə skelet göstərilir */
  pending?: boolean;
  /** Addım izahı (altında ayrıca bələdçi mətni varsa göstərilmir — təkrar olmasın) */
  showDescription?: boolean;
};

type Item = { real: number; label: string; description: string };

function buildItems(ako: boolean, hideSheet: boolean, cavablar: boolean, hasExam: boolean): Item[] {
  if (cavablar) {
    return examWizardStepMetaCavablar.map((x, i) => ({
      real: cavablarVisibleToRealStep[i]!,
      ...x,
      ...(hasExam && i === 0 ? { label: "Parametrlər", description: "Başlıq və mənfi bal" } : {}),
    }));
  }
  if (ako && !hideSheet) {
    const m = examWizardStepMetaAnswerKeyOnly;
    return m.map((x, i) => ({ real: i, ...x }));
  }
  const m = examWizardStepMeta;
  const all: Item[] = m.map((x, i) => ({ real: i, ...x }));
  return hideSheet ? all.slice(0, 3) : all;
}

export default function ExamWizardStepper({
  step,
  examId,
  onStep,
  stepAllowed,
  hideSheetStep = false,
  answerKeyOnlyMode = false,
  cavablarMode = false,
  pending = false,
  showDescription = true,
}: Props) {
  if (pending) {
    return (
      <div className="space-y-2" aria-busy>
        <div className="h-[58px] animate-pulse rounded-2xl bg-white ring-1 ring-slate-200/70" />
      </div>
    );
  }

  const ako = answerKeyOnlyMode && !hideSheetStep && !cavablarMode;
  const items = buildItems(ako, hideSheetStep, cavablarMode, examId != null);

  let activeIdx = items.findIndex((it) => it.real === step);
  if (activeIdx < 0) activeIdx = 0;

  const activeDescription = items[activeIdx]?.description;

  return (
    <div className="space-y-2">
      <nav aria-label="Addımlar" className="rounded-2xl bg-white p-1.5 shadow-sm ring-1 ring-slate-200/70">
        <ol className="flex items-stretch">
          {items.map((it, i) => {
            const disabled = !stepAllowed(it.real);
            const active = i === activeIdx;
            const done = examId != null && i < activeIdx;
            return (
              <li key={it.real} className="flex min-w-0 flex-1 items-center">
                <button
                  type="button"
                  disabled={disabled}
                  aria-current={active ? "step" : undefined}
                  onClick={() => {
                    if (!disabled) onStep(it.real);
                  }}
                  className={`flex min-w-0 flex-1 items-center justify-center gap-2 rounded-[12px] px-2 py-2 text-[13px] font-semibold transition active:scale-[0.98] sm:px-3 ${
                    active
                      ? "bg-[#f2f2f7] text-[#1d1d1f]"
                      : disabled
                        ? "cursor-not-allowed text-[#aeaeb2]"
                        : "text-[#1d1d1f] hover:bg-[#f5f5f7]"
                  }`}
                >
                  <span
                    className={`flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-[12px] font-bold tabular-nums transition ${
                      active
                        ? "bg-[#007aff] text-white"
                        : done
                          ? "bg-[#34c759] text-white"
                          : disabled
                            ? "bg-[#f2f2f7] text-[#aeaeb2]"
                            : "bg-[#e8e8ed] text-[#6e6e73]"
                    }`}
                  >
                    {done ? (
                      <svg className="h-3 w-3" viewBox="0 0 16 16" fill="currentColor" aria-hidden>
                        <path
                          fillRule="evenodd"
                          d="M12.416 3.376a.75.75 0 0 1 .208 1.04l-5 7.5a.75.75 0 0 1-1.154.114l-3-3a.75.75 0 0 1 1.06-1.06l2.353 2.353 4.493-6.74a.75.75 0 0 1 1.04-.207Z"
                          clipRule="evenodd"
                        />
                      </svg>
                    ) : (
                      i + 1
                    )}
                  </span>
                  <span className="truncate">{it.label}</span>
                </button>
                {i < items.length - 1 ? (
                  <span
                    aria-hidden
                    className={`mx-0.5 h-px w-3 shrink-0 sm:w-6 ${i < activeIdx && examId != null ? "bg-[#34c759]" : "bg-[#e8e8ed]"}`}
                  />
                ) : null}
              </li>
            );
          })}
        </ol>
      </nav>
      {activeDescription && showDescription ? <p className="px-1 text-[13px] text-[#6e6e73]">{activeDescription}</p> : null}
    </div>
  );
}
