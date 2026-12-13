import type { ExamStep1SubSection } from "../examWizardSteps";
import { examStep1SubSections, externalBookletSubHint } from "../examWizardSteps";

type SubStatus = Partial<Record<ExamStep1SubSection, boolean>>;

type Props = {
  active: ExamStep1SubSection;
  onChange: (id: ExamStep1SubSection) => void;
  status?: SubStatus;
  /** Onlayn imtahan: cavab kartı alt-bölməsini gizlə */
  hideKart?: boolean;
  /** Xarici PDF kitabça rejimi: sual redaktorunu gizlə */
  hideSuallar?: boolean;
};

export default function ExamStepSubNav({
  active,
  onChange,
  status,
  hideKart = false,
  hideSuallar = false,
}: Props) {
  let sections = examStep1SubSections;
  if (hideKart) sections = sections.filter((s) => s.id !== "kart");
  if (hideSuallar) sections = sections.filter((s) => s.id !== "suallar");
  const activeMeta = sections.find((s) => s.id === active) ?? sections[0];
  const hint =
    hideSuallar && activeMeta?.id === "kitabca" ? externalBookletSubHint : activeMeta?.hint;

  // Tək bölmə qalanda nav lazım deyil — yalnız izah
  if (sections.length <= 1) {
    return hint ? (
      <p className="px-0.5 text-[13px] text-[#6e6e73]">{hint}</p>
    ) : null;
  }

  return (
    <div className="space-y-1.5">
      <nav
        aria-label="Suallar və fənnlər alt-bölmələri"
        className="flex gap-1 overflow-x-auto rounded-[12px] bg-[#e8e8ed] p-1"
      >
        {sections.map((s) => {
          const isActive = active === s.id;
          const done = status?.[s.id];
          return (
            <button
              key={s.id}
              type="button"
              onClick={() => onChange(s.id)}
              className={`min-w-0 flex-1 whitespace-nowrap rounded-[10px] px-3 py-2 text-center text-[13px] font-semibold transition ${
                isActive
                  ? "bg-white text-[#1d1d1f] shadow-sm"
                  : done
                    ? "text-[#34c759] hover:bg-white/60"
                    : "text-[#6e6e73] hover:bg-white/60"
              }`}
            >
              {done && !isActive ? (
                <span className="mr-1 inline-block text-[#34c759]" aria-hidden>
                  ✓
                </span>
              ) : null}
              {s.label}
            </button>
          );
        })}
      </nav>
      {hint ? <p className="px-0.5 text-[13px] text-[#6e6e73]">{hint}</p> : null}
    </div>
  );
}
