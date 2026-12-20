import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import {
  BankQuestion,
  createBankQuestion,
  deleteBankQuestion,
  getBankQuestion,
  listBankSubjects,
  updateBankQuestion
} from "../../api/questionBank";
import AiQuestionGenerator from "../../components/AiQuestionGenerator";
import ExplanationFields from "../../components/ExplanationFields";
import { RichHtmlEditor } from "../../components/RichHtmlEditor";
import Button from "../../components/ui/Button";
import PageHeader from "../../components/ui/PageHeader";
import { hig } from "../../design/tokens";
import { useAuthStore } from "../../store/authStore";
import SubjectsModal from "./SubjectsModal";
import {
  defaultMcq,
  detailsSummary,
  inputClass,
  labelClass,
  nextChoiceKey,
  parseMcqFromApi,
  parseTfFromApi,
  type McqState
} from "./shared";

export default function QuestionFormPage() {
  const { bankId } = useParams<{ bankId: string }>();
  const isNew = !bankId;
  const idNum = bankId ? Number(bankId) : NaN;
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();
  const qc = useQueryClient();
  const user = useAuthStore((s) => s.user);
  const canEdit = user?.role === "admin" || user?.role === "manager" || user?.role === "operator";

  const [subjectsOpen, setSubjectsOpen] = useState(false);
  const isAdmin = user?.role === "admin";
  const [aiOpen, setAiOpen] = useState(isAdmin && searchParams.get("ai") === "1");

  useEffect(() => {
    if (searchParams.get("ai") === "1") {
      setAiOpen(isAdmin);
      const next = new URLSearchParams(searchParams);
      next.delete("ai");
      setSearchParams(next, { replace: true });
    }
  }, [searchParams, setSearchParams]);

  const subjectsQuery = useQuery({
    queryKey: ["bank-subjects"],
    queryFn: () => listBankSubjects(false),
    enabled: canEdit
  });

  const questionQuery = useQuery({
    queryKey: ["question-bank-item", idNum],
    queryFn: () => getBankQuestion(idNum),
    enabled: canEdit && !isNew && Number.isFinite(idNum)
  });

  const subjects = subjectsQuery.data ?? [];

  if (!canEdit) {
    return (
      <div className="page-container">
        <PageHeader
          title="Sual bazası"
          subtitle="Bu bölməyə yalnız menecer və administrator daxil ola bilər."
        />
      </div>
    );
  }

  if (!isNew && !Number.isFinite(idNum)) {
    return (
      <div className="page-container">
        <PageHeader title="Sual tapılmadı" subtitle="Keçid yanlışdır." />
        <Link to="/question-bank" className="text-[15px] font-semibold text-[#007aff]">
          Siyahıya qayıt
        </Link>
      </div>
    );
  }

  if (!isNew && questionQuery.isLoading) {
    return (
      <div className="page-container-wide">
        <p className="text-[15px] text-[#6e6e73]">Yüklənir…</p>
      </div>
    );
  }

  if (!isNew && (questionQuery.isError || !questionQuery.data)) {
    return (
      <div className="page-container">
        <PageHeader title="Sual tapılmadı" subtitle="Bu sual mövcud deyil və ya silinib." />
        <Link to="/question-bank" className="text-[15px] font-semibold text-[#007aff]">
          Siyahıya qayıt
        </Link>
      </div>
    );
  }

  return (
    <div className="page-container-wide space-y-5">
      <PageHeader
        title={isNew ? "Yeni sual" : `Sual #${idNum}`}
        subtitle={
          isNew
            ? "ÇS üçün ən azı iki variant; düzgün cavab üçün variantın yanındakı düyməni seçin."
            : "Sualı redaktə edin və saxlayın."
        }
        action={
          <>
            <Button type="button" variant="secondary" onClick={() => navigate("/question-bank")}>
              Siyahı
            </Button>
            {isNew && isAdmin ? (
              <Button type="button" variant="secondary" onClick={() => setAiOpen(true)}>
                AI ilə hazırla
              </Button>
            ) : null}
          </>
        }
      />

      {subjectsOpen ? <SubjectsModal onClose={() => setSubjectsOpen(false)} /> : null}

      {aiOpen && isAdmin ? (
        <AiQuestionGenerator
          subjects={subjects}
          onClose={() => setAiOpen(false)}
          onCommitted={async () => {
            await qc.invalidateQueries({ queryKey: ["question-bank"] });
            setAiOpen(false);
            navigate("/question-bank");
          }}
        />
      ) : null}

      <section className={`${hig.card} p-5`}>
        <QuestionEditor
          key={isNew ? "new" : `edit-${questionQuery.data!.id}`}
          mode={isNew ? "create" : "edit"}
          initial={isNew ? null : questionQuery.data!}
          subjects={subjects}
          onManageSubjects={() => setSubjectsOpen(true)}
          onCreated={(q) => {
            void qc.invalidateQueries({ queryKey: ["question-bank"] });
            navigate(`/question-bank/${q.id}`);
          }}
          onSaved={async () => {
            await qc.invalidateQueries({ queryKey: ["question-bank"] });
            await qc.invalidateQueries({ queryKey: ["question-bank-item", idNum] });
          }}
          onDeleted={() => {
            void qc.invalidateQueries({ queryKey: ["question-bank"] });
            navigate("/question-bank");
          }}
        />
      </section>
    </div>
  );
}

function QuestionEditor({
  mode,
  initial,
  subjects,
  onManageSubjects,
  onCreated,
  onSaved,
  onDeleted
}: {
  mode: "create" | "edit";
  initial: BankQuestion | null;
  subjects: Awaited<ReturnType<typeof listBankSubjects>>;
  onManageSubjects: () => void;
  onCreated: (q: BankQuestion) => void;
  onSaved: () => Promise<void>;
  onDeleted: () => void;
}) {
  const activeSubjects = useMemo(() => subjects.filter((s) => s.is_active), [subjects]);

  const [subjectId, setSubjectId] = useState<number | "">(initial?.subject_id ?? "");
  const [difficulty, setDifficulty] = useState(initial?.difficulty || "medium");
  const [qtype, setQtype] = useState<"mcq" | "tf" | "grid_in" | "essay">(
    (initial?.qtype as "mcq" | "tf" | "grid_in" | "essay") || "mcq"
  );
  const [stem, setStem] = useState(initial?.stem || "<p></p>");
  const [points, setPoints] = useState(initial?.points ?? 1);
  const [mcq, setMcq] = useState<McqState>(() =>
    initial?.qtype === "mcq" ? parseMcqFromApi(initial.options) : defaultMcq()
  );
  const [tfCorrect, setTfCorrect] = useState<"T" | "F">(() =>
    initial?.qtype === "tf" ? parseTfFromApi(initial.options) : "T"
  );
  const [essayRubric, setEssayRubric] = useState(() => {
    if (!initial || initial.qtype !== "essay" || !initial.options || typeof initial.options !== "object") return "";
    return String((initial.options as Record<string, unknown>).rubric ?? "");
  });
  const [essayModelAnswer, setEssayModelAnswer] = useState(() => {
    if (!initial || initial.qtype !== "essay" || !initial.options || typeof initial.options !== "object") return "";
    return String((initial.options as Record<string, unknown>).model_answer ?? "");
  });
  const [explText, setExplText] = useState(initial?.explanation_text || "");
  const [explAudio, setExplAudio] = useState(initial?.explanation_audio_url || "");
  const [explVideo, setExplVideo] = useState(initial?.explanation_video_url || "");
  const [explBusy, setExplBusy] = useState(false);

  const buildOptions = () => {
    if (qtype === "mcq") return { choices: mcq.choices, correct_key: mcq.correct_key };
    if (qtype === "grid_in") return { answer_length: 3, alphabet: "digits" };
    if (qtype === "essay") return { max_lines: 8, rubric: essayRubric, model_answer: essayModelAnswer };
    return { correct_key: tfCorrect };
  };

  const createMut = useMutation({
    mutationFn: () =>
      createBankQuestion({
        subject_id: subjectId === "" ? undefined : subjectId,
        difficulty,
        qtype,
        stem,
        points,
        options: buildOptions(),
        explanation_text: explText.trim() || null,
        explanation_audio_url: explAudio.trim() || null,
        explanation_video_url: explVideo.trim() || null
      }),
    onSuccess: (q) => onCreated(q)
  });

  const saveMut = useMutation({
    mutationFn: () =>
      updateBankQuestion(initial!.id, {
        subject_id: subjectId === "" ? null : subjectId,
        difficulty,
        qtype,
        stem,
        points,
        options: buildOptions(),
        explanation_text: explText.trim() || null,
        explanation_audio_url: explAudio.trim() || null,
        explanation_video_url: explVideo.trim() || null
      }),
    onSuccess: () => onSaved()
  });

  const delMut = useMutation({
    mutationFn: () => deleteBankQuestion(initial!.id),
    onSuccess: () => onDeleted()
  });

  const addChoice = () => {
    setMcq((m) => ({
      ...m,
      choices: [...m.choices, { key: nextChoiceKey(m.choices.map((c) => c.key)), html: "<p></p>" }]
    }));
  };

  const removeChoice = (idx: number) => {
    setMcq((m) => {
      const choices = m.choices.filter((_, i) => i !== idx);
      if (choices.length < 2) return m;
      let correct_key = m.correct_key;
      if (!choices.some((c) => c.key === correct_key)) correct_key = choices[0]!.key;
      return { choices, correct_key };
    });
  };

  const busy = createMut.isPending || saveMut.isPending || delMut.isPending || explBusy;

  return (
    <div className="space-y-4">
      <div className="grid gap-3 sm:grid-cols-3">
        <label className={labelClass}>
          Fənn
          <select
            className={inputClass}
            value={subjectId === "" ? "" : String(subjectId)}
            onChange={(e) => setSubjectId(e.target.value === "" ? "" : Number(e.target.value))}
          >
            <option value="">— seçilməyə bilər —</option>
            {activeSubjects.map((s) => (
              <option key={s.id} value={s.id}>
                {s.name}
                {s.short_code ? ` (${s.short_code})` : ""}
              </option>
            ))}
          </select>
          <button
            type="button"
            className="mt-1 text-[13px] font-medium text-[#007aff]"
            onClick={onManageSubjects}
          >
            {activeSubjects.length === 0 ? "Fənn yarat" : "Fənnləri idarə et"}
          </button>
        </label>
        <label className={labelClass}>
          Çətinlik
          <select className={inputClass} value={difficulty} onChange={(e) => setDifficulty(e.target.value)}>
            <option value="easy">Asan</option>
            <option value="medium">Orta</option>
            <option value="hard">Çətin</option>
          </select>
        </label>
        <label className={labelClass}>
          Növ
          <select
            className={inputClass}
            value={qtype}
            onChange={(e) => setQtype(e.target.value as "mcq" | "tf" | "grid_in" | "essay")}
          >
            <option value="mcq">Çoxtan seçimli</option>
            <option value="tf">Doğru / Yanlış</option>
            <option value="grid_in">Açıq (ədədi grid)</option>
            <option value="essay">Sərbəst cavab (essay)</option>
          </select>
        </label>
      </div>

      <div>
        <p className={labelClass}>Sual mətni</p>
        <div className="mt-1">
          <RichHtmlEditor value={stem} onChange={setStem} minHeightClass="min-h-[160px]" />
        </div>
      </div>

      {qtype === "mcq" ? (
        <div className="space-y-3 rounded-[12px] bg-[#f2f2f7] p-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-[13px] font-semibold text-[#1d1d1f]">Variantlar</span>
            <button type="button" className="text-[13px] font-medium text-[#007aff]" onClick={addChoice}>
              + Variant əlavə et
            </button>
          </div>
          {mcq.choices.map((c, idx) => (
            <div key={`${c.key}-${idx}`} className="rounded-[12px] bg-white p-2">
              <div className="mb-2 flex flex-wrap items-center gap-2">
                <span className="font-mono text-xs font-bold text-[#6e6e73]">{c.key}</span>
                <label className="flex items-center gap-1 text-[13px] text-[#6e6e73]">
                  <input
                    type="radio"
                    name="correct_form"
                    checked={mcq.correct_key === c.key}
                    onChange={() => setMcq((m) => ({ ...m, correct_key: c.key }))}
                  />
                  Düzgün cavab
                </label>
                {mcq.choices.length > 2 ? (
                  <button
                    type="button"
                    className="ml-auto text-[13px] text-[#ff3b30]"
                    onClick={() => removeChoice(idx)}
                  >
                    Variantı sil
                  </button>
                ) : null}
              </div>
              <RichHtmlEditor
                value={c.html}
                onChange={(html) =>
                  setMcq((m) => ({
                    ...m,
                    choices: m.choices.map((row, i) => (i === idx ? { ...row, html } : row))
                  }))
                }
                minHeightClass="min-h-[72px]"
              />
            </div>
          ))}
        </div>
      ) : qtype === "essay" ? (
        <div className="space-y-3 rounded-[12px] bg-[#f2f2f7] p-3">
          <label className={labelClass}>
            Rubrika
            <textarea
              className={inputClass}
              rows={2}
              value={essayRubric}
              onChange={(e) => setEssayRubric(e.target.value)}
              placeholder="Qiymətləndirmə meyarları"
            />
          </label>
          <label className={labelClass}>
            Nümunə həll (AI yoxlaması)
            <textarea
              className={inputClass}
              rows={4}
              value={essayModelAnswer}
              onChange={(e) => setEssayModelAnswer(e.target.value)}
              placeholder="Əvvəlcədən yazılmış doğru həll — AI şagird cavabı ilə tutuşdurur"
            />
          </label>
        </div>
      ) : qtype === "tf" ? (
        <div className="rounded-[12px] bg-[#f2f2f7] p-3">
          <span className="text-[13px] font-semibold text-[#1d1d1f]">Düzgün cavab</span>
          <div className="mt-2 flex gap-4 text-[15px]">
            <label className="flex items-center gap-2">
              <input type="radio" name="tf_form" checked={tfCorrect === "T"} onChange={() => setTfCorrect("T")} />
              Doğru (T)
            </label>
            <label className="flex items-center gap-2">
              <input type="radio" name="tf_form" checked={tfCorrect === "F"} onChange={() => setTfCorrect("F")} />
              Yanlış (F)
            </label>
          </div>
        </div>
      ) : null}

      <ExplanationFields
        text={explText}
        audioUrl={explAudio}
        videoUrl={explVideo}
        busy={busy}
        onBusy={setExplBusy}
        onChange={({ text, audioUrl, videoUrl }) => {
          setExplText(text);
          setExplAudio(audioUrl);
          setExplVideo(videoUrl);
        }}
      />

      <details className="group rounded-[12px] bg-[#f2f2f7]">
        <summary className={detailsSummary}>
          Əlavə
          <span className="text-[15px] font-normal text-[#c7c7cc] transition group-open:rotate-90">›</span>
        </summary>
        <div className="px-4 pb-4">
          <label className={labelClass}>
            Xal
            <input
              className={inputClass}
              type="number"
              step="0.25"
              value={points}
              onChange={(e) => setPoints(Number(e.target.value))}
            />
          </label>
        </div>
      </details>

      <div className="flex flex-wrap items-center gap-2">
        {mode === "create" ? (
          <Button type="button" disabled={busy} onClick={() => createMut.mutate()}>
            {createMut.isPending ? "Yaradılır…" : "Bazaya əlavə et"}
          </Button>
        ) : (
          <>
            <Button type="button" disabled={busy} onClick={() => saveMut.mutate()}>
              {saveMut.isPending ? "Saxlanılır…" : "Saxla"}
            </Button>
            <Button
              type="button"
              variant="danger"
              disabled={busy}
              onClick={() => {
                if (window.confirm(`Sual #${initial!.id} silinsin?`)) delMut.mutate();
              }}
            >
              Sil
            </Button>
          </>
        )}
        <Link to="/question-bank" className="min-h-11 px-2 text-[15px] font-semibold leading-[2.75rem] text-[#007aff]">
          Ləğv
        </Link>
      </div>

      {createMut.isError || saveMut.isError ? (
        <p className="text-[15px] text-[#ff3b30]">
          Əməliyyat alınmadı — variantları və düzgün cavabı yoxlayın.
        </p>
      ) : null}
      {saveMut.isSuccess ? <p className="text-[13px] text-[#34c759]">Saxlanıldı.</p> : null}
    </div>
  );
}
