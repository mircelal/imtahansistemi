import type { ReactNode } from "react";
import type { InfoBox, McqSection, OpenBlock, SheetConfig } from "./hooks/useSheetConfig";
import SelectionHeader from "./components/SelectionHeader";
import { CHOICE_GROUP_BUBBLE_D_MM, CHOICE_GROUP_CELL_MM, openBlockKindLabel } from "./openBlockGeometry";
import {
  ESSAY_BOX_SIZES,
  essayBoxHeightMm,
  essaySizeIdFromLines,
} from "../Exams/essayBoxSizes";

const inp =
  "w-full rounded-lg border border-slate-200 bg-white px-2.5 py-2 text-[12px] text-slate-900 outline-none transition focus:border-[#c0176a] focus:ring-1 focus:ring-[#fce8f3]";

function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <label className="block space-y-1">
      <span className="block text-[10px] font-semibold uppercase tracking-wide text-slate-500">{label}</span>
      {children}
    </label>
  );
}

function NumInput({
  value,
  onChange,
  step = 1,
  min,
  max,
  placeholder,
}: {
  value: number | undefined;
  onChange: (v: number) => void;
  step?: number;
  min?: number;
  max?: number;
  placeholder?: string;
}) {
  return (
    <input
      className={inp}
      type="number"
      step={step}
      min={min}
      max={max}
      placeholder={placeholder}
      value={value === undefined || Number.isNaN(value) ? "" : Number(Number(value).toFixed(2))}
      onChange={(e) => {
        const n = Number(e.target.value);
        if (e.target.value !== "" && Number.isFinite(n)) onChange(n);
      }}
    />
  );
}

function DeleteButton({ onClick, children }: { onClick: () => void; children: ReactNode }) {
  return (
    <button
      type="button"
      onClick={onClick}
      className="rounded-full px-3 py-1.5 text-[12px] font-medium text-red-600 transition hover:bg-red-50"
    >
      {children}
    </button>
  );
}

// ─── Fənn bölməsi ────────────────────────────────────────────────────────────

export function McqSectionPanel({
  section,
  index,
  config,
  onChange,
  onResetPosition,
  onClose,
  minTopMm,
}: {
  section: McqSection;
  index: number;
  config: SheetConfig;
  onChange: (next: McqSection) => void;
  onResetPosition: () => void;
  onClose: () => void;
  /** Şəxsiyyət zonasının altı (mm); 1-ci səhifədə bölmə bundan yuxarı düşə bilməz. */
  minTopMm?: number;
}) {
  const topTooHigh =
    minTopMm != null && section.top_mm != null && Number.isFinite(section.top_mm) && section.top_mm < minTopMm - 0.01;
  return (
    <div>
      <SelectionHeader
        kind={`Fənn bölməsi #${index + 1}`}
        title={section.title || "(adsız bölmə)"}
        onClose={onClose}
      />
      <div className="space-y-4 p-4">
        <p className="text-[11px] leading-relaxed text-slate-500">
          Bu fənnin cavab zolağı. Kanvasda maqenta başlıqdan tutub sürükləyin və ya mövqeni aşağıdan yazın.
        </p>
        <Field label="Fənn adı">
          <input
            className={inp}
            value={section.title}
            onChange={(e) => onChange({ ...section, title: e.target.value })}
            placeholder="məs. Riyaziyyat"
          />
        </Field>
        <div className="grid grid-cols-3 gap-2">
          <Field label="Başlanğıc">
            <NumInput value={section.from_q} min={1} onChange={(v) => onChange({ ...section, from_q: v })} />
          </Field>
          <Field label="Son">
            <NumInput value={section.to_q} min={1} onChange={(v) => onChange({ ...section, to_q: v })} />
          </Field>
          <Field label="Sütun">
            <select
              className={inp}
              value={section.columns_count ?? config.columns_count}
              onChange={(e) =>
                onChange({ ...section, columns_count: Number(e.target.value) as McqSection["columns_count"] })
              }
            >
              {[1, 2, 3, 4, 5, 6].map((n) => (
                <option key={n} value={n}>
                  {n}
                </option>
              ))}
            </select>
          </Field>
        </div>
        <div className="grid grid-cols-2 gap-2">
          <Field label="Yuxarı (mm)">
            <NumInput
              value={section.top_mm}
              step={0.5}
              placeholder="avto"
              onChange={(v) => onChange({ ...section, top_mm: v })}
            />
          </Field>
          <Field label="Sol (mm)">
            <NumInput
              value={section.left_mm}
              step={0.5}
              placeholder="avto"
              onChange={(v) => onChange({ ...section, left_mm: v })}
            />
          </Field>
        </div>
        {minTopMm != null ? (
          <p
            className={`text-[11px] leading-relaxed ${topTooHigh ? "font-medium text-amber-700" : "text-slate-500"}`}
          >
            {topTooHigh
              ? `Yazılan mövqe şəxsiyyət bloklarının üstünə düşür; ${minTopMm.toFixed(1)} mm-ə qaldırılacaq.`
              : `Ən yuxarı icazə verilən mövqe: ${minTopMm.toFixed(1)} mm (şəxsiyyət blokunun altı).`}
          </p>
        ) : null}
        <button
          type="button"
          onClick={onResetPosition}
          className="w-full rounded-lg border border-slate-200 bg-white py-2 text-[12px] font-medium text-slate-700 transition hover:bg-slate-50"
        >
          Mövqeni avtomatik et
        </button>
      </div>
    </div>
  );
}

// ─── Açıq sual bloku (grid-in / esse) ───────────────────────────────────────

export function OpenBlockPanel({
  block,
  index,
  foldMode,
  onChange,
  onRemove,
  onClose,
}: {
  block: OpenBlock;
  index: number;
  foldMode: boolean;
  onChange: (next: OpenBlock) => void;
  onRemove: () => void;
  onClose: () => void;
}) {
  const kindLabel = `${openBlockKindLabel(block.kind)} bloku`;
  return (
    <div>
      <SelectionHeader
        kind={`${kindLabel} #${index + 1}`}
        title={`Sual ${block.question_number} · ${openBlockKindLabel(block.kind)}`}
        onClose={onClose}
        action={<DeleteButton onClick={onRemove}>Sil</DeleteButton>}
      />
      <div className="space-y-4 p-4">
        <div className="grid grid-cols-2 gap-2">
          <Field label="Sual №">
            <NumInput value={block.question_number} min={1} onChange={(v) => onChange({ ...block, question_number: v })} />
          </Field>
          {foldMode ? (
            <Field label="Panel">
              <NumInput value={block.panel ?? 1} min={1} max={4} onChange={(v) => onChange({ ...block, panel: v })} />
            </Field>
          ) : (
            <Field label="Səhifə">
              <NumInput value={block.page ?? 1} min={1} max={2} onChange={(v) => onChange({ ...block, page: v })} />
            </Field>
          )}
          <Field label="X (mm)">
            <NumInput value={block.x_mm} step={0.5} onChange={(v) => onChange({ ...block, x_mm: v })} />
          </Field>
          <Field label="Y (mm)">
            <NumInput value={block.y_mm} step={0.5} onChange={(v) => onChange({ ...block, y_mm: v })} />
          </Field>
        </div>
        {block.kind === "choice_group" ? (
          <div className="space-y-2">
            <div className="grid grid-cols-2 gap-2">
              <Field label="Bənd sayı">
                <NumInput
                  value={block.answer_length ?? 4}
                  min={1}
                  max={12}
                  onChange={(v) => onChange({ ...block, answer_length: v })}
                />
              </Field>
              <Field label="Variant sayı">
                <NumInput
                  value={block.choices ?? 2}
                  min={2}
                  max={5}
                  onChange={(v) => onChange({ ...block, choices: v })}
                />
              </Field>
            </div>
            <div className="grid grid-cols-2 gap-2">
              <Field label="Hüceyrə (mm)">
                <NumInput
                  value={block.cell_mm ?? CHOICE_GROUP_CELL_MM}
                  step={0.025}
                  min={3}
                  max={8}
                  onChange={(v) => onChange({ ...block, cell_mm: v })}
                />
              </Field>
              <Field label="Balon Ø (mm)">
                <NumInput
                  value={block.bubble_d_mm ?? CHOICE_GROUP_BUBBLE_D_MM}
                  step={0.05}
                  min={2}
                  max={7}
                  onChange={(v) => onChange({ ...block, bubble_d_mm: v })}
                />
              </Field>
            </div>
            <p className="text-[11px] leading-relaxed text-slate-500">
              Hər bənddə bir variant qaralanır. Cavab açarı bənd sayı qədər hərfdir (məs. 4 bənd: ABBA).
            </p>
          </div>
        ) : block.kind === "grid_in" ? (
          <div className="grid grid-cols-2 gap-2">
            <Field label="Sətir sayı">
              <NumInput
                value={block.rows ?? 1}
                min={1}
                max={8}
                onChange={(v) =>
                  onChange({
                    ...block,
                    rows: v,
                    answer_length: v > 1 ? v : block.answer_length ?? 3,
                  })
                }
              />
            </Field>
            <Field label="Cavab uzunluğu">
              <NumInput
                value={block.answer_length ?? 3}
                min={1}
                max={12}
                onChange={(v) => onChange({ ...block, answer_length: v, rows: v > 1 && (block.rows ?? 1) > 1 ? v : 1 })}
              />
            </Field>
            <Field label="Əlifba">
              <select
                className={inp}
                value={block.alphabet ?? "digits"}
                onChange={(e) =>
                  onChange({
                    ...block,
                    alphabet: e.target.value as "digits" | "digits_dot" | "digits_letters_az",
                  })
                }
              >
                <option value="digits">0–9</option>
                <option value="digits_dot">0–9 + nöqtə (.)</option>
                <option value="digits_letters_az">0–9 + AZ latın</option>
              </select>
            </Field>
          </div>
        ) : (
          <div className="space-y-2">
            <Field label="Yazı kartı ölçüsü">
              <div className="flex flex-wrap gap-1">
                {ESSAY_BOX_SIZES.map((s) => {
                  const active = essaySizeIdFromLines(Number(block.max_lines) || 9) === s.id;
                  return (
                    <button
                      key={s.id}
                      type="button"
                      className={`rounded-md px-2 py-1 text-[11px] font-semibold ring-1 transition ${
                        active
                          ? "bg-[#c0176a] text-white ring-[#9d1256]"
                          : "bg-white text-slate-800 ring-slate-200 hover:bg-[#fce8f3]"
                      }`}
                      onClick={() =>
                        onChange({
                          ...block,
                          max_lines: s.lines,
                          box_h_mm: essayBoxHeightMm(s.lines),
                        })
                      }
                    >
                      {s.label}
                      <span className={`ml-1 font-normal ${active ? "text-white/80" : "text-slate-500"}`}>
                        {s.lines}s
                      </span>
                    </button>
                  );
                })}
              </div>
            </Field>
            <div className="grid grid-cols-3 gap-2">
              <Field label="En (mm)">
                <NumInput value={block.box_w_mm ?? 55} onChange={(v) => onChange({ ...block, box_w_mm: v })} />
              </Field>
              <Field label="Hün. (mm)">
                <NumInput value={block.box_h_mm ?? 45} onChange={(v) => onChange({ ...block, box_h_mm: v })} />
              </Field>
              <Field label="Sətir">
                <NumInput
                  value={block.max_lines ?? 9}
                  min={1}
                  max={40}
                  onChange={(v) =>
                    onChange({
                      ...block,
                      max_lines: v,
                      box_h_mm: essayBoxHeightMm(v),
                    })
                  }
                />
              </Field>
            </div>
          </div>
        )}
        {block.kind === "essay" ? (
          <Field label="Maksimum bal">
            <NumInput
              value={block.max_points}
              placeholder="—"
              onChange={(v) => onChange({ ...block, max_points: v })}
            />
          </Field>
        ) : null}
      </div>
    </div>
  );
}

// ─── Məlumat qutusu ──────────────────────────────────────────────────────────

export function InfoBoxPanel({
  box,
  index,
  onChange,
  onRemove,
  onClose,
}: {
  box: InfoBox;
  index: number;
  onChange: (next: InfoBox) => void;
  onRemove: () => void;
  onClose: () => void;
}) {
  return (
    <div>
      <SelectionHeader
        kind="Məlumat qutusu"
        title={`Qutu #${index + 1} (Ad, Soyad…)`}
        onClose={onClose}
        action={<DeleteButton onClick={onRemove}>Sil</DeleteButton>}
      />
      <div className="space-y-4 p-4">
        <p className="text-[11px] leading-relaxed text-slate-500">
          Əlyazma məlumat qutusu — yalnız çap üçündür, OMR sahəsi deyil.
        </p>
        <div className="grid grid-cols-2 gap-2">
          <Field label="X (mm)">
            <NumInput value={box.x_mm} step={0.5} onChange={(v) => onChange({ ...box, x_mm: v })} />
          </Field>
          <Field label="Y (mm)">
            <NumInput value={box.y_mm} step={0.5} onChange={(v) => onChange({ ...box, y_mm: v })} />
          </Field>
          <Field label="En (mm)">
            <NumInput value={box.w_mm ?? 80} onChange={(v) => onChange({ ...box, w_mm: v })} />
          </Field>
          <Field label="Sətir hün. (mm)">
            <NumInput value={box.row_mm ?? 6} step={0.5} onChange={(v) => onChange({ ...box, row_mm: v })} />
          </Field>
          <Field label="Səhifə">
            <NumInput value={box.page ?? 1} min={1} max={2} onChange={(v) => onChange({ ...box, page: v })} />
          </Field>
        </div>
      </div>
    </div>
  );
}
