import { useCallback, useEffect, useRef, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  fetchCourseBookletPageBlob,
  getCourseBookletMeta,
  recordCourseBookletPrint,
} from "../../api/bookletSales";
import { getApiErrorMessage } from "../../api/answerSheets";

type Props = {
  courseId: number;
  examId: number;
  fallbackTitle: string;
  onClose: () => void;
};

function ProtectedPageCard({
  courseId,
  examId,
  pageNumber,
  zoom,
  onVisible,
  registerRef,
}: {
  courseId: number;
  examId: number;
  pageNumber: number;
  zoom: number;
  onVisible: (pageNumber: number) => void;
  registerRef: (pageNumber: number, el: HTMLDivElement | null) => void;
}) {
  const boxRef = useRef<HTMLDivElement | null>(null);
  const [shouldLoad, setShouldLoad] = useState(pageNumber <= 2);
  const [url, setUrl] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    const el = boxRef.current;
    if (!el) return;
    const loadObs = new IntersectionObserver(
      (entries) => {
        if (entries.some((e) => e.isIntersecting)) {
          setShouldLoad(true);
          loadObs.disconnect();
        }
      },
      { rootMargin: "700px 0px" },
    );
    loadObs.observe(el);

    const activeObs = new IntersectionObserver(
      (entries) => {
        for (const entry of entries) {
          if (entry.isIntersecting && entry.intersectionRatio >= 0.45) {
            onVisible(pageNumber);
          }
        }
      },
      { threshold: [0.45] },
    );
    activeObs.observe(el);

    return () => {
      loadObs.disconnect();
      activeObs.disconnect();
    };
  }, [pageNumber, onVisible]);

  useEffect(() => {
    if (!shouldLoad) return;
    let alive = true;
    let createdUrl: string | null = null;
    setErr(null);
    fetchCourseBookletPageBlob(courseId, examId, pageNumber, 150)
      .then((blob) => {
        if (!alive) return;
        createdUrl = URL.createObjectURL(blob);
        setUrl(createdUrl);
      })
      .catch((e) => {
        if (!alive) return;
        setErr(getApiErrorMessage(e) || "Səhifə yüklənmədi");
      });
    return () => {
      alive = false;
      if (createdUrl) URL.revokeObjectURL(createdUrl);
    };
  }, [shouldLoad, courseId, examId, pageNumber]);

  const widthPx = Math.round(780 * (zoom / 100));

  return (
    <div
      ref={(el) => {
        boxRef.current = el;
        registerRef(pageNumber, el);
      }}
      className="relative mx-auto overflow-hidden rounded-[12px] bg-white shadow-lg select-none"
      style={{ width: `min(100%, ${widthPx}px)` }}
      onContextMenu={(e) => e.preventDefault()}
    >
      {url ? (
        <>
          <img
            src={url}
            alt={`Səhifə ${pageNumber}`}
            draggable={false}
            className="block w-full h-auto pointer-events-none select-none"
          />
          {/* Şəklin sağ kliklə saxlanmasını və sürüklənməsini bloklayan şəffaf qat */}
          <div
            className="absolute inset-0 z-10 select-none"
            onContextMenu={(e) => e.preventDefault()}
            onDragStart={(e) => e.preventDefault()}
          />
        </>
      ) : err ? (
        <div className="flex aspect-[1/1.414] items-center justify-center px-4 text-center text-[14px] text-[#ff3b30]">
          {err}
        </div>
      ) : (
        <div className="flex aspect-[1/1.414] items-center justify-center text-[14px] text-[#8e8e93]">
          Səhifə {pageNumber} yüklənir…
        </div>
      )}
      <span className="pointer-events-none absolute right-3 bottom-2 z-20 rounded-md bg-black/50 px-2 py-0.5 text-[11px] font-medium text-white">
        {pageNumber}
      </span>
    </div>
  );
}

export default function ProtectedBookletViewer({
  courseId,
  examId,
  fallbackTitle,
  onClose,
}: Props) {
  const qc = useQueryClient();
  const [zoom, setZoom] = useState(100);
  const [currentPage, setCurrentPage] = useState(1);
  const [printState, setPrintState] = useState<{ done: number; total: number } | null>(null);
  const [printErr, setPrintErr] = useState<string | null>(null);
  const pageRefs = useRef<Map<number, HTMLDivElement>>(new Map());

  const metaQ = useQuery({
    queryKey: ["course-booklet-meta", courseId, examId],
    queryFn: () => getCourseBookletMeta(courseId, examId),
    staleTime: 30_000,
  });

  const pageCount = metaQ.data?.page_count ?? 0;
  const title = metaQ.data?.title || fallbackTitle;

  const registerRef = useCallback((pageNumber: number, el: HTMLDivElement | null) => {
    if (el) pageRefs.current.set(pageNumber, el);
    else pageRefs.current.delete(pageNumber);
  }, []);

  const handleVisible = useCallback((p: number) => {
    setCurrentPage(p);
  }, []);

  const jumpTo = (p: number) => {
    const clamped = Math.max(1, Math.min(pageCount || 1, p));
    setCurrentPage(clamped);
    pageRefs.current.get(clamped)?.scrollIntoView({ behavior: "smooth", block: "start" });
  };

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        onClose();
        return;
      }
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s") {
        e.preventDefault();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  async function handlePrint() {
    if (!pageCount || printState) return;
    setPrintErr(null);
    setPrintState({ done: 0, total: pageCount });
    const urls: string[] = [];
    try {
      void recordCourseBookletPrint(courseId, examId)
        .then(() => {
          void qc.invalidateQueries({ queryKey: ["course-booklets"] });
          void qc.invalidateQueries({ queryKey: ["course-booklet-stats"] });
        })
        .catch(() => {});
      for (let p = 1; p <= pageCount; p += 1) {
        const blob = await fetchCourseBookletPageBlob(courseId, examId, p, 180);
        urls.push(URL.createObjectURL(blob));
        setPrintState({ done: p, total: pageCount });
      }
      const iframe = document.createElement("iframe");
      iframe.style.position = "fixed";
      iframe.style.right = "0";
      iframe.style.bottom = "0";
      iframe.style.width = "0";
      iframe.style.height = "0";
      iframe.style.border = "0";
      document.body.appendChild(iframe);

      const doc = iframe.contentDocument;
      if (!doc || !iframe.contentWindow) {
        iframe.remove();
        throw new Error("Çap pəncərəsi açıla bilmədi");
      }

      doc.open();
      doc.write(`<!doctype html><html><head><meta charset="utf-8"><title>${title
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")}</title><style>
        @page { size: A4; margin: 0; }
        html, body { margin: 0; padding: 0; background: #fff; }
        .p { page-break-after: always; break-after: page; width: 100%; }
        .p:last-child { page-break-after: auto; break-after: auto; }
        img { display: block; width: 100%; height: auto; }
      </style></head><body>${urls
        .map((u) => `<div class="p"><img src="${u}" /></div>`)
        .join("")}</body></html>`);
      doc.close();

      const imgs = Array.from(doc.querySelectorAll("img"));
      await Promise.all(
        imgs.map(
          (img) =>
            new Promise<void>((resolve) => {
              if (img.complete) resolve();
              else {
                img.onload = () => resolve();
                img.onerror = () => resolve();
              }
            }),
        ),
      );

      const cleanup = () => {
        urls.forEach((u) => URL.revokeObjectURL(u));
        iframe.remove();
      };
      iframe.contentWindow.onafterprint = cleanup;
      iframe.contentWindow.focus();
      iframe.contentWindow.print();
      window.setTimeout(cleanup, 120_000);
    } catch (e) {
      urls.forEach((u) => URL.revokeObjectURL(u));
      setPrintErr(e instanceof Error ? e.message : getApiErrorMessage(e) || "Çap alınmadı");
    } finally {
      setPrintState(null);
    }
  }

  return (
    <div
      className="fixed inset-0 z-50 flex flex-col bg-[#1d1d1f]/95 text-white select-none"
      onContextMenu={(e) => e.preventDefault()}
    >
      <header className="flex flex-wrap items-center justify-between gap-3 border-b border-white/10 bg-[#1d1d1f] px-4 py-3">
        <div className="min-w-0 flex-1">
          <p className="truncate text-[15px] font-semibold text-white">{title}</p>
          <p className="text-[12px] text-white/60">
            Qorunan baxış · yükləmə bağlıdır
            {metaQ.data ? ` · ${metaQ.data.course_name}` : ""}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {pageCount > 0 ? (
            <div className="flex items-center gap-1 rounded-[10px] bg-white/10 px-2 py-1 text-[13px]">
              <button
                type="button"
                className="px-1.5 py-0.5 text-white/80 hover:text-white disabled:opacity-40"
                disabled={currentPage <= 1}
                onClick={() => jumpTo(currentPage - 1)}
              >
                ‹
              </button>
              <span className="min-w-[68px] text-center tabular-nums">
                {currentPage} / {pageCount}
              </span>
              <button
                type="button"
                className="px-1.5 py-0.5 text-white/80 hover:text-white disabled:opacity-40"
                disabled={currentPage >= pageCount}
                onClick={() => jumpTo(currentPage + 1)}
              >
                ›
              </button>
            </div>
          ) : null}

          <div className="flex items-center gap-1 rounded-[10px] bg-white/10 px-2 py-1 text-[13px]">
            <button
              type="button"
              className="px-1.5 py-0.5 text-white/80 hover:text-white disabled:opacity-40"
              disabled={zoom <= 60}
              onClick={() => setZoom((z) => Math.max(60, z - 15))}
            >
              −
            </button>
            <span className="min-w-[44px] text-center tabular-nums">{zoom}%</span>
            <button
              type="button"
              className="px-1.5 py-0.5 text-white/80 hover:text-white disabled:opacity-40"
              disabled={zoom >= 180}
              onClick={() => setZoom((z) => Math.min(180, z + 15))}
            >
              +
            </button>
          </div>

          <button
            type="button"
            disabled={!pageCount || Boolean(printState)}
            onClick={() => void handlePrint()}
            className="inline-flex min-h-9 items-center rounded-[10px] bg-[#007aff] px-3.5 text-[13px] font-semibold text-white disabled:opacity-50"
          >
            {printState ? `Çap hazırlanır… ${printState.done}/${printState.total}` : "Çap et"}
          </button>

          <button
            type="button"
            onClick={onClose}
            className="inline-flex min-h-9 items-center rounded-[10px] bg-white/15 px-3 text-[13px] font-semibold text-white hover:bg-white/25"
          >
            Bağla
          </button>
        </div>
      </header>

      {printErr ? (
        <div className="bg-[#ff3b30]/20 px-4 py-2 text-center text-[13px] text-white">{printErr}</div>
      ) : null}

      <div className="flex-1 overflow-y-auto px-4 py-6">
        {metaQ.isLoading ? (
          <p className="py-12 text-center text-[15px] text-white/75">Kitabça hazırlanır…</p>
        ) : metaQ.isError ? (
          <p className="py-12 text-center text-[15px] text-[#ff6961]">
            {getApiErrorMessage(metaQ.error) || "Kitabça açılmadı"}
          </p>
        ) : pageCount === 0 ? (
          <p className="py-12 text-center text-[15px] text-white/75">Səhifə tapılmadı.</p>
        ) : (
          <div className="space-y-5">
            {Array.from({ length: pageCount }, (_, idx) => idx + 1).map((pageNumber) => (
              <ProtectedPageCard
                key={pageNumber}
                courseId={courseId}
                examId={examId}
                pageNumber={pageNumber}
                zoom={zoom}
                onVisible={handleVisible}
                registerRef={registerRef}
              />
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
