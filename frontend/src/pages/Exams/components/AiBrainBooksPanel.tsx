import { useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { getApiErrorMessage } from "../../../api/answerSheets";
import {
  BOOK_STATUS_LABELS,
  METHOD_LABELS,
  SECTOR_LABELS,
  deleteBook,
  difficultyTone,
  getBookPage,
  gradeLabel,
  listBookPages,
  listBooks,
  rereadBookPage,
  retryBook,
  subjectLabel,
  updateBook,
  uploadBook,
  type AiBrainBook,
  type AiBrainBookPage,
  type BookSector,
  type BookSubject,
} from "../../../api/aiBrainBooks";
import AiBrainBookAssets from "./AiBrainBookAssets";
import AiBrainBookTopics from "./AiBrainBookTopics";
import AiBrainDifficultySummary from "./AiBrainDifficultySummary";
import AiBrainImportPanel from "./AiBrainImportPanel";
import { examInput, examLabel, examPrimaryBtn, examSecondaryBtn } from "./examUiTokens";

const SUBJECTS: BookSubject[] = ["ana_dili", "riyaziyyat", "ingilis", "tebiet"];
const GRADES = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11];

const STATUS_CLS: Record<AiBrainBook["status"], string> = {
  queued: "bg-amber-100 text-amber-900",
  downloading: "bg-sky-100 text-sky-800",
  processing: "bg-sky-100 text-sky-800",
  ready: "bg-emerald-100 text-emerald-800",
  partial: "bg-orange-100 text-orange-800",
  error: "bg-rose-100 text-rose-800",
};

const METHOD_CLS: Record<AiBrainBookPage["method"], string> = {
  text: "bg-emerald-100 text-emerald-800",
  tesseract: "bg-sky-100 text-sky-800",
  claude: "bg-violet-100 text-violet-800",
  empty: "bg-slate-100 text-slate-500",
  failed: "bg-rose-200 text-rose-800",
};

function mb(bytes: number) {
  return `${(bytes / 1048576).toFixed(1)} MB`;
}

export default function AiBrainBooksPanel() {
  const qc = useQueryClient();
  const fileRef = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [title, setTitle] = useState("");
  const [sector, setSector] = useState<BookSector>("az");
  const [subject, setSubject] = useState<BookSubject>("riyaziyyat");
  const [grade, setGrade] = useState(5);
  const [filterSector, setFilterSector] = useState<BookSector | "">("");
  const [filterSubject, setFilterSubject] = useState<BookSubject | "">("");
  const [openId, setOpenId] = useState<number | null>(null);
  const [topicsId, setTopicsId] = useState<number | null>(null);
  const [assetsId, setAssetsId] = useState<number | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const booksQ = useQuery({
    queryKey: ["ai-brain-books"],
    queryFn: listBooks,
    refetchInterval: (q) =>
      (q.state.data ?? []).some(
        (b) =>
          ["queued", "downloading", "processing"].includes(b.status) ||
          b.topics_status === "processing" ||
          (b.topics_status === "pending" && (b.status === "ready" || b.status === "partial")) ||
          b.analysis_status === "processing" ||
          (b.analysis_status === "pending" && b.topics_status === "ready") ||
          b.assets_status === "processing" ||
          (b.assets_status === "pending" && b.topics_status === "ready"),
      )
        ? 4000
        : false,
  });
  const refresh = () => qc.invalidateQueries({ queryKey: ["ai-brain-books"] });

  const uploadMut = useMutation({
    mutationFn: () => {
      if (!file) throw new Error("Fayl seçin");
      return uploadBook({ file, title: title.trim() || file.name.replace(/\.[^.]+$/, ""), sector, subject, grade_level: grade });
    },
    onSuccess: async () => {
      setErr(null);
      setFile(null);
      setTitle("");
      if (fileRef.current) fileRef.current.value = "";
      await refresh();
    },
    onError: (e: unknown) => setErr(getApiErrorMessage(e) || "Yüklənmədi"),
  });

  const delMut = useMutation({
    mutationFn: deleteBook,
    onSuccess: refresh,
    onError: (e: unknown) => setErr(getApiErrorMessage(e) || "Silinmədi"),
  });
  const retryMut = useMutation({
    mutationFn: retryBook,
    onSuccess: refresh,
    onError: (e: unknown) => setErr(getApiErrorMessage(e) || "Növbəyə qoyulmadı"),
  });
  const editMut = useMutation({
    mutationFn: (v: { id: number; body: Parameters<typeof updateBook>[1] }) => updateBook(v.id, v.body),
    onSuccess: refresh,
    onError: (e: unknown) => setErr(getApiErrorMessage(e) || "Yadda saxlanmadı"),
  });

  const books = (booksQ.data ?? []).filter(
    (b) => (!filterSector || b.sector === filterSector) && (!filterSubject || b.subject === filterSubject),
  );
  const totalCost = (booksQ.data ?? []).reduce((s, b) => s + b.cost_usd, 0);

  return (
    <div className="space-y-4">
      <AiBrainImportPanel />
      <div className="space-y-3 rounded-[14px] bg-white p-4 shadow-sm ring-1 ring-slate-200/70">
        <div>
          <p className="text-[15px] font-semibold text-[#1d1d1f]">Dərslik yüklə</p>
          <p className="mt-0.5 text-[12px] text-[#6e6e73]">
            PDF və ya şəkil, 100 MB-a qədər. Səhifələr fonda oxunur: mətn birbaşa, skan səhifələr Tesseract, çətin səhifələr Claude ilə.
          </p>
        </div>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <label className={`${examLabel} sm:col-span-2`}>
            Kitabın adı
            <input className={examInput} value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Riyaziyyat 5 (1-ci hissə)" />
          </label>
          <label className={examLabel}>
            Bölmə
            <select className={examInput} value={sector} onChange={(e) => setSector(e.target.value as BookSector)}>
              {(Object.keys(SECTOR_LABELS) as BookSector[]).map((s) => (
                <option key={s} value={s}>{SECTOR_LABELS[s]}</option>
              ))}
            </select>
          </label>
          <div className="grid grid-cols-2 gap-3">
            <label className={examLabel}>
              Fənn
              <select className={examInput} value={subject} onChange={(e) => setSubject(e.target.value as BookSubject)}>
                {SUBJECTS.map((s) => (
                  <option key={s} value={s}>{subjectLabel(s, sector)}</option>
                ))}
              </select>
            </label>
            <label className={examLabel}>
              Sinif
              <select className={examInput} value={grade} onChange={(e) => setGrade(Number(e.target.value))}>
                {GRADES.map((g) => (
                  <option key={g} value={g}>{g}</option>
                ))}
              </select>
            </label>
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <input
            ref={fileRef}
            type="file"
            accept=".pdf,.png,.jpg,.jpeg,application/pdf,image/png,image/jpeg"
            className="max-w-full text-[13px]"
            onChange={(e) => setFile(e.target.files?.[0] ?? null)}
          />
          <button type="button" className={examPrimaryBtn} disabled={!file || uploadMut.isPending} onClick={() => uploadMut.mutate()}>
            {uploadMut.isPending ? "Yüklənir…" : "Yüklə"}
          </button>
        </div>
        {err ? <p className="text-[13px] text-rose-600">{err}</p> : null}
      </div>

      <AiBrainDifficultySummary
        refreshKey={(booksQ.data ?? []).map((b) => `${b.id}:${b.analysis_status}:${b.difficulty ?? ""}`).join(",")}
      />
      <div className="space-y-3 rounded-[14px] bg-white p-4 shadow-sm ring-1 ring-slate-200/70">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <p className="text-[15px] font-semibold text-[#1d1d1f]">
            Dərsliklər <span className="text-[13px] font-normal text-[#6e6e73]">· {booksQ.data?.length ?? 0} kitab · ümumi xərc {totalCost.toFixed(2)} $</span>
          </p>
          <div className="flex gap-2">
            <select className="min-h-9 rounded-[10px] bg-[#e8e8ed] px-2 text-[13px]" value={filterSector} onChange={(e) => setFilterSector(e.target.value as BookSector | "")}>
              <option value="">Bütün bölmələr</option>
              {(Object.keys(SECTOR_LABELS) as BookSector[]).map((s) => (
                <option key={s} value={s}>{SECTOR_LABELS[s]}</option>
              ))}
            </select>
            <select className="min-h-9 rounded-[10px] bg-[#e8e8ed] px-2 text-[13px]" value={filterSubject} onChange={(e) => setFilterSubject(e.target.value as BookSubject | "")}>
              <option value="">Bütün fənlər</option>
              {SUBJECTS.map((s) => (
                <option key={s} value={s}>{subjectLabel(s, "az")}</option>
              ))}
            </select>
          </div>
        </div>

        {booksQ.isLoading ? <div className="h-20 animate-pulse rounded-xl bg-[#f2f2f7]" /> : null}
        {!booksQ.isLoading && books.length === 0 ? (
          <p className="text-[13px] text-[#6e6e73]">Hələ dərslik yoxdur.</p>
        ) : null}

        <ul className="divide-y divide-slate-100">
          {books.map((b) => {
            const busy = ["queued", "downloading", "processing"].includes(b.status);
            const pct = b.page_count ? Math.round((b.pages_done / b.page_count) * 100) : 0;
            return (
              <li key={b.id} className="py-3">
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div className="min-w-0">
                    <p className="text-[15px] font-medium text-[#1d1d1f]">{b.title}</p>
                    <p className="text-[12px] text-[#6e6e73]">
                      {SECTOR_LABELS[b.sector]} · {subjectLabel(b.subject, b.sector)} · {gradeLabel(b.grade_level)} · {b.page_count} səhifə · {mb(b.byte_size)}
                    </p>
                    {b.status_message ? <p className="mt-0.5 text-[12px] text-[#3a3a3c]">{b.status_message}</p> : null}
                    {b.topics_message ? (
                      <p className={`text-[12px] ${b.topics_status === "error" ? "text-rose-600" : "text-[#3a3a3c]"}`}>Mövzular: {b.topics_message}</p>
                    ) : null}
                    {b.analysis_message && b.topics_status === "ready" ? (
                      <p className={`text-[12px] ${b.analysis_status === "error" ? "text-rose-600" : "text-[#3a3a3c]"}`}>
                        Çətinlik: {b.analysis_message}
                        {b.difficulty != null ? (
                          <span className={`ml-1.5 rounded-full px-1.5 py-0.5 text-[11px] font-semibold ${difficultyTone(b.difficulty).cls}`}>
                            {difficultyTone(b.difficulty).label}
                          </span>
                        ) : null}
                      </p>
                    ) : null}
                    {b.assets_message && b.topics_status === "ready" ? (
                      <p className={`text-[12px] ${b.assets_status === "error" ? "text-rose-600" : "text-[#3a3a3c]"}`}>
                        Materiallar: {b.assets_message}
                      </p>
                    ) : null}
                  </div>
                  <span className={`rounded-full px-2 py-0.5 text-[11px] font-semibold ${STATUS_CLS[b.status]}`}>
                    {BOOK_STATUS_LABELS[b.status]}{b.status === "processing" ? ` ${pct}%` : ""}
                  </span>
                </div>
                {busy && b.page_count ? (
                  <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-[#e8e8ed]">
                    <div className="h-full bg-[#007aff] transition-all" style={{ width: `${pct}%` }} />
                  </div>
                ) : null}
                <div className="mt-2 flex flex-wrap gap-2">
                  <button type="button" className={`${examSecondaryBtn} !min-h-8 !px-3 !text-[13px]`} onClick={() => setOpenId(openId === b.id ? null : b.id)}>
                    {openId === b.id ? "Bağla" : "Səhifələr"}
                  </button>
                  <button type="button" className={`${examSecondaryBtn} !min-h-8 !px-3 !text-[13px]`} onClick={() => setTopicsId(topicsId === b.id ? null : b.id)}>
                    {topicsId === b.id ? "Mövzuları bağla" : "Mövzular"}
                  </button>
                  <button type="button" className={`${examSecondaryBtn} !min-h-8 !px-3 !text-[13px]`} onClick={() => setAssetsId(assetsId === b.id ? null : b.id)}>
                    {assetsId === b.id ? "Materialları bağla" : "Materiallar"}
                  </button>
                  {b.status === "partial" || b.status === "error" ? (
                    <button type="button" className={`${examSecondaryBtn} !min-h-8 !px-3 !text-[13px]`} onClick={() => retryMut.mutate(b.id)}>
                      Oxunmayanları yenidən oxut
                    </button>
                  ) : null}
                  <select
                    className="min-h-8 rounded-[10px] bg-[#e8e8ed] px-2 text-[13px]"
                    value={b.grade_level ?? ""}
                    onChange={(e) => editMut.mutate({ id: b.id, body: { grade_level: Number(e.target.value) } })}
                    aria-label="Sinif"
                  >
                    {GRADES.map((g) => (
                      <option key={g} value={g}>{gradeLabel(g)}</option>
                    ))}
                  </select>
                  <select
                    className="min-h-8 rounded-[10px] bg-[#e8e8ed] px-2 text-[13px]"
                    value={b.subject}
                    onChange={(e) => editMut.mutate({ id: b.id, body: { subject: e.target.value as BookSubject } })}
                    aria-label="Fənn"
                  >
                    {SUBJECTS.map((s) => (
                      <option key={s} value={s}>{subjectLabel(s, b.sector)}</option>
                    ))}
                  </select>
                  <button
                    type="button"
                    className="min-h-8 rounded-[10px] px-3 text-[13px] text-rose-600 hover:bg-rose-50"
                    onClick={() => {
                      if (window.confirm(`«${b.title}» silinsin? Bilik bazasındakı mətni də silinəcək.`)) delMut.mutate(b.id);
                    }}
                  >
                    Sil
                  </button>
                </div>
                {topicsId === b.id ? <AiBrainBookTopics book={b} /> : null}
                {assetsId === b.id ? <AiBrainBookAssets book={b} /> : null}
                {openId === b.id ? <BookPages book={b} /> : null}
              </li>
            );
          })}
        </ul>
      </div>
    </div>
  );
}

function BookPages({ book }: { book: AiBrainBook }) {
  const qc = useQueryClient();
  const [pageNo, setPageNo] = useState<number | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const pagesQ = useQuery({
    queryKey: ["ai-brain-book-pages", book.id, book.pages_done],
    queryFn: () => listBookPages(book.id),
  });
  const pageQ = useQuery({
    queryKey: ["ai-brain-book-page", book.id, pageNo],
    queryFn: () => getBookPage(book.id, pageNo!),
    enabled: pageNo != null,
  });
  const rereadMut = useMutation({
    mutationFn: (claude: boolean) => rereadBookPage(book.id, pageNo!, claude),
    onSuccess: async () => {
      setErr(null);
      await Promise.all([
        qc.invalidateQueries({ queryKey: ["ai-brain-book-page", book.id, pageNo] }),
        qc.invalidateQueries({ queryKey: ["ai-brain-book-pages", book.id] }),
        qc.invalidateQueries({ queryKey: ["ai-brain-books"] }),
      ]);
    },
    onError: (e: unknown) => setErr(getApiErrorMessage(e) || "Oxunmadı"),
  });

  return (
    <div className="mt-3 space-y-3 rounded-[12px] bg-[#f5f5f7] p-3">
      <div className="flex flex-wrap gap-2 text-[11px]">
        {(Object.keys(METHOD_LABELS) as AiBrainBookPage["method"][]).map((m) => (
          <span key={m} className={`rounded-full px-2 py-0.5 font-semibold ${METHOD_CLS[m]}`}>{METHOD_LABELS[m]}</span>
        ))}
        <span className="text-[#6e6e73]">Qırmızı kənar = zəif oxunub</span>
      </div>
      <div className="flex flex-wrap gap-1">
        {(pagesQ.data ?? []).map((p) => (
          <button
            key={p.page_no}
            type="button"
            title={`Səhifə ${p.page_no} · ${METHOD_LABELS[p.method]}`}
            onClick={() => setPageNo(p.page_no)}
            className={`h-7 min-w-7 rounded-md px-1 text-[11px] font-semibold ${METHOD_CLS[p.method]} ${p.weak ? "ring-2 ring-rose-400" : ""} ${pageNo === p.page_no ? "outline outline-2 outline-[#007aff]" : ""}`}
          >
            {p.page_no}
          </button>
        ))}
      </div>
      {pageNo != null ? (
        <div className="space-y-2 rounded-[10px] bg-white p-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="text-[13px] font-semibold text-[#1d1d1f]">
              Səhifə {pageNo}{pageQ.data ? ` · ${METHOD_LABELS[pageQ.data.method]}` : ""}
              {pageQ.data?.cost_usd ? ` · ${pageQ.data.cost_usd.toFixed(3)} $` : ""}
            </p>
            <div className="flex gap-2">
              <button type="button" className={`${examSecondaryBtn} !min-h-8 !px-3 !text-[13px]`} disabled={rereadMut.isPending} onClick={() => rereadMut.mutate(false)}>
                Yenidən oxu
              </button>
              <button type="button" className={`${examSecondaryBtn} !min-h-8 !px-3 !text-[13px]`} disabled={rereadMut.isPending} onClick={() => rereadMut.mutate(true)}>
                {rereadMut.isPending ? "Oxunur…" : "Claude ilə oxu"}
              </button>
            </div>
          </div>
          {err ? <p className="text-[12px] text-rose-600">{err}</p> : null}
          <pre className="max-h-80 overflow-auto whitespace-pre-wrap rounded-md bg-[#f5f5f7] p-2 text-[12px] leading-relaxed text-[#1d1d1f]">
            {pageQ.isLoading ? "Yüklənir…" : pageQ.data?.content || "(mətn yoxdur)"}
          </pre>
        </div>
      ) : null}
    </div>
  );
}
