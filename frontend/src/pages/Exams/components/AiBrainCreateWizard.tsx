import { useMemo, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import {
  generateFromAiBrain,
  listAiBrainTopics,
  type BrainGeneratedItem,
} from "../../../api/aiBrain";
import { getApiErrorMessage } from "../../../api/answerSheets";
import { AI_BRAIN_KINDS, type AiBrainExamKind } from "../aiBrainKinds";
import {
  blocksLabel,
  countsForSelectedSubjects,
  expandSubjectsToGenerateSpecs,
  getAiBrainTemplate,
} from "../aiBrainTemplates";
import AiBrainReviewPanel from "./AiBrainReviewPanel";
import { examInput, examLabel, examPrimaryBtn, examSecondaryBtn } from "./examUiTokens";

const STEPS = [
  "İmtahan növü",
  "Sinif",
  "Fənn",
  "Mövzu",
  "Parametrlər",
  "AI yarat",
  "Yoxlama",
] as const;

type Diff = "easy" | "medium" | "hard";

export default function AiBrainCreateWizard() {
  const [step, setStep] = useState(0);
  const [kind, setKind] = useState<AiBrainExamKind | null>(null);
  const [grades, setGrades] = useState<number[]>([]);
  const [subjects, setSubjects] = useState<string[]>([]);
  const [topics, setTopics] = useState<string[]>([]);
  const [subjectCounts, setSubjectCounts] = useState<Record<string, number>>({});
  const [difficulty, setDifficulty] = useState<Diff>("medium");
  const [qtype, setQtype] = useState("mcq");
  const [optionsCount, setOptionsCount] = useState(5);
  const [drafts, setDrafts] = useState<BrainGeneratedItem[]>([]);
  const [err, setErr] = useState<string | null>(null);
  const [okMsg, setOkMsg] = useState<string | null>(null);
  const [warnings, setWarnings] = useState<string[]>([]);

  const kindDef = useMemo(() => AI_BRAIN_KINDS.find((k) => k.id === kind) ?? null, [kind]);
  const kindTpl = useMemo(() => (kind ? getAiBrainTemplate(kind) : null), [kind]);

  const topicsQ = useQuery({
    queryKey: ["ai-brain-topics", kind],
    queryFn: () => listAiBrainTopics(kind!),
    enabled: kind != null && step >= 2,
  });

  const subjectOptions = useMemo(() => {
    const set = new Set<string>();
    for (const t of topicsQ.data ?? []) {
      if (t.subject_name.trim()) set.add(t.subject_name.trim());
    }
    return [...set].sort((a, b) => a.localeCompare(b, "az"));
  }, [topicsQ.data]);

  const topicOptions = useMemo(() => {
    const rows = topicsQ.data ?? [];
    return rows.filter((t) => {
      if (subjects.length && !subjects.includes(t.subject_name)) return false;
      if (grades.length && t.grade_level != null && !grades.includes(t.grade_level)) return false;
      return true;
    });
  }, [topicsQ.data, subjects, grades]);

  const genMut = useMutation({
    mutationFn: () => {
      if (!kind) throw new Error("Növ seçin");
      const subjList =
        subjects.length > 0
          ? subjects
          : subjectOptions.length
            ? subjectOptions.slice(0, 1)
            : ["Ümumi"];
      const expanded = expandSubjectsToGenerateSpecs(kindTpl, subjList, qtype, subjectCounts);
      return generateFromAiBrain({
        exam_kind: kind,
        grades,
        qtype,
        options_per_question: optionsCount,
        subjects: expanded.map((row) => ({
          subject_name: row.subject_name,
          topic_titles: topics.filter((title) =>
            topicOptions.some(
              (t) => t.topic_title === title && t.subject_name === row.subject_name,
            ),
          ),
          count: row.count,
          qtype: row.qtype,
          difficulty,
          grade_level: grades[0] ?? null,
        })),
      });
    },
    onSuccess: (r) => {
      setErr(null);
      setWarnings(r.warnings ?? []);
      setDrafts(r.questions);
      setOkMsg(
        `${r.questions.length} sual · bilik bazasından ${r.context_chunks_used} parça istifadə olundu`,
      );
      if (r.questions.length) setStep(6);
    },
    onError: (e: unknown) => setErr(getApiErrorMessage(e) || "Generasiya alınmadı"),
  });

  function canNext(): boolean {
    if (step === 0) return kind != null;
    if (step === 1) return grades.length > 0;
    if (step === 2) return subjects.length > 0 || subjectOptions.length === 0;
    if (step === 5) return drafts.length > 0;
    return true;
  }

  function toggleGrade(g: number) {
    setGrades((prev) => (prev.includes(g) ? prev.filter((x) => x !== g) : [...prev, g].sort((a, b) => a - b)));
  }

  function toggleSubject(name: string) {
    setSubjects((prev) => {
      const next = prev.includes(name) ? prev.filter((x) => x !== name) : [...prev, name];
      if (kindTpl && !kindTpl.fixedSubjects) {
        setSubjectCounts(countsForSelectedSubjects(kindTpl, next));
      }
      return next;
    });
  }

  function applyKind(id: AiBrainExamKind) {
    const tpl = getAiBrainTemplate(id);
    const def = AI_BRAIN_KINDS.find((k) => k.id === id);
    setKind(id);
    setGrades(def && def.allGrades.length === 1 ? [...def.allGrades] : []);
    setTopics([]);
    setOptionsCount(tpl.optionsPerQuestion);
    if (tpl.fixedSubjects) {
      const names = tpl.subjects.map((s) => s.name!).filter(Boolean);
      setSubjects(names);
      setSubjectCounts(countsForSelectedSubjects(tpl, names));
    } else {
      setSubjects([]);
      setSubjectCounts({});
    }
  }

  function toggleTopic(title: string) {
    setTopics((prev) => (prev.includes(title) ? prev.filter((x) => x !== title) : [...prev, title]));
  }

  return (
    <div className="space-y-4">
      <div>
        <h2 className="text-lg font-semibold text-slate-900">AI ilə imtahan / sual yarat</h2>
        <p className="mt-1 text-sm text-slate-500">
          Beyindəki material və mövzular əsasında orijinal suallar hazırlanır.
        </p>
      </div>

      <ol className="flex flex-wrap gap-1.5">
        {STEPS.map((label, i) => (
          <li key={label}>
            <button
              type="button"
              disabled={i > step || (i === 6 && drafts.length === 0)}
              onClick={() => i <= step && setStep(i)}
              className={`rounded-full px-2.5 py-1 text-[11px] font-semibold ${
                i === step
                  ? "bg-[#007aff] text-white"
                  : i < step
                    ? "bg-[#e8e8ed] text-[#1d1d1f]"
                    : "bg-[#f2f2f7] text-[#aeaeb2]"
              }`}
            >
              {i + 1}. {label}
            </button>
          </li>
        ))}
      </ol>

      <div className="rounded-[14px] bg-white p-4 shadow-sm ring-1 ring-slate-200/70 sm:p-5">
        {step === 0 ? (
          <div className="grid gap-2 sm:grid-cols-2">
            {AI_BRAIN_KINDS.map((k) => (
              <button
                key={k.id}
                type="button"
                onClick={() => applyKind(k.id)}
                className={`rounded-[12px] px-3 py-2.5 text-left ring-1 ${
                  kind === k.id ? "bg-white ring-[#007aff]/40" : "bg-[#f2f2f7] ring-transparent"
                }`}
              >
                <span className="block text-[15px] font-medium">{k.label}</span>
                <span className="text-[11px] text-[#6e6e73]">{k.summary}</span>
              </button>
            ))}
          </div>
        ) : null}

        {step === 1 && kindDef ? (
          <div>
            <p className="mb-2 text-[13px] text-[#6e6e73]">Bir və ya bir neçə sinif seçin.</p>
            <div className="flex flex-wrap gap-2">
              {kindDef.allGrades.map((g) => {
                const on = grades.includes(g);
                return (
                  <button
                    key={g}
                    type="button"
                    onClick={() => toggleGrade(g)}
                    className={`min-h-9 rounded-lg px-3 text-[13px] font-semibold ring-1 ${
                      on ? "bg-[#007aff] text-white ring-[#007aff]" : "bg-white text-[#6e6e73] ring-slate-200"
                    }`}
                  >
                    {g}-ci
                  </button>
                );
              })}
            </div>
          </div>
        ) : null}

        {step === 2 ? (
          <div className="space-y-3">
            <p className="text-[13px] text-[#6e6e73]">
              Beyindəki fənnlərdən seçin
              {subjectOptions.length === 0 ? " (mövzu yoxdursa «Ümumi» ilə davam edə bilərsiniz)." : "."}
            </p>
            {topicsQ.isLoading ? (
              <p className="text-sm text-slate-500">Fənlər yüklənir…</p>
            ) : subjectOptions.length === 0 ? (
              <button
                type="button"
                className={`rounded-lg px-3 py-2 text-[13px] font-semibold ring-1 ${
                  subjects.includes("Ümumi") ? "bg-[#007aff] text-white" : "bg-white ring-slate-200"
                }`}
                onClick={() => setSubjects(["Ümumi"])}
              >
                Ümumi
              </button>
            ) : (
              <div className="flex flex-wrap gap-2">
                {subjectOptions.map((name) => {
                  const on = subjects.includes(name);
                  return (
                    <button
                      key={name}
                      type="button"
                      onClick={() => toggleSubject(name)}
                      className={`rounded-lg px-3 py-2 text-[13px] font-semibold ring-1 ${
                        on ? "bg-[#007aff] text-white ring-[#007aff]" : "bg-white ring-slate-200"
                      }`}
                    >
                      {name}
                    </button>
                  );
                })}
              </div>
            )}
          </div>
        ) : null}

        {step === 3 ? (
          <div className="space-y-3">
            <p className="text-[13px] text-[#6e6e73]">Mövzuları seçin (istəyə bağlı — boş buraxmaq olar).</p>
            {topicOptions.length === 0 ? (
              <p className="text-sm text-amber-800">Bu seçimə uyğun mövzu yoxdur — növbəti addıma keçin.</p>
            ) : (
              <ul className="max-h-64 space-y-1.5 overflow-y-auto">
                {topicOptions.map((t) => {
                  const on = topics.includes(t.topic_title);
                  return (
                    <li key={t.id}>
                      <label className="flex cursor-pointer items-start gap-2 rounded-[10px] bg-[#f2f2f7]/80 px-3 py-2">
                        <input
                          type="checkbox"
                          checked={on}
                          onChange={() => toggleTopic(t.topic_title)}
                          className="mt-1"
                        />
                        <span>
                          <span className="block text-[13px] font-medium text-[#1d1d1f]">{t.topic_title}</span>
                          <span className="text-[11px] text-[#6e6e73]">
                            {t.subject_name}
                            {t.grade_level != null ? ` · ${t.grade_level}-ci` : ""}
                            {t.subtopic_title ? ` · ${t.subtopic_title}` : ""}
                          </span>
                        </span>
                      </label>
                    </li>
                  );
                })}
              </ul>
            )}
          </div>
        ) : null}

        {step === 4 ? (
          <div className="grid gap-3 sm:grid-cols-2">
            <div className="sm:col-span-2 space-y-2">
              <p className="text-[13px] font-medium text-[#1d1d1f]">
                Şablon: {kindTpl?.totalQuestions ?? "—"} sual
                {kindTpl ? ` · ${kindTpl.optionsPerQuestion} variant` : ""}
              </p>
              {(subjects.length ? subjects : ["Ümumi"]).map((name, idx) => {
                const slot = kindTpl?.fixedSubjects
                  ? kindTpl.subjects.find((s) => s.name === name)
                  : kindTpl?.subjects[idx];
                const bl = slot?.blocks;
                return (
                  <div key={name} className="space-y-1">
                    <label className={examLabel}>
                      {name} — sual sayı
                      <input
                        className={examInput}
                        type="number"
                        min={1}
                        max={40}
                        value={subjectCounts[name] ?? slot?.count ?? 5}
                        onChange={(e) => {
                          const n = Math.max(1, Math.min(40, Number(e.target.value) || 1));
                          setSubjectCounts((prev) => ({ ...prev, [name]: n }));
                        }}
                        disabled={Boolean(bl?.length)}
                      />
                    </label>
                    {bl?.length ? (
                      <p className="text-[11px] text-[#6e6e73]">{blocksLabel(bl)}</p>
                    ) : null}
                  </div>
                );
              })}
            </div>
            <label className={examLabel}>
              Çətinlik
              <select
                className={examInput}
                value={difficulty}
                onChange={(e) => setDifficulty(e.target.value as Diff)}
              >
                <option value="easy">Asan</option>
                <option value="medium">Orta</option>
                <option value="hard">Çətin</option>
              </select>
            </label>
            <label className={examLabel}>
              Sual tipi
              <select className={examInput} value={qtype} onChange={(e) => setQtype(e.target.value)}>
                <option value="mcq">Qapalı (MCQ)</option>
                <option value="tf">D/Y</option>
                <option value="grid_in">Açıq (rəqəm)</option>
                <option value="essay">Esse</option>
              </select>
            </label>
            <label className={examLabel}>
              Variant sayı
              <select
                className={examInput}
                value={optionsCount}
                onChange={(e) => setOptionsCount(Number(e.target.value) || 5)}
              >
                <option value={4}>4 (A–D)</option>
                <option value={5}>5 (A–E)</option>
              </select>
            </label>
            <p className="sm:col-span-2 text-[13px] text-[#6e6e73]">
              Cəmi{" "}
              {expandSubjectsToGenerateSpecs(
                kindTpl,
                subjects.length ? subjects : ["Ümumi"],
                qtype,
                subjectCounts,
              ).reduce((sum, row) => sum + row.count, 0)}{" "}
              sual · növ: {kindDef?.label}
              {grades.length ? ` · sinif: ${grades.join(", ")}` : ""}
              {kindTpl?.subjects.some((s) => s.blocks?.length) ? " · DİM/ARTİ blok naxışı" : ""}
            </p>
          </div>
        ) : null}

        {step === 5 ? (
          <div className="space-y-4">
            <button
              type="button"
              className={examPrimaryBtn}
              disabled={genMut.isPending || !kind}
              onClick={() => {
                setOkMsg(null);
                genMut.mutate();
              }}
            >
              {genMut.isPending ? "AI hazırlayır…" : "AI ilə sual yarat"}
            </button>
            {okMsg ? <p className="text-[13px] text-emerald-700">{okMsg}</p> : null}
            {warnings.map((w) => (
              <p key={w} className="text-[12px] text-amber-800">
                {w}
              </p>
            ))}
            {drafts.length > 0 ? (
              <p className="text-[13px] text-[#6e6e73]">
                {drafts.length} sual hazırdır — «İrəli» ilə yoxlama panelinə keçin.
              </p>
            ) : null}
          </div>
        ) : null}

        {step === 6 && kind ? (
          <AiBrainReviewPanel
            examKind={kind}
            grades={grades}
            drafts={drafts}
            onChange={setDrafts}
            optionsPerQuestion={optionsCount}
            defaultQtype={qtype}
          />
        ) : null}

        {err ? <p className="mt-3 text-[13px] text-red-600">{err}</p> : null}

        <div className="mt-4 flex flex-wrap gap-2 border-t border-slate-100 pt-3">
          {step > 0 ? (
            <button type="button" className={examSecondaryBtn} onClick={() => setStep((s) => s - 1)}>
              Geri
            </button>
          ) : null}
          {step < STEPS.length - 1 ? (
            <button
              type="button"
              className={examPrimaryBtn}
              disabled={!canNext()}
              onClick={() => setStep((s) => s + 1)}
            >
              İrəli
            </button>
          ) : null}
        </div>
      </div>
    </div>
  );
}
