import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { getApiErrorMessage } from "../../../api/answerSheets";
import {
  BOOK_STATUS_LABELS,
  SECTOR_LABELS,
  addSource,
  deleteSource,
  gradeLabel,
  importSourceItems,
  listSourceItems,
  listSources,
  rescanSource,
  telegramLogout,
  telegramPassword,
  telegramSendCode,
  telegramSignIn,
  telegramStatus,
  type AiBrainSource,
  type AiBrainSourceItem,
  type BookSector,
  type BookSubject,
  type ImportPick,
} from "../../../api/aiBrainBooks";
import { listSetFormats } from "../../../api/aiBrainSets";
import SubjectPick from "./SubjectPick";
import { examInput, examLabel, examPrimaryBtn, examSecondaryBtn } from "./examUiTokens";

type ImportDest = "book" | "test" | "sample";

const GRADES = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11];
const PILOT = 3;
const smallBtn = `${examSecondaryBtn} !min-h-8 !px-3 !text-[13px]`;
const smallSelect = "min-h-8 rounded-[10px] bg-[#e8e8ed] px-2 text-[13px]";
const KIND_LABELS: Record<AiBrainSource["kind"], string> = { trims: "trims kataloqu", page: "PDF-li səhifə", pdf: "Tək PDF", telegram: "Telegram kanalı" };

function TelegramConnect() {
  const qc = useQueryClient();
  const [phone, setPhone] = useState("");
  const [code, setCode] = useState("");
  const [password, setPassword] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const st = useQuery({ queryKey: ["ai-brain-telegram"], queryFn: telegramStatus });
  const done = (s: unknown) => {
    setErr(null);
    setCode("");
    setPassword("");
    qc.setQueryData(["ai-brain-telegram"], s);
  };
  const fail = (e: unknown) => setErr(getApiErrorMessage(e) || "Alınmadı");
  const sendMut = useMutation({ mutationFn: () => telegramSendCode(phone.trim()), onSuccess: done, onError: fail });
  const codeMut = useMutation({ mutationFn: () => telegramSignIn(code.trim()), onSuccess: done, onError: fail });
  const passMut = useMutation({ mutationFn: () => telegramPassword(password), onSuccess: done, onError: fail });
  const outMut = useMutation({ mutationFn: telegramLogout, onSuccess: done, onError: fail });
  const s = st.data;
  if (!s) return null;
  return (
    <div className="space-y-2 rounded-[12px] bg-[#f5f5f7] p-3">
      <p className="text-[13px] font-semibold text-[#1d1d1f]">Telegram hesabı</p>
      {!s.configured ? (
        <p className="text-[12px] text-amber-800">Serverdə TELEGRAM_API_ID və TELEGRAM_API_HASH yazılmayıb.</p>
      ) : s.status === "ready" ? (
        <div className="flex flex-wrap items-center gap-2 text-[13px]">
          <span className="text-emerald-800">Bağlıdır{s.account ? ` · ${s.account}` : ""}{s.phone ? ` · ${s.phone}` : ""}</span>
          <button type="button" className={smallBtn} disabled={outMut.isPending} onClick={() => outMut.mutate()}>Çıxış</button>
        </div>
      ) : s.status === "code" ? (
        <div className="flex flex-wrap items-end gap-2">
          <label className={examLabel}>
            Telegram-a gələn kod ({s.phone})
            <input className={examInput} value={code} onChange={(e) => setCode(e.target.value)} inputMode="numeric" autoComplete="one-time-code" />
          </label>
          <button type="button" className={examPrimaryBtn} disabled={code.trim().length < 3 || codeMut.isPending} onClick={() => codeMut.mutate()}>Təsdiqlə</button>
          <button type="button" className={smallBtn} onClick={() => sendMut.mutate()}>Kodu yenidən göndər</button>
        </div>
      ) : s.status === "password" ? (
        <div className="flex flex-wrap items-end gap-2">
          <label className={examLabel}>
            İki addımlı şifrə
            <input className={examInput} type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="off" />
          </label>
          <button type="button" className={examPrimaryBtn} disabled={!password || passMut.isPending} onClick={() => passMut.mutate()}>Təsdiqlə</button>
        </div>
      ) : (
        <div className="flex flex-wrap items-end gap-2">
          <label className={examLabel}>
            Telefon nömrəsi
            <input className={examInput} value={phone} onChange={(e) => setPhone(e.target.value)} placeholder="+994..." autoComplete="off" />
          </label>
          <button type="button" className={examPrimaryBtn} disabled={phone.trim().length < 8 || sendMut.isPending} onClick={() => sendMut.mutate()}>
            {sendMut.isPending ? "Göndərilir…" : "Kod istə"}
          </button>
        </div>
      )}
      <p className="text-[12px] text-[#6e6e73]">Hesab yalnız açıq kanalları oxuyur, mesaj göndərmir. Kodu və şifrəni yalnız burada yazın.</p>
      {err ? <p className="text-[12px] text-rose-600">{err}</p> : null}
    </div>
  );
}

export default function AiBrainImportPanel({ dest = "book" }: { dest?: ImportDest }) {
  const qc = useQueryClient();
  const [url, setUrl] = useState("");
  const [name, setName] = useState("");
  const [openId, setOpenId] = useState<number | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const sourcesQ = useQuery({ queryKey: ["ai-brain-sources"], queryFn: listSources });
  const refresh = () => qc.invalidateQueries({ queryKey: ["ai-brain-sources"] });
  const onErr = (fallback: string) => (e: unknown) => setErr(getApiErrorMessage(e) || fallback);

  const addMut = useMutation({
    mutationFn: () => addSource(url.trim(), name.trim()),
    onSuccess: async (src) => {
      setErr(null);
      setUrl("");
      setName("");
      setOpenId(src.id);
      await refresh();
    },
    onError: onErr("Link əlavə olunmadı"),
  });
  const scanMut = useMutation({
    mutationFn: rescanSource,
    onSuccess: async (src) => {
      setErr(null);
      await Promise.all([refresh(), qc.invalidateQueries({ queryKey: ["ai-brain-source-items", src.id] })]);
    },
    onError: onErr("Skan alınmadı"),
  });
  const delMut = useMutation({ mutationFn: deleteSource, onSuccess: refresh, onError: onErr("Silinmədi") });

  return (
    <div className="space-y-3 rounded-[14px] bg-white p-4 shadow-sm ring-1 ring-slate-200/70">
      <div>
        <p className="text-[15px] font-semibold text-[#1d1d1f]">Linklərdən idxal</p>
        <p className="mt-0.5 text-[12px] text-[#6e6e73]">
          {dest === "sample"
            ? "Kataloqun, PDF-li səhifənin, birbaşa PDF-in və ya açıq Telegram kanalının linkini əlavə edin. Seçilənlər format nümunəsinə düşür və oxunur."
            : dest === "test"
              ? "Kataloqun, PDF-li səhifənin, birbaşa PDF-in və ya açıq Telegram kanalının linkini əlavə edin. Seçilənlər ümumi bazaya düşür. Cavab sual istifadə olunanda həll olunur."
              : "Kitab kataloqunun, PDF-li səhifənin, birbaşa PDF-in və ya açıq Telegram kanalının (t.me/...) linkini əlavə edin. Sistem kitabları tapır, fənn və sinfi addan təxmin edir — yoxlayıb seçdiklərinizi gətirin. Gətirilən kitablar endirilib avtomatik oxunur."}
        </p>
      </div>
      <div className="grid gap-3 sm:grid-cols-[1fr_220px_auto] sm:items-end">
        <label className={examLabel}>
          Link
          <input className={examInput} value={url} onChange={(e) => setUrl(e.target.value)} placeholder="https://trims.edu.az/site/search.php?search=ok&category_id=c-1" />
        </label>
        <label className={examLabel}>
          Ad (istəyə görə)
          <input className={examInput} value={name} onChange={(e) => setName(e.target.value)} placeholder="trims — dərsliklər" />
        </label>
        <button type="button" className={examPrimaryBtn} disabled={url.trim().length < 8 || addMut.isPending} onClick={() => addMut.mutate()}>
          {addMut.isPending ? "Skan olunur…" : "Əlavə et"}
        </button>
      </div>
      {err ? <p className="text-[13px] text-rose-600">{err}</p> : null}
      <TelegramConnect />

      {(sourcesQ.data ?? []).length ? (
        <ul className="divide-y divide-slate-100">
          {(sourcesQ.data ?? []).map((s) => (
            <li key={s.id} className="py-3">
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div className="min-w-0">
                  <p className="text-[15px] font-medium text-[#1d1d1f]">{s.name}</p>
                  <a href={s.url} target="_blank" rel="noreferrer" className="block truncate text-[12px] text-[#007aff]">
                    {s.url}
                  </a>
                  <p className="text-[12px] text-[#6e6e73]">
                    {KIND_LABELS[s.kind]} · {s.item_count} kitab{s.status_message ? ` · ${s.status_message}` : ""}
                  </p>
                </div>
                <div className="flex flex-wrap gap-2">
                  <button type="button" className={smallBtn} onClick={() => setOpenId(openId === s.id ? null : s.id)}>
                    {openId === s.id ? "Bağla" : dest === "book" ? "Kitabları seç" : "Faylları seç"}
                  </button>
                  <button type="button" className={smallBtn} disabled={scanMut.isPending} onClick={() => scanMut.mutate(s.id)}>
                    {scanMut.isPending && scanMut.variables === s.id ? "Skan olunur…" : "Yenidən skan"}
                  </button>
                  <button
                    type="button"
                    className="min-h-8 rounded-[10px] px-3 text-[13px] text-rose-600 hover:bg-rose-50"
                    onClick={() => {
                      if (window.confirm(`«${s.name}» mənbəyi silinsin? Gətirilmiş kitablar qalır.`)) delMut.mutate(s.id);
                    }}
                  >
                    Sil
                  </button>
                </div>
              </div>
              {openId === s.id ? <SourceItems source={s} dest={dest} /> : null}
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}

type Edit = Partial<Pick<ImportPick, "sector" | "subject" | "grade_level">>;

function SourceItems({ source, dest }: { source: AiBrainSource; dest: ImportDest }) {
  const qc = useQueryClient();
  const [sector, setSector] = useState<BookSector | "">("");
  const [subject, setSubject] = useState<BookSubject | "" | "other">("");
  const [grade, setGrade] = useState<number | "">("");
  const [search, setSearch] = useState("");
  const [edits, setEdits] = useState<Record<number, Edit>>({});
  const [picked, setPicked] = useState<Set<number>>(new Set());
  const [msg, setMsg] = useState<string | null>(null);
  const [target, setTarget] = useState<ImportDest>(dest);
  const [format, setFormat] = useState("");
  const formatsQ = useQuery({ queryKey: ["ai-brain-set-formats"], queryFn: listSetFormats, enabled: dest === "sample" });
  const formats = (formatsQ.data ?? []).filter((f) => f.available);
  const tg = source.kind === "telegram";
  const fits = (i: AiBrainSourceItem) => {
    if (!i.file_name) return true;
    const n = i.file_name.toLowerCase();
    if (target === "book") return /\.(pdf|png|jpe?g)$/.test(n);
    if (target === "sample") return n.endsWith(".pdf");
    return /\.(pdf|docx)$/.test(n);
  };
  const taken = (i: AiBrainSourceItem) => (target === "book" ? !!i.book_id : target === "test" ? !!i.test_id : !!i.sample_id);

  const itemsQ = useQuery({
    queryKey: ["ai-brain-source-items", source.id],
    queryFn: () => listSourceItems(source.id),
    refetchInterval: (q) =>
      (q.state.data ?? []).some((i) => i.book_status && ["queued", "downloading", "processing"].includes(i.book_status)) ? 5000 : false,
  });

  const items = useMemo(
    () => (itemsQ.data ?? []).map((i) => ({ ...i, ...edits[i.id] }) as AiBrainSourceItem),
    [itemsQ.data, edits],
  );
  const q = search.trim().toLowerCase();
  const visible = items.filter(
    (i) =>
      (!sector || i.sector === sector) &&
      (!subject || (subject === "other" ? !i.subject : i.subject === subject)) &&
      (grade === "" || i.grade_level === grade) &&
      (!q || i.title.toLowerCase().includes(q)),
  );
  const ready = (i: AiBrainSourceItem) => !taken(i) && fits(i) && !!i.sector && !!i.subject && !!i.grade_level && (target !== "sample" || !!format);
  const chosen = items.filter((i) => picked.has(i.id) && ready(i));

  const edit = (id: number, patch: Edit) => setEdits((e) => ({ ...e, [id]: { ...e[id], ...patch } }));
  const toggle = (id: number) =>
    setPicked((p) => {
      const n = new Set(p);
      if (n.has(id)) n.delete(id);
      else n.add(id);
      return n;
    });

  const importMut = useMutation({
    mutationFn: (list: AiBrainSourceItem[]) =>
      importSourceItems(
        source.id,
        list.map((i) => ({ id: i.id, sector: i.sector!, subject: i.subject!, grade_level: i.grade_level! })),
        target,
        target === "sample" ? format : undefined,
      ),
    onSuccess: async (r) => {
      setMsg(
        target === "sample"
          ? `${r.created} nümunə növbəyə qoyuldu${r.skipped ? `, ${r.skipped} artıq var idi` : ""}.`
          : target === "test"
            ? `${r.created} test ümumi bazaya qoyuldu${r.skipped ? `, ${r.skipped} artıq var idi` : ""}.`
            : `${r.created} kitab növbəyə qoyuldu${r.skipped ? `, ${r.skipped} artıq var idi` : ""}. «Dərsliklər» siyahısında izləyin.`,
      );
      setPicked(new Set());
      await Promise.all([
        qc.invalidateQueries({ queryKey: ["ai-brain-source-items", source.id] }),
        qc.invalidateQueries({ queryKey: ["ai-brain-books"] }),
        qc.invalidateQueries({ queryKey: ["ai-brain-tests"] }),
        qc.invalidateQueries({ queryKey: ["ai-brain-samples"] }),
      ]);
    },
    onError: (e: unknown) => setMsg(getApiErrorMessage(e) || "Gətirilmədi"),
  });

  return (
    <div className="mt-3 space-y-3 rounded-[12px] bg-[#f5f5f7] p-3">
      <div className="flex flex-wrap gap-2">
        <select className={smallSelect} value={sector} onChange={(e) => setSector(e.target.value as BookSector | "")}>
          <option value="">Bütün bölmələr</option>
          {(Object.keys(SECTOR_LABELS) as BookSector[]).map((s) => (
            <option key={s} value={s}>{SECTOR_LABELS[s]}</option>
          ))}
        </select>
        <SubjectPick
          className={`${smallSelect} w-[180px]`}
          value={subject}
          sector={sector}
          allowOther
          onChange={setSubject}
        />
        <select className={smallSelect} value={grade} onChange={(e) => setGrade(e.target.value ? Number(e.target.value) : "")}>
          <option value="">Bütün siniflər</option>
          {GRADES.map((g) => (
            <option key={g} value={g}>{gradeLabel(g)}</option>
          ))}
        </select>
        <input className={`${smallSelect} min-w-[180px] flex-1`} value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Adda axtar…" />
      </div>

      {dest === "sample" ? (
        <label className="flex flex-wrap items-center gap-2 text-[13px] text-[#3a3a3c]">
          Format
          <select className={smallSelect} value={format} onChange={(e) => setFormat(e.target.value)}>
            <option value="">Format seçin</option>
            {formats.map((f) => (
              <option key={f.slug} value={f.slug}>{f.name}</option>
            ))}
          </select>
        </label>
      ) : null}
      {tg && dest === "book" ? (
        <div className="flex flex-wrap items-center gap-2 text-[13px]">
          <span className="text-[#3a3a3c]">Seçilənlər hara getsin:</span>
          {(["book", "test"] as const).map((t) => (
            <button
              key={t}
              type="button"
              className={`${smallBtn} ${target === t ? "!bg-[#007aff] !text-white" : ""}`}
              onClick={() => {
                setTarget(t);
                setPicked(new Set());
              }}
            >
              {t === "book" ? "Dərslik (PDF, şəkil)" : "Köhnə test (PDF, Word)"}
            </button>
          ))}
        </div>
      ) : null}
      <div className="flex flex-wrap items-center gap-2 text-[13px]">
        <span className="text-[#3a3a3c]">
          {visible.length} kitab göstərilir · seçilib: <b>{chosen.length}</b>
        </span>
        <button type="button" className={smallBtn} onClick={() => setPicked(new Set([...picked, ...visible.filter(ready).map((i) => i.id)]))}>
          Göstərilənləri seç
        </button>
        <button type="button" className={smallBtn} onClick={() => setPicked(new Set())}>
          Seçimi təmizlə
        </button>
        <span className="flex-1" />
        <button
          type="button"
          className={smallBtn}
          disabled={!chosen.length || importMut.isPending}
          onClick={() => importMut.mutate(chosen.slice(0, PILOT))}
          title="Əvvəlcə bir neçə kitabı gətirib oxunma keyfiyyətinə və xərcə baxın"
        >
          Sınaq: ilk {Math.min(PILOT, chosen.length) || PILOT} kitab
        </button>
        <button type="button" className={examPrimaryBtn} disabled={!chosen.length || importMut.isPending} onClick={() => importMut.mutate(chosen)}>
          {importMut.isPending ? "Gətirilir…" : `Seçilənləri gətir (${chosen.length})`}
        </button>
      </div>
      {msg ? <p className="text-[13px] text-[#1d1d1f]">{msg}</p> : null}

      {itemsQ.isLoading ? <div className="h-16 animate-pulse rounded-xl bg-white" /> : null}
      <ul className="max-h-[480px] divide-y divide-slate-200 overflow-auto rounded-[10px] bg-white">
        {visible.map((i) => (
          <li key={i.id} className="flex flex-wrap items-center gap-2 px-3 py-2">
            <input
              type="checkbox"
              className="h-4 w-4"
              checked={picked.has(i.id) && ready(i)}
              disabled={!ready(i)}
              onChange={() => toggle(i.id)}
              aria-label={i.title}
            />
            <a href={i.url} target="_blank" rel="noreferrer" className="min-w-[200px] flex-1 text-[13px] text-[#1d1d1f] hover:text-[#007aff]">
              {i.title}
              {!fits(i) ? <span className="ml-2 text-[11px] text-[#6e6e73]">bu seçimə uyğun deyil</span> : null}
            </a>
            {taken(i) ? (
              <span className="rounded-full bg-emerald-100 px-2 py-0.5 text-[11px] font-semibold text-emerald-800">
                Gətirilib{target === "book" && i.book_status ? ` · ${BOOK_STATUS_LABELS[i.book_status]}` : ""}
              </span>
            ) : (
              <>
                <select className={smallSelect} value={i.sector ?? ""} onChange={(e) => edit(i.id, { sector: e.target.value as BookSector })} aria-label="Bölmə">
                  <option value="" disabled>Bölmə?</option>
                  <option value="az">Az</option>
                  <option value="ru">Ru</option>
                </select>
                <SubjectPick
                  className={`${smallSelect} w-[150px]`}
                  value={i.subject ?? ""}
                  sector={i.sector ?? "az"}
                  emptyLabel="Fənn?"
                  onChange={(subject) => {
                    if (subject && subject !== "other") edit(i.id, { subject });
                  }}
                />
                <select className={smallSelect} value={i.grade_level ?? ""} onChange={(e) => edit(i.id, { grade_level: Number(e.target.value) })} aria-label="Sinif">
                  <option value="" disabled>Sinif?</option>
                  {GRADES.map((g) => (
                    <option key={g} value={g}>{g}</option>
                  ))}
                </select>
              </>
            )}
          </li>
        ))}
      </ul>
    </div>
  );
}
