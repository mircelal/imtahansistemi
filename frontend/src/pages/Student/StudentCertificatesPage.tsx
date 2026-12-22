import { useQuery } from "@tanstack/react-query";
import { fetchMyCertificates, formatResult, openMyCertificatePdf, TIER_LABELS } from "../../api/certificates";
import PageHeader from "../../components/ui/PageHeader";
import { hig } from "../../design/tokens";

export default function StudentCertificatesPage() {
  const q = useQuery({ queryKey: ["my-certificates"], queryFn: fetchMyCertificates });
  const system = (q.data || []).filter((c) => c.course_id == null);
  const course = (q.data || []).filter((c) => c.course_id != null);

  const list = (items: typeof system) => (
    <ul className="space-y-3">
      {items.map((c) => (
        <li key={c.id} className={`${hig.card} p-4`}>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <p className="text-[17px] font-semibold text-[#1d1d1f]">
                {c.program_name}
                {c.tier ? <span className="ml-2 text-[14px] text-[#b07d00]">{TIER_LABELS[c.tier]}</span> : null}
              </p>
              <p className="text-[13px] text-[#6e6e73]">
                {c.issuer_name} · {c.exam_title}
              </p>
              <p className="text-[13px] text-[#6e6e73]">
                {formatResult(c)} · {new Date(c.issued_at).toLocaleDateString("az-AZ")} · № {c.code}
              </p>
            </div>
            <button
              type="button"
              className="rounded-full bg-[#16855a] px-4 py-2 text-[14px] font-medium text-white"
              onClick={() => void openMyCertificatePdf(c.id)}
            >
              PDF yüklə
            </button>
          </div>
        </li>
      ))}
    </ul>
  );

  return (
    <div className="page-container space-y-4 pb-10">
      <PageHeader title="Sertifikatlarım" subtitle="Sistemin və kursların sizə verdiyi sertifikatlar" />

      {q.isLoading ? <div className="h-32 animate-pulse rounded-2xl bg-[#e8e8ed]" /> : null}
      {q.isError ? <p className="text-sm text-rose-600">Sertifikatlar yüklənmədi.</p> : null}

      {!q.isLoading && (q.data?.length ?? 0) === 0 ? (
        <div className={`${hig.card} p-6 text-[15px] text-[#6e6e73]`}>
          Hələ sertifikat yoxdur. İmtahan nəticələrinizə görə qazandığınız sertifikatlar burada görünəcək.
        </div>
      ) : null}

      {system.length ? (
        <>
          <h2 className="text-[13px] font-semibold uppercase tracking-[0.06em] text-[#6e6e73]">Sistem sertifikatları</h2>
          {list(system)}
        </>
      ) : null}
      {course.length ? (
        <>
          <h2 className="text-[13px] font-semibold uppercase tracking-[0.06em] text-[#6e6e73]">Kurs sertifikatları</h2>
          {list(course)}
        </>
      ) : null}
    </div>
  );
}
