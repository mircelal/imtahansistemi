import { useQuery } from "@tanstack/react-query";
import { useParams } from "react-router-dom";
import { fetchPublicCertificate, formatResult, TIER_LABELS } from "../../api/certificates";

export default function CertificateVerifyPage() {
  const { token = "" } = useParams();
  const q = useQuery({ queryKey: ["public-certificate", token], queryFn: () => fetchPublicCertificate(token), retry: false });
  const c = q.data;
  const valid = c?.status === "active";

  return (
    <div className="min-h-screen bg-[#f2f2f7] px-4 py-10">
      <div className="mx-auto w-full max-w-md">
        {q.isLoading ? <p className="text-center text-[17px] text-[#6e6e73]">Yoxlanılır…</p> : null}
        {q.isError ? (
          <div className="rounded-[20px] bg-white p-6 text-center shadow-[0_1px_2px_rgb(0_0_0/0.06)]">
            <p className="text-[20px] font-semibold text-[#d70015]">Sertifikat tapılmadı</p>
            <p className="mt-2 text-[15px] text-[#6e6e73]">Bu QR kod sistemdə qeydiyyatda olan sertifikata aid deyil.</p>
          </div>
        ) : null}
        {c ? (
          <div className="overflow-hidden rounded-[20px] bg-white shadow-[0_1px_2px_rgb(0_0_0/0.06)]">
            <div className={`px-5 py-4 text-center text-white ${valid ? "bg-[#16855a]" : "bg-[#d70015]"}`}>
              <p className="text-[20px] font-semibold">{valid ? "✓ Sertifikat etibarlıdır" : "✕ Sertifikat ləğv edilib"}</p>
              {!valid && c.revoked_reason ? <p className="mt-1 text-[14px] opacity-90">{c.revoked_reason}</p> : null}
            </div>
            <dl className="divide-y divide-[rgb(60_60_67/0.12)] px-5 text-[15px]">
              {[
                ["Sertifikat", c.tier ? `${c.program_name} · ${TIER_LABELS[c.tier]}` : c.program_name],
                ["Verən", c.issuer_name || "—"],
                ["Şagird", c.student_name],
                ["Sinif", c.grade_level ? String(c.grade_level) : "—"],
                ["İmtahan", c.exam_title],
                ["Nəticə", formatResult(c)],
                ["Tarix", new Date(c.issued_at).toLocaleDateString("az-AZ")],
                ["Nömrə", c.code]
              ].map(([k, v]) => (
                <div key={k} className="flex justify-between gap-4 py-3">
                  <dt className="text-[#6e6e73]">{k}</dt>
                  <dd className="text-right font-medium text-[#1d1d1f]">{v}</dd>
                </div>
              ))}
            </dl>
          </div>
        ) : null}
      </div>
    </div>
  );
}
