import { useEffect, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { updateTicket, type KassaExam } from "../../../api/tickets";
import { bakuDatetimeLocalToIso, toBakuDatetimeLocal } from "../../../utils/dateFormat";
import { hig } from "../../../design/tokens";

const field =
  "w-full rounded-[10px] border-0 bg-white px-3 py-2 text-[14px] text-[#1d1d1f] outline-none ring-1 ring-[#d1d1d6] focus:ring-2 focus:ring-[#007aff]";

/** Kursun bu imtahan üçün keçirilmə vaxtı / şəhər / məkan (bilet sitting). */
export default function KassaSittingEditor({ courseId, exam }: { courseId: number; exam: KassaExam }) {
  const qc = useQueryClient();
  const [open, setOpen] = useState(false);
  const [at, setAt] = useState("");
  const [city, setCity] = useState("");
  const [venue, setVenue] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    setAt(toBakuDatetimeLocal(exam.event_starts_at ?? exam.scheduled_at));
    setCity(exam.event_city ?? exam.city ?? "");
    setVenue(exam.event_venue ?? exam.venue ?? "");
    setOpen(!(exam.event_starts_at ?? exam.scheduled_at));
    setErr(null);
  }, [exam.exam_id, exam.event_starts_at, exam.scheduled_at, exam.event_city, exam.event_venue, exam.city, exam.venue]);

  async function save() {
    if (!exam.ticket_id) return setErr("Bilet hazırlanır, bir az sonra yenidən yoxlayın");
    if (!at) return setErr("Tarix və saatı seçin");
    setBusy(true);
    setErr(null);
    try {
      await updateTicket(exam.ticket_id, {
        event_starts_at: bakuDatetimeLocalToIso(at),
        event_city: city.trim() || null,
        event_venue: venue.trim() || null,
      });
      await qc.invalidateQueries({ queryKey: ["kassa-exams", courseId] });
      setOpen(false);
    } catch {
      setErr("Saxlanmadı");
    } finally {
      setBusy(false);
    }
  }

  if (!open) {
    return (
      <button type="button" onClick={() => setOpen(true)} className="text-[12.5px] font-semibold text-[#007aff] hover:underline">
        Keçirilmə vaxtını dəyiş
      </button>
    );
  }
  return (
    <div className="space-y-2 rounded-[14px] bg-[#f5f5f7] p-3">
      <span className={hig.kicker}>Keçirilmə vaxtı</span>
      <input type="datetime-local" className={field} value={at} onChange={(e) => setAt(e.target.value)} />
      <div className="grid grid-cols-2 gap-2">
        <input className={field} placeholder="Şəhər (Bakı)" value={city} onChange={(e) => setCity(e.target.value)} />
        <input className={field} placeholder="Məkan (kurs binası)" value={venue} onChange={(e) => setVenue(e.target.value)} />
      </div>
      {err ? <p className="text-[12px] text-[#ff3b30]">{err}</p> : null}
      <div className="flex gap-2">
        <button
          type="button"
          disabled={busy}
          onClick={() => void save()}
          className="rounded-[10px] bg-[#007aff] px-3 py-1.5 text-[13px] font-semibold text-white disabled:opacity-50"
        >
          {busy ? "Saxlanır…" : "Saxla"}
        </button>
        {exam.event_starts_at ?? exam.scheduled_at ? (
          <button type="button" onClick={() => setOpen(false)} className="px-2 text-[13px] text-[#6e6e73]">
            Ləğv et
          </button>
        ) : null}
      </div>
    </div>
  );
}
