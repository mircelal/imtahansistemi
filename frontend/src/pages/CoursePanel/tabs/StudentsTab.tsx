import { useQuery } from "@tanstack/react-query";
import { Link, useParams } from "react-router-dom";
import { listStudents } from "../../../api/courses";
import StudentsAddPanel from "../../../components/students/StudentsAddPanel";

export default function StudentsTab() {
  const { courseId } = useParams();
  const cid = Number(courseId);
  const listQ = useQuery({
    queryKey: ["course-students", cid],
    queryFn: () => listStudents(cid),
    enabled: Number.isFinite(cid) && cid > 0,
  });

  if (!Number.isFinite(cid) || cid <= 0) {
    return <p className="text-[15px] text-[#6e6e73]">Kurs seçilməyib.</p>;
  }

  const rows = listQ.data ?? [];

  return (
    <div className="space-y-5">
      <StudentsAddPanel
        courseId={cid}
        onSuccess={() => {
          void listQ.refetch();
        }}
      />

      <section className="overflow-hidden rounded-[20px] bg-white shadow-[0_1px_2px_rgb(0_0_0/0.06)]">
        <div className="flex items-center justify-between gap-3 px-5 py-4">
          <h2 className="text-[17px] font-semibold text-[#1d1d1f]">Şagirdlər</h2>
          <Link to={`/students?course=${cid}`} className="text-[14px] font-medium text-[#007aff]">
            Tam siyahı
          </Link>
        </div>
        {listQ.isLoading ? (
          <p className="border-t border-[#f2f2f7] px-5 py-5 text-[15px] text-[#6e6e73]">Yüklənir…</p>
        ) : listQ.isError ? (
          <p className="border-t border-[#f2f2f7] px-5 py-5 text-[15px] text-[#d70015]">Siyahı yüklənmədi.</p>
        ) : rows.length === 0 ? (
          <p className="border-t border-[#f2f2f7] px-5 py-5 text-[15px] text-[#6e6e73]">
            Hələ şagird yoxdur. Yuxarıdan ad yazıb əlavə edin — OMR kodu boş qalsa sistem özü verir.
          </p>
        ) : (
          <div className="overflow-x-auto border-t border-[#f2f2f7]">
            <table className="min-w-full text-left text-[15px]">
              <thead className="text-[13px] font-medium text-[#6e6e73]">
                <tr>
                  <th className="px-5 py-2.5 font-medium">Kod</th>
                  <th className="px-5 py-2.5 font-medium">Ad</th>
                  <th className="px-5 py-2.5 font-medium">Sinif</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((r) => (
                  <tr key={r.id} className="border-t border-[#f2f2f7]">
                    <td className="whitespace-nowrap px-5 py-3 font-mono text-[13px] font-semibold">{r.student_number}</td>
                    <td className="px-5 py-3">{r.full_name}</td>
                    <td className="px-5 py-3 text-[#6e6e73]">{r.grade_level ?? "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
