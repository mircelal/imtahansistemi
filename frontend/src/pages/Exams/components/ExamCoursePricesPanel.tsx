import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import { listExamCoursePrices, setExamCoursePrice, type ExamCoursePrice } from "../../../api/tickets";
import { examInput, examLabel, examPrimaryBtn, examSection, examSectionBody, examSectionTitle } from "./examUiTokens";

type Props = {
  examId: number;
  listPrice: number;
  enabled: boolean;
};

type Draft = {
  price?: string;
  canCheck?: boolean;
  grantPrice?: string;
};

export default function ExamCoursePricesPanel({ examId, listPrice, enabled }: Props) {
  const qc = useQueryClient();
  const [draft, setDraft] = useState<Record<number, Draft>>({});
  const [msg, setMsg] = useState<string | null>(null);

  const q = useQuery({
    queryKey: ["exam-course-prices", examId],
    queryFn: () => listExamCoursePrices(examId),
    enabled: enabled && examId > 0,
  });

  const rows = q.data ?? [];
  const sorted = useMemo(
    () => [...rows].sort((a, b) => a.course_name.localeCompare(b.course_name, "az")),
    [rows],
  );

  const mut = useMutation({
    mutationFn: (row: ExamCoursePrice) => {
      const d = draft[row.course_id] ?? {};
      const price =
        d.price != null && d.price !== "" ? Number(d.price) : row.price_amount;
      const canCheck = d.canCheck ?? Boolean(row.can_check);
      let grantCents: number | null | undefined = undefined;
      if (d.grantPrice !== undefined) {
        const raw = d.grantPrice.trim();
        grantCents = raw === "" ? null : Math.round(Number(raw) * 100);
        if (grantCents != null && !Number.isFinite(grantCents)) grantCents = null;
      }
      return setExamCoursePrice(examId, {
        course_id: row.course_id,
        price_amount: Number.isFinite(price) ? Math.max(0, price) : 0,
        is_active: row.is_active,
        can_check: canCheck,
        ...(d.grantPrice !== undefined ? { grant_scan_price_cents: grantCents ?? null } : {}),
      });
    },
    onSuccess: () => {
      setMsg("Yadda saxlanıldı");
      qc.invalidateQueries({ queryKey: ["exam-course-prices", examId] });
    },
    onError: (e: unknown) => {
      const detail =
        e && typeof e === "object" && "response" in e
          ? String((e as { response?: { data?: { detail?: string } } }).response?.data?.detail ?? "")
          : "";
      setMsg(detail || "Saxlanılmadı");
    },
  });

  if (!enabled) return null;

  return (
    <div className={examSection}>
      <div className={examSectionBody}>
        <h3 className={examSectionTitle}>Kurs reseller qiymətləri və yoxlama</h3>
        <p className="mb-3 text-[13px] text-[#6e6e73]">
          Admin tarifi (platformaya ödəniş){" "}
          <span className="font-semibold tabular-nums text-[#1d1d1f]">{listPrice.toFixed(2)} AZN</span>
          /bilet. Kursun satış qiyməti bu tarifdən aşağı ola bilməz; fərq kursda qalır. Yoxlama icazəsi
          biletdən ayrıdır.
        </p>
        {q.isLoading ? <p className="text-[13px] text-[#6e6e73]">Yüklənir…</p> : null}
        {q.isError ? <p className="text-[13px] text-red-600">Qiymətlər yüklənmədi</p> : null}
        {sorted.length > 0 ? (
          <div className="overflow-x-auto">
            <table className="min-w-full text-left text-[13px]">
              <thead>
                <tr className="border-b border-slate-200 text-[#6e6e73]">
                  <th className="py-2 pr-3 font-medium">Kurs</th>
                  <th className="py-2 pr-3 font-medium">Satış qiyməti</th>
                  <th className="py-2 pr-3 font-medium">Adminə ödəyəcək</th>
                  <th className="py-2 pr-3 font-medium">Kurs saxlayır</th>
                  <th className="py-2 pr-3 font-medium">Yoxlaya bilər</th>
                  <th className="py-2 pr-3 font-medium">Yoxlama tarifi</th>
                  <th className="py-2 pr-3 font-medium">Status</th>
                  <th className="py-2 font-medium" />
                </tr>
              </thead>
              <tbody>
                {sorted.map((row) => {
                  const d = draft[row.course_id] ?? {};
                  const val = d.price ?? String(row.price_amount);
                  const num = Number(val);
                  const platformDue = listPrice;
                  const courseKeep = Number.isFinite(num) ? Math.max(0, num - listPrice) : 0;
                  const canCheck = d.canCheck ?? Boolean(row.can_check);
                  const grantVal =
                    d.grantPrice ??
                    (row.grant_scan_price_cents != null
                      ? String((row.grant_scan_price_cents / 100).toFixed(2))
                      : "");
                  return (
                    <tr key={row.course_id} className="border-b border-slate-100">
                      <td className="py-2 pr-3 font-medium text-[#1d1d1f]">{row.course_name}</td>
                      <td className="py-2 pr-3">
                        <label className={examLabel}>
                          <input
                            className={`${examInput} max-w-[7rem]`}
                            type="number"
                            step="0.01"
                            min={0}
                            value={val}
                            onChange={(e) =>
                              setDraft((prev) => ({
                                ...prev,
                                [row.course_id]: { ...prev[row.course_id], price: e.target.value },
                              }))
                            }
                          />
                        </label>
                      </td>
                      <td className="py-2 pr-3 tabular-nums font-semibold text-[#1d1d1f]">
                        {platformDue.toFixed(2)}
                      </td>
                      <td className="py-2 pr-3 tabular-nums text-[#248a3d]">
                        {courseKeep.toFixed(2)}
                      </td>
                      <td className="py-2 pr-3">
                        <input
                          type="checkbox"
                          className="h-4 w-4 accent-[#007aff]"
                          checked={canCheck}
                          onChange={(e) =>
                            setDraft((prev) => ({
                              ...prev,
                              [row.course_id]: { ...prev[row.course_id], canCheck: e.target.checked },
                            }))
                          }
                        />
                      </td>
                      <td className="py-2 pr-3">
                        <input
                          className={`${examInput} max-w-[7rem]`}
                          type="number"
                          step="0.01"
                          min={0}
                          placeholder="Qlobal/kurs"
                          value={grantVal}
                          onChange={(e) =>
                            setDraft((prev) => ({
                              ...prev,
                              [row.course_id]: { ...prev[row.course_id], grantPrice: e.target.value },
                            }))
                          }
                        />
                      </td>
                      <td className="py-2 pr-3 text-[#6e6e73]">
                        {row.has_ticket ? (row.is_active ? "Aktiv" : "Deaktiv") : "Yoxdur"}
                      </td>
                      <td className="py-2">
                        <button
                          type="button"
                          className={examPrimaryBtn}
                          disabled={mut.isPending}
                          onClick={() => {
                            setMsg(null);
                            mut.mutate(row);
                          }}
                        >
                          Saxla
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        ) : null}
        {msg ? <p className="mt-2 text-[13px] text-[#6e6e73]">{msg}</p> : null}
      </div>
    </div>
  );
}
