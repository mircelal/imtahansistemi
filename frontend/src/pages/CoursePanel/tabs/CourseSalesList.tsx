import { useQuery } from "@tanstack/react-query";
import { listCourseSales } from "../../../api/tickets";
import { hig } from "../../../design/tokens";
import { formatDateTime } from "../../../utils/dateFormat";

const STATUS: Record<string, string> = {
  confirmed: "Satılıb",
  pending: "Gözləyir",
  cancelled: "Ləğv",
};

export default function CourseSalesList({ courseId }: { courseId: number }) {
  const q = useQuery({
    queryKey: ["course-sales", courseId],
    queryFn: () => listCourseSales(courseId),
  });
  const rows = q.data ?? [];

  return (
    <section className={hig.card} aria-label="Satılan biletlər">
      <div className="px-5 py-4">
        <h2 className="text-[17px] font-semibold text-[#1d1d1f]">Satılan biletlər</h2>
        <p className="text-[13px] text-[#6e6e73]">Bu kursun kassasından keçən satışlar</p>
      </div>
      {q.isLoading ? (
        <p className="border-t border-[#f2f2f7] px-5 py-4 text-[15px] text-[#6e6e73]">Yüklənir…</p>
      ) : rows.length === 0 ? (
        <p className="border-t border-[#f2f2f7] px-5 py-5 text-[15px] text-[#6e6e73]">Hələ bilet satılmayıb.</p>
      ) : (
        <ul className="divide-y divide-[#f2f2f7] border-t border-[#f2f2f7]">
          {rows.map((r) => (
            <li key={r.id} className="flex flex-wrap items-center justify-between gap-3 px-5 py-3">
              <div className="min-w-0">
                <p className="truncate text-[17px] font-medium text-[#1d1d1f]">{r.buyer_name}</p>
                <p className="text-[13px] text-[#6e6e73]">
                  {r.grade_level != null ? `${r.grade_level}-ci sinif · ` : ""}
                  {r.fin_code ? `FIN ${r.fin_code} · ` : ""}
                  {r.exam_title ?? "İmtahan"}
                </p>
              </div>
              <div className="text-right">
                <p className="text-[15px] font-semibold tabular-nums text-[#1d1d1f]">
                  {r.payment_method === "free"
                    ? "Ödənişsiz"
                    : r.unit_price_amount != null
                      ? `${Number(r.unit_price_amount).toFixed(2)} ${r.currency ?? "AZN"}`
                      : "—"}
                </p>
                <p className="text-[13px] text-[#6e6e73]">
                  {STATUS[r.status] ?? r.status} · {formatDateTime(r.created_at)}
                </p>
              </div>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
