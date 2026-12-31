import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import type { SheetListItem } from "../../../api/answerSheets";
import { getApiErrorMessage } from "../../../api/answerSheets";
import type { AnswerSheetPresetOut } from "../../../api/sheetPresets";
import { ensureUniversalStocks } from "../../../api/sheetStocks";
import type { AnswerSheetStockOut } from "../../../api/sheetStocks";
import LiveSheetPreview from "../../AnswerSheetDesigner/LiveSheetPreview";
import {
  defaultAnswerCardIdentity,
  type AnswerCardIdentitySelection,
} from "../buildAnswerCardIdentity";
import {
  examFieldGrid,
  examInput,
  examLabel,
  examPrimaryBtn,
  examSecondaryBtn,
} from "./examUiTokens";

type ExamSheetMeta = {
  course_id: number | null;
  question_count: number;
  grading_config?: Record<string, unknown> | null;
  answer_sheet_preset_id?: number | null;
  answer_sheet_preset?: { id: number; name: string } | null;
  stock_sheet_id?: number | null;
  stock_sheet?: {
    id: number;
    name: string;
    stock_uuid: string;
    max_question_count: number;
  } | null;
};

type WalletInfo = {
  scan_price_per_sheet?: number | null;
  currency: string;
  balance: number;
  estimated_sheets_remaining?: number | null;
};

type SheetMode = "stock" | "custom";

type Props = {
  examId: number;
  exam: ExamSheetMeta | undefined;
  answerKeyOnlyMode: boolean;
  answerKeyComplete: boolean;
  /** false ikən açar natamam mesajını göstərmə */
  readinessKnown?: boolean;
  readyForScan: boolean;
  usesStockSheet: boolean;
  userRole?: string | null;
  examCourseId: number | null;
  wallet: WalletInfo | null | undefined;

  participantLabel: string;
  participantCode: string;
  onParticipantLabel: (v: string) => void;
  onParticipantCode: (v: string) => void;

  omrTwoPageStitched: boolean;
  onOmrTwoPageStitched: (v: boolean) => void;

  answerCardIdentity: AnswerCardIdentitySelection;
  onAnswerCardIdentity: (
    updater: AnswerCardIdentitySelection | ((prev: AnswerCardIdentitySelection) => AnswerCardIdentitySelection),
  ) => void;
  answerCardTitle: string;
  answerCardSubtitle: string;
  onAnswerCardTitle: (v: string) => void;
  onAnswerCardSubtitle: (v: string) => void;
  onSaveIdentity: () => void;
  identitySavePending: boolean;
  identitySaveError: string | null;

  presets: AnswerSheetPresetOut[];
  presetsLoading: boolean;
  onLinkPreset: (id: number | null) => void;
  presetLinkPending: boolean;

  stocks: AnswerSheetStockOut[];
  stocksLoading: boolean;
  onLinkStock: (id: number | null) => void;
  stockLinkPending: boolean;
  stockLinkError: unknown;

  previewPayload: {
    template_config: Record<string, unknown>;
    layout_preset_id?: number;
  } | null;

  sheets: SheetListItem[];
  sheetsLoading: boolean;

  pdfMsg: string | null;
  genPending: boolean;
  genError: unknown;
  draftPending: boolean;
  draftError: unknown;
  finalizePending: boolean;
  finalizeError: unknown;

  onGenerate: () => void;
  onDraft: () => void;
  onDownloadLatest: () => void;
  onDownloadSheet: (sheetUuid: string) => void;
  onFinalize: (templateId: number) => void;
};

const IDENTITY_FIELDS = [
  ["student_code", "Şagird nömrəsi"],
  ["school", "Məktəb"],
  ["class_num", "Sinif"],
  ["phone", "Telefon"],
  ["first_name", "Ad"],
  ["last_name", "Soyad"],
  ["father_name", "Ata adı"],
  ["foreign_lang", "Xarici dil"],
  ["group", "Qrup"],
  ["variant", "Variant"],
  ["section", "Bölmə"],
] as const;

const detailsCls =
  "group overflow-hidden rounded-2xl bg-white shadow-sm ring-1 ring-slate-200/70";
const summaryCls =
  "flex cursor-pointer list-none items-center justify-between px-4 py-3 text-[15px] font-medium text-[#1d1d1f] sm:px-5 [&::-webkit-details-marker]:hidden";

export default function ExamAnswerSheetStep({
  examId,
  exam,
  answerKeyOnlyMode,
  answerKeyComplete,
  readinessKnown = true,
  readyForScan,
  usesStockSheet,
  userRole,
  examCourseId,
  wallet,
  participantLabel,
  participantCode,
  onParticipantLabel,
  onParticipantCode,
  omrTwoPageStitched,
  onOmrTwoPageStitched,
  answerCardIdentity,
  onAnswerCardIdentity,
  answerCardTitle,
  answerCardSubtitle,
  onAnswerCardTitle,
  onAnswerCardSubtitle,
  onSaveIdentity,
  identitySavePending,
  identitySaveError,
  presets,
  presetsLoading,
  onLinkPreset,
  presetLinkPending,
  stocks,
  stocksLoading,
  onLinkStock,
  stockLinkPending,
  stockLinkError,
  previewPayload,
  sheets,
  sheetsLoading,
  pdfMsg,
  genPending,
  genError,
  draftPending,
  draftError,
  finalizePending,
  finalizeError,
  onGenerate,
  onDraft,
  onDownloadLatest,
  onDownloadSheet,
  onFinalize,
}: Props) {
  const queryClient = useQueryClient();
  const [universalPending, setUniversalPending] = useState(false);
  const canDesign =
    userRole === "admin" || userRole === "manager" || userRole === "operator";
  const confirmedSheets = sheets.filter((s) => !s.is_draft && s.pdf_path);
  const hasConfirmedPdf = confirmedSheets.length > 0;
  const qc = exam?.question_count ?? 0;

  // Default: hazır kart — siyahı yüklənənə qədər də stok rejimi
  const [sheetMode, setSheetMode] = useState<SheetMode>(() =>
    usesStockSheet || !hasConfirmedPdf ? "stock" : "custom",
  );
  const [userPickedCustom, setUserPickedCustom] = useState(false);

  useEffect(() => {
    if (usesStockSheet) {
      setSheetMode("stock");
      return;
    }
    if (userPickedCustom) return;
    if (!hasConfirmedPdf) {
      setSheetMode("stock");
    }
  }, [usesStockSheet, userPickedCustom, hasConfirmedPdf]);

  const recommendedStockId = (() => {
    if (qc < 1 || stocks.length === 0) return null;
    const fitting = stocks.filter((s) => s.max_question_count >= qc);
    const gc = exam?.grading_config ?? {};
    const ruleCard = String(gc.answer_card ?? "").trim();
    const byRule = ruleCard ? fitting.find((s) => s.name === ruleCard) : undefined;
    if (byRule) return byRule.id;
    // Qaydasız (sərbəst) imtahan: 1–8 sinif CK tipli 100 suallıq kart (100-dən çox sualda 125-lik).
    const plain = String(gc.score_rule ?? "").trim()
      ? []
      : fitting.filter((s) => /^Universal · \d+ sual · A4/.test(s.name) && s.max_question_count >= 100);
    const sorted = [...(plain.length ? plain : fitting)].sort(
      (a, b) => a.max_question_count - b.max_question_count || a.id - b.id,
    );
    return sorted[0]?.id ?? null;
  })();

  // Ağıllı seçim: kart seçilməyibsə imtahana ən uyğun (ən kiçik tutumlu) kart avtomatik bağlanır.
  const autoLinkedFor = useRef<number | null>(null);
  useEffect(() => {
    if (
      !exam ||
      exam.stock_sheet_id ||
      hasConfirmedPdf ||
      userPickedCustom ||
      stockLinkPending ||
      recommendedStockId == null ||
      autoLinkedFor.current === examId
    ) {
      return;
    }
    autoLinkedFor.current = examId;
    onLinkStock(recommendedStockId);
  }, [
    exam,
    examId,
    hasConfirmedPdf,
    userPickedCustom,
    stockLinkPending,
    recommendedStockId,
    onLinkStock,
  ]);

  const orderedStocks = [...stocks].sort((a, b) => {
    const fa = qc <= a.max_question_count ? 0 : 1;
    const fb = qc <= b.max_question_count ? 0 : 1;
    return fa - fb || a.max_question_count - b.max_question_count || a.id - b.id;
  });

  function chooseMode(mode: SheetMode) {
    setSheetMode(mode);
    setUserPickedCustom(mode === "custom");
    if (mode === "custom" && usesStockSheet) {
      onLinkStock(null);
    }
  }

  const showStockUi = sheetMode === "stock";
  const stockSelected = Boolean(exam?.stock_sheet_id && exam?.stock_sheet);
  const customPdfReady = !showStockUi && hasConfirmedPdf;
  const cardReady = stockSelected || customPdfReady;

  return (
    <div className="space-y-4">
      <div>
        <h3 className="text-base font-semibold text-slate-900">Cavab kartı</h3>
        <p className="mt-1 text-sm text-slate-600">Bir kart seçin.</p>

        <div className="mt-4 rounded-xl bg-[#f2f2f7]/80 p-3 ring-1 ring-slate-200/70">
          <div className="flex flex-wrap items-start justify-between gap-2">
            <div>
              <p className="text-[13px] font-semibold text-[#1d1d1f]">Üst başlıq</p>
              <p className="mt-0.5 text-[12px] text-[#6e6e73]">
                Magenta zolaqdakı mətn — boşdursa «CAVAB KARTI».
              </p>
            </div>
            <button
              type="button"
              className="rounded-lg bg-slate-900 px-3 py-1.5 text-xs font-semibold text-white hover:bg-slate-800 disabled:opacity-50"
              disabled={identitySavePending}
              onClick={onSaveIdentity}
            >
              {identitySavePending ? "Saxlanır…" : "Saxla"}
            </button>
          </div>
          <label className={`${examLabel} mt-2`}>
            Başlıq
            <input
              className={examInput}
              maxLength={72}
              placeholder="Cavab Kartı — bizim mətn bura gələcək"
              value={answerCardTitle}
              onChange={(e) => onAnswerCardTitle(e.target.value)}
            />
          </label>
          <label className={`${examLabel} mt-2`}>
            Alt sətir (istəyə bağlı)
            <input
              className={examInput}
              maxLength={120}
              placeholder="məs. 11-ci sinif · dekabr 2026"
              value={answerCardSubtitle}
              onChange={(e) => onAnswerCardSubtitle(e.target.value)}
            />
          </label>
        </div>
      </div>

      <div
        className="grid grid-cols-2 gap-1 rounded-2xl bg-[#e8e8ed] p-1"
        role="tablist"
        aria-label="Cavab kartı növü"
      >
        <button
          type="button"
          role="tab"
          aria-selected={showStockUi}
          className={`min-h-11 rounded-[14px] px-3 text-[14px] font-semibold transition ${
            showStockUi
              ? "bg-white text-slate-900 shadow-sm"
              : "text-slate-600 hover:text-slate-900"
          }`}
          onClick={() => chooseMode("stock")}
        >
          Hazır kartlar
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={!showStockUi}
          className={`min-h-11 rounded-[14px] px-3 text-[14px] font-semibold transition ${
            !showStockUi
              ? "bg-white text-slate-900 shadow-sm"
              : "text-slate-600 hover:text-slate-900"
          }`}
          onClick={() => chooseMode("custom")}
        >
          Xüsusi PDF
        </button>
      </div>

      {cardReady ? (
        <div
          className={`flex flex-wrap items-start justify-between gap-3 rounded-2xl px-4 py-3 ring-1 ${
            readyForScan
              ? "bg-emerald-50 ring-emerald-200/80"
              : "bg-sky-50 ring-sky-200/80"
          }`}
          role="status"
        >
          <div className="min-w-0">
            <p
              className={`text-[11px] font-semibold uppercase tracking-wide ${
                readyForScan ? "text-emerald-800" : "text-sky-800"
              }`}
            >
              {readyForScan ? "Seçilib · skana hazırdır" : "Kart seçilib"}
            </p>
            <p
              className={`mt-0.5 text-[15px] font-semibold ${
                readyForScan ? "text-emerald-950" : "text-sky-950"
              }`}
            >
              {stockSelected
                ? exam!.stock_sheet!.name
                : `Xüsusi PDF (${confirmedSheets.length} kart)`}
            </p>
            <p
              className={`mt-0.5 text-[13px] ${
                readyForScan ? "text-emerald-900/80" : "text-sky-900/80"
              }`}
            >
              {stockSelected
                ? `Kart ${exam!.stock_sheet!.max_question_count} suala qədərdir · bu imtahan ${exam!.question_count} sual. Sual tiplərini dəyişmisinizsə, PDF sizin sıranıza (yazılı/qapalı/uyğunluq) uyğun yenidən qurulur.`
                : "Bu imtahan üçün yaradılmış cavab kartı."}
              {readinessKnown && !readyForScan && !answerKeyComplete
                ? " · Cavab açarı tamamlanmalıdır."
                : null}
            </p>
          </div>
        </div>
      ) : showStockUi ? (
        <div
          className="rounded-2xl bg-amber-50 px-4 py-3 text-[13px] text-amber-950 ring-1 ring-amber-200/80"
          role="status"
        >
          <span className="font-semibold">Kart seçin.</span> Siyahıdan birinə klikləyin, sonra Tamamla
          basın.
        </div>
      ) : (
        <div
          className="rounded-2xl bg-amber-50 px-4 py-3 text-[13px] text-amber-950 ring-1 ring-amber-200/80"
          role="status"
        >
          <span className="font-semibold">PDF yaradın</span> və ya «Hazır kartlar»a keçib stok
          seçin.
        </div>
      )}

      {showStockUi ? (
      <div
        className={`space-y-3 rounded-2xl p-4 ring-1 ${
          stockSelected
            ? "bg-emerald-50/60 ring-emerald-200/70"
            : "bg-[#f2f2f7]/70 ring-slate-200/60"
        }`}
      >
        <div>
          <p
            className={`text-[11px] font-semibold uppercase tracking-wide ${
              stockSelected ? "text-emerald-800" : "text-sky-700"
            }`}
          >
            {stockSelected ? "Aktiv seçim" : "Seçim siyahısı"}
          </p>
          <p className="text-[15px] font-semibold text-slate-900">
            Bu imtahan üçün uyğun hazır kartlar
            {qc > 0 ? ` · ${qc} sual` : ""}
          </p>
          <p className="mt-0.5 text-[13px] text-slate-600">
            Birinə klikləyin — dərhal imtahana bağlanır.
          </p>
        </div>
            {stocksLoading ? (
              <p className="text-sm text-slate-500">Hazır kartlar yüklənir…</p>
            ) : null}
            {!stocksLoading && stocks.length === 0 ? (
              <div className="rounded-xl bg-white px-3.5 py-3 text-sm text-slate-700 ring-1 ring-slate-200">
                <p className="font-semibold text-slate-900">Uyğun hazır kart tapılmadı</p>
                <p className="mt-1 text-[13px] text-slate-600">
                  {exam
                    ? `İmtahan ${exam.question_count} suallıdır; siyahıda bu tutuma uyğun nəşr olunmuş stok yoxdur.`
                    : "Nəşr olunmuş stok kart yoxdur."}{" "}
                  <Link to="/designer" className="font-medium text-[#007aff] hover:underline">
                    Dizaynerdən nəşr edin
                  </Link>{" "}
                  və ya «Xüsusi PDF» tabına keçin.
                </p>
                {userRole === "admin" ? (
                  <button
                    type="button"
                    className={`${examSecondaryBtn} mt-2`}
                    disabled={universalPending}
                    onClick={async () => {
                      setUniversalPending(true);
                      try {
                        await ensureUniversalStocks();
                        await queryClient.invalidateQueries({ queryKey: ["sheet-stocks-exam"] });
                      } finally {
                        setUniversalPending(false);
                      }
                    }}
                  >
                    {universalPending ? "Yüklənir…" : "Hazır universal kartları yüklə"}
                  </button>
                ) : null}
              </div>
            ) : null}
            {!stocksLoading && stocks.length > 0 ? (
              <ul className="grid gap-2 sm:grid-cols-2">
                {orderedStocks.map((s) => {
                  const selected = exam?.stock_sheet_id === s.id;
                  const fits = !exam || exam.question_count <= s.max_question_count;
                  const recommended = s.id === recommendedStockId && !selected;
                  return (
                    <li key={s.id}>
                      <button
                        type="button"
                        disabled={stockLinkPending || !fits}
                        onClick={() => onLinkStock(s.id)}
                        className={`flex w-full flex-col items-start gap-1 rounded-xl px-3.5 py-3 text-left transition ring-2 ${
                          selected
                            ? "bg-emerald-600 text-white ring-emerald-700 shadow-sm"
                            : recommended
                              ? "bg-white text-slate-900 ring-sky-400 hover:bg-sky-50/70"
                              : "bg-white text-slate-900 ring-slate-200 hover:ring-sky-300 hover:bg-sky-50/50"
                        } disabled:cursor-not-allowed disabled:opacity-50`}
                      >
                        <span className="flex w-full items-center justify-between gap-2">
                          <span className="text-[14px] font-semibold leading-snug">{s.name}</span>
                          {selected ? (
                            <span className="shrink-0 rounded-full bg-white/20 px-2 py-0.5 text-[11px] font-semibold">
                              Seçilib
                            </span>
                          ) : recommended ? (
                            <span className="shrink-0 rounded-full bg-sky-100 px-2 py-0.5 text-[11px] font-semibold text-sky-800">
                              Tövsiyə
                            </span>
                          ) : null}
                        </span>
                        <span
                          className={`text-[12px] ${selected ? "text-emerald-50" : "text-slate-500"}`}
                        >
                          {s.max_question_count} suala qədər · A–{String.fromCharCode(64 + s.options_per_question)}
                          {s.course_id == null ? " · bütün imtahanlar üçün" : ""}
                        </span>
                        {s.description ? (
                          <span
                            className={`text-[12px] leading-snug ${selected ? "text-emerald-50/90" : "text-slate-400"}`}
                          >
                            {s.description}
                          </span>
                        ) : null}
                      </button>
                    </li>
                  );
                })}
              </ul>
            ) : null}
            {stockLinkPending ? (
              <p className="text-[13px] font-medium text-slate-600">Bağlanır…</p>
            ) : null}
            {stockSelected ? (
              <div className="flex flex-wrap items-center gap-2 rounded-xl bg-white/80 px-3 py-2 ring-1 ring-emerald-200/60">
                <span className="inline-flex h-6 items-center rounded-full bg-emerald-600 px-2.5 text-[12px] font-semibold text-white">
                  Hazırdır
                </span>
                <p className="text-[13px] text-slate-800">
                  <strong>{exam!.stock_sheet!.name}</strong> bu imtahana bağlanıb.
                </p>
                <button
                  type="button"
                  className="text-[12px] font-medium text-slate-500 hover:text-red-600"
                  disabled={stockLinkPending}
                  onClick={() => onLinkStock(null)}
                >
                  Seçimi sil
                </button>
              </div>
            ) : null}
            {stockLinkError ? (
              <p className="whitespace-pre-wrap text-xs text-red-600">
                {getApiErrorMessage(stockLinkError)}
              </p>
            ) : null}
      </div>
      ) : (
      <div className="space-y-3 rounded-2xl bg-white p-4 ring-1 ring-slate-200/70">
          <div>
            <p className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">
              Əlavə yol
            </p>
            <p className="text-[15px] font-semibold text-slate-900">Bu imtahana xüsusi PDF</p>
            <p className="mt-0.5 text-[13px] text-slate-600">
              Yalnız bu imtahan üçün PDF yaradılır. Əksər hallarda hazır kart kifayətdir.
            </p>
          </div>
          <div className={examFieldGrid(2)}>
            <label className={examLabel}>
              İştirakçı / qrup
              <input
                className={examInput}
                placeholder="məs. 11B — Azərbaycan"
                value={participantLabel}
                onChange={(e) => onParticipantLabel(e.target.value)}
              />
            </label>
            <label className={examLabel}>
              İstinad kodu
              <input
                className={examInput}
                placeholder="məs. 2026-0421"
                value={participantCode}
                onChange={(e) => onParticipantCode(e.target.value)}
              />
            </label>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              className={examPrimaryBtn}
              onClick={onGenerate}
              disabled={genPending || !answerKeyComplete}
              title={!answerKeyComplete ? "Əvvəlcə cavab açarını tam saxlayın" : undefined}
            >
              {genPending ? "Hazırlanır…" : userRole === "admin" ? "PDF yarat və endir" : "Kart yarat və çap et"}
            </button>
            {hasConfirmedPdf ? (
              <button
                type="button"
                className={examSecondaryBtn}
                onClick={onDownloadLatest}
                disabled={genPending}
              >
                {userRole === "admin" ? "Son kartı endir" : "Son kartı çap et"}
              </button>
            ) : null}
          </div>
        </div>
      )}

      {pdfMsg ? <p className="text-sm font-medium text-emerald-700">{pdfMsg}</p> : null}
      {genError ? (
        <p className="whitespace-pre-wrap text-sm text-red-600">{getApiErrorMessage(genError)}</p>
      ) : null}

      {readyForScan && (
        <div className="space-y-2 border-t border-slate-100 pt-3">
          {usesStockSheet ? (
            <p className="text-[13px] text-amber-800">
              Hazır kart — skan səhifəsində məhz bu imtahanı açın.
            </p>
          ) : null}
          {examCourseId != null && wallet && (wallet.scan_price_per_sheet ?? 0) > 0 ? (
            <p className="text-[13px] text-slate-600">
              Skan:{" "}
              <strong>
                {Number(wallet.scan_price_per_sheet).toFixed(2)} {wallet.currency}/kart
              </strong>
              {" · "}balans {wallet.balance.toFixed(2)} {wallet.currency}
              {wallet.estimated_sheets_remaining != null
                ? ` (~${wallet.estimated_sheets_remaining} kart)`
                : ""}
              .{" "}
              <Link to={`/courses/${examCourseId}?tab=finance`} className="font-medium text-[#007aff] hover:underline">
                Balans
              </Link>
            </p>
          ) : null}
        </div>
      )}

      <details className={detailsCls}>
        <summary className={summaryCls}>
          Əlavə parametrlər
          <span className="text-[15px] text-[#8e8e93] transition group-open:rotate-90">›</span>
        </summary>
        <div className="space-y-5 border-t border-slate-100 px-4 py-4 sm:px-5">
          {answerKeyOnlyMode && !showStockUi ? (
            <div className="space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <p className="text-sm font-semibold text-slate-900">Kart sahələri</p>
                  <p className="text-xs text-slate-500">Xüsusi PDF-də hansı şəxsiyyət xanaları görünəcək.</p>
                </div>
                <button
                  type="button"
                  className="rounded-lg bg-slate-900 px-3 py-1.5 text-xs font-semibold text-white hover:bg-slate-800 disabled:opacity-50"
                  disabled={identitySavePending}
                  onClick={onSaveIdentity}
                >
                  {identitySavePending ? "Saxlanır…" : "Saxla"}
                </button>
              </div>
              <div className="flex flex-wrap gap-2">
                <button
                  type="button"
                  className="rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-xs font-medium text-slate-800 hover:bg-slate-50"
                  onClick={() => onAnswerCardIdentity(defaultAnswerCardIdentity())}
                >
                  Standart
                </button>
                <button
                  type="button"
                  className="rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-xs font-medium text-slate-800 hover:bg-slate-50"
                  onClick={() =>
                    onAnswerCardIdentity({
                      ...defaultAnswerCardIdentity(),
                      first_name: false,
                      last_name: false,
                      father_name: false,
                      phone: false,
                      foreign_lang: false,
                    })
                  }
                >
                  Yalnız rəqəm/işarə
                </button>
              </div>
              <ul className="grid gap-1.5 sm:grid-cols-2 lg:grid-cols-3">
                {IDENTITY_FIELDS.filter(
                  ([key]) => !(exam?.course_id == null && key === "student_code"),
                ).map(([key, lab]) => (
                  <li key={key}>
                    <label className="flex cursor-pointer items-center gap-2 rounded-lg bg-[#f2f2f7] px-3 py-2 text-[13px] text-slate-800">
                      <input
                        type="checkbox"
                        className="h-4 w-4 rounded border-slate-300 text-[#007aff]"
                        checked={answerCardIdentity[key]}
                        onChange={(e) =>
                          onAnswerCardIdentity((prev) => ({ ...prev, [key]: e.target.checked }))
                        }
                      />
                      {lab}
                    </label>
                  </li>
                ))}
              </ul>
              {identitySaveError ? (
                <p className="text-xs text-red-600">{identitySaveError}</p>
              ) : null}
            </div>
          ) : null}

          {!showStockUi ? (
            <div className="space-y-2">
              <p className="text-sm font-semibold text-slate-900">Dizayn şablonu</p>
              {exam?.course_id == null ? (
                <p className="text-xs text-amber-800">Ümumi imtahan — yalnız qlobal şablonlar.</p>
              ) : null}
              <select
                className={examInput}
                disabled={presetLinkPending || presetsLoading}
                value={exam?.answer_sheet_preset_id ?? ""}
                onChange={(e) => {
                  const raw = e.target.value;
                  onLinkPreset(raw === "" ? null : Number(raw));
                }}
              >
                <option value="">Standart kart (şablonsuz)</option>
                {presets.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name}
                    {p.course_id == null ? " — ümumi" : ""}
                  </option>
                ))}
              </select>
              {presetsLoading ? <p className="text-xs text-slate-500">Şablonlar yüklənir…</p> : null}
              {canDesign ? (
                <p className="text-xs text-slate-500">
                  <Link
                    className="font-medium text-[#007aff] hover:underline"
                    to={`/designer?examId=${examId}${
                      exam?.answer_sheet_preset_id ? `&presetId=${exam.answer_sheet_preset_id}` : ""
                    }`}
                  >
                    Dizaynerdə aç
                  </Link>
                </p>
              ) : null}
            </div>
          ) : (
            <p className="text-xs text-slate-500">
              Yeni universal blank yaratmaq üçün{" "}
              <Link to="/designer" className="font-medium text-[#007aff] hover:underline">
                Dizayner → Stok kartlar
              </Link>
              .
            </p>
          )}

          {!showStockUi ? (
            <label className="flex cursor-pointer items-start gap-3 rounded-xl bg-[#f2f2f7] p-3 text-sm text-slate-700">
              <input
                type="checkbox"
                className="mt-1 h-4 w-4 rounded border-slate-300 text-[#007aff]"
                checked={omrTwoPageStitched}
                onChange={(e) => onOmrTwoPageStitched(e.target.checked)}
              />
              <span>
                <span className="font-semibold text-slate-900">İki səhifə + vahid OMR</span>
                <span className="mt-0.5 block text-[12px] text-slate-500">
                  Çox suallı kartlarda skan üçün tək uzun şəkil.
                </span>
              </span>
            </label>
          ) : null}

          {!showStockUi ? (
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                className="rounded-lg border border-amber-300 bg-amber-50 px-3 py-2 text-sm font-semibold text-amber-950 hover:bg-amber-100 disabled:opacity-50"
                onClick={onDraft}
                disabled={draftPending || genPending || !answerKeyComplete}
              >
                {draftPending ? "Saxlanır…" : "Qaralama saxla"}
              </button>
            </div>
          ) : null}
          {draftError ? (
            <p className="whitespace-pre-wrap text-sm text-red-600">{getApiErrorMessage(draftError)}</p>
          ) : null}
          {finalizeError ? (
            <p className="whitespace-pre-wrap text-sm text-red-600">{getApiErrorMessage(finalizeError)}</p>
          ) : null}

          {!showStockUi && previewPayload ? (
            <div>
              <p className="text-sm font-semibold text-slate-900">Önizləmə</p>
              <div className="mt-2 max-h-[360px] overflow-auto rounded-lg border border-slate-100">
                <LiveSheetPreview
                  examId={examId}
                  templatePayload={previewPayload.template_config}
                  layoutPresetId={previewPayload.layout_preset_id ?? exam?.answer_sheet_preset_id}
                  depsKey={`${examId}-${JSON.stringify(previewPayload)}`}
                />
              </div>
            </div>
          ) : null}

          {!showStockUi ? (
            <div>
              <p className="text-sm font-semibold text-slate-900">Yaradılmış kartlar</p>
              {sheetsLoading ? <p className="mt-2 text-sm text-slate-500">Yüklənir…</p> : null}
              {!sheetsLoading && sheets.length === 0 ? (
                <p className="mt-2 text-sm text-slate-500">Hələ kart yoxdur.</p>
              ) : null}
              <ul className="mt-2 divide-y divide-slate-100 rounded-xl border border-slate-100 bg-white text-sm">
                {sheets.map((s) => (
                  <li key={s.id} className="flex flex-wrap items-center justify-between gap-2 px-3 py-2">
                    <div className="flex min-w-0 flex-wrap items-center gap-2">
                      <code className="rounded bg-slate-100 px-2 py-0.5 text-xs">
                        {s.sheet_uuid?.slice(0, 13)}…
                      </code>
                      <span className="text-slate-600">{s.participant_label || "—"}</span>
                      {s.is_draft ? (
                        <span className="rounded bg-amber-100 px-2 py-0.5 text-xs font-medium text-amber-900">
                          Qaralama
                        </span>
                      ) : null}
                    </div>
                    {s.is_draft ? (
                      <button
                        type="button"
                        className="shrink-0 rounded-md bg-slate-900 px-3 py-1.5 text-xs font-medium text-white hover:bg-slate-800 disabled:opacity-50"
                        disabled={finalizePending || !answerKeyComplete}
                        onClick={() => onFinalize(s.id)}
                      >
                        PDF təsdiqlə
                      </button>
                    ) : (
                      <button
                        type="button"
                        className="shrink-0 text-sm font-medium text-[#007aff] hover:underline"
                        onClick={() => s.sheet_uuid && onDownloadSheet(s.sheet_uuid)}
                      >
                        {userRole === "admin" ? "Endir" : "Çap et"}
                      </button>
                    )}
                  </li>
                ))}
              </ul>
            </div>
          ) : null}
        </div>
      </details>
    </div>
  );
}
