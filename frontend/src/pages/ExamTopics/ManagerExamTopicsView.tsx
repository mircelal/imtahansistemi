import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  courseListTopicPacks,
  courseUpdateTopicPack,
  listPosterThemes,
  type CourseTopicPack,
} from "../../api/examTopics";
import { getApiErrorMessage } from "../../api/answerSheets";
import Badge from "../../components/ui/Badge";
import Button from "../../components/ui/Button";
import Card from "../../components/ui/Card";
import PageHeader from "../../components/ui/PageHeader";
import PosterPreviewModal from "./PosterPreviewModal";

export default function ManagerExamTopicsView() {
  const qc = useQueryClient();
  const [msg, setMsg] = useState<{ text: string; tone: "ok" | "err" } | null>(null);
  const [previewPack, setPreviewPack] = useState<CourseTopicPack | null>(null);
  const [noteDrafts, setNoteDrafts] = useState<Record<number, string>>({});

  const packsQ = useQuery({ queryKey: ["exam-topics-course"], queryFn: () => courseListTopicPacks() });
  const themesQ = useQuery({ queryKey: ["exam-topics-themes"], queryFn: listPosterThemes });
  const themes = themesQ.data ?? [];

  const patchMut = useMutation({
    mutationFn: ({
      packId,
      payload,
    }: {
      packId: number;
      payload: { is_open_to_students?: boolean; poster_theme?: string; custom_note?: string | null };
    }) => courseUpdateTopicPack(packId, payload),
    onSuccess: async (updated) => {
      await qc.invalidateQueries({ queryKey: ["exam-topics-course"] });
      setMsg({
        text: updated.is_open_to_students
          ? `«${updated.title}» şagirdlərə açıldı və poster yeniləndi.`
          : `«${updated.title}» yeniləndi.`,
        tone: "ok",
      });
    },
    onError: (e) => setMsg({ text: getApiErrorMessage(e), tone: "err" }),
  });

  const first = packsQ.data?.[0];

  return (
    <div className="page-container-wide space-y-5">
      <PageHeader
        title="İmtahan mövzuları"
        subtitle="Administratorun göndərdiyi imtahan mövzularını kursunuzun loqosu, ünvanı və nömrəsi ilə brendli foto kimi yükləyin və kursunuzdan bilet alan şagirdlərə açın."
      />

      {first ? (
        <div className="flex flex-wrap items-center gap-2 rounded-[14px] bg-[#f2f2f7] px-4 py-2.5 text-[13px] text-[#3a3a3c]">
          <span className="font-semibold text-[#1d1d1f]">Kurs brendiniz:</span>
          <span>{first.course_name}</span>
          <span>·</span>
          <span>{first.course_has_logo ? "Loqo hazırdır ✓" : "Loqo yüklənməyib"}</span>
          {first.course_address ? <span>· 📍 {first.course_address}</span> : null}
          {first.course_phone ? <span>· 📞 {first.course_phone}</span> : null}
        </div>
      ) : null}

      {msg ? (
        <p className={`text-[13px] font-medium ${msg.tone === "err" ? "text-[#d70015]" : "text-[#248a3d]"}`}>
          {msg.text}
        </p>
      ) : null}

      {packsQ.isLoading ? (
        <Card>
          <p className="text-[14px] text-[#6e6e73]">Mövzular yüklənir…</p>
        </Card>
      ) : (packsQ.data ?? []).length === 0 ? (
        <Card>
          <p className="text-[14px] text-[#6e6e73]">
            Administrator tərəfindən kursunuza açılmış imtahan mövzusu hələ yoxdur.
          </p>
        </Card>
      ) : (
        <div className="space-y-4">
          {(packsQ.data ?? []).map((p) => {
            const noteVal = noteDrafts[p.id] ?? p.custom_note ?? "";
            return (
              <Card key={p.id} className="space-y-4">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div className="space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <h2 className="text-[17px] font-semibold text-[#1d1d1f]">{p.title}</h2>
                      {p.grade_level ? <Badge variant="info">{p.grade_level}-ci sinif</Badge> : null}
                      {p.exam_date_label ? <Badge variant="neutral">{p.exam_date_label}</Badge> : null}
                      <Badge variant={p.is_open_to_students ? "success" : "warning"}>
                        {p.is_open_to_students ? "Şagirdlərə açıqdır ✓" : "Şagirdlərə bağlıdır"}
                      </Badge>
                    </div>
                    {p.subtitle ? <p className="text-[13px] text-[#6e6e73]">{p.subtitle}</p> : null}
                  </div>

                  <div className="flex flex-wrap items-center gap-2">
                    <Button type="button" variant="secondary" onClick={() => setPreviewPack(p)}>
                      Brendli Foto (PNG)
                    </Button>
                    <Button
                      type="button"
                      disabled={patchMut.isPending}
                      onClick={() =>
                        patchMut.mutate({
                          packId: p.id,
                          payload: { is_open_to_students: !p.is_open_to_students },
                        })
                      }
                    >
                      {p.is_open_to_students ? "Şagirdlərdən gizlət" : "Şagirdlərə aç"}
                    </Button>
                  </div>
                </div>

                <div className="grid gap-2.5 sm:grid-cols-2 lg:grid-cols-3">
                  {p.structured_json.sections.map((sec, idx) => (
                    <div key={idx} className="rounded-[12px] border border-slate-100 bg-[#f9f9fb] p-3">
                      <p className="text-[13px] font-semibold text-[#1d1d1f]">{sec.subject}</p>
                      <ul className="mt-1.5 list-disc space-y-1 pl-4 text-[12px] text-[#3a3a3c]">
                        {sec.items.map((it, j) => (
                          <li key={j}>{it}</li>
                        ))}
                      </ul>
                    </div>
                  ))}
                </div>

                <div className="flex flex-wrap items-end gap-3 border-t border-slate-100 pt-3">
                  <label className="text-[12px] font-medium text-[#6e6e73]">
                    Poster dizaynı
                    <select
                      value={p.poster_theme}
                      onChange={(e) =>
                        patchMut.mutate({ packId: p.id, payload: { poster_theme: e.target.value } })
                      }
                      className="mt-1 block min-h-9 rounded-[9px] border border-slate-200 bg-[#f9f9fb] px-2.5 text-[13px] text-[#1d1d1f]"
                    >
                      {themes.map((t) => (
                        <option key={t.key} value={t.key}>
                          {t.label}
                        </option>
                      ))}
                    </select>
                  </label>

                  <label className="min-w-[240px] flex-1 text-[12px] font-medium text-[#6e6e73]">
                    Poster alt qeydi (istəyə bağlı — məs: qeydiyyat son tarixi)
                    <input
                      type="text"
                      value={noteVal}
                      onChange={(e) => setNoteDrafts({ ...noteDrafts, [p.id]: e.target.value })}
                      placeholder="Məs: Qeydiyyat üçün son gün 20 Yanvar"
                      className="mt-1 min-h-9 w-full rounded-[9px] border border-slate-200 bg-[#f9f9fb] px-2.5 text-[13px] text-[#1d1d1f]"
                    />
                  </label>

                  <Button
                    type="button"
                    size="sm"
                    variant="secondary"
                    disabled={patchMut.isPending}
                    onClick={() =>
                      patchMut.mutate({ packId: p.id, payload: { custom_note: noteVal } })
                    }
                  >
                    Qeydi saxla
                  </Button>
                </div>
              </Card>
            );
          })}
        </div>
      )}

      {previewPack ? (
        <PosterPreviewModal
          role="course"
          packId={previewPack.id}
          title={previewPack.title}
          initialTheme={previewPack.poster_theme}
          customNote={noteDrafts[previewPack.id] ?? previewPack.custom_note ?? undefined}
          themes={themes}
          onClose={() => setPreviewPack(null)}
        />
      ) : null}
    </div>
  );
}
