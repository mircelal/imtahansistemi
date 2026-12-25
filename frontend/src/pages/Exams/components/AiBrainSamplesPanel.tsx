import { useEffect, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { getApiErrorMessage } from "../../../api/answerSheets";
import { SECTOR_LABELS, gradeLabel, type BookSector } from "../../../api/aiBrainBooks";
import { formatSubjects, listSetFormats, subjectName } from "../../../api/aiBrainSets";
import {
  SAMPLE_KIND_LABELS,
  deleteSample,
  getSamplePage,
  listSampleQuestions,
  listSamples,
  retrySample,
  sendSampleToBase,
  updateSample,
  uploadSample,
  type AiBrainSample,
} from "../../../api/aiBrainSamples";
import { examInput, examLabel, examPrimaryBtn, examSecondaryBtn } from "./examUiTokens";
import AiBrainImportPanel from "./AiBrainImportPanel";
import SubjectChips from "./SubjectChips";

const smallBtn = `${examSecondaryBtn} !min-h-8 !px-3 !text-[13px]`;
const STATUS: Record<AiBrainSample["status"], { label: string; cls: string }> = {
  queued: { label: "Növbədə", cls: "bg-amber-100 text-amber-900" },
  processing: { label: "Emal olunur", cls: "bg-sky-100 text-sky-800" },
  ready: { label: "Hazır", cls: "bg-emerald-100 text-emerald-800" },
  error: { label: "Xəta", cls: "bg-rose-100 text-rose-800" },
};

export default function AiBrainSamplesPanel() {
  const qc = useQueryClient();
  const fileRef = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [title, setTitle] = useState("");
  const [format, setFormat] = useState("");
  const [sector, setSector] = useState<BookSector>("az");
  const [grade, setGrade] = useState<number | null>(null);
  const [subjects, setSubjects] = useState<string[]>(["riyaziyyat"]);
  const [openId, setOpenId] = useState<number | null>(null);
  const [editId, setEditId] = useState<number | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [note, setNote] = useState<string | null>(null);

  const formatsQ = useQuery({ queryKey: ["ai-brain-set-formats"], queryFn: listSetFormats });
  const formats = (formatsQ.data ?? []).filter((f) => f.available);
  const fmt = formats.find((f) => f.slug === format);
  useEffect(() => {
    if (!format && formats.length) setFormat(formats[0].slug);
  }, [formats.length]);
  useEffect(() => {
    if (!fmt) return;
    setGrade(fmt.grades[0] ?? null);
    const codes = formatSubjects(fmt);
    if (codes.length) setSubjects(codes);
  }, [fmt?.slug]);

  const samplesQ = useQuery({
    queryKey: ["ai-brain-samples", "all"],
    queryFn: () => listSamples(),
    refetchInterval: (q) => ((q.state.data ?? []).some((s) => s.status === "queued" || s.status === "processing") ? 4000 : false),
  });
  const refresh = () => qc.invalidateQueries({ queryKey: ["ai-brain-samples"] });
  const onErr = (fallback: string) => (e: unknown) => setErr(getApiErrorMessage(e) || fallback);
  const formatName = (slug: string) => formatsQ.data?.find((f) => f.slug === slug)?.name ?? slug;

  const uploadMut = useMutation({
    mutationFn: () => {
      if (!file) throw new Error("Fayl seçin");
      return uploadSample({ file, title: title.trim() || file.name.replace(/\.[^.]+$/, ""), format, sector, grade_level: grade, subjects });
    },
    onSuccess: async () => {
      setErr(null);
      setFile(null);
      setTitle("");
      if (fileRef.current) fileRef.current.value = "";
      await refresh();
    },
    onError: onErr("Yüklənmədi"),
  });
  const delMut = useMutation({ mutationFn: deleteSample, onSuccess: refresh, onError: onErr("Silinmədi") });
  const retryMut = useMutation({ mutationFn: retrySample, onSuccess: refresh, onError: onErr("Növbəyə qoyulmadı") });
  const baseMut = useMutation({
    mutationFn: sendSampleToBase,
    onSuccess: async () => {
      setErr(null);
      setNote("Ümumi bazaya göndərildi. Cavab sual istifadə olunanda həll olunur.");
      await qc.invalidateQueries({ queryKey: ["ai-brain-tests"] });
    },
    onError: (e: unknown) => {
      setNote(null);
      onErr("Ümumi bazaya göndərilmədi")(e);
    },
  });

  return (
    <div className="space-y-4">
      <AiBrainImportPanel dest="sample" />
      <div className="space-y-3 rounded-[14px] bg-white p-4 shadow-sm ring-1 ring-slate-200/70">
        <div>
          <p className="text-[15px] font-semibold text-[#1d1d1f]">Format nümunəsi yüklə</p>
          <p className="mt-0.5 text-[12px] text-[#6e6e73]">
            Rəsmi nümunə imtahanın PDF-i. AI hər səhifəni şəkil kimi oxuyub sualları nömrələri ilə ayırır. Sual dəsti yaradılanda hər
            nömrə nümunədəki eyni nömrənin formasında (məsələn 4-cü uyğunluq, 26-cı esse), amma fərqli məzmunla yazılır.
          </p>
        </div>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <label className={`${examLabel} sm:col-span-2`}>
            Ad
            <input className={examInput} value={title} onChange={(e) => setTitle(e.target.value)} placeholder="9-cu sinif buraxılış — 2025 nümunə" />
          </label>
          <label className={examLabel}>
            Format
            <select className={examInput} value={format} onChange={(e) => setFormat(e.target.value)}>
              {formats.map((f) => (
                <option key={f.slug} value={f.slug}>{f.name}</option>
              ))}
            </select>
          </label>
          <div className="grid grid-cols-2 gap-3">
            <label className={examLabel}>
              Bölmə
              <select className={examInput} value={sector} onChange={(e) => setSector(e.target.value as BookSector)}>
                {(Object.keys(SECTOR_LABELS) as BookSector[]).map((s) => (
                  <option key={s} value={s}>{SECTOR_LABELS[s]}</option>
                ))}
              </select>
            </label>
            <label className={examLabel}>
              Sinif
              <select className={examInput} value={grade ?? ""} onChange={(e) => setGrade(e.target.value ? Number(e.target.value) : null)}>
                {(fmt?.grades ?? []).map((g) => (
                  <option key={g} value={g}>{g}</option>
                ))}
              </select>
            </label>
          </div>
        </div>
        <SubjectChips value={subjects} sector={sector} onChange={setSubjects} />
        <div className="flex flex-wrap items-center gap-2">
          <input
            ref={fileRef}
            type="file"
            accept=".pdf,application/pdf"
            className="max-w-full text-[13px]"
            onChange={(e) => setFile(e.target.files?.[0] ?? null)}
          />
          <button type="button" className={examPrimaryBtn} disabled={!file || !format || uploadMut.isPending} onClick={() => uploadMut.mutate()}>
            {uploadMut.isPending ? "Yüklənir…" : "Yüklə"}
          </button>
        </div>
        {err ? <p className="text-[13px] text-rose-600">{err}</p> : null}
      </div>

      <div className="space-y-3 rounded-[14px] bg-white p-4 shadow-sm ring-1 ring-slate-200/70">
        <p className="text-[15px] font-semibold text-[#1d1d1f]">
          Format nümunələri <span className="text-[13px] font-normal text-[#6e6e73]">· {samplesQ.data?.length ?? 0}</span>
        </p>
        {note ? <p className="text-[13px] text-emerald-700">{note}</p> : null}
        {samplesQ.isLoading ? <div className="h-16 animate-pulse rounded-xl bg-[#f2f2f7]" /> : null}
        {!samplesQ.isLoading && !(samplesQ.data ?? []).length ? <p className="text-[13px] text-[#6e6e73]">Hələ nümunə yoxdur.</p> : null}
        <ul className="divide-y divide-slate-100">
          {(samplesQ.data ?? []).map((s) => (
            <li key={s.id} className="py-3">
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div className="min-w-0">
                  <p className="text-[15px] font-medium text-[#1d1d1f]">{s.title}</p>
                  <p className="text-[12px] text-[#6e6e73]">
                    {[formatName(s.format), SECTOR_LABELS[s.sector], (s.subjects ?? []).map((x) => subjectName(x, s.sector)).join(", "), gradeLabel(s.grade_level), s.original_filename]
                      .filter(Boolean)
                      .join(" · ")}
                  </p>
                  {s.status_message ? <p className="mt-0.5 text-[12px] text-[#3a3a3c]">{s.status_message}</p> : null}
                  {s.analysis ? <SampleProfile a={s.analysis} /> : null}
                </div>
                <span className={`rounded-full px-2 py-0.5 text-[11px] font-semibold ${STATUS[s.status].cls}`}>{STATUS[s.status].label}</span>
              </div>
              <div className="mt-2 flex flex-wrap gap-2">
                {s.n_questions ? (
                  <button type="button" className={smallBtn} onClick={() => setOpenId(openId === s.id ? null : s.id)}>
                    {openId === s.id ? "Bağla" : `Suallar (${s.n_questions})`}
                  </button>
                ) : null}
                {s.status === "ready" ? (
                  <button
                    type="button"
                    className={smallBtn}
                    disabled={baseMut.isPending}
                    onClick={() => {
                      if (window.confirm(`«${s.title}» ümumi bazaya göndərilsin? Nümunə öz yerində qalır.`)) baseMut.mutate(s.id);
                    }}
                  >
                    Ümumi bazaya göndər
                  </button>
                ) : null}
                {s.status === "ready" || s.status === "error" ? (
                  <button
                    type="button"
                    className={smallBtn}
                    onClick={() => {
                      if (window.confirm("Nümunə yenidən oxunsun?")) retryMut.mutate(s.id);
                    }}
                  >
                    Yenidən emal et
                  </button>
                ) : null}
                <button type="button" className={smallBtn} disabled={s.status === "processing"} onClick={() => setEditId(editId === s.id ? null : s.id)}>
                  {editId === s.id ? "Bağla" : "Redaktə"}
                </button>
                <button
                  type="button"
                  className="min-h-8 rounded-[10px] px-3 text-[13px] text-rose-600 hover:bg-rose-50"
                  onClick={() => {
                    if (window.confirm(`«${s.title}» silinsin?`)) delMut.mutate(s.id);
                  }}
                >
                  Sil
                </button>
              </div>
              {editId === s.id ? <SampleEdit sample={s} formats={formats} onDone={() => { setEditId(null); void refresh(); }} /> : null}
              {openId === s.id ? <SampleQuestions sample={s} /> : null}
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}

function SampleEdit({ sample, formats, onDone }: { sample: AiBrainSample; formats: { slug: string; name: string; grades: number[] }[]; onDone: () => void }) {
  const [title, setTitle] = useState(sample.title);
  const [format, setFormat] = useState(sample.format);
  const [sector, setSector] = useState<BookSector>(sample.sector);
  const [grade, setGrade] = useState<number | null>(sample.grade_level);
  const [subjects, setSubjects] = useState<string[]>(sample.subjects ?? []);
  const [err, setErr] = useState<string | null>(null);
  const fmt = formats.find((f) => f.slug === format);
  const saveMut = useMutation({
    mutationFn: () => updateSample(sample.id, { title: title.trim(), format, sector, grade_level: grade, subjects }),
    onSuccess: onDone,
    onError: (e: unknown) => setErr(getApiErrorMessage(e) || "Yadda saxlanmadı"),
  });
  return (
    <div className="mt-2 space-y-2 rounded-[10px] bg-[#f5f5f7] p-2.5">
      <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
        <label className={`${examLabel} sm:col-span-2`}>
          Ad
          <input className={examInput} value={title} onChange={(e) => setTitle(e.target.value)} />
        </label>
        <label className={examLabel}>
          Format
          <select
            className={examInput}
            value={format}
            onChange={(e) => {
              setFormat(e.target.value);
              const next = formats.find((f) => f.slug === e.target.value);
              if (next && grade != null && !next.grades.includes(grade)) setGrade(next.grades[0] ?? null);
            }}
          >
            {formats.map((f) => (
              <option key={f.slug} value={f.slug}>{f.name}</option>
            ))}
          </select>
        </label>
        <div className="grid grid-cols-2 gap-2">
          <label className={examLabel}>
            Bölmə
            <select className={examInput} value={sector} onChange={(e) => setSector(e.target.value as BookSector)}>
              {(Object.keys(SECTOR_LABELS) as BookSector[]).map((s) => (
                <option key={s} value={s}>{SECTOR_LABELS[s]}</option>
              ))}
            </select>
          </label>
          <label className={examLabel}>
            Sinif
            <select className={examInput} value={grade ?? ""} onChange={(e) => setGrade(e.target.value ? Number(e.target.value) : null)}>
              {(fmt?.grades ?? []).map((g) => (
                <option key={g} value={g}>{g}</option>
              ))}
            </select>
          </label>
        </div>
      </div>
      <SubjectChips value={subjects} sector={sector} onChange={setSubjects} />
      <button type="button" className={examPrimaryBtn} disabled={!title.trim() || !format || saveMut.isPending} onClick={() => saveMut.mutate()}>
        {saveMut.isPending ? "Saxlanır…" : "Yadda saxla"}
      </button>
      {err ? <p className="text-[13px] text-rose-600">{err}</p> : null}
    </div>
  );
}

function SampleProfile({ a }: { a: NonNullable<AiBrainSample["analysis"]> }) {
  const kinds = Object.entries(a.kinds ?? {})
    .map(([k, v]) => `${SAMPLE_KIND_LABELS[k] ?? k} ${v}%`)
    .join(", ");
  const feats = Object.entries(a.features ?? {})
    .filter(([, v]) => v > 0)
    .map(([k, v]) => `${{ figure: "şəkil", scheme: "sxem", table: "cədvəl", formula: "düstur", passage: "mətn" }[k] ?? k} ${v}%`)
    .join(", ");
  return (
    <p className="mt-1 text-[12px] text-[#3a3a3c]">
      {a.chars} simvol · orta {a.avg_chars} · asan {a.difficulty.easy}% · orta {a.difficulty.medium}% · çətin {a.difficulty.hard}%
      {a.avg_distractor != null ? ` · çaşdırıcılıq ${a.avg_distractor}/5` : ""}
      {kinds ? ` · ${kinds}` : ""}
      {feats ? ` · ${feats}` : ""}
      {a.hardest ? ` · ən uzun №${a.hardest.number} (${a.hardest.chars} simvol)` : ""}
      {a.easy_example?.reason ? ` · asan nümunə №${a.easy_example.number}: ${a.easy_example.reason}` : ""}
    </p>
  );
}

function SampleQuestions({ sample }: { sample: AiBrainSample }) {
  const q = useQuery({ queryKey: ["ai-brain-sample-questions", sample.id], queryFn: () => listSampleQuestions(sample.id) });
  const [page, setPage] = useState<number | null>(null);
  const [src, setSrc] = useState<string | null>(null);
  useEffect(() => {
    if (page == null) return;
    let url: string | null = null;
    getSamplePage(sample.id, page)
      .then((b) => {
        url = URL.createObjectURL(b);
        setSrc(url);
      })
      .catch(() => setSrc(null));
    return () => {
      if (url) URL.revokeObjectURL(url);
      setSrc(null);
    };
  }, [sample.id, page]);

  return (
    <div className="mt-3 space-y-2">
      {q.isLoading ? <p className="text-[12px] text-[#6e6e73]">Yüklənir…</p> : null}
      <ul className="max-h-[480px] space-y-2 overflow-y-auto">
        {(q.data ?? []).map((x) => (
          <li key={x.id} className="rounded-[10px] bg-[#f5f5f7] p-2.5">
            <div className="mb-1 flex flex-wrap items-center gap-2 text-[12px]">
              <span className="font-semibold text-[#1d1d1f]">#{x.number}</span>
              <span className="rounded bg-white px-1.5 text-[#3a3a3c] ring-1 ring-slate-200">{SAMPLE_KIND_LABELS[x.kind ?? "other"] ?? x.kind}</span>
              {(x.pages ?? []).map((p) => (
                <button key={p} type="button" className="text-[#007aff]" onClick={() => setPage(page === p ? null : p)}>
                  səh {p}
                </button>
              ))}
            </div>
            {x.analysis ? (
              <p className="mb-1 text-[12px] text-[#3a3a3c]">
                {[
                  x.analysis.chars != null ? `${x.analysis.chars} simvol` : "",
                  x.analysis.difficulty ? { easy: "asan", medium: "orta", hard: "çətin" }[x.analysis.difficulty] ?? x.analysis.difficulty : "",
                  x.analysis.reason ?? "",
                  x.analysis.distractor != null ? `çaşdırıcılıq ${x.analysis.distractor}/5` : "",
                  x.analysis.distractor_reason ?? "",
                  (x.analysis.features ?? []).join(", "),
                ]
                  .filter(Boolean)
                  .join(" · ")}
              </p>
            ) : null}
            <p className="whitespace-pre-wrap text-[13px] text-[#1d1d1f]">{x.text}</p>
          </li>
        ))}
      </ul>
      {page != null ? (
        <div className="space-y-1">
          <p className="text-[12px] text-[#6e6e73]">Səhifə {page}</p>
          {src ? <img src={src} alt={`Səhifə ${page}`} className="max-w-full rounded-[10px] ring-1 ring-slate-200" /> : null}
        </div>
      ) : null}
    </div>
  );
}
