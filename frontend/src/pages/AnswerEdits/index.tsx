import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { applyAnswerEdit, getAnswerEditBoard } from "../../api/answerEdits";
import Button from "../../components/ui/Button";
import Card from "../../components/ui/Card";
import PageHeader from "../../components/ui/PageHeader";
import { useAuthStore } from "../../store/authStore";

export default function AnswerEditsPage() {
  const role = useAuthStore((s) => s.user?.role);
  const qc = useQueryClient();
  const boardQ = useQuery({ queryKey: ["answer-edits"], queryFn: getAnswerEditBoard });
  const board = boardQ.data;
  const [mode, setMode] = useState<"individual" | "general">("individual");
  const [kind, setKind] = useState<"mark" | "key" | "grade">("mark");
  const [studentId, setStudentId] = useState<number | "">("");
  const [question, setQuestion] = useState(1);
  const [value, setValue] = useState("");
  const [extra, setExtra] = useState("");
  const [points, setPoints] = useState("");
  const [msg, setMsg] = useState("");

  const questions = board?.questions ?? [];
  const selected = useMemo(
    () => questions.find((q) => q.question_number === question) ?? questions[0],
    [questions, question],
  );

  const save = useMutation({
    mutationFn: () => {
      if (!board?.exam) throw new Error("İmtahan yoxdur");
      return applyAnswerEdit({
        exam_id: board.exam.id,
        mode,
        kind,
        question_number: selected?.question_number ?? question,
        student_id: mode === "individual" ? Number(studentId) : undefined,
        value,
        extra_answers: extra.split(/[,;\s]+/).filter(Boolean),
        points: kind === "grade" ? Number(points) : undefined,
      });
    },
    onSuccess: (data) => {
      qc.setQueryData(["answer-edits"], data);
      setMsg("Saxlanıldı və bal yenidən hesablandı.");
    },
    onError: () => setMsg("Dəyişiklik saxlanılmadı."),
  });

  if (role !== "admin" && role !== "manager") {
    return <p className="p-6 text-sm text-slate-600">Bu səhifə administrator və menecer üçündür.</p>;
  }

  return (
    <div className="space-y-4 p-4">
      <PageHeader
        title="Cavab redaktəsi"
        subtitle="Nəticəsi çıxmış son imtahan. Ümumi dəyişiklik seçilmiş əhatədəki bütün şagirdlərə, fərdi dəyişiklik bir şagirdə aiddir."
      />
      {boardQ.isLoading ? <p className="text-sm text-slate-600">Yüklənir…</p> : null}
      {boardQ.isError ? <p className="text-sm text-red-600">Məlumat yüklənmədi.</p> : null}
      {!boardQ.isLoading && !board?.exam ? (
        <p className="text-sm text-slate-600">Nəticəsi çıxmış imtahan yoxdur.</p>
      ) : null}
      {board?.exam ? (
        <>
          <Card className="space-y-3">
            <p className="text-sm font-medium text-slate-900">{board.exam.title}</p>
            <p className="text-xs text-slate-500">
              {role === "admin" ? "Bütün şagirdlər" : "Yalnız sizin kursdan bilet alan şagirdlər"}
            </p>
            <div className="flex flex-wrap gap-3 text-sm">
              <label className="flex items-center gap-1">
                <input type="radio" checked={mode === "individual"} onChange={() => setMode("individual")} />
                Fərdi
              </label>
              <label className="flex items-center gap-1">
                <input type="radio" checked={mode === "general"} onChange={() => setMode("general")} />
                Ümumi
              </label>
              <label className="flex items-center gap-1">
                <input type="radio" checked={kind === "mark"} onChange={() => setKind("mark")} />
                Şagirdin işarəsi
              </label>
              <label className="flex items-center gap-1">
                <input type="radio" checked={kind === "key"} onChange={() => setKind("key")} />
                Cavab açarı
              </label>
              <label className="flex items-center gap-1">
                <input type="radio" checked={kind === "grade"} onChange={() => setKind("grade")} />
                Açıq sual balı
              </label>
            </div>
            <div className="flex flex-wrap gap-2">
              {mode === "individual" ? (
                <select
                  className="rounded border px-2 py-1 text-sm"
                  value={studentId}
                  onChange={(e) => setStudentId(e.target.value ? Number(e.target.value) : "")}
                >
                  <option value="">Şagird</option>
                  {board.students.map((s) => (
                    <option key={s.student_id} value={s.student_id}>
                      {s.student_name} {s.student_number ?? ""}
                    </option>
                  ))}
                </select>
              ) : null}
              <select
                className="rounded border px-2 py-1 text-sm"
                value={selected?.question_number ?? question}
                onChange={(e) => setQuestion(Number(e.target.value))}
              >
                {questions.map((q) => (
                  <option key={q.question_number} value={q.question_number}>
                    {q.question_number}. {q.kind === "open" ? "açıq" : "bağlı"}
                  </option>
                ))}
              </select>
              {kind !== "grade" ? (
                <input
                  className="w-24 rounded border px-2 py-1 text-sm"
                  placeholder={kind === "key" ? "Düz cavab" : "İşarə"}
                  value={value}
                  onChange={(e) => setValue(e.target.value)}
                />
              ) : (
                <input
                  className="w-24 rounded border px-2 py-1 text-sm"
                  placeholder="Bal"
                  value={points}
                  onChange={(e) => setPoints(e.target.value)}
                />
              )}
              {kind === "key" ? (
                <input
                  className="w-36 rounded border px-2 py-1 text-sm"
                  placeholder="İkinci düz cavab"
                  value={extra}
                  onChange={(e) => setExtra(e.target.value)}
                />
              ) : null}
              <Button type="button" onClick={() => save.mutate()} disabled={save.isPending || (mode === "individual" && !studentId)}>
                Saxla
              </Button>
            </div>
            {kind === "grade" ? (
              <p className="text-xs text-slate-500">Süni intellekt təklifi yekun bal deyil. Saxlanan bal insanın yazdığı baldır.</p>
            ) : null}
            {msg ? <p className="text-sm text-slate-700">{msg}</p> : null}
          </Card>
          <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white">
            <table className="min-w-full text-left text-sm">
              <thead>
                <tr className="border-b text-xs uppercase text-slate-500">
                  <th className="px-3 py-2">Şagird</th>
                  <th className="px-3 py-2">Bal</th>
                  <th className="px-3 py-2">İşarə</th>
                  <th className="px-3 py-2">Açıq bal</th>
                  <th className="px-3 py-2">AI təklif</th>
                </tr>
              </thead>
              <tbody>
                {board.students.map((s) => (
                  <tr key={s.student_id} className="border-b border-slate-100">
                    <td className="px-3 py-2">{s.student_name}</td>
                    <td className="px-3 py-2 tabular-nums">{s.score ?? "—"}</td>
                    <td className="px-3 py-2">{s.marks[String(selected?.question_number ?? question)] || "—"}</td>
                    <td className="px-3 py-2">{s.grades[String(selected?.question_number ?? question)] ?? "—"}</td>
                    <td className="px-3 py-2">{s.ai_suggested[String(selected?.question_number ?? question)] ?? "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      ) : null}
    </div>
  );
}
