import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { gradeLabel, type BookSector } from "../../../api/aiBrainBooks";
import { listSetFormats, subjectName } from "../../../api/aiBrainSets";
import { listTestSources, type AiBrainTestSource } from "../../../api/aiBrainTests";
import { examPrimaryBtn, examSecondaryBtn } from "./examUiTokens";

export type SourcePick = Record<string, number[]>;
type PickerPath = { format?: string; grade?: number; subject?: string };

const OTHER = "__other";
const rowCls = "flex w-full items-center justify-between gap-3 rounded-[10px] bg-[#f5f5f7] px-3 py-2.5 text-left hover:bg-[#e8e8ed] disabled:cursor-not-allowed disabled:opacity-50";

export function sourceSummary(value: SourcePick, sector: BookSector): string {
  const parts = Object.entries(value)
    .filter(([, ids]) => ids.length)
    .map(([s, ids]) => `${subjectName(s, sector)}: ${ids.length} PDF`);
  return parts.length ? parts.join(" · ") : "Avtomatik (uyğun sinif və fənn üzrə)";
}

export default function AiBrainSourcePicker({
  sector,
  format,
  grade,
  subjects,
  value,
  onChange,
  onClose,
}: {
  sector: BookSector;
  format: string;
  grade: number;
  subjects: string[];
  value: SourcePick;
  onChange: (v: SourcePick) => void;
  onClose: () => void;
}) {
  const sourcesQ = useQuery({ queryKey: ["ai-brain-test-sources", sector], queryFn: () => listTestSources(sector) });
  const formatsQ = useQuery({ queryKey: ["ai-brain-set-formats"], queryFn: listSetFormats });
  const tests = sourcesQ.data ?? [];
  const fmtKey = (t: AiBrainTestSource) => t.format ?? OTHER;

  const [path, setPath] = useState<PickerPath | null>(null);
  const start = useMemo((): PickerPath => {
    if (!tests.some((t) => t.format === format)) return {};
    return tests.some((t) => t.format === format && t.grade_level === grade) ? { format, grade } : { format };
  }, [tests, format, grade]);
  const cur = path ?? start;

  const formatName = (k: string) => (k === OTHER ? "Digər" : formatsQ.data?.find((f) => f.slug === k)?.name ?? k);
  const inFormat = tests.filter((t) => cur.format && fmtKey(t) === cur.format);
  const inGrade = inFormat.filter((t) => t.grade_level === cur.grade);
  const total = (list: AiBrainTestSource[], s?: string) =>
    list.reduce((n, t) => n + (s ? t.counts[s] ?? 0 : Object.values(t.counts).reduce((a, b) => a + b, 0)), 0);

  const groups = <K,>(list: AiBrainTestSource[], key: (t: AiBrainTestSource) => K[]) => {
    const m = new Map<K, AiBrainTestSource[]>();
    for (const t of list) for (const k of key(t)) m.set(k, [...(m.get(k) ?? []), t]);
    return [...m.entries()];
  };

  const picked = new Set(cur.subject ? value[cur.subject] ?? [] : []);
  const toggle = (id: number) => {
    if (!cur.subject) return;
    const ids = picked.has(id) ? [...picked].filter((x) => x !== id) : [...picked, id];
    onChange({ ...value, [cur.subject]: ids });
  };

  const crumbs: { label: string; go: () => void }[] = [{ label: "İmtahan növü", go: () => setPath({}) }];
  if (cur.format) crumbs.push({ label: formatName(cur.format), go: () => setPath({ format: cur.format }) });
  if (cur.grade != null) crumbs.push({ label: gradeLabel(cur.grade), go: () => setPath({ format: cur.format, grade: cur.grade }) });
  if (cur.subject) crumbs.push({ label: subjectName(cur.subject, sector), go: () => {} });

  let body;
  if (!cur.format) {
    const byFormat = new Map(groups(tests, (t) => [fmtKey(t)]));
    const keys = [...(formatsQ.data ?? []).filter((f) => !f.free && f.available).map((f) => f.slug), OTHER];
    for (const k of byFormat.keys()) if (!keys.includes(k)) keys.splice(keys.length - 1, 0, k);
    body = keys.map((k) => {
      const list = byFormat.get(k) ?? [];
      return (
        <button key={k} type="button" disabled={!list.length} className={rowCls} onClick={() => setPath({ format: k })}>
          <span className="text-[15px] font-medium text-[#1d1d1f]">{formatName(k)}</span>
          <span className="text-[12px] text-[#6e6e73]">{list.length ? `${list.length} test · ${total(list)} sual` : "test yoxdur"}</span>
        </button>
      );
    });
  } else if (cur.grade == null) {
    body = groups(inFormat, (t) => [t.grade_level ?? 0])
      .sort((a, b) => a[0] - b[0])
      .map(([g, list]) => (
        <button key={g} type="button" className={rowCls} onClick={() => setPath({ format: cur.format, grade: g })}>
          <span className="text-[15px] font-medium text-[#1d1d1f]">{g ? gradeLabel(g) : "Sinifsiz"}</span>
          <span className="text-[12px] text-[#6e6e73]">{list.length} test · {total(list)} sual</span>
        </button>
      ));
  } else if (!cur.subject) {
    body = groups(inGrade, (t) => t.subjects).map(([s, list]) => {
      const inSet = subjects.includes(s);
      const n = (value[s] ?? []).length;
      return (
        <button key={s} type="button" disabled={!inSet} className={rowCls} onClick={() => setPath({ ...cur, subject: s })}>
          <span className="text-[15px] font-medium text-[#1d1d1f]">
            {subjectName(s, sector)}
            {n ? <span className="ml-2 rounded-full bg-[#007aff] px-2 py-0.5 text-[11px] font-semibold text-white">{n} seçilib</span> : null}
          </span>
          <span className="text-[12px] text-[#6e6e73]">{inSet ? `${list.length} test · ${total(list, s)} sual` : "dəstdə bu fənn yoxdur"}</span>
        </button>
      );
    });
  } else {
    const list = inGrade.filter((t) => t.subjects.includes(cur.subject!));
    const single = list.filter((t) => t.subjects.length === 1);
    const multi = list.filter((t) => t.subjects.length > 1);
    const row = (t: AiBrainTestSource) => (
      <label key={t.id} className={`${rowCls} cursor-pointer`}>
        <span className="flex min-w-0 items-center gap-2">
          <input type="checkbox" className="h-4 w-4 shrink-0" checked={picked.has(t.id)} onChange={() => toggle(t.id)} />
          <span className="min-w-0">
            <span className="block truncate text-[14px] font-medium text-[#1d1d1f]">{t.title}</span>
            {t.subjects.length > 1 ? (
              <span className="block text-[11px] text-[#6e6e73]">{t.subjects.map((s) => subjectName(s, sector)).join(", ")}</span>
            ) : null}
          </span>
        </span>
        <span className="shrink-0 text-[12px] text-[#6e6e73]">{t.counts[cur.subject!] ?? 0} sual</span>
      </label>
    );
    body = (
      <>
        {single.length ? <p className="pt-1 text-[12px] font-semibold text-[#6e6e73]">Yalnız {subjectName(cur.subject, sector)}</p> : null}
        {single.map(row)}
        {multi.length ? <p className="pt-2 text-[12px] font-semibold text-[#6e6e73]">Tərkibində {subjectName(cur.subject, sector)} olan</p> : null}
        {multi.map(row)}
      </>
    );
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/30 p-4" onClick={onClose}>
      <div className="flex max-h-[85vh] w-full max-w-xl flex-col gap-3 rounded-[16px] bg-white p-4 shadow-xl" onClick={(e) => e.stopPropagation()}>
        <div>
          <p className="text-[15px] font-semibold text-[#1d1d1f]">Bankdan hazır sual — mənbə</p>
          <p className="text-[12px] text-[#6e6e73]">
            Seçilən PDF-lərin «Hazır» və bankdakı sualları həm «bankdan», həm də «variant» payı üçün götürülür. Seçilməyən fənn avtomatik qalır.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-1 text-[13px]">
          {crumbs.map((c, i) => (
            <span key={i} className="flex items-center gap-1">
              {i ? <span className="text-[#c7c7cc]">›</span> : null}
              <button type="button" className={i === crumbs.length - 1 ? "font-semibold text-[#1d1d1f]" : "text-[#007aff]"} onClick={c.go}>
                {c.label}
              </button>
            </span>
          ))}
        </div>
        <div className="min-h-[160px] space-y-1.5 overflow-y-auto">
          {sourcesQ.isLoading ? <div className="h-16 animate-pulse rounded-xl bg-[#f2f2f7]" /> : null}
          {!sourcesQ.isLoading && !cur.format ? (
            <p className="text-[12px] text-[#6e6e73]">
              Testin imtahan növünü və sinfini «Köhnə testlər» siyahısında «Növ və sinif» düyməsi ilə dəyişmək olar.
            </p>
          ) : null}
          {body}
        </div>
        <p className="text-[12px] text-[#3a3a3c]">{sourceSummary(value, sector)}</p>
        <div className="flex justify-end gap-2">
          <button type="button" className={examSecondaryBtn} onClick={() => onChange({})}>
            Təmizlə
          </button>
          <button type="button" className={examPrimaryBtn} onClick={onClose}>
            Hazır
          </button>
        </div>
      </div>
    </div>
  );
}
