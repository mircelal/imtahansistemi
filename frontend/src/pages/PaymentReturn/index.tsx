import { useQuery } from "@tanstack/react-query";
import { Link, useSearchParams } from "react-router-dom";
import { fetchPaymentIntent } from "../../api/payments";

/** Gateway return — online imtahan və ya bilet ödənişindən sonra. */
export default function PaymentReturnPage() {
  const [sp] = useSearchParams();
  const intentId = sp.get("intent");
  const paid = sp.get("paid") === "1";
  const examId = sp.get("exam");

  const intentQ = useQuery({
    queryKey: ["payment-intent", intentId],
    queryFn: () => fetchPaymentIntent(intentId!),
    enabled: Boolean(intentId),
    refetchInterval: (q) => (q.state.data?.status === "paid" ? false : 2500),
  });

  const status = intentQ.data?.status;
  const ok = status === "paid" || paid;
  const appDeepLink =
    examId != null
      ? `imtahansistemi://payments/return?paid=${ok ? "1" : "0"}&intent=${intentId ?? ""}&exam=${examId}`
      : null;

  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-100 px-4">
      <div className="w-full max-w-md rounded-2xl border border-slate-200 bg-white p-8 shadow-sm">
        <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">Ödəniş nəticəsi</p>
        <h1 className="mt-2 text-xl font-bold tracking-tight text-slate-900">
          {ok ? "Ödəniş uğurlu oldu" : "Ödəniş tamamlanmadı"}
        </h1>
        <p className="mt-2 text-sm leading-relaxed text-slate-600">
          {ok
            ? examId
              ? "Onlayn imtahana qoşulmaq üçün şagird tətbiqini açın."
              : "Biletiniz təsdiqlənib — tətbiqdə «Biletlər» bölməsinə baxın."
            : "Yenidən cəhd edin və ya dəstəyə müraciət edin."}
        </p>
        {intentId ? (
          <p className="mt-3 text-xs text-slate-500">
            Status: {status ?? (paid ? "gözlənilir…" : "ləğv")} · {intentId.slice(0, 8)}…
          </p>
        ) : null}
        <div className="mt-6 flex flex-col gap-2">
          {ok && examId ? (
            <>
              {appDeepLink ? (
                <a
                  href={appDeepLink}
                  className="rounded-lg bg-slate-900 px-4 py-2.5 text-center text-sm font-semibold text-white hover:bg-slate-800"
                >
                  Tətbiqdə onlayn zalı aç
                </a>
              ) : null}
              <Link
                to={`/exams`}
                className="rounded-lg border border-slate-300 px-4 py-2.5 text-center text-sm font-medium text-slate-800 hover:bg-slate-50"
              >
                Admin panelə
              </Link>
            </>
          ) : (
            <Link
              to="/"
              className="rounded-lg bg-slate-900 px-4 py-2.5 text-center text-sm font-semibold text-white hover:bg-slate-800"
            >
              Ana səhifə
            </Link>
          )}
        </div>
      </div>
    </div>
  );
}
