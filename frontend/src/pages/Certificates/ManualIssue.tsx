import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { formatResult, issueCertificate, listCandidates, listProgramExams } from "../../api/certificates";
import Button from "../../components/ui/Button";
import { hig } from "../../design/tokens";
import { inputCls } from "./styles";

export default function ManualIssue({ programId }: { programId: number }) {
  const qc = useQueryClient();
  const [examId, setExamId] = useState<number | "">("");
  const examsQ = useQuery({ queryKey: ["cert-exams", programId], queryFn: () => listProgramExams(programId) });
  const candQ = useQuery({
    queryKey: ["cert-candidates", programId, examId],
    queryFn: () => listCandidates(programId, Number(examId)),
    enabled: examId !== ""
  });
  const issueMut = useMutation({
    mutationFn: (studentId: number) => issueCertificate(programId, studentId, Number(examId)),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["cert-candidates"] });
      void qc.invalidateQueries({ queryKey: ["cert-issued"] });
    }
  });

  return (
    <section className={`${hig.card} space-y-3 p-5`}>
      <h2 className="text-[18px] font-semibold">Əl ilə vermə</h2>
      <p className="text-[13px] text-[#6e6e73]">
        İmtahanı seçin — iştirakçılar mövqeyinə görə sıralanır. Tələbə uyğun olmayan şagirdə də əl ilə vermək olar.
      </p>
      <select
        className={inputCls}
        value={examId}
        onChange={(e) => setExamId(e.target.value ? Number(e.target.value) : "")}
      >
        <option value="">İmtahan seçin…</option>
        {(examsQ.data || []).map((ex) => (
          <option key={ex.id} value={ex.id}>
            {ex.title} · {ex.participants} iştirakçı
          </option>
        ))}
      </select>
      {examsQ.data && examsQ.data.length === 0 ? (
        <p className="text-[14px] text-[#6e6e73]">Bu sertifikatın əhatəsində yekun nəticəsi olan imtahan yoxdur.</p>
      ) : null}
      {candQ.isLoading ? <p className="text-[14px] text-[#6e6e73]">Yüklənir…</p> : null}
      <ul className="divide-y divide-[rgb(60_60_67/0.12)]">
        {(candQ.data || []).map((c) => (
          <li key={c.student_id} className="flex flex-wrap items-center justify-between gap-2 py-2 text-[14px]">
            <span>
              <b>{c.student_name}</b> · {formatResult(c)}
              {c.qualifies ? <span className="ml-2 text-[#16855a]">tələbə uyğundur</span> : null}
            </span>
            {c.certificate_status === "active" ? (
              <span className="text-[#16855a]">Verilib</span>
            ) : (
              <Button
                size="sm"
                variant="secondary"
                disabled={issueMut.isPending}
                onClick={() => issueMut.mutate(c.student_id)}
              >
                Sertifikat ver
              </Button>
            )}
          </li>
        ))}
      </ul>
    </section>
  );
}
