/** Axios blob cavabını PDF kimi yoxla; JSON xətanı oxunaqlı Error-a çevir. */

const MIN_PDF_BYTES = 256;

function detailFromJson(parsed: unknown): string | null {
  if (!parsed || typeof parsed !== "object") return null;
  const detail = (parsed as { detail?: unknown }).detail;
  if (typeof detail === "string" && detail.trim()) return detail.trim();
  if (detail && typeof detail === "object") {
    const o = detail as { message?: string; code?: string };
    if (typeof o.message === "string" && o.message.trim()) return o.message.trim();
    if (typeof o.code === "string" && o.code.trim()) return o.code.trim();
  }
  return null;
}

/** Blob / ArrayBuffer → etibarlı PDF Blob; əks halda throw. */
export async function assertPdfBlob(data: Blob | ArrayBuffer, fallbackMessage = "PDF yüklənmədi"): Promise<Blob> {
  const blob = data instanceof Blob ? data : new Blob([data]);
  if (blob.size < MIN_PDF_BYTES) {
    let msg = fallbackMessage;
    try {
      const text = await blob.text();
      if (text.trim()) {
        try {
          msg = detailFromJson(JSON.parse(text)) || text.slice(0, 200) || msg;
        } catch {
          msg = text.slice(0, 200) || msg;
        }
      } else {
        msg = "PDF boşdur (0 bayt) — yenidən yaradın və ya server xətasını yoxlayın";
      }
    } catch {
      /* ignore */
    }
    throw new Error(msg);
  }

  const head = new Uint8Array(await blob.slice(0, 5).arrayBuffer());
  const magic = String.fromCharCode(...head);
  if (magic !== "%PDF-") {
    let msg = fallbackMessage;
    try {
      const text = await blob.text();
      const parsed = JSON.parse(text);
      msg = detailFromJson(parsed) || msg;
    } catch {
      msg = "Server PDF əvəzinə xəta qaytardı";
    }
    throw new Error(msg);
  }

  const type = blob.type && blob.type !== "application/json" ? blob.type : "application/pdf";
  return blob.type === type ? blob : new Blob([blob], { type: "application/pdf" });
}

export function triggerPdfDownload(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}
