const ROWS: Array<[string, string]> = [
  ["Ctrl + Z", "Geri qaytar"],
  ["Ctrl + Shift + Z / Ctrl + Y", "İrəli qaytar"],
  ["Ctrl + S", "Şablonu saxla"],
  ["Delete / Backspace", "Seçilmiş elementi sil"],
  ["Ctrl + D", "Dublikat"],
  ["Ctrl + C / Ctrl + V", "Kopyala / yapışdır"],
  ["Ctrl + A", "Hamısını seç (sahələr)"],
  ["Ox düymələri", "1 mm sürüşdür (Shift ilə 5 mm)"],
  ["Esc", "Seçimi ləğv et"],
  ["Shift + klik", "Çoxlu seçim"],
  ["Boş yerdən sürüklə", "Çərçivə ilə seçmə"],
  ["Alt basılı", "Sürükləyərkən yapışmanı söndür"],
  ["Ctrl + təkər", "Kursor ətrafında zoom"],
  ["Ctrl + + / Ctrl + −", "Böyüt / kiçilt"],
  ["0", "Səhifəyə sığdır"],
  ["Space + sürüklə / orta düymə", "Kanvası sürüşdür (pan)"],
  ["?", "Bu cədvəl"],
];

export default function ShortcutsModal({ open, onClose }: { open: boolean; onClose: () => void }) {
  if (!open) return null;
  return (
    <div
      className="fixed inset-0 z-[120] flex items-center justify-center bg-slate-900/40 p-4"
      onClick={onClose}
      role="dialog"
      aria-modal="true"
      aria-label="Klaviatura qısayolları"
    >
      <div
        className="w-full max-w-md rounded-2xl bg-white p-5 shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="mb-3 flex items-center justify-between">
          <h2 className="text-[15px] font-semibold text-slate-900">Klaviatura qısayolları</h2>
          <button
            type="button"
            onClick={onClose}
            className="rounded-full px-2 py-1 text-[16px] leading-none text-slate-500 hover:bg-slate-100"
            aria-label="Bağla"
          >
            ×
          </button>
        </div>
        <ul className="divide-y divide-slate-100">
          {ROWS.map(([k, d]) => (
            <li key={k} className="flex items-center justify-between gap-3 py-1.5 text-[12px]">
              <span className="text-slate-700">{d}</span>
              <kbd className="shrink-0 rounded-md border border-slate-200 bg-slate-50 px-2 py-0.5 font-mono text-[11px] text-slate-700">
                {k}
              </kbd>
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}
