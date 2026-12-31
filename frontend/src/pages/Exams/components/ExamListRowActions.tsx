import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { downloadAnswerSheetPdf, getApiErrorMessage } from "../../../api/answerSheets";
import type { Exam } from "../../../api/exams";
import {
  downloadExamBookletCover,
  downloadExamQuestionBooklet,
  downloadExamQuestionBookletDocx,
} from "../../../api/exams";
import { DEFAULT_BOOKLET_VARIANTS, resolveBookletConfig } from "../../../constants/bookletLayoutSpec";
import { useAuthStore } from "../../../store/authStore";

type Props = {
  exam: Exam;
  scanReady: boolean;
  /** Platform imtahanı kurs üçün yalnız baxış + satışdır */
  canEdit?: boolean;
  onSell?: () => void;
};

export function examListVariants(exam: Exam): string[] {
  const v = resolveBookletConfig(exam.grading_config).variants;
  return v && v.length > 0 ? v : [...DEFAULT_BOOKLET_VARIANTS];
}

const quietBtn =
  "inline-flex h-9 items-center justify-center rounded-full px-3.5 text-[13px] font-medium text-[#1d1d1f] transition hover:bg-[#e8e8ed] active:scale-[0.97]";
const menuItem =
  "flex w-full items-center justify-between gap-3 px-3.5 py-2.5 text-left text-[14px] text-[#1d1d1f] transition hover:bg-[#f2f2f7] disabled:cursor-not-allowed disabled:text-[#c7c7cc]";
const menuHeading = "px-3.5 pb-1 pt-2.5 text-[11px] font-semibold uppercase tracking-wide text-[#8e8e93]";

/**
 * Sətir əməliyyatları: bir əsas (Dashboard) + Skan + "⋯" menyu.
 * Əvvəl hər sətirdə 6 düymə var idi — siyahı oxunmurdu.
 */
export default function ExamListRowActions({ exam, scanReady, canEdit = true, onSell }: Props) {
  const isAdmin = useAuthStore((s) => s.user?.role === "admin");
  const [busy, setBusy] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [open, setOpen] = useState(false);
  const rootRef = useRef<HTMLDivElement>(null);

  const variants = examListVariants(exam);
  const hasSheet = (exam.confirmed_sheet_templates ?? 0) > 0;
  const hasQuestions = (exam.questions_registered ?? 0) > 0;
  const online = exam.delivery_mode === "online" || exam.delivery_mode === "hybrid";

  useEffect(() => {
    if (!open) return;
    const onDown = (ev: MouseEvent) => {
      if (rootRef.current && !rootRef.current.contains(ev.target as Node)) setOpen(false);
    };
    const onKey = (ev: KeyboardEvent) => {
      if (ev.key === "Escape") setOpen(false);
    };
    document.addEventListener("mousedown", onDown);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDown);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  const run = async (key: string, fn: () => Promise<void>) => {
    setErr(null);
    setBusy(key);
    try {
      await fn();
      setOpen(false);
    } catch (e) {
      setErr(getApiErrorMessage(e));
    } finally {
      setBusy(null);
    }
  };

  return (
    <div
      ref={rootRef}
      className="relative flex items-center justify-end gap-0.5"
      data-row-action
      onClick={(e) => e.stopPropagation()}
      onKeyDown={(e) => e.stopPropagation()}
    >
      {onSell ? (
        <button type="button" className={`${quietBtn} !font-semibold !text-[#007aff]`} onClick={onSell}>
          Sat
        </button>
      ) : null}
      <Link to={`/exams/${exam.id}/dashboard`} className={`${quietBtn} hidden sm:inline-flex`}>
        Dashboard
      </Link>
      <Link
        to={`/scan?exam=${exam.id}`}
        className={`${quietBtn} hidden sm:inline-flex ${scanReady ? "!text-[#007aff]" : "!text-[#8e8e93]"}`}
        title={scanReady ? "Skan panelinə keç" : "Skan — imtahan tam hazır deyil"}
      >
        Skan
      </Link>
      <button
        type="button"
        className="inline-flex h-9 w-9 items-center justify-center rounded-full text-[18px] leading-none text-[#6e6e73] transition hover:bg-[#e8e8ed] active:scale-[0.95]"
        aria-label="Digər əməliyyatlar"
        aria-haspopup="menu"
        aria-expanded={open}
        onClick={() => setOpen((v) => !v)}
      >
        ···
      </button>

      {open && (
        <div
          role="menu"
          className="absolute right-0 top-full z-30 mt-1 max-h-[min(70vh,460px)] w-[250px] overflow-y-auto rounded-2xl bg-white/95 py-1.5 shadow-[0_8px_30px_rgba(0,0,0,0.14)] ring-1 ring-black/5 backdrop-blur"
        >
          <Link to={`/exams/${exam.id}/dashboard`} className={`${menuItem} sm:hidden`} role="menuitem">
            Dashboard
          </Link>
          <Link to={`/scan?exam=${exam.id}`} className={`${menuItem} sm:hidden`} role="menuitem">
            Skan {!scanReady && <span className="text-[12px] text-[#8e8e93]">hazır deyil</span>}
          </Link>
          {canEdit ? (
            <>
              <Link to={`/exams/yarat?exam=${exam.id}`} className={menuItem} role="menuitem">
                Giriş (addımlar)
              </Link>
              <Link to={`/exams/yarat?exam=${exam.id}&wizardStep=0`} className={menuItem} role="menuitem">
                {exam.is_locked ? "Baxış" : "Redaktə"}
              </Link>
            </>
          ) : (
            <p className="px-3.5 py-2 text-[13px] text-[#6e6e73]">Platform imtahanı — redaktə bağlıdır. Bilet kassadan satılır.</p>
          )}
          {online && isAdmin ? (
            <Link to={`/exams/${exam.id}/online`} className={menuItem} role="menuitem">
              Onlayn cəhdlər
            </Link>
          ) : null}

          <div className="my-1 h-px bg-[#f2f2f7]" />
          <p className={menuHeading}>{isAdmin ? "Endir" : "Fayllar"}</p>
          <button
            type="button"
            role="menuitem"
            className={menuItem}
            disabled={!hasSheet || busy != null}
            onClick={() => run("sheet", () => downloadAnswerSheetPdf(exam.id))}
          >
            <span>
              {isAdmin
                ? busy === "sheet" ? "Endirilir…" : "Cavab kartı (PDF)"
                : busy === "sheet" ? "Hazırlanır…" : "Cavab kartını çap et"}
            </span>
            {!hasSheet && <span className="text-[12px] text-[#8e8e93]">təsdiqlənməyib</span>}
          </button>
          {variants.map((variant) => {
            const tag = variants.length > 1 ? ` ${variant}` : "";
            return (
              <div key={variant}>
                {variants.length > 1 && (
                  <p className="px-3.5 pt-2 text-[11px] font-semibold text-[#8e8e93]">Variant {variant}</p>
                )}
                <button
                  type="button"
                  role="menuitem"
                  className={menuItem}
                  disabled={!hasQuestions || busy != null}
                  onClick={() => run(`booklet-${variant}`, () => downloadExamQuestionBooklet(exam.id, { variant }))}
                >
                  {busy === `booklet-${variant}` ? "Endirilir…" : `Sual kitabçası${tag} (PDF)`}
                </button>
                <button
                  type="button"
                  role="menuitem"
                  className={menuItem}
                  disabled={!hasQuestions || busy != null}
                  onClick={() => run(`docx-${variant}`, () => downloadExamQuestionBookletDocx(exam.id, { variant }))}
                >
                  {busy === `docx-${variant}` ? "Endirilir…" : `Sual kitabçası${tag} (DOCX)`}
                </button>
                <button
                  type="button"
                  role="menuitem"
                  className={menuItem}
                  disabled={busy != null}
                  onClick={() => run(`cover-${variant}`, () => downloadExamBookletCover(exam.id, { variant }))}
                >
                  {busy === `cover-${variant}` ? "Endirilir…" : `Qapaq${tag} (PDF)`}
                </button>
              </div>
            );
          })}
          {!hasQuestions && <p className="px-3.5 py-2 text-[12px] text-amber-700">Kitabça üçün sual əlavə edin</p>}
          {err && <p className="px-3.5 py-2 text-[12px] text-red-600">{err}</p>}
        </div>
      )}
    </div>
  );
}
