import { useMemo, useRef, useState, type FormEvent } from "react";
import type { SheetConfig } from "./hooks/useSheetConfig";
import { CHOICE_LETTERS, choiceGroupChoices, choiceGroupParts, openBlockKindLabel } from "./openBlockGeometry";

type BaseProps = {
  config: SheetConfig;
  answers: Record<number, string>;
  onChange: (answers: Record<number, string>) => void;
};

export type AnswerKeyPanelProps =
  | (BaseProps & { variant?: "compact"; onOpenWorkspace: () => void })
  | (BaseProps & { variant: "workspace" });

/** Kartdakı hər sual nömrəsinin növü: açar yalnız kartda həqiqətən olan sahələr üçün soruşulur. */
export type KeyItem =
  | { q: number; kind: "mcq" }
  | { q: number; kind: "grid_in"; length: number; alphabet: "digits" | "digits_dot" | "digits_letters_az" }
  | { q: number; kind: "choice_group"; parts: number; choices: number }
  | { q: number; kind: "essay" };

/** Bəndli sualda hələ seçilməmiş bəndin işarəsi (yadda saxlanılan açara düşmür). */
export const KEY_PART_BLANK = "_";

export function isKeyComplete(item: KeyItem, value: string): boolean {
  const v = String(value ?? "").trim();
  if (!v) return false;
  if (item.kind === "choice_group") return v.length === item.parts && !v.includes(KEY_PART_BLANK);
  return true;
}

/**
 * Kartın quruluşundan açar siyahısı:
 *  - Bölmələr (mcq_sections) varsa yalnız onların əhatə etdiyi nömrələr test sualıdır;
 *    yoxdursa 1..question_count (açıq suallar çıxılmaqla).
 *  - Grid-in / Bəndli sual / Esse nömrələri öz növü ilə əlavə olunur (question_count-dan böyük ola bilər).
 */
export function buildKeyItems(config: SheetConfig): KeyItem[] {
  const n = Math.min(300, Math.max(0, Math.floor(Number(config.question_count) || 0)));
  const open = new Map<number, KeyItem>();
  for (const ob of config.open_blocks ?? []) {
    const q = Number(ob.question_number);
    if (!Number.isFinite(q) || q < 1 || open.has(q)) continue;
    if (ob.kind === "essay") open.set(q, { q, kind: "essay" });
    else if (ob.kind === "choice_group")
      open.set(q, { q, kind: "choice_group", parts: choiceGroupParts(ob), choices: choiceGroupChoices(ob) });
    else
      open.set(q, {
        q,
        kind: "grid_in",
        length: Math.max(1, Math.min(12, Number(ob.answer_length) || 3)),
        alphabet:
          ob.alphabet === "digits_letters_az"
            ? "digits_letters_az"
            : ob.alphabet === "digits_dot"
              ? "digits_dot"
              : "digits",
      });
  }
  const secs = config.mcq_sections ?? [];
  const foldMode = (config.sheet_format ?? "standard") === "a3_duplex_fold";
  const items = new Map<number, KeyItem>();
  for (let q = 1; q <= n; q += 1) {
    if (open.has(q)) continue;
    if (secs.length && !foldMode && !secs.some((s) => q >= Number(s.from_q) && q <= Number(s.to_q))) continue;
    items.set(q, { q, kind: "mcq" });
  }
  for (const [q, it] of open) items.set(q, it);
  return [...items.values()].sort((a, b) => a.q - b.q);
}

export function keyableCount(items: KeyItem[]): number {
  return items.filter((i) => i.kind !== "essay").length;
}

export function countFilledItems(items: KeyItem[], answers: Record<number, string>): number {
  let c = 0;
  for (const it of items) {
    if (it.kind === "essay") continue;
    if (isKeyComplete(it, answers[it.q] ?? "")) c += 1;
  }
  return c;
}

function itemTitle(it: KeyItem): string {
  if (it.kind === "mcq") return "Test";
  if (it.kind === "essay") return openBlockKindLabel("essay");
  if (it.kind === "grid_in") return openBlockKindLabel("grid_in");
  return openBlockKindLabel("choice_group");
}

/** Bəndli sual: hər bənd üçün A/B/… seçimi; dəyər «ABBA» formasında, boş bənd «_» */
function ChoiceGroupKeyInput({
  item,
  value,
  onSet,
}: {
  item: Extract<KeyItem, { kind: "choice_group" }>;
  value: string;
  onSet: (v: string) => void;
}) {
  const cur = value.padEnd(item.parts, KEY_PART_BLANK).slice(0, item.parts).split("");
  const letters = CHOICE_LETTERS.slice(0, item.choices).split("");
  const setPart = (p: number, L: string) => {
    const next = [...cur];
    next[p] = next[p] === L ? KEY_PART_BLANK : L;
    const joined = next.join("");
    onSet(joined === KEY_PART_BLANK.repeat(item.parts) ? "" : joined);
  };
  return (
    <div className="flex flex-wrap justify-center gap-x-3 gap-y-2">
      {cur.map((c, p) => (
        <div key={p} className="flex flex-col items-center gap-1">
          <span className="text-[10px] font-semibold text-slate-400">{p + 1}</span>
          {letters.map((L) => {
            const on = c === L;
            return (
              <button
                key={L}
                type="button"
                aria-pressed={on}
                aria-label={`Sual ${item.q}, bənd ${p + 1}, variant ${L}`}
                className={`flex h-9 w-9 items-center justify-center rounded-full border-2 text-[13px] font-bold transition active:scale-[0.97] ${
                  on
                    ? "border-[#9b1257] bg-[#c0176a] text-white shadow-sm"
                    : "border-slate-300 bg-white text-slate-800 hover:border-[#c0176a]/50 hover:bg-[#fdf0f6]"
                }`}
                onClick={() => setPart(p, L)}
              >
                {L}
              </button>
            );
          })}
        </div>
      ))}
    </div>
  );
}

/** Modal / tam panel üçün rahat seçim şəbəkəsi */
export function AnswerKeyWorkspace({ config, answers, onChange }: BaseProps) {
  const items = useMemo(() => buildKeyItems(config), [config]);
  const total = keyableCount(items);
  const maxQ = items.length ? items[items.length - 1].q : 1;
  const hasMcq = items.some((i) => i.kind === "mcq");
  const letters = ["A", "B", "C", "D", "E"].slice(0, Math.max(2, Math.min(5, config.options_per_question)));
  const [jump, setJump] = useState("");
  const gridRef = useRef<HTMLDivElement>(null);

  const filled = useMemo(() => countFilledItems(items, answers), [items, answers]);
  const pct = total > 0 ? Math.round((filled / total) * 100) : 0;

  const setOne = (q: number, v: string) => {
    onChange({ ...answers, [q]: v });
  };

  const fillAll = (letter: string) => {
    const next: Record<number, string> = { ...answers };
    for (const it of items) if (it.kind === "mcq") next[it.q] = letter;
    onChange(next);
  };

  const clearAll = () => onChange({});

  const scrollToQuestion = (q: number) => {
    const el = gridRef.current?.querySelector(`[data-aq-q="${q}"]`);
    el?.scrollIntoView({ behavior: "smooth", block: "center" });
  };

  const onJumpSubmit = (e: FormEvent) => {
    e.preventDefault();
    const q = parseInt(jump, 10);
    if (Number.isFinite(q) && items.some((i) => i.q === q)) {
      scrollToQuestion(q);
      setJump("");
    }
  };

  return (
    <div className="flex min-h-0 flex-1 flex-col bg-slate-50/80">
      <div className="shrink-0 space-y-3 border-b border-slate-200/90 bg-white px-4 py-3 sm:px-5">
        <div className="flex flex-col gap-3 sm:flex-row sm:flex-wrap sm:items-center sm:justify-between">
          <div className="min-w-0 flex-1">
            <p className="text-[13px] text-slate-600">
              <span className="font-semibold text-slate-900">{filled}</span> / {total} cavab ·{" "}
              <span className="text-slate-500">{pct}%</span>
            </p>
            <div className="mt-2 h-2 overflow-hidden rounded-full bg-slate-200">
              <div
                className="h-full rounded-full bg-[#c0176a] transition-[width] duration-300"
                style={{ width: `${pct}%` }}
              />
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {hasMcq ? (
              <>
                <span className="text-[11px] text-slate-500">Hamısı:</span>
                {letters.map((L) => (
                  <button
                    key={L}
                    type="button"
                    className="rounded-lg border border-[#c0176a]/40 bg-[#fdf0f6] px-3 py-2 text-[13px] font-semibold text-[#7d0d46] hover:bg-[#fce8f3]"
                    onClick={() => fillAll(L)}
                  >
                    {L}
                  </button>
                ))}
              </>
            ) : null}
            <button
              type="button"
              className="rounded-lg border border-slate-300 px-3 py-2 text-[13px] text-slate-700 hover:bg-slate-50"
              onClick={clearAll}
            >
              Təmizlə
            </button>
          </div>
        </div>
        <form onSubmit={onJumpSubmit} className="flex flex-wrap items-center gap-2">
          <label htmlFor="aq-jump" className="text-[12px] font-medium text-slate-600">
            Suala keç:
          </label>
          <input
            id="aq-jump"
            type="number"
            min={1}
            max={maxQ}
            placeholder={`1–${maxQ}`}
            value={jump}
            onChange={(e) => setJump(e.target.value)}
            className="w-24 rounded-lg border border-slate-200 px-3 py-2 text-[14px] outline-none focus:border-[#c0176a]/50 focus:ring-2 focus:ring-[#c0176a]/15"
          />
          <button
            type="submit"
            className="rounded-lg bg-slate-900 px-4 py-2 text-[13px] font-medium text-white hover:bg-slate-800"
          >
            Göstər
          </button>
        </form>
      </div>

      <div ref={gridRef} className="min-h-0 flex-1 overflow-y-auto overscroll-contain px-3 py-4 sm:px-5">
        {items.length === 0 ? (
          <p className="mx-auto max-w-md py-10 text-center text-[13px] text-slate-500">
            Kartda hələ sual yoxdur. «Kart» sekməsində sual sayını verin və ya «Əlavə et» ilə açıq sual əlavə edin.
          </p>
        ) : null}
        <div className="mx-auto grid max-w-[1100px] grid-cols-2 gap-3 sm:grid-cols-3 sm:gap-3 md:grid-cols-4 lg:grid-cols-5 xl:grid-cols-6">
          {items.map((it) => {
            const cur = answers[it.q] ?? "";
            const wide = it.kind === "choice_group" || it.kind === "grid_in";
            return (
              <div
                key={it.q}
                data-aq-q={it.q}
                className={`rounded-xl border border-slate-200/90 bg-white p-3 shadow-sm ring-1 ring-black/[0.03] ${
                  wide ? "col-span-2" : ""
                }`}
              >
                <div className="mb-2.5 text-center">
                  <span className="text-[11px] font-semibold uppercase tracking-wide text-slate-400">
                    Sual · {itemTitle(it)}
                  </span>
                  <div className="text-[17px] font-bold tabular-nums text-slate-900">{it.q}</div>
                </div>

                {it.kind === "mcq" ? (
                  <div className="flex flex-wrap justify-center gap-2">
                    {letters.map((L) => {
                      const on = cur === L;
                      return (
                        <button
                          key={L}
                          type="button"
                          aria-pressed={on}
                          aria-label={`Sual ${it.q}, variant ${L}`}
                          className={`flex h-11 min-h-[44px] min-w-[44px] shrink-0 items-center justify-center rounded-full border-2 text-[15px] font-bold transition active:scale-[0.97] ${
                            on
                              ? "border-[#9b1257] bg-[#c0176a] text-white shadow-md"
                              : "border-slate-300 bg-white text-slate-800 hover:border-[#c0176a]/50 hover:bg-[#fdf0f6]"
                          }`}
                          onClick={() => setOne(it.q, on ? "" : L)}
                        >
                          {L}
                        </button>
                      );
                    })}
                  </div>
                ) : null}

                {it.kind === "grid_in" ? (
                  <div className="flex justify-center">
                    <input
                      type="text"
                      inputMode={it.alphabet === "digits" || it.alphabet === "digits_dot" ? "decimal" : "text"}
                      maxLength={it.length}
                      value={cur}
                      aria-label={`Sual ${it.q}, cavab (${it.length} simvol)`}
                      placeholder={"0".repeat(it.length)}
                      onChange={(e) => {
                        let v = e.target.value.toUpperCase().replace(/\s+/g, "");
                        if (it.alphabet === "digits") v = v.replace(/[^0-9]/g, "");
                        else if (it.alphabet === "digits_dot") v = v.replace(/[^0-9.]/g, "");
                        setOne(it.q, v.slice(0, it.length));
                      }}
                      className="w-40 rounded-lg border border-slate-300 px-3 py-2 text-center font-mono text-[16px] tracking-[0.3em] outline-none focus:border-[#c0176a]/60 focus:ring-2 focus:ring-[#c0176a]/15"
                    />
                  </div>
                ) : null}

                {it.kind === "choice_group" ? (
                  <ChoiceGroupKeyInput item={it} value={cur} onSet={(v) => setOne(it.q, v)} />
                ) : null}

                {it.kind === "essay" ? (
                  <p className="text-center text-[11px] leading-snug text-slate-500">
                    Esse — açar yoxdur, əl ilə qiymətləndirilir
                  </p>
                ) : null}

                {it.kind !== "essay" && cur ? (
                  <button
                    type="button"
                    className="mx-auto mt-2 block text-[11px] text-slate-500 underline decoration-dotted hover:text-slate-800"
                    onClick={() => setOne(it.q, "")}
                  >
                    sıfırla
                  </button>
                ) : null}
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}

/** Yan panel: xülasə; tam UI modalda */
export default function AnswerKeyPanel(props: AnswerKeyPanelProps) {
  if (props.variant === "workspace") {
    return <AnswerKeyWorkspace config={props.config} answers={props.answers} onChange={props.onChange} />;
  }

  const { config, answers, onOpenWorkspace } = props;
  const items = useMemo(() => buildKeyItems(config), [config]);
  const total = keyableCount(items);
  const filled = useMemo(() => countFilledItems(items, answers), [items, answers]);

  return (
    <div className="space-y-3 print:hidden">
      <div>
        <h3 className="text-[12px] font-semibold text-slate-900">Cavab açarı</h3>
        <p className="mt-1 text-[10px] leading-snug text-slate-500">
          Dar paneldə siyahı sığmır. Rahat seçim üçün böyük panel açılır.
        </p>
      </div>
      <div className="rounded-xl border border-slate-200 bg-slate-50/90 p-3">
        <p className="text-[20px] font-bold tabular-nums text-slate-900">
          {filled}
          <span className="text-[13px] font-normal text-slate-500"> / {total}</span>
        </p>
        <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-slate-200">
          <div
            className="h-full rounded-full bg-[#c0176a]"
            style={{ width: `${total ? (filled / total) * 100 : 0}%` }}
          />
        </div>
      </div>
      <button
        type="button"
        onClick={onOpenWorkspace}
        className="w-full rounded-xl px-4 py-3 text-[13px] font-semibold text-white shadow-md transition hover:opacity-95 active:scale-[0.99]"
        style={{ background: "#c0176a" }}
      >
        Cavabları seç…
      </button>
    </div>
  );
}
