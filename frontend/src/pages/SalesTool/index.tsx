import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  getExamSession,
  listExamSessions,
  updateExamSession,
  type ExamSession,
} from "../../api/examSessions";
import { getApiErrorMessage } from "../../api/answerSheets";
import PageHeader from "../../components/ui/PageHeader";
import Card from "../../components/ui/Card";
import Button from "../../components/ui/Button";

export type SalesFeeMode = "ticket" | "pdf_and_scan" | "scan_only";

export type SalesFeePlan = {
  mode: SalesFeeMode;
  per_ticket_amount: number;
  per_scan_amount: number;
};

const PLAN_KEY = "_sales_fee_plan";

const MODE_META: { id: SalesFeeMode; label: string; hint: string }[] = [
  {
    id: "ticket",
    label: "Biletə görə",
    hint: "Kurs bilet satdıqca hər biletə görə platformaya ödənilən məbləğ.",
  },
  {
    id: "pdf_and_scan",
    label: "PDF + skan",
    hint: "Hər biletə görə məbləğ + əlavə olaraq hər skana görə məbləğ.",
  },
  {
    id: "scan_only",
    label: "Yalnız skan",
    hint: "Yalnız hər skana görə platformaya ödənilən məbləğ.",
  },
];

function readPlan(matrix: Record<string, unknown> | undefined): SalesFeePlan {
  const raw = matrix?.[PLAN_KEY];
  if (!raw || typeof raw !== "object") {
    return { mode: "ticket", per_ticket_amount: 0, per_scan_amount: 0 };
  }
  const o = raw as Record<string, unknown>;
  const mode = (["ticket", "pdf_and_scan", "scan_only"] as const).includes(
    o.mode as SalesFeeMode,
  )
    ? (o.mode as SalesFeeMode)
    : "ticket";
  return {
    mode,
    per_ticket_amount: Math.max(0, Number(o.per_ticket_amount) || 0),
    per_scan_amount: Math.max(0, Number(o.per_scan_amount) || 0),
  };
}

/**
 * Alət: Satış — üç rejimli platforma tarifi (sessiya üzrə).
 */
export default function SalesToolPage() {
  const qc = useQueryClient();
  const [sessionId, setSessionId] = useState<number | "">("");
  const [msg, setMsg] = useState<string | null>(null);

  const sessionsQ = useQuery({ queryKey: ["exam-sessions"], queryFn: () => listExamSessions() });
  const detailQ = useQuery({
    queryKey: ["exam-session", sessionId],
    queryFn: () => getExamSession(Number(sessionId)),
    enabled: sessionId !== "",
  });

  const plan = useMemo(
    () => readPlan(detailQ.data?.capacity_matrix as Record<string, unknown> | undefined),
    [detailQ.data],
  );
  const [draft, setDraft] = useState<SalesFeePlan | null>(null);
  const effective = draft ?? plan;

  const saveMut = useMutation({
    mutationFn: async (next: SalesFeePlan) => {
      if (sessionId === "" || !detailQ.data) throw new Error("Sessiya yoxdur");
      const matrix = {
        ...((detailQ.data.capacity_matrix as Record<string, unknown>) ?? {}),
        [PLAN_KEY]: next,
      };
      return updateExamSession(Number(sessionId), {
        capacity_matrix: matrix,
        // köhnə rəsmi qiymət/satış formadan çıxıb — buradan idarə
        list_price_amount: next.mode === "scan_only" ? 0 : next.per_ticket_amount,
        resale_enabled: next.per_ticket_amount > 0 || next.per_scan_amount > 0,
      });
    },
    onSuccess: async () => {
      setDraft(null);
      await qc.invalidateQueries({ queryKey: ["exam-session", sessionId] });
      await qc.invalidateQueries({ queryKey: ["exam-sessions"] });
      setMsg("Satış tarifi saxlanıldı");
    },
    onError: (e) => setMsg(getApiErrorMessage(e)),
  });

  return (
    <div className="page-container-wide space-y-5">
      <PageHeader
        title="Satış"
        subtitle="Kurs bilet satdıqca platformaya ödənilən məbləği üç rejimdən biri ilə təyin edin."
      />

      <Card className="space-y-4">
        <label className="block text-[13px] font-medium text-[#6e6e73]">
          Sessiya
          <select
            className="mt-1 min-h-11 w-full max-w-xl rounded-[12px] border-0 bg-[#e8e8ed] px-3 text-[15px] outline-none focus:bg-white focus:ring-4 focus:ring-[#007aff]/20"
            value={sessionId === "" ? "" : String(sessionId)}
            onChange={(e) => {
              setSessionId(e.target.value ? Number(e.target.value) : "");
              setDraft(null);
              setMsg(null);
            }}
          >
            <option value="">Seçin…</option>
            {(sessionsQ.data ?? []).map((s: ExamSession) => (
              <option key={s.id} value={s.id}>
                {s.title}
              </option>
            ))}
          </select>
        </label>

        {sessionId === "" ? (
          <p className="text-[14px] text-[#8e8e93]">Əvvəlcə sessiya seçin.</p>
        ) : detailQ.isLoading ? (
          <p className="text-[14px] text-[#6e6e73]">Yüklənir…</p>
        ) : (
          <>
            <div className="grid gap-2 sm:grid-cols-3">
              {MODE_META.map((m) => {
                const on = effective.mode === m.id;
                return (
                  <button
                    key={m.id}
                    type="button"
                    className={`rounded-[14px] px-3.5 py-3 text-left ring-1 transition ${
                      on
                        ? "bg-white ring-[#007aff]/50"
                        : "bg-[#f2f2f7] ring-transparent hover:bg-white"
                    }`}
                    onClick={() => setDraft({ ...effective, mode: m.id })}
                  >
                    <p className="text-[15px] font-semibold text-[#1d1d1f]">{m.label}</p>
                    <p className="mt-1 text-[12px] text-[#6e6e73]">{m.hint}</p>
                  </button>
                );
              })}
            </div>

            <div className="grid gap-3 sm:grid-cols-2">
              {effective.mode !== "scan_only" ? (
                <label className="text-[13px] font-medium text-[#6e6e73]">
                  Hər biletə görə (AZN)
                  <input
                    type="number"
                    min={0}
                    step="0.01"
                    className="mt-1 min-h-11 w-full rounded-[12px] border-0 bg-[#e8e8ed] px-3 text-[15px] outline-none focus:bg-white focus:ring-4 focus:ring-[#007aff]/20"
                    value={effective.per_ticket_amount}
                    onChange={(e) =>
                      setDraft({
                        ...effective,
                        per_ticket_amount: Math.max(0, Number(e.target.value) || 0),
                      })
                    }
                  />
                </label>
              ) : null}
              {effective.mode !== "ticket" ? (
                <label className="text-[13px] font-medium text-[#6e6e73]">
                  Hər skana görə (AZN)
                  <input
                    type="number"
                    min={0}
                    step="0.01"
                    className="mt-1 min-h-11 w-full rounded-[12px] border-0 bg-[#e8e8ed] px-3 text-[15px] outline-none focus:bg-white focus:ring-4 focus:ring-[#007aff]/20"
                    value={effective.per_scan_amount}
                    onChange={(e) =>
                      setDraft({
                        ...effective,
                        per_scan_amount: Math.max(0, Number(e.target.value) || 0),
                      })
                    }
                  />
                </label>
              ) : null}
            </div>

            <Button
              type="button"
              disabled={saveMut.isPending}
              onClick={() => saveMut.mutate(effective)}
            >
              {saveMut.isPending ? "Saxlanır…" : "Tarifi saxla"}
            </Button>
          </>
        )}

        {msg ? <p className="text-[13px] text-[#007aff]">{msg}</p> : null}
      </Card>
    </div>
  );
}
