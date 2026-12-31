import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { getApiErrorMessage } from "../api/answerSheets";
import { listCourses } from "../api/courses";
import {
  COURSE_EXAM_MODE_LABEL,
  courseExamCardFileName,
  createCourseExam,
  fetchCourseExamCard,
  listCourseExamFormats,
  listCourseExams,
  type CourseExam,
} from "../api/courseExams";
import AnswerCardPrintSheet from "./AnswerCardPrintSheet";
import ProtectedBookletViewer from "../pages/QuestionBooklets/ProtectedBookletViewer";
import Badge from "./ui/Badge";
import Button from "./ui/Button";

const input = "min-h-10 w-full rounded-[10px] border border-[#d2d2d7] bg-white px-3 text-[14px] text-[#1d1d1f]";
const linkBtn = "inline-flex min-h-9 items-center rounded-[10px] px-3 text-[13px] font-semibold";
const keyHref = (id: number) => `/exams/yarat?exam=${id}&wizardStep=2`;

function errText(e: unknown) {
  return e instanceof Error && !("response" in e) ? e.message : getApiErrorMessage(e);
}

function NewExamForm({ courseId, onClose }: { courseId: number; onClose: () => void }) {
  const qc = useQueryClient();
  const navigate = useNavigate();
  const formatsQ = useQuery({ queryKey: ["course-exam-formats"], queryFn: listCourseExamFormats, staleTime: 300_000 });
  const [title, setTitle] = useState("");
  const [format, setFormat] = useState("");
  const [subjects, setSubjects] = useState([{ title: "Ümumi", count: "30" }]);
  const free = format === "serbest_1";
  const total = subjects.reduce((n, s) => n + (Number(s.count) || 0), 0);
  const subjectsOk = !free || (total <= 100 && subjects.every((s) => s.title.trim() && Number(s.count) >= 1));
  const patch = (i: number, p: Partial<{ title: string; count: string }>) =>
    setSubjects(subjects.map((s, j) => (j === i ? { ...s, ...p } : s)));

  const mut = useMutation({
    mutationFn: () =>
      createCourseExam({
        course_id: courseId,
        title: title.trim(),
        format,
        subjects: free ? subjects.map((s) => ({ title: s.title.trim(), count: Number(s.count) })) : [],
      }),
    onSuccess: async (r) => {
      await qc.invalidateQueries({ queryKey: ["course-exams"] });
      await qc.invalidateQueries({ queryKey: ["exams"] });
      navigate(keyHref(r.exam_id));
    },
  });

  return (
    <form
      className="space-y-3 rounded-[16px] bg-[#f5f5f7] p-4"
      onSubmit={(e) => {
        e.preventDefault();
        mut.mutate();
      }}
    >
      <div className="grid gap-3 sm:grid-cols-2">
        <label className="space-y-1 text-[13px] text-[#6e6e73]">
          <span>İmtahanın adı</span>
          <input className={input} value={title} maxLength={200} onChange={(e) => setTitle(e.target.value)} />
        </label>
        <label className="space-y-1 text-[13px] text-[#6e6e73]">
          <span>Format</span>
          <select className={input} value={format} onChange={(e) => setFormat(e.target.value)}>
            <option value="">Format seçin…</option>
            {(formatsQ.data ?? []).map((f) => (
              <option key={f.slug} value={f.slug}>
                {f.name} · {f.slug === "serbest_1" ? "100 suala qədər" : `${f.question_count} sual`}
              </option>
            ))}
          </select>
        </label>
      </div>
      {free ? (
        <div className="space-y-2">
          {subjects.map((s, i) => {
            const from = subjects.slice(0, i).reduce((n, x) => n + (Number(x.count) || 0), 0) + 1;
            return (
              <div key={i} className="flex flex-wrap items-center gap-2">
                <input aria-label="Fənn" placeholder="Fənn" className={`${input} min-w-40 flex-1`} value={s.title} maxLength={80} onChange={(e) => patch(i, { title: e.target.value })} />
                <input aria-label="Sual sayı" type="number" min={1} max={100} className={`${input} !w-24`} value={s.count} onChange={(e) => patch(i, { count: e.target.value })} />
                <span className="w-24 text-[13px] tabular-nums text-[#6e6e73]">
                  {from}–{from + (Number(s.count) || 0) - 1}
                </span>
                {subjects.length > 1 ? (
                  <Button size="sm" variant="ghost" onClick={() => setSubjects(subjects.filter((_, j) => j !== i))}>
                    Sil
                  </Button>
                ) : null}
              </div>
            );
          })}
          <div className="flex items-center gap-3">
            <Button size="sm" variant="secondary" disabled={subjects.length >= 12} onClick={() => setSubjects([...subjects, { title: "", count: "10" }])}>
              Fənn əlavə et
            </Button>
            <span className={`text-[13px] ${total > 100 ? "text-[#d70015]" : "text-[#6e6e73]"}`}>Cəmi {total} / 100 sual</span>
          </div>
        </div>
      ) : format ? (
        <p className="text-[13px] text-[#6e6e73]">Bu formatın quruluşu və bal hesablaması standartdır.</p>
      ) : null}
      {mut.isError ? <p className="text-[13px] text-[#d70015]">{errText(mut.error)}</p> : null}
      <div className="flex justify-end gap-2">
        <Button variant="secondary" onClick={onClose}>İmtina</Button>
        <Button type="submit" disabled={title.trim().length < 2 || !format || !subjectsOk || mut.isPending}>
          {mut.isPending ? "Yaradılır…" : "Yarat və cavabları daxil et"}
        </Button>
      </div>
    </form>
  );
}

function ExamRow({ exam, onPdf }: { exam: CourseExam; onPdf: () => void }) {
  const [open, setOpen] = useState(false);
  const [title, setTitle] = useState("");
  const [subtitle, setSubtitle] = useState(exam.title.slice(0, 120));
  const [preview, setPreview] = useState<{ url: string; name: string } | null>(null);
  const card = useMutation({
    mutationFn: () => fetchCourseExamCard(exam, title, subtitle),
    onSuccess: (blob) => {
      setPreview((prev) => {
        if (prev) URL.revokeObjectURL(prev.url);
        return { url: URL.createObjectURL(blob), name: courseExamCardFileName(exam) };
      });
    },
  });
  const ticket = exam.sale_mode === "ticket";
  const price = ticket ? "skan pulsuz" : exam.scan_price ? `hər skan ${exam.scan_price.toFixed(2)} AZN` : "skan pulsuz";

  return (
    <li className="space-y-3 px-5 py-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="min-w-0">
          <p className="text-[15px] font-semibold text-[#1d1d1f]">{exam.title}</p>
          <div className="mt-1 flex flex-wrap items-center gap-2 text-[13px] text-[#6e6e73]">
            <Badge variant={ticket ? "info" : exam.sale_mode === "own" ? "neutral" : "success"}>{COURSE_EXAM_MODE_LABEL[exam.sale_mode]}</Badge>
            <span>{exam.question_count} sual</span>
            {ticket ? <span>{exam.tickets} bilet</span> : null}
            {exam.can_check ? <span>{price}</span> : null}
            {!exam.has_key ? <Badge variant="warning">Cavab açarı yoxdur</Badge> : null}
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
          {exam.can_edit_key ? (
            <Link to={keyHref(exam.exam_id)} className={`${linkBtn} bg-[#e8e8ed] text-[#1d1d1f]`}>Cavab açarı</Link>
          ) : null}
          {exam.can_pdf ? <Button size="sm" variant="secondary" onClick={onPdf}>Kitabça</Button> : null}
          {exam.can_card ? (
            ticket ? (
              <Button size="sm" variant="secondary" disabled={!exam.tickets || card.isPending} title={exam.tickets ? "Hər şagirdin adına doldurulmuş kartlar" : "Əvvəlcə bilet satılmalıdır"} onClick={() => card.mutate()}>
                {card.isPending ? "Hazırlanır…" : "Cavab kartları"}
              </Button>
            ) : (
              <Button size="sm" variant="secondary" onClick={() => setOpen(!open)}>Cavab kartı</Button>
            )
          ) : null}
          {exam.can_check ? (
            <Link to={`/scan?exam=${exam.exam_id}`} className={`${linkBtn} bg-[#007aff] text-white`}>Yoxla</Link>
          ) : null}
        </div>
      </div>
      {open ? (
        <div className="flex flex-wrap items-end gap-2 rounded-[12px] bg-[#f5f5f7] p-3">
          <label className="min-w-48 flex-1 text-[12px] text-[#6e6e73]">
            Başlıq
            <input className={input} maxLength={72} placeholder="Standart başlıq" value={title} onChange={(e) => setTitle(e.target.value)} />
          </label>
          <label className="min-w-48 flex-1 text-[12px] text-[#6e6e73]">
            Alt sətir
            <input className={input} maxLength={120} value={subtitle} onChange={(e) => setSubtitle(e.target.value)} />
          </label>
          <Button disabled={card.isPending} onClick={() => card.mutate()}>{card.isPending ? "Hazırlanır…" : "Bax və çap et"}</Button>
        </div>
      ) : null}
      {card.isError ? <p className="text-[13px] text-[#d70015]">{errText(card.error)}</p> : null}
      {preview ? (
        <AnswerCardPrintSheet
          title={`${exam.title} — cavab kartı`}
          url={preview.url}
          downloadName={preview.name}
          onClose={() => {
            URL.revokeObjectURL(preview.url);
            setPreview(null);
          }}
        />
      ) : null}
    </li>
  );
}

export default function CourseExamsPanel({ courseId: fixed }: { courseId?: number }) {
  const coursesQ = useQuery({ queryKey: ["courses"], queryFn: listCourses, enabled: fixed == null });
  const [picked, setPicked] = useState<number | null>(null);
  const courses = coursesQ.data ?? [];
  const courseId = fixed ?? picked ?? courses[0]?.id ?? null;
  const q = useQuery({
    queryKey: ["course-exams", courseId],
    queryFn: () => listCourseExams(courseId as number),
    enabled: courseId != null,
  });
  const [creating, setCreating] = useState(false);
  const [search, setSearch] = useState("");
  const [pdf, setPdf] = useState<CourseExam | null>(null);

  const needle = search.trim().toLowerCase();
  const rows = (q.data?.exams ?? []).filter(
    (e) => !needle || `${e.title} ${e.session_title ?? ""}`.toLowerCase().includes(needle),
  );
  const groups = [
    { name: "Mənim imtahanlarım", items: rows.filter((e) => e.sale_mode === "own") },
    { name: "Mərkəzin imtahanları", items: rows.filter((e) => e.sale_mode !== "own") },
  ].filter((g) => g.items.length);

  return (
    <section aria-label="Kursun imtahanları" className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        <h2 className="mr-auto text-[17px] font-semibold text-[#1d1d1f]">İmtahanlar</h2>
        {fixed == null && courses.length > 1 ? (
          <select aria-label="Kurs" className={`${input} !w-auto`} value={courseId ?? ""} onChange={(e) => setPicked(Number(e.target.value))}>
            {courses.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
          </select>
        ) : null}
        <input type="search" aria-label="İmtahan axtar" placeholder="Axtar…" className={`${input} !w-48`} value={search} onChange={(e) => setSearch(e.target.value)} />
        {q.data?.can_create && !creating ? <Button onClick={() => setCreating(true)}>Yeni imtahan</Button> : null}
      </div>
      {creating && courseId != null ? <NewExamForm key={courseId} courseId={courseId} onClose={() => setCreating(false)} /> : null}
      {q.isLoading || coursesQ.isLoading ? (
        <p className="text-[14px] text-[#6e6e73]">Yüklənir…</p>
      ) : q.isError ? (
        <p className="text-[14px] text-[#d70015]">{errText(q.error)}</p>
      ) : !groups.length ? (
        <p className="rounded-[16px] bg-white p-5 text-[14px] text-[#6e6e73]">
          {needle ? "Axtarışa uyğun imtahan yoxdur." : "Hələ imtahan yoxdur."}
        </p>
      ) : (
        groups.map((g) => (
          <div key={g.name} className="space-y-2">
            <h3 className="text-[14px] font-semibold text-[#6e6e73]">{g.name}</h3>
            <ul className="divide-y divide-[#f2f2f7] rounded-[16px] bg-white shadow-[0_1px_2px_rgb(0_0_0/0.06)]">
              {g.items.map((e) => <ExamRow key={e.exam_id} exam={e} onPdf={() => setPdf(e)} />)}
            </ul>
          </div>
        ))
      )}
      {pdf ? (
        <ProtectedBookletViewer courseId={pdf.course_id} examId={pdf.exam_id} fallbackTitle={pdf.title} onClose={() => setPdf(null)} />
      ) : null}
    </section>
  );
}
