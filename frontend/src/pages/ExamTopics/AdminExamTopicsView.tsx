import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { listCourses } from "../../api/courses";
import { listExamSessions } from "../../api/examSessions";
import {
  adminCreateTopicPack,
  adminDeleteTopicPack,
  adminListTopicPacks,
  adminUpdateTopicPack,
  aiStructureTopics,
  listPosterThemes,
  type AdminTopicPack,
  type StructuredTopics,
} from "../../api/examTopics";
import { getApiErrorMessage } from "../../api/answerSheets";
import Badge from "../../components/ui/Badge";
import Button from "../../components/ui/Button";
import Card from "../../components/ui/Card";
import PageHeader from "../../components/ui/PageHeader";
import PosterPreviewModal from "./PosterPreviewModal";

type FormState = {
  id: number | null;
  title: string;
  subtitle: string;
  sessionId: string;
  gradeLevel: string;
  examDateLabel: string;
  rawText: string;
  structured: StructuredTopics | null;
  defaultTheme: string;
  targetAllCourses: boolean;
  courseIds: number[];
  isPublished: boolean;
};

const EMPTY_FORM: FormState = {
  id: null,
  title: "",
  subtitle: "",
  sessionId: "",
  gradeLevel: "",
  examDateLabel: "",
  rawText: "",
  structured: null,
  defaultTheme: "emerald_gold",
  targetAllCourses: true,
  courseIds: [],
  isPublished: true,
};

export default function AdminExamTopicsView() {
  const qc = useQueryClient();
  const [form, setForm] = useState<FormState>(EMPTY_FORM);
  const [msg, setMsg] = useState<{ text: string; tone: "ok" | "err" } | null>(null);
  const [previewPack, setPreviewPack] = useState<AdminTopicPack | null>(null);

  const packsQ = useQuery({ queryKey: ["exam-topics-admin"], queryFn: adminListTopicPacks });
  const themesQ = useQuery({ queryKey: ["exam-topics-themes"], queryFn: listPosterThemes });
  const coursesQ = useQuery({ queryKey: ["courses"], queryFn: listCourses });
  const sessionsQ = useQuery({ queryKey: ["exam-sessions"], queryFn: () => listExamSessions() });

  const themes = themesQ.data ?? [];
  const courses = (coursesQ.data ?? []).filter((c) => c.is_active !== false);

  const aiMut = useMutation({
    mutationFn: () =>
      aiStructureTopics({
        raw_text: form.rawText,
        title: form.title || undefined,
        grade_level: form.gradeLevel ? Number(form.gradeLevel) : undefined,
      }),
    onSuccess: (res) => {
      setForm((prev) => ({
        ...prev,
        structured: res.structured,
        title: prev.title.trim() ? prev.title : res.structured.headline,
      }));
      setMsg({
        text: res.used_ai
          ? "AI (ChatGPT) mövzuları səliqəli struktura saldı — aşağıda yoxlayıb saxlaya bilərsiniz."
          : "Mövzular avtomatik bölmələrə ayrıldı — aşağıda yoxlayıb saxlaya bilərsiniz.",
        tone: "ok",
      });
    },
    onError: (e) => setMsg({ text: getApiErrorMessage(e), tone: "err" }),
  });

  const saveMut = useMutation({
    mutationFn: async () => {
      const payload = {
        title: form.title.trim(),
        subtitle: form.subtitle.trim() || null,
        session_id: form.sessionId ? Number(form.sessionId) : null,
        grade_level: form.gradeLevel ? Number(form.gradeLevel) : null,
        exam_date_label: form.examDateLabel.trim() || null,
        raw_text: form.rawText,
        structured_json: form.structured ?? undefined,
        default_theme: form.defaultTheme,
        target_all_courses: form.targetAllCourses,
        course_ids: form.targetAllCourses ? [] : form.courseIds,
        is_published_to_courses: form.isPublished,
      };
      if (form.id) return adminUpdateTopicPack(form.id, payload);
      return adminCreateTopicPack(payload);
    },
    onSuccess: async (saved) => {
      await qc.invalidateQueries({ queryKey: ["exam-topics-admin"] });
      setForm(EMPTY_FORM);
      setMsg({ text: `«${saved.title}» saxlanıldı.`, tone: "ok" });
      setPreviewPack(saved);
    },
    onError: (e) => setMsg({ text: getApiErrorMessage(e), tone: "err" }),
  });

  const togglePublishMut = useMutation({
    mutationFn: (p: AdminTopicPack) =>
      adminUpdateTopicPack(p.id, { is_published_to_courses: !p.is_published_to_courses }),
    onSuccess: async () => {
      await qc.invalidateQueries({ queryKey: ["exam-topics-admin"] });
    },
    onError: (e) => setMsg({ text: getApiErrorMessage(e), tone: "err" }),
  });

  const delMut = useMutation({
    mutationFn: adminDeleteTopicPack,
    onSuccess: async () => {
      await qc.invalidateQueries({ queryKey: ["exam-topics-admin"] });
      setMsg({ text: "Mövzu paketi silindi.", tone: "ok" });
    },
    onError: (e) => setMsg({ text: getApiErrorMessage(e), tone: "err" }),
  });

  const startEdit = (p: AdminTopicPack) => {
    setMsg(null);
    setForm({
      id: p.id,
      title: p.title,
      subtitle: p.subtitle ?? "",
      sessionId: p.session_id ? String(p.session_id) : "",
      gradeLevel: p.grade_level ? String(p.grade_level) : "",
      examDateLabel: p.exam_date_label ?? "",
      rawText: p.raw_text,
      structured: p.structured_json,
      defaultTheme: p.default_theme,
      targetAllCourses: p.target_all_courses,
      courseIds: p.course_ids,
      isPublished: p.is_published_to_courses,
    });
    window.scrollTo({ top: 0, behavior: "smooth" });
  };

  const toggleCourseId = (cid: number) => {
    setForm((prev) => ({
      ...prev,
      courseIds: prev.courseIds.includes(cid)
        ? prev.courseIds.filter((x) => x !== cid)
        : [...prev.courseIds, cid],
    }));
  };

  return (
    <div className="page-container-wide space-y-5">
      <PageHeader
        title="İmtahan mövzuları"
        subtitle="Mövzunu mətn kimi yazın — AI səliqəli struktura salsın, hər kurs öz loqosu, ünvanı və nömrəsi ilə hazır brendli foto (PNG) alsın və şagirdlərinə açsın."
      />

      {msg ? (
        <p className={`text-[13px] font-medium ${msg.tone === "err" ? "text-[#d70015]" : "text-[#248a3d]"}`}>
          {msg.text}
        </p>
      ) : null}

      <Card className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-[16px] font-semibold text-[#1d1d1f]">
            {form.id ? `Mövzu paketini redaktə et (#${form.id})` : "Yeni imtahan mövzusu yarat"}
          </h2>
          {form.id ? (
            <Button type="button" size="sm" variant="secondary" onClick={() => setForm(EMPTY_FORM)}>
              Yeni paketə keç
            </Button>
          ) : null}
        </div>

        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <label className="text-[12px] font-medium text-[#6e6e73] sm:col-span-2">
            Başlıq *
            <input
              type="text"
              value={form.title}
              onChange={(e) => setForm({ ...form, title: e.target.value })}
              placeholder="Məs: Yanvar Sınaq İmtahanı — 9-cu sinif mövzuları"
              className="mt-1 min-h-10 w-full rounded-[10px] border border-slate-200 bg-[#f9f9fb] px-3 text-[14px] text-[#1d1d1f]"
            />
          </label>
          <label className="text-[12px] font-medium text-[#6e6e73]">
            Sinif
            <select
              value={form.gradeLevel}
              onChange={(e) => setForm({ ...form, gradeLevel: e.target.value })}
              className="mt-1 min-h-10 w-full rounded-[10px] border border-slate-200 bg-[#f9f9fb] px-3 text-[14px] text-[#1d1d1f]"
            >
              <option value="">Ümumi (bütün siniflər)</option>
              {[1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11].map((g) => (
                <option key={g} value={String(g)}>
                  {g}-ci sinif
                </option>
              ))}
            </select>
          </label>
          <label className="text-[12px] font-medium text-[#6e6e73]">
            İmtahan tarixi (poster üzərində)
            <input
              type="text"
              value={form.examDateLabel}
              onChange={(e) => setForm({ ...form, examDateLabel: e.target.value })}
              placeholder="Məs: 25 Yanvar 2027"
              className="mt-1 min-h-10 w-full rounded-[10px] border border-slate-200 bg-[#f9f9fb] px-3 text-[14px] text-[#1d1d1f]"
            />
          </label>
          <label className="text-[12px] font-medium text-[#6e6e73] sm:col-span-2">
            Alt başlıq (istəyə bağlı)
            <input
              type="text"
              value={form.subtitle}
              onChange={(e) => setForm({ ...form, subtitle: e.target.value })}
              placeholder="Məs: Buraxılış imtahanı formatında ümumi sınaq"
              className="mt-1 min-h-10 w-full rounded-[10px] border border-slate-200 bg-[#f9f9fb] px-3 text-[14px] text-[#1d1d1f]"
            />
          </label>
          <label className="text-[12px] font-medium text-[#6e6e73]">
            Sessiyaya bağla (istəyə bağlı)
            <select
              value={form.sessionId}
              onChange={(e) => setForm({ ...form, sessionId: e.target.value })}
              className="mt-1 min-h-10 w-full rounded-[10px] border border-slate-200 bg-[#f9f9fb] px-3 text-[14px] text-[#1d1d1f]"
            >
              <option value="">Sessiya seçilməyib</option>
              {(sessionsQ.data ?? []).map((s) => (
                <option key={s.id} value={String(s.id)}>
                  {s.title}
                </option>
              ))}
            </select>
          </label>
          <label className="text-[12px] font-medium text-[#6e6e73]">
            Standart poster dizaynı
            <select
              value={form.defaultTheme}
              onChange={(e) => setForm({ ...form, defaultTheme: e.target.value })}
              className="mt-1 min-h-10 w-full rounded-[10px] border border-slate-200 bg-[#f9f9fb] px-3 text-[14px] text-[#1d1d1f]"
            >
              {themes.map((t) => (
                <option key={t.key} value={t.key}>
                  {t.label}
                </option>
              ))}
            </select>
          </label>
        </div>

        <div className="space-y-2">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <label className="text-[12px] font-medium text-[#6e6e73]">
              Mövzu mətni (Word / WhatsApp-dan birbaşa yapışdırın) *
            </label>
            <Button
              type="button"
              size="sm"
              variant="secondary"
              disabled={!form.rawText.trim() || aiMut.isPending}
              onClick={() => aiMut.mutate()}
            >
              {aiMut.isPending ? "AI hazırlayır…" : "AI (ChatGPT) ilə posterə uyğun strukturlaşdır"}
            </Button>
          </div>
          <textarea
            rows={7}
            value={form.rawText}
            onChange={(e) => setForm({ ...form, rawText: e.target.value })}
            placeholder={"Riyaziyyat:\n- Natural ədədlər\n- Adi və onluq kəsrlər\n- Nisbət, tənasüb, faiz\n\nAzərbaycan dili:\n- Fonetika\n- Leksika"}
            className="w-full rounded-[12px] border border-slate-200 bg-[#f9f9fb] p-3 text-[14px] text-[#1d1d1f]"
          />
        </div>

        {form.structured && form.structured.sections.length > 0 ? (
          <div className="space-y-2 rounded-[14px] border border-emerald-200 bg-emerald-50/50 p-3.5">
            <div className="flex items-center justify-between">
              <p className="text-[13px] font-semibold text-emerald-900">
                Poster strukturu hazırdır ({form.structured.sections.length} bölmə)
              </p>
              <button
                type="button"
                className="text-[12px] text-[#6e6e73] hover:text-[#1d1d1f]"
                onClick={() => setForm({ ...form, structured: null })}
              >
                Sıfırla
              </button>
            </div>
            <div className="grid gap-2 sm:grid-cols-2">
              {form.structured.sections.map((sec, i) => (
                <div key={i} className="rounded-[10px] bg-white p-2.5 shadow-2xs">
                  <p className="text-[13px] font-semibold text-[#1d1d1f]">{sec.subject}</p>
                  <ul className="mt-1 list-disc space-y-0.5 pl-4 text-[12px] text-[#3a3a3c]">
                    {sec.items.map((it, j) => (
                      <li key={j}>{it}</li>
                    ))}
                  </ul>
                </div>
              ))}
            </div>
          </div>
        ) : null}

        <div className="space-y-2 rounded-[12px] bg-[#f2f2f7] p-3.5">
          <div className="flex flex-wrap items-center gap-4">
            <label className="inline-flex cursor-pointer items-center gap-2 text-[13px] font-medium text-[#1d1d1f]">
              <input
                type="checkbox"
                checked={form.targetAllCourses}
                onChange={(e) => setForm({ ...form, targetAllCourses: e.target.checked })}
                className="h-4 w-4 accent-[#007aff]"
              />
              <span>Bütün kurslara aç</span>
            </label>
            <label className="inline-flex cursor-pointer items-center gap-2 text-[13px] font-medium text-[#1d1d1f]">
              <input
                type="checkbox"
                checked={form.isPublished}
                onChange={(e) => setForm({ ...form, isPublished: e.target.checked })}
                className="h-4 w-4 accent-[#248a3d]"
              />
              <span>Dərhal menecerlərə göstər</span>
            </label>
          </div>
          {!form.targetAllCourses ? (
            <div className="flex flex-wrap gap-2 pt-1">
              {courses.map((c) => {
                const on = form.courseIds.includes(c.id);
                return (
                  <button
                    key={c.id}
                    type="button"
                    onClick={() => toggleCourseId(c.id)}
                    className={`rounded-[9px] px-2.5 py-1 text-[12px] font-semibold transition ${
                      on ? "bg-[#007aff] text-white" : "bg-white text-[#1d1d1f] ring-1 ring-slate-200"
                    }`}
                  >
                    {c.name}
                  </button>
                );
              })}
            </div>
          ) : null}
        </div>

        <div className="flex items-center gap-2">
          <Button
            type="button"
            disabled={!form.title.trim() || !form.rawText.trim() || saveMut.isPending}
            onClick={() => saveMut.mutate()}
          >
            {saveMut.isPending ? "Saxlanır…" : form.id ? "Dəyişikliyi saxla" : "Yadda saxla və Posterə bax"}
          </Button>
        </div>
      </Card>

      <Card className="space-y-3">
        <h2 className="text-[16px] font-semibold text-[#1d1d1f]">
          Yaradılmış mövzu paketləri ({packsQ.data?.length ?? 0})
        </h2>
        {packsQ.isLoading ? (
          <p className="text-[13px] text-[#6e6e73]">Yüklənir…</p>
        ) : (packsQ.data ?? []).length === 0 ? (
          <p className="text-[13px] text-[#6e6e73]">Hələ mövzu paketi yaradılmayıb.</p>
        ) : (
          <div className="space-y-2.5">
            {(packsQ.data ?? []).map((p) => (
              <div
                key={p.id}
                className="flex flex-wrap items-center justify-between gap-3 rounded-[14px] border border-slate-100 bg-[#f9f9fb] p-3.5"
              >
                <div className="min-w-0 space-y-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <p className="text-[15px] font-semibold text-[#1d1d1f]">{p.title}</p>
                    {p.grade_level ? <Badge variant="info">{p.grade_level}-ci sinif</Badge> : null}
                    <Badge variant={p.is_published_to_courses ? "success" : "neutral"}>
                      {p.is_published_to_courses ? "Menecerlərə açıq" : "Qaralama"}
                    </Badge>
                    <Badge variant="neutral">
                      {p.target_all_courses ? "Bütün kurslar" : `${p.course_ids.length} kurs`}
                    </Badge>
                    {p.opened_courses_count > 0 ? (
                      <Badge variant="success">
                        {p.opened_courses_count} kurs şagirdlərə açıb
                      </Badge>
                    ) : null}
                  </div>
                  <p className="text-[12px] text-[#6e6e73]">
                    {p.structured_json.sections.map((s) => `${s.subject} (${s.items.length})`).join(" · ") || "Mövzu yoxdur"}
                    {p.exam_date_label ? ` · ${p.exam_date_label}` : ""}
                  </p>
                </div>

                <div className="flex flex-wrap items-center gap-1.5">
                  <Button type="button" size="sm" onClick={() => setPreviewPack(p)}>
                    Brendli Foto
                  </Button>
                  <Button
                    type="button"
                    size="sm"
                    variant="secondary"
                    onClick={() => togglePublishMut.mutate(p)}
                  >
                    {p.is_published_to_courses ? "Bağla" : "Menecerlərə aç"}
                  </Button>
                  <Button type="button" size="sm" variant="secondary" onClick={() => startEdit(p)}>
                    Redaktə
                  </Button>
                  <Button
                    type="button"
                    size="sm"
                    variant="secondary"
                    onClick={() => {
                      if (window.confirm(`«${p.title}» silinsin?`)) delMut.mutate(p.id);
                    }}
                  >
                    Sil
                  </Button>
                </div>
              </div>
            ))}
          </div>
        )}
      </Card>

      {previewPack ? (
        <PosterPreviewModal
          role="admin"
          packId={previewPack.id}
          title={previewPack.title}
          initialTheme={previewPack.default_theme}
          initialCourseId={courses[0]?.id}
          courses={courses.map((c) => ({ id: c.id, name: c.name }))}
          themes={themes}
          onClose={() => setPreviewPack(null)}
        />
      ) : null}
    </div>
  );
}
