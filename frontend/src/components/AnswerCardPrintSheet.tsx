import { useEffect, useRef, useState } from "react";
import {
  answerCardPreviewSrc,
  closeAnswerCardPrint,
  useAnswerCardPrintStore,
  useCanDownloadAnswerCard,
} from "../utils/answerCardOutput";
import { printPdfBlob } from "../utils/printPdf";

type Props = {
  title: string;
  url: string;
  downloadName: string;
  onClose: () => void;
};

export default function AnswerCardPrintSheet({ title, url, downloadName, onClose }: Props) {
  const canDownload = useCanDownloadAnswerCard();
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [progress, setProgress] = useState("");
  const abortRef = useRef<AbortController | null>(null);

  useEffect(() => () => abortRef.current?.abort(), []);

  const onPrint = async () => {
    const ctrl = new AbortController();
    abortRef.current = ctrl;
    setBusy(true);
    setErr(null);
    try {
      const blob = await fetch(url).then((r) => r.blob());
      await printPdfBlob(blob, title, (done, total) => setProgress(` ${done}/${total}`), ctrl.signal);
    } catch (e) {
      if (!ctrl.signal.aborted) setErr(e instanceof Error ? e.message : "Çap alınmadı");
    } finally {
      setBusy(false);
      setProgress("");
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-3 sm:p-5" onClick={onClose}>
      <div
        className="flex h-[92vh] w-[96vw] max-w-5xl flex-col overflow-hidden rounded-[20px] bg-white shadow-xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#e8e8ed] px-4 py-3">
          <div className="min-w-0">
            <p className="truncate text-[16px] font-semibold text-[#1d1d1f]">{title}</p>
            <p className="text-[12px] text-[#6e6e73]">Çapda miqyas 100% olsun, səhifəyə sığdırılmasın.</p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              disabled={busy}
              onClick={() => void onPrint()}
              className="min-h-11 rounded-[12px] bg-[#007aff] px-4 text-[15px] font-semibold text-white disabled:opacity-50"
            >
              {busy ? `Çap hazırlanır…${progress}` : "Çap et"}
            </button>
            {canDownload ? (
              <a
                href={url}
                download={downloadName}
                className="inline-flex min-h-11 items-center rounded-[12px] bg-[#e8e8ed] px-4 text-[15px] font-semibold text-[#1d1d1f]"
              >
                PDF endir
              </a>
            ) : null}
            <button
              type="button"
              onClick={onClose}
              className="min-h-11 rounded-[12px] bg-[#e8e8ed] px-4 text-[15px] font-semibold text-[#1d1d1f]"
            >
              Bağla
            </button>
          </div>
        </div>
        {err ? <p className="bg-[#ff3b30]/10 px-4 py-2 text-[13px] text-[#d70015]">{err}</p> : null}
        <iframe
          title={title}
          src={answerCardPreviewSrc(url, canDownload)}
          className="min-h-0 flex-1 border-0 bg-[#f2f2f7]"
        />
      </div>
    </div>
  );
}

export function AnswerCardPrintHost() {
  const card = useAnswerCardPrintStore((s) => s.card);
  if (!card) return null;
  return (
    <div className="relative z-[110]">
      <AnswerCardPrintSheet
        key={card.url}
        title={card.title}
        url={card.url}
        downloadName={card.file}
        onClose={closeAnswerCardPrint}
      />
    </div>
  );
}
