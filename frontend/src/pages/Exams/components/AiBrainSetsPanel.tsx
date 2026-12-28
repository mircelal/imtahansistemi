import { useEffect, useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useSearchParams } from "react-router-dom";
import { getApiErrorMessage } from "../../../api/answerSheets";
import {
  BOOK_SUBJECTS,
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
  BLOK_DEFAULTS,
  EXTRA_SUBJECTS,
  createSet,
  deleteSet,
  subjectName,
  listSetFormats,
  listSets,
  type SetFormat,
  type SetOrder,
  type SetSubjectInput,
} from "../../../api/aiBrainSets";
import { getSampleCards, listSampleQuestions, listSamples } from "../../../api/aiBrainSamples";
import { kindRunCoverageError, type KindRun } from "../kindRuns";
import AiBrainSetCards, { applySampleCards, cardsPayload, defaultCards, type CardRow, type CardsDraft } from "./AiBrainSetCards";
import AiBrainSetView from "./AiBrainSetView";
import QuestionKindList from "./QuestionKindList";
import { examInput, examLabel, examPrimaryBtn, examSecondaryBtn } from "./examUiTokens";

const smallBtn = `${examSecondaryBtn} !min-h-8 !px-3 !text-[13px]`;
const numCls = "min-h-8 w-16 rounded-[8px] bg-white px-2 text-[13px] ring-1 ring-slate-200";

type SubjectDraft = SetSubjectInput & { title: string; subject: string | null; topicsOpen?: boolean };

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
  const [picked, setPicked] = useState<string | null>(null);
  const [slug, setSlug] = useState<string | null>(null);
  const [runs, setRuns] = useState<KindRun[]>([]);
  const [sector, setSector] = useState<BookSector>("az");
  const [grade, setGrade] = useState(4);
  const [title, setTitle] = useState("");
  const [subjects, setSubjects] = useState<SubjectDraft[]>([]);
  const [cards, setCards] = useState<CardsDraft | null>(null);
  const [order, setOrder] = useState<SetOrder>("difficulty");
  const [err, setErr] = useState<string | null>(null);
  const fmt: SetFormat | undefined = formatsQ.data?.find((f) => f.slug === slug);

  const nameOf = (subject: string | null) =>
    !subject ? "Ümumi" : (BOOK_SUBJECTS as string[]).includes(subject) ? subjectLabel(subject as BookSubject, sector) : EXTRA_SUBJECTS[subject] ?? subject;
  const booksFor = (subject: string | null): AiBrainBook[] =>
    (booksQ.data ?? []).filter((b) => subject && b.subject === subject && b.sector === sector && b.grade_level === grade && b.topics_status === "ready");

  const freshSubject = (code: string, title: string, subject: string | null, count?: number): SubjectDraft => ({
    code,
    title,
    subject,
    count,
    book_ids: booksFor(subject).map((b) => b.id),
    topic_ids: [],
    mix: [30, 50, 20],
  });
  const freeSubject = () => freshSubject(`f${Date.now()}`, subjectLabel("riyaziyyat", sector), "riyaziyyat", 20);

  useEffect(() => {
    if (!fmt) return;
    if (!fmt.grades.includes(grade)) setGrade(fmt.grades[0]);
    setSubjects(
      fmt.free
        ? [freeSubject()]
        : fmt.subjects.map((s, k) => {
            const subject = fmt.pick_subjects ? BLOK_DEFAULTS[k] ?? null : s.subject;
            return { ...freshSubject(s.code, fmt.pick_subjects ? nameOf(subject) : s.title, subject, s.to_q - s.from_q + 1), from_q: s.from_q, to_q: s.to_q };
          }),
    );
  }, [fmt?.slug, sector, grade, booksQ.data]);

  const ranges = useMemo(() => {
    let n = 1;
    return subjects.map((s) => {
      const from = s.from_q ?? n;
      const to = s.to_q ?? from + (s.count ?? 0) - 1;
      n = Math.max(n, to + 1);
      return { from, to };
    });
  }, [subjects]);
  const cardRows: CardRow[] = subjects.map((s) => {
    const fs = fmt?.subjects.find((x) => x.code === s.code);
    return { code: s.code, title: s.title, subject: s.subject, size: s.count ?? (fs ? fs.to_q - fs.from_q + 1 : 0) };
  });
  const total = cardRows.reduce((n, r) => n + r.size, 0);
  const paper = fmt?.free ? Math.max(0, ...ranges.map((r) => r.to)) : fmt?.question_count ?? 0;
  const rowsKey = cardRows.map((r) => `${r.code}:${r.subject}:${r.size}`).join(",");
  useEffect(() => {
    setCards((prev) => defaultCards(cardRows, prev ?? undefined));
  }, [rowsKey]);

  useEffect(() => {
    if (fmt) setRuns(fmt.free ? [{ from_q: 1, to_q: Math.max(1, total), qtype: "mcq" }] : fmt.runs.map((r) => ({ ...r })));
  }, [fmt?.slug]);
  useEffect(() => {
    if (fmt?.free && paper > 0) setRuns((rs) => (rs.length === 1 && rs[0].qtype === "mcq" ? [{ ...rs[0], from_q: 1, to_q: paper }] : rs));
  }, [paper]);
  const runsError = paper ? kindRunCoverageError(runs, paper) : null;

  const samplesQ = useQuery({
    queryKey: ["ai-brain-samples", "all"],
    queryFn: () => listSamples(),
    enabled: !!fmt,
  });
  const readySamples = (samplesQ.data ?? []).filter((s) => s.status === "ready" && s.sector === sector);
  const [sampleId, setSampleId] = useState<number | null>(null);
  const setSubjectKey = subjects.map((s) => s.subject ?? "").join(",");
  useEffect(() => {
    const wanted = new Set(subjects.map((s) => s.subject).filter(Boolean));
    const score = (s: (typeof readySamples)[number]) =>
      (s.format === slug ? 20 : 0) + (s.grade_level === grade ? 10 : 0) + (s.subjects ?? []).filter((x) => wanted.has(x)).length;
    const same = readySamples.filter((s) => s.format === slug);
    const best = [...(same.length ? same : [])].sort((a, b) => score(b) - score(a))[0];
    setSampleId(best?.id ?? null);
  }, [samplesQ.data, sector, grade, setSubjectKey, slug]);

  // Nümunə seçiləndə «Sual tipi» siyahısı nümunədəki nömrələrin tipinə keçir.
  useEffect(() => {
    if (!fmt || !sampleId) return;
    let alive = true;
    listSampleQuestions(sampleId)
      .then((qs) => {
        if (!alive) return;
        const byNum = new Map<number, KindRun>();
        if (fmt.free) {
          for (let n = 1; n <= paper; n++) byNum.set(n, { from_q: n, to_q: n, qtype: "mcq" });
        } else {
          for (const r of fmt.runs) for (let n = r.from_q; n <= r.to_q; n++) byNum.set(n, { from_q: n, to_q: n, qtype: r.qtype, parts: r.parts, choices: r.choices });
        }
        for (const q of qs) {
          const k = q.kind ?? "";
          if (fmt.free && (q.number < 1 || q.number > paper)) continue;
          if (k === "multi" || k === "mcq") byNum.set(q.number, { from_q: q.number, to_q: q.number, qtype: "mcq" });
          else if (k === "choice_group" || k === "grid_in" || k === "essay" || k === "tf") byNum.set(q.number, { from_q: q.number, to_q: q.number, qtype: k });
        }
        const out: KindRun[] = [];
        for (const n of [...byNum.keys()].sort((a, b) => a - b)) {
          const r = byNum.get(n)!;
          const prev = out[out.length - 1];
          if (prev && prev.to_q === n - 1 && prev.qtype === r.qtype && prev.parts === r.parts && prev.choices === r.choices) prev.to_q = n;
          else out.push({ ...r });
        }
        if (out.length) setRuns(out);
      })
      .catch(() => undefined);
    return () => {
      alive = false;
    };
  }, [sampleId, fmt?.slug, paper]);

  // Nümunə seçiləndə şəkilli və oxu mətni kartları nümunənin sayına keçir. Bank və variant dəyişmir.
  const cardsReady = cards != null;
  useEffect(() => {
    if (!fmt || !cardRows.length || !cardsReady) return;
    if (!sampleId) {
      setCards((prev) => {
        if (!prev) return prev;
        const fresh = defaultCards(cardRows, prev);
        return { ...prev, images: fresh.images, passages: fresh.passages, off: { ...prev.off, images: fresh.off.images, passages: fresh.off.passages } };
      });
      return;
    }
    let alive = true;
    getSampleCards(sampleId)
      .then((plan) => {
        if (!alive) return;
        const want = (plan.sections ?? []).map((s) => `${s.subject}:${s.count}`).join("|");
        const have = subjects.map((s) => `${s.subject}:${s.count ?? 0}`).join("|");
        if (fmt.free && plan.sections?.length && want !== have) {
          setSubjects(
            plan.sections.map((s, i) => freshSubject(`f${s.subject}-${i}`, nameOf(s.subject), s.subject, s.count)),
          );
          return;
        }
        const spans = fmt.free
          ? subjects.map((s, i) => ({ code: s.code, from_q: ranges[i]?.from ?? 1, to_q: Math.max(ranges[i]?.from ?? 1, ranges[i]?.to ?? 0) })).filter((s) => s.to_q >= s.from_q && (subjects.find((x) => x.code === s.code)?.count ?? 0) > 0)
          : fmt.subjects;
        setCards((prev) => (prev ? applySampleCards(prev, cardRows, spans, plan) : prev));
      })
      .catch(() => undefined);
    return () => {
      alive = false;
    };
  }, [sampleId, fmt?.slug, rowsKey, cardsReady]);

  const patch = (i: number, p: Partial<SubjectDraft>) => setSubjects((ss) => ss.map((s, j) => (j === i ? { ...s, ...p } : s)));
  const setRange = (i: number, from: number, to: number) =>
    setSubjects((ss) =>
      ss.map((s, j) => {
        if (j !== i) return s;
        const start = Math.max(1, Math.min(100, Math.floor(from) || 1));
        const end = Math.max(start, Math.min(100, Math.floor(to) || start));
        return { ...s, from_q: start, to_q: end, count: end - start + 1 };
      }),
    );
  const move = (i: number, d: -1 | 1) =>
    setSubjects((ss) => {
      const out = [...ss];
      [out[i], out[i + d]] = [out[i + d], out[i]];
      return out;
    });
  const createMut = useMutation({
    mutationFn: () =>
      createSet({
        title: title.trim() || `${fmt?.name ?? slug} · ${gradeLabel(grade)}`,
        format: slug ?? "",
        sector,
        grade_level: grade,
        subjects: subjects.map(({ topicsOpen: _t, ...s }) => s),
        runs,
        cards: cards ? cardsPayload(cards) : undefined,
        order,
        sample_id: sampleId,
      }),
    onSuccess: (s) => {
      setErr(null);
      onCreated(s.id);
    },
    onError: (e: unknown) => setErr(getApiErrorMessage(e) || "Yaradılmadı"),
  });

  if (!fmt) {
    return (
      <div className="space-y-3 rounded-[12px] bg-white p-3 ring-1 ring-slate-200">
        <p className="text-[13px] font-semibold text-[#1d1d1f]">1. İmtahan formatını seçin</p>
        {formatsQ.isLoading ? <p className="text-[12px] text-[#6e6e73]">Yüklənir…</p> : null}
        <div className="grid gap-2 sm:grid-cols-2">
          {(formatsQ.data ?? []).map((f) => (
            <button
              key={f.slug}
              type="button"
              disabled={!f.available}
              onClick={() => setPicked(f.slug)}
              onDoubleClick={() => setSlug(f.slug)}
              className={`rounded-[12px] px-3 py-2.5 text-left ring-1 transition-colors disabled:cursor-not-allowed disabled:opacity-50 ${
                picked === f.slug ? "bg-white ring-[#007aff]/40" : "bg-[#f2f2f7] ring-transparent hover:bg-[#e8e8ed]"
              }`}
            >
              <span className="flex items-center gap-2 text-[15px] font-medium text-[#1d1d1f]">
                {f.name}
                {!f.available ? <span className="rounded bg-[#e8e8ed] px-1.5 text-[11px] font-normal text-[#6e6e73]">sonra</span> : null}
              </span>
              <span className="block text-[11px] text-[#6e6e73]">{f.summary}</span>
            </button>
          ))}
        </div>
        <div className="flex justify-end">
          <button type="button" className={examPrimaryBtn} disabled={!picked} onClick={() => setSlug(picked)}>
            İrəli
          </button>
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
      {fmt ? (
        <label className="block space-y-1">
          <span className={examLabel}>Format nümunəsi</span>
          <select className={examInput} value={sampleId ?? ""} onChange={(e) => setSampleId(e.target.value ? Number(e.target.value) : null)}>
            <option value="">Nümunəsiz</option>
            {readySamples.map((s) => (
              <option key={s.id} value={s.id}>
                {s.title} · {formatsQ.data?.find((f) => f.slug === s.format)?.name ?? s.format} · {s.n_questions} sual{s.grade_level ? ` · ${gradeLabel(s.grade_level)}` : ""}
                {s.subjects?.length ? ` · ${s.subjects.map((x) => subjectName(x, sector)).join(", ")}` : ""}
              </option>
            ))}
          </select>
          <span className="block text-[11px] text-[#6e6e73]">
            {readySamples.length
              ? "Hər nömrə nümunədəki eyni nömrənin formasında yazılır. Nümunə seçiləndə şəkilli-sxemli say və oxu mətni kartları nümunəyə görə dolur. Bank və variant sayını siz seçirsiniz."
              : "Hazır nümunə yoxdur — «Köhnə testlər → Format nümunələri»ndən yükləyin."}
          </span>
        </label>
      ) : null}

      <QuestionKindList runs={runs} questionCount={paper} onChange={setRuns} />

      <div className="space-y-2">
        {subjects.map((s, i) => {
          const books = booksFor(s.subject);
          const range = fmt?.subjects.find((x) => x.code === s.code);
          const subjectSelect = (
            <select
              className="min-h-8 rounded-[8px] bg-[#e8e8ed] px-2 text-[13px]"
              value={s.subject ?? ""}
              onChange={(e) => {
                const subject = e.target.value || null;
                patch(i, { subject, title: nameOf(subject), book_ids: booksFor(subject).map((b) => b.id), topic_ids: [] });
              }}
            >
              {BOOK_SUBJECTS.map((x) => (
                <option key={x} value={x}>{subjectLabel(x, sector)}</option>
              ))}
              {Object.entries(EXTRA_SUBJECTS).filter(([x]) => !(BOOK_SUBJECTS as string[]).includes(x)).map(([x, label]) => (
                <option key={x} value={x}>{label}</option>
              ))}
              {fmt.free ? <option value="">Kitabsız (ümumi)</option> : null}
            </select>
          );
          return (
            <div key={s.code} className="space-y-2 rounded-[10px] bg-white p-3 ring-1 ring-slate-200">
              <div className="flex flex-wrap items-center gap-2">
                {fmt.pick_subjects ? (
                  <>
                    <span className="text-[13px] font-semibold text-[#1d1d1f]">{fmt.subjects[i]?.title}</span>
                    {subjectSelect}
                    <span className="flex items-center gap-1 text-[12px] text-[#6e6e73]">
                      №
                      <input type="number" min={1} max={100} className={numCls} value={ranges[i].from} aria-label="Başlanğıc nömrə" onChange={(e) => setRange(i, Number(e.target.value), ranges[i].to)} />
                      –
                      <input type="number" min={1} max={100} className={numCls} value={ranges[i].to} aria-label="Son nömrə" onChange={(e) => setRange(i, ranges[i].from, Number(e.target.value))} />
                    </span>
                  </>
                ) : fmt.free ? (
                  <>
                    {subjectSelect}
                    <input
                      type="number"
                      min={1}
                      max={100}
                      className={numCls}
                      value={s.count ?? 0}
                      onChange={(e) => {
                        const count = Math.max(0, Math.min(100, Number(e.target.value)));
                        patch(i, { count, from_q: ranges[i].from, to_q: ranges[i].from + Math.max(count, 1) - 1 });
                      }}
                    />
                    <span className="flex items-center gap-1 text-[12px] text-[#6e6e73]">
                      sual · №
                      <input
                        type="number"
                        min={1}
                        max={100}
                        className={numCls}
                        value={ranges[i].from}
                        aria-label="Başlanğıc nömrə"
                        onChange={(e) => setRange(i, Number(e.target.value), ranges[i].to)}
                      />
                      –
                      <input
                        type="number"
                        min={1}
                        max={100}
                        className={numCls}
                        value={s.count ? ranges[i].to : ranges[i].from}
                        aria-label="Son nömrə"
                        onChange={(e) => setRange(i, ranges[i].from, Number(e.target.value))}
                      />
                    </span>
                    <span className="ml-auto flex items-center gap-2">
                      <button type="button" className="text-[13px] text-[#007aff] disabled:opacity-30" disabled={i === 0} onClick={() => move(i, -1)} aria-label="Yuxarı">↑</button>
                      <button type="button" className="text-[13px] text-[#007aff] disabled:opacity-30" disabled={i === subjects.length - 1} onClick={() => move(i, 1)} aria-label="Aşağı">↓</button>
                      <button type="button" className="text-[12px] text-rose-600" onClick={() => setSubjects((ss) => ss.filter((_, j) => j !== i))}>Sil</button>
                    </span>
                  </>
                ) : (
                  <>
                    <p className="text-[14px] font-semibold text-[#1d1d1f]">{s.title}</p>
                    <span className="flex items-center gap-1 text-[12px] text-[#6e6e73]">
                      №
                      <input type="number" min={1} max={100} className={numCls} value={ranges[i].from} aria-label="Başlanğıc nömrə" onChange={(e) => setRange(i, Number(e.target.value), ranges[i].to)} />
                      –
                      <input type="number" min={1} max={100} className={numCls} value={ranges[i].to} aria-label="Son nömrə" onChange={(e) => setRange(i, ranges[i].from, Number(e.target.value))} />
                    </span>
                  </>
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

      {cards && cardRows.length ? (
        <AiBrainSetCards sector={sector} grade={grade} formats={formatsQ.data ?? []} rows={cardRows} value={cards} onChange={setCards} />
      ) : null}
      <div className="flex flex-wrap gap-x-4 gap-y-2">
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
      <button type="button" className={examPrimaryBtn} disabled={!subjects.length || !total || !!runsError || createMut.isPending} onClick={() => createMut.mutate()}>
        {createMut.isPending ? "Yaradılır…" : `${total} sual yarat`}
      </button>
    </div>
  );
}

export default function AiBrainSetsPanel() {
  const qc = useQueryClient();
  const [searchParams] = useSearchParams();
  const linkedId = Number(searchParams.get("aiSet")) || null;
  const [creating, setCreating] = useState(linkedId == null);
  const [openId, setOpenId] = useState<number | null>(linkedId);
  const setsQ = useQuery({
    queryKey: ["ai-brain-sets"],
    queryFn: listSets,
    refetchInterval: (q) => ((q.state.data ?? []).some((s) => s.status === "queued" || s.status === "processing" || s.n_done < s.n_items) ? 4000 : false),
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
