import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../../api/client";
import { listCourses } from "../../api/courses";
import {
  getCoursePricingSummary,
  patchSessionCourse,
  type CoursePricingRow,
} from "../../api/examSessions";
import { getApiErrorMessage } from "../../api/answerSheets";
import Badge from "../../components/ui/Badge";
import Button from "../../components/ui/Button";
import Card from "../../components/ui/Card";

type Props = {
  onSelectSession?: (sessionId: number) => void;
};

type EditDraft = {
  row: CoursePricingRow;
  saleType: "session_default" | "ticket" | "pdf_and_scan" | "scan_only";
  ticketPrice: string;
  pdfPrice: string;
  scanPrice: string;
};

function saleTypeBadge(st: string, scope: string) {
  if (scope === "pdf_offer") return { text: "PDF kitabça", variant: "success" as const };
  if (st === "ticket") return { text: "Biletə görə", variant: "info" as const };
  if (st === "pdf_and_scan") return { text: "PDF + skan", variant: "success" as const };
  if (st === "scan_only") return { text: "Yalnız skan", variant: "warning" as const };
  return { text: st, variant: "neutral" as const };
}

function moneyOrDash(v: number | null, currency: string) {
  if (v == null) return "—";
  return `${v.toFixed(2)} ${currency}`;
}

export default function CoursePricingSummaryCard({ onSelectSession }: Props) {
  const qc = useQueryClient();
  const [courseFilter, setCourseFilter] = useState<string>("");
  const [typeFilter, setTypeFilter] = useState<string>("all");
  const [editing, setEditing] = useState<EditDraft | null>(null);
  const [msg, setMsg] = useState<{ text: string; tone: "ok" | "err" } | null>(null);

  const coursesQ = useQuery({ queryKey: ["courses"], queryFn: listCourses });
  const pricingQ = useQuery({
    queryKey: ["course-pricing-summary", courseFilter],
    queryFn: () => getCoursePricingSummary(courseFilter ? Number(courseFilter) : undefined),
  });

  const rows = useMemo(() => {
    const all = pricingQ.data ?? [];
    if (typeFilter === "all") return all;
    return all.filter((r) => r.sale_type === typeFilter);
  }, [pricingQ.data, typeFilter]);

  const saveEditMut = useMutation({
    mutationFn: async (d: EditDraft) => {
      if (d.row.scope_type === "session" && d.row.session_id && d.row.course_id) {
        if (d.saleType === "session_default") {
          await patchSessionCourse(d.row.session_id, d.row.course_id, {
            per_ticket_amount: null,
            per_scan_amount: null,
          });
        } else if (d.saleType === "ticket") {
          await patchSessionCourse(d.row.session_id, d.row.course_id, {
            per_ticket_amount: Math.max(0, Number(d.ticketPrice) || 0),
            per_scan_amount: 0,
          });
        } else if (d.saleType === "scan_only") {
          await patchSessionCourse(d.row.session_id, d.row.course_id, {
            per_ticket_amount: 0,
            per_scan_amount: Math.max(0, Number(d.scanPrice) || 0),
          });
        } else {
          await patchSessionCourse(d.row.session_id, d.row.course_id, {
            per_ticket_amount: Math.max(0, Number(d.ticketPrice) || 0),
            per_scan_amount: Math.max(0, Number(d.scanPrice) || 0),
          });
        }
        return d.row.session_id;
      }
      if (d.row.scope_type === "pdf_offer") {
        const offerId = Number(d.row.key.replace("pdf_offer:", ""));
        await api.patch(`/api/booklet-sales/offers/${offerId}`, {
          price_amount: Math.max(0, Number(d.pdfPrice) || 0),
        });
        return d.row.session_id;
      }
      return null;
    },
    onSuccess: async (sid) => {
      setEditing(null);
      await qc.invalidateQueries({ queryKey: ["course-pricing-summary"] });
      if (sid) await qc.invalidateQueries({ queryKey: ["exam-session-courses", sid] });
      setMsg({ text: "Kurs qiyməti yeniləndi", tone: "ok" });
    },
    onError: (e) => setMsg({ text: getApiErrorMessage(e), tone: "err" }),
  });

  const startEdit = (r: CoursePricingRow) => {
    setMsg(null);
    setEditing({
      row: r,
      saleType: r.is_custom_price ? r.sale_type : "session_default",
      ticketPrice: r.ticket_price != null ? String(r.ticket_price) : "0",
      pdfPrice: r.pdf_price != null ? String(r.pdf_price) : "0",
      scanPrice: r.scan_price != null ? String(r.scan_price) : "0",
    });
  };

  return (
    <Card className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 className="text-[17px] font-semibold text-[#1d1d1f]">Kurslara verilən qiymətlər</h2>
          <p className="text-[13px] text-[#6e6e73]">
            Müxtəlif kurslara eyni və ya fərqli satış növü ilə verilən qiymətləri buradan görün və istənilən vaxt redaktə edin.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            aria-label="Kurs üzrə filtr"
            value={courseFilter}
            onChange={(e) => setCourseFilter(e.target.value)}
            className="min-h-10 rounded-[10px] border border-slate-200 bg-[#f9f9fb] px-3 text-[13px] text-[#1d1d1f]"
          >
            <option value="">Bütün kurslar</option>
            {(coursesQ.data ?? []).map((c) => (
              <option key={c.id} value={String(c.id)}>
                {c.name}
              </option>
            ))}
          </select>

          <select
            aria-label="Satış növü üzrə filtr"
            value={typeFilter}
            onChange={(e) => setTypeFilter(e.target.value)}
            className="min-h-10 rounded-[10px] border border-slate-200 bg-[#f9f9fb] px-3 text-[13px] text-[#1d1d1f]"
          >
            <option value="all">Bütün satış növləri</option>
            <option value="ticket">Biletə görə</option>
            <option value="pdf_and_scan">PDF + skan</option>
            <option value="scan_only">Yalnız skan</option>
          </select>
        </div>
      </div>

      {msg ? (
        <p className={`text-[13px] ${msg.tone === "err" ? "text-[#d70015]" : "text-[#248a3d]"}`}>
          {msg.text}
        </p>
      ) : null}

      {pricingQ.isLoading ? (
        <p className="text-[13px] text-[#6e6e73]">Qiymət cədvəli yüklənir…</p>
      ) : pricingQ.isError ? (
        <p className="text-[13px] text-[#d70015]">
          Qiymət cədvəli yüklənmədi: {getApiErrorMessage(pricingQ.error)}
        </p>
      ) : rows.length === 0 ? (
        <div className="rounded-[12px] border border-dashed border-slate-200 p-6 text-center text-[13px] text-[#6e6e73]">
          Seçilən filtrə uyğun verilmiş kurs qiyməti yoxdur.
        </div>
      ) : (
        <div className="overflow-x-auto rounded-[12px] border border-slate-100">
          <table className="table-base">
            <thead className="table-head">
              <tr>
                <th className="px-4 py-2.5">Kurs</th>
                <th className="px-3 py-2.5">Sessiya / İmtahan</th>
                <th className="px-3 py-2.5">Satış növü</th>
                <th className="px-3 py-2.5">Bilet qiyməti</th>
                <th className="px-3 py-2.5">PDF qiyməti</th>
                <th className="px-3 py-2.5">Skan qiyməti</th>
                <th className="px-3 py-2.5">Tarif tipi</th>
                <th className="px-4 py-2.5 text-right">Əməliyyat</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => {
                const b = saleTypeBadge(r.sale_type, r.scope_type);
                const isEditingThis = editing?.row.key === r.key;
                const canInlineEdit =
                  (r.scope_type === "session" && r.session_id != null && r.course_id != null) ||
                  r.scope_type === "pdf_offer";

                if (isEditingThis && editing) {
                  return (
                    <tr key={r.key} className="border-t border-[rgb(60_60_67/0.12)] bg-[#f5f9ff]">
                      <td className="px-4 py-2.5 font-semibold text-[#1d1d1f]">{r.course_name}</td>
                      <td className="px-3 py-2.5 text-[13px] text-[#1d1d1f]">{r.title}</td>
                      <td className="px-3 py-2.5">
                        {r.scope_type === "session" ? (
                          <select
                            value={editing.saleType}
                            onChange={(e) =>
                              setEditing({
                                ...editing,
                                saleType: e.target.value as EditDraft["saleType"],
                              })
                            }
                            className="min-h-9 rounded-[8px] border border-slate-300 bg-white px-2 text-[12px] font-medium"
                          >
                            <option value="session_default">Ümumi tarif</option>
                            <option value="ticket">Biletə görə</option>
                            <option value="pdf_and_scan">PDF + skan</option>
                            <option value="scan_only">Yalnız skan</option>
                          </select>
                        ) : (
                          <Badge variant={b.variant}>{b.text}</Badge>
                        )}
                      </td>
                      <td className="px-3 py-2.5">
                        {r.scope_type === "session" &&
                        (editing.saleType === "ticket" || editing.saleType === "pdf_and_scan") ? (
                          <input
                            type="number"
                            min={0}
                            step="0.01"
                            value={editing.ticketPrice}
                            onChange={(e) => setEditing({ ...editing, ticketPrice: e.target.value })}
                            className="min-h-9 w-24 rounded-[8px] border border-slate-300 bg-white px-2 text-[13px] tabular-nums"
                          />
                        ) : (
                          "—"
                        )}
                      </td>
                      <td className="px-3 py-2.5">
                        {r.scope_type === "pdf_offer" ? (
                          <input
                            type="number"
                            min={0}
                            step="0.01"
                            value={editing.pdfPrice}
                            onChange={(e) => setEditing({ ...editing, pdfPrice: e.target.value })}
                            className="min-h-9 w-24 rounded-[8px] border border-slate-300 bg-white px-2 text-[13px] tabular-nums"
                          />
                        ) : (
                          "—"
                        )}
                      </td>
                      <td className="px-3 py-2.5">
                        {r.scope_type === "session" &&
                        (editing.saleType === "scan_only" || editing.saleType === "pdf_and_scan") ? (
                          <input
                            type="number"
                            min={0}
                            step="0.01"
                            value={editing.scanPrice}
                            onChange={(e) => setEditing({ ...editing, scanPrice: e.target.value })}
                            className="min-h-9 w-24 rounded-[8px] border border-slate-300 bg-white px-2 text-[13px] tabular-nums"
                          />
                        ) : (
                          "—"
                        )}
                      </td>
                      <td className="px-3 py-2.5">
                        <Badge variant="warning">Redaktə edilir</Badge>
                      </td>
                      <td className="px-4 py-2.5 text-right">
                        <div className="inline-flex items-center gap-1.5">
                          <Button
                            type="button"
                            size="sm"
                            disabled={saveEditMut.isPending}
                            onClick={() => saveEditMut.mutate(editing)}
                          >
                            {saveEditMut.isPending ? "Saxlanır…" : "Saxla"}
                          </Button>
                          <Button
                            type="button"
                            size="sm"
                            variant="secondary"
                            onClick={() => setEditing(null)}
                          >
                            Ləğv et
                          </Button>
                        </div>
                      </td>
                    </tr>
                  );
                }

                return (
                  <tr key={r.key} className="border-t border-[rgb(60_60_67/0.12)]">
                    <td className="px-4 py-2.5 font-semibold text-[#1d1d1f]">{r.course_name}</td>
                    <td className="px-3 py-2.5 text-[13px] text-[#1d1d1f]">{r.title}</td>
                    <td className="px-3 py-2.5">
                      <Badge variant={b.variant}>{b.text}</Badge>
                    </td>
                    <td className="px-3 py-2.5 tabular-nums text-[13px] font-medium text-[#1d1d1f]">
                      {moneyOrDash(r.ticket_price, r.currency)}
                    </td>
                    <td className="px-3 py-2.5 tabular-nums text-[13px] font-medium text-[#1d1d1f]">
                      {moneyOrDash(r.pdf_price, r.currency)}
                    </td>
                    <td className="px-3 py-2.5 tabular-nums text-[13px] font-medium text-[#1d1d1f]">
                      {moneyOrDash(r.scan_price, r.currency)}
                    </td>
                    <td className="px-3 py-2.5">
                      <Badge variant={r.is_custom_price ? "info" : "neutral"}>
                        {r.is_custom_price ? "Fərdi qiymət" : "Ümumi tarif"}
                      </Badge>
                    </td>
                    <td className="px-4 py-2.5 text-right">
                      <div className="inline-flex items-center gap-1.5">
                        {canInlineEdit ? (
                          <Button
                            type="button"
                            size="sm"
                            variant="secondary"
                            onClick={() => startEdit(r)}
                          >
                            Redaktə
                          </Button>
                        ) : r.scope_type === "session" && r.session_id && onSelectSession ? (
                          <Button
                            type="button"
                            size="sm"
                            variant="secondary"
                            onClick={() => {
                              onSelectSession(r.session_id!);
                              window.scrollTo({ top: 0, behavior: "smooth" });
                            }}
                          >
                            Aç
                          </Button>
                        ) : null}
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  );
}
