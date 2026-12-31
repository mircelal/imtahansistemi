import { canDownloadAnswerCard } from "./answerCardOutput";

const PRINT_DPI = 180;
// Toplu ixrac minlərlə kart qaytara bilər; hamısını şəkilə çevirmək brauzeri dondurar.
const MAX_PRINT_PAGES = 600;

// `?worker&url` faylı .js kimi çıxarır — nginx .mjs üçün JavaScript MIME tipi vermir.
const assetUrls = import.meta.glob<string>(
  [
    "/node_modules/pdfjs-dist/wasm/{jbig2,openjpeg,jbig2_nowasm_fallback,openjpeg_nowasm_fallback}.*",
    "/node_modules/pdfjs-dist/standard_fonts/*.{pfb,ttf}",
  ],
  { query: "?url", import: "default", eager: true },
);
const assets = new Map(Object.entries(assetUrls).map(([path, url]) => [path.split("/").pop(), url]));

class PdfAssetFactory {
  async fetch({ filename }: { filename: string }) {
    const url = assets.get(filename);
    if (!url) throw new Error(`PDF resursu yoxdur: ${filename}`);
    const res = await fetch(url);
    if (!res.ok) throw new Error(`PDF resursu yüklənmədi: ${filename}`);
    return new Uint8Array(await res.arrayBuffer());
  }
}

async function loadPdfJs() {
  const [pdfjs, worker] = await Promise.all([
    import("pdfjs-dist/legacy/build/pdf.mjs"),
    import("pdfjs-dist/legacy/build/pdf.worker.min.mjs?worker&url"),
  ]);
  pdfjs.GlobalWorkerOptions.workerSrc = worker.default;
  return pdfjs;
}

function escapeHtml(value: string) {
  return value.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/"/g, "&quot;");
}

/** Chrome/Edge PDF-i özü çap edir: səhifə ölçüsü dəqiq qalır və brauzerin başlıq/altlıq yazıları çıxmır. */
function canPrintPdfNatively() {
  const ua = navigator.userAgent;
  if (/Android|iPhone|iPad|iPod|Mobile/i.test(ua)) return false;
  if ("pdfViewerEnabled" in navigator && navigator.pdfViewerEnabled === false) return false;
  return /Chrome\/\d+/.test(ua);
}

async function printPdfNative(blob: Blob, title: string, signal?: AbortSignal) {
  const url = URL.createObjectURL(new Blob([blob], { type: "application/pdf" }));
  const iframe = document.createElement("iframe");
  iframe.title = title;
  iframe.style.cssText = "position:fixed;left:-10000px;top:0;width:800px;height:1000px;border:0";
  const cleanup = () => {
    URL.revokeObjectURL(url);
    iframe.remove();
  };
  try {
    await new Promise<void>((resolve, reject) => {
      let settled = false;
      const finish = (fn: () => void) => {
        if (settled) return;
        settled = true;
        window.clearTimeout(timer);
        signal?.removeEventListener("abort", stop);
        fn();
      };
      const timer = window.setTimeout(() => finish(() => reject(new Error("Çap pəncərəsi açıla bilmədi"))), 60_000);
      const stop = () => finish(() => reject(new DOMException("Aborted", "AbortError")));
      signal?.addEventListener("abort", stop, { once: true });
      iframe.onload = () => {
        // PDF baxıcısı yükdən sonra bir az gec hazır olur.
        window.setTimeout(() => finish(resolve), 500);
      };
      iframe.onerror = () => finish(() => reject(new Error("Çap pəncərəsi açıla bilmədi")));
      iframe.src = url;
      document.body.appendChild(iframe);
    });
  } catch (e) {
    cleanup();
    if (signal?.aborted) return;
    throw e;
  }
  if (signal?.aborted) {
    cleanup();
    return;
  }
  const win = iframe.contentWindow;
  if (!win) {
    cleanup();
    throw new Error("Çap pəncərəsi açıla bilmədi");
  }
  win.onafterprint = cleanup;
  win.focus();
  win.print();
  window.setTimeout(cleanup, 120_000);
}

async function printPdfRaster(
  blob: Blob,
  title: string,
  onProgress?: (done: number, total: number) => void,
  signal?: AbortSignal,
) {
  const data = new Uint8Array(await blob.arrayBuffer());
  const { getDocument } = await loadPdfJs();
  const loading = getDocument({ data, BinaryDataFactory: PdfAssetFactory, useWorkerFetch: false });
  const urls: string[] = [];
  const pages: { url: string; w: number; h: number }[] = [];
  const release = () => urls.forEach((u) => URL.revokeObjectURL(u));
  try {
    const pdf = await loading.promise;
    if (pdf.numPages > MAX_PRINT_PAGES) {
      throw new Error(
        `Faylda ${pdf.numPages} səhifə var. Bir dəfəyə ən çox ${MAX_PRINT_PAGES} səhifə çap etmək olar. ${
          canDownloadAnswerCard() ? "Filtri daraldın və ya «PDF endir» düyməsindən istifadə edin." : "Filtri daraldıb hissə-hissə çap edin."
        }`,
      );
    }
    const scale = PRINT_DPI / 72;
    const canvas = document.createElement("canvas");
    const ctx = canvas.getContext("2d");
    if (!ctx) throw new Error("Çap səhifəsi hazırlanmadı");
    onProgress?.(0, pdf.numPages);
    for (let i = 1; i <= pdf.numPages; i += 1) {
      if (signal?.aborted) break;
      const page = await pdf.getPage(i);
      const base = page.getViewport({ scale: 1 });
      const viewport = page.getViewport({ scale });
      canvas.width = Math.ceil(viewport.width);
      canvas.height = Math.ceil(viewport.height);
      await page.render({ canvasContext: ctx, viewport, canvas, intent: "print" }).promise;
      const image = await new Promise<Blob>((resolve, reject) => {
        canvas.toBlob((b) => (b ? resolve(b) : reject(new Error("Çap səhifəsi hazırlanmadı"))), "image/jpeg", 0.92);
      });
      page.cleanup();
      const url = URL.createObjectURL(image);
      urls.push(url);
      pages.push({ url, w: base.width, h: base.height });
      onProgress?.(i, pdf.numPages);
    }
    canvas.width = 0;
    canvas.height = 0;
  } catch (e) {
    release();
    throw e;
  } finally {
    await loading.destroy();
  }
  if (signal?.aborted) {
    release();
    return;
  }
  if (!pages.length) throw new Error("Çap səhifəsi hazırlanmadı");

  const iframe = document.createElement("iframe");
  iframe.style.cssText = "position:fixed;right:0;bottom:0;width:0;height:0;border:0";
  document.body.appendChild(iframe);
  const cleanup = () => {
    release();
    iframe.remove();
  };
  const doc = iframe.contentDocument;
  if (!doc || !iframe.contentWindow) {
    cleanup();
    throw new Error("Çap pəncərəsi açıla bilmədi");
  }

  const size = (p: { w: number; h: number }) => `${p.w}pt ${p.h}pt`;
  const sizes = [...new Set(pages.map(size))];
  const pageCss = sizes
    .map((s, i) => {
      const [w, h] = s.split(" ");
      return `@page p${i} { size: ${s}; margin: 0; } .p${i} { page: p${i}; width: ${w}; height: ${h}; }`;
    })
    .join("\n");
  doc.open();
  doc.write(`<!doctype html><html><head><meta charset="utf-8"><title>${escapeHtml(title)}</title><style>
    @page { size: ${sizes[0]}; margin: 0; }
    ${pageCss}
    html, body { margin: 0; padding: 0; background: #fff; }
    .p { position: relative; overflow: hidden; break-inside: avoid; break-after: page; }
    .p:last-child { break-after: auto; }
    img { position: absolute; inset: 0; display: block; width: 100%; height: 100%; }
  </style></head><body>${pages
    .map((p) => `<div class="p p${sizes.indexOf(size(p))}"><img src="${p.url}" alt="" /></div>`)
    .join("")}</body></html>`);
  doc.close();

  try {
    // decode() bütün səhifələri açılmış halda yaddaşda saxlayır, ona görə yalnız yüklənməni gözləyirik.
    await Promise.all(
      Array.from(doc.querySelectorAll("img")).map(
        (img) =>
          new Promise<void>((resolve, reject) => {
            if (img.complete) {
              if (img.naturalWidth) resolve();
              else reject(new Error("image"));
            } else {
              img.onload = () => resolve();
              img.onerror = () => reject(new Error("image"));
            }
          }),
      ),
    );
  } catch {
    cleanup();
    throw new Error("Çap səhifəsi hazırlanmadı");
  }
  if (signal?.aborted) {
    cleanup();
    return;
  }

  iframe.contentWindow.onafterprint = cleanup;
  iframe.contentWindow.focus();
  iframe.contentWindow.print();
  window.setTimeout(cleanup, 120_000);
}

export async function printPdfBlob(
  blob: Blob,
  title: string,
  onProgress?: (done: number, total: number) => void,
  signal?: AbortSignal,
) {
  if (canPrintPdfNatively()) {
    try {
      await printPdfNative(blob, title, signal);
      return;
    } catch (e) {
      if (signal?.aborted) return;
      if (e instanceof DOMException && e.name === "AbortError") return;
    }
  }
  await printPdfRaster(blob, title, onProgress, signal);
}
