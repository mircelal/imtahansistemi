import { useState } from "react";
import type { PaperSize, McqSection, SheetConfig, SheetFormat } from "./hooks/useSheetConfig";
import { ensureFoldPanels } from "./a3FoldLayout";

type Props = {
  config: SheetConfig;
  onChange: (next: SheetConfig) => void;
  compact?: boolean;
  examManaged?: boolean;
  /** Fənn başlıqlı stacked rejimdə ümumi CAVABLAR gizlidir */
  showMcqGridLabel?: boolean;
  /** A3 qatlanan: yeni açıq sual bu panelə düşür */
  activeFoldPanel?: number;
  onJumpToFoldPanel?: (panel: number) => void;
  /** Kartın faktiki səhifə sayı (kanvasdan) */
  pagesCount?: number;
  /** Səhifə rejimi: avto / yalnız 1 / 2 səhifə (index.tsx-dəki setPageMode) */
  onPageMode?: (mode: "auto" | "one" | "two") => void;
};

const PAPER_LABELS: Record<PaperSize, string> = {
  A4: "A4",
  A4L: "A4 üfüqi",
  A3: "A3",
  A3L: "A3 üfüqi",
};

function Section({
  title,
  children,
  footer,
}: {
  title: string;
  children: React.ReactNode;
  footer?: string;
}) {
  return (
    <section className="space-y-1.5">
      <h3 className="px-1 text-[11px] font-semibold uppercase tracking-wide text-slate-400">{title}</h3>
      <div className="overflow-hidden rounded-xl bg-white shadow-sm ring-1 ring-slate-200/80">{children}</div>
      {footer ? <p className="px-1 text-[10px] leading-snug text-slate-500">{footer}</p> : null}
    </section>
  );
}

function Row({
  label,
  hint,
  children,
  border = true,
}: {
  label: string;
  hint?: string;
  children: React.ReactNode;
  border?: boolean;
}) {
  return (
    <div className={`px-3 py-2.5 ${border ? "border-b border-slate-100 last:border-b-0" : ""}`}>
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0 flex-1 pt-0.5">
          <span className="block text-[13px] font-medium text-slate-900">{label}</span>
          {hint ? <span className="mt-0.5 block text-[11px] leading-snug text-slate-500">{hint}</span> : null}
        </div>
        <div className="shrink-0">{children}</div>
      </div>
    </div>
  );
}

function RowStack({ label, hint, children }: { label: string; hint?: string; children: React.ReactNode }) {
  return (
    <div className="space-y-1.5 border-b border-slate-100 px-3 py-2.5 last:border-b-0">
      <div>
        <span className="block text-[13px] font-medium text-slate-900">{label}</span>
        {hint ? <span className="mt-0.5 block text-[11px] leading-snug text-slate-500">{hint}</span> : null}
      </div>
      {children}
    </div>
  );
}

function ToggleRow({
  label,
  hint,
  checked,
  onChange,
  border = true,
}: {
  label: string;
  hint?: string;
  checked: boolean;
  onChange: (v: boolean) => void;
  border?: boolean;
}) {
  return (
    <label
      className={`flex cursor-pointer items-start gap-3 px-3 py-2.5 ${border ? "border-b border-slate-100 last:border-b-0" : ""}`}
    >
      <div className="min-w-0 flex-1">
        <span className="block text-[13px] font-medium text-slate-900">{label}</span>
        {hint ? <span className="mt-0.5 block text-[11px] leading-snug text-slate-500">{hint}</span> : null}
      </div>
      <input
        type="checkbox"
        className="mt-1 h-4 w-4 shrink-0 rounded border-slate-300 text-[#0071e3] focus:ring-[#0071e3]/30"
        checked={checked}
        onChange={(e) => onChange(e.target.checked)}
      />
    </label>
  );
}

function Disclosure({
  title,
  summary,
  defaultOpen = false,
  children,
}: {
  title: string;
  summary?: string;
  defaultOpen?: boolean;
  children: React.ReactNode;
}) {
  const [open, setOpen] = useState(defaultOpen);
  return (
    <section className="space-y-1.5">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        className="flex w-full items-center justify-between rounded-xl bg-white px-3 py-2.5 text-left shadow-sm ring-1 ring-slate-200/80 transition hover:bg-slate-50/80"
      >
        <div>
          <span className="block text-[13px] font-medium text-slate-900">{title}</span>
          {summary && !open ? (
            <span className="mt-0.5 block text-[11px] text-slate-500">{summary}</span>
          ) : null}
        </div>
        <svg
          className={`h-4 w-4 shrink-0 text-slate-400 transition ${open ? "rotate-180" : ""}`}
          viewBox="0 0 16 16"
          fill="none"
          aria-hidden
        >
          <path d="M4 6l4 4 4-4" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
        </svg>
      </button>
      {open ? (
        <div className="overflow-hidden rounded-xl bg-white shadow-sm ring-1 ring-slate-200/80">{children}</div>
      ) : null}
    </section>
  );
}

const inp =
  "w-full rounded-lg border-0 bg-slate-100/90 px-2.5 py-1.5 text-[13px] text-slate-900 outline-none transition focus:bg-white focus:ring-2 focus:ring-[#0071e3]/25";
const inpWide = `${inp} min-w-0`;
const sel =
  "rounded-lg border-0 bg-slate-100/90 py-1.5 pl-2 pr-7 text-[13px] text-slate-900 outline-none focus:bg-white focus:ring-2 focus:ring-[#0071e3]/25";

function ExamSummary({ config }: { config: SheetConfig }) {
  return (
    <div className="flex flex-wrap gap-1.5 px-3 py-2.5">
      <span className="rounded-md bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-700">
        {config.question_count} sual
      </span>
      <span className="rounded-md bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-700">
        {config.columns_count} sütun
      </span>
      <span className="rounded-md bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-700">
        {config.options_per_question} variant
      </span>
    </div>
  );
}

function McqSectionsEditor({
  config,
  onChange,
}: {
  config: SheetConfig;
  onChange: (next: SheetConfig) => void;
}) {
  const sections = config.mcq_sections ?? [];

  if (!sections.length) {
    return (
      <div className="px-3 py-2.5">
        <button
          type="button"
          className="w-full rounded-lg bg-slate-100 py-2 text-[12px] font-medium text-[#0071e3] transition hover:bg-slate-200/80"
          onClick={() =>
            onChange({
              ...config,
              mcq_sections: [
                {
                  title: "Bölmə 1",
                  from_q: 1,
                  to_q: Math.max(1, config.question_count),
                  columns_count: config.columns_count,
                },
              ],
            })
          }
        >
          Fənn qrupları yarat
        </button>
      </div>
    );
  }

  return (
    <div className="divide-y divide-slate-100">
      {sections.map((sec, idx) => (
        <div key={idx} className="space-y-2 px-3 py-2.5">
          <div className="flex items-center gap-1.5">
            <input
              className={inpWide}
              placeholder="Fənn adı"
              value={sec.title}
              onChange={(e) => {
                const next = [...sections];
                next[idx] = { ...sec, title: e.target.value };
                onChange({ ...config, mcq_sections: next });
              }}
            />
            <button
              type="button"
              title="Bu fənn qrupunu sil"
              aria-label={`Fənn qrupunu sil: ${sec.title || idx + 1}`}
              className="shrink-0 rounded-md px-2 py-1 text-[11px] font-medium text-red-600 hover:bg-red-50"
              onClick={() => {
                const next = sections.filter((_, i) => i !== idx);
                if (next.length) {
                  onChange({ ...config, mcq_sections: next });
                } else {
                  // Son qrup silinəndə klassik (qrupsuz) şəbəkəyə qayıdılır
                  const { mcq_sections: _drop, ...rest } = config;
                  onChange(rest as SheetConfig);
                }
              }}
            >
              Sil
            </button>
          </div>
          <div className="grid grid-cols-3 gap-1.5">
            <div>
              <span className="mb-0.5 block text-[10px] text-slate-400">Başlanğıc</span>
              <input
                className={inpWide}
                type="number"
                min={1}
                value={sec.from_q}
                onChange={(e) => {
                  const next = [...sections];
                  next[idx] = { ...sec, from_q: Number(e.target.value) };
                  onChange({ ...config, mcq_sections: next });
                }}
              />
            </div>
            <div>
              <span className="mb-0.5 block text-[10px] text-slate-400">Son</span>
              <input
                className={inpWide}
                type="number"
                min={1}
                value={sec.to_q}
                onChange={(e) => {
                  const next = [...sections];
                  next[idx] = { ...sec, to_q: Number(e.target.value) };
                  onChange({ ...config, mcq_sections: next });
                }}
              />
            </div>
            <div>
              <span className="mb-0.5 block text-[10px] text-slate-400">Sütun</span>
              <select
                className={`${sel} w-full`}
                value={sec.columns_count ?? config.columns_count}
                onChange={(e) => {
                  const next = [...sections];
                  next[idx] = {
                    ...sec,
                    columns_count: Number(e.target.value) as McqSection["columns_count"],
                  };
                  onChange({ ...config, mcq_sections: next });
                }}
              >
                {[1, 2, 3, 4, 5, 6].map((n) => (
                  <option key={n} value={n}>
                    {n}
                  </option>
                ))}
              </select>
            </div>
          </div>
          {(() => {
            const f = Number(sec.from_q);
            const t = Number(sec.to_q);
            let msg: string | null = null;
            if (!(f >= 1) || !(t >= f)) {
              msg = "Son sual başlanğıcdan kiçik ola bilməz.";
            } else if (
              sections.some((o, i) => i !== idx && Number(o.from_q) <= t && Number(o.to_q) >= f)
            ) {
              msg = "Bu aralıq başqa fənn qrupu ilə toqquşur.";
            } else if (t > config.question_count) {
              msg = `Kartda yalnız ${config.question_count} sual var.`;
            }
            return msg ? <p className="text-[11px] leading-snug text-amber-700">{msg}</p> : null;
          })()}
        </div>
      ))}
      <div className="px-3 py-2">
        <button
          type="button"
          className="text-[12px] font-medium text-[#0071e3]"
          onClick={() => {
            const lastTo = sections.length ? sections[sections.length - 1].to_q : 0;
            const from = lastTo + 1;
            onChange({
              ...config,
              mcq_sections: [
                ...sections,
                {
                  title: "Yeni fənn",
                  from_q: from,
                  to_q: from + 9,
                  columns_count: config.columns_count,
                },
              ],
            });
          }}
        >
          + Qrup əlavə et
        </button>
      </div>
    </div>
  );
}

export default function ConfigPanel({
  config,
  onChange,
  compact: _compact = false,
  examManaged = false,
  showMcqGridLabel = true,
  pagesCount,
  onPageMode,
}: Props) {
  const hasSections = (config.mcq_sections?.length ?? 0) > 0;
  const layoutLabel =
    hasSections || (config.mcq_options_layout ?? "vertical") === "vertical"
      ? `DİM (şaquli A–${"ABCDE"[Math.max(1, Math.min(5, config.options_per_question)) - 1]})`
      : "Köhnə (üfüqi)";
  const foldMode = (config.sheet_format ?? "standard") === "a3_duplex_fold";
  const a4Duplex = (config.sheet_format ?? "standard") === "a4_duplex";

  return (
    <div className="space-y-4">
      <Section title="Kart">
        <RowStack label="Başlıq" hint="PDF-də yaşıl zolaqda çap olunur">
          <input
            className={inpWide}
            type="text"
            value={config.title}
            onChange={(e) => onChange({ ...config, title: e.target.value })}
          />
        </RowStack>
        <RowStack label="Alt sətir" hint="Boş saxlayın — yalnız başlıq">
          <textarea
            className={`${inpWide} resize-none`}
            rows={2}
            placeholder="İstəyə görə"
            value={config.header_subtitle}
            onChange={(e) => onChange({ ...config, header_subtitle: e.target.value })}
          />
        </RowStack>
        <Row label="Kağız" border={false}>
          <select
            className={sel}
            disabled={a4Duplex || foldMode}
            title={
              foldMode
                ? "A3 qatlanan kart həmişə A3 üfüqi vərəqdir (4 × A4 panel)"
                : a4Duplex
                  ? "A4 iki üzlü kart həmişə A4-dür"
                  : undefined
            }
            value={config.paper_size}
            onChange={(e) => onChange({ ...config, paper_size: e.target.value as PaperSize })}
          >
            {(Object.keys(PAPER_LABELS) as PaperSize[]).map((k) => (
              <option key={k} value={k}>
                {PAPER_LABELS[k]}
              </option>
            ))}
          </select>
        </Row>
        <Row label="Kart formatı">
          <select
            className={sel}
            value={config.sheet_format ?? "standard"}
            onChange={(e) => {
              const fmt = e.target.value as SheetFormat;
              if (fmt === "a3_duplex_fold") {
                onChange(ensureFoldPanels({ ...config, sheet_format: fmt }));
              } else if (fmt === "a4_duplex") {
                onChange({
                  ...config,
                  sheet_format: fmt,
                  paper_size: "A4",
                  single_page_layout: false,
                });
              } else {
                // Ikiüzlü/qatlanan rejimdən çıxanda həmin rejimlərin yan təsirləri geri alınır
                // (single_page_layout A4-duplex-də false olmuşdu; A3L yalnız qatlanana məxsusdur).
                const leavingFold = foldMode;
                const leavingDuplex = a4Duplex;
                onChange({
                  ...config,
                  sheet_format: fmt,
                  paper_size: leavingFold || config.paper_size === "A3L" ? "A4" : config.paper_size,
                  ...(leavingDuplex ? { single_page_layout: true } : {}),
                });
              }
            }}
          >
            <option value="standard">Standart</option>
            <option value="a4_duplex">A4 iki üzlü (ön + arxa)</option>
            <option value="a3_duplex_fold">A3 qatlanan (4 panel)</option>
          </select>
        </Row>
        <Row
          label="Səhifə sayı"
          hint={
            foldMode
              ? "4 panel"
              : a4Duplex
                ? "həmişə 2"
                : pagesCount != null
                  ? `${pagesCount} səhifə${config.two_page_layout == null && pagesCount === 2 ? " (avto)" : ""}`
                  : undefined
          }
          border={false}
        >
          <div className={`inline-flex rounded-lg bg-slate-100 p-0.5 ${foldMode || a4Duplex ? "opacity-50" : ""}`}>
            {(
              [
                ["auto", "Avto"],
                ["one", "1"],
                ["two", "2"],
              ] as const
            ).map(([m, label]) => {
              const cur =
                config.two_page_layout === true ? "two" : config.two_page_layout === false ? "one" : "auto";
              return (
                <button
                  key={m}
                  type="button"
                  disabled={foldMode || a4Duplex || !onPageMode}
                  onClick={() => onPageMode?.(m)}
                  className={`min-w-[2.25rem] rounded-md px-2 py-1 text-[12px] font-semibold transition disabled:cursor-not-allowed ${
                    !foldMode && !a4Duplex && cur === m
                      ? "bg-white text-slate-900 shadow-sm"
                      : "text-slate-600 hover:text-slate-900"
                  }`}
                >
                  {label}
                </button>
              );
            })}
          </div>
        </Row>
        {!foldMode && !a4Duplex && config.two_page_layout === false && pagesCount === 2 ? (
          <p className="mx-1 mb-2 text-[11px] leading-snug text-amber-700">
            Məzmun bir səhifəyə sığmır. Sual sayını azaldın və ya sütun sayını artırın.
          </p>
        ) : null}
        {a4Duplex ? (
          <div className="mx-1 mb-2 rounded-lg border border-sky-200 bg-sky-50 px-2.5 py-2 text-[10px] leading-relaxed text-sky-950">
            <p className="font-semibold">A4 iki üzlü çap</p>
            <p className="mt-1 opacity-90">
              PDF 2 səhifə olur: Üz 1 — şəxsiyyət, Üz 2 — cavab şəbəkəsi. Printerdə «Duplex /
              iki tərəfli / long-edge» seçin.
            </p>
          </div>
        ) : null}
        {(config.sheet_format ?? "standard") === "a3_duplex_fold" ? (
          <div className="mx-1 mb-2 rounded-lg border border-[#c0176a33] bg-[#fde8f3]/90 px-2.5 py-2 text-[10px] leading-relaxed text-[#7a1048]">
            <p className="font-semibold">A3 qatlanan — 4 A4 panel</p>
            <p className="mt-1 opacity-90">
              Kanvasda P1–P4 / Üz 1–2 seçin. Suallar avtomatik panellərə bölünür; yeni açıq sual
              və qutular seçilmiş panelə əlavə olunur.
            </p>
            <button
              type="button"
              className="mt-1.5 text-[10px] font-semibold text-[#c0176a] underline"
              onClick={() => onChange(ensureFoldPanels(config, true))}
            >
              Sual bölgüsünü yenilə
            </button>
          </div>
        ) : null}
      </Section>

      {examManaged ? (
        <Section title="İmtahan" footer="Dəyişmək üçün imtahan parametrlərini redaktə edin.">
          <ExamSummary config={config} />
        </Section>
      ) : (
        <Section title="Sual şəbəkəsi">
          <div className="flex flex-wrap items-center gap-2 border-b border-slate-100 px-3 py-2">
            <button
              type="button"
              className="rounded-md border border-rose-300 bg-rose-50 px-2 py-1 text-[11px] font-semibold text-rose-900 hover:bg-rose-100"
              onClick={() =>
                onChange({
                  ...config,
                  options_per_question: 4,
                  question_count: config.question_count > 0 ? config.question_count : 30,
                  // DİM tipli şaquli zolaqlar + avtomatik sığdırma (həmişə eyni standart görünüş)
                  mcq_options_layout: "vertical",
                  mcq_hgap_mm: 3.35,
                  mcq_auto_fit: true,
                })
              }
            >
              DİM standartı
            </button>
            <span className="text-[10px] text-slate-500">
              A–D · şaquli zolaqlar · avtomatik sığdır · sual sayı saxlanılır (boşdursa 30)
            </span>
          </div>
          <Row label="Sual sayı">
            <input
              className={`${inp} w-16 text-right`}
              type="number"
              min={5}
              max={300}
              value={config.question_count}
              onChange={(e) => {
                const question_count = Number(e.target.value);
                const next = { ...config, question_count };
                onChange(
                  (config.sheet_format ?? "standard") === "a3_duplex_fold"
                    ? ensureFoldPanels(next)
                    : next,
                );
              }}
            />
          </Row>
          <Row label="Sütun">
            <select
              className={sel}
              value={config.columns_count}
              onChange={(e) =>
                onChange({ ...config, columns_count: Number(e.target.value) as SheetConfig["columns_count"] })
              }
            >
              {[1, 2, 3, 4, 5, 6].map((n) => (
                <option key={n} value={n}>
                  {n}
                </option>
              ))}
            </select>
          </Row>
          <Row label="Variant" border={false}>
            <div className="inline-flex rounded-lg bg-slate-100 p-0.5">
              {([2, 3, 4, 5] as const).map((n) => (
                <button
                  key={n}
                  type="button"
                  onClick={() => onChange({ ...config, options_per_question: n })}
                  className={`min-w-[2rem] rounded-md px-2 py-1 text-[12px] font-semibold transition ${
                    config.options_per_question === n
                      ? "bg-white text-slate-900 shadow-sm"
                      : "text-slate-600 hover:text-slate-900"
                  }`}
                >
                  {n}
                </button>
              ))}
            </div>
          </Row>
        </Section>
      )}

      <Section
        title="Cavab şəbəkəsi"
        footer={
          showMcqGridLabel
            ? "Maqenta başlıqdan tutub şəbəkəni sürükləyin."
            : "Hər fənn blokunu öz başlığından sürükləyin."
        }
      >
        {showMcqGridLabel ? (
          <RowStack label="Başlıq zolağı" hint="Kanvasta görünən mətn">
            <input
              className={inpWide}
              type="text"
              value={config.mcq_grid_label ?? "CAVABLAR"}
              onChange={(e) => onChange({ ...config, mcq_grid_label: e.target.value })}
              placeholder="CAVABLAR"
            />
          </RowStack>
        ) : null}

        {!foldMode && ((config.mcq_sections?.length ?? 0) > 0 || examManaged) ? (
          <div className={showMcqGridLabel ? "border-t border-slate-100" : ""}>
            <p className="px-3 pt-2.5 text-[11px] font-medium text-slate-500">Fənn qrupları</p>
            <McqSectionsEditor config={config} onChange={onChange} />
          </div>
        ) : null}

        <ToggleRow
          label="Dar fənn zolaqları"
          hint="Sütunlar arası məsafə 0.3 mm-ə qədər (universal kartlar)"
          checked={config.mcq_tight_strips === true}
          onChange={(v) => onChange({ ...config, mcq_tight_strips: v })}
        />
        <ToggleRow
          label="Avtomatik sığdır"
          hint="Balon və aralıqları kiçildir"
          checked={config.mcq_auto_fit !== false}
          onChange={(v) => onChange({ ...config, mcq_auto_fit: v })}
          border={false}
        />
      </Section>

      <Disclosure title="Təkmilləşdirilmiş" summary={layoutLabel} defaultOpen={false}>
        <Row label="Sual yerləşməsi">
          <select
            className={`${sel} max-w-[9rem]`}
            disabled={hasSections}
            title={hasSections ? "Fənn qrupları olan kartlar həmişə DİM tipli şaquli zolaqdır" : undefined}
            value={hasSections ? "vertical" : (config.mcq_options_layout ?? "vertical")}
            onChange={(e) => {
              const next = e.target.value as NonNullable<SheetConfig["mcq_options_layout"]>;
              const prev = config.mcq_options_layout ?? "vertical";
              const patch: Partial<SheetConfig> = { mcq_options_layout: next };
              // eyni mcq_hgap_mm: tower strip (~3.35) ≠ üfüqi option pitch (~7.5)
              if (prev !== next) {
                if (next === "horizontal" && config.mcq_hgap_mm < 6) {
                  patch.mcq_hgap_mm = 7.5;
                } else if (next === "vertical" && config.mcq_hgap_mm >= 6) {
                  patch.mcq_hgap_mm = 3.35;
                }
              }
              onChange({ ...config, ...patch });
            }}
          >
            <option value="vertical">DİM tipli</option>
            <option value="horizontal">Köhnə</option>
          </select>
        </Row>
        <Row
          label={!hasSections && (config.mcq_options_layout ?? "vertical") === "horizontal" ? "Variant aralığı" : "Sütun aralığı"}
          hint="mm"
        >
          <input
            className={`${inp} w-16 text-right`}
            type="number"
            step={0.05}
            min={config.mcq_tight_strips ? 0.3 : 2.25}
            max={12}
            value={config.mcq_hgap_mm}
            onChange={(e) => onChange({ ...config, mcq_hgap_mm: Number(e.target.value) })}
          />
        </Row>
        {config.mcq_auto_fit === false ? (
          <>
            <Row label="Balon Ø">
              <input
                className={`${inp} w-16 text-right`}
                type="number"
                step={0.05}
                min={2.8}
                max={8.5}
                value={config.mcq_bubble_d_mm}
                onChange={(e) => onChange({ ...config, mcq_bubble_d_mm: Number(e.target.value) })}
              />
            </Row>
            <Row label="Sətir aralığı" border={false}>
              <input
                className={`${inp} w-16 text-right`}
                type="number"
                step={0.05}
                min={3}
                max={14}
                value={config.mcq_vgap_mm}
                onChange={(e) => onChange({ ...config, mcq_vgap_mm: Number(e.target.value) })}
              />
            </Row>
          </>
        ) : null}
      </Disclosure>

      <Disclosure title="Peşəkar ölçülər" summary="Şəxsiyyət zonası mm" defaultOpen={false}>
        <Row label="Üfüqi hərf sətri" hint="yeni blok üçün">
          <input
            className={`${inp} w-14 text-right`}
            type="number"
            min={1}
            max={20}
            value={config.identity_ad_rows}
            onChange={(e) => onChange({ ...config, identity_ad_rows: Number(e.target.value) })}
          />
        </Row>
        <ToggleRow
          label="Sıx rəqəm sütunu"
          checked={config.identity_digit_compact}
          onChange={(v) => onChange({ ...config, identity_digit_compact: v })}
        />
        <ToggleRow
          label="MCQ ilə eyni balon ölçüsü"
          hint="Şəxsiyyət hərf/rəqəm"
          checked={config.identity_match_mcq_bubbles !== false}
          onChange={(v) => onChange({ ...config, identity_match_mcq_bubbles: v })}
        />
        <ToggleRow
          label="Öz qeyd mətni"
          checked={config.identity_show_notice !== false}
          onChange={(v) => onChange({ ...config, identity_show_notice: v })}
        />
        {config.identity_show_notice !== false ? (
          <RowStack label="Öz mətniniz" hint="Boş = kartda heç nə çəkilmir">
            <textarea
              className={`${inpWide} resize-none`}
              rows={2}
              placeholder="Məs: Yalnız qələm ilə doldurun…"
              value={config.identity_notice_text ?? ""}
              onChange={(e) => onChange({ ...config, identity_notice_text: e.target.value })}
            />
          </RowStack>
        ) : null}
        {config.identity_match_mcq_bubbles !== false ? (
          <p className="px-3 py-2 text-[10px] leading-snug text-slate-500">
            «MCQ ilə eyni balon ölçüsü» açıqdır — hərf/rəqəm ölçüləri avtomatik MCQ-dən götürülür. Əl ilə
            dəyişmək üçün onu söndürün.
          </p>
        ) : null}
        <div
          className={`grid grid-cols-2 gap-px bg-slate-100 ${
            config.identity_match_mcq_bubbles !== false ? "opacity-50" : ""
          }`}
        >
          {(
            [
              ["Hərf Ø", "identity_letter_d_mm"],
              ["Hərf gap", "identity_letter_hgap_mm"],
              ["Rəqəm Ø", "identity_digit_d_mm"],
              ["Rəqəm gap", "identity_digit_vgap_mm"],
            ] as const
          ).map(([lbl, key]) => (
            <div key={key} className="bg-white px-3 py-2">
              <span className="block text-[10px] text-slate-400">{lbl}</span>
              <input
                className={`${inpWide} mt-0.5`}
                type="number"
                step={0.05}
                disabled={config.identity_match_mcq_bubbles !== false}
                value={config[key]}
                onChange={(e) => onChange({ ...config, [key]: Number(e.target.value) })}
              />
            </div>
          ))}
        </div>
      </Disclosure>
    </div>
  );
}
