import { useEffect } from "react";

export type AddOption = {
  key: string;
  icon: string;
  name: string;
  hint: string;
  run: () => void;
};

export type AddGroup = { title: string; options: AddOption[] };

type Props = {
  open: boolean;
  onClose: () => void;
  groups: AddGroup[];
  /** 2 səhifəlik kartda açıq blok / qutu hansı səhifəyə düşsün */
  pages?: { count: 1 | 2; value: 1 | 2; onChange: (p: 1 | 2) => void };
};

/** Tək «+ Əlavə et» pəncərəsi: bütün element növləri bir yerdə, qruplaşdırılmış. */
export default function AddElementModal({ open, onClose, groups, pages }: Props) {
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  if (!open) return null;
  return (
    <div
      className="fixed inset-0 z-[80] flex items-center justify-center bg-slate-900/30 p-4 backdrop-blur-[2px]"
      role="dialog"
      aria-modal="true"
      aria-label="Element əlavə et"
      onMouseDown={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className="w-full max-w-md rounded-2xl bg-white p-4 shadow-2xl ring-1 ring-black/5">
        <div className="mb-3 flex items-center justify-between">
          <h2 className="text-[15px] font-semibold text-slate-900">Nə əlavə edək?</h2>
          <button
            type="button"
            onClick={onClose}
            aria-label="Bağla"
            className="flex h-7 w-7 items-center justify-center rounded-full text-slate-500 hover:bg-slate-100"
          >
            ✕
          </button>
        </div>
        <div className="space-y-4">
          {groups.map((g) => (
            <section key={g.title}>
              <h3 className="mb-1.5 px-0.5 text-[11px] font-semibold uppercase tracking-wide text-slate-400">
                {g.title}
              </h3>
              <div className="grid grid-cols-2 gap-2">
                {g.options.map((o) => (
                  <button
                    key={o.key}
                    type="button"
                    onClick={() => {
                      o.run();
                      onClose();
                    }}
                    className="flex items-center gap-2.5 rounded-xl bg-slate-50 px-2.5 py-2.5 text-left ring-1 ring-slate-200/80 transition hover:bg-white hover:shadow-sm hover:ring-[#c0176a]/40 active:scale-[0.98]"
                  >
                    <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-white text-[11px] font-semibold text-slate-600 ring-1 ring-slate-200/80">
                      {o.icon}
                    </span>
                    <span className="min-w-0">
                      <span className="block truncate text-[12px] font-semibold text-slate-900">{o.name}</span>
                      <span className="block truncate text-[10.5px] text-slate-500">{o.hint}</span>
                    </span>
                  </button>
                ))}
              </div>
            </section>
          ))}
        </div>
        {pages && pages.count === 2 ? (
          <div className="mt-4 flex items-center justify-between rounded-xl bg-slate-50 px-3 py-2 text-[11px] text-slate-600">
            <span>Açıq sual və qutular düşsün:</span>
            <div className="flex rounded-lg bg-slate-200/70 p-0.5">
              {([1, 2] as const).map((p) => (
                <button
                  key={p}
                  type="button"
                  onClick={() => pages.onChange(p)}
                  className={`rounded-md px-2.5 py-1 text-[11px] font-semibold ${
                    pages.value === p ? "bg-white text-slate-900 shadow-sm" : "text-slate-600"
                  }`}
                >
                  {p}-ci səhifə
                </button>
              ))}
            </div>
          </div>
        ) : null}
      </div>
    </div>
  );
}
