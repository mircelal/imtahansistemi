import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  listPosterThemes,
  studentListTopicPacks,
  studentSaveTopicProgress,
  type StudentTopicPack,
} from "../../api/examTopics";
import Badge from "../../components/ui/Badge";
import Button from "../../components/ui/Button";
import Card from "../../components/ui/Card";
import PageHeader from "../../components/ui/PageHeader";
import PosterPreviewModal from "./PosterPreviewModal";

export default function StudentExamTopicsPage() {
  const qc = useQueryClient();
  const [previewPack, setPreviewPack] = useState<StudentTopicPack | null>(null);
  const packsQ = useQuery({ queryKey: ["exam-topics-student"], queryFn: studentListTopicPacks });
  const themesQ = useQuery({ queryKey: ["exam-topics-themes"], queryFn: listPosterThemes });

  const progressMut = useMutation({
    mutationFn: ({ packId, checkedKeys }: { packId: number; checkedKeys: string[] }) =>
      studentSaveTopicProgress(packId, checkedKeys),
    onMutate: async ({ packId, checkedKeys }) => {
      await qc.cancelQueries({ queryKey: ["exam-topics-student"] });
      const prev = qc.getQueryData<StudentTopicPack[]>(["exam-topics-student"]);
      qc.setQueryData<StudentTopicPack[]>(["exam-topics-student"], (old) =>
        (old ?? []).map((p) => (p.id === packId ? { ...p, checked_keys: checkedKeys } : p))
      );
      return { prev };
    },
    onError: (_e, _v, ctx) => {
      if (ctx?.prev) qc.setQueryData(["exam-topics-student"], ctx.prev);
    },
    onSettled: () => {
      void qc.invalidateQueries({ queryKey: ["exam-topics-student"] });
    },
  });

  const toggleItem = (pack: StudentTopicPack, key: string) => {
    const set = new Set(pack.checked_keys);
    if (set.has(key)) set.delete(key);
    else set.add(key);
    progressMut.mutate({ packId: pack.id, checkedKeys: Array.from(set) });
  };

  return (
    <div className="page-container-wide space-y-5">
      <PageHeader
        title="İmtahan mövzuları"
        subtitle="Bilet aldığınız imtahanların proqramı — oxuduğunuz mövzuları işarələyib hazırlıq faizinizi izləyin və posteri yükləyin."
      />

      {packsQ.isLoading ? (
        <Card>
          <p className="text-[14px] text-[#6e6e73]">Mövzular yüklənir…</p>
        </Card>
      ) : (packsQ.data ?? []).length === 0 ? (
        <Card>
          <p className="text-[14px] text-[#6e6e73]">
            Hazırda bilet aldığınız imtahanlar üçün açılmış mövzu yoxdur.
          </p>
        </Card>
      ) : (
        <div className="space-y-4">
          {(packsQ.data ?? []).map((p) => {
            const totalItems = p.structured_json.sections.reduce((acc, s) => acc + s.items.length, 0);
            const checkedSet = new Set(p.checked_keys);
            const doneCount = p.checked_keys.filter((k) => {
              const [si, ii] = k.split(":").map(Number);
              return Boolean(p.structured_json.sections[si]?.items[ii]);
            }).length;
            const pct = totalItems > 0 ? Math.round((doneCount / totalItems) * 100) : 0;

            return (
              <Card key={p.id} className="space-y-4">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div className="space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <h2 className="text-[17px] font-semibold text-[#1d1d1f]">{p.title}</h2>
                      {p.grade_level ? <Badge variant="info">{p.grade_level}-ci sinif</Badge> : null}
                      {p.exam_date_label ? <Badge variant="neutral">{p.exam_date_label}</Badge> : null}
                      <Badge variant={pct === 100 ? "success" : "neutral"}>
                        Hazırlıq: {doneCount}/{totalItems} ({pct}%)
                      </Badge>
                    </div>
                    {p.subtitle ? <p className="text-[13px] text-[#6e6e73]">{p.subtitle}</p> : null}
                    {p.custom_note ? (
                      <p className="text-[13px] font-medium text-[#0f766e]">{p.custom_note}</p>
                    ) : null}
                  </div>
                  <Button type="button" variant="secondary" onClick={() => setPreviewPack(p)}>
                    Mövzu Fotosu (PNG)
                  </Button>
                </div>

                <div className="h-2 w-full overflow-hidden rounded-full bg-slate-100">
                  <div
                    className="h-full rounded-full bg-[#248a3d] transition-all"
                    style={{ width: `${pct}%` }}
                  />
                </div>

                <div className="grid gap-3 sm:grid-cols-2">
                  {p.structured_json.sections.map((sec, si) => (
                    <div key={si} className="rounded-[14px] border border-slate-100 bg-[#f9f9fb] p-3.5">
                      <p className="mb-2 text-[14px] font-semibold text-[#1d1d1f]">{sec.subject}</p>
                      <div className="space-y-1.5">
                        {sec.items.map((it, ii) => {
                          const key = `${si}:${ii}`;
                          const checked = checkedSet.has(key);
                          return (
                            <label
                              key={key}
                              className="flex cursor-pointer items-start gap-2.5 rounded-[8px] px-1.5 py-1 hover:bg-white"
                            >
                              <input
                                type="checkbox"
                                checked={checked}
                                onChange={() => toggleItem(p, key)}
                                className="mt-0.5 h-4 w-4 shrink-0 accent-[#248a3d]"
                              />
                              <span
                                className={`text-[13px] ${
                                  checked ? "text-[#8e8e93] line-through" : "text-[#1d1d1f]"
                                }`}
                              >
                                {it}
                              </span>
                            </label>
                          );
                        })}
                      </div>
                    </div>
                  ))}
                </div>
              </Card>
            );
          })}
        </div>
      )}

      {previewPack ? (
        <PosterPreviewModal
          role="student"
          packId={previewPack.id}
          title={previewPack.title}
          initialTheme={previewPack.poster_theme}
          themes={themesQ.data ?? []}
          onClose={() => setPreviewPack(null)}
        />
      ) : null}
    </div>
  );
}
