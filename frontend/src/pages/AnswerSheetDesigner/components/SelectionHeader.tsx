import type { ReactNode } from "react";

type Props = {
  /** Blokun növü (məs. «Şaquli hərf kodu», «Fənn bölməsi») */
  kind: string;
  /** Blokun adı */
  title: string;
  /** Sağ tərəfdəki əməliyyat (məs. «Sil») */
  action?: ReactNode;
  onClose?: () => void;
};

/**
 * Sağ paneldə həmişə görünən (sticky) «hansı blok seçilib» zolağı.
 * Kanvasdakı seçim işarəsi ilə eyni maqenta rəngdədir ki, istifadəçi əlaqəni dərhal görsün.
 */
export default function SelectionHeader({ kind, title, action, onClose }: Props) {
  return (
    <div className="sticky top-0 z-10 flex items-center gap-2.5 border-b border-[#f3c6de] bg-[#fdf0f6]/95 px-4 py-2.5 backdrop-blur">
      <span className="relative flex h-2.5 w-2.5 shrink-0">
        <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-[#c0176a] opacity-60" />
        <span className="relative inline-flex h-2.5 w-2.5 rounded-full bg-[#c0176a]" />
      </span>
      <div className="min-w-0 flex-1">
        <p className="truncate text-[10px] font-bold uppercase tracking-wider text-[#9b1257]">
          Seçilmiş blok · {kind}
        </p>
        <p className="truncate text-[14px] font-semibold leading-tight text-slate-900" title={title}>
          {title}
        </p>
      </div>
      {action}
      {onClose ? (
        <button
          type="button"
          onClick={onClose}
          title="Seçimi ləğv et"
          aria-label="Seçimi ləğv et"
          className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-[14px] text-slate-500 transition hover:bg-white hover:text-slate-800"
        >
          ×
        </button>
      ) : null}
    </div>
  );
}
