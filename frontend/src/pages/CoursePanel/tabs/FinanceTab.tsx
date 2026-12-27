import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import type { CourseDashboard } from "../../../api/courses";
import {
  adjustCourseWallet,
  fetchCourseWallet,
  fetchCourseWalletTransactions,
} from "../../../api/finance";
import { createWalletTopup } from "../../../api/payments";
import { useAuthStore } from "../../../store/authStore";
import Card from "../../../components/ui/Card";
import EmptyState from "../../../components/ui/EmptyState";
import { formatExamDt } from "../coursePanelUtils";

type Props = {
  courseId: number;
  dashboard: CourseDashboard;
};

function formatMoney(v: number, currency = "AZN") {
  return `${v.toFixed(2)} ${currency}`;
}

function txTypeLabel(t: string) {
  const map: Record<string, string> = {
    deposit: "Kurs payı",
    refund: "Geri qaytarma",
    adjustment: "Düzəliş",
    ticket_debit: "Kurs payı",
    scan_debit: "Cavab kartı yoxlaması",
  };
  return map[t] ?? t;
}

export default function FinanceTab({ courseId, dashboard }: Props) {
  const user = useAuthStore((s) => s.user);
  const isAdmin = user?.role === "admin";
  const canTopup = user?.role === "admin" || user?.role === "manager";
  const qc = useQueryClient();
  const [adjustAmount, setAdjustAmount] = useState("");
  const [adjustNote, setAdjustNote] = useState("");
  const [topupAmount, setTopupAmount] = useState("");

  const walletQ = useQuery({
    queryKey: ["course-wallet", courseId],
    queryFn: () => fetchCourseWallet(courseId),
  });

  const txQ = useQuery({
    queryKey: ["course-wallet-tx", courseId],
    queryFn: () => fetchCourseWalletTransactions(courseId),
  });

  const adjustMut = useMutation({
    mutationFn: () =>
      adjustCourseWallet(courseId, {
        amount: Number(adjustAmount),
        note: adjustNote.trim(),
      }),
    onSuccess: async () => {
      setAdjustAmount("");
      setAdjustNote("");
      await qc.invalidateQueries({ queryKey: ["course-wallet", courseId] });
      await qc.invalidateQueries({ queryKey: ["course-wallet-tx", courseId] });
      await qc.invalidateQueries({ queryKey: ["course-dashboard", courseId] });
    },
  });

  const topupMut = useMutation({
    mutationFn: () =>
      createWalletTopup({
        course_id: courseId,
        amount: Number(topupAmount),
        return_url: `${window.location.origin}/courses/${courseId}?tab=finance&topup=ok`,
        cancel_url: `${window.location.origin}/courses/${courseId}?tab=finance&topup=cancel`,
      }),
    onSuccess: (res) => {
      window.location.href = res.checkout_url;
    },
  });

  const stats = dashboard.stats;
  const wallet = walletQ.data;
  const cur = stats.wallet_currency || "AZN";
  const grossTurnover = wallet?.gross_turnover_total ?? stats.gross_turnover_total ?? 0;
  const grossToday = wallet?.gross_turnover_today ?? stats.gross_turnover_today ?? 0;
  const ticketFee = wallet?.platform_owed_total ?? stats.platform_owed_total ?? 0;
  const bookletFee = wallet?.booklet_fee_total ?? stats.booklet_fee_total ?? 0;
  const scanFee = wallet?.scan_fee_total ?? stats.scan_fee_total ?? 0;
  const systemFee = wallet?.system_fee_total ?? stats.system_fee_total ?? ticketFee + bookletFee + scanFee;
  const netProfit = wallet?.net_profit_total ?? stats.net_profit_total ?? grossTurnover - systemFee;
  const ticketsSold = wallet?.tickets_sold_total ?? stats.tickets_sold_total ?? 0;

  return (
    <div className="space-y-6">
      <div className="rounded-[20px] bg-white px-5 py-4 text-[15px] text-[#1d1d1f] shadow-[0_1px_2px_rgb(0_0_0/0.06)]">
        <strong>Maliyyə hesabı (3 qayda):</strong> <b>Dövriyyə</b> (şagirdlərə satılan bütün biletlərin
        cəmi) − <b>Sistemə verilən pul</b> (bilet tarifi + PDF kitabça + skan ödənişləri) ={" "}
        <b>Xalis gəlir</b>.
      </div>

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard
          label="Dövriyyə"
          value={formatMoney(grossTurnover, cur)}
          sub={`Bugün: ${formatMoney(grossToday, cur)} · ${ticketsSold} bilet`}
          success
        />
        <StatCard
          label="Sistemə verilən pul"
          value={formatMoney(systemFee, cur)}
          sub={`Bilet: ${ticketFee.toFixed(2)} · PDF: ${bookletFee.toFixed(2)} · Skan: ${scanFee.toFixed(2)}`}
        />
        <StatCard
          label="Xalis gəlir"
          value={formatMoney(netProfit, cur)}
          sub="Dövriyyə − Sistemə verilən"
          accent
        />
        <StatCard
          label="Kurs balansı"
          value={formatMoney(wallet?.balance ?? stats.wallet_balance, cur)}
          sub="Skan və PDF ödənişləri üçün"
        />
      </div>

      {(wallet?.scan_price_per_sheet ?? stats.scan_price_per_sheet ?? 0) > 0 ? (
        <div className="rounded-[20px] border border-slate-200 bg-slate-50 px-5 py-4 text-[15px] text-slate-800">
          <p>
            <strong className="font-semibold">Cavab kartı yoxlaması:</strong>{" "}
            {Number(wallet?.scan_price_per_sheet ?? stats.scan_price_per_sheet).toFixed(2)}{" "}
            {stats.wallet_currency}/kart
          </p>
          <p className="mt-1 text-sm text-slate-600">
            Təxmini qalan yoxlama:{" "}
            <strong className="font-semibold text-slate-900">
              ~
              {wallet?.estimated_sheets_remaining ??
                stats.estimated_sheets_remaining ??
                0}{" "}
              kart
            </strong>
            . Uğursuz oxunuş (ERROR) tutulmur; platform (ümumi) imtahanlarında skan pulsuzdur.
          </p>
        </div>
      ) : (
        <div className="rounded-[20px] border border-slate-200 bg-slate-50 px-5 py-4 text-sm text-slate-600">
          Cavab kartı yoxlama qiyməti hazırda 0 — skan tutulmur. Admin Ayarlardan qiymət təyin edə bilər.
        </div>
      )}

      {canTopup ? (
        <Card>
          <h3 className="mb-3 font-semibold text-slate-900">Balansı artır (online)</h3>
          <p className="mb-3 text-xs text-slate-500">Aktiv ödəniş driveri ilə (mock / Payriff). Minimum 1 AZN.</p>
          <div className="flex flex-wrap items-end gap-3">
            <div className="min-w-[10rem] flex-1">
              <label className="mb-1 block text-xs font-medium text-slate-600">Məbləğ (AZN)</label>
              <input
                type="number"
                step="0.01"
                min="1"
                placeholder="50.00"
                value={topupAmount}
                onChange={(e) => setTopupAmount(e.target.value)}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <button
              type="button"
              disabled={topupMut.isPending || !topupAmount || Number(topupAmount) < 1}
              onClick={() => topupMut.mutate()}
              className="rounded-lg bg-emerald-600 px-4 py-2 text-sm font-semibold text-white hover:bg-emerald-700 disabled:opacity-50"
            >
              {topupMut.isPending ? "…" : "Ödənişə keç"}
            </button>
          </div>
          {topupMut.isError ? (
            <p className="mt-2 text-sm text-red-600">
              {(topupMut.error as { response?: { data?: { detail?: string } } })?.response?.data?.detail ??
                "Xəta baş verdi"}
            </p>
          ) : null}
        </Card>
      ) : null}

      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <h3 className="mb-3 font-semibold text-slate-900">Balans əməliyyatları</h3>
          {txQ.isLoading ? (
            <p className="text-sm text-slate-500">Yüklənir…</p>
          ) : (txQ.data ?? []).length === 0 ? (
            <EmptyState title="Əməliyyat yoxdur" description="Bilet satışı təsdiqlənəndə burada görünəcək." />
          ) : (
            <ul className="max-h-80 divide-y divide-slate-100 overflow-y-auto">
              {(txQ.data ?? []).map((tx) => (
                <li key={tx.id} className="flex items-start justify-between gap-3 py-3 first:pt-0">
                  <div>
                    <p className="text-sm font-medium text-slate-900">{txTypeLabel(tx.tx_type)}</p>
                    <p className="text-xs text-slate-500">{tx.note ?? "—"}</p>
                    <p className="text-[11px] text-slate-400">{formatExamDt(tx.created_at)}</p>
                  </div>
                  <span className={`text-sm font-semibold tabular-nums ${tx.amount >= 0 ? "text-emerald-700" : "text-red-700"}`}>
                    {tx.amount >= 0 ? "+" : ""}
                    {formatMoney(tx.amount, stats.wallet_currency)}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </Card>

        {isAdmin ? (
          <Card>
            <h3 className="mb-3 font-semibold text-slate-900">Admin: balans düzəlişi</h3>
            <p className="mb-3 text-xs text-slate-500">Manual düzəliş (müsbət və ya mənfi məbləğ).</p>
            <div className="space-y-3">
              <input
                type="number"
                step="0.01"
                placeholder="Məbləğ (AZN)"
                value={adjustAmount}
                onChange={(e) => setAdjustAmount(e.target.value)}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
              <input
                placeholder="Qeyd"
                value={adjustNote}
                onChange={(e) => setAdjustNote(e.target.value)}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
              <button
                type="button"
                disabled={adjustMut.isPending || !adjustNote.trim() || !adjustAmount}
                onClick={() => adjustMut.mutate()}
                className="rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-50"
              >
                Tətbiq et
              </button>
            </div>
          </Card>
        ) : (
          <Card>
            <h3 className="mb-3 font-semibold text-slate-900">Satış axını</h3>
            <ol className="list-inside list-decimal space-y-2 text-sm text-slate-700">
              <li>Biletlər tabından imtahana bilet yaradın (pərakəndə ≥ rəsmi qiymət).</li>
              <li>Şagird sifarişi qəbul edin və təsdiqləyin.</li>
              <li>Rəsmi qiymət platformaya qalır; yalnız əlavə kurs balansına köçür.</li>
              <li>Hesabatlar və skan nəticələri ayrıca izlənir.</li>
            </ol>
          </Card>
        )}
      </div>
    </div>
  );
}

function StatCard({
  label,
  value,
  sub,
  accent,
  success,
}: {
  label: string;
  value: string;
  sub?: string;
  accent?: boolean;
  success?: boolean;
}) {
  const tone = accent
    ? "border-emerald-200 bg-emerald-50/70"
    : success
      ? "border-sky-200 bg-sky-50/70"
      : "border-slate-200 bg-white";
  return (
    <div className={`rounded-xl border p-4 shadow-sm ${tone}`}>
      <p className="text-xs font-medium uppercase tracking-wide text-slate-500">{label}</p>
      <p className="mt-1 text-2xl font-bold tabular-nums text-slate-900">{value}</p>
      {sub ? <p className="mt-1 text-xs text-slate-500">{sub}</p> : null}
    </div>
  );
}
