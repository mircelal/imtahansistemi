import { useMemo, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  createAiBrainTopic,
  deleteAiBrainMaterial,
  deleteAiBrainTopic,
  importAiBrainTopics,
  listAiBrainMaterials,
  listAiBrainTopics,
  processAiBrainMaterial,
  processPendingAiBrainMaterials,
  uploadAiBrainMaterial,
  type AiBrainMaterial,
  type AiBrainTopic,
} from "../../../api/aiBrain";
import { getApiErrorMessage } from "../../../api/answerSheets";
import { AI_BRAIN_KINDS, type AiBrainExamKind } from "../aiBrainKinds";
import AiBrainBooksPanel from "./AiBrainBooksPanel";
import AiBrainSetsPanel from "./AiBrainSetsPanel";
import AiBrainTestsPanel from "./AiBrainTestsPanel";
import { examInput, examLabel, examPrimaryBtn, examSecondaryBtn } from "./examUiTokens";

const ACCEPT_MATERIAL =
  ".pdf,.docx,.doc,.xlsx,.xls,.png,.jpg,.jpeg,.webp,.gif,application/pdf,image/*";
const ACCEPT_TOPICS = ".xlsx,.xls,.pdf,.docx,application/pdf";

function statusLabel(status: string): string {
  switch (status) {
    case "ready":
      return "Hazır";
    case "processing":
      return "Emal olunur";
    case "error":
      return "Xəta";
    default:
      return "Gözləyir";
  }
}

function statusClass(status: string): string {
  switch (status) {
    case "ready":
      return "bg-emerald-100 text-emerald-800";
    case "processing":
      return "bg-sky-100 text-sky-800";
    case "error":
      return "bg-rose-100 text-rose-800";
    default:
      return "bg-amber-100 text-amber-900";
  }
}

export default function AiBrainPanel() {
  const qc = useQueryClient();
  const fileRef = useRef<HTMLInputElement>(null);
  const topicImportRef = useRef<HTMLInputElement>(null);
  const [mode, setMode] = useState<"books" | "tests" | "sets" | "kinds">("sets");
  const [activeKind, setActiveKind] = useState<AiBrainExamKind | null>(null);
  const [section, setSection] = useState<"materials" | "topics">("materials");
  const [title, setTitle] = useState("");
  const [grade, setGrade] = useState<number | "">("");
  const [subject, setSubject] = useState("");
  const [materialDate, setMaterialDate] = useState("");
  const [notes, setNotes] = useState("");
  const [topicGrade, setTopicGrade] = useState<number | "">("");
  const [topicSubject, setTopicSubject] = useState("");
  const [topicTitle, setTopicTitle] = useState("");
  const [subtopic, setSubtopic] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const [importMsg, setImportMsg] = useState<string | null>(null);

  const def = useMemo(
    () => AI_BRAIN_KINDS.find((k) => k.id === activeKind) ?? null,
    [activeKind],
  );

  const listQ = useQuery({
    queryKey: ["ai-brain-materials", activeKind],
    queryFn: () => listAiBrainMaterials(activeKind ?? undefined),
    enabled: activeKind != null && section === "materials",
  });

  const topicsQ = useQuery({
    queryKey: ["ai-brain-topics", activeKind],
    queryFn: () => listAiBrainTopics(activeKind!),
    enabled: activeKind != null && section === "topics",
  });

  const uploadMut = useMutation({
    mutationFn: (file: File) => {
      if (!activeKind) throw new Error("İmtahan növü seçin");
      return uploadAiBrainMaterial({
        file,
        exam_kind: activeKind,
        title: title.trim() || undefined,
        grade_level: grade === "" ? null : Number(grade),
        subject_name: subject.trim() || undefined,
        material_date: materialDate.trim() || undefined,
        notes: notes.trim() || undefined,
      });
    },
    onSuccess: async () => {
      setErr(null);
      setTitle("");
      setNotes("");
      await qc.invalidateQueries({ queryKey: ["ai-brain-materials", activeKind] });
    },
    onError: (e: unknown) => setErr(getApiErrorMessage(e) || "Yüklənmədi"),
  });

  const delMut = useMutation({
    mutationFn: (id: number) => deleteAiBrainMaterial(id),
    onSuccess: async () => {
      await qc.invalidateQueries({ queryKey: ["ai-brain-materials", activeKind] });
    },
    onError: (e: unknown) => setErr(getApiErrorMessage(e) || "Silinmədi"),
  });

  const processMut = useMutation({
    mutationFn: (id: number) => processAiBrainMaterial(id),
    onSuccess: async () => {
      setErr(null);
      await qc.invalidateQueries({ queryKey: ["ai-brain-materials", activeKind] });
    },
    onError: (e: unknown) => setErr(getApiErrorMessage(e) || "Emal alınmadı"),
  });

  const processAllMut = useMutation({
    mutationFn: () => processPendingAiBrainMaterials(activeKind ?? undefined),
    onSuccess: async () => {
      setErr(null);
      await qc.invalidateQueries({ queryKey: ["ai-brain-materials", activeKind] });
    },
    onError: (e: unknown) => setErr(getApiErrorMessage(e) || "Toplu emal alınmadı"),
  });

  const addTopicMut = useMutation({
    mutationFn: () => {
      if (!activeKind) throw new Error("İmtahan növü seçin");
      return createAiBrainTopic({
        exam_kind: activeKind,
        grade_level: topicGrade === "" ? null : Number(topicGrade),
        subject_name: topicSubject.trim() || "Ümumi",
        topic_title: topicTitle.trim(),
        subtopic_title: subtopic.trim() || null,
      });
    },
    onSuccess: async () => {
      setErr(null);
      setTopicTitle("");
      setSubtopic("");
      await qc.invalidateQueries({ queryKey: ["ai-brain-topics", activeKind] });
    },
    onError: (e: unknown) => setErr(getApiErrorMessage(e) || "Əlavə olunmadı"),
  });

  const importTopicMut = useMutation({
    mutationFn: (file: File) => {
      if (!activeKind) throw new Error("İmtahan növü seçin");
      return importAiBrainTopics(activeKind, file);
    },
    onSuccess: async (r) => {
      setErr(null);
      setImportMsg(r.message || `${r.imported} mövzu əlavə olundu`);
      await qc.invalidateQueries({ queryKey: ["ai-brain-topics", activeKind] });
    },
    onError: (e: unknown) => setErr(getApiErrorMessage(e) || "İdxal alınmadı"),
  });

  const delTopicMut = useMutation({
    mutationFn: (id: number) => deleteAiBrainTopic(id),
    onSuccess: async () => {
      await qc.invalidateQueries({ queryKey: ["ai-brain-topics", activeKind] });
    },
    onError: (e: unknown) => setErr(getApiErrorMessage(e) || "Silinmədi"),
  });

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold text-slate-900">AI Beyni</h2>
          <p className="mt-1 text-sm text-slate-500">
            {mode === "books"
              ? "Rəsmi dərsliklər — bölmə, fənn və sinif üzrə bilik bazası."
              : mode === "tests"
                ? "Köhnə testlər — suallara bölünür, AI iki dəfə həll edir, mövzu və çətinlik təyin olunur."
                : mode === "sets"
                  ? "Formata uyğun sual dəsti — hər nömrə öz tipində, izahla və iki müstəqil həllə yoxlanaraq."
                  : "İmtahan növünü seçin — material və mövzular ayrı saxlanır."}
          </p>
        </div>
        <div className="flex rounded-[10px] bg-[#e8e8ed] p-1">
          {(["books", "tests", "sets", "kinds"] as const).map((m) => (
            <button
              key={m}
              type="button"
              className={`rounded-[8px] px-3 py-1.5 text-[12px] font-semibold ${
                mode === m ? "bg-white text-[#1d1d1f] shadow-sm" : "text-[#6e6e73]"
              }`}
              onClick={() => setMode(m)}
            >
              {m === "books" ? "Dərsliklər" : m === "tests" ? "Köhnə testlər" : m === "sets" ? "Sual yarat" : "İmtahan materialları"}
            </button>
          ))}
        </div>
      </div>

      {mode === "books" ? <AiBrainBooksPanel /> : null}
      {mode === "tests" ? <AiBrainTestsPanel /> : null}
      {mode === "sets" ? <AiBrainSetsPanel /> : null}

      <div className={mode !== "kinds" ? "hidden" : "grid gap-2 sm:grid-cols-2"}>
        {AI_BRAIN_KINDS.map((k) => {
          const on = activeKind === k.id;
          return (
            <button
              key={k.id}
              type="button"
              onClick={() => {
                setActiveKind(k.id);
                setGrade("");
                setTopicGrade("");
                setErr(null);
                setImportMsg(null);
              }}
              className={`flex min-h-11 items-center justify-between gap-3 rounded-[12px] px-3 py-2.5 text-left ring-1 transition ${
                on ? "bg-white ring-[#007aff]/40" : "bg-[#f2f2f7] ring-transparent hover:bg-white"
              }`}
            >
              <span className="text-[15px] font-medium text-[#1d1d1f]">{k.label}</span>
              <span className="rounded-full bg-[#e8e8ed] px-2 py-0.5 text-[11px] font-semibold text-[#6e6e73]">
                {k.badge}
              </span>
            </button>
          );
        })}
      </div>

      {def && mode === "kinds" ? (
        <div className="space-y-4 rounded-[14px] bg-white p-4 shadow-sm ring-1 ring-slate-200/70">
          <div>
            <p className="text-[11px] font-semibold uppercase tracking-wide text-emerald-700">
              {def.badge}
            </p>
            <p className="mt-0.5 text-[15px] font-semibold text-[#1d1d1f]">{def.label}</p>
            <p className="mt-0.5 text-[12px] text-[#6e6e73]">{def.summary}</p>
          </div>

          <div className="flex rounded-[10px] bg-[#e8e8ed] p-1">
            <button
              type="button"
              className={`flex-1 rounded-[8px] py-1.5 text-[12px] font-semibold ${
                section === "materials" ? "bg-white text-[#1d1d1f] shadow-sm" : "text-[#6e6e73]"
              }`}
              onClick={() => {
                setSection("materials");
                setErr(null);
              }}
            >
              Materiallar
            </button>
            <button
              type="button"
              className={`flex-1 rounded-[8px] py-1.5 text-[12px] font-semibold ${
                section === "topics" ? "bg-white text-[#1d1d1f] shadow-sm" : "text-[#6e6e73]"
              }`}
              onClick={() => {
                setSection("topics");
                setErr(null);
              }}
            >
              Mövzular
            </button>
          </div>

          {section === "materials" ? (
            <>
              <div className="grid gap-3 sm:grid-cols-2">
                <label className={examLabel}>
                  Başlıq
                  <input
                    className={examInput}
                    value={title}
                    onChange={(e) => setTitle(e.target.value)}
                    placeholder="Məs. 2024 nümunə test"
                  />
                </label>
                <label className={examLabel}>
                  Sinif
                  <select
                    className={examInput}
                    value={grade === "" ? "" : String(grade)}
                    onChange={(e) => setGrade(e.target.value ? Number(e.target.value) : "")}
                  >
                    <option value="">—</option>
                    {def.allGrades.map((g) => (
                      <option key={g} value={g}>
                        {g}-ci sinif
                      </option>
                    ))}
                  </select>
                </label>
                <label className={examLabel}>
                  Fənn
                  <input
                    className={examInput}
                    value={subject}
                    onChange={(e) => setSubject(e.target.value)}
                    placeholder="Riyaziyyat"
                  />
                </label>
                <label className={examLabel}>
                  Tarix / il
                  <input
                    className={examInput}
                    value={materialDate}
                    onChange={(e) => setMaterialDate(e.target.value)}
                    placeholder="2024"
                  />
                </label>
              </div>
              <label className={examLabel}>
                Qeyd
                <textarea
                  className={`${examInput} min-h-[72px]`}
                  value={notes}
                  onChange={(e) => setNotes(e.target.value)}
                  placeholder="İstəyə bağlı"
                />
              </label>

              <input
                ref={fileRef}
                type="file"
                accept={ACCEPT_MATERIAL}
                className="hidden"
                onChange={(e) => {
                  const f = e.target.files?.[0];
                  e.target.value = "";
                  if (f) uploadMut.mutate(f);
                }}
              />
              <div className="flex flex-wrap items-center gap-3">
                <button
                  type="button"
                  className={examPrimaryBtn}
                  disabled={uploadMut.isPending}
                  onClick={() => fileRef.current?.click()}
                >
                  {uploadMut.isPending ? "Yüklənir…" : "Material yüklə"}
                </button>
                <span className="text-[12px] text-[#6e6e73]">PDF, DOCX, XLSX, şəkil · max 40 MB</span>
              </div>
              {err ? <p className="text-[13px] text-red-600">{err}</p> : null}

              <div className="space-y-2 border-t border-slate-100 pt-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <p className="text-[12px] font-semibold uppercase tracking-wide text-slate-500">
                    Yüklənmiş ({listQ.data?.length ?? 0})
                  </p>
                  <button
                    type="button"
                    className={examSecondaryBtn}
                    disabled={processAllMut.isPending || !activeKind}
                    onClick={() => processAllMut.mutate()}
                  >
                    {processAllMut.isPending ? "Emal…" : "Gözləyənləri emal et"}
                  </button>
                </div>
                {listQ.isLoading ? (
                  <p className="text-sm text-slate-500">Yüklənir…</p>
                ) : listQ.isError ? (
                  <p className="text-sm text-red-600">{getApiErrorMessage(listQ.error)}</p>
                ) : (listQ.data ?? []).length === 0 ? (
                  <p className="text-sm text-slate-500">Hələ material yoxdur.</p>
                ) : (
                  <ul className="space-y-2">
                    {(listQ.data ?? []).map((row: AiBrainMaterial) => (
                      <li
                        key={row.id}
                        className="flex flex-wrap items-start justify-between gap-2 rounded-[12px] bg-[#f2f2f7]/80 px-3 py-2.5"
                      >
                        <div className="min-w-0">
                          <p className="truncate text-[14px] font-semibold text-[#1d1d1f]">{row.title}</p>
                          <p className="mt-0.5 truncate text-[12px] text-[#6e6e73]">
                            {row.original_filename}
                            {row.grade_level != null ? ` · ${row.grade_level}-ci` : ""}
                            {row.subject_name ? ` · ${row.subject_name}` : ""}
                            {row.material_date ? ` · ${row.material_date}` : ""}
                          </p>
                          {row.status_message ? (
                            <p className="mt-0.5 text-[11px] text-[#8e8e93]">{row.status_message}</p>
                          ) : null}
                        </div>
                        <div className="flex shrink-0 flex-wrap items-center gap-2">
                          <span
                            className={`rounded-full px-2 py-0.5 text-[11px] font-semibold ${statusClass(row.status)}`}
                          >
                            {statusLabel(row.status)}
                            {row.chunk_count > 0 ? ` · ${row.chunk_count}` : ""}
                          </span>
                          {row.status !== "ready" && row.status !== "processing" ? (
                            <button
                              type="button"
                              className={examSecondaryBtn}
                              disabled={processMut.isPending}
                              onClick={() => processMut.mutate(row.id)}
                            >
                              Emal et
                            </button>
                          ) : null}
                          {row.status === "ready" ? (
                            <button
                              type="button"
                              className={examSecondaryBtn}
                              disabled={processMut.isPending}
                              onClick={() => processMut.mutate(row.id)}
                              title="Yenidən emal"
                            >
                              Yenilə
                            </button>
                          ) : null}
                          <button
                            type="button"
                            className={examSecondaryBtn}
                            disabled={delMut.isPending}
                            onClick={() => {
                              if (window.confirm(`«${row.title}» silinsin?`)) delMut.mutate(row.id);
                            }}
                          >
                            Sil
                          </button>
                        </div>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            </>
          ) : (
            <>
              <p className="text-[12px] text-[#6e6e73]">
                Sinif → Fənn → Mövzu → Alt mövzu. Excel sütunları: Sinif, Fənn, Mövzu, Alt mövzu. PDF/Word:
                sətirlər və ya «|» ilə ayrılmış cədvəl.
              </p>
              <div className="grid gap-3 sm:grid-cols-2">
                <label className={examLabel}>
                  Sinif
                  <select
                    className={examInput}
                    value={topicGrade === "" ? "" : String(topicGrade)}
                    onChange={(e) => setTopicGrade(e.target.value ? Number(e.target.value) : "")}
                  >
                    <option value="">—</option>
                    {def.allGrades.map((g) => (
                      <option key={g} value={g}>
                        {g}-ci sinif
                      </option>
                    ))}
                  </select>
                </label>
                <label className={examLabel}>
                  Fənn
                  <input
                    className={examInput}
                    value={topicSubject}
                    onChange={(e) => setTopicSubject(e.target.value)}
                    placeholder="Riyaziyyat"
                  />
                </label>
                <label className={examLabel}>
                  Mövzu
                  <input
                    className={examInput}
                    value={topicTitle}
                    onChange={(e) => setTopicTitle(e.target.value)}
                    placeholder="Kvadrat tənliklər"
                  />
                </label>
                <label className={examLabel}>
                  Alt mövzu
                  <input
                    className={examInput}
                    value={subtopic}
                    onChange={(e) => setSubtopic(e.target.value)}
                    placeholder="İstəyə bağlı"
                  />
                </label>
              </div>
              <div className="flex flex-wrap items-center gap-3">
                <button
                  type="button"
                  className={examPrimaryBtn}
                  disabled={addTopicMut.isPending || !topicTitle.trim()}
                  onClick={() => addTopicMut.mutate()}
                >
                  {addTopicMut.isPending ? "Əlavə edilir…" : "Mövzu əlavə et"}
                </button>
                <input
                  ref={topicImportRef}
                  type="file"
                  accept={ACCEPT_TOPICS}
                  className="hidden"
                  onChange={(e) => {
                    const f = e.target.files?.[0];
                    e.target.value = "";
                    if (f) importTopicMut.mutate(f);
                  }}
                />
                <button
                  type="button"
                  className={examSecondaryBtn}
                  disabled={importTopicMut.isPending}
                  onClick={() => topicImportRef.current?.click()}
                >
                  {importTopicMut.isPending ? "İdxal…" : "Excel / PDF / Word idxal"}
                </button>
              </div>
              {err ? <p className="text-[13px] text-red-600">{err}</p> : null}
              {importMsg ? <p className="text-[13px] text-emerald-700">{importMsg}</p> : null}

              <div className="space-y-2 border-t border-slate-100 pt-3">
                <p className="text-[12px] font-semibold uppercase tracking-wide text-slate-500">
                  Mövzular ({topicsQ.data?.length ?? 0})
                </p>
                {topicsQ.isLoading ? (
                  <p className="text-sm text-slate-500">Yüklənir…</p>
                ) : topicsQ.isError ? (
                  <p className="text-sm text-red-600">{getApiErrorMessage(topicsQ.error)}</p>
                ) : (topicsQ.data ?? []).length === 0 ? (
                  <p className="text-sm text-slate-500">Hələ mövzu yoxdur.</p>
                ) : (
                  <ul className="space-y-2">
                    {(topicsQ.data ?? []).map((row: AiBrainTopic) => (
                      <li
                        key={row.id}
                        className="flex flex-wrap items-start justify-between gap-2 rounded-[12px] bg-[#f2f2f7]/80 px-3 py-2.5"
                      >
                        <div className="min-w-0">
                          <p className="text-[14px] font-semibold text-[#1d1d1f]">
                            {row.topic_title}
                            {row.subtopic_title ? (
                              <span className="font-normal text-[#6e6e73]"> → {row.subtopic_title}</span>
                            ) : null}
                          </p>
                          <p className="mt-0.5 text-[12px] text-[#6e6e73]">
                            {row.grade_level != null ? `${row.grade_level}-ci · ` : ""}
                            {row.subject_name}
                            {row.source ? ` · ${row.source}` : ""}
                          </p>
                        </div>
                        <button
                          type="button"
                          className={examSecondaryBtn}
                          disabled={delTopicMut.isPending}
                          onClick={() => {
                            if (window.confirm(`«${row.topic_title}» silinsin?`)) delTopicMut.mutate(row.id);
                          }}
                        >
                          Sil
                        </button>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            </>
          )}
        </div>
      ) : mode === "kinds" ? (
        <p className="rounded-[14px] bg-[#f2f2f7]/80 px-4 py-6 text-center text-sm text-slate-500">
          Başlamaq üçün yuxarıdan imtahan növünü seçin.
        </p>
      ) : null}
    </div>
  );
}
