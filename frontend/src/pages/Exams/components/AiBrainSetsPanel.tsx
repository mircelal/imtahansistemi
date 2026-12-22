import { useEffect, useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { getApiErrorMessage } from "../../../api/answerSheets";
import {
  gradeLabel,
  listBooks,
  listBookTopics,
  SECTOR_LABELS,
  subjectLabel,
  type AiBrainBook,
  type BookSector,
  type BookSubject,
} from "../../../api/aiBrainBooks";
import {
  createSet,
  deleteSet,
  listSetFormats,
  listSets,
  type SetFormat,
  RUN_LABELS,
  type SetOrder,
  type SetRun,
  type SetRunKind,
  type SetShares,
  type SetSubjectInput,
} from "../../../api/aiBrainSets";
import AiBrainSetView from "./AiBrainSetView";
import { examInput, examLabel, examPrimaryBtn, examSecondaryBtn } from "./examUiTokens";

const SUBJECTS: BookSubject[] = ["ana_dili", "riyaziyyat", "ingilis", "tebiet"];
const smallBtn = `${examSecondaryBtn} !min-h-8 !px-3 !text-[13px]`;
const numCls = "min-h-8 w-16 rounded-[8px] bg-white px-2 text-[13px] ring-1 ring-slate-200";

type SubjectDraft = SetSubjectInput & { title: string; subject: BookSubject | null; topicsOpen?: boolean };

const SHARE_LABELS: Record<keyof SetShares, string> = {
  bank: "Bankdan hazır sual",
  variant: "Köhnə sualın variantı",
  image: "Şəkilli sual (riyaziyyat, təbiət)",
  passage: "Oxu mətninə aid (dil fənləri)",
};

function SubjectTopics({ draft, onChange }: { draft: SubjectDraft; onChange: (ids: number[]) => void }) {
  const [topics, setTopics] = useState<{ id: number; title: string; book: number }[] | null>(null);
  const books = draft.book_ids.join(",");
  useEffect(() => {
    let alive = true;
    Promise.all(draft.book_ids.map((id) => listBookTopics(id).then((ts) => ts.filter((t) => t.start_page).map((t) => ({ id: t.id, title: t.title, book: id })))))
      .then((all) => alive && setTopics(all.flat()))
      .catch(() => alive && setTopics([]));
    return () => {
      alive = false;
    };
  }, [books]);
  if (!topics) return <p className="text-[12px] text-[#6e6e73]">Mövzular yüklənir…</p>;
  if (!topics.length) return <p className="text-[12px] text-[#6e6e73]">Seçilən kitablarda mövzu yoxdur</p>;
  const picked = new Set(draft.topic_ids);
  return (
    <div className="max-h-56 space-y-0.5 overflow-auto rounded-[8px] bg-white p-2 ring-1 ring-slate-200">
      {topics.map((t) => (
        <label key={t.id} className="flex items-start gap-2 text-[12px]">
          <input
            type="checkbox"
            checked={picked.has(t.id)}
            onChange={(e) => onChange(e.target.checked ? [...draft.topic_ids, t.id] : draft.topic_ids.filter((x) => x !== t.id))}
          />
          {t.title}
        </label>
      ))}
    </div>
  );
}

function CreateForm({ onCreated }: { onCreated: (id: number) => void }) {
  const formatsQ = useQuery({ queryKey: ["ai-brain-set-formats"], queryFn: listSetFormats });
  const booksQ = useQuery({ queryKey: ["ai-brain-books"], queryFn: listBooks });
  const [slug, setSlug] = useState<string | null>(null);
  const [sector, setSector] = useState<BookSector>("az");
  const [grade, setGrade] = useState(4);
  const [title, setTitle] = useState("");
  const [subjects, setSubjects] = useState<SubjectDraft[]>([]);
  const [shares, setShares] = useState<SetShares>({ bank: 20, variant: 30, image: 15, passage: 40 });
  const [order, setOrder] = useState<SetOrder>("difficulty");
  const [err, setErr] = useState<string | null>(null);
  const fmt: SetFormat | undefined = formatsQ.data?.find((f) => f.slug === slug);

  const booksFor = (subject: BookSubject | null): AiBrainBook[] =>
    (booksQ.data ?? []).filter((b) => subject && b.subject === subject && b.sector === sector && b.grade_level === grade && b.topics_status === "ready");

  const freshSubject = (code: string, title: string, subject: BookSubject | null, runs?: SetRun[]): SubjectDraft => ({
    code,
    title,
    subject,
    runs,
    book_ids: booksFor(subject).map((b) => b.id),
    topic_ids: [],
    mix: [30, 50, 20],
  });
  const freeSubject = () => freshSubject(`f${Date.now()}`, subjectLabel("riyaziyyat", sector), "riyaziyyat", [{ qtype: "mcq", count: 20 }]);

  useEffect(() => {
    if (!fmt) return;
    if (!fmt.grades.includes(grade)) setGrade(fmt.grades[0]);
    setSubjects(fmt.free ? [freeSubject()] : fmt.subjects.map((s) => freshSubject(s.code, s.title, s.subject)));
  }, [fmt?.slug, sector, grade, booksQ.data]);

  const structure = useMemo(() => {
    if (!fmt) return [];
    if (!fmt.free) {
      const titleOf = (code: string) => fmt.subjects.find((x) => x.code === code)?.title ?? code;
      return fmt.sections.map((s) => ({ from: s.from_q, to: s.to_q, title: titleOf(s.code), kind: s.multi ? "multi" : s.qtype }));
    }
    const out: { from: number; to: number; title: string; kind: string }[] = [];
    let n = 1;
    for (const s of subjects) {
      for (const r of s.runs ?? []) {
        if (r.count <= 0) continue;
        out.push({ from: n, to: n + r.count - 1, title: s.title, kind: r.qtype });
        n += r.count;
      }
    }
    return out;
  }, [fmt, subjects]);
  const patchRun = (i: number, k: number, p: Partial<SetRun>) =>
    patch(i, { runs: (subjects[i].runs ?? []).map((r, j) => (j === k ? { ...r, ...p } : r)) });

  const patch = (i: number, p: Partial<SubjectDraft>) => setSubjects((ss) => ss.map((s, j) => (j === i ? { ...s, ...p } : s)));
  const move = (i: number, d: -1 | 1) =>
    setSubjects((ss) => {
      const out = [...ss];
      [out[i], out[i + d]] = [out[i + d], out[i]];
      return out;
    });
  const total = fmt?.free ? structure.reduce((n, r) => n + r.to - r.from + 1, 0) : fmt?.question_count ?? 0;

  const createMut = useMutation({
    mutationFn: () =>
      createSet({
        title: title.trim() || `${fmt?.name ?? slug} · ${gradeLabel(grade)}`,
        format: slug ?? "",
        sector,
        grade_level: grade,
        subjects: subjects.map(({ topicsOpen: _t, ...s }) => s),
        shares,
        order,
      }),
    onSuccess: (s) => {
      setErr(null);
      onCreated(s.id);
    },
    onError: (e: unknown) => setErr(getApiErrorMessage(e) || "Yaradılmadı"),
  });

  if (!fmt) {
    return (
      <div className="space-y-2 rounded-[12px] bg-[#f5f5f7] p-3">
        <p className="text-[13px] font-semibold text-[#1d1d1f]">1. İmtahan formatını seçin</p>
        {formatsQ.isLoading ? <p className="text-[12px] text-[#6e6e73]">Yüklənir…</p> : null}
        <div className="grid gap-2 sm:grid-cols-2">
          {(formatsQ.data ?? []).map((f) => (
            <button
              key={f.slug}
              type="button"
              disabled={!f.available}
              onClick={() => setSlug(f.slug)}
              className="rounded-[12px] bg-white px-3 py-2.5 text-left ring-1 ring-slate-200 hover:ring-[#007aff]/40 disabled:cursor-not-allowed disabled:opacity-50"
            >
              <span className="flex items-center gap-2 text-[15px] font-medium text-[#1d1d1f]">
                {f.name}
                {!f.available ? <span className="rounded bg-[#e8e8ed] px-1.5 text-[11px] font-normal text-[#6e6e73]">sonra</span> : null}
              </span>
              <span className="text-[11px] text-[#6e6e73]">{f.summary}</span>
            </button>
          ))}
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-3 rounded-[12px] bg-[#f5f5f7] p-3">
      <div className="flex items-center gap-2">
        <p className="text-[13px] font-semibold text-[#1d1d1f]">2. {fmt.name} — struktur və mənbələr</p>
        <button type="button" className="text-[12px] text-[#007aff]" onClick={() => setSlug(null)}>Formatı dəyiş</button>
      </div>
      <div className="grid gap-2 sm:grid-cols-3">
        <label className="space-y-1">
          <span className={examLabel}>Bölmə</span>
          <select className={examInput} value={sector} onChange={(e) => setSector(e.target.value as BookSector)}>
            {(["az", "ru"] as const).map((s) => (
              <option key={s} value={s}>{SECTOR_LABELS[s]}</option>
            ))}
          </select>
        </label>
        <label className="space-y-1">
          <span className={examLabel}>Sinif</span>
          <select className={examInput} value={grade} onChange={(e) => setGrade(Number(e.target.value))}>
            {(fmt?.grades ?? []).map((g) => (
              <option key={g} value={g}>{gradeLabel(g)}</option>
            ))}
          </select>
        </label>
        <label className="space-y-1">
          <span className={examLabel}>Ad</span>
          <input className={examInput} value={title} placeholder={`${fmt?.name ?? ""} · ${gradeLabel(grade)}`} onChange={(e) => setTitle(e.target.value)} />
        </label>
      </div>

      <div className="rounded-[10px] bg-white p-2 ring-1 ring-slate-200">
        <p className="px-1 pb-1 text-[11px] font-semibold uppercase tracking-wide text-[#6e6e73]">
          Struktur · {total} sual{fmt.free ? " · fənləri və tipləri aşağıda qurun" : " · rəsmi formata görə"}
        </p>
        {structure.length ? (
          <ul className="divide-y divide-slate-100">
            {structure.map((r) => (
              <li key={`${r.from}-${r.kind}`} className="flex items-center gap-3 px-1 py-1 text-[13px]">
                <span className="w-16 font-mono text-[12px] text-[#3a3a3c]">{r.from === r.to ? r.from : `${r.from}–${r.to}`}</span>
                <span className="w-40 truncate text-[#1d1d1f]">{r.title}</span>
                <span className="text-[#6e6e73]">{RUN_LABELS[r.kind as SetRunKind] ?? r.kind}</span>
              </li>
            ))}
          </ul>
        ) : (
          <p className="px-1 text-[12px] text-[#6e6e73]">Hələ sual yoxdur</p>
        )}
      </div>

      <div className="space-y-2">
        {subjects.map((s, i) => {
          const books = booksFor(s.subject);
          const range = fmt?.subjects.find((x) => x.code === s.code);
          return (
            <div key={s.code} className="space-y-2 rounded-[10px] bg-white p-3 ring-1 ring-slate-200">
              <div className="flex flex-wrap items-center gap-2">
                {fmt.free ? (
                  <>
                    <select
                      className="min-h-8 rounded-[8px] bg-[#e8e8ed] px-2 text-[13px]"
                      value={s.subject ?? ""}
                      onChange={(e) => {
                        const subject = (e.target.value || null) as BookSubject | null;
                        patch(i, { subject, title: subject ? subjectLabel(subject, sector) : "Ümumi", book_ids: booksFor(subject).map((b) => b.id), topic_ids: [] });
                      }}
                    >
                      {SUBJECTS.map((x) => (
                        <option key={x} value={x}>{subjectLabel(x, sector)}</option>
                      ))}
                      <option value="">Kitabsız (ümumi)</option>
                    </select>
                    <span className="text-[12px] text-[#6e6e73]">{(s.runs ?? []).reduce((n, r) => n + r.count, 0)} sual</span>
                    <span className="ml-auto flex items-center gap-2">
                      <button type="button" className="text-[13px] text-[#007aff] disabled:opacity-30" disabled={i === 0} onClick={() => move(i, -1)} aria-label="Yuxarı">↑</button>
                      <button type="button" className="text-[13px] text-[#007aff] disabled:opacity-30" disabled={i === subjects.length - 1} onClick={() => move(i, 1)} aria-label="Aşağı">↓</button>
                      <button type="button" className="text-[12px] text-rose-600" onClick={() => setSubjects((ss) => ss.filter((_, j) => j !== i))}>Sil</button>
                    </span>
                  </>
                ) : (
                  <p className="text-[14px] font-semibold text-[#1d1d1f]">
                    {s.title}
                    {range ? <span className="ml-2 text-[12px] font-normal text-[#6e6e73]">№ {range.from_q}–{range.to_q}</span> : null}
                  </p>
                )}
                <span className="flex items-center gap-1 text-[12px] text-[#6e6e73]">
                  Asan/orta/çətin %
                  {s.mix.map((v, k) => (
                    <input
                      key={k}
                      type="number"
                      min={0}
                      max={100}
                      className={numCls}
                      value={v}
                      onChange={(e) => {
                        const mix = [...s.mix] as [number, number, number];
                        mix[k] = Math.max(0, Number(e.target.value));
                        patch(i, { mix });
                      }}
                    />
                  ))}
                </span>
              </div>
              {fmt.free ? (
                <div className="space-y-1">
                  {(s.runs ?? []).map((r, k) => (
                    <div key={k} className="flex items-center gap-2">
                      <select
                        className="min-h-8 rounded-[8px] bg-[#f2f2f7] px-2 text-[13px]"
                        value={r.qtype}
                        onChange={(e) => patchRun(i, k, { qtype: e.target.value as SetRunKind })}
                      >
                        {(Object.keys(RUN_LABELS) as SetRunKind[]).map((q) => (
                          <option key={q} value={q}>{RUN_LABELS[q]}</option>
                        ))}
                      </select>
                      <input type="number" min={1} max={100} className={numCls} value={r.count} onChange={(e) => patchRun(i, k, { count: Math.max(0, Number(e.target.value)) })} />
                      <span className="text-[12px] text-[#6e6e73]">sual</span>
                      <button
                        type="button"
                        className="text-[12px] text-rose-600 disabled:opacity-30"
                        disabled={(s.runs ?? []).length < 2}
                        onClick={() => patch(i, { runs: (s.runs ?? []).filter((_, j) => j !== k) })}
                      >
                        Sil
                      </button>
                    </div>
                  ))}
                  <button type="button" className="text-[12px] text-[#007aff]" onClick={() => patch(i, { runs: [...(s.runs ?? []), { qtype: "essay", count: 1 }] })}>
                    + Tip aralığı
                  </button>
                </div>
              ) : null}
              {s.subject ? (
                books.length ? (
                  <div className="space-y-1">
                    <div className="flex flex-wrap gap-x-3 gap-y-1">
                      {books.map((b) => (
                        <label key={b.id} className="flex items-center gap-1.5 text-[12px]">
                          <input
                            type="checkbox"
                            checked={s.book_ids.includes(b.id)}
                            onChange={(e) =>
                              patch(i, { book_ids: e.target.checked ? [...s.book_ids, b.id] : s.book_ids.filter((x) => x !== b.id), topic_ids: [] })
                            }
                          />
                          {b.title}
                        </label>
                      ))}
                    </div>
                    <button type="button" className="text-[12px] text-[#007aff]" onClick={() => patch(i, { topicsOpen: !s.topicsOpen })}>
                      {s.topic_ids.length ? `${s.topic_ids.length} mövzu seçilib` : "Bütün mövzular"} · {s.topicsOpen ? "bağla" : "mövzu seç"}
                    </button>
                    {s.topicsOpen && s.book_ids.length ? <SubjectTopics draft={s} onChange={(ids) => patch(i, { topic_ids: ids })} /> : null}
                  </div>
                ) : (
                  <p className="text-[12px] text-amber-700">Bu fənn və sinif üçün mövzuları hazır kitab yoxdur — AI ümumi sinif proqramı ilə yazacaq.</p>
                )
              ) : null}
            </div>
          );
        })}
        {fmt.free ? (
          <button type="button" className={smallBtn} onClick={() => setSubjects((ss) => [...ss, freeSubject()])}>
            + Fənn əlavə et
          </button>
        ) : null}
      </div>

      <div className="flex flex-wrap gap-x-4 gap-y-2">
        {(Object.keys(SHARE_LABELS) as (keyof SetShares)[]).map((k) => (
          <label key={k} className="flex items-center gap-1.5 text-[12px] text-[#3a3a3c]">
            {SHARE_LABELS[k]}
            <input type="number" min={0} max={100} className={numCls} value={shares[k]} onChange={(e) => setShares({ ...shares, [k]: Math.max(0, Number(e.target.value)) })} />%
          </label>
        ))}
        <label className="flex items-center gap-1.5 text-[12px] text-[#3a3a3c]">
          Fənn daxilində sıra
          <select className="min-h-8 rounded-[8px] bg-white px-2 text-[12px] ring-1 ring-slate-200" value={order} onChange={(e) => setOrder(e.target.value as SetOrder)}>
            <option value="difficulty">Asandan çətinə</option>
            <option value="topic">Mövzuya görə</option>
            <option value="mixed">Qarışıq</option>
          </select>
        </label>
      </div>
      {fmt.free && subjects.length > 1 ? (
        <p className="text-[12px] text-[#6e6e73]">Fənlər kitabçada bu ardıcıllıqla gəlir, yerini ↑ ↓ ilə dəyişin.</p>
      ) : null}
      <p className="text-[12px] text-[#6e6e73]">
        Qalan suallar AI tərəfindən yeni yazılır. Bankda və köhnə testlərdə uyğun sual tapılmasa, yerinə yeni sual yazılır. Təxmini xərc: {total} sual × ~2 sent ≈ ${(total * 0.02).toFixed(2)}.
      </p>
      {err ? <p className="text-[12px] text-rose-600">{err}</p> : null}
      <button type="button" className={examPrimaryBtn} disabled={!subjects.length || !total || createMut.isPending} onClick={() => createMut.mutate()}>
        {createMut.isPending ? "Yaradılır…" : `${total} sual yarat`}
      </button>
    </div>
  );
}

export default function AiBrainSetsPanel() {
  const qc = useQueryClient();
  const [creating, setCreating] = useState(false);
  const [openId, setOpenId] = useState<number | null>(null);
  const setsQ = useQuery({
    queryKey: ["ai-brain-sets"],
    queryFn: listSets,
    refetchInterval: (q) => ((q.state.data ?? []).some((s) => s.status === "queued" || s.status === "processing") ? 4000 : false),
  });
  const delMut = useMutation({
    mutationFn: deleteSet,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["ai-brain-sets"] }),
  });
  const open = useMemo(() => (setsQ.data ?? []).find((s) => s.id === openId) ?? null, [setsQ.data, openId]);

  if (open) return <AiBrainSetView set={open} onBack={() => setOpenId(null)} />;

  return (
    <div className="space-y-3">
      <div className="flex justify-end">
        <button type="button" className={creating ? smallBtn : examPrimaryBtn} onClick={() => setCreating(!creating)}>
          {creating ? "Bağla" : "Yeni sual dəsti"}
        </button>
      </div>
      {creating ? (
        <CreateForm
          onCreated={(id) => {
            setCreating(false);
            setOpenId(id);
            void qc.invalidateQueries({ queryKey: ["ai-brain-sets"] });
          }}
        />
      ) : null}
      {setsQ.data && !setsQ.data.length && !creating ? <p className="text-[13px] text-[#6e6e73]">Hələ sual dəsti yoxdur.</p> : null}
      <ul className="space-y-2">
        {(setsQ.data ?? []).map((s) => {
          const pct = s.n_items ? Math.round((100 * s.n_done) / s.n_items) : 0;
          return (
            <li key={s.id} className="rounded-[12px] bg-white p-3 ring-1 ring-slate-200">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <button type="button" className="text-left" onClick={() => setOpenId(s.id)}>
                  <p className="text-[14px] font-semibold text-[#1d1d1f]">{s.title}</p>
                  <p className="text-[12px] text-[#6e6e73]">
                    {SECTOR_LABELS[s.sector]} · {gradeLabel(s.grade_level)} · {s.status_message} · ${s.cost_usd.toFixed(2)}
                  </p>
                </button>
                <div className="flex gap-2">
                  <button type="button" className={smallBtn} onClick={() => setOpenId(s.id)}>Aç</button>
                  <button
                    type="button"
                    className="min-h-8 rounded-[10px] px-3 text-[13px] text-rose-600 hover:bg-rose-50"
                    onClick={() => window.confirm(`«${s.title}» silinsin?`) && delMut.mutate(s.id)}
                  >
                    Sil
                  </button>
                </div>
              </div>
              {s.status === "processing" || s.status === "queued" ? (
                <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-[#e8e8ed]">
                  <div className="h-full bg-[#007aff] transition-all" style={{ width: `${pct}%` }} />
                </div>
              ) : null}
            </li>
          );
        })}
      </ul>
    </div>
  );
}
