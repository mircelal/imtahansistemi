import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { api } from "../../api/client";

type AdmitTicket = {
  order_id: number;
  course_name: string;
  student_name: string;
  exam_title: string | null;
  checked_in: boolean;
  status: string;
};

export default function AdmitTicketPage() {
  const { token = "" } = useParams();
  const [ticket, setTicket] = useState<AdmitTicket | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!token) return;
    let cancelled = false;
    api
      .get<AdmitTicket>(`/api/public/admit/${token}`)
      .then((res) => {
        if (!cancelled) setTicket(res.data);
      })
      .catch(() => {
        if (!cancelled) setError("Bilet tapılmadı.");
      });
    return () => {
      cancelled = true;
    };
  }, [token]);

  const jpg = `/api/public/admit/${token}/card.jpg`;
  const pdf = `/api/public/admit/${token}/card.pdf`;

  return (
    <div className="min-h-screen bg-[#f2f2f7] px-4 py-8">
      <div className="mx-auto w-full max-w-md">
        {error ? <p className="text-center text-[17px] text-[#d70015]">{error}</p> : null}
        {!ticket && !error ? <p className="text-center text-[17px] text-[#6e6e73]">Bilet açılır…</p> : null}
        {ticket ? (
          <div className="overflow-hidden rounded-[20px] bg-white shadow-[0_1px_2px_rgb(0_0_0/0.06)]">
            <img src={jpg} alt="İmtahan bileti" className="w-full" />
            <div className="space-y-3 px-4 py-4">
              <p
                className={`rounded-[12px] px-3 py-2 text-center text-[15px] font-semibold ${
                  ticket.checked_in ? "bg-[#34c759]/15 text-[#248a3d]" : "bg-[#ff9500]/15 text-[#9a5b00]"
                }`}
              >
                {ticket.checked_in ? "İştirak artıq təsdiqlənib" : "Qəbulda «Bilet yoxla» bölməsində təsdiqlənir"}
              </p>
              <div className="grid grid-cols-2 gap-2">
                <a href={pdf} download className="inline-flex min-h-11 items-center justify-center rounded-[12px] bg-[#e8e8ed] text-[15px] font-semibold text-[#1d1d1f]">
                  PDF
                </a>
                <a href={jpg} download className="inline-flex min-h-11 items-center justify-center rounded-[12px] bg-[#e8e8ed] text-[15px] font-semibold text-[#1d1d1f]">
                  JPG
                </a>
              </div>
            </div>
          </div>
        ) : null}
      </div>
    </div>
  );
}
