import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import axios from "axios";
import {
  createMarkerPayout,
  downloadFinanceCsv,
  getFinanceOverview,
  type MarkerFinanceRow,
} from "../../api/openQuestions";
import Badge from "../../components/ui/Badge";
import Button from "../../components/ui/Button";
import Card from "../../components/ui/Card";

type Props = {
  canPay: boolean;
};

function money(n: number) {
  return `${Number(n || 0).toFixed(2)} ₼`;
}

function errMsg(e: unknown): string {
  if (axios.isAxiosError(e)) {
    const d = e.response?.data as { detail?: string } | undefined;
    if (typeof d?.detail === "string") return d.detail;
  }
  return "Ödəniş qeydə alınmadı.";
}

function txBadge(t: string) {
  if (t === "earning_pending") return { text: "Gözləyən qazanc", variant: "warning" as const };
  if (t === "earning_approved") return { text: "Təsdiqlənmiş qazanc", variant: "success" as const };
  if (t === "payout") return { text: "Ödəniş", variant: "info" as const };
  if (t === "reversal") return { text: "Geri qaytarma", variant: "error" as const };
  return { text: t, variant: "neutral" as const };
}

export default function FinanceReportsTab({ canPay }: Props) {
  const qc = useQueryClient();
  const [payoutMarker, setPayoutMarker] = useState<MarkerFinanceRow | null>(null);
  const [amount, setAmount] = useState("");
  const [note, setNote] = useState("");
  const [banner, setBanner] = useState<string | null>(null);
  const [exporting, setExporting] = useState<string | null>(null);

  const handleExport = async (kind: "markers" | "courses" | "transactions") => {
    setExporting(kind);
    try {
      await downloadFinanceCsv(kind);
    } finally {
      setExporting(null);
    }
  };

  const finQ = useQuery({
    queryKey: ["open-q-finance"],
    queryFn: getFinanceOverview,
  });

  const payoutMut = useMutation({
    mutationFn: () =>
      createMarkerPayout({
        marker_user_id: payoutMarker!.marker_user_id,
        amount_azn: Number(amount),
        note: note.trim() || null,
      }),
    onSuccess: async (res) => {
      await Promise.all([
        qc.invalidateQueries({ queryKey: ["open-q-finance"] }),
        qc.invalidateQueries({ queryKey: ["open-q-markers"] }),
        qc.invalidateQueries({ queryKey: ["open-q-dashboard"] }),
      ]);
      setBanner(res.message);
      setPayoutMarker(null);
      setAmount("");
      setNote("");
    },
  });

  const openPayout = (m: MarkerFinanceRow) => {
    setPayoutMarker(m);
    setAmount(m.payable_balance_azn.toFixed(2));
    setNote("");
  };

  if (finQ.isLoading) {
    return <p className="text-sm text-slate-500">Maliyyə hesabatları yüklənir…</p>;
  }
  const data = finQ.data;

  return (
    <div className="space-y-5">
      {/* KPI Kartları */}
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Card className="space-y-1">
          <p className="text-xs font-medium text-slate-500">Gözləyən qazanc</p>
          <p className="text-2xl font-bold tabular-nums text-amber-600">
            {money(data?.total_pending_azn ?? 0)}
          </p>
          <p className="text-xs text-slate-500">Mərkəzi təsdiq gözləyir</p>
        </Card>
        <Card className="space-y-1">
          <p className="text-xs font-medium text-slate-500">Təsdiqlənmiş cəmi</p>
          <p className="text-2xl font-bold tabular-nums text-slate-900">
            {money(data?.total_approved_azn ?? 0)}
          </p>
          <p className="text-xs text-slate-500">Bütün təsdiqlənmiş tapşırıqlar</p>
        </Card>
        <Card className="space-y-1">
          <p className="text-xs font-medium text-slate-500">Ödənilmiş cəmi</p>
          <p className="text-2xl font-bold tabular-nums text-[#007aff]">
            {money(data?.total_paid_azn ?? 0)}
          </p>
          <p className="text-xs text-slate-500">Markerlərə köçürülüb</p>
        </Card>
        <Card className="space-y-1">
          <p className="text-xs font-medium text-slate-500">Ödənişə hazır qalıq</p>
          <p className="text-2xl font-bold tabular-nums text-emerald-600">
            {money(data?.total_payable_azn ?? 0)}
          </p>
          <p className="text-xs text-slate-500">Təsdiqlənmiş − ödənilmiş</p>
        </Card>
      </div>

      {banner ? (
        <div className="rounded-xl bg-emerald-50 px-4 py-2.5 text-xs font-medium text-emerald-800">
          {banner}
        </div>
      ) : null}

      {/* MARKER BALANSLARI VƏ ÖDƏNİŞ */}
      <Card className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-sm font-semibold text-slate-900">Marker müəllim balansları və ödənişlər</h3>
          <div className="flex flex-wrap items-center gap-1.5">
            <Button
              type="button"
              size="sm"
              variant="secondary"
              disabled={exporting !== null}
              onClick={() => handleExport("markers")}
            >
              {exporting === "markers" ? "Yüklənir…" : "⬇ CSV: Marker balansları"}
            </Button>
            <Button
              type="button"
              size="sm"
              variant="secondary"
              disabled={exporting !== null}
              onClick={() => handleExport("courses")}
            >
              {exporting === "courses" ? "Yüklənir…" : "⬇ CSV: Kurs xərcləri"}
            </Button>
            <Button
              type="button"
              size="sm"
              variant="secondary"
              disabled={exporting !== null}
              onClick={() => handleExport("transactions")}
            >
              {exporting === "transactions" ? "Yüklənir…" : "⬇ CSV: Əməliyyatlar"}
            </Button>
          </div>
        </div>
        {(data?.markers ?? []).length === 0 ? (
          <p className="text-sm text-slate-500">Hələ marker balans məlumatı yoxdur.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b border-slate-200 text-xs uppercase text-slate-500">
                  <th className="py-2 pr-3">Marker</th>
                  <th className="py-2 pr-3">Yoxlanan / Təsdiq</th>
                  <th className="py-2 pr-3">Gözləyən</th>
                  <th className="py-2 pr-3">Təsdiqlənmiş</th>
                  <th className="py-2 pr-3">Ödənilmiş</th>
                  <th className="py-2 pr-3">Ödəniləcək qalıq</th>
                  {canPay ? <th className="py-2 text-right">Əməliyyat</th> : null}
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {(data?.markers ?? []).map((m) => (
                  <tr key={m.marker_user_id} className="hover:bg-slate-50/70">
                    <td className="py-2.5 pr-3">
                      <div className="font-semibold text-slate-900">{m.full_name}</div>
                      <div className="text-xs text-slate-500">{m.email}</div>
                    </td>
                    <td className="py-2.5 pr-3 text-xs tabular-nums text-slate-700">
                      {m.graded_count} / <strong className="text-emerald-700">{m.approved_count}</strong>
                      {m.pending_approval_count > 0 ? (
                        <span className="ml-1 text-amber-600">({m.pending_approval_count} gözləyir)</span>
                      ) : null}
                    </td>
                    <td className="py-2.5 pr-3 tabular-nums text-xs text-amber-700">
                      {money(m.pending_balance_azn)}
                    </td>
                    <td className="py-2.5 pr-3 tabular-nums text-xs font-medium text-slate-900">
                      {money(m.approved_total_azn)}
                    </td>
                    <td className="py-2.5 pr-3 tabular-nums text-xs text-slate-600">
                      {money(m.paid_out_azn)}
                    </td>
                    <td className="py-2.5 pr-3 tabular-nums text-sm font-bold text-emerald-700">
                      {money(m.payable_balance_azn)}
                    </td>
                    {canPay ? (
                      <td className="py-2.5 text-right">
                        <Button
                          type="button"
                          size="sm"
                          disabled={m.payable_balance_azn <= 0}
                          onClick={() => openPayout(m)}
                        >
                          Ödəniş et
                        </Button>
                      </td>
                    ) : null}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      {/* KURSLAR ÜZRƏ HESABAT */}
      <Card className="space-y-3">
        <h3 className="text-sm font-semibold text-slate-900">Kurslar üzrə yoxlama və xərc hesabatı</h3>
        {(data?.by_course ?? []).length === 0 ? (
          <p className="text-sm text-slate-500">Hələ kurs tapşırıqları yoxdur.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b border-slate-200 text-xs uppercase text-slate-500">
                  <th className="py-2 pr-3">Kurs</th>
                  <th className="py-2 pr-3">Cəmi tapşırıq</th>
                  <th className="py-2 pr-3">Təsdiqlənib</th>
                  <th className="py-2 pr-3">Davam edir</th>
                  <th className="py-2 text-right">Təsdiqlənmiş xərc</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {(data?.by_course ?? []).map((c, i) => (
                  <tr key={c.course_id ?? `none-${i}`}>
                    <td className="py-2 pr-3 font-medium text-slate-900">{c.course_name}</td>
                    <td className="py-2 pr-3 tabular-nums text-slate-700">{c.total_tasks}</td>
                    <td className="py-2 pr-3 tabular-nums text-emerald-700">{c.approved_tasks}</td>
                    <td className="py-2 pr-3 tabular-nums text-amber-700">{c.pending_tasks}</td>
                    <td className="py-2 text-right font-semibold tabular-nums text-slate-900">
                      {money(c.total_cost_azn)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      {/* SON ƏMƏLİYYATLAR */}
      <Card className="space-y-3">
        <h3 className="text-sm font-semibold text-slate-900">Son maliyyə əməliyyatları (audit)</h3>
        {(data?.recent_transactions ?? []).length === 0 ? (
          <p className="text-sm text-slate-500">Hələ əməliyyat qeydi yoxdur.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b border-slate-200 text-xs uppercase text-slate-500">
                  <th className="py-2 pr-3">Tarix</th>
                  <th className="py-2 pr-3">Marker</th>
                  <th className="py-2 pr-3">Növ</th>
                  <th className="py-2 pr-3">İmtahan / Qeyd</th>
                  <th className="py-2 text-right">Məbləğ</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {(data?.recent_transactions ?? []).map((tx) => {
                  const b = txBadge(tx.tx_type);
                  return (
                    <tr key={tx.id}>
                      <td className="py-2 pr-3 whitespace-nowrap text-xs text-slate-500">
                        {new Date(tx.created_at).toLocaleString("az-AZ")}
                      </td>
                      <td className="py-2 pr-3 text-xs font-medium text-slate-900">
                        {tx.marker_name || `#${tx.marker_user_id}`}
                      </td>
                      <td className="py-2 pr-3">
                        <Badge variant={b.variant}>{b.text}</Badge>
                      </td>
                      <td className="py-2 pr-3 text-xs text-slate-600">
                        {tx.exam_title ? `${tx.exam_title} · ` : ""}
                        {tx.note || "—"}
                      </td>
                      <td className="py-2 text-right font-semibold tabular-nums text-slate-900">
                        {tx.tx_type === "payout" || tx.tx_type === "reversal" ? "−" : "+"}
                        {money(tx.amount_azn)}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      {/* ÖDƏNİŞ MODALI */}
      {payoutMarker ? (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
          <div className="w-full max-w-md rounded-2xl bg-white p-5 shadow-2xl space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="text-base font-bold text-slate-900">Markerə ödəniş et</h3>
              <Button type="button" size="sm" variant="secondary" onClick={() => setPayoutMarker(null)}>
                ✕
              </Button>
            </div>
            <div className="rounded-xl bg-slate-50 p-3 text-xs text-slate-700">
              <p className="font-semibold text-slate-900">{payoutMarker.full_name}</p>
              <p className="mt-0.5">
                Ödənişə hazır balans:{" "}
                <strong className="text-emerald-700">{money(payoutMarker.payable_balance_azn)}</strong>
              </p>
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-600">Məbləğ (AZN)</label>
              <input
                type="number"
                min={0.01}
                max={payoutMarker.payable_balance_azn}
                step="0.01"
                value={amount}
                onChange={(e) => setAmount(e.target.value)}
                className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm font-semibold tabular-nums text-slate-900"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-600">
                Ödəniş qeydi (məs. kart / köçürmə nömrəsi)
              </label>
              <input
                type="text"
                value={note}
                onChange={(e) => setNote(e.target.value)}
                placeholder="Məs.: Dekabr ayı köçürməsi"
                className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm text-slate-900"
              />
            </div>
            {payoutMut.isError ? (
              <p className="rounded-lg bg-red-50 px-3 py-2 text-xs text-red-700">
                {errMsg(payoutMut.error)}
              </p>
            ) : null}
            <div className="flex justify-end gap-2">
              <Button type="button" variant="secondary" onClick={() => setPayoutMarker(null)}>
                Ləğv et
              </Button>
              <Button
                type="button"
                disabled={payoutMut.isPending || !(Number(amount) > 0)}
                onClick={() => payoutMut.mutate()}
              >
                {payoutMut.isPending ? "Ödənilir…" : "Ödənişi təsdiqlə"}
              </Button>
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}
