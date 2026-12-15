import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { listStudents } from "../../../api/courses";
import { deleteStudent } from "../../../api/studentsAdmin";
import StudentsAddPanel from "../../../components/students/StudentsAddPanel";

export default function StudentsTab() {
  const { courseId } = useParams();
  const cid = Number(courseId);
  const qc = useQueryClient();
  const [selectedIds, setSelectedIds] = useState<Set<number>>(() => new Set());

  const listQ = useQuery({
    queryKey: ["course-students", cid],
    queryFn: () => listStudents(cid),
    enabled: Number.isFinite(cid) && cid > 0,
  });

  const rows = listQ.data ?? [];

  const allSelected = rows.length > 0 && rows.every((r) => selectedIds.has(r.id));

  const toggleOne = (id: number) => {
    setSelectedIds((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  const toggleAll = () => {
    setSelectedIds((prev) => {
      if (rows.length > 0 && rows.every((r) => prev.has(r.id))) return new Set();
      return new Set(rows.map((r) => r.id));
    });
  };

  const deleteMut = useMutation({
    mutationFn: async (ids: number[]) => {
      const errors: string[] = [];
      for (const id of ids) {
        try {
          await deleteStudent(cid, id);
        } catch (err) {
          const name = rows.find((r) => r.id === id)?.full_name ?? `#${id}`;
          const detail =
            typeof err === "object" &&
            err &&
            "response" in err &&
            typeof (err as { response?: { data?: { detail?: unknown } } }).response?.data?.detail === "string"
              ? (err as { response: { data: { detail: string } } }).response.data.detail
              : "silinmədi";
          errors.push(`«${name}»: ${detail}`);
        }
      }
      if (errors.length) throw new Error(errors.join("\n"));
    },
    onSuccess: async () => {
      setSelectedIds(new Set());
      await qc.invalidateQueries({ queryKey: ["course-students", cid] });
    },
    onError: (err: unknown) => {
      window.alert(err instanceof Error ? err.message : "Şagirdlər silinmədi");
      void qc.invalidateQueries({ queryKey: ["course-students", cid] });
    },
  });

  const selectedCount = selectedIds.size;
  const selectedLabel = useMemo(() => `${selectedCount} seçildi`, [selectedCount]);

  if (!Number.isFinite(cid) || cid <= 0) {
    return <p className="text-[15px] text-[#6e6e73]">Kurs seçilməyib.</p>;
  }

  return (
    <div className="space-y-5">
      <StudentsAddPanel
        courseId={cid}
        onSuccess={() => {
          void listQ.refetch();
        }}
      />

      <section className="overflow-hidden rounded-[20px] bg-white shadow-[0_1px_2px_rgb(0_0_0/0.06)]">
        <div className="flex flex-wrap items-center justify-between gap-3 px-5 py-4">
          <h2 className="text-[17px] font-semibold text-[#1d1d1f]">Şagirdlər</h2>
          <Link to={`/students?course=${cid}`} className="text-[14px] font-medium text-[#007aff]">
            Tam siyahı
          </Link>
        </div>

        {rows.length > 0 ? (
          <div className="flex flex-wrap items-center gap-3 border-t border-[#f2f2f7] bg-[#f2f2f7]/60 px-5 py-3">
            <label className="inline-flex items-center gap-2 text-[14px] text-[#1d1d1f]">
              <input
                type="checkbox"
                className="h-5 w-5 accent-[#007aff]"
                checked={allSelected}
                onChange={toggleAll}
              />
              Hamısını seç
            </label>
            <span className="text-[13px] text-[#6e6e73]">{selectedLabel}</span>
            <button
              type="button"
              className="ml-auto inline-flex min-h-10 items-center justify-center rounded-[10px] bg-[#ff3b30] px-3 text-[14px] font-semibold text-white disabled:opacity-40"
              disabled={selectedCount === 0 || deleteMut.isPending}
              onClick={() => {
                if (window.confirm(`${selectedCount} şagird silinsin?`)) {
                  deleteMut.mutate(Array.from(selectedIds));
                }
              }}
            >
              {deleteMut.isPending ? "Silinir…" : "Seçilənləri sil"}
            </button>
          </div>
        ) : null}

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
                  <th className="w-12 px-5 py-2.5 font-medium" />
                  <th className="px-5 py-2.5 font-medium">Kod</th>
                  <th className="px-5 py-2.5 font-medium">Ad</th>
                  <th className="px-5 py-2.5 font-medium">Sinif</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((r) => (
                  <tr key={r.id} className="border-t border-[#f2f2f7]">
                    <td className="px-5 py-3">
                      <input
                        type="checkbox"
                        className="h-5 w-5 accent-[#007aff]"
                        checked={selectedIds.has(r.id)}
                        onChange={() => toggleOne(r.id)}
                        aria-label={`${r.full_name} seç`}
                      />
                    </td>
                    <td className="whitespace-nowrap px-5 py-3 font-mono text-[13px] font-semibold">
                      {r.student_number}
                    </td>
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
