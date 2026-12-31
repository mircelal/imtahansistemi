import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import {
  formatResult,
  listIssued,
  openCertificatePdf,
  restoreCertificate,
  revokeCertificate,
  syncProgram,
  TIER_LABELS
} from "../../api/certificates";
import Button from "../../components/ui/Button";
import { hig } from "../../design/tokens";
import { inputCls } from "./styles";

export default function IssuedList({ programId, examId = null }: { programId: number; examId?: number | null }) {
  const qc = useQueryClient();
  const [q, setQ] = useState("");
  const [status, setStatus] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  const listQ = useQuery({
    queryKey: ["cert-issued", programId, q, status],
    queryFn: () => listIssued(programId, { q: q.trim() || undefined, status: status || undefined })
  });
  const refresh = () => {
    void qc.invalidateQueries({ queryKey: ["cert-issued"] });
    void qc.invalidateQueries({ queryKey: ["cert-candidates"] });
  };
  const syncMut = useMutation({
    mutationFn: () => syncProgram(programId),
    onSuccess: (s) => {
      setMsg(`Yeni: ${s.created} · yenilənən: ${s.updated} · ləğv: ${s.revoked}`);
      refresh();
    }
  });
  const actMut = useMutation({
    mutationFn: async (a: { kind: "revoke" | "restore"; id: number }) => {
      if (a.kind === "restore") return restoreCertificate(a.id);
      const reason = window.prompt("Ləğv səbəbi (istəyə bağlı)");
      return reason === null ? null : revokeCertificate(a.id, reason || undefined);
    },
    onSuccess: refresh
  });

  return (
    <section className={`${hig.card} space-y-3 p-5`}>
      <div className="flex flex-wrap items-center gap-3">
        <h2 className="mr-auto text-[18px] font-semibold">Verilmiş sertifikatlar</h2>
        <Button size="sm" variant="secondary" disabled={syncMut.isPending} onClick={() => syncMut.mutate()}>
          {syncMut.isPending ? "Yoxlanılır…" : "İndi yoxla"}
        </Button>
        <input
          className={`${inputCls} !mt-0 max-w-xs`}
          placeholder="Ad, nömrə və ya imtahan"
          value={q}
          onChange={(e) => setQ(e.target.value)}
        />
        <select className={`${inputCls} !mt-0 max-w-[10rem]`} value={status} onChange={(e) => setStatus(e.target.value)}>
          <option value="">Hamısı</option>
          <option value="active">Etibarlı</option>
          <option value="revoked">Ləğv edilmiş</option>
        </select>
      </div>
      {msg ? <p className="text-[14px] text-[#16855a]">{msg}</p> : null}
      {listQ.isLoading ? <div className="h-24 animate-pulse rounded-2xl bg-[#e8e8ed]" /> : null}
      {listQ.data && (examId ? listQ.data.filter((c) => c.exam_id === examId) : listQ.data).length === 0 ? (
        <p className="text-[14px] text-[#6e6e73]">Hələ sertifikat verilməyib.</p>
      ) : null}
      <ul className="divide-y divide-[rgb(60_60_67/0.12)]">
        {(examId ? (listQ.data || []).filter((c) => c.exam_id === examId) : listQ.data || []).map((c) => (
          <li key={c.id} className="flex flex-wrap items-center justify-between gap-3 py-3">
            <div className="min-w-0">
              <p className="text-[15px] font-semibold text-[#1d1d1f]">
                {c.student_name}
                {c.grade_level ? <span className="font-normal text-[#6e6e73]"> · {c.grade_level}-ci sinif</span> : null}
                {c.tier ? <span className="ml-2 text-[13px] text-[#b07d00]">{TIER_LABELS[c.tier]}</span> : null}
              </p>
              <p className="text-[13px] text-[#6e6e73]">
                {c.exam_title} · {formatResult(c)} · № {c.code} · {new Date(c.issued_at).toLocaleDateString("az-AZ")}
                {c.is_auto ? " · avtomatik" : " · əl ilə"}
              </p>
              {c.status === "revoked" ? (
                <p className="text-[13px] text-[#d70015]">Ləğv edilib{c.revoked_reason ? `: ${c.revoked_reason}` : ""}</p>
              ) : null}
            </div>
            <div className="flex gap-2">
              <Button size="sm" variant="secondary" onClick={() => void openCertificatePdf(c.id)}>
                PDF
              </Button>
              <Button
                size="sm"
                variant={c.status === "active" ? "danger" : "secondary"}
                disabled={actMut.isPending}
                onClick={() => actMut.mutate({ kind: c.status === "active" ? "revoke" : "restore", id: c.id })}
              >
                {c.status === "active" ? "Ləğv et" : "Bərpa et"}
              </Button>
            </div>
          </li>
        ))}
      </ul>
    </section>
  );
}
