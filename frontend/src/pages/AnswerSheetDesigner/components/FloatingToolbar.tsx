import type { ReactNode } from "react";
import type { AlignAction } from "../alignTools";

type Props = {
  /** Toolbarın başlığı: seçilmiş elementin adı və ya «N element» */
  label: string;
  count: number;
  onDuplicate?: () => void;
  onRemove?: () => void;
  onResetPosition?: () => void;
  onAlign?: (a: AlignAction) => void;
  /** Açıq blok / məlumat qutusunu səhifələr arasında köçürmək. */
  pageMove?: { pages: 1 | 2; current: 1 | 2; onMove: (page: 1 | 2) => void };
};

const ALIGN_BUTTONS: Array<{ a: AlignAction; glyph: string; title: string; min: number }> = [
  { a: "left", glyph: "⇤", title: "Sola düz", min: 2 },
  { a: "hcenter", glyph: "↔", title: "Üfüqi mərkəz", min: 2 },
  { a: "right", glyph: "⇥", title: "Sağa düz", min: 2 },
  { a: "top", glyph: "⤒", title: "Yuxarıya düz", min: 2 },
  { a: "vmiddle", glyph: "↕", title: "Şaquli orta", min: 2 },
  { a: "bottom", glyph: "⤓", title: "Aşağıya düz", min: 2 },
  { a: "hdist", glyph: "⇹", title: "Üfüqi bərabər aralıq (3+)", min: 3 },
  { a: "vdist", glyph: "☰", title: "Şaquli bərabər aralıq (3+)", min: 3 },
];

function Btn({
  title,
  onClick,
  disabled,
  danger,
  children,
}: {
  title: string;
  onClick?: () => void;
  disabled?: boolean;
  danger?: boolean;
  children: ReactNode;
}) {
  return (
    <button
      type="button"
      title={title}
      aria-label={title}
      disabled={disabled}
      onClick={onClick}
      className={`flex h-7 min-w-7 items-center justify-center rounded-full px-2 text-[12px] font-medium transition disabled:opacity-30 ${
        danger ? "text-red-600 hover:bg-red-50" : "text-slate-700 hover:bg-slate-100"
      }`}
    >
      {children}
    </button>
  );
}

/** Seçilmiş element(lər) üçün kanvasın üstündə üzən əməliyyat paneli. */
export default function FloatingToolbar({
  label,
  count,
  onDuplicate,
  onRemove,
  onResetPosition,
  onAlign,
  pageMove,
}: Props) {
  return (
    <div
      className="pointer-events-auto absolute left-1/2 top-3 z-20 flex max-w-[92%] -translate-x-1/2 items-center gap-0.5 overflow-x-auto rounded-full border border-slate-200/80 bg-white/95 px-2 py-1 shadow-[0_4px_16px_rgba(0,0,0,0.12)] backdrop-blur-md"
      role="toolbar"
      aria-label="Seçilmiş element əməliyyatları"
    >
      <span className="mr-1 max-w-[160px] truncate text-[11px] font-semibold text-[#9b1257]" title={label}>
        {label}
      </span>
      {onAlign && count >= 2 ? (
        <>
          <span className="mx-1 h-4 w-px bg-slate-200" aria-hidden />
          {ALIGN_BUTTONS.map((b) => (
            <Btn key={b.a} title={b.title} disabled={count < b.min} onClick={() => onAlign(b.a)}>
              {b.glyph}
            </Btn>
          ))}
        </>
      ) : null}
      <span className="mx-1 h-4 w-px bg-slate-200" aria-hidden />
      {pageMove ? (
        pageMove.current === 1 ? (
          <Btn
            title={pageMove.pages === 2 ? "2-ci səhifəyə köçür" : "2-ci səhifə yarat və bura köçür"}
            onClick={() => pageMove.onMove(2)}
          >
            → 2-ci səh.
          </Btn>
        ) : (
          <Btn title="1-ci səhifəyə köçür" onClick={() => pageMove.onMove(1)}>
            → 1-ci səh.
          </Btn>
        )
      ) : null}
      {onResetPosition ? (
        <Btn title="Mövqeni avtomatik et" onClick={onResetPosition}>
          Avto
        </Btn>
      ) : null}
      {onDuplicate ? (
        <Btn title="Dublikat (Ctrl+D)" onClick={onDuplicate}>
          ⧉
        </Btn>
      ) : null}
      {onRemove ? (
        <Btn title="Sil (Delete)" onClick={onRemove} danger>
          Sil
        </Btn>
      ) : null}
    </div>
  );
}
