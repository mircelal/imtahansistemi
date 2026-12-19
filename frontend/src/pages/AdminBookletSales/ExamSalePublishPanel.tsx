import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { addExamSessionChildren, createExamSession, getExamSession, listExamSessions } from "../../api/examSessions";
import { uploadExternalBooklet } from "../../api/exams";
import { listAdminSaleExams, patchAdminSaleExamPublish } from "../../api/adminExamPublish";
import { getApiErrorMessage } from "../../api/answerSheets";
import { examTypeLabel } from "../bookletSales/hierarchy";
import Card from "../../components/ui/Card";
import Button from "../../components/ui/Button";
import Badge from "../../components/ui/Badge";

const TYPES = [
  { slug: "buraxilis", label: "Buraxılış" },
  { slug: "blok", label: "Blok" },
  { slug: "sinif", label: "Sinif" },
  { slug: "custom", label: "Digər" },
];

export default function ExamSalePublishPanel() {
  const qc = useQueryClient();
  const [sessionTitle, setSessionTitle] = useState("");
  const [sessionId, setSessionId] = useState<number | "">("");
  const [examType, setExamType] = useState("buraxilis");
  const [grade, setGrade] = useState(9);
  const [language, setLanguage] = useState<"az" | "rus">("az");
  const [questionCount, setQuestionCount] = useState("30");
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const sessionsQ = useQuery({ queryKey: ["exam-sessions"], queryFn: () => listExamSessions() });
  const detailQ = useQuery({
    queryKey: ["exam-session", sessionId],
    queryFn: () => getExamSession(Number(sessionId)),
    enabled: sessionId !== "",
  });
  const examsQ = useQuery({
    queryKey: ["admin-sale-exams", sessionId, examType],
    queryFn: () =>
      listAdminSaleExams({
        session_id: sessionId === "" ? undefined : Number(sessionId),
        exam_type_slug: examType || undefined,
      }),
    enabled: sessionId !== "",
    retry: false,
  });

  const exams = useMemo(() => {
    const children = detailQ.data?.children ?? [];
    const published = new Map((examsQ.data ?? []).map((row) => [row.exam_id, row]));
    return children
      .filter((exam) => !examType || (exam.exam_category || "").toLowerCase() === examType)
      .map((exam) => ({
        exam,
        sale: published.get(exam.id),
      }));
  }, [detailQ.data, examsQ.data, examType]);

  const refresh = async () => {
    await Promise.all([
      qc.invalidateQueries({ queryKey: ["exam-sessions"] }),
      qc.invalidateQueries({ queryKey: ["exam-session", sessionId] }),
      qc.invalidateQueries({ queryKey: ["admin-sale-exams"] }),
    ]);
  };

  const createSessionMut = useMutation({
    mutationFn: () =>
      createExamSession({
        title: sessionTitle.trim(),
        grades: [],
        exam_category: examType,
        content_mode: "answer_key_only",
      }),
    onSuccess: async (res) => {
      setSessionId(res.session.id);
      setSessionTitle("");
      setMsg("Sessiya yaradıldı");
      setErr(null);
      await refresh();
    },
    onError: (e) => setErr(getApiErrorMessage(e) || "Sessiya yaradılmadı"),
  });

  const createExamMut = useMutation({
    mutationFn: () =>
      addExamSessionChildren(Number(sessionId), {
        grades: [
          {
            grade_level: grade,
            language_section: language,
            exam_category: examType,
            question_count: Number(questionCount) || 30,
          },
        ],
        question_count: Number(questionCount) || 30,
      }),
    onSuccess: async () => {
      setMsg("İmtahan yaradıldı. PDF istəyə bağlıdır.");
      setErr(null);
      await refresh();
    },
    onError: (e) => setErr(getApiErrorMessage(e) || "İmtahan yaradılmadı"),
  });

  const publishMut = useMutation({
    mutationFn: ({ examId, published }: { examId: number; published: boolean }) =>
      patchAdminSaleExamPublish(examId, published),
    onSuccess: async () => {
      setMsg("Satış statusu yeniləndi");
      setErr(null);
      await refresh();
    },
    onError: (e) => setErr(getApiErrorMessage(e) || "Yayımlanmadı"),
  });

  const uploadMut = useMutation({
    mutationFn: ({ examId, file }: { examId: number; file: File }) => uploadExternalBooklet(examId, file),
    onSuccess: async () => {
      setMsg("PDF imtahana bağlandı");
      setErr(null);
      await refresh();
    },
    onError: (e) => setErr(getApiErrorMessage(e) || "PDF yüklənmədi"),
  });

  return (
    <div className="space-y-4">
      <Card padding="none" className="space-y-3 p-4">
        <h2 className="text-[17px] font-semibold text-[#1d1d1f]">İmtahan yaratma və satışa yayımlama</h2>
        <p className="text-[14px] text-[#6e6e73]">
          PDF məcburi deyil. Yayımlanmış imtahanı kurs öz qiyməti ilə satışa çıxara bilər.
        </p>
        {msg ? <p className="text-[14px] text-[#1d1d1f]">{msg}</p> : null}
        {err ? <p className="text-[14px] text-[#ff3b30]">{err}</p> : null}
      </Card>

      <Card padding="none" className="grid gap-3 p-4 sm:grid-cols-[1fr_auto]">
        <label className="block">
          <span className="mb-1 block text-[13px] text-[#6e6e73]">1. Yeni sessiya</span>
          <input
            className="min-h-11 w-full rounded-[12px] border-0 bg-[#e8e8ed] px-3 text-[15px]"
            value={sessionTitle}
            onChange={(e) => setSessionTitle(e.target.value)}
            placeholder="Sessiya adı"
          />
        </label>
        <div className="flex items-end">
          <Button
            type="button"
            disabled={!sessionTitle.trim() || createSessionMut.isPending}
            onClick={() => createSessionMut.mutate()}
          >
            Sessiya yarat
          </Button>
        </div>
      </Card>

      <Card padding="none" className="grid gap-3 p-4 sm:grid-cols-2">
        <label className="block">
          <span className="mb-1 block text-[13px] text-[#6e6e73]">2. Sessiya</span>
          <select
            className="min-h-11 w-full rounded-[12px] border-0 bg-[#e8e8ed] px-3 text-[15px]"
            value={sessionId === "" ? "" : String(sessionId)}
            onChange={(e) => setSessionId(e.target.value ? Number(e.target.value) : "")}
          >
            <option value="">Seçin</option>
            {(sessionsQ.data ?? []).map((s) => (
              <option key={s.id} value={s.id}>
                {s.title}
              </option>
            ))}
          </select>
        </label>
        <label className="block">
          <span className="mb-1 block text-[13px] text-[#6e6e73]">3. İmtahan növü</span>
          <select
            className="min-h-11 w-full rounded-[12px] border-0 bg-[#e8e8ed] px-3 text-[15px]"
            value={examType}
            onChange={(e) => setExamType(e.target.value)}
          >
            {TYPES.map((t) => (
              <option key={t.slug} value={t.slug}>
                {t.label}
              </option>
            ))}
          </select>
        </label>
        <label className="block">
          <span className="mb-1 block text-[13px] text-[#6e6e73]">5. Sinif</span>
          <input
            className="min-h-11 w-full rounded-[12px] border-0 bg-[#e8e8ed] px-3 text-[15px]"
            type="number"
            min={1}
            max={11}
            value={grade}
            onChange={(e) => setGrade(Number(e.target.value))}
          />
        </label>
        <label className="block">
          <span className="mb-1 block text-[13px] text-[#6e6e73]">Bölmə</span>
          <select
            className="min-h-11 w-full rounded-[12px] border-0 bg-[#e8e8ed] px-3 text-[15px]"
            value={language}
            onChange={(e) => setLanguage(e.target.value as "az" | "rus")}
          >
            <option value="az">Azərbaycan</option>
            <option value="rus">Rus</option>
          </select>
        </label>
        <label className="block">
          <span className="mb-1 block text-[13px] text-[#6e6e73]">Sual sayı</span>
          <input
            className="min-h-11 w-full rounded-[12px] border-0 bg-[#e8e8ed] px-3 text-[15px]"
            value={questionCount}
            onChange={(e) => setQuestionCount(e.target.value)}
          />
        </label>
        <div className="flex items-end">
          <Button
            type="button"
            disabled={sessionId === "" || createExamMut.isPending}
            onClick={() => createExamMut.mutate()}
          >
            4. İmtahan yarat
          </Button>
        </div>
      </Card>

      {sessionId === "" ? null : (
        <section className="space-y-3">
          {exams.map(({ exam, sale }) => {
            const hasPdf = Boolean(exam.external_booklet_object_key || sale?.has_pdf);
            const published = Boolean(sale?.b2c_sale_published || exam.b2c_sale_published);
            return (
              <Card key={exam.id} padding="none" className="space-y-3 p-4">
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div>
                    <p className="text-[15px] font-semibold text-[#1d1d1f]">{exam.title}</p>
                    <p className="text-[13px] text-[#6e6e73]">
                      {examTypeLabel(exam.exam_category || examType)}
                      {exam.grade_level ? ` · ${exam.grade_level}-ci sinif` : ""}
                      {exam.language_section ? ` · ${exam.language_section}` : ""}
                    </p>
                  </div>
                  <div className="flex gap-2">
                    <Badge variant={hasPdf ? "success" : "neutral"}>{hasPdf ? "PDF var" : "PDF yoxdur"}</Badge>
                    <Badge variant={published ? "success" : "neutral"}>
                      {published ? "Satışda" : "Yayımlanmayıb"}
                    </Badge>
                  </div>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <label className="text-[13px] text-[#6e6e73]">
                    6. PDF
                    <input
                      className="ml-2 text-[13px]"
                      type="file"
                      accept="application/pdf"
                      onChange={(e) => {
                        const file = e.target.files?.[0];
                        if (file) uploadMut.mutate({ examId: exam.id, file });
                      }}
                    />
                  </label>
                  <Button
                    type="button"
                    size="sm"
                    disabled={publishMut.isPending}
                    onClick={() => publishMut.mutate({ examId: exam.id, published: !published })}
                  >
                    {published ? "Satışdan çıxar" : "7. Satışa yayımla"}
                  </Button>
                </div>
              </Card>
            );
          })}
        </section>
      )}
    </div>
  );
}
