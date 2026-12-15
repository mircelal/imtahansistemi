import { useState } from "react";
import { downloadCourseSoldCovers, downloadCourseSoldExcel } from "../../api/tickets";

async function readExportError(e: unknown) {
  if (typeof e === "object" && e && "response" in e) {
    const data = (e as { response?: { data?: unknown } }).response?.data;
    if (data instanceof Blob) {
      try {
        const parsed = JSON.parse(await data.text()) as { detail?: unknown };
        if (typeof parsed.detail === "string") return parsed.detail;
      } catch {
        /* cavab mətn deyil */
      }
    }
  }
  return "Fayl hazırlanmadı.";
}

export default function CourseSoldExports({ courseId }: { courseId: number }) {
  const [busy, setBusy] = useState<"excel" | "pdf" | null>(null);
  const [error, setError] = useState<string | null>(null);

  const run = async (kind: "excel" | "pdf") => {
    setBusy(kind);
    setError(null);
    try {
      if (kind === "excel") await downloadCourseSoldExcel(courseId, { status: "confirmed" });
      else await downloadCourseSoldCovers(courseId, { status: "confirmed" });
    } catch (e) {
      setError(await readExportError(e));
    } finally {
      setBusy(null);
    }
  };

  return (
    <div className="flex flex-col items-end gap-1">
      <div className="flex gap-2">
        <button
          type="button"
          disabled={busy != null}
          onClick={() => void run("excel")}
          className="inline-flex min-h-11 items-center justify-center rounded-[12px] bg-[#e8e8ed] px-4 text-[15px] font-semibold text-[#1d1d1f] disabled:opacity-40"
        >
          {busy === "excel" ? "Hazırlanır…" : "Excel"}
        </button>
        <button
          type="button"
          disabled={busy != null}
          onClick={() => void run("pdf")}
          className="inline-flex min-h-11 items-center justify-center rounded-[12px] bg-[#007aff] px-4 text-[15px] font-semibold text-white disabled:opacity-40"
        >
          {busy === "pdf" ? "Hazırlanır…" : "Kitabça PDF"}
        </button>
      </div>
      {error ? <p className="text-[13px] text-[#d70015]">{error}</p> : null}
    </div>
  );
}
