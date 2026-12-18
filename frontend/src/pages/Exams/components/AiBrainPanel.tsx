import { useMemo, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  deleteAiBrainMaterial,
  listAiBrainMaterials,
  uploadAiBrainMaterial,
  type AiBrainMaterial,
} from "../../../api/aiBrain";
import { getApiErrorMessage } from "../../../api/answerSheets";
import { AI_BRAIN_KINDS, type AiBrainExamKind } from "../aiBrainKinds";
import { examInput, examLabel, examPrimaryBtn, examSecondaryBtn } from "./examUiTokens";

const ACCEPT =
  ".pdf,.docx,.doc,.xlsx,.xls,.png,.jpg,.jpeg,.webp,.gif,application/pdf,image/*";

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
  const [activeKind, setActiveKind] = useState<AiBrainExamKind | null>(null);
  const [title, setTitle] = useState("");
  const [grade, setGrade] = useState<number | "">("");
  const [subject, setSubject] = useState("");
  const [materialDate, setMaterialDate] = useState("");
  const [notes, setNotes] = useState("");
  const [err, setErr] = useState<string | null>(null);

  const def = useMemo(
    () => AI_BRAIN_KINDS.find((k) => k.id === activeKind) ?? null,
    [activeKind],
  );

  const listQ = useQuery({
    queryKey: ["ai-brain-materials", activeKind],
    queryFn: () => listAiBrainMaterials(activeKind ?? undefined),
    enabled: activeKind != null,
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

  return (
    <div className="space-y-4">
      <div>
        <h2 className="text-lg font-semibold text-slate-900">AI Beyni</h2>
        <p className="mt-1 text-sm text-slate-500">
          İmtahan növünü seçin, material yükləyin. Hər növün bilik bazası ayrı saxlanır.
        </p>
      </div>

      <div className="grid gap-2 sm:grid-cols-2">
        {AI_BRAIN_KINDS.map((k) => {
          const on = activeKind === k.id;
          return (
            <button
              key={k.id}
              type="button"
              onClick={() => {
                setActiveKind(k.id);
                setGrade("");
                setErr(null);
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

      {def ? (
        <div className="space-y-4 rounded-[14px] bg-white p-4 shadow-sm ring-1 ring-slate-200/70">
          <div>
            <p className="text-[11px] font-semibold uppercase tracking-wide text-emerald-700">
              {def.badge} · materiallar
            </p>
            <p className="mt-0.5 text-[15px] font-semibold text-[#1d1d1f]">{def.label}</p>
            <p className="mt-0.5 text-[12px] text-[#6e6e73]">{def.summary}</p>
          </div>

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
            accept={ACCEPT}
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
            <span className="text-[12px] text-[#6e6e73]">PDF, DOCX, DOC, XLSX, şəkil · max 40 MB</span>
          </div>
          {err ? <p className="text-[13px] text-red-600">{err}</p> : null}

          <div className="space-y-2 border-t border-slate-100 pt-3">
            <p className="text-[12px] font-semibold uppercase tracking-wide text-slate-500">
              Yüklənmiş ({listQ.data?.length ?? 0})
            </p>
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
                    <div className="flex shrink-0 items-center gap-2">
                      <span
                        className={`rounded-full px-2 py-0.5 text-[11px] font-semibold ${statusClass(row.status)}`}
                      >
                        {statusLabel(row.status)}
                      </span>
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
        </div>
      ) : (
        <p className="rounded-[14px] bg-[#f2f2f7]/80 px-4 py-6 text-center text-sm text-slate-500">
          Material yükləmək üçün yuxarıdan imtahan növünü seçin.
        </p>
      )}
    </div>
  );
}
