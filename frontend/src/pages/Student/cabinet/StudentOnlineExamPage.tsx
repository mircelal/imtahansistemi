import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { getApiErrorMessage } from "../../../api/answerSheets";
import {
  enrollOnlineExam,
  fetchOnlineAccess,
  fetchOnlineAttempt,
  heartbeatOnlineAttempt,
  saveOnlineAnswers,
  startOnlineExam,
  submitOnlineAttempt,
  type OnlineQuestion,
} from "../../../api/studentCabinet";

function choices(q: OnlineQuestion) {
  if (!q.options) return [];
  if (Array.isArray(q.options)) return q.options.map((label, i) => [String.fromCharCode(65 + i), label] as const);
  return Object.entries(q.options).filter(([key]) => key !== "answer_length" && key !== "alphabet");
}

function toggle(current: string, letter: string) {
  const set = new Set(current.toUpperCase().split("").filter(Boolean));
  if (!set.delete(letter)) set.add(letter);
  return [...set].sort().join("");
}

function clock(sec: number) {
  const s = Math.max(0, sec);
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

export default function StudentOnlineExamPage() {
  const examId = Number(useParams().examId);
  const nav = useNavigate();
  const qc = useQueryClient();
  const access = useQuery({
    queryKey: ["online-access", examId],
    queryFn: () => fetchOnlineAccess(examId),
    enabled: examId > 0,
    refetchInterval: 5000,
  });
  const [attemptId, setAttemptId] = useState<number | null>(null);
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [left, setLeft] = useState(0);
  const [done, setDone] = useState<{ score: number | null; max: number | null; show: boolean; pending: number } | null>(null);
  const [err, setErr] = useState("");
  const saveTimer = useRef<number | null>(null);

  const attempt = useQuery({
    queryKey: ["online-attempt", attemptId],
    queryFn: () => fetchOnlineAttempt(attemptId!),
    enabled: attemptId != null && !done,
  });

  useEffect(() => {
    const a = access.data;
    if (!a || attemptId || done) return;
    if (a.can_resume && a.attempt_id) setAttemptId(a.attempt_id);
    if (a.can_view_result && a.attempt_id) setAttemptId(a.attempt_id);
  }, [access.data, attemptId, done]);

  useEffect(() => {
    const row = attempt.data;
    if (!row) return;
    setAnswers(Object.fromEntries(Object.entries(row.answers).map(([k, v]) => [k, v == null ? "" : String(v)])));
    setLeft(row.seconds_remaining);
    if (row.status !== "in_progress") {
      setDone({ score: row.score, max: row.max_score, show: row.show_results, pending: 0 });
    }
  }, [attempt.data]);

  useEffect(() => {
    if (!attemptId || done) return;
    const tick = window.setInterval(() => setLeft((n) => Math.max(0, n - 1)), 1000);
    const beat = window.setInterval(() => {
      heartbeatOnlineAttempt(attemptId).then((r) => {
        setLeft(r.seconds_remaining);
        if (r.auto_submitted) qc.invalidateQueries({ queryKey: ["online-attempt", attemptId] });
      }).catch(() => {});
    }, 15000);
    return () => {
      window.clearInterval(tick);
      window.clearInterval(beat);
    };
  }, [attemptId, done, qc]);

  const enroll = useMutation({
    mutationFn: () => enrollOnlineExam(examId),
    onSuccess: (res) => {
      if (res.checkout_url) window.location.assign(res.checkout_url);
      else qc.invalidateQueries({ queryKey: ["online-access", examId] });
    },
    onError: (e) => setErr(getApiErrorMessage(e)),
  });
  const start = useMutation({
    mutationFn: () => startOnlineExam(examId),
    onSuccess: (row) => {
      setAttemptId(row.id);
      setAnswers(Object.fromEntries(Object.entries(row.answers).map(([k, v]) => [k, v == null ? "" : String(v)])));
      setLeft(row.seconds_remaining);
    },
    onError: (e) => setErr(getApiErrorMessage(e)),
  });
  const submit = useMutation({
    mutationFn: () => submitOnlineAttempt(attemptId!),
    onSuccess: (res) => setDone({ score: res.score, max: res.max_score, show: res.show_results, pending: res.essay_pending }),
    onError: (e) => setErr(getApiErrorMessage(e)),
  });

  const questions = attempt.data?.questions ?? [];
  const playing = Boolean(attemptId && attempt.data?.status === "in_progress" && !done);

  function answer(qid: number, value: string) {
    const next = { ...answers, [String(qid)]: value };
    setAnswers(next);
    if (saveTimer.current) window.clearTimeout(saveTimer.current);
    saveTimer.current = window.setTimeout(() => {
      if (attemptId) saveOnlineAnswers(attemptId, { [String(qid)]: value }).catch(() => {});
    }, 400);
  }

  const a = access.data;
  const title = a?.title ?? "Onlayn imtahan";

  if (done) {
    return (
      <div className="mx-auto w-full max-w-[720px] px-4 py-6">
        <h1 className="text-[22px] font-extrabold text-[#14302e]">{title}</h1>
        <p className="mt-3 text-sm text-[#14302e]">
          {done.show && done.score != null ? `Nəticə: ${done.score} / ${done.max ?? "—"}` : "Cavablarınız qəbul olundu."}
        </p>
        {done.pending ? <p className="mt-2 text-sm text-[#5c6b6a]">Açıq suallar yoxlanılır.</p> : null}
        <Link to="/onlayn" className="mt-4 inline-block text-sm font-semibold text-[#0B5F5C]">Onlayn siyahıya qayıt</Link>
      </div>
    );
  }

  if (playing) {
    return (
      <div className="mx-auto w-full max-w-[720px] px-4 pb-8 pt-3">
        <div className="mb-3 flex items-center justify-between">
          <h1 className="text-[18px] font-extrabold text-[#14302e]">{title}</h1>
          <p className="text-sm font-bold text-[#0B5F5C]">{clock(left)}</p>
        </div>
        <div className="space-y-4">
          {questions.map((q) => {
            const opts = choices(q);
            const value = answers[String(q.id)] ?? "";
            return (
              <section key={q.id} className="rounded-2xl border border-[#d7e3e2] bg-white p-3">
                <p className="mb-2 text-sm font-bold text-[#14302e]">{q.display_no}.</p>
                <div className="prose prose-sm max-w-none text-[#14302e]" dangerouslySetInnerHTML={{ __html: q.stem }} />
                {opts.length ? (
                  <div className="mt-2 space-y-2">
                    {opts.map(([key, label]) => {
                      const on = q.multi ? value.toUpperCase().includes(key) : value === key;
                      return (
                        <button
                          key={key}
                          type="button"
                          onClick={() => answer(q.id, q.multi ? toggle(value, key) : key)}
                          className={`block w-full rounded-xl border px-3 py-2 text-left text-sm ${on ? "border-[#0B5F5C] bg-[#E6F3F2]" : "border-[#d7e3e2]"}`}
                        >
                          <b>{key}.</b> <span dangerouslySetInnerHTML={{ __html: label }} />
                        </button>
                      );
                    })}
                  </div>
                ) : (
                  <input
                    className="mt-2 w-full rounded-xl border border-[#d7e3e2] px-3 py-2 text-sm"
                    value={value}
                    onChange={(e) => answer(q.id, e.target.value)}
                  />
                )}
              </section>
            );
          })}
        </div>
        {err ? <p className="mt-3 text-sm text-[#b42318]">{err}</p> : null}
        <button type="button" className="mt-4 rounded-xl bg-[#0B5F5C] px-4 py-2 text-sm font-semibold text-white" disabled={submit.isPending} onClick={() => submit.mutate()}>
          Təhvil ver
        </button>
      </div>
    );
  }

  return (
    <div className="mx-auto w-full max-w-[720px] px-4 py-6">
      <button type="button" className="mb-3 text-sm font-semibold text-[#0B5F5C]" onClick={() => nav("/onlayn")}>Onlayn</button>
      <h1 className="text-[22px] font-extrabold text-[#14302e]">{title}</h1>
      {access.isLoading ? <p className="mt-3 text-sm text-[#5c6b6a]">Yüklənir…</p> : null}
      {a?.description ? <p className="mt-2 text-sm text-[#5c6b6a]">{a.description}</p> : null}
      {a ? (
        <p className="mt-2 text-sm text-[#14302e]">
          {a.is_free ? "Pulsuz" : `${a.price_amount} ${a.currency}`}
          {a.duration_minutes ? ` · ${a.duration_minutes} dəqiqə` : ""}
        </p>
      ) : null}
      {a?.entitlement_reason ? <p className="mt-2 text-sm text-[#5c6b6a]">{a.entitlement_reason}</p> : null}
      {a?.ready_message ? <p className="mt-2 text-sm text-[#5c6b6a]">{a.ready_message}</p> : null}
      {err || access.isError ? <p className="mt-2 text-sm text-[#b42318]">{err || "İmtahan açılmadı."}</p> : null}
      <div className="mt-4 flex flex-wrap gap-2">
        {a && !a.entitled ? (
          <button type="button" className="rounded-xl bg-[#0B5F5C] px-4 py-2 text-sm font-semibold text-white" disabled={enroll.isPending} onClick={() => enroll.mutate()}>
            {a.payment_path === "free" ? "Qeydiyyat" : "Ödənişə keç"}
          </button>
        ) : null}
        {a?.can_start ? (
          <button type="button" className="rounded-xl bg-[#0B5F5C] px-4 py-2 text-sm font-semibold text-white" disabled={start.isPending} onClick={() => start.mutate()}>
            Başla
          </button>
        ) : null}
        {a?.can_resume ? (
          <button type="button" className="rounded-xl bg-[#0B5F5C] px-4 py-2 text-sm font-semibold text-white" onClick={() => a.attempt_id && setAttemptId(a.attempt_id)}>
            Davam et
          </button>
        ) : null}
      </div>
    </div>
  );
}
