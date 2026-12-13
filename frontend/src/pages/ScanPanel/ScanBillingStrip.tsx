import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { fetchCourseWallet } from "../../api/finance";

type Props = {
  courseId: number;
};

export default function ScanBillingStrip({ courseId }: Props) {
  const walletQ = useQuery({
    queryKey: ["course-wallet", courseId],
    queryFn: () => fetchCourseWallet(courseId),
  });

  const w = walletQ.data;
  if (walletQ.isLoading && !w) {
    return (
      <div className="rounded-[20px] bg-white px-5 py-3 text-[13px] text-[#6e6e73] shadow-[0_1px_2px_rgb(0_0_0/0.06)]">
        Balans yoxlanır…
      </div>
    );
  }
  if (!w) return null;

  const price = Number(w.scan_price_per_sheet ?? 0);
  const remaining = w.estimated_sheets_remaining;
  const currency = w.currency || "AZN";
  const financeHref = `/courses/${courseId}?tab=finance`;

  if (price <= 0) {
    return (
      <div className="rounded-[20px] bg-white px-5 py-3 text-[13px] text-[#6e6e73] shadow-[0_1px_2px_rgb(0_0_0/0.06)]">
        Cavab kartı yoxlaması hazırda <strong className="font-semibold text-[#1d1d1f]">pulsuzdur</strong>.
      </div>
    );
  }

  const low = remaining != null && remaining < 5;

  return (
    <div
      className={`flex flex-wrap items-center justify-between gap-3 rounded-[20px] px-5 py-3 shadow-[0_1px_2px_rgb(0_0_0/0.06)] ${
        low ? "bg-amber-50 ring-1 ring-amber-200" : "bg-white"
      }`}
    >
      <div className="min-w-0 text-[13px] text-[#6e6e73]">
        <span className="text-[#1d1d1f]">
          Balans: <strong className="font-semibold">{w.balance.toFixed(2)} {currency}</strong>
        </span>
        <span className="mx-2 text-[#aeaeb2]">·</span>
        <span>
          Yoxlama: <strong className="font-semibold text-[#1d1d1f]">{price.toFixed(2)} {currency}/kart</strong>
        </span>
        {remaining != null ? (
          <>
            <span className="mx-2 text-[#aeaeb2]">·</span>
            <span className={low ? "font-semibold text-amber-900" : ""}>
              ~{remaining} kart qalır
            </span>
          </>
        ) : null}
      </div>
      <Link to={financeHref} className="shrink-0 text-[15px] font-medium text-[#007aff] hover:underline">
        Balansı artır
      </Link>
    </div>
  );
}
