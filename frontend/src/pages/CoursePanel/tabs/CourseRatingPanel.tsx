import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { getCourseRating, type CourseRating } from "../../../api/courses";

type Kind = CourseRating["groups"][number]["kind"];
const KINDS: [Kind, string][] = [
  ["course", "Kurs daxilində"],
  ["grade", "Sinif üzrə"],
  ["subject", "Fənn üzrə"],
  ["category", "İmtahan növü üzrə"],
];
const day = (iso: string) => iso.split("-").reverse().join(".");

export default function CourseRatingPanel({ courseId }: { courseId: number }) {
  const q = useQuery({ queryKey: ["course-rating", courseId], queryFn: () => getCourseRating(courseId) });
  const [kind, setKind] = useState<Kind>("course");
  const [idx, setIdx] = useState(0);
  const d = q.data;
  const groups = (d?.groups ?? []).filter((g) => g.kind === kind);
  const g = groups[idx] ?? groups[0];

  return (
    <section className="space-y-3 rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
      <div>
        <h2 className="text-lg font-semibold text-slate-900">Reytinq</h2>
        {d?.exam_title ? (
          <p className="text-sm text-slate-600">
            Son imtahan: <b>{d.exam_title}</b>
            {d.held_on ? ` (${day(d.held_on)})` : ""}. Reytinq yalnız bu kursun iştirakçıları arasında, bu kursdan alınan imtahanların mövsümi xalları ilə hesablanır.
          </p>
        ) : null}
      </div>
      {q.isLoading ? <p className="text-sm text-slate-600">Yüklənir…</p> : null}
      {q.isError ? <p className="text-sm text-red-600">Reytinq yüklənmədi.</p> : null}
      {d && !d.active ? <p className="text-sm text-slate-600">Reytinq {day(d.starts_on)} tarixində başlayır.</p> : null}
      {d?.active && !d.groups.length ? (
        <p className="text-sm text-slate-600">Bu mövsüm kursdan bilet alan şagirdlərin nəticəsi hələ yoxdur.</p>
      ) : null}
      {d?.groups.length ? (
        <>
          <div className="flex flex-wrap items-center gap-2">
            {KINDS.map(([k, label]) => (
              <button
                key={k}
                type="button"
                aria-pressed={k === kind}
                onClick={() => {
                  setKind(k);
                  setIdx(0);
                }}
                className={`rounded-lg border px-3 py-1.5 text-sm font-medium ${
                  k === kind ? "border-brand bg-brand text-white" : "border-slate-300 text-slate-700 hover:bg-slate-50"
                }`}
              >
                {label}
              </button>
            ))}
            {groups.length > 1 ? (
              <select
                aria-label="Qrup"
                className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm"
                value={groups.indexOf(g)}
                onChange={(e) => setIdx(Number(e.target.value))}
              >
                {groups.map((x, i) => (
                  <option key={i} value={i}>
                    {x.title}
                  </option>
                ))}
              </select>
            ) : null}
          </div>
          {g ? (
            <>
              <p className="text-sm text-slate-600">
                {g.title} · {g.total} iştirakçı arasında yer
              </p>
              <div className="max-h-[28rem] overflow-auto">
                <table className="min-w-full text-left text-sm">
                  <thead className="sticky top-0 bg-white">
                    <tr className="border-b border-slate-200 text-xs uppercase tracking-wide text-slate-500">
                      <th className="px-3 py-2">Yer</th>
                      <th className="px-3 py-2">Şagird</th>
                      <th className="px-3 py-2 text-right">Xal</th>
                    </tr>
                  </thead>
                  <tbody>
                    {g.rows.map((r) => (
                      <tr key={r.student_id} className="border-b border-slate-100 last:border-0">
                        <td className="px-3 py-2 font-semibold tabular-nums text-brand">#{r.rank}</td>
                        <td className="px-3 py-2">
                          <span className="font-medium text-slate-900">{r.full_name}</span>{" "}
                          <span className="text-xs text-slate-500">{r.student_number ?? ""}</span>
                        </td>
                        <td className="px-3 py-2 text-right tabular-nums">{r.points}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </>
          ) : (
            <p className="text-sm text-slate-600">Bu bölmə üçün məlumat yoxdur.</p>
          )}
        </>
      ) : null}
    </section>
  );
}
