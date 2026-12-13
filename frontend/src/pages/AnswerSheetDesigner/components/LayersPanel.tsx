export type LayerItem = {
  id: string;
  /** Qısa növ nişanı (2-3 hərf) */
  tag: string;
  label: string;
  /** «x,y» mm */
  pos?: string;
  page?: number;
  /** Gizlətmə / kilid yalnız sahə, açıq blok və məlumat qutusu üçün */
  canHide?: boolean;
  canLock?: boolean;
};

type Props = {
  items: LayerItem[];
  selectedId: string | null;
  groupIds: string[];
  hiddenIds: string[];
  lockedIds: string[];
  onSelect: (id: string, additive: boolean) => void;
  onToggleHidden: (id: string) => void;
  onToggleLocked: (id: string) => void;
};

const iconBtn =
  "flex h-6 w-6 shrink-0 items-center justify-center rounded text-[12px] transition hover:bg-slate-200/70";

/** Kartdakı bütün elementlərin siyahısı: seç, kanvasda gizlət, kilidlə. */
export default function LayersPanel({
  items,
  selectedId,
  groupIds,
  hiddenIds,
  lockedIds,
  onSelect,
  onToggleHidden,
  onToggleLocked,
}: Props) {
  if (items.length === 0) {
    return <p className="px-1 text-[11px] text-slate-500">Hələ element yoxdur.</p>;
  }
  return (
    <div className="overflow-hidden rounded-xl bg-white shadow-sm ring-1 ring-slate-200/80">
      <ul className="max-h-64 divide-y divide-slate-100 overflow-y-auto" aria-label="Elementlər siyahısı">
        {items.map((it) => {
          const sel = selectedId === it.id || groupIds.includes(it.id);
          const hidden = hiddenIds.includes(it.id);
          const locked = lockedIds.includes(it.id);
          return (
            <li
              key={it.id}
              className={`flex items-center gap-1.5 pl-3 pr-1.5 ${sel ? "bg-[#fdf0f6]" : "hover:bg-slate-50"}`}
            >
              <button
                type="button"
                onClick={(e) => onSelect(it.id, e.shiftKey || e.ctrlKey || e.metaKey)}
                className={`flex min-w-0 flex-1 items-center gap-2 py-2 text-left text-[12px] ${
                  sel ? "font-medium text-[#9b1257]" : "text-slate-700"
                } ${hidden ? "opacity-45" : ""}`}
                title={it.label}
              >
                <span className="w-6 shrink-0 text-[10px] font-semibold text-slate-400">{it.tag}</span>
                <span className="min-w-0 truncate">{it.label}</span>
                {it.page && it.page > 1 ? (
                  <span className="shrink-0 rounded bg-slate-100 px-1 text-[9px] text-slate-500">S{it.page}</span>
                ) : null}
                {it.pos ? <span className="ml-auto shrink-0 font-mono text-[10px] text-slate-400">{it.pos}</span> : null}
              </button>
              {it.canHide ? (
                <button
                  type="button"
                  className={`${iconBtn} ${hidden ? "text-slate-700" : "text-slate-300"}`}
                  title={hidden ? "Kanvasda göstər" : "Kanvasda gizlət (PDF-ə təsir etmir)"}
                  aria-label={hidden ? "Göstər" : "Gizlət"}
                  aria-pressed={hidden}
                  onClick={() => onToggleHidden(it.id)}
                >
                  {hidden ? "◌" : "●"}
                </button>
              ) : null}
              {it.canLock ? (
                <button
                  type="button"
                  className={`${iconBtn} ${locked ? "text-[#9b1257]" : "text-slate-300"}`}
                  title={locked ? "Kilidi aç" : "Kilidlə (təsadüfən sürüşməsin)"}
                  aria-label={locked ? "Kilidi aç" : "Kilidlə"}
                  aria-pressed={locked}
                  onClick={() => onToggleLocked(it.id)}
                >
                  {locked ? "🔒" : "🔓"}
                </button>
              ) : null}
            </li>
          );
        })}
      </ul>
    </div>
  );
}
