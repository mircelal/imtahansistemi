import { useState } from "react";
import { getApiErrorMessage } from "../../../api/answerSheets";

export type WizardDownload = {
  id: string;
  label: string;
  disabled?: boolean;
  busyLabel?: string;
  run: () => Promise<void>;
};

type Props = {
  hint: string;
  primaryLabel: string;
  primaryDisabled?: boolean;
  onPrimary?: () => void;
  downloads?: WizardDownload[] | null;
};

export default function ExamWizardActionBar({
  hint,
  primaryLabel,
  primaryDisabled = false,
  onPrimary,
  downloads,
}: Props) {
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const done = Boolean(downloads?.length);

  return (
    <div className="sticky bottom-0 z-20 -mx-3 border-t border-slate-200/80 bg-[#f5f5f7]/95 px-3 py-3 backdrop-blur sm:-mx-5 sm:px-5 lg:-mx-8 lg:px-8">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="min-w-0 text-[13px] font-medium text-[#6e6e73]">{error || hint}</p>
        {done ? (
          <div className="flex flex-wrap justify-end gap-2">
            {downloads!.map((item) => (
              <button
                key={item.id}
                type="button"
                disabled={item.disabled || busy != null}
                className="inline-flex min-h-11 min-w-[8.5rem] items-center justify-center rounded-[12px] bg-[#007aff] px-4 text-[15px] font-semibold text-white transition hover:bg-[#0066d6] active:scale-[0.98] disabled:opacity-40"
                onClick={() => {
                  setError(null);
                  setBusy(item.id);
                  void item
                    .run()
                    .catch((err) => setError(getApiErrorMessage(err)))
                    .finally(() => setBusy(null));
                }}
              >
                {busy === item.id ? item.busyLabel ?? "Endirilir…" : item.label}
              </button>
            ))}
          </div>
        ) : (
          <button
            type="button"
            disabled={primaryDisabled}
            className="inline-flex min-h-11 w-[8.5rem] shrink-0 items-center justify-center rounded-[12px] bg-[#007aff] px-4 text-[15px] font-semibold text-white transition hover:bg-[#0066d6] active:scale-[0.98] disabled:cursor-not-allowed disabled:opacity-40"
            onClick={onPrimary}
          >
            {primaryLabel}
          </button>
        )}
      </div>
    </div>
  );
}
