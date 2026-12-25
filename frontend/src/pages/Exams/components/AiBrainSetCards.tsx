import type { ReactNode } from "react";
import { useQuery } from "@tanstack/react-query";
import { gradeLabel, type BookSector } from "../../../api/aiBrainBooks";
import {
  availableCounts,
  type AssetSource,
  type BankCard,
  type PassagePer,
  type SetCards,
  type SetFormat,
} from "../../../api/aiBrainSets";
import type { SampleCardPlan } from "../../../api/aiBrainSamples";

export type CardKey = keyof SetCards;
export type CardsDraft = SetCards & { off: Record<CardKey, string[]> };
export type CardRow = { code: string; title: string; subject: string | null; size: number };

const IMAGE_DEFAULT = ["riyaziyyat", "tebiet", "fizika", "kimya", "biologiya", "cografiya"];
const PASSAGE_DEFAULT = ["ana_dili", "ingilis", "rus_dili", "edebiyyat"];
const SENTENCES = Array.from({ length: 47 }, (_, i) => i + 4);
const PER_TEXT = Array.from({ length: 19 }, (_, i) => i + 2);
const ASSET_SOURCES: AssetSource[] = ["book", "exam", "ai"];

function pickedSources(card?: { source?: string; sources?: AssetSource[] }): AssetSource[] {
  if (card?.sources?.length) return ASSET_SOURCES.filter((s) => card.sources?.includes(s));
  if (card?.source === "all") return [...ASSET_SOURCES];
  if (card?.source === "exam" || card?.source === "ai" || card?.source === "book") return [card.source];
  return ["book"];
}

function sourceField(sources: AssetSource[]): AssetSource | "all" {
  return sources.length === ASSET_SOURCES.length ? "all" : sources[0] ?? "book";
}

function pickedBankSources(card?: { source?: string; sources?: AssetSource[] }): AssetSource[] {
  if (card?.sources?.length) return ASSET_SOURCES.filter((s) => card.sources?.includes(s));
  if (!card?.source || card.source === "all") return [...ASSET_SOURCES];
  if (card.source === "exam" || card.source === "ai" || card.source === "book") return [card.source];
  return [...ASSET_SOURCES];
}

export function defaultCards(rows: CardRow[], prev?: CardsDraft): CardsDraft {
  const by = <T,>(f: (r: CardRow) => T) => Object.fromEntries(rows.map((r) => [r.code, f(r)]));
  const isPassage = (r: CardRow) => !!r.subject && PASSAGE_DEFAULT.includes(r.subject);
  const imageSources = pickedSources(prev?.images);
  const passageSources = pickedSources(prev?.passages);
  const bankSources = pickedBankSources(prev?.bank);
  const variantSources = pickedBankSources(prev?.variant);
  return {
    bank: { format: prev?.bank.format ?? null, grade: prev?.bank.grade ?? null, source: sourceField(bankSources), sources: bankSources, counts: by((r) => Math.round(r.size * 0.2)) },
    variant: { format: prev?.variant.format ?? null, grade: prev?.variant.grade ?? null, source: sourceField(variantSources), sources: variantSources, counts: by((r) => Math.round(r.size * 0.3)) },
    images: { source: sourceField(imageSources), sources: imageSources, counts: by((r) => (r.subject && IMAGE_DEFAULT.includes(r.subject) ? Math.round(r.size * 0.1) : 0)), schemes: by((r) => prev?.images.schemes?.[r.code] ?? 0) },
    passages: { source: sourceField(passageSources), sources: passageSources, per: by((r) => ({ texts: isPassage(r) ? 1 : 0, sentences: 8, questions: 4, items: isPassage(r) ? [{ sentences: 8, questions: 4 }] : [] })) },
    off: {
      bank: [],
      variant: [],
      images: rows.filter((r) => !r.subject || !IMAGE_DEFAULT.includes(r.subject)).map((r) => r.code),
      passages: rows.filter((r) => !isPassage(r)).map((r) => r.code),
    },
  };
}

export function applySampleCards(
  cards: CardsDraft,
  rows: CardRow[],
  ranges: { code: string; from_q: number; to_q: number }[],
  plan: SampleCardPlan,
): CardsDraft {
  const images = { ...cards.images.counts };
  const schemes = { ...(cards.images.schemes ?? {}) };
  const per = { ...cards.passages.per };
  const offImages: string[] = [];
  const offPassages: string[] = [];
  for (const row of rows) {
    const section = plan.sections?.find((s) => s.subject === row.subject);
    const span = ranges.find((r) => r.code === row.code);
    const from = span?.from_q ?? 1;
    const to = span?.to_q ?? row.size;
    const schemeNums = plan.schemes ?? [];
    const sch = section?.schemes ?? schemeNums.filter((n) => n >= from && n <= to).length;
    const img = section ? (section.pictures ?? Math.max(0, section.images - sch)) : plan.images.filter((n) => n >= from && n <= to && !schemeNums.includes(n)).length;
    images[row.code] = img;
    schemes[row.code] = sch;
    if (!img && !sch) offImages.push(row.code);
    const passes = section
      ? section.passages
      : plan.passages.filter((p) => p.to_q >= from && p.from_q <= to).map((p) => ({ sentences: p.sentences, questions: p.questions }));
    if (!passes.length) {
      per[row.code] = { texts: 0, sentences: 8, questions: 4, items: [] };
      offPassages.push(row.code);
    } else {
      const items = passes.map((p) => ({
        sentences: Math.min(50, Math.max(4, p.sentences || 8)),
        questions: Math.min(20, Math.max(2, p.questions || 2)),
      }));
      per[row.code] = { texts: items.length, sentences: items[0].sentences, questions: items[0].questions, items };
    }
  }
  return {
    ...cards,
    images: { ...cards.images, counts: images, schemes },
    passages: { ...cards.passages, per },
    off: { ...cards.off, images: offImages, passages: offPassages },
  };
}

export function cardsPayload(d: CardsDraft): SetCards {
  const zero = (key: CardKey, counts: Record<string, number>) =>
    Object.fromEntries(Object.entries(counts).map(([c, n]) => [c, d.off[key].includes(c) ? 0 : n]));
  return {
    bank: { ...d.bank, source: sourceField(pickedBankSources(d.bank)), sources: pickedBankSources(d.bank), counts: zero("bank", d.bank.counts) },
    variant: { ...d.variant, source: sourceField(pickedBankSources(d.variant)), sources: pickedBankSources(d.variant), counts: zero("variant", d.variant.counts) },
    images: { ...d.images, source: sourceField(pickedSources(d.images)), sources: pickedSources(d.images), counts: zero("images", d.images.counts), schemes: zero("images", d.images.schemes ?? {}) },
    passages: {
      ...d.passages,
      source: sourceField(pickedSources(d.passages)),
      sources: pickedSources(d.passages),
      per: Object.fromEntries(Object.entries(d.passages.per).map(([c, p]) => [c, d.off.passages.includes(c) ? { ...p, texts: 0 } : p])),
    },
  };
}

const sel = "min-h-9 w-full rounded-[8px] bg-white px-2 text-[13px] ring-1 ring-slate-200";
const th = "px-2 py-2 text-left text-[12px] font-semibold text-[#3a3a3c]";
const td = "px-2 py-1.5 text-[13px]";

function Icon({ path }: { path: string }) {
  return (
    <svg viewBox="0 0 24 24" className="h-[18px] w-[18px] shrink-0 text-[#2563eb]" fill="none" stroke="currentColor" strokeWidth={1.7} strokeLinecap="round" strokeLinejoin="round">
      <path d={path} />
    </svg>
  );
}

const ICONS: Record<string, string> = {
  book: "M2 5c3-1 6-1 10 1 4-2 7-2 10-1v14c-3-1-6-1-10 1-4-2-7-2-10-1zM12 6v14",
  calc: "M6 3h12v18H6zM9 7h6M9 11h1M12 11h1M15 11h0M9 14h1M12 14h1M15 14h0M9 17h1M12 17h1",
  leaf: "M5 19c0-9 6-14 15-14 0 9-5 15-14 15M5 19l7-7",
  atom: "M12 12h.01M4 12c0-2 4-4 8-4s8 2 8 4-4 4-8 4-8-2-8-4zM8 5c2-1 5 2 7 6s2 8 1 9-5-2-7-6-2-8-1-9z",
  globe: "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM3 12h18M12 3c3 3 3 15 0 18M12 3c-3 3-3 15 0 18",
  flask: "M9 3h6M10 3v6l-5 9a2 2 0 0 0 2 3h10a2 2 0 0 0 2-3l-5-9V3",
  doc: "M6 3h8l4 4v14H6zM14 3v4h4",
};
const SUBJECT_ICON: Record<string, string> = {
  ana_dili: "book", edebiyyat: "book", riyaziyyat: "calc", tebiet: "leaf", biologiya: "leaf", hayat_bilgisi: "leaf",
  fizika: "atom", cografiya: "globe", kimya: "flask",
};

function SubjectIcon({ subject }: { subject: string | null }) {
  if (subject === "ingilis" || subject === "rus_dili") {
    return (
      <span className="flex h-[18px] min-w-[22px] items-center justify-center rounded-full text-[9px] font-bold text-[#2563eb] ring-1 ring-[#2563eb]">
        {subject === "ingilis" ? "EN" : "RU"}
      </span>
    );
  }
  return <Icon path={ICONS[SUBJECT_ICON[subject ?? ""] ?? "doc"]} />;
}

function Stepper({ value, max, onChange, disabled }: { value: number; max: number; onChange: (n: number) => void; disabled?: boolean }) {
  const set = (n: number) => onChange(Math.max(0, Math.min(max, Math.round(n) || 0)));
  const btn = "flex h-8 w-8 items-center justify-center text-[16px] text-[#3a3a3c] disabled:opacity-30";
  return (
    <span className={`inline-flex items-center rounded-[8px] bg-white ring-1 ring-slate-200 ${disabled ? "opacity-40" : ""}`}>
      <button type="button" className={btn} disabled={disabled || value <= 0} onClick={() => set(value - 1)}>
        −
      </button>
      <input
        className="h-8 w-10 bg-transparent text-center text-[13px] font-semibold outline-none"
        value={value}
        disabled={disabled}
        onChange={(e) => set(Number(e.target.value))}
      />
      <button type="button" className={btn} disabled={disabled || value >= max} onClick={() => set(value + 1)}>
        +
      </button>
    </span>
  );
}

const HEAD_ICONS: Record<string, string> = {
  bank: "M4 6c0-1.7 3.6-3 8-3s8 1.3 8 3-3.6 3-8 3-8-1.3-8-3zM4 6v6c0 1.7 3.6 3 8 3s8-1.3 8-3V6M4 12v6c0 1.7 3.6 3 8 3s8-1.3 8-3v-6",
  variant: "M4 12a8 8 0 0 1 14-5l2 2M20 4v5h-5M20 12a8 8 0 0 1-14 5l-2-2M4 20v-5h5",
  image: "M3 5h18v14H3zM3 16l5-5 4 4 3-3 6 6M15.5 9.5h.01",
  passage: "M2 5c3-1 6-1 10 1 4-2 7-2 10-1v14c-3-1-6-1-10 1-4-2-7-2-10-1zM12 6v14M5 9h4M5 12h4M15 9h4M15 12h4",
};

function Card({ title, icon, tone, children }: { title: string; icon: string; tone: string; children: ReactNode }) {
  return (
    <section className="rounded-[14px] bg-white ring-1 ring-slate-200">
      <header className={`flex items-center gap-2 rounded-t-[14px] border-b border-slate-200 px-4 py-3 ${tone}`}>
        <svg viewBox="0 0 24 24" className="h-6 w-6 shrink-0" fill="none" stroke="currentColor" strokeWidth={1.8} strokeLinecap="round" strokeLinejoin="round">
          <path d={HEAD_ICONS[icon]} />
        </svg>
        <h4 className="text-[15px] font-bold text-[#1d1d1f]">{title}</h4>
      </header>
      <div className="space-y-3 p-4">{children}</div>
    </section>
  );
}

function SourceChecks({ value, onChange, book = "Kitabdan", exam = "İmtahandan" }: { value: AssetSource[]; onChange: (v: AssetSource[]) => void; book?: string; exam?: string }) {
  const allOn = ASSET_SOURCES.every((s) => value.includes(s));
  const set = (next: AssetSource[]) => {
    if (next.length) onChange(ASSET_SOURCES.filter((s) => next.includes(s)));
  };
  return (
    <div>
      <p className="mb-1 text-[12px] font-semibold text-[#3a3a3c]">Mənbə</p>
      <div className="flex flex-wrap gap-x-5 gap-y-1">
        <label className="flex items-center gap-1.5 text-[13px]">
          <input type="checkbox" checked={allOn} onChange={() => set(allOn ? ["book"] : [...ASSET_SOURCES])} />
          Hamısı
        </label>
        {(
          [
            ["book", book],
            ["exam", exam],
            ["ai", "AI"],
          ] as [AssetSource, string][]
        ).map(([v, label]) => (
          <label key={v} className="flex items-center gap-1.5 text-[13px]">
            <input
              type="checkbox"
              checked={value.includes(v)}
              onChange={() => set(value.includes(v) ? value.filter((s) => s !== v) : [...value, v])}
            />
            {label}
          </label>
        ))}
      </div>
    </div>
  );
}

type Props = {
  sector: BookSector;
  grade: number;
  formats: SetFormat[];
  rows: CardRow[];
  value: CardsDraft;
  onChange: (d: CardsDraft) => void;
};

function Table({ head, children }: { head: ReactNode; children: ReactNode }) {
  return (
    <div className="overflow-x-auto rounded-[10px] ring-1 ring-slate-200">
      <table className="w-full">
        <thead className="bg-slate-50">{head}</thead>
        <tbody className="divide-y divide-slate-100">{children}</tbody>
      </table>
    </div>
  );
}

export default function AiBrainSetCards({ sector, grade, formats, rows, value, onChange }: Props) {
  const toggle = (key: CardKey, code: string, on: boolean) =>
    onChange({ ...value, off: { ...value.off, [key]: on ? value.off[key].filter((c) => c !== code) : [...value.off[key], code] } });
  const allOn = (key: CardKey) => rows.every((r) => !value.off[key].includes(r.code));
  const toggleAll = (key: CardKey) => onChange({ ...value, off: { ...value.off, [key]: allOn(key) ? rows.map((r) => r.code) : [] } });
  const isOn = (key: CardKey, code: string) => !value.off[key].includes(code);
  const headCheck = (key: CardKey) => (
    <th className="w-8 px-2 py-2">
      <input type="checkbox" checked={allOn(key)} onChange={() => toggleAll(key)} />
    </th>
  );
  const nameCell = (r: CardRow) => (
    <td className={td}>
      <span className="flex items-center gap-2">
        <SubjectIcon subject={r.subject} />
        {r.title}
      </span>
    </td>
  );

  const imgAvail = useQuery({
    queryKey: ["ai-brain-available", sector, "image", grade],
    queryFn: () => availableCounts({ sector, kind: "image", grade, source: "exam" }),
    enabled: pickedSources(value.images).includes("exam"),
  });
  const passAvail = useQuery({
    queryKey: ["ai-brain-available", sector, "passage", grade],
    queryFn: () => availableCounts({ sector, kind: "passage", grade, source: "exam" }),
    enabled: pickedSources(value.passages).includes("exam"),
  });
  const examHint = (counts: Record<string, number> | undefined, subject: string | null, unit: string) =>
    counts && subject ? <span className="ml-1 text-[11px] text-[#6e6e73]">(imtahanda {counts[subject] ?? 0} {unit})</span> : null;

  const bankCard = (key: "bank" | "variant", title: string, icon: string, tone: string, hint: string) => (
    <BankCardView
      key={key}
      cardKey={key}
      title={title}
      icon={icon}
      tone={tone}
      hint={hint}
      sector={sector}
      grade={grade}
      formats={formats}
      rows={rows}
      card={value[key]}
      other={value[key === "bank" ? "variant" : "bank"].counts}
      isOn={(c) => isOn(key, c)}
      headCheck={headCheck(key)}
      nameCell={nameCell}
      onToggle={(c, on) => toggle(key, c, on)}
      onCard={(card) => onChange({ ...value, [key]: card })}
    />
  );

  return (
    <div className="grid gap-3 xl:grid-cols-2">
      {bankCard("bank", "Bankdan hazır suallar", "bank", "bg-blue-50/60 text-[#1d4ed8]", "Sual olduğu kimi götürülür")}
      {bankCard("variant", "Köhnə sualların variantı", "variant", "bg-amber-50/60 text-amber-600", "AI sualın rəqəmlərini, adlarını dəyişib yeni variant yazır")}

      <Card title="Şəkilli və sxemli suallar" icon="image" tone="bg-violet-50/60 text-violet-600">
        <SourceChecks
          value={pickedSources(value.images)}
          onChange={(sources) => onChange({ ...value, images: { ...value.images, source: sourceField(sources), sources } })}
        />
        <Table
          head={
            <tr>
              {headCheck("images")}
              <th className={th}>Fənn</th>
              <th className={`${th} text-center`}>Şəkilli sual sayı</th>
              <th className={`${th} text-center`}>Sxemli sual sayı</th>
            </tr>
          }
        >
          {rows.map((r) => (
            <tr key={r.code}>
              <td className="px-2">
                <input type="checkbox" checked={isOn("images", r.code)} onChange={(e) => toggle("images", r.code, e.target.checked)} />
              </td>
              <td className={td}>
                <span className="flex items-center gap-2">
                  <SubjectIcon subject={r.subject} />
                  {r.title}
                  {pickedSources(value.images).includes("exam") ? examHint(imgAvail.data, r.subject, "şəkil") : null}
                </span>
              </td>
              <td className={`${td} text-center`}>
                <Stepper
                  value={value.images.counts[r.code] ?? 0}
                  max={Math.max(0, r.size - (value.images.schemes?.[r.code] ?? 0))}
                  disabled={!isOn("images", r.code)}
                  onChange={(n) => onChange({ ...value, images: { ...value.images, counts: { ...value.images.counts, [r.code]: n } } })}
                />
              </td>
              <td className={`${td} text-center`}>
                <Stepper
                  value={value.images.schemes?.[r.code] ?? 0}
                  max={Math.max(0, r.size - (value.images.counts[r.code] ?? 0))}
                  disabled={!isOn("images", r.code)}
                  onChange={(n) => onChange({ ...value, images: { ...value.images, schemes: { ...(value.images.schemes ?? {}), [r.code]: n } } })}
                />
              </td>
            </tr>
          ))}
        </Table>
      </Card>

      <Card title="Oxu mətninə aid suallar" icon="passage" tone="bg-emerald-50/60 text-emerald-600">
        <SourceChecks
          value={pickedSources(value.passages)}
          onChange={(sources) => onChange({ ...value, passages: { ...value.passages, source: sourceField(sources), sources } })}
        />
        <Table
          head={
            <tr>
              {headCheck("passages")}
              <th className={th}>Fənn</th>
              <th className={th}>Mətnin həcmi (cümlə sayı)</th>
              <th className={th}>Sual / mətn</th>
              <th className={`${th} text-center`}>Mətn sayı</th>
            </tr>
          }
        >
          {rows.map((r) => {
            const p: PassagePer = value.passages.per[r.code] ?? { texts: 0, sentences: 8, questions: 4, items: [] };
            const items = p.items?.length ? p.items : p.texts ? Array.from({ length: p.texts }, () => ({ sentences: p.sentences, questions: p.questions })) : [];
            const on = isOn("passages", r.code);
            const write = (next: PassagePer) =>
              onChange({ ...value, passages: { ...value.passages, per: { ...value.passages.per, [r.code]: next } } });
            const setItem = (i: number, q: { sentences?: number; questions?: number }) => {
              const next = items.map((item, j) => (j === i ? { ...item, ...q } : item));
              write({ texts: next.length, sentences: next[0]?.sentences ?? p.sentences, questions: next[0]?.questions ?? p.questions, items: next });
            };
            const setTexts = (texts: number) => {
              const next = items.slice(0, texts);
              while (next.length < texts) next.push({ sentences: next[next.length - 1]?.sentences ?? 8, questions: next[next.length - 1]?.questions ?? 4 });
              write({ texts, sentences: next[0]?.sentences ?? 8, questions: next[0]?.questions ?? 4, items: next });
            };
            const used = items.reduce((n, item) => n + item.questions, 0);
            return (
              <tr key={r.code}>
                <td className="px-2">
                  <input type="checkbox" checked={on} onChange={(e) => toggle("passages", r.code, e.target.checked)} />
                </td>
                <td className={td}>
                  <span className="flex items-center gap-2">
                    <SubjectIcon subject={r.subject} />
                    {r.title}
                    {pickedSources(value.passages).includes("exam") ? examHint(passAvail.data, r.subject, "mətn") : null}
                  </span>
                </td>
                <td className={td}>
                  <div className="space-y-1">
                    {(items.length ? items : [{ sentences: p.sentences, questions: p.questions }]).map((item, i) => (
                      <label key={i} className="flex items-center gap-1">
                        {items.length > 1 ? <span className="w-12 shrink-0 text-[11px] text-[#6e6e73]">{i + 1}-ci</span> : null}
                        <select className={sel} disabled={!on || !items.length} value={item.sentences} onChange={(e) => setItem(i, { sentences: Number(e.target.value) })}>
                          {SENTENCES.map((n) => (
                            <option key={n} value={n}>
                              {n} cümlə
                            </option>
                          ))}
                        </select>
                      </label>
                    ))}
                  </div>
                </td>
                <td className={td}>
                  <div className="space-y-1">
                    {(items.length ? items : [{ sentences: p.sentences, questions: p.questions }]).map((item, i) => (
                      <select key={i} className={sel} disabled={!on || !items.length} value={item.questions} onChange={(e) => setItem(i, { questions: Number(e.target.value) })}>
                        {PER_TEXT.map((n) => (
                          <option key={n} value={n}>
                            {n} sual
                          </option>
                        ))}
                      </select>
                    ))}
                  </div>
                </td>
                <td className={`${td} text-center`}>
                  <Stepper value={p.texts} max={Math.max(p.texts, p.texts + Math.floor(Math.max(0, r.size - used) / 2))} disabled={!on} onChange={setTexts} />
                </td>
              </tr>
            );
          })}
        </Table>
      </Card>

      <Summary sector={sector} grade={grade} rows={rows} value={value} />
    </div>
  );
}

function useAvail(sector: BookSector, grade: number, card: BankCard) {
  const g = card.grade ?? grade;
  const sources = pickedBankSources(card);
  return useQuery({
    queryKey: ["ai-brain-available", sector, "questions", card.format, g, sources.join(",")],
    queryFn: () => availableCounts({ sector, format: card.format, grade: g, source: sourceField(sources), sources: sources.join(",") }),
  });
}

function Summary({ sector, grade, rows, value }: { sector: BookSector; grade: number; rows: CardRow[]; value: CardsDraft }) {
  const bankQ = useAvail(sector, grade, value.bank);
  const varQ = useAvail(sector, grade, value.variant);
  const p = cardsPayload(value);
  const lines = rows.map((r) => {
    const per = p.passages.per[r.code];
    const passage = per?.items?.length
      ? Math.min(r.size, per.items.reduce((n, item) => n + item.questions, 0))
      : per
        ? Math.min(r.size - (r.size % per.questions), per.texts * per.questions)
        : 0;
    const rest = r.size - passage;
    const bank = Math.min(p.bank.counts[r.code] ?? 0, rest);
    const variant = Math.min(p.variant.counts[r.code] ?? 0, rest - bank);
    const bankHave = r.subject ? bankQ.data?.[r.subject] ?? 0 : 0;
    const varHave = r.subject ? varQ.data?.[r.subject] ?? 0 : 0;
    const bankMiss = bankQ.data ? Math.max(0, bank - bankHave) : 0;
    const varMiss = varQ.data ? Math.max(0, variant - varHave) : 0;
    const ai = rest - bank - variant;
    const wantImg = (p.images.counts[r.code] ?? 0) + (p.images.schemes?.[r.code] ?? 0);
    const img = Math.min(wantImg, ai + bankMiss + varMiss);
    return { r, passage, bank, variant, ai, bankMiss, varMiss, wantImg, img, aiTotal: ai + bankMiss + varMiss };
  });
  const cell = "px-2 py-1.5 text-center text-[13px]";
  return (
    <section className="rounded-[14px] bg-white ring-1 ring-slate-200 xl:col-span-2">
      <header className="border-b border-slate-200 px-4 py-2.5">
        <h4 className="text-[14px] font-bold text-[#1d1d1f]">Xülasə: sual hardan gələcək</h4>
      </header>
      <div className="space-y-2 p-4">
        <Table
          head={
            <tr>
              <th className={th}>Fənn</th>
              <th className={`${th} text-center`}>Cəmi</th>
              <th className={`${th} text-center`}>Bankdan</th>
              <th className={`${th} text-center`}>Variant</th>
              <th className={`${th} text-center`}>Oxu mətni</th>
              <th className={`${th} text-center`}>AI yeni yazacaq</th>
              <th className={`${th} text-center`}>Şəkilli / sxemli</th>
            </tr>
          }
        >
          {lines.map((l) => (
            <tr key={l.r.code}>
              <td className={td}>
                <span className="flex items-center gap-2">
                  <SubjectIcon subject={l.r.subject} />
                  {l.r.title}
                </span>
              </td>
              <td className={`${cell} font-semibold`}>{l.r.size}</td>
              <td className={cell}>{l.bank - l.bankMiss}</td>
              <td className={cell}>{l.variant - l.varMiss}</td>
              <td className={cell}>{l.passage}</td>
              <td className={`${cell} font-semibold text-[#2563eb]`}>{l.aiTotal}</td>
              <td className={`${cell} ${l.img < l.wantImg ? "text-amber-700" : ""}`}>
                {l.img}
                {l.img < l.wantImg ? ` / ${l.wantImg}` : ""}
              </td>
            </tr>
          ))}
        </Table>
        {lines.flatMap((l) => {
          const out: string[] = [];
          const name = l.r.title;
          if (l.bankMiss) out.push(`${name}: bankda ${l.bank - l.bankMiss} uyğun sual var, qalan ${l.bankMiss} sualı AI yazacaq.`);
          if (l.varMiss) out.push(`${name}: variant üçün ${l.variant - l.varMiss} köhnə sual var, qalan ${l.varMiss} sualı AI yazacaq.`);
          if (l.img < l.wantImg) out.push(`${name}: ${l.wantImg} şəkilli sual seçilib, amma AI-nin yazacağı ${l.aiTotal} sual var — şəkil yalnız AI suallarına qoyulur.`);
          return out.map((t) => (
            <p key={t} className="text-[12px] text-amber-700">
              ⚠ {t}
            </p>
          ));
        })}
        <p className="text-[11px] text-[#6e6e73]">AI sualının sayını artırmaq üçün bank və ya variant sayını azaldın.</p>
      </div>
    </section>
  );
}

function BankCardView(props: {
  cardKey: "bank" | "variant";
  title: string;
  icon: string;
  tone: string;
  hint: string;
  sector: BookSector;
  grade: number;
  formats: SetFormat[];
  rows: CardRow[];
  card: BankCard;
  other: Record<string, number>;
  isOn: (code: string) => boolean;
  headCheck: ReactNode;
  nameCell: (r: CardRow) => ReactNode;
  onToggle: (code: string, on: boolean) => void;
  onCard: (c: BankCard) => void;
}) {
  const { card, sector, grade, rows } = props;
  const g = card.grade ?? grade;
  const availQ = useAvail(sector, grade, card);
  const fixed = props.formats.filter((f) => f.available);
  return (
    <Card title={props.title} icon={props.icon} tone={props.tone}>
      <div className="grid gap-2 sm:grid-cols-2">
        <label className="space-y-1">
          <span className="text-[12px] font-semibold text-[#3a3a3c]">
            İmtahan növü <span className="text-rose-600">*</span>
          </span>
          <select className={sel} value={card.format ?? ""} onChange={(e) => props.onCard({ ...card, format: e.target.value || null })}>
            <option value="">Hamısı</option>
            {fixed.map((f) => (
              <option key={f.slug} value={f.slug}>
                {f.name}
              </option>
            ))}
          </select>
        </label>
        <label className="space-y-1">
          <span className="text-[12px] font-semibold text-[#3a3a3c]">
            Sinif <span className="text-rose-600">*</span>
          </span>
          <select className={sel} value={g} onChange={(e) => props.onCard({ ...card, grade: Number(e.target.value) })}>
            {Array.from({ length: 11 }, (_, i) => i + 1).map((n) => (
              <option key={n} value={n}>
                {gradeLabel(n)}
              </option>
            ))}
          </select>
        </label>
      </div>
      <SourceChecks
        book="Kitab"
        exam="İmtahan"
        value={pickedBankSources(card)}
        onChange={(sources) => props.onCard({ ...card, source: sourceField(sources), sources })}
      />
      <Table
        head={
          <tr>
            {props.headCheck}
            <th className={th}>Fənn</th>
            <th className={th}>Mövcud sual (PDF)</th>
            <th className={`${th} text-center`}>Götürüləcək sual sayı</th>
          </tr>
        }
      >
        {rows.map((r) => {
          const avail = r.subject ? availQ.data?.[r.subject] ?? 0 : 0;
          const on = props.isOn(r.code);
          const n = card.counts[r.code] ?? 0;
          return (
            <tr key={r.code}>
              <td className="px-2">
                <input type="checkbox" checked={on} onChange={(e) => props.onToggle(r.code, e.target.checked)} />
              </td>
              {props.nameCell(r)}
              <td className={`${td} ${avail < n && on ? "text-amber-700" : "text-[#3a3a3c]"}`}>
                {availQ.isLoading ? "…" : `${avail.toLocaleString("az")} sual`}
              </td>
              <td className={`${td} text-center`}>
                <Stepper
                  value={n}
                  max={Math.max(0, r.size - (props.other[r.code] ?? 0))}
                  disabled={!on}
                  onChange={(v) => props.onCard({ ...card, counts: { ...card.counts, [r.code]: v } })}
                />
              </td>
            </tr>
          );
        })}
      </Table>
      <p className="text-[11px] text-[#6e6e73]">{props.hint}. Mövcud sual azdırsa, çatmayanların yerinə AI yeni sual yazır.</p>
    </Card>
  );
}
