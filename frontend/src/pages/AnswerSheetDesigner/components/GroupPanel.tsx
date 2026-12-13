import SelectionHeader from "./SelectionHeader";
import type { LayoutField } from "../layoutBlockModel";
import type { AlignAction } from "../alignTools";

type Props = {
  fields: LayoutField[];
  onAlign: (a: AlignAction) => void;
  onDuplicate: () => void;
  onRemove: () => void;
  onSelectOne: (blockId: string) => void;
  onClose: () => void;
};

const ROWS: Array<{ title: string; items: Array<{ a: AlignAction; label: string; min?: number }> }> = [
  {
    title: "Üfüqi hizalama",
    items: [
      { a: "left", label: "Sola" },
      { a: "hcenter", label: "Mərkəz" },
      { a: "right", label: "Sağa" },
      { a: "hdist", label: "Bərabər aralıq", min: 3 },
    ],
  },
  {
    title: "Şaquli hizalama",
    items: [
      { a: "top", label: "Yuxarı" },
      { a: "vmiddle", label: "Orta" },
      { a: "bottom", label: "Aşağı" },
      { a: "vdist", label: "Bərabər aralıq", min: 3 },
    ],
  },
];

const btn =
  "rounded-lg border border-slate-200 bg-white px-2 py-1.5 text-[11px] font-medium text-slate-700 transition hover:bg-slate-50 disabled:opacity-40";

/** Çoxlu seçim üçün sağ panel: hizalama, paylama, dublikat, silmə. */
export default function GroupPanel({ fields, onAlign, onDuplicate, onRemove, onSelectOne, onClose }: Props) {
  return (
    <div>
      <SelectionHeader
        kind="Çoxlu seçim"
        title={`${fields.length} element`}
        onClose={onClose}
        action={
          <button
            type="button"
            onClick={onRemove}
            className="rounded-full px-3 py-1.5 text-[12px] font-medium text-red-600 transition hover:bg-red-50"
          >
            Hamısını sil
          </button>
        }
      />
      <div className="space-y-4 p-4">
        <p className="text-[11px] leading-relaxed text-slate-500">
          Kanvasda birini sürükləyəndə seçilmişlərin hamısı birlikdə hərəkət edir. Shift+klik ilə əlavə/çıxar,
          boş yerdən çərçivə çəkərək seç.
        </p>
        {ROWS.map((row) => (
          <div key={row.title} className="space-y-1.5">
            <h4 className="text-[10px] font-semibold uppercase tracking-wide text-slate-500">{row.title}</h4>
            <div className="grid grid-cols-2 gap-1.5">
              {row.items.map((it) => (
                <button
                  key={it.a}
                  type="button"
                  className={btn}
                  disabled={(it.min ?? 2) > fields.length}
                  onClick={() => onAlign(it.a)}
                >
                  {it.label}
                </button>
              ))}
            </div>
          </div>
        ))}
        <button type="button" className={`${btn} w-full`} onClick={onDuplicate}>
          Dublikat (Ctrl+D)
        </button>
        <div className="space-y-1">
          <h4 className="text-[10px] font-semibold uppercase tracking-wide text-slate-500">Seçilənlər</h4>
          <ul className="divide-y divide-slate-100 rounded-lg border border-slate-100">
            {fields.map((f) => (
              <li key={f.blockId}>
                <button
                  type="button"
                  onClick={() => onSelectOne(f.blockId)}
                  className="flex w-full items-center justify-between px-3 py-1.5 text-left text-[12px] text-slate-700 hover:bg-slate-50"
                >
                  <span className="truncate">{String(f.label ?? f.kind)}</span>
                  <span className="ml-2 shrink-0 font-mono text-[10px] text-slate-400">
                    {f.x_mm.toFixed(0)},{f.y_mm.toFixed(0)}
                  </span>
                </button>
              </li>
            ))}
          </ul>
        </div>
      </div>
    </div>
  );
}
