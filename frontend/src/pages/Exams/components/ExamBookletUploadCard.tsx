import { useEffect, useRef, useState, type DragEvent } from "react";
import { getApiErrorMessage } from "../../../api/answerSheets";
import {
  deleteExternalBooklet,
  downloadExternalBooklet,
  fetchExternalBookletBlob,
  uploadExternalBooklet,
} from "../../../api/exams";

type Props = {
  examId: number;
  uploaded: boolean;
  hint?: string;
  onChanged: () => void | Promise<void>;
};

type FileMeta = { name: string; bytes: number };

const MAX_BYTES = 40 * 1024 * 1024;

function metaKey(examId: number) {
  return `bilik-booklet-${examId}`;
}

function readMeta(examId: number): FileMeta | null {
  try {
    const raw = sessionStorage.getItem(metaKey(examId));
    if (!raw) return null;
    const parsed = JSON.parse(raw) as FileMeta;
    if (!parsed?.name) return null;
    return parsed;
  } catch {
    return null;
  }
}

function writeMeta(examId: number, meta: FileMeta) {
  sessionStorage.setItem(metaKey(examId), JSON.stringify(meta));
}

function clearMeta(examId: number) {
  sessionStorage.removeItem(metaKey(examId));
}

function formatBytes(n: number) {
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${Math.max(1, Math.round(n / 1024))} KB`;
  const mb = n / (1024 * 1024);
  return `${mb >= 10 ? Math.round(mb) : mb.toFixed(1)} MB`;
}

function isPdf(file: File) {
  return file.type === "application/pdf" || file.name.toLowerCase().endsWith(".pdf");
}

function PdfMark() {
  return (
    <span
      className="grid h-12 w-12 shrink-0 place-items-center rounded-[14px] bg-gradient-to-b from-[#ff6b63] to-[#ff3b30] text-[11px] font-bold tracking-[0.06em] text-white shadow-[0_8px_18px_rgba(255,59,48,0.32)]"
      aria-hidden
    >
      PDF
    </span>
  );
}

export default function ExamBookletUploadCard({
  examId,
  uploaded,
  hint = "PDF-i buraya atın və ya seçin.",
  onChanged,
}: Props) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [meta, setMeta] = useState<FileMeta | null>(() => (uploaded ? readMeta(examId) : null));
  const [dragging, setDragging] = useState(false);
  const [uploading, setUploading] = useState<{ name: string; pct: number } | null>(null);
  const [busy, setBusy] = useState<"preview" | "delete" | "download" | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [hasFile, setHasFile] = useState(uploaded);
  const [previewOpen, setPreviewOpen] = useState(false);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const previewUrlRef = useRef<string | null>(null);

  function replacePreviewUrl(next: string | null) {
    if (previewUrlRef.current && previewUrlRef.current !== next) {
      URL.revokeObjectURL(previewUrlRef.current);
    }
    previewUrlRef.current = next;
    setPreviewUrl(next);
  }

  useEffect(() => {
    setHasFile(uploaded);
    if (!uploaded) {
      clearMeta(examId);
      setMeta(null);
      setPreviewOpen(false);
      replacePreviewUrl(null);
      return;
    }
    setMeta(readMeta(examId));
  }, [uploaded, examId]);

  useEffect(() => {
    return () => {
      if (previewUrlRef.current) URL.revokeObjectURL(previewUrlRef.current);
    };
  }, []);

  useEffect(() => {
    if (!previewOpen) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setPreviewOpen(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [previewOpen]);

  function openPicker() {
    inputRef.current?.click();
  }

  async function acceptFile(file: File) {
    if (uploading) return;
    setError(null);
    setConfirmDelete(false);
    if (!isPdf(file)) {
      setError("Yalnız PDF qəbul olunur.");
      return;
    }
    if (file.size > MAX_BYTES) {
      setError("PDF 40 MB-dan böyük ola bilməz.");
      return;
    }
    const reopen = previewOpen;
    setUploading({ name: file.name, pct: 0 });
    try {
      const res = await uploadExternalBooklet(examId, file, (pct) => {
        setUploading({ name: file.name, pct });
      });
      const next = { name: file.name, bytes: res.bytes || file.size };
      writeMeta(examId, next);
      setMeta(next);
      setHasFile(true);
      replacePreviewUrl(null);
      await onChanged();
      if (reopen) {
        setPreviewOpen(true);
        void loadPreview(true);
      }
    } catch (err) {
      setError(getApiErrorMessage(err));
    } finally {
      setUploading(null);
      setDragging(false);
    }
  }

  async function loadPreview(force = false) {
    if (previewUrlRef.current && !force) {
      setPreviewOpen(true);
      return;
    }
    setBusy("preview");
    setError(null);
    setPreviewOpen(true);
    try {
      const blob = await fetchExternalBookletBlob(examId);
      replacePreviewUrl(URL.createObjectURL(blob));
    } catch (err) {
      setPreviewOpen(false);
      setError(getApiErrorMessage(err));
    } finally {
      setBusy(null);
    }
  }

  async function removeFile() {
    setBusy("delete");
    setError(null);
    try {
      await deleteExternalBooklet(examId);
      clearMeta(examId);
      setMeta(null);
      setHasFile(false);
      setConfirmDelete(false);
      setPreviewOpen(false);
      replacePreviewUrl(null);
      await onChanged();
    } catch (err) {
      setError(getApiErrorMessage(err));
    } finally {
      setBusy(null);
    }
  }

  const displayName = uploading?.name || meta?.name || "Sual kitabçası.pdf";
  const ready = hasFile && !uploading;

  function onDragOver(e: DragEvent) {
    e.preventDefault();
    if (uploading) return;
    e.dataTransfer.dropEffect = "copy";
    setDragging(true);
  }

  function onDragLeave(e: DragEvent) {
    if (e.currentTarget.contains(e.relatedTarget as Node)) return;
    setDragging(false);
  }

  function onDrop(e: DragEvent) {
    e.preventDefault();
    setDragging(false);
    const file = e.dataTransfer.files?.[0];
    if (file) void acceptFile(file);
  }

  return (
    <section aria-label="Sual kitabçası">
      <p className="px-1 pb-2 text-[13px] font-medium text-[#6e6e73]">Sual kitabçası</p>
      <div
        className={`overflow-hidden rounded-[22px] bg-white shadow-[0_1px_1px_rgba(0,0,0,0.04),0_10px_28px_rgba(0,0,0,0.05)] ring-1 transition ${
          dragging ? "ring-2 ring-[#007aff]" : "ring-black/[0.06]"
        }`}
        onDragOver={onDragOver}
        onDragLeave={onDragLeave}
        onDrop={onDrop}
      >
        <input
          ref={inputRef}
          type="file"
          accept="application/pdf,.pdf"
          className="sr-only"
          onChange={(e) => {
            const file = e.target.files?.[0];
            e.target.value = "";
            if (file) void acceptFile(file);
          }}
        />

        {!ready ? (
          <button
            type="button"
            onClick={openPicker}
            disabled={Boolean(uploading)}
            className={`flex w-full items-center gap-4 px-4 py-5 text-left transition sm:px-5 ${
              dragging ? "bg-[#007aff]/[0.07]" : "bg-[#f5f5f7] hover:bg-[#eeeef2]"
            } disabled:cursor-default`}
          >
            <PdfMark />
            <span className="min-w-0 flex-1">
              <span className="block truncate text-[17px] font-semibold tracking-tight text-[#1d1d1f]">
                {uploading ? uploading.name : dragging ? "Buraxın" : "Kitabçanı buraya atın"}
              </span>
              <span className="mt-0.5 block text-[13px] text-[#6e6e73]">
                {uploading ? `Yüklənir · ${uploading.pct}%` : hint}
              </span>
              {uploading ? (
                <span className="mt-2.5 block h-1 overflow-hidden rounded-full bg-black/10">
                  <span
                    className="block h-full rounded-full bg-[#007aff] transition-[width] duration-150"
                    style={{ width: `${uploading.pct}%` }}
                  />
                </span>
              ) : null}
            </span>
            {!uploading ? (
              <span className="hidden shrink-0 rounded-full bg-[#007aff] px-4 py-2 text-[14px] font-semibold text-white sm:inline-flex">
                Seçin
              </span>
            ) : null}
          </button>
        ) : (
          <div className="px-4 py-4 sm:px-5">
            <div className="flex items-center gap-3">
              <PdfMark />
              <div className="min-w-0 flex-1">
                <p className="truncate text-[16px] font-semibold tracking-tight text-[#1d1d1f]">
                  {displayName}
                </p>
                <p className="mt-0.5 text-[13px] text-[#6e6e73]">
                  {meta?.bytes ? `${formatBytes(meta.bytes)} · ` : ""}
                  Hazırdır
                </p>
              </div>
              <button
                type="button"
                className="inline-flex min-h-9 shrink-0 items-center rounded-full bg-[#007aff] px-3.5 text-[13px] font-semibold text-white transition hover:bg-[#0066d6] active:scale-[0.98] disabled:opacity-40"
                disabled={busy === "preview"}
                onClick={() => {
                  if (previewOpen) {
                    setPreviewOpen(false);
                    return;
                  }
                  void loadPreview();
                }}
              >
                {busy === "preview" ? "Açılır…" : previewOpen ? "Bağla" : "Önizlə"}
              </button>
            </div>
            <div className="mt-3 flex flex-wrap items-center gap-2">
              <button
                type="button"
                className="inline-flex min-h-9 items-center rounded-full bg-[#f2f2f7] px-3.5 text-[13px] font-semibold text-[#1d1d1f] transition hover:bg-[#e8e8ed] active:scale-[0.98]"
                onClick={openPicker}
              >
                Dəyiş
              </button>
              <button
                type="button"
                className="inline-flex min-h-9 items-center rounded-full bg-[#f2f2f7] px-3.5 text-[13px] font-semibold text-[#1d1d1f] transition hover:bg-[#e8e8ed] active:scale-[0.98] disabled:opacity-40"
                disabled={busy === "download"}
                onClick={async () => {
                  setBusy("download");
                  setError(null);
                  try {
                    await downloadExternalBooklet(examId);
                  } catch (err) {
                    setError(getApiErrorMessage(err));
                  } finally {
                    setBusy(null);
                  }
                }}
              >
                {busy === "download" ? "Endirilir…" : "Endir"}
              </button>
              {confirmDelete ? (
                <span className="inline-flex items-center gap-2 pl-1 text-[13px]">
                  <span className="text-[#6e6e73]">Silinsin?</span>
                  <button
                    type="button"
                    className="font-semibold text-[#ff3b30] disabled:opacity-40"
                    disabled={busy === "delete"}
                    onClick={() => void removeFile()}
                  >
                    {busy === "delete" ? "Silinir…" : "Sil"}
                  </button>
                  <button
                    type="button"
                    className="font-semibold text-[#007aff]"
                    onClick={() => setConfirmDelete(false)}
                  >
                    Ləğv
                  </button>
                </span>
              ) : (
                <button
                  type="button"
                  className="inline-flex min-h-9 items-center px-2 text-[13px] font-medium text-[#8e8e93] transition hover:text-[#ff3b30]"
                  onClick={() => setConfirmDelete(true)}
                >
                  Sil
                </button>
              )}
            </div>
          </div>
        )}

        {dragging && ready ? (
          <div className="border-t border-[#007aff]/20 bg-[#007aff]/[0.07] px-5 py-2.5 text-[13px] font-medium text-[#007aff]">
            Yeni PDF-i buraxın
          </div>
        ) : null}

        {error ? (
          <p className="border-t border-black/[0.04] px-5 py-2.5 text-[13px] text-[#ff3b30]" role="alert">
            {error}
          </p>
        ) : null}

        {previewOpen ? (
          <div className="border-t border-black/[0.06] bg-[#1d1d1f]">
            <div className="flex items-center justify-between px-4 py-2.5">
              <p className="text-[13px] font-medium text-white/80">Önizləmə</p>
              <button
                type="button"
                className="text-[13px] font-semibold text-[#64b5ff]"
                onClick={() => setPreviewOpen(false)}
              >
                Bağla
              </button>
            </div>
            <div className="px-3 pb-3">
              {previewUrl ? (
                <iframe
                  title="Sual kitabçası önizləməsi"
                  src={previewUrl}
                  className="h-[min(70vh,760px)] w-full rounded-[14px] bg-white"
                />
              ) : (
                <div className="grid h-48 place-items-center rounded-[14px] bg-[#2c2c2e] text-[14px] text-white/70">
                  Önizləmə açılır…
                </div>
              )}
            </div>
          </div>
        ) : null}
      </div>
    </section>
  );
}
