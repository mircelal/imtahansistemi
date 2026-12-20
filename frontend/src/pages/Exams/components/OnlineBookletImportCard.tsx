import { useRef, useState } from "react";
import { getApiErrorMessage } from "../../../api/answerSheets";
import { importOnlineBooklet, type OnlineBookletImportResult } from "../../../api/exams";

type Props = {
  examId: number;
  questionCount: number;
  onImported: () => void | Promise<void>;
};

const MAX_BYTES = 40 * 1024 * 1024;

export default function OnlineBookletImportCard({ examId, questionCount, onImported }: Props) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<OnlineBookletImportResult | null>(null);

  async function accept(file: File) {
    setError(null);
    setResult(null);
    if (!(file.type === "application/pdf" || file.name.toLowerCase().endsWith(".pdf"))) {
      setError("Yalnız PDF qəbul olunur.");
      return;
    }
    if (file.size > MAX_BYTES) {
      setError("PDF 40 MB-dan böyük ola bilməz.");
      return;
    }
    setBusy(file.name);
    try {
      const res = await importOnlineBooklet(examId, file);
      setResult(res);
      await onImported();
    } catch (err) {
      setError(getApiErrorMessage(err));
    } finally {
      setBusy(null);
    }
  }

  return (
    <section aria-label="Kitabçadan suallar">
      <p className="px-1 pb-2 text-[13px] font-medium text-[#6e6e73]">Kitabçadan suallar</p>
      <div className="overflow-hidden rounded-[22px] bg-white shadow-[0_1px_1px_rgba(0,0,0,0.04),0_10px_28px_rgba(0,0,0,0.05)] ring-1 ring-black/[0.06]">
        <input
          ref={inputRef}
          type="file"
          accept="application/pdf,.pdf"
          className="sr-only"
          onChange={(e) => {
            const file = e.target.files?.[0];
            e.target.value = "";
            if (file) void accept(file);
          }}
        />
        <button
          type="button"
          onClick={() => inputRef.current?.click()}
          disabled={busy != null}
          className="flex w-full items-center gap-4 bg-[#f5f5f7] px-4 py-5 text-left transition hover:bg-[#eeeef2] disabled:cursor-default sm:px-5"
        >
          <span
            className="grid h-12 w-12 shrink-0 place-items-center rounded-[14px] bg-gradient-to-b from-[#ff6b63] to-[#ff3b30] text-[11px] font-bold tracking-[0.06em] text-white"
            aria-hidden
          >
            PDF
          </span>
          <span className="min-w-0 flex-1">
            <span className="block truncate text-[17px] font-semibold tracking-tight text-[#1d1d1f]">
              {busy ? busy : "Kitabçanı seçin"}
            </span>
            <span className="mt-0.5 block text-[13px] text-[#6e6e73]">
              {busy
                ? "Suallar oxunur — bir neçə dəqiqə çəkə bilər…"
                : `${questionCount} sual növün formatı ilə yaradılır. Doğru cavab aşağıdakı açardan götürülür.`}
            </span>
          </span>
          {!busy ? (
            <span className="hidden shrink-0 rounded-full bg-[#007aff] px-4 py-2 text-[14px] font-semibold text-white sm:inline-flex">
              Seçin
            </span>
          ) : null}
        </button>
        {result ? (
          <div className="border-t border-black/[0.04] px-5 py-3 text-[13px]">
            <p className="font-semibold text-emerald-700">
              {result.created} sual yaradıldı{result.updated ? ` · ${result.updated} yeniləndi` : ""}
            </p>
            {result.warnings.map((w) => (
              <p key={w} className="mt-1 text-amber-800">
                {w}
              </p>
            ))}
          </div>
        ) : null}
        {error ? (
          <p className="border-t border-black/[0.04] px-5 py-2.5 text-[13px] text-[#ff3b30]" role="alert">
            {error}
          </p>
        ) : null}
      </div>
    </section>
  );
}
