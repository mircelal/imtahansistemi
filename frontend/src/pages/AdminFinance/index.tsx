import type { ReactNode } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { fetchAdminFinanceOverview } from "../../api/finance";
import EmptyState from "../../components/ui/EmptyState";
import PageHeader from "../../components/ui/PageHeader";

function SummaryCard({ label, value, hint }: { label: string; value: string; hint?: ReactNode }) {
  return (
    <div className="rounded-[20px] bg-white p-4 shadow-[0_1px_2px_rgb(0_0_0/0.06)]">
      <p className="text-[13px] font-medium text-[#6e6e73]">{label}</p>
      <p className="mt-1 text-[28px] font-semibold tabular-nums tracking-tight text-[#1d1d1f]">{value}</p>
      {hint ? <p className="mt-1 text-[13px] text-[#6e6e73]">{hint}</p> : null}
    </div>
  );
}

function formatMoney(n: number | undefined | null) {
  return `${(n ?? 0).toFixed(2)} AZN`;
}

export default function AdminFinancePage() {
  const overviewQ = useQuery({
    queryKey: ["admin-finance-overview"],
    queryFn: fetchAdminFinanceOverview,
  });

  const data = overviewQ.data;
  const platformRev = data ? (data.platform_revenue ?? data.total_revenue) : 0;
  const courseRev = data ? (data.course_revenue ?? 0) : 0;

  return (
    <div className="page-container-wide space-y-6">
      <PageHeader
        title="Maliyyə"
        subtitle="Kurs balansları və bilet gəlirləri."
      />

      <details className="rounded-[20px] bg-white px-5 py-3 text-[15px] leading-snug text-[#6e6e73] shadow-[0_1px_2px_rgb(0_0_0/0.06)]">
        <summary className="cursor-pointer font-medium text-[#1d1d1f]">Satış modeli</summary>
        <p className="mt-2">
          Rəsmi qiymət platformaya düşür. Kursun bilet qiyməti ilə rəsmi qiymət arasındakı fərq kursun
          balansına köçürülür.
        </p>
      </details>

      {overviewQ.isLoading ? (
        <p className="text-[15px] text-[#6e6e73]">Yüklənir…</p>
      ) : overviewQ.isError ? (
        <p className="text-[15px] text-[#ff3b30]">Maliyyə məlumatı yüklənmədi.</p>
      ) : data ? (
        <>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
            <SummaryCard label="Kurs balansları" value={formatMoney(data.total_wallet_balance)} />
            <SummaryCard label="Platform gəliri" value={formatMoney(platformRev)} hint="rəsmi qiymət" />
            <SummaryCard label="Kurs payı" value={formatMoney(courseRev)} hint="qiymət fərqi" />
            <SummaryCard label="Bu gün" value={formatMoney(data.revenue_today)} hint="kurs payı" />
            <SummaryCard
              label="Gözləyən sifariş"
              value={String(data.pending_orders)}
              hint={
                data.pending_orders > 0 ? (
                  <Link to="/admin/ticket-sales?tab=sifarisler" className="text-brand hover:underline">
                    Sifarişlərə bax →
                  </Link>
                ) : (
                  undefined
                )
              }
            />
          </div>

          <section className="overflow-hidden rounded-[20px] bg-white shadow-[0_1px_2px_rgb(0_0_0/0.06)]">
            <div className="px-5 py-4">
              <h2 className="text-[17px] font-semibold text-[#1d1d1f]">Kurslar üzrə</h2>
              <p className="text-[13px] text-[#6e6e73]">Balans və təsdiqlənmiş bilet gəlirləri</p>
            </div>
            {data.courses.length === 0 ? (
              <div className="p-6">
                <EmptyState title="Kurs yoxdur" description="Kurs yaradıldıqda avtomatik balans açılır." />
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="table-base">
                  <thead className="table-head">
                    <tr>
                      <th className="px-5 py-2.5">Kurs</th>
                      <th className="px-5 py-2.5">Balans</th>
                      <th className="px-5 py-2.5">Gəlir</th>
                      <th className="px-5 py-2.5">Bilet</th>
                      <th className="px-5 py-2.5" />
                    </tr>
                  </thead>
                  <tbody>
                    {data.courses.map((c) => (
                      <tr key={c.course_id} className="border-t border-[rgb(60_60_67/0.12)]">
                        <td className="px-5 py-3 font-medium text-[#1d1d1f]">{c.course_name}</td>
                        <td className="px-5 py-3 tabular-nums">
                          {c.wallet_balance.toFixed(2)} {c.currency}
                        </td>
                        <td className="px-5 py-3 tabular-nums text-[#248a3d]">
                          {c.revenue_total.toFixed(2)} {c.currency}
                        </td>
                        <td className="px-5 py-3 tabular-nums">{c.tickets_sold}</td>
                        <td className="px-5 py-3 text-right">
                          <Link
                            to={`/courses/${c.course_id}?tab=finance`}
                            className="inline-flex min-h-11 items-center font-medium text-[#007aff]"
                          >
                            Panel
                          </Link>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        </>
      ) : null}
    </div>
  );
}
