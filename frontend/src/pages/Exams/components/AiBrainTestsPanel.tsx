import { useRef, useState } from "react";
import { useMutation, useQueries, useQuery, useQueryClient } from "@tanstack/react-query";
import { getApiErrorMessage } from "../../../api/answerSheets";
import { BLOOM_LABELS, SECTOR_LABELS, difficultyTone, gradeLabel, type BookSector } from "../../../api/aiBrainBooks";
import {
  QTYPE_LABELS,
  TEST_QUESTION_STATUS,
  commitTestQuestions,
  deleteTest,
  listTestQuestions,
  listTests,
  listTopicOptions,
  recheckTest,
  retryTest,
  sendTestToSample,
  updateTest,
  updateTestQuestion,
  uploadTest,
  type AiBrainTest,
  type AiBrainTestQuestion,
  type TestQuestionPatch,
  type TestQuestionStatus,
} from "../../../api/aiBrainTests";
import { formatSubjects, listSetFormats, subjectName, type SetFormat } from "../../../api/aiBrainSets";
import AiBrainImportPanel from "./AiBrainImportPanel";
import AiBrainSamplesPanel from "./AiBrainSamplesPanel";
import SubjectChips from "./SubjectChips";
import { examInput, examLabel, examPrimaryBtn, examSecondaryBtn } from "./examUiTokens";

const GRADES = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11];
const smallBtn = `${examSecondaryBtn} !min-h-8 !px-3 !text-[13px]`;
const STATUS_CLS: Record<AiBrainTest["status"], string> = {
  queued: "bg-amber-100 text-amber-900",
  processing: "bg-sky-100 text-sky-800",
  ready: "bg-emerald-100 text-emerald-800",
  recheck: "bg-amber-100 text-amber-900",
  rechecking: "bg-sky-100 text-sky-800",
  solve: "bg-amber-100 text-amber-900",
  solving: "bg-sky-100 text-sky-800",
  error: "bg-rose-100 text-rose-800",
};
const STATUS_LABELS: Record<AiBrainTest["status"], string> = {
  queued: "Növbədə",
  processing: "Emal olunur",
  ready: "Hazır",
  error: "Xəta",
  recheck: "Növbədə",
  rechecking: "Həll olunur",
  solve: "Növbədə",
  solving: "Həll olunur",
};
const busy = (s: AiBrainTest["status"]) => s === "queued" || s === "processing" || s === "recheck" || s === "rechecking" || s === "solve" || s === "solving";

export default function AiBrainTestsPanel() {
  const [tab, setTab] = useState<"base" | "samples">("base");
  return (
    <div className="space-y-3">
      <div className="inline-flex rounded-[10px] bg-[#e8e8ed] p-0.5">
        {(
          [
            ["base", "Ümumi baza"],
            ["samples", "Format nümunələri"],
          ] as const
        ).map(([id, label]) => (
          <button
            key={id}
            type="button"
            onClick={() => setTab(id)}
            className={`rounded-[8px] px-3 py-1.5 text-[13px] font-medium ${tab === id ? "bg-white text-[#1d1d1f] shadow-sm" : "text-[#6e6e73]"}`}
          >
            {label}
          </button>
        ))}
      </div>
      {tab === "base" ? <TestsBase /> : <AiBrainSamplesPanel />}
    </div>
  );
}

function TestsBase() {
  const qc = useQueryClient();
  const fileRef = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [title, setTitle] = useState("");
  const [sector, setSector] = useState<BookSector>("az");
  const [subjects, setSubjects] = useState<string[]>(["riyaziyyat"]);
  const [format, setFormat] = useState("");
  const [grade, setGrade] = useState(5);
  const [openId, setOpenId] = useState<number | null>(null);
  const [editId, setEditId] = useState<number | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [note, setNote] = useState<string | null>(null);

  const formatsQ = useQuery({ queryKey: ["ai-brain-set-formats"], queryFn: listSetFormats });
  const formats = (formatsQ.data ?? []).filter((f) => !f.free && f.available);
  const fmt = formats.find((f) => f.slug === format);
  const grades = fmt?.grades.length ? fmt.grades : GRADES;
  const pickFormat = (slug: string) => {
    setFormat(slug);
    const f = formats.find((x) => x.slug === slug);
    if (!f) return;
    if (!f.grades.includes(grade)) setGrade(f.grades[0]);
    const codes = formatSubjects(f);
    if (codes.length) setSubjects(codes);
  };
  const formatName = (slug: string | null) => (slug ? formatsQ.data?.find((f) => f.slug === slug)?.name ?? slug : null);

  const testsQ = useQuery({
    queryKey: ["ai-brain-tests"],
    queryFn: listTests,
    refetchInterval: (q) => ((q.state.data ?? []).some((t) => busy(t.status)) ? 4000 : false),
  });
  const refresh = () => qc.invalidateQueries({ queryKey: ["ai-brain-tests"] });
  const onErr = (fallback: string) => (e: unknown) => setErr(getApiErrorMessage(e) || fallback);

  const uploadMut = useMutation({
    mutationFn: () => {
      if (!file) throw new Error("Fayl seçin");
      return uploadTest({ file, title: title.trim() || file.name.replace(/\.[^.]+$/, ""), sector, subjects, format: format || null, grade_level: grade });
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
  const delMut = useMutation({ mutationFn: deleteTest, onSuccess: refresh, onError: onErr("Silinmədi") });
  const retryMut = useMutation({ mutationFn: retryTest, onSuccess: refresh, onError: onErr("Növbəyə qoyulmadı") });
  const recheckMut = useMutation({ mutationFn: recheckTest, onSuccess: refresh, onError: onErr("Növbəyə qoyulmadı") });
  const sampleMut = useMutation({
    mutationFn: sendTestToSample,
    onSuccess: async () => {
      setErr(null);
      setNote("Format nümunəsinə göndərildi. Səhifələr yenidən oxunmadı.");
      await qc.invalidateQueries({ queryKey: ["ai-brain-samples"] });
    },
    onError: (e: unknown) => {
      setNote(null);
      onErr("Formata göndərilmədi")(e);
    },
  });

  return (
    <div className="space-y-4">
      <AiBrainImportPanel dest="test" />
      <div className="space-y-3 rounded-[14px] bg-white p-4 shadow-sm ring-1 ring-slate-200/70">
        <div>
          <p className="text-[15px] font-semibold text-[#1d1d1f]">Köhnə test yüklə</p>
          <p className="mt-0.5 text-[12px] text-[#6e6e73]">
            Word (.docx) və ya PDF, 50 MB-a qədər. Sistem sualları ayırır. Cavab sual yeni imtahanda və ya bankda istifadə olunanda həll olunur.
          </p>
        </div>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <label className={`${examLabel} sm:col-span-2`}>
            Testin adı
            <input className={examInput} value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Buraxılış 9 — 2023 sınaq 3" />
          </label>
          <label className={examLabel}>
            İmtahan növü
            <select className={examInput} value={format} onChange={(e) => pickFormat(e.target.value)}>
              <option value="">Digər / adi test</option>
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
              <select className={examInput} value={grade} onChange={(e) => setGrade(Number(e.target.value))}>
                {grades.map((g) => (
                  <option key={g} value={g}>{g}</option>
                ))}
              </select>
            </label>
          </div>
        </div>
        <SubjectChips
          value={subjects}
          sector={sector}
          hint={subjects.length > 1 ? `${subjects.length} fənn — hər sualın fənnini AI təyin edir` : undefined}
          onChange={setSubjects}
        />
        <div className="flex flex-wrap items-center gap-2">
          <input
            ref={fileRef}
            type="file"
            accept=".pdf,.docx,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
            className="max-w-full text-[13px]"
            onChange={(e) => setFile(e.target.files?.[0] ?? null)}
          />
          <button type="button" className={examPrimaryBtn} disabled={!file || uploadMut.isPending} onClick={() => uploadMut.mutate()}>
            {uploadMut.isPending ? "Yüklənir…" : "Yüklə"}
          </button>
        </div>
        {err ? <p className="text-[13px] text-rose-600">{err}</p> : null}
      </div>

      <div className="space-y-3 rounded-[14px] bg-white p-4 shadow-sm ring-1 ring-slate-200/70">
        <p className="text-[15px] font-semibold text-[#1d1d1f]">
          Köhnə testlər <span className="text-[13px] font-normal text-[#6e6e73]">· {testsQ.data?.length ?? 0} test</span>
        </p>
        {note ? <p className="text-[13px] text-emerald-700">{note}</p> : null}
        {testsQ.isLoading ? <div className="h-16 animate-pulse rounded-xl bg-[#f2f2f7]" /> : null}
        {!testsQ.isLoading && !(testsQ.data ?? []).length ? <p className="text-[13px] text-[#6e6e73]">Hələ test yoxdur.</p> : null}
        <ul className="divide-y divide-slate-100">
          {(testsQ.data ?? []).map((t) => (
            <li key={t.id} className="py-3">
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div className="min-w-0">
                  <p className="text-[15px] font-medium text-[#1d1d1f]">{t.title}</p>
                  <p className="text-[12px] text-[#6e6e73]">
                    {[formatName(t.format), SECTOR_LABELS[t.sector], (t.subjects?.length ? t.subjects : [t.subject]).map((s) => subjectName(s, t.sector)).join(", "), gradeLabel(t.grade_level), t.original_filename]
                      .filter(Boolean)
                      .join(" · ")}
                  </p>
                  {t.status_message ? <p className="mt-0.5 text-[12px] text-[#3a3a3c]">{t.status_message}</p> : null}
                  {t.assets_status ? (
                    <p className={`mt-0.5 text-[12px] ${t.assets_status === "error" ? "text-rose-600" : "text-[#6e6e73]"}`}>
                      Şəkil və oxu mətni: {t.assets_status === "queued" ? "növbədə" : t.assets_message ?? "…"}
                    </p>
                  ) : null}
                </div>
                <span className={`rounded-full px-2 py-0.5 text-[11px] font-semibold ${STATUS_CLS[t.status]}`}>{STATUS_LABELS[t.status]}</span>
              </div>
              <div className="mt-2 flex flex-wrap gap-2">
                {t.n_questions ? (
                  <button type="button" className={smallBtn} onClick={() => setOpenId(openId === t.id ? null : t.id)}>
                    {openId === t.id ? "Bağla" : `Suallar (${t.n_questions})`}
                  </button>
                ) : null}
                <button type="button" className={smallBtn} onClick={() => setEditId(editId === t.id ? null : t.id)}>
                  Növ, sinif, fənlər
                </button>
                {t.status === "ready" && t.n_questions ? (
                  <button
                    type="button"
                    className={smallBtn}
                    disabled={sampleMut.isPending}
                    onClick={() => {
                      if (window.confirm(`«${t.title}» format nümunəsinə göndərilsin? Test öz yerində qalır.`)) sampleMut.mutate(t.id);
                    }}
                  >
                    Formata göndər
                  </button>
                ) : null}
                {t.status === "ready" && t.n_flagged ? (
                  <button
                    type="button"
                    className={smallBtn}
                    disabled={recheckMut.isPending}
                    onClick={() => {
                      if (window.confirm(`${t.n_flagged} yoxlanmalı sual yenidən həll olunsun? Digər suallar və səhifələr olduğu kimi qalır.`)) recheckMut.mutate(t.id);
                    }}
                  >
                    Yoxlanmalıları yenidən həll et ({t.n_flagged})
                  </button>
                ) : null}
                {t.status === "ready" || t.status === "error" ? (
                  <button
                    type="button"
                    className={smallBtn}
                    onClick={() => {
                      if (window.confirm("Test yenidən emal olunsun? Mövcud suallar və düzəlişlər silinəcək.")) retryMut.mutate(t.id);
                    }}
                  >
                    Yenidən emal et
                  </button>
                ) : null}
                <button
                  type="button"
                  className="min-h-8 rounded-[10px] px-3 text-[13px] text-rose-600 hover:bg-rose-50"
                  onClick={() => {
                    if (window.confirm(`«${t.title}» silinsin? Banka yazılmış suallar bankda qalır.`)) delMut.mutate(t.id);
                  }}
                >
                  Sil
                </button>
              </div>
              {editId === t.id ? (
                <TestMetaEdit
                  test={t}
                  formats={formats}
                  onDone={async () => {
                    setEditId(null);
                    await refresh();
                  }}
                />
              ) : null}
              {openId === t.id ? <TestQuestions test={t} /> : null}
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}

function TestMetaEdit({ test, formats, onDone }: { test: AiBrainTest; formats: SetFormat[]; onDone: () => void }) {
  const [format, setFormat] = useState(test.format ?? "");
  const [grade, setGrade] = useState(test.grade_level ?? 1);
  const initial = test.subjects?.length ? test.subjects : [test.subject];
  const [subjects, setSubjects] = useState<string[]>(initial);
  const [err, setErr] = useState<string | null>(null);
  const fmt = formats.find((f) => f.slug === format);
  const grades = fmt?.grades.length ? fmt.grades : GRADES;
  const changed = subjects.join(",") !== initial.join(",");
  const saveMut = useMutation({
    mutationFn: async () => {
      await updateTest(test.id, { format: format || null, grade_level: grade, subjects });
      if (changed && test.n_questions && window.confirm("Fənlər dəyişdi. Sualların fənni yenidən təyin olunsun deyə test yenidən emal olunsun? Mövcud suallar və düzəlişlər silinəcək.")) {
        await retryTest(test.id);
      }
    },
    onSuccess: onDone,
    onError: (e: unknown) => setErr(getApiErrorMessage(e) || "Yadda saxlanmadı"),
  });
  return (
    <div className="mt-2 flex flex-wrap items-end gap-2 rounded-[10px] bg-[#f5f5f7] p-2.5">
      <div className="w-full">
        <SubjectChips value={subjects} sector={test.sector} onChange={setSubjects} />
      </div>
      <label className={examLabel}>
        İmtahan növü
        <select
          className={examInput}
          value={format}
          onChange={(e) => {
            setFormat(e.target.value);
            const f = formats.find((x) => x.slug === e.target.value);
            if (f && !f.grades.includes(grade)) setGrade(f.grades[0]);
          }}
        >
          <option value="">Digər / adi test</option>
          {formats.map((f) => (
            <option key={f.slug} value={f.slug}>{f.name}</option>
          ))}
        </select>
      </label>
      <label className={examLabel}>
        Sinif
        <select className={examInput} value={grade} onChange={(e) => setGrade(Number(e.target.value))}>
          {grades.map((g) => (
            <option key={g} value={g}>{g}</option>
          ))}
        </select>
      </label>
      <button type="button" className={examPrimaryBtn} disabled={saveMut.isPending} onClick={() => saveMut.mutate()}>
        {saveMut.isPending ? "Saxlanır…" : "Yadda saxla"}
      </button>
      {err ? <p className="w-full text-[12px] text-rose-600">{err}</p> : null}
    </div>
  );
}

const FILTERS: { id: "all" | TestQuestionStatus; label: string }[] = [
  { id: "all", label: "Hamısı" },
  { id: "flagged", label: "Yoxlanmalı" },
  { id: "draft", label: "Hazır" },
  { id: "approved", label: "Bankda" },
  { id: "duplicate", label: "Təkrar" },
  { id: "rejected", label: "Rədd edilib" },
];

function TestQuestions({ test }: { test: AiBrainTest }) {
  const qc = useQueryClient();
  const [filter, setFilter] = useState<"all" | TestQuestionStatus>("all");
  const [picked, setPicked] = useState<Set<number>>(new Set());
  const [msg, setMsg] = useState<string | null>(null);
  const qKey = ["ai-brain-test-questions", test.id];
  const questionsQ = useQuery({ queryKey: qKey, queryFn: () => listTestQuestions(test.id) });
  const testSubjects = test.subjects?.length ? test.subjects : [test.subject];
  const topicQs = useQueries({
    queries: testSubjects.map((subject) => ({
      queryKey: ["ai-brain-topic-options", test.sector, subject, test.grade_level],
      queryFn: () => listTopicOptions({ sector: test.sector, subject, grade_level: test.grade_level ?? 1 }),
    })),
  });
  const topicsOf = (subject: string | null) => topicQs[Math.max(0, testSubjects.indexOf(subject ?? test.subject))]?.data ?? [];

  const patchMut = useMutation({
    mutationFn: (v: { id: number; body: TestQuestionPatch }) => updateTestQuestion(v.id, v.body),
    onSuccess: (q) => {
      qc.setQueryData<AiBrainTestQuestion[]>(qKey, (old) => (old ?? []).map((x) => (x.id === q.id ? q : x)));
      qc.invalidateQueries({ queryKey: ["ai-brain-tests"] });
    },
    onError: (e: unknown) => setMsg(getApiErrorMessage(e) || "Yadda saxlanmadı"),
  });
  const commitMut = useMutation({
    mutationFn: (ids: number[]) => commitTestQuestions(test.id, ids),
    onSuccess: async (r) => {
      setMsg(`Banka yazıldı: ${r.created} sual${r.skipped.length ? ` · ötürüldü: ${r.skipped.slice(0, 4).join("; ")}` : ""}`);
      setPicked(new Set());
      await Promise.all([qc.invalidateQueries({ queryKey: qKey }), qc.invalidateQueries({ queryKey: ["ai-brain-tests"] })]);
    },
    onError: (e: unknown) => setMsg(getApiErrorMessage(e) || "Banka yazılmadı"),
  });

  const all = questionsQ.data ?? [];
  const counts = all.reduce<Record<string, number>>((m, q) => ({ ...m, [q.status]: (m[q.status] ?? 0) + 1 }), {});
  const visible = filter === "all" ? all : all.filter((q) => q.status === filter);
  const committable = (q: AiBrainTestQuestion) =>
    !q.bank_question_id && q.status !== "rejected" && q.status !== "duplicate";
  const chosen = all.filter((q) => picked.has(q.id) && committable(q));
  const patch = (id: number, body: TestQuestionPatch) => patchMut.mutate({ id, body });

  return (
    <div className="mt-3 space-y-3 rounded-[12px] bg-[#f5f5f7] p-3">
      <div className="flex flex-wrap items-center gap-1.5">
        {FILTERS.map((f) => (
          <button
            key={f.id}
            type="button"
            className={`rounded-full px-3 py-1 text-[12px] font-semibold ${filter === f.id ? "bg-[#1d1d1f] text-white" : "bg-white text-[#3a3a3c]"}`}
            onClick={() => setFilter(f.id)}
          >
            {f.label} {f.id === "all" ? all.length : counts[f.id] ?? 0}
          </button>
        ))}
        <span className="flex-1" />
        <button type="button" className={smallBtn} onClick={() => setPicked(new Set(all.filter((q) => q.status === "draft" && committable(q)).map((q) => q.id)))}>
          Hazırları seç
        </button>
        <button type="button" className={examPrimaryBtn} disabled={!chosen.length || commitMut.isPending} onClick={() => commitMut.mutate(chosen.map((q) => q.id))}>
          {commitMut.isPending ? "Yazılır…" : `Banka yaz (${chosen.length})`}
        </button>
      </div>
      {msg ? <p className="text-[13px] text-[#1d1d1f]">{msg}</p> : null}
      {questionsQ.isLoading ? <div className="h-16 animate-pulse rounded-xl bg-white" /> : null}

      <ul className="space-y-2">
        {visible.map((q) => {
          const st = TEST_QUESTION_STATUS[q.status];
          const correct = q.options?.correct_key;
          return (
            <li key={q.id} className="space-y-2 rounded-[10px] bg-white p-3">
              <div className="flex flex-wrap items-center gap-2 text-[12px]">
                <input
                  type="checkbox"
                  className="h-4 w-4"
                  checked={picked.has(q.id) && committable(q)}
                  disabled={!committable(q)}
                  onChange={() =>
                    setPicked((p) => {
                      const n = new Set(p);
                      if (n.has(q.id)) n.delete(q.id);
                      else n.add(q.id);
                      return n;
                    })
                  }
                  aria-label={`Sual ${q.order_no}`}
                />
                <span className="font-semibold text-[#1d1d1f]">#{q.order_no}</span>
                {testSubjects.length > 1 && q.subject ? (
                  <span className="rounded bg-[#e8e8ed] px-1.5 text-[#3a3a3c]">{subjectName(q.subject, test.sector)}</span>
                ) : null}
                <span className="text-[#6e6e73]">{QTYPE_LABELS[q.qtype]}</span>
                <span className={`rounded-full px-2 py-0.5 font-semibold ${st.cls}`}>{st.label}</span>
                {q.difficulty != null ? (
                  <span className={`rounded-md px-1.5 py-0.5 font-semibold ${difficultyTone(q.difficulty).cls}`}>
                    {Math.round(q.difficulty)} · {difficultyTone(q.difficulty).label}
                  </span>
                ) : null}
                {q.bloom ? <span className="text-[#6e6e73]">Bloom: {BLOOM_LABELS[q.bloom - 1]}</span> : null}
                {q.flag_reason ? <span className="text-rose-600">{q.flag_reason}</span> : null}
              </div>
              <p className="whitespace-pre-wrap text-[14px] text-[#1d1d1f]">{q.stem}</p>

              {q.qtype === "mcq" ? (
                <div className="grid gap-1 sm:grid-cols-2">
                  {(q.options?.choices ?? []).map((c) => (
                    <button
                      key={c.key}
                      type="button"
                      disabled={!!q.bank_question_id}
                      onClick={() => patch(q.id, { correct_key: c.key })}
                      className={`rounded-md px-2 py-1 text-left text-[13px] ring-1 ${
                        correct === c.key ? "bg-emerald-50 font-semibold text-emerald-800 ring-emerald-300" : "ring-slate-200 hover:bg-slate-50"
                      }`}
                      title="Düzgün cavab kimi seç"
                    >
                      {c.key}) {c.text}
                      {correct === c.key ? " ✓" : ""}
                      {correct !== c.key && (q.answer_1 === c.key || q.answer_2 === c.key) ? (
                        <span className="ml-1 text-[11px] font-normal text-[#6e6e73]">(AI {q.answer_1 === c.key && q.answer_2 === c.key ? "1, 2" : q.answer_1 === c.key ? "1" : "2"})</span>
                      ) : null}
                    </button>
                  ))}
                </div>
              ) : q.qtype === "tf" ? (
                <div className="flex gap-2">
                  {(["T", "F"] as const).map((k) => (
                    <button
                      key={k}
                      type="button"
                      disabled={!!q.bank_question_id}
                      onClick={() => patch(q.id, { correct_key: k })}
                      className={`rounded-md px-3 py-1 text-[13px] ring-1 ${correct === k ? "bg-emerald-50 font-semibold text-emerald-800 ring-emerald-300" : "ring-slate-200"}`}
                    >
                      {k === "T" ? "Doğru" : "Yanlış"}
                    </button>
                  ))}
                </div>
              ) : q.qtype === "grid_in" ? (
                <label className="flex items-center gap-2 text-[13px]">
                  Cavab:
                  <input
                    key={correct ?? ""}
                    defaultValue={correct ?? ""}
                    disabled={!!q.bank_question_id}
                    className="min-h-8 w-28 rounded-[8px] px-2 ring-1 ring-slate-200"
                    onBlur={(e) => e.target.value.trim() !== (correct ?? "") && patch(q.id, { correct_key: e.target.value.trim() || null })}
                  />
                  <span className="text-[12px] text-[#6e6e73]">AI: {q.answer_1 ?? "—"} / {q.answer_2 ?? "—"}</span>
                </label>
              ) : (
                <p className="text-[13px] text-[#3a3a3c]">Nümunə cavab: {q.answer_1 || "—"}</p>
              )}

              {q.explanation ? (
                <details className="text-[13px] text-[#3a3a3c]">
                  <summary className="cursor-pointer text-[12px] font-semibold text-[#007aff]">İzah</summary>
                  <p className="mt-1 whitespace-pre-wrap">{q.explanation}</p>
                </details>
              ) : null}

              <div className="flex flex-wrap items-center gap-2">
                <select
                  className="min-h-8 max-w-full flex-1 rounded-[10px] bg-[#e8e8ed] px-2 text-[13px]"
                  value={q.topic_id ?? ""}
                  disabled={!!q.bank_question_id}
                  onChange={(e) => patch(q.id, { topic_id: e.target.value ? Number(e.target.value) : null })}
                  aria-label="Mövzu"
                >
                  <option value="">{topicsOf(q.subject).length ? "Mövzu seçilməyib" : "Bu sinif və fənn üzrə dərslik mövzusu yoxdur"}</option>
                  {topicsOf(q.subject).map((t) => (
                    <option key={t.id} value={t.id}>{t.label}</option>
                  ))}
                </select>
                {!q.bank_question_id ? (
                  q.status === "rejected" || q.status === "duplicate" ? (
                    <button type="button" className={smallBtn} onClick={() => patch(q.id, { status: "draft" })}>
                      Bərpa et
                    </button>
                  ) : (
                    <button type="button" className="min-h-8 rounded-[10px] px-3 text-[13px] text-rose-600 hover:bg-rose-50" onClick={() => patch(q.id, { status: "rejected" })}>
                      Rədd et
                    </button>
                  )
                ) : null}
              </div>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
