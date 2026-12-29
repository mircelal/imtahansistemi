import { useEffect, useRef, useState } from "react";
import { api } from "../../api/client";
import PageHeader from "../../components/ui/PageHeader";

type AdmitTicket = {
  order_id: number;
  course_name: string;
  course_address: string | null;
  course_phone: string | null;
  student_name: string;
  fin_code: string | null;
  grade_label: string | null;
  section_label: string | null;
  foreign_language_label: string | null;
  exam_type_label: string | null;
  block_label: string | null;
  subblock_label: string | null;
  exam_title: string | null;
  sitting: string | null;
  seat_label?: string | null;
  checked_in: boolean;
  status: string;
};

type Decision = { kind: "confirmed" | "rejected"; message: string };

function tokenFromScan(raw: string): string | null {
  const text = raw.trim();
  const matched = text.match(/\/bilet\/([^/?#\s]+)/);
  if (matched?.[1]) return decodeURIComponent(matched[1]);
  if (/^\d+\.[0-9a-f]+$/i.test(text)) return text;
  return null;
}

function errText(e: unknown, fallback: string) {
  if (typeof e === "object" && e && "response" in e) {
    const detail = (e as { response?: { data?: { detail?: unknown } } }).response?.data?.detail;
    if (typeof detail === "string") return detail;
  }
  return fallback;
}

export default function TicketCheckPage() {
  const videoRef = useRef<HTMLVideoElement>(null);
  const [manual, setManual] = useState("");
  const [cameraError, setCameraError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [ticket, setTicket] = useState<AdmitTicket | null>(null);
  const [token, setToken] = useState<string | null>(null);
  const [decision, setDecision] = useState<Decision | null>(null);
  const [busy, setBusy] = useState(false);
  const seen = useRef("");

  useEffect(() => {
    if (ticket || decision) return;
    let stop = false;
    let stream: MediaStream | null = null;
    const video = videoRef.current;
    const Detector = (window as unknown as {
      BarcodeDetector?: new (opts: { formats: string[] }) => {
        detect: (src: HTMLVideoElement) => Promise<Array<{ rawValue?: string }>>;
      };
    }).BarcodeDetector;

    if (!video || !Detector || !navigator.mediaDevices?.getUserMedia) {
      setCameraError("Kamera QR oxuya bilmir. Kodu aşağıya yapışdırın.");
      return;
    }

    void (async () => {
      try {
        stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "environment" } });
        if (stop) {
          stream.getTracks().forEach((t) => t.stop());
          return;
        }
        video.srcObject = stream;
        await video.play();
        const detector = new Detector({ formats: ["qr_code"] });
        const tick = async () => {
          if (stop || !videoRef.current) return;
          try {
            const codes = await detector.detect(videoRef.current);
            const raw = codes[0]?.rawValue;
            if (raw && raw !== seen.current) {
              seen.current = raw;
              void openScan(raw);
              return;
            }
          } catch {
            /* növbəti kadr */
          }
          window.setTimeout(() => void tick(), 250);
        };
        void tick();
      } catch {
        if (!stop) setCameraError("Kameraya icazə verilmədi. Kodu aşağıya yapışdırın.");
      }
    })();

    return () => {
      stop = true;
      stream?.getTracks().forEach((t) => t.stop());
    };
  }, [ticket, decision]);

  async function openScan(raw: string) {
    const next = tokenFromScan(raw);
    if (!next) {
      setDecision({ kind: "rejected", message: "Bu QR imtahan bileti deyil. Giriş rədd edildi." });
      setTicket(null);
      setToken(null);
      return;
    }
    setLoading(true);
    setDecision(null);
    setTicket(null);
    try {
      const { data } = await api.get<AdmitTicket>(`/api/public/admit/${next}`);
      setToken(next);
      setTicket(data);
      if (data.checked_in) {
        setDecision({
          kind: "rejected",
          message: "Bu bilet artıq bir dəfə təsdiqlənib. Təkrar göstəriş rədd edildi.",
        });
      } else if (data.status !== "confirmed") {
        setDecision({ kind: "rejected", message: "Bilet təsdiqlənmiş satış deyil. Giriş rədd edildi." });
      }
    } catch (e) {
      setToken(null);
      setDecision({ kind: "rejected", message: errText(e, "Bilet tapılmadı. Giriş rədd edildi.") });
    } finally {
      setLoading(false);
    }
  }

  async function confirm() {
    if (!token || !ticket || decision) return;
    setBusy(true);
    try {
      const { data } = await api.post<AdmitTicket>(`/api/public/admit/${token}/check-in`);
      setTicket(data);
      setDecision({ kind: "confirmed", message: "Məlumatlar düzgündür. İştirak təsdiqləndi." });
    } catch (e) {
      setDecision({ kind: "rejected", message: errText(e, "Giriş rədd edildi.") });
    } finally {
      setBusy(false);
    }
  }

  function reject() {
    setDecision({ kind: "rejected", message: "Məlumatlar uyğun gəlmir. Giriş rədd edildi." });
  }

  function reset() {
    seen.current = "";
    setTicket(null);
    setToken(null);
    setDecision(null);
    setManual("");
  }

  const rows = ticket
    ? [
        ["Otaq və yer", ticket.seat_label],
        ["Kurs", ticket.course_name],
        ["Ünvan", ticket.course_address],
        ["Telefon", ticket.course_phone],
        ["İmtahan", ticket.exam_title],
        ["Vaxt", ticket.sitting],
        ["FIN", ticket.fin_code],
        ["Ad soyad", ticket.student_name],
        ["Sinif", ticket.grade_label],
        ["Bölmə", ticket.section_label],
        ["Xarici dil", ticket.foreign_language_label],
        ["İmtahan növü", ticket.exam_type_label],
        ["Blok", ticket.block_label],
        ["Alt blok", ticket.subblock_label],
      ].filter((row): row is [string, string] => Boolean(row[1]))
    : [];

  return (
    <div className="page-container space-y-6">
      <PageHeader
        title="Bilet yoxla"
        subtitle="Biletin QR kodunu oxudun. Məlumatlar sistemdəki biletlə tutuşdurulur."
      />

      {!ticket && !decision ? (
        <section className="overflow-hidden rounded-[20px] bg-white shadow-[0_1px_2px_rgb(0_0_0/0.06)]">
          <video ref={videoRef} className="aspect-square w-full bg-black object-cover" muted playsInline />
          <div className="space-y-3 p-4">
            {cameraError ? <p className="text-[13px] text-[#6e6e73]">{cameraError}</p> : (
              <p className="text-[13px] text-[#6e6e73]">QR kodu kameraya tutun.</p>
            )}
            <form
              className="flex gap-2"
              onSubmit={(e) => {
                e.preventDefault();
                void openScan(manual);
              }}
            >
              <input
                className="min-h-11 flex-1 rounded-[12px] border-0 bg-[#e8e8ed] px-3 text-[15px] outline-none"
                placeholder="QR mətnini yapışdırın"
                value={manual}
                onChange={(e) => setManual(e.target.value)}
              />
              <button type="submit" className="min-h-11 rounded-[12px] bg-[#007aff] px-4 text-[15px] font-semibold text-white">
                Yoxla
              </button>
            </form>
            {loading ? <p className="text-[13px] text-[#6e6e73]">Bilet açılır…</p> : null}
          </div>
        </section>
      ) : null}

      {decision ? (
        <p
          className={`rounded-[16px] px-4 py-3 text-[17px] font-semibold ${
            decision.kind === "confirmed" ? "bg-[#34c759]/15 text-[#248a3d]" : "bg-[#ff3b30]/12 text-[#d70015]"
          }`}
        >
          {decision.kind === "confirmed" ? "Təsdiq" : "Rədd"} — {decision.message}
        </p>
      ) : null}

      {ticket ? (
        <section className="rounded-[20px] bg-white p-5 shadow-[0_1px_2px_rgb(0_0_0/0.06)]">
          <h2 className="text-[17px] font-semibold text-[#1d1d1f]">Sistemdəki bilet</h2>
          <dl className="mt-3 divide-y divide-[#f2f2f7]">
            {rows.map(([label, value]) => (
              <div key={label} className="flex items-start justify-between gap-4 py-2.5">
                <dt className="text-[13px] text-[#6e6e73]">{label}</dt>
                <dd className="text-right text-[15px] font-medium text-[#1d1d1f]">{value}</dd>
              </div>
            ))}
          </dl>
          {!decision ? (
            <div className="mt-4 grid grid-cols-2 gap-2">
              <button
                type="button"
                disabled={busy}
                onClick={() => void confirm()}
                className="min-h-11 rounded-[12px] bg-[#34c759] text-[15px] font-semibold text-white disabled:opacity-50"
              >
                Təsdiq
              </button>
              <button
                type="button"
                disabled={busy}
                onClick={reject}
                className="min-h-11 rounded-[12px] bg-[#ff3b30] text-[15px] font-semibold text-white disabled:opacity-50"
              >
                Rədd
              </button>
            </div>
          ) : (
            <button
              type="button"
              onClick={reset}
              className="mt-4 min-h-11 w-full rounded-[12px] bg-[#007aff] text-[15px] font-semibold text-white"
            >
              Növbəti bilet
            </button>
          )}
        </section>
      ) : decision ? (
        <button
          type="button"
          onClick={reset}
          className="min-h-11 w-full rounded-[12px] bg-[#007aff] text-[15px] font-semibold text-white"
        >
          Növbəti bilet
        </button>
      ) : null}
    </div>
  );
}
