import { useState, type ReactNode } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { fetchAdminFinanceOverview } from "../../api/finance";
import Badge from "../../components/ui/Badge";
import EmptyState from "../../components/ui/EmptyState";
import PageHeader from "../../components/ui/PageHeader";

type SectionFilter = "all" | "b2b" | "online" | "control";

function SummaryCard({
  label,
  value,
  hint,
  accent,
}: {
  label: string;
  value: string;
  hint?: ReactNode;
  accent?: "emerald" | "blue" | "amber" | "default";
}) {
  const valColor =
    accent === "emerald"
      ? "text-[#248a3d]"
      : accent === "blue"
        ? "text-[#007aff]"
        : accent === "amber"
          ? "text-[#b26a00]"
          : "text-[#1d1d1f]";
  return (
    <div className="rounded-[20px] bg-white p-4 shadow-[0_1px_2px_rgb(0_0_0/0.06)]">
      <p className="text-[13px] font-medium text-[#6e6e73]">{label}</p>
      <p className={`mt-1 text-[26px] font-semibold tabular-nums tracking-tight ${valColor}`}>
        {value}
      </p>
      {hint ? <p className="mt-1 text-[12px] text-[#6e6e73]">{hint}</p> : null}
    </div>
  );
}

function formatMoney(n: number | undefined | null) {
  return `${(n ?? 0).toFixed(2)} AZN`;
}

export default function AdminFinancePage() {
  const [section, setSection] = useState<SectionFilter>("all");

  const overviewQ = useQuery({
    queryKey: ["admin-finance-overview"],
    queryFn: fetchAdminFinanceOverview,
  });

  const data = overviewQ.data;
  const b2b = data?.b2b;
  const online = data?.online;
  const ctrl = data?.course_control;

  return (
    <div className="page-container-wide space-y-6">
      <PageHeader
        title="Maliyyə"
        subtitle="Sistemin əsas gəlir mənbələri (kursa satış və onlayn imtahanlar) və kursların şagird satışlarına nəzarət."
      />

      {overviewQ.isLoading ? (
        <p className="text-[15px] text-[#6e6e73]">Yüklənir…</p>
      ) : overviewQ.isError ? (
        <p className="text-[15px] text-[#ff3b30]">Maliyyə məlumatı yüklənmədi.</p>
      ) : data ? (
        <>
          {/* ÜMUMİ XÜLASƏ KARTLARI */}
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <SummaryCard
              label="Sistemin ümumi gəliri"
              value={formatMoney(data.system_total_revenue)}
              accent="emerald"
              hint={`Kursa satış + onlayn · Bu gün: ${formatMoney(data.system_today_revenue)}`}
            />
            <SummaryCard
              label="1. Kursa satış (əsas gəlir)"
              value={formatMoney(b2b?.total_revenue)}
              accent="blue"
              hint={`Bilet + PDF/skan + yalnız skan · Bu gün: ${formatMoney(b2b?.today_revenue)}`}
            />
            <SummaryCard
              label="2. Onlayn imtahanlar"
              value={formatMoney(online?.total_revenue)}
              hint={`${online?.participants_count ?? 0} ödənişli iştirakçı · Bu gün: ${formatMoney(online?.today_revenue)}`}
            />
            <SummaryCard
              label="Kurs balansları"
              value={formatMoney(data.total_wallet_balance)}
              hint={
                data.pending_orders > 0 ? (
                  <Link to="/admin/ticket-sales?tab=sifarisler" className="text-[#007aff] hover:underline">
                    {data.pending_orders} gözləyən sifariş →
                  </Link>
                ) : (
                  `3. Kurs gəliri (nəzarət): ${formatMoney(ctrl?.course_total_income)}`
                )
              }
            />
          </div>

          {/* BÖLMƏ FİLTRİ */}
          <nav
            aria-label="Maliyyə bölmələri"
            className="flex flex-wrap gap-1 rounded-[14px] bg-[#e8e8ed] p-1"
          >
            {(
              [
                { id: "all", label: "Hamısı (3 satış növü)" },
                { id: "b2b", label: "1. Kursa satış (B2B)" },
                { id: "online", label: "2. Onlayn imtahanlar" },
                { id: "control", label: "3. Kurs satışları (Nəzarət)" },
              ] as { id: SectionFilter; label: string }[]
            ).map((t) => (
              <button
                key={t.id}
                type="button"
                onClick={() => setSection(t.id)}
                className={`min-h-10 flex-1 whitespace-nowrap rounded-[10px] px-3.5 py-2 text-[14px] font-semibold transition ${
                  section === t.id
                    ? "bg-white text-[#1d1d1f] shadow-sm"
                    : "text-[#6e6e73] hover:bg-white/60 hover:text-[#1d1d1f]"
                }`}
              >
                {t.label}
              </button>
            ))}
          </nav>

          {/* ── BÖLMƏ 1: KURSA SATIŞ (SİSTEMİN ƏSAS GƏLİRİ) ── */}
          {section === "all" || section === "b2b" ? (
            <section className="space-y-4 rounded-[22px] bg-white p-5 shadow-[0_1px_2px_rgb(0_0_0/0.06)]">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <div className="flex items-center gap-2">
                    <h2 className="text-[18px] font-semibold text-[#1d1d1f]">
                      1. Kursa satış — Sistemin əsas gəlir mənbəyi
                    </h2>
                    <Badge variant="success">Əsas gəlir</Badge>
                  </div>
                  <p className="text-[13px] text-[#6e6e73]">
                    3 istiqamət üzrə bölünür: bilet rəsmi qiyməti, PDF + skan paketi və yalnız skan.
                  </p>
                </div>
                <p className="text-[22px] font-bold tabular-nums text-[#248a3d]">
                  {formatMoney(b2b?.total_revenue)}
                </p>
              </div>

              <div className="grid gap-3 sm:grid-cols-3">
                <div className="rounded-[16px] border border-slate-200/80 bg-slate-50/70 p-4">
                  <p className="text-[12px] font-semibold uppercase tracking-wide text-[#6e6e73]">
                    1.1 Biletə görə
                  </p>
                  <p className="mt-1 text-[24px] font-bold tabular-nums text-[#1d1d1f]">
                    {formatMoney(b2b?.ticket_revenue)}
                  </p>
                  <p className="mt-1 text-[12px] text-[#6e6e73]">
                    {b2b?.ticket_count ?? 0} təsdiqlənmiş bilet (rəsmi qiymət payı)
                  </p>
                </div>

                <div className="rounded-[16px] border border-slate-200/80 bg-slate-50/70 p-4">
                  <p className="text-[12px] font-semibold uppercase tracking-wide text-[#6e6e73]">
                    1.2 PDF + skan
                  </p>
                  <p className="mt-1 text-[24px] font-bold tabular-nums text-[#1d1d1f]">
                    {formatMoney(b2b?.pdf_plus_scan_total)}
                  </p>
                  <p className="mt-1 text-[12px] text-[#6e6e73]">
                    PDF: {formatMoney(b2b?.pdf_revenue)} ({b2b?.pdf_orders_count ?? 0} sifariş) · Skan:{" "}
                    {formatMoney(b2b?.pdf_scan_revenue)} ({b2b?.pdf_scan_sheets ?? 0} vərəq)
                  </p>
                </div>

                <div className="rounded-[16px] border border-slate-200/80 bg-slate-50/70 p-4">
                  <p className="text-[12px] font-semibold uppercase tracking-wide text-[#6e6e73]">
                    1.3 Yalnız skan
                  </p>
                  <p className="mt-1 text-[24px] font-bold tabular-nums text-[#1d1d1f]">
                    {formatMoney(b2b?.scan_only_revenue)}
                  </p>
                  <p className="mt-1 text-[12px] text-[#6e6e73]">
                    {b2b?.scan_only_sheets ?? 0} skan vərəqi (PDF kitabça olmadan)
                  </p>
                </div>
              </div>

              {data.courses.length === 0 ? (
                <EmptyState title="Kurs yoxdur" description="Kurs yaradıldıqda avtomatik balans açılır." />
              ) : (
                <div className="overflow-x-auto rounded-[14px] border border-slate-100">
                  <table className="table-base">
                    <thead className="table-head">
                      <tr>
                        <th className="px-4 py-2.5">Kurs</th>
                        <th className="px-3 py-2.5">Biletə görə</th>
                        <th className="px-3 py-2.5">PDF + skan</th>
                        <th className="px-3 py-2.5">Yalnız skan</th>
                        <th className="px-3 py-2.5">Sistemə cəmi</th>
                        <th className="px-3 py-2.5">Balans</th>
                        <th className="px-4 py-2.5" />
                      </tr>
                    </thead>
                    <tbody>
                      {data.courses.map((c) => (
                        <tr key={c.course_id} className="border-t border-[rgb(60_60_67/0.12)]">
                          <td className="px-4 py-3 font-medium text-[#1d1d1f]">{c.course_name}</td>
                          <td className="px-3 py-3 tabular-nums text-[13px]">
                            <div className="font-medium text-[#1d1d1f]">{formatMoney(c.b2b_ticket_revenue)}</div>
                            <div className="text-[11px] text-[#6e6e73]">{c.b2b_ticket_count} bilet</div>
                          </td>
                          <td className="px-3 py-3 tabular-nums text-[13px]">
                            <div className="font-medium text-[#1d1d1f]">{formatMoney(c.b2b_pdf_plus_scan_total)}</div>
                            <div className="text-[11px] text-[#6e6e73]">
                              {c.b2b_pdf_orders_count} PDF · {c.b2b_pdf_scan_sheets} vərəq
                            </div>
                          </td>
                          <td className="px-3 py-3 tabular-nums text-[13px]">
                            <div className="font-medium text-[#1d1d1f]">{formatMoney(c.b2b_scan_only_revenue)}</div>
                            <div className="text-[11px] text-[#6e6e73]">{c.b2b_scan_only_sheets} vərəq</div>
                          </td>
                          <td className="px-3 py-3 tabular-nums font-semibold text-[#248a3d]">
                            {formatMoney(c.b2b_total_revenue)}
                          </td>
                          <td className="px-3 py-3 tabular-nums text-[13px] text-[#1d1d1f]">
                            {c.wallet_balance.toFixed(2)} {c.currency}
                          </td>
                          <td className="px-4 py-3 text-right">
                            <Link
                              to={`/courses/${c.course_id}?tab=finance`}
                              className="font-medium text-[#007aff] hover:underline"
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
          ) : null}

          {/* ── BÖLMƏ 2: ONLAYN İMTAHANLARDAN (SİSTEM GƏLİRİ) ── */}
          {section === "all" || section === "online" ? (
            <section className="space-y-4 rounded-[22px] bg-white p-5 shadow-[0_1px_2px_rgb(0_0_0/0.06)]">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <div className="flex items-center gap-2">
                    <h2 className="text-[18px] font-semibold text-[#1d1d1f]">
                      2. Onlayn imtahanlardan satış
                    </h2>
                    <Badge variant="info">Sistem gəliri</Badge>
                  </div>
                  <p className="text-[13px] text-[#6e6e73]">
                    Sistem tərəfindən qiymət qoyulan onlayn imtahan qeydiyyatları və biletləri — gəlir birbaşa sistemə daxil olur.
                  </p>
                </div>
                <p className="text-[22px] font-bold tabular-nums text-[#007aff]">
                  {formatMoney(online?.total_revenue)}
                </p>
              </div>

              <div className="grid gap-3 sm:grid-cols-3">
                <div className="rounded-[16px] border border-slate-200/80 bg-slate-50/70 p-4">
                  <p className="text-[12px] font-semibold uppercase tracking-wide text-[#6e6e73]">
                    Ümumi onlayn gəlir
                  </p>
                  <p className="mt-1 text-[22px] font-bold tabular-nums text-[#1d1d1f]">
                    {formatMoney(online?.total_revenue)}
                  </p>
                </div>
                <div className="rounded-[16px] border border-slate-200/80 bg-slate-50/70 p-4">
                  <p className="text-[12px] font-semibold uppercase tracking-wide text-[#6e6e73]">
                    Bu gün
                  </p>
                  <p className="mt-1 text-[22px] font-bold tabular-nums text-[#1d1d1f]">
                    {formatMoney(online?.today_revenue)}
                  </p>
                </div>
                <div className="rounded-[16px] border border-slate-200/80 bg-slate-50/70 p-4">
                  <p className="text-[12px] font-semibold uppercase tracking-wide text-[#6e6e73]">
                    Ödənişli iştirakçı / bilet
                  </p>
                  <p className="mt-1 text-[22px] font-bold tabular-nums text-[#1d1d1f]">
                    {online?.participants_count ?? 0}
                  </p>
                </div>
              </div>

              {(online?.exams ?? []).length === 0 ? (
                <div className="rounded-[14px] border border-dashed border-slate-200 p-6 text-center text-[13px] text-[#6e6e73]">
                  Hələ ödənişli onlayn imtahan satışı qeydə alınmayıb.
                </div>
              ) : (
                <div className="overflow-x-auto rounded-[14px] border border-slate-100">
                  <table className="table-base">
                    <thead className="table-head">
                      <tr>
                        <th className="px-4 py-2.5">Onlayn imtahan</th>
                        <th className="px-3 py-2.5">İştirakçı / Bilet</th>
                        <th className="px-3 py-2.5">Orta qiymət</th>
                        <th className="px-4 py-2.5 text-right">Sistem gəliri</th>
                      </tr>
                    </thead>
                    <tbody>
                      {online?.exams.map((ex) => (
                        <tr key={ex.exam_id} className="border-t border-[rgb(60_60_67/0.12)]">
                          <td className="px-4 py-3 font-medium text-[#1d1d1f]">{ex.exam_title}</td>
                          <td className="px-3 py-3 tabular-nums">{ex.participants_count}</td>
                          <td className="px-3 py-3 tabular-nums text-[#6e6e73]">{formatMoney(ex.unit_price)}</td>
                          <td className="px-4 py-3 text-right tabular-nums font-semibold text-[#007aff]">
                            {formatMoney(ex.revenue)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </section>
          ) : null}

          {/* ── BÖLMƏ 3: KURSLARIN ŞAGİRDLƏRƏ SATIŞLARI (NƏZARƏT) ── */}
          {section === "all" || section === "control" ? (
            <section className="space-y-4 rounded-[22px] bg-white p-5 shadow-[0_1px_2px_rgb(0_0_0/0.06)]">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <div className="flex items-center gap-2">
                    <h2 className="text-[18px] font-semibold text-[#1d1d1f]">
                      3. Kursların şagirdlərə satışları
                    </h2>
                    <Badge variant="warning">Yalnız nəzarət</Badge>
                  </div>
                  <p className="text-[13px] text-[#6e6e73]">
                    Menecerlərin öz şagirdlərinə təyin etdiyi satış qiymətləri və kursun əldə etdiyi gəlir (sistemin gəlirinə daxil deyil).
                  </p>
                </div>
                <div className="text-right">
                  <p className="text-[11px] uppercase text-[#6e6e73]">Kursların cəmi gəliri</p>
                  <p className="text-[22px] font-bold tabular-nums text-[#b26a00]">
                    {formatMoney(ctrl?.course_total_income)}
                  </p>
                </div>
              </div>

              <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                <div className="rounded-[16px] border border-slate-200/80 bg-slate-50/70 p-4">
                  <p className="text-[12px] font-semibold uppercase tracking-wide text-[#6e6e73]">
                    Şagirdlərə ümumi satış
                  </p>
                  <p className="mt-1 text-[22px] font-bold tabular-nums text-[#1d1d1f]">
                    {formatMoney(ctrl?.student_gross_sales)}
                  </p>
                  <p className="mt-1 text-[11px] text-[#6e6e73]">Şagirdlərin ödədiyi cəmi məbləğ</p>
                </div>
                <div className="rounded-[16px] border border-slate-200/80 bg-slate-50/70 p-4">
                  <p className="text-[12px] font-semibold uppercase tracking-wide text-[#6e6e73]">
                    Kursların gəliri
                  </p>
                  <p className="mt-1 text-[22px] font-bold tabular-nums text-[#248a3d]">
                    {formatMoney(ctrl?.course_total_income)}
                  </p>
                  <p className="mt-1 text-[11px] text-[#6e6e73]">
                    Bilet payı: {formatMoney(ctrl?.ticket_course_share)} · B2C: {formatMoney(ctrl?.b2c_sales_revenue)}
                  </p>
                </div>
                <div className="rounded-[16px] border border-slate-200/80 bg-slate-50/70 p-4">
                  <p className="text-[12px] font-semibold uppercase tracking-wide text-[#6e6e73]">
                    Bu gün (kurs gəliri)
                  </p>
                  <p className="mt-1 text-[22px] font-bold tabular-nums text-[#1d1d1f]">
                    {formatMoney(ctrl?.today_course_income)}
                  </p>
                </div>
                <div className="rounded-[16px] border border-slate-200/80 bg-slate-50/70 p-4">
                  <p className="text-[12px] font-semibold uppercase tracking-wide text-[#6e6e73]">
                    Şagird satışı sayı
                  </p>
                  <p className="mt-1 text-[22px] font-bold tabular-nums text-[#1d1d1f]">
                    {ctrl?.sales_count ?? 0}
                  </p>
                  <p className="mt-1 text-[11px] text-[#6e6e73]">
                    B2C müraciət: {ctrl?.b2c_sales_count ?? 0}
                  </p>
                </div>
              </div>

              {data.courses.length === 0 ? (
                <EmptyState title="Kurs yoxdur" description="Kurs yaradıldıqda burada göstəriləcək." />
              ) : (
                <div className="overflow-x-auto rounded-[14px] border border-slate-100">
                  <table className="table-base">
                    <thead className="table-head">
                      <tr>
                        <th className="px-4 py-2.5">Kurs</th>
                        <th className="px-3 py-2.5">Şagirdə satış (cəmi)</th>
                        <th className="px-3 py-2.5">Orta satış qiyməti</th>
                        <th className="px-3 py-2.5">Satış sayı</th>
                        <th className="px-3 py-2.5">Kursun gəliri</th>
                        <th className="px-3 py-2.5">Hazırkı balans</th>
                        <th className="px-4 py-2.5" />
                      </tr>
                    </thead>
                    <tbody>
                      {data.courses.map((c) => (
                        <tr key={c.course_id} className="border-t border-[rgb(60_60_67/0.12)]">
                          <td className="px-4 py-3 font-medium text-[#1d1d1f]">{c.course_name}</td>
                          <td className="px-3 py-3 tabular-nums font-medium text-[#1d1d1f]">
                            {formatMoney(c.student_gross_sales)}
                          </td>
                          <td className="px-3 py-3 tabular-nums text-[#6e6e73]">
                            {c.student_sales_count > 0 ? formatMoney(c.student_avg_price) : "—"}
                          </td>
                          <td className="px-3 py-3 tabular-nums text-[13px]">
                            <span>{c.student_sales_count}</span>
                            {c.b2c_sales_count > 0 ? (
                              <span className="ml-1 text-[11px] text-[#6e6e73]">
                                ({c.b2c_sales_count} B2C)
                              </span>
                            ) : null}
                          </td>
                          <td className="px-3 py-3 tabular-nums font-semibold text-[#248a3d]">
                            {formatMoney(c.course_total_income)}
                          </td>
                          <td className="px-3 py-3 tabular-nums text-[13px] text-[#1d1d1f]">
                            {c.wallet_balance.toFixed(2)} {c.currency}
                          </td>
                          <td className="px-4 py-3 text-right">
                            <Link
                              to={`/courses/${c.course_id}?tab=finance`}
                              className="font-medium text-[#007aff] hover:underline"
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
          ) : null}
        </>
      ) : null}
    </div>
  );
}
