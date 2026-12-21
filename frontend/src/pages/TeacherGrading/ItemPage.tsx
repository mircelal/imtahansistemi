import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate, useParams } from "react-router-dom";
import axios from "axios";
import { api } from "../../api/client";
import {
  fetchGradingItem,
  gradingItemCropPath,
  saveGradingItem
} from "../../api/essayGrading";
import PageHeader from "../../components/ui/PageHeader";
import Button from "../../components/ui/Button";

function errMsg(e: unknown): string {
  if (axios.isAxiosError(e)) {
    const d = e.response?.data as { detail?: string } | undefined;
    if (typeof d?.detail === "string") return d.detail;
  }
  return "Xəta baş verdi.";
}

const ESSAY_STEPS = [
  { label: "0", share: 0 },
  { label: "1/3", share: 1 / 3 },
  { label: "1/2", share: 1 / 2 },
  { label: "2/3", share: 2 / 3 },
  { label: "1", share: 1 }
];

function essaySteps(scale?: number | null) {
  if (!scale || scale < 1) return ESSAY_STEPS;
  return Array.from({ length: scale + 1 }, (_, k) => ({
    label: scale <= 2 ? String(k / scale) : String(k),
    share: k / scale
  }));
}

function essayStepLabel(points: number, maxPoints: number, scale?: number | null): string {
  if (!(maxPoints > 0)) return String(points);
  const step = essaySteps(scale).find((s) => Math.abs(s.share * maxPoints - points) < 1e-6);
  if (!step) return String(Math.round(points * 100) / 100);
  if (scale && scale > 2) return `${step.label}/${scale}`;
  return maxPoints === 1 || scale ? step.label : `${step.label}·${maxPoints}`;
}

export default function TeacherGradingItemPage() {
  const { examId: raw, itemId: rawItem } = useParams();
  const examId = Number(raw);
  const itemId = rawItem ? decodeURIComponent(rawItem) : "";
  const navigate = useNavigate();
  const qc = useQueryClient();

  const itemQ = useQuery({
    queryKey: ["grading-item", examId, itemId],
    queryFn: () => fetchGradingItem(examId, itemId),
    enabled: Number.isFinite(examId) && examId > 0 && Boolean(itemId)
  });

  const item = itemQ.data;
  const [pts, setPts] = useState("");
  const [notes, setNotes] = useState("");
  const [cropUrl, setCropUrl] = useState<string | null>(null);

  useEffect(() => {
    if (!item) return;
    setPts(item.awarded_points != null ? String(item.awarded_points) : "");
    setNotes(item.notes ?? "");
  }, [item]);

  useEffect(() => {
    if (!item?.has_crop || !Number.isFinite(examId)) {
      setCropUrl(null);
      return;
    }
    let revoked: string | null = null;
    let cancelled = false;
    (async () => {
      try {
        const { data } = await api.get<Blob>(gradingItemCropPath(examId, item.item_id), { responseType: "blob" });
        if (cancelled) return;
        const url = URL.createObjectURL(data);
        revoked = url;
        setCropUrl(url);
      } catch {
        if (!cancelled) setCropUrl(null);
      }
    })();
    return () => {
      cancelled = true;
      if (revoked) URL.revokeObjectURL(revoked);
    };
  }, [examId, item?.has_crop, item?.item_id]);

  const saveMut = useMutation({
    mutationFn: () =>
      saveGradingItem(examId, itemId, {
        awarded_points: Number(pts),
        notes: notes.trim() || null
      }),
    onSuccess: async (saved) => {
      await qc.invalidateQueries({ queryKey: ["grading-item", examId, itemId] });
      await qc.invalidateQueries({ queryKey: ["grading-items", examId] });
      if (saved.next_item_id) {
        navigate(`/yoxlama/${examId}/cavab/${encodeURIComponent(saved.next_item_id)}`);
      }
    }
  });

  if (!Number.isFinite(examId) || !itemId) {
    return <p className="p-6 text-sm text-red-600">Cavab tapılmadı.</p>;
  }

  return (
    <div className="page-container-wide space-y-5">
      <PageHeader
        title={item ? `Sual #${item.question_number}` : "Cavab"}
        subtitle={item ? item.student_name : "Yüklənir…"}
        action={
          <div className="flex flex-wrap gap-2">
            <Link
              to={`/yoxlama/${examId}`}
              className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-medium text-slate-800 hover:bg-slate-50"
            >
              Siyahı
            </Link>
            {item?.prev_item_id ? (
              <Link
                to={`/yoxlama/${examId}/cavab/${encodeURIComponent(item.prev_item_id)}`}
                className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-medium text-slate-800 hover:bg-slate-50"
              >
                Əvvəlki
              </Link>
            ) : null}
            {item?.next_item_id ? (
              <Link
                to={`/yoxlama/${examId}/cavab/${encodeURIComponent(item.next_item_id)}`}
                className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-medium text-slate-800 hover:bg-slate-50"
              >
                Növbəti
              </Link>
            ) : null}
          </div>
        }
      />

      {itemQ.isLoading ? (
        <p className="text-sm text-slate-500">Yüklənir…</p>
      ) : !item ? (
        <p className="text-sm text-red-600">Cavab yüklənmədi.</p>
      ) : (
        <div className="grid gap-4 lg:grid-cols-2">
          <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
            <p className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">Sual</p>
            <div className="mt-2 whitespace-pre-wrap text-sm leading-relaxed text-slate-900">{item.stem}</div>
            {item.rubric ? (
              <div className="mt-4 rounded-xl border border-amber-100 bg-amber-50 px-3 py-2 text-sm text-amber-950">
                <p className="text-[11px] font-semibold uppercase tracking-wide">Rubrik</p>
                <p className="mt-1 whitespace-pre-wrap">{item.rubric}</p>
              </div>
            ) : null}
            {item.model_answer ? (
              <div className="mt-4 rounded-xl border border-sky-100 bg-sky-50 px-3 py-2 text-sm text-sky-950">
                <p className="text-[11px] font-semibold uppercase tracking-wide">Nümunə həll</p>
                <p className="mt-1 whitespace-pre-wrap">{item.model_answer}</p>
              </div>
            ) : null}
            {item.ai_status ? (
              <div className="mt-4 rounded-xl border border-violet-100 bg-violet-50 px-3 py-2 text-sm text-violet-950">
                <p className="text-[11px] font-semibold uppercase tracking-wide">
                  AI: {item.ai_status}
                  {item.ai_confidence != null ? ` · ${(item.ai_confidence * 100).toFixed(0)}%` : ""}
                </p>
                {item.ai_reason ? <p className="mt-1 whitespace-pre-wrap">{item.ai_reason}</p> : null}
                {item.ai_suggested_points != null ? (
                  <p className="mt-1 text-xs">
                    Təklif olunan bal: {essayStepLabel(item.ai_suggested_points, item.max_points, item.scale)}
                  </p>
                ) : null}
              </div>
            ) : null}
            <p className="mt-4 text-xs text-slate-500">
              {item.scale && item.scale > 2 ? `${item.scale} ballıq şkala` : `Maksimum bal: ${item.max_points}`}
            </p>
          </section>

          <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
            <p className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">Tələbə cavabı</p>
            {item.source === "online" ? (
              <div className="mt-2 min-h-[8rem] whitespace-pre-wrap rounded-xl border border-slate-100 bg-slate-50 px-3 py-2 text-sm text-slate-800">
                {item.student_answer?.trim() ? item.student_answer : <span className="text-slate-400">Boş cavab</span>}
              </div>
            ) : (
              <>
                {cropUrl ? (
                  <img src={cropUrl} alt="Essay crop" className="mt-2 max-h-[28rem] w-full rounded-xl border object-contain" />
                ) : (
                  <p className="mt-2 text-sm text-slate-500">Şəkil yoxdur və ya yüklənir…</p>
                )}
                {item.ai_ocr_text || item.student_answer ? (
                  <div className="mt-3 whitespace-pre-wrap rounded-xl border border-slate-100 bg-slate-50 px-3 py-2 text-sm text-slate-800">
                    <p className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">OCR mətn</p>
                    <p className="mt-1">{item.ai_ocr_text || item.student_answer}</p>
                  </div>
                ) : null}
              </>
            )}

            <div className="mt-5 space-y-3">
              <div className="text-sm font-medium text-slate-700">
                Bal
                <div className="mt-1 flex flex-wrap gap-2" role="radiogroup" aria-label="Bal">
                  {essaySteps(item.scale).map((s) => {
                    const value = String(s.share * item.max_points);
                    const active = pts !== "" && Math.abs(Number(pts) - Number(value)) < 1e-6;
                    return (
                      <button
                        key={s.label}
                        type="button"
                        role="radio"
                        aria-checked={active}
                        onClick={() => setPts(value)}
                        className={`min-w-[3.5rem] rounded-lg border px-3 py-2 text-sm font-semibold ${
                          active
                            ? "border-[#007aff] bg-[#007aff] text-white"
                            : "border-slate-300 bg-white text-slate-800 hover:bg-slate-50"
                        }`}
                      >
                        {item.scale || item.max_points === 1 ? s.label : `${s.label}·${item.max_points}`}
                      </button>
                    );
                  })}
                </div>
              </div>
              <label className="block text-sm font-medium text-slate-700">
                Rəy / qeyd
                <textarea
                  className="mt-1 min-h-[5rem] w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  value={notes}
                  onChange={(e) => setNotes(e.target.value)}
                  placeholder="İstəyə bağlı"
                />
              </label>
              {saveMut.isError ? <p className="text-sm text-red-600">{errMsg(saveMut.error)}</p> : null}
              <div className="flex flex-wrap gap-2">
                <Button
                  disabled={saveMut.isPending || pts === "" || Number.isNaN(Number(pts))}
                  onClick={() => saveMut.mutate()}
                >
                  {saveMut.isPending ? "Saxlanılır…" : item.next_item_id ? "Yadda saxla və növbəti" : "Yadda saxla"}
                </Button>
                <Button
                  variant="secondary"
                  disabled={saveMut.isPending || pts === "" || Number.isNaN(Number(pts))}
                  onClick={async () => {
                    await saveGradingItem(examId, itemId, {
                      awarded_points: Number(pts),
                      notes: notes.trim() || null
                    });
                    await qc.invalidateQueries({ queryKey: ["grading-item", examId, itemId] });
                    await qc.invalidateQueries({ queryKey: ["grading-items", examId] });
                  }}
                >
                  Yalnız yadda saxla
                </Button>
              </div>
            </div>
          </section>
        </div>
      )}
    </div>
  );
}
