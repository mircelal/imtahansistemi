import { useEffect, useState, type FormEvent } from "react";
import {
  createInPersonTicketOrder,
  lookupStudentByFin,
  type StudentFinLookup
} from "../../api/tickets";
import { hig } from "../../design/tokens";

const FIN_RE = /^[A-Za-z0-9]{7}$/;

const fieldClass =
  "min-h-11 w-full rounded-[10px] border-0 bg-[#e8e8ed] px-3 text-[17px] text-[#1d1d1f] outline-none focus:ring-2 focus:ring-[#007aff]/30 disabled:opacity-70";
const primaryBtn =
  "inline-flex min-h-11 w-full items-center justify-center rounded-[12px] bg-[#007aff] px-4 text-[17px] font-semibold text-white disabled:opacity-50";

function errDetail(e: unknown, fallback: string): string {
  if (typeof e === "object" && e && "response" in e) {
    const d = (e as { response?: { data?: { detail?: unknown } } }).response?.data?.detail;
    if (typeof d === "string") return d;
  }
  return fallback;
}

type Props = {
  ticketId: number;
  ticketTitle?: string;
  onSold: () => void;
};

export default function TicketFinPos({ ticketId, ticketTitle, onSold }: Props) {
  const [fin, setFin] = useState("");
  const [lookup, setLookup] = useState<StudentFinLookup | null>(null);
  const [lookupError, setLookupError] = useState<string | null>(null);
  const [looking, setLooking] = useState(false);
  const [fullName, setFullName] = useState("");
  const [phone, setPhone] = useState("");
  const [email, setEmail] = useState("");
  const [studentNumber, setStudentNumber] = useState("");
  const [busy, setBusy] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [doneName, setDoneName] = useState<string | null>(null);

  const finNorm = fin.trim().toUpperCase();
  const finReady = FIN_RE.test(finNorm);
  const registered = Boolean(lookup?.found);

  useEffect(() => {
    setDoneName(null);
    setFormError(null);
    if (!finReady) {
      setLookup(null);
      setLookupError(null);
      setLooking(false);
      return;
    }
    let cancelled = false;
    setLooking(true);
    const t = window.setTimeout(() => {
      lookupStudentByFin(finNorm)
        .then((row) => {
          if (cancelled) return;
          setLookup(row);
          setLookupError(null);
          if (row.found) {
            setFullName(row.full_name ?? "");
            setPhone(row.phone ?? "");
            setEmail(row.email ?? "");
            setStudentNumber(row.student_number ?? "");
          } else {
            setFullName("");
            setPhone("");
            setEmail("");
            setStudentNumber("");
          }
        })
        .catch((e) => {
          if (cancelled) return;
          setLookup(null);
          setLookupError(errDetail(e, "FIN yoxlanılmadı"));
        })
        .finally(() => {
          if (!cancelled) setLooking(false);
        });
    }, 400);
    return () => {
      cancelled = true;
      window.clearTimeout(t);
    };
  }, [finNorm, finReady]);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    if (!finReady) return;
    if (!registered && !fullName.trim()) {
      setFormError("Qeydiyyatsız şagird üçün ad soyad yazın");
      return;
    }
    setBusy(true);
    setFormError(null);
    try {
      const order = await createInPersonTicketOrder(ticketId, {
        fin_code: finNorm,
        full_name: registered ? undefined : fullName.trim(),
        buyer_phone: phone.trim() || undefined,
        buyer_email: email.trim() || undefined,
        student_number: registered ? undefined : studentNumber.trim() || undefined
      });
      setDoneName(order.buyer_name);
      setFin("");
      setLookup(null);
      setFullName("");
      setPhone("");
      setEmail("");
      setStudentNumber("");
      onSold();
    } catch (err) {
      setFormError(errDetail(err, "Satış alınmadı"));
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="grid gap-3" onSubmit={onSubmit}>
      {ticketTitle ? <p className="text-[13px] text-[#6e6e73]">{ticketTitle}</p> : null}
      <label>
        <span className={hig.kicker}>FIN</span>
        <input
          className={`${fieldClass} mt-1 uppercase tracking-[0.12em]`}
          value={fin}
          maxLength={7}
          autoComplete="off"
          placeholder="7 simvol"
          onChange={(e) => setFin(e.target.value.replace(/[^A-Za-z0-9]/g, "").slice(0, 7))}
        />
      </label>
      {looking ? <p className="text-[13px] text-[#6e6e73]">Axtarılır…</p> : null}
      {lookupError ? <p className="text-[13px] text-[#ff3b30]">{lookupError}</p> : null}
      {finReady && lookup && !looking ? (
        registered ? (
          <p className="rounded-[12px] bg-[#34c759]/12 px-3 py-2 text-[13px] text-[#1d1d1f]">
            Qeydiyyatda: <strong>{lookup.full_name}</strong>
            {lookup.course_name ? ` · ${lookup.course_name}` : ""}
            {lookup.student_number ? ` · kod ${lookup.student_number}` : ""}
          </p>
        ) : (
          <p className="rounded-[12px] bg-[#ff9500]/12 px-3 py-2 text-[13px] text-[#1d1d1f]">
            Bu FIN sistemdə yoxdur. Şagird məlumatlarını yazın — satış zamanı qeydiyyat yaradılacaq.
          </p>
        )
      ) : null}

      {!registered && finReady && lookup && !looking ? (
        <>
          <label>
            <span className={hig.kicker}>Ad soyad</span>
            <input
              className={`${fieldClass} mt-1`}
              value={fullName}
              required
              onChange={(e) => setFullName(e.target.value)}
            />
          </label>
          <label>
            <span className={hig.kicker}>Telefon</span>
            <input
              className={`${fieldClass} mt-1`}
              value={phone}
              onChange={(e) => setPhone(e.target.value)}
            />
          </label>
          <label>
            <span className={hig.kicker}>E-poçt</span>
            <input
              className={`${fieldClass} mt-1`}
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
            />
          </label>
          <label>
            <span className={hig.kicker}>Şagird kodu (istəyə bağlı, 6 rəqəm)</span>
            <input
              className={`${fieldClass} mt-1`}
              value={studentNumber}
              maxLength={6}
              inputMode="numeric"
              onChange={(e) => setStudentNumber(e.target.value.replace(/\D/g, "").slice(0, 6))}
            />
          </label>
        </>
      ) : null}

      <button type="submit" disabled={busy || !finReady} className={primaryBtn}>
        {busy ? "Satılır…" : "Sat və təsdiqlə"}
      </button>
      {formError ? <p className="text-[13px] text-[#ff3b30]">{formError}</p> : null}
      {doneName ? (
        <p className="rounded-[12px] bg-[#34c759]/12 px-3 py-2 text-[13px] text-[#1d1d1f]">
          Bilet satıldı: {doneName}. Növbəti FIN yazın.
        </p>
      ) : null}
    </form>
  );
}
