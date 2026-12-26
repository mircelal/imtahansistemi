import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useDesignerHistory, type DesignerSnapshot } from "./hooks/useDesignerHistory";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import {
  auditAnswerSheetLayout,
  downloadAnswerSheetPdf,
  generateAnswerSheet,
  getAnswerSheetByUuid,
  getApiErrorMessage,
} from "../../api/answerSheets";
import { getAnswerSheetPreset, updateAnswerSheetPreset } from "../../api/sheetPresets";
import { createAnswerSheetStock, getAnswerSheetStock } from "../../api/sheetStocks";
import { getExam, listExams, updateExam } from "../../api/exams";
import AnswerKeyPanel, { AnswerKeyWorkspace, KEY_PART_BLANK } from "./AnswerKeyPanel";
import ConfigPanel from "./ConfigPanel";
import FieldPropertiesPanel from "./FieldPropertiesPanel";
import McqGridPropertiesPanel from "./McqGridPropertiesPanel";
import FreeformCanvas from "./FreeformCanvas";
import { PX_MM } from "./canvas/geometry";
import { useCanvasViewport } from "./hooks/useCanvasViewport";
import { useDesignerShortcuts } from "./hooks/useDesignerShortcuts";
import ShortcutsModal from "./components/ShortcutsModal";
import AddElementModal, { type AddGroup } from "./components/AddElementModal";
import AiDesignPanel from "./components/AiDesignPanel";
import FloatingToolbar from "./components/FloatingToolbar";
import GroupPanel from "./components/GroupPanel";
import LayersPanel, { type LayerItem } from "./components/LayersPanel";
import ProblemsStrip, { type Problem } from "./components/ProblemsStrip";
import { alignFields, type AlignAction } from "./alignTools";
import {
  FREE_BLOCK_MIN_X_MM,
  clampFieldToBounds,
  firstPageMcqMinTopMm,
  mcqTopIsExempt,
  placementBounds,
  roundMm,
} from "./placementRules";
import LiveSheetPreview from "./LiveSheetPreview";
import PreviewModal from "./components/PreviewModal";
import ZoomToolbar from "./components/ZoomToolbar";
import {
  createBlock,
  dimStandardTemplate,
  fieldsFromApiPayload,
  fieldsToApiPayload,
  mergePreservedFieldPositions,
  estimateBlockHeightMm,
  estimateBlockWidthMm,
  MCQ_GRID_DRAG_ID,
  mcqGridFromPayload,
  mcqSectionDragId,
  minMcqGridTopAnchorMm,
  parseMcqSectionDragIndex,
  newBlockId,
  sheetConfigFromPayload,
  type LayoutField,
  type LayoutFieldKind,
  type McqGridPos,
} from "./layoutBlockModel";
import {
  shouldUseTwoPages,
  isTowerRowBlock,
  computeMcqRegionForFreeform,
  computeMcqRegionSecondPage,
  contentLeftMm,
  contentRightMaxMm,
  identityZoneTopMm,
  paperDimensionsMm,
  buildMcqSectionsFromGrading,
  shouldShowMcqGridLabel,
  resolveMcqSections,
} from "./mcqLayout";
import type { McqSection } from "./hooks/useSheetConfig";
import { useSheetConfig, type SheetConfig } from "./hooks/useSheetConfig";
import AnswerSheetDesignerHub from "./AnswerSheetDesignerHub";
import { identityZoneTopMmRef, IDENTITY_STACK_GAP_MM } from "../../constants/sheetLayoutSpec";
import {
  ensureFoldPanels,
  foldPanelRange,
  isA3DuplexFold,
  isA4Duplex,
  panelViewConfig,
} from "./a3FoldLayout";
import {
  infoBoxDragId,
  infoBoxSizeMm,
  openBlockDragId,
  openBlockSizeMm,
  openBlockKindLabel,
  parseInfoBoxDragIndex,
  parseOpenBlockDragIndex,
} from "./openBlockGeometry";
import { InfoBoxPanel, McqSectionPanel, OpenBlockPanel } from "./SelectedItemPanel";
import type { InfoBox, OpenBlock } from "./hooks/useSheetConfig";

type GenerateResult = {
  pdf_path: string;
  sheet_uuid: string;
  download_url: string;
  layout_warnings?: string[];
};

function buildSheetAnswerKey(answers: Record<number, string>): Record<string, string> | undefined {
  const sk: Record<string, string> = {};
  for (const [k, v] of Object.entries(answers)) {
    const t = String(v || "").trim().toUpperCase();
    // Bəndli sualda yarımçıq seçim («A_B_») açar kimi saxlanmır
    if (t && !t.includes(KEY_PART_BLANK)) sk[String(k)] = t;
  }
  return Object.keys(sk).length ? sk : undefined;
}

// ─── Palette item ────────────────────────────────────────────────────────────

type PaletteItem = { kind: LayoutFieldKind; short: string; title: string };
const PALETTE: PaletteItem[] = [
  { kind: "vertical_letters", short: "Şaquli hərf", title: "AD/SOYAD tipli sütun kodu" },
  { kind: "digits", short: "Rəqəm bloku", title: "Şagird kodu, məktəb, sinif" },
  { kind: "mcq", short: "Seçim bloku", title: "Qrup, variant, bölmə" },
  { kind: "horizontal_letters", short: "Üfüqi hərf", title: "Yazı xanası + A–Z sırası" },
  { kind: "note", short: "Qeyd", title: "Açıq mətn bloku" },
  { kind: "declaration", short: "Bəyannamə", title: "Bəyannamə mətni + imza xətti" },
];

const PALETTE_ICONS: Partial<Record<LayoutFieldKind, string>> = {
  vertical_letters: "Aa",
  digits: "123",
  mcq: "○",
  horizontal_letters: "A→",
  note: "¶",
  declaration: "Im",
};

const HL_PRESETS = ["ADINIZ", "SOYADINIZ", "ATA ADI"];
const VL_PRESETS = ["ADINIZ", "SOYADINIZ", "ATA ADI", "ƏLAVƏ"];

// ─── Main component ──────────────────────────────────────────────────────────

export default function AnswerSheetDesignerPage() {
  const [params, setSearchParams] = useSearchParams();
  const examIdFromUrl = useMemo(() => {
    const n = Number(params.get("examId") || params.get("exam_id") || "");
    return Number.isFinite(n) && n > 0 ? n : null;
  }, [params]);

  const [examId, setExamId] = useState<number | null>(examIdFromUrl);

  useEffect(() => {
    if (examIdFromUrl != null) setExamId(examIdFromUrl);
  }, [examIdFromUrl]);

  const selectExam = (id: number | null) => {
    setExamId(id);
    const next = new URLSearchParams(params);
    if (id != null && id > 0) next.set("examId", String(id));
    else next.delete("examId");
    next.delete("exam_id");
    setSearchParams(next, { replace: true });
  };

  const presetId = useMemo(() => {
    const raw = params.get("presetId") || params.get("preset_id");
    const n = Number(raw);
    return Number.isFinite(n) && n > 0 ? n : null;
  }, [params]);

  const sheetUuid = useMemo(() => {
    const raw = (params.get("sheet") || "").trim();
    return raw || null;
  }, [params]);
  const editorOpen = presetId != null || sheetUuid != null;

  const viewOnly = params.get("view") === "1";
  const navigate = useNavigate();
  /** Universal (stok) kartın surətindən açılıbsa: orijinal ID — nəşr YENİ stok yaradır. */
  const fromStockId = useMemo(() => {
    const n = Number(params.get("fromStock") || "");
    return Number.isFinite(n) && n > 0 ? n : null;
  }, [params]);

  const [presetLabel, setPresetLabel] = useState<string | null>(null);
  const [presetLinkedCount, setPresetLinkedCount] = useState(0);
  const [linkToExam, setLinkToExam] = useState(true);
  const [presetSaving, setPresetSaving] = useState(false);
  const [presetLoaded, setPresetLoaded] = useState(false);
  const [sheetReady, setSheetReady] = useState(false);
  /** Serverdə saxlanmış sonuncu template_config açarları — silinən açarları (null ilə) göndərmək üçün. */
  const serverCfgKeysRef = useRef<string[]>([]);

  const { config, setConfig } = useSheetConfig();

  const [leftTab, setLeftTab] = useState<"add" | "card" | "answers">("add");
  const [leftOpen, setLeftOpen] = useState(true);
  const [moreOpen, setMoreOpen] = useState(false);
  /** Dar ekranda (<1400px) sağ panel bağlı başlayır; element seçiləndə avtomatik açılır. */
  const [rightOpen, setRightOpen] = useState(() => typeof window === "undefined" || window.innerWidth >= 1400);
  const [hiddenIds, setHiddenIds] = useState<string[]>([]);
  const [lockedIds, setLockedIds] = useState<string[]>([]);
  const toggleId = (setter: React.Dispatch<React.SetStateAction<string[]>>) => (id: string) =>
    setter((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));
  const [rightPanel, setRightPanel] = useState<"preview" | "props">("preview");
  const [previewOpen, setPreviewOpen] = useState(false);
  const [answerKeyModalOpen, setAnswerKeyModalOpen] = useState(false);

  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<GenerateResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [answerKey, setAnswerKey] = useState<Record<number, string>>({});

  const [layoutFields, setLayoutFields] = useState<LayoutField[]>([]);
  const [mcqGrid, setMcqGrid] = useState<McqGridPos>({ top_mm: 0, left_mm: contentLeftMm() });
  const [selectedFieldId, setSelectedFieldId] = useState<string | null>(null);
  const [foldPanel, setFoldPanel] = useState(1);
  const [canvasZoom, setCanvasZoom] = useState(75);
  const [layoutAdjustedForPdf, setLayoutAdjustedForPdf] = useState(false);

  const [toast, setToast] = useState<{
    kind: "ok" | "err";
    text: string;
    actionLabel?: string;
    onAction?: () => void;
  } | null>(null);

  const selectedField = selectedFieldId ? layoutFields.find((f) => f.blockId === selectedFieldId) ?? null : null;
  const mcqGridSelected = selectedFieldId === MCQ_GRID_DRAG_ID;
  /** A3 qatlanan kartda bölmələr aktiv panelin görünüşündən (fold_panels) gəlir. */
  const sectionsViewConfig = isA3DuplexFold(config) ? panelViewConfig(config, foldPanel) : config;
  const selectedMcqSectionIndex =
    selectedFieldId != null ? parseMcqSectionDragIndex(selectedFieldId) : null;
  const selectedOpenBlockIndex =
    selectedFieldId != null ? parseOpenBlockDragIndex(selectedFieldId) : null;
  const selectedOpenBlock =
    selectedOpenBlockIndex != null ? config.open_blocks?.[selectedOpenBlockIndex] ?? null : null;
  const selectedInfoBoxIndex =
    selectedFieldId != null ? parseInfoBoxDragIndex(selectedFieldId) : null;
  const selectedInfoBox =
    selectedInfoBoxIndex != null ? config.info_boxes?.[selectedInfoBoxIndex] ?? null : null;

  const selectedMcqSection =
    selectedMcqSectionIndex != null
      ? resolveMcqSections(sectionsViewConfig)[selectedMcqSectionIndex] ?? null
      : null;

  /** Fənn bölmələrini yazır: A3 qatlananda aktiv panelin fold_panels qeydinə, əks halda ümumi mcq_sections-a. */
  const applyMcqSections = (sections: McqSection[]) =>
    setConfig((prev) => {
      if (isA3DuplexFold(prev)) {
        const key = String(foldPanel);
        const panels = { ...(prev.fold_panels ?? {}) };
        panels[key] = { ...(panels[key] ?? {}), mcq_sections: sections };
        return { ...prev, fold_panels: panels };
      }
      return { ...prev, mcq_sections: sections };
    });

  /** Sağ panel / tab üçün seçilmiş blokun adı */
  const selectedLabel: string | null = selectedField
    ? String(selectedField.label ?? selectedField.id ?? "Sahə")
    : mcqGridSelected
      ? String(config.mcq_grid_label ?? "CAVABLAR")
      : selectedMcqSection
        ? selectedMcqSection.title || "Fənn bölməsi"
        : selectedOpenBlock
          ? `Sual ${selectedOpenBlock.question_number}`
          : selectedInfoBox
            ? `Qutu #${(selectedInfoBoxIndex ?? 0) + 1}`
      : null;
  const showMcqGridLabel = shouldShowMcqGridLabel(config);

  /** Sual sayı ilə bölmə/panel əhatəsi uyğunsuzluğu (suallar kartda itir və ya artıq nömrə görünür). */
  const coverageWarning: string | null = (() => {
    const qc = Math.max(0, Number(config.question_count) || 0);
    if (qc < 1) return null;
    if (isA3DuplexFold(config)) {
      let maxTo = 0;
      for (let p = 1; p <= 4; p++) {
        const r = foldPanelRange(config, p);
        if (r) maxTo = Math.max(maxTo, r.to_q);
      }
      return maxTo < qc
        ? `Panellər yalnız 1–${maxTo} sualı əhatə edir, kartda isə ${qc} sual var. «Sual bölgüsünü yenilə» düyməsini basın.`
        : null;
    }
    const secs = config.mcq_sections ?? [];
    if (!secs.length) return null;
    const maxTo = secs.reduce((m, s) => Math.max(m, Number(s.to_q) || 0), 0);
    return maxTo > qc
      ? `Fənn bölmələri ${maxTo}-ci suala qədərdir, amma kartda ${qc} sual var — artıq nömrələr çəkilir.`
      : null;
  })();

  const examReady = examId != null && examId > 0;

  const examsPickerQuery = useQuery({
    queryKey: ["exams-picker"],
    queryFn: () => listExams(),
    enabled: presetId != null && !examReady,
  });

  const examQuery = useQuery({
    queryKey: ["exam", examId],
    queryFn: () => getExam(examId!),
    enabled: examReady,
  });

  const templatePayload = useMemo((): Record<string, unknown> => {
    const payload: Record<string, unknown> = {
      ...config,
      identity_section: true,
      layout_mode: "freeform",
      identity_fields: fieldsToApiPayload(layoutFields),
      mcq_grid: { top_mm: mcqGrid.top_mm, left_mm: mcqGrid.left_mm },
    };
    if (config.mcq_sections?.length) {
      payload.mcq_sections = config.mcq_sections;
    }
    const sk = buildSheetAnswerKey(answerKey);
    if (sk) payload.sheet_answer_key = sk;
    return payload;
  }, [config, layoutFields, mcqGrid, answerKey]);

  const apiPayload = useMemo(
    () => ({
      template_config: templatePayload,
      ...(presetId != null ? { layout_preset_id: presetId } : {}),
    }),
    [templatePayload, presetId],
  );

  const previewDepsKey = useMemo(() => JSON.stringify(templatePayload), [templatePayload]);

  // ─── Tarixçə (undo/redo), saxlanmamış dəyişiklik və qaralama ──────────────
  const restoreSnapshot = useCallback(
    (s: DesignerSnapshot) => {
      setConfig(s.config);
      setLayoutFields(s.fields);
      setMcqGrid(s.mcq);
      setAnswerKey(s.answerKey);
    },
    [setConfig],
  );
  const history = useDesignerHistory(
    { config, fields: layoutFields, mcq: mcqGrid, answerKey },
    restoreSnapshot,
    editorOpen && !viewOnly,
  );

  const keyRef = useRef(previewDepsKey);
  keyRef.current = previewDepsKey;
  const [savedKey, setSavedKey] = useState<string | null>(null);
  const [savedAt, setSavedAt] = useState<Date | null>(null);
  const baselineTimerRef = useRef<number | null>(null);
  const draftCheckedRef = useRef(false);
  const draftStorageKey = presetId != null ? `designer-draft:${presetId}` : null;
  const [draftOffer, setDraftOffer] = useState<{ ts: number; snap: DesignerSnapshot } | null>(null);

  /** Cari vəziyyəti «saxlanmış başlanğıc» qəbul edir (yükləmə/saxlamadan bir az sonra). */
  const markBaseline = useCallback(() => {
    if (baselineTimerRef.current != null) window.clearTimeout(baselineTimerRef.current);
    baselineTimerRef.current = window.setTimeout(() => {
      baselineTimerRef.current = null;
      history.resetBaseline();
      setSavedKey(keyRef.current);
      if (!draftCheckedRef.current && draftStorageKey) {
        draftCheckedRef.current = true;
        try {
          const raw = window.localStorage.getItem(draftStorageKey);
          if (raw) {
            const d = JSON.parse(raw) as { key?: string; ts?: number; snap?: DesignerSnapshot };
            if (d.snap && d.key && d.key !== keyRef.current) setDraftOffer({ ts: d.ts ?? 0, snap: d.snap });
            else window.localStorage.removeItem(draftStorageKey);
          }
        } catch {
          /* pozulmuş qaralama — nəzərə alma */
        }
      }
    }, 500);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [history.resetBaseline, draftStorageKey]);

  useEffect(() => {
    setSavedKey(null);
    setSavedAt(null);
    setDraftOffer(null);
    draftCheckedRef.current = false;
  }, [presetId]);

  useEffect(() => {
    if (presetLoaded && !viewOnly) markBaseline();
    // Yalnız yükləmədə / imtahan dəyişəndə. `examQuery.data` obyekti hər refetch-də (pəncərə fokusu)
    // yenilənir — onu izləmək tarixçəni və «saxlanmamış» göstəricisini təsadüfən sıfırlayırdı.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [presetLoaded, viewOnly, examQuery.data?.id]);

  const dirty = !viewOnly && presetLoaded && savedKey !== null && previewDepsKey !== savedKey;

  useEffect(() => {
    if (!dirty) return;
    const onBeforeUnload = (e: BeforeUnloadEvent) => {
      e.preventDefault();
      e.returnValue = "";
    };
    window.addEventListener("beforeunload", onBeforeUnload);
    return () => window.removeEventListener("beforeunload", onBeforeUnload);
  }, [dirty]);

  useEffect(() => {
    if (!dirty || !draftStorageKey || draftOffer) return;
    const t = window.setTimeout(() => {
      try {
        window.localStorage.setItem(
          draftStorageKey,
          JSON.stringify({
            ts: Date.now(),
            key: keyRef.current,
            snap: { config, fields: layoutFields, mcq: mcqGrid, answerKey },
          }),
        );
      } catch {
        /* yer çatmır — qaralama saxlanmır */
      }
    }, 1000);
    return () => window.clearTimeout(t);
  }, [dirty, draftStorageKey, draftOffer, config, layoutFields, mcqGrid, answerKey]);

  const discardDraft = () => {
    if (draftStorageKey) window.localStorage.removeItem(draftStorageKey);
    setDraftOffer(null);
  };
  const applyDraft = () => {
    if (draftOffer) restoreSnapshot(draftOffer.snap);
    setDraftOffer(null);
  };

  const twoPageLayoutLocal = shouldUseTwoPages(config, layoutFields, mcqGrid.left_mm, mcqGrid.top_mm);

  const auditQuery = useQuery({
    queryKey: ["answer-sheet-audit", examId, previewDepsKey, presetId],
    queryFn: () => auditAnswerSheetLayout(examId!, apiPayload),
    staleTime: 400,
    enabled: examReady && !viewOnly,
    // Hər dəyişiklikdə açar dəyişir; əvvəlki cavabı saxla — yoxsa audit gələnə qədər 1/2 səhifə
    // yerli hesabla «qırpışır», kanvas hündürlüyü dəyişir və görünüş yuxarı atılır.
    placeholderData: keepPreviousData,
  });

  const twoPageLayout = auditQuery.data?.two_page_required ?? twoPageLayoutLocal;
  const layoutWarnings = auditQuery.data?.layout_warnings ?? [];
  const layoutPublishable = auditQuery.data?.publishable ?? layoutWarnings.length === 0;
  const forcedTwoPage =
    config.single_page_layout !== false && auditQuery.data?.two_page_required === true;

  useEffect(() => {
    const eff = auditQuery.data?.effective_template_config;
    if (!eff || viewOnly) return;
    const mg = eff.mcq_grid as { top_mm?: unknown; left_mm?: unknown } | undefined;
    if (!mg || typeof mg !== "object") return;
    const effTop = typeof mg.top_mm === "number" && Number.isFinite(mg.top_mm) ? mg.top_mm : null;
    const effLeft = typeof mg.left_mm === "number" && Number.isFinite(mg.left_mm) ? mg.left_mm : null;
    if (effTop === null && effLeft === null) return;

    setMcqGrid((prev) => {
      const nextTop = effTop ?? prev.top_mm;
      const nextLeft = effLeft ?? prev.left_mm;
      const topChanged = Math.abs(nextTop - prev.top_mm) > 0.05;
      const leftChanged = Math.abs(nextLeft - prev.left_mm) > 0.05;
      if (!topChanged && !leftChanged) return prev;
      setLayoutAdjustedForPdf(true);
      history.markAutoChange();
      return { top_mm: nextTop, left_mm: nextLeft };
    });
    // İstifadəçi hələ heç nə dəyişməyibsə, serverin avtomatik tənzimləməsi «dəyişiklik» sayılmasın.
    if (!dirty && !history.canUndo && !history.canRedo) markBaseline();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [auditQuery.data?.effective_template_config, viewOnly]);

  useEffect(() => {
    setLayoutAdjustedForPdf(false);
  }, [previewDepsKey]);

  useEffect(() => {
    const ex = examQuery.data;
    if (!ex) return;
    // Şablon asinxron yüklənir: onu gözləmədən tətbiq etsək, hansının əvvəl bitməsindən asılı olaraq
    // imtahan dəyərləri şablonun üstünə yazılır və ya şablon imtahanı silirdi (qeyri-sabit nəticə).
    if (presetId != null && !presetLoaded) return;
    if (sheetUuid && !sheetReady) return;
    setConfig((prev) => {
      const next: SheetConfig = {
        ...prev,
        question_count: ex.question_count,
        options_per_question: ex.options_per_question as SheetConfig["options_per_question"],
        columns_count: ex.columns_count as SheetConfig["columns_count"],
      };
      if (!prev.mcq_sections?.length) {
        const fromExam = buildMcqSectionsFromGrading(
          ex.grading_config as Record<string, unknown>,
          ex.columns_count as SheetConfig["columns_count"],
        );
        if (fromExam?.length) next.mcq_sections = fromExam;
      }
      // A3 qatlanan: sual sayı imtahandan dəyişdi → panel diapazonlarını yenidən böl
      // (əks halda panellər köhnə sual sayı ilə qalır, qalan suallar heç bir panelə düşmür).
      return isA3DuplexFold(next) ? ensureFoldPanels(next) : next;
    });
  }, [examQuery.data, presetId, presetLoaded, sheetUuid, sheetReady]);

  useEffect(() => {
    if (!toast) return;
    const t = window.setTimeout(() => setToast(null), toast.onAction ? 7000 : 4000);
    return () => window.clearTimeout(t);
  }, [toast]);

  useEffect(() => {
    if (viewOnly) {
      setRightPanel("preview");
      setAnswerKeyModalOpen(false);
    }
  }, [viewOnly]);

  useEffect(() => {
    if (!sheetUuid || presetId != null) {
      setSheetReady(true);
      return;
    }
    let cancelled = false;
    setSheetReady(false);
    void (async () => {
      try {
        const row = await getAnswerSheetByUuid(sheetUuid);
        if (cancelled) return;
        setExamId((id) => (id != null && id > 0 ? id : row.exam_id));
        const tc = row.template_config ?? {};
        serverCfgKeysRef.current = Object.keys(tc);
        const cfgLoaded = sheetConfigFromPayload(tc);
        setConfig(isA3DuplexFold(cfgLoaded) ? ensureFoldPanels(cfgLoaded) : cfgLoaded);
        setLayoutFields(fieldsFromApiPayload(tc.identity_fields, cfgLoaded));
        setMcqGrid(mcqGridFromPayload(tc.mcq_grid));
        setPresetLoaded(true);
      } catch {
        if (!cancelled) setError("Cavab kartı açılmadı");
      }
      if (!cancelled) setSheetReady(true);
    })();
    return () => {
      cancelled = true;
    };
  }, [sheetUuid, presetId, setConfig]);

  useEffect(() => {
    setPresetLoaded(false);
    if (presetId == null) {
      setPresetLabel(null);
      return;
    }
    let cancelled = false;
    void (async () => {
      try {
        const p = await getAnswerSheetPreset(presetId);
        if (cancelled) return;
        setPresetLabel(p.name);
        setPresetLinkedCount(p.exams_linked_count ?? 0);
        const tc = (p.template_config ?? {}) as Record<string, unknown>;
        serverCfgKeysRef.current = Object.keys(tc);
        const cfgLoaded = sheetConfigFromPayload(tc);
        // A3 qatlananda həmişə sinxronlaşdır: saxlanmış panel diapazonları sual sayından
        // köhnəlibsə (məs. 30 sual bölgüsü, kartda isə 81) avtomatik bölgü yenilənir.
        setConfig(isA3DuplexFold(cfgLoaded) ? ensureFoldPanels(cfgLoaded) : cfgLoaded);
        setLayoutFields(fieldsFromApiPayload(tc.identity_fields, cfgLoaded));
        setMcqGrid(mcqGridFromPayload(tc.mcq_grid));
        const sk = tc.sheet_answer_key as Record<string, string> | undefined;
        if (sk && typeof sk === "object") {
          const ak: Record<number, string> = {};
          for (const [k, v] of Object.entries(sk)) {
            const n = Number(k);
            if (Number.isFinite(n)) ak[n] = String(v || "").toUpperCase();
          }
          setAnswerKey(ak);
        }
      } catch {
        if (!cancelled) setPresetLabel("(şablon yüklənmədi)");
      }
      if (!cancelled) setPresetLoaded(true);
    })();
    return () => {
      cancelled = true;
    };
  }, [presetId, setConfig]);

  // ─── Field management ───────────────────────────────────────────────────

  const addField = (kind: LayoutFieldKind) => {
    const f: LayoutField = { ...createBlock(kind, config), blockId: newBlockId() };
    if (kind === "horizontal_letters") {
      const n = layoutFields.filter((x) => x.kind === "horizontal_letters").length;
      f.label = HL_PRESETS[n] ?? `Sahə ${n + 1}`;
    }
    if (kind === "vertical_letters") {
      const n = layoutFields.filter((x) => x.kind === "vertical_letters").length;
      f.label = VL_PRESETS[n] ?? `Şaquli ${n + 1}`;
    }
    if (kind === "digits") {
      const presets = [
        { label: "Şagird kodu", id: "student_code", count: 6 },
        { label: "Məktəb №", id: "sch", count: 3 },
        { label: "Sinif", id: "cl", count: 2 },
        { label: "İş №", id: "work", count: 6 },
      ];
      const n = layoutFields.filter((x) => x.kind === "digits").length;
      const p = presets[n] ?? { label: "Rəqəm", id: `num_${n}`, count: 6 };
      if (p.id === "student_code" && examQuery.data?.course_id == null) {
        window.alert("Kurssuz imtahanda 6 rəqəmli şagird kodu bloku əlavə oluna bilməz.");
        return;
      }
      f.label = p.label;
      f.id = p.id;
      f.count = p.count;
    }
    if (kind === "mcq") {
      const presets = [
        { label: "Qrup", id: "grp", options: ["1", "2", "3", "4", "5"] },
        { label: "Variant", id: "var", options: ["A", "B"] },
        { label: "Bölmə", id: "sec", options: ["Az", "RU", "GÜ"] },
      ];
      const n = layoutFields.filter((x) => x.kind === "mcq").length;
      const p = presets[n] ?? { label: "Seçim", id: `mq_${n}`, options: ["A", "B", "C", "D"] };
      f.label = p.label;
      f.id = p.id;
      f.options = p.options;
    }
    const y0 = identityZoneTopMmRef() + 10;
    let bottom = y0;
    for (const ex of layoutFields) {
      const ey = Number(ex.y_mm ?? y0);
      bottom = Math.max(bottom, ey + estimateBlockHeightMm(ex, config));
    }
    f.x_mm = contentLeftMm();
    f.y_mm = layoutFields.length === 0 ? y0 : bottom + IDENTITY_STACK_GAP_MM;
    setLayoutFields((prev) => [...prev, f]);
    setSelectedFieldId(f.blockId);
    setRightPanel("props");
  };

  const updateField = (updated: LayoutField) => {
    setLayoutFields((prev) => prev.map((f) => (f.blockId === updated.blockId ? updated : f)));
  };

  const showUndoToast = (text: string) =>
    setToast({
      kind: "ok",
      text,
      actionLabel: "Geri qaytar",
      onAction: () => {
        history.undo();
        setToast(null);
      },
    });

  const removeField = (blockId: string) => {
    const label = String(layoutFields.find((f) => f.blockId === blockId)?.label ?? "Sahə");
    setLayoutFields((prev) => prev.filter((f) => f.blockId !== blockId));
    if (selectedFieldId === blockId) {
      setSelectedFieldId(null);
      setRightPanel("preview");
    }
    showUndoToast(`«${label}» silindi`);
  };

  /** Çoxlu seçim (≥2 sahə). Tək seçim `selectedFieldId` ilə qalır. */
  const [groupIds, setGroupIds] = useState<string[]>([]);
  const groupFields = useMemo(
    () => (groupIds.length > 1 ? layoutFields.filter((f) => groupIds.includes(f.blockId)) : []),
    [groupIds, layoutFields],
  );
  const isGroup = groupFields.length > 1;
  /** Sürükləmədə şəbəkəyə yapışma (mm); 0 = söndürülüb */
  const [snapGridMm, setSnapGridMm] = useState(0);

  const handleSelectField = (id: string | null, additive = false) => {
    const isField = id != null && layoutFields.some((f) => f.blockId === id);
    if (additive && isField && id) {
      const base = groupIds.length ? groupIds : selectedField ? [selectedField.blockId] : [];
      const next = base.includes(id) ? base.filter((x) => x !== id) : [...base, id];
      setGroupIds(next.length > 1 ? next : []);
      setSelectedFieldId(next.length ? next[next.length - 1] : null);
      if (next.length) setRightPanel("props");
      return;
    }
    // Qrupun üzvünə adi klik: qrup saxlanır (birlikdə sürüşdürmək üçün)
    if (id && groupIds.length > 1 && groupIds.includes(id)) {
      setSelectedFieldId(id);
      setRightPanel("props");
      return;
    }
    setGroupIds([]);
    setSelectedFieldId(id);
    if (id) setRightPanel("props");
  };

  const handleGroupSelect = (ids: string[], additive: boolean) => {
    const base = additive ? (groupIds.length ? groupIds : selectedField ? [selectedField.blockId] : []) : [];
    const next = Array.from(new Set([...base, ...ids]));
    setGroupIds(next.length > 1 ? next : []);
    setSelectedFieldId(next.length ? next[next.length - 1] : null);
    if (next.length) setRightPanel("props");
    else if (!additive) setRightPanel("preview");
  };

  const removeFields = (ids: string[]) => {
    if (!ids.length) return;
    setLayoutFields((prev) => prev.filter((f) => !ids.includes(f.blockId)));
    setGroupIds([]);
    setSelectedFieldId(null);
    setRightPanel("preview");
    showUndoToast(`${ids.length} sahə silindi`);
  };

  const removeOpenBlockAt = (index: number) => {
    setConfig((prev) => ({ ...prev, open_blocks: (prev.open_blocks ?? []).filter((_, i) => i !== index) }));
    handleSelectField(null);
    showUndoToast("Açıq blok silindi");
  };

  const removeInfoBoxAt = (index: number) => {
    setConfig((prev) => ({ ...prev, info_boxes: (prev.info_boxes ?? []).filter((_, i) => i !== index) }));
    handleSelectField(null);
    showUndoToast("Məlumat qutusu silindi");
  };

  // ─── Panel ölçüləri / yerləşmə hədləri ─────────────────────────────────
  const viewPaperSize = isA3DuplexFold(config) ? panelViewConfig(config, foldPanel).paper_size : config.paper_size;
  const viewPaper = paperDimensionsMm(viewPaperSize);
  const getPlacementBounds = () => placementBounds(viewPaperSize);
  /** 1-ci səhifədə cavab bölməsinin minimum top_mm-i (müstəsna rejimlərdə yoxdur) — backend ilə eyni qayda. */
  const mcqMinTopMm = () =>
    firstPageMcqMinTopMm(
      layoutFields,
      config,
      mcqTopIsExempt(twoPageLayout, isA3DuplexFold(config), isA4Duplex(config)),
    );

  // ─── Zoom / pan / sığdır ───────────────────────────────────────────────
  const viewport = useCanvasViewport({
    zoom: canvasZoom,
    setZoom: setCanvasZoom,
    pagePx: {
      w: viewPaper.w * PX_MM,
      h: viewPaper.h * PX_MM,
      extraH: (isA3DuplexFold(config) ? 118 : 0) + 23 + 20,
    },
    enabled: presetId != null,
  });

  /** Açılışda (və kağız/format dəyişəndə) kartı pəncərəyə sığdır — kəsilmiş görünüşlə başlamasın. */
  const autoFitKeyRef = useRef("");
  useEffect(() => {
    if (!presetLoaded) return;
    const key = `${presetId}|${viewPaperSize}|${config.sheet_format ?? ""}`;
    if (autoFitKeyRef.current === key) return;
    const t = window.setTimeout(() => {
      autoFitKeyRef.current = key;
      viewport.fit("page", 100);
    }, 120);
    return () => window.clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [presetLoaded, presetId, viewPaperSize, config.sheet_format]);

  // ─── Dublikat / kopyala / yapışdır ─────────────────────────────────────
  type Clip =
    | { kind: "fields"; items: LayoutField[] }
    | { kind: "open"; item: OpenBlock }
    | { kind: "info"; item: InfoBox };
  const clipRef = useRef<Clip | null>(null);
  const pasteCountRef = useRef(0);

  const copySelection = (): boolean => {
    if (viewOnly) return false;
    pasteCountRef.current = 0;
    if (isGroup) {
      clipRef.current = { kind: "fields", items: groupFields.map((f) => ({ ...f })) };
      return true;
    }
    if (selectedField) {
      clipRef.current = { kind: "fields", items: [{ ...selectedField }] };
      return true;
    }
    if (selectedOpenBlock) {
      clipRef.current = { kind: "open", item: { ...selectedOpenBlock } };
      return true;
    }
    if (selectedInfoBox) {
      clipRef.current = { kind: "info", item: { ...selectedInfoBox } };
      return true;
    }
    return false;
  };

  const pasteClipboard = () => {
    const clip = clipRef.current;
    if (!clip || viewOnly) return;
    pasteCountRef.current += 1;
    const off = 6 * pasteCountRef.current;
    const b = getPlacementBounds();
    if (clip.kind === "fields") {
      const copies = clip.items.map((f) => {
        const blockId = newBlockId();
        return {
          ...f,
          blockId,
          id: `${String(f.id ?? f.kind)}_k${Math.floor(Math.random() * 900 + 100)}`,
          ...clampFieldToBounds(f, f.x_mm + off, f.y_mm + off, config, b),
        } as LayoutField;
      });
      setLayoutFields((prev) => [...prev, ...copies]);
      if (copies.length > 1) {
        setGroupIds(copies.map((c) => c.blockId));
        setSelectedFieldId(copies[copies.length - 1].blockId);
      } else {
        setGroupIds([]);
        setSelectedFieldId(copies[0].blockId);
      }
      setRightPanel("props");
    } else if (clip.kind === "open") {
      const nextIndex = (config.open_blocks ?? []).length;
      setConfig((prev) => ({
        ...prev,
        open_blocks: [
          ...(prev.open_blocks ?? []),
          {
            ...clip.item,
            question_number: clip.item.question_number + pasteCountRef.current,
            x_mm: clip.item.x_mm + off,
            y_mm: clip.item.y_mm + off,
          },
        ],
      }));
      setGroupIds([]);
      setSelectedFieldId(openBlockDragId(clip.item, nextIndex));
      setRightPanel("props");
    } else {
      const nextIndex = (config.info_boxes ?? []).length;
      setConfig((prev) => ({
        ...prev,
        info_boxes: [...(prev.info_boxes ?? []), { ...clip.item, x_mm: clip.item.x_mm + off, y_mm: clip.item.y_mm + off }],
      }));
      setGroupIds([]);
      setSelectedFieldId(infoBoxDragId(nextIndex));
      setRightPanel("props");
    }
  };

  const duplicateSelection = () => {
    if (copySelection()) pasteClipboard();
  };

  // ─── Səhifələr: yeni element əlavə et / səhifələr arası köçür ─────────────
  const foldActive = isA3DuplexFold(config);
  const pagesCount: 1 | 2 = twoPageLayout && !foldActive ? 2 : 1;
  /** Yeni əlavə olunan açıq blok / qutu hansı səhifəyə düşsün (yalnız 2 səhifəlik kartda seçilir). */
  const [addPage, setAddPage] = useState<1 | 2>(1);
  const targetPage: 1 | 2 = pagesCount === 2 ? addPage : 1;
  const [addOpen, setAddOpen] = useState(false);
  const addGroups: AddGroup[] = [
    {
      title: "Şəxsiyyət və kodlar",
      options: PALETTE.map((p) => ({
        key: p.kind,
        icon: PALETTE_ICONS[p.kind] ?? "·",
        name: p.short,
        hint: p.title,
        run: () => addField(p.kind),
      })),
    },
    {
      title: "Açıq suallar və məlumat",
      options: [
        { key: "grid_in", icon: "GI", name: "Grid-in", hint: "Rəqəm yazılan açıq sual", run: () => addOpenBlock("grid_in") },
        { key: "essay", icon: "ES", name: "Esse", hint: "Sətirli cavab qutusu", run: () => addOpenBlock("essay") },
        { key: "choice_group", icon: "1·2", name: "Bəndli sual", hint: "Bir sual, 1-2-3-4 bəndi, hər birində A/B", run: () => addOpenBlock("choice_group") },
        { key: "info", icon: "QT", name: "Məlumat qutusu", hint: "Ad, soyad, sinif (çap üçün)", run: () => addInfoBox() },
      ],
    },
  ];

  /** Verilən səhifədə `w×h` mm element üçün boş yer axtarır (başqa elementlərlə toqquşmasın). */
  const findFreeSpot = (w: number, h: number, page: 1 | 2): { x: number; y: number } => {
    const b = getPlacementBounds();
    const taken: Array<{ x: number; y: number; w: number; h: number }> = [];
    if (page === 1) {
      for (const f of layoutFields) {
        taken.push({
          x: f.x_mm,
          y: f.y_mm,
          w: estimateBlockWidthMm(f, config),
          h: estimateBlockHeightMm(f, config),
        });
      }
    }
    (config.open_blocks ?? []).forEach((ob) => {
      if (foldActive ? (ob.panel ?? 1) !== foldPanel : (pagesCount === 2 ? Math.max(1, Number(ob.page) || 1) : 1) !== page) return;
      const s = openBlockSizeMm(ob);
      taken.push({ x: ob.x_mm, y: ob.y_mm, w: s.w, h: s.h });
    });
    (config.info_boxes ?? []).forEach((ib) => {
      if ((pagesCount === 2 ? Math.max(1, Number(ib.page) || 1) : 1) !== page) return;
      const s = infoBoxSizeMm(ib);
      taken.push({ x: ib.x_mm, y: ib.y_mm, w: s.w, h: s.h });
    });
    // Cavab şəbəkəsi (MCQ) bölgəsi də məşğuldur: tək səhifədə 1-ci, iki səhifədə 2-ci səhifədə.
    let mcqRect: { x: number; y: number; w: number; h: number } | null = null;
    const mcqOnThisPage = pagesCount === 2 ? page === 2 : page === 1;
    if (mcqOnThisPage) {
      try {
        const reg =
          pagesCount === 2
            ? computeMcqRegionSecondPage(sectionsViewConfig)
            : computeMcqRegionForFreeform(sectionsViewConfig, layoutFields, mcqGrid.top_mm, mcqGrid.left_mm);
        if (reg.widthMm > 0 && reg.heightMm > 0) {
          mcqRect = { x: reg.leftMm, y: reg.topMm, w: reg.widthMm, h: reg.heightMm };
        }
      } catch {
        /* region hesablana bilmədi — yalnız digər elementlərdən qaç */
      }
    }
    const minX = FREE_BLOCK_MIN_X_MM;
    const maxX = Math.max(minX, b.maxX - w);
    const maxY = Math.max(b.minY, b.maxY - h);
    const overlaps = (t: { x: number; y: number; w: number; h: number }, x: number, y: number) =>
      x < t.x + t.w + 2 && x + w + 2 > t.x && y < t.y + t.h + 2 && y + h + 2 > t.y;
    // 1-ci keçid: cavab şəbəkəsindən də qaç; 2-ci keçid (yer yoxdursa): yalnız digər elementlərdən.
    for (const avoid of mcqRect ? [[...taken, mcqRect], taken] : [taken]) {
      for (let y = b.minY + 4; y <= maxY; y += 6) {
        for (let x = minX; x <= maxX; x += 8) {
          if (!avoid.some((t) => overlaps(t, x, y))) return { x: roundMm(x), y: roundMm(y) };
        }
      }
    }
    return { x: roundMm(minX), y: roundMm(Math.min(maxY, b.minY + 4)) };
  };

  /** Kartın MCQ şəbəkəsinin hüceyrə addımı və balon Ø-si — bəndli sual onunla eyni ölçüdə olsun. */
  const mcqGridCellMetrics = (): { cell_mm: number; bubble_d_mm: number } | null => {
    try {
      const reg =
        pagesCount === 2
          ? computeMcqRegionSecondPage(sectionsViewConfig)
          : computeMcqRegionForFreeform(sectionsViewConfig, layoutFields, mcqGrid.top_mm, mcqGrid.left_mm);
      const tower = reg.blocks.find(isTowerRowBlock);
      const cell = tower ? Math.min(tower.opt_vgap, tower.strip_pitch_mm) : Math.min(reg.vgapMm, reg.hgapMm);
      const d = tower ? tower.bd : reg.bubbleDMm;
      if (!(cell > 0) || !(d > 0)) return null;
      return { cell_mm: Math.round(Math.max(3, Math.min(8, cell)) * 1000) / 1000, bubble_d_mm: Math.round(d * 1000) / 1000 };
    } catch {
      return null;
    }
  };

  const addOpenBlock = (kind: OpenBlock["kind"]) => {
    if (viewOnly) return;
    const blocks = config.open_blocks ?? [];
    // Yeni açıq sualın nömrəsi MCQ nömrəsi ilə toqquşmasın: bölmələrdə əhatə olunmayan ilk boş nömrə,
    // yoxdursa kartın son sualından sonrakı nömrə.
    const maxOpenQ = blocks.reduce((m, ob) => Math.max(m, ob.question_number), 0);
    const usedQ = new Set(blocks.map((ob) => ob.question_number));
    const secs = config.mcq_sections ?? [];
    const qCount = Math.max(0, Number(config.question_count) || 0);
    let nextQ = Math.max(qCount, maxOpenQ) + 1;
    if (secs.length && !foldActive) {
      for (let q = 1; q <= qCount; q += 1) {
        if (!usedQ.has(q) && !secs.some((s) => q >= Number(s.from_q) && q <= Number(s.to_q))) {
          nextQ = q;
          break;
        }
      }
    }
    const draft: OpenBlock =
      kind === "essay"
        ? { kind, question_number: nextQ, x_mm: 0, y_mm: 0, box_w_mm: 55, box_h_mm: 45, max_lines: 8 }
        : kind === "choice_group"
          ? { kind, question_number: nextQ, x_mm: 0, y_mm: 0, answer_length: 4, choices: 2, ...(mcqGridCellMetrics() ?? {}) }
          : { kind, question_number: nextQ, x_mm: 0, y_mm: 0, answer_length: 3, alphabet: "digits" };
    const size = openBlockSizeMm(draft);
    const spot = findFreeSpot(size.w, size.h, targetPage);
    const created: OpenBlock = { ...draft, x_mm: spot.x, y_mm: spot.y, page: targetPage, panel: foldActive ? foldPanel : 1 };
    const nextIndex = blocks.length;
    setConfig((prev) => ({ ...prev, open_blocks: [...(prev.open_blocks ?? []), created] }));
    setGroupIds([]);
    setSelectedFieldId(openBlockDragId(created, nextIndex));
    setRightPanel("props");
  };

  const addInfoBox = () => {
    if (viewOnly) return;
    const draft: InfoBox = { page: targetPage, x_mm: 0, y_mm: 0, w_mm: 80, row_mm: 6 };
    const size = infoBoxSizeMm(draft);
    const spot = findFreeSpot(size.w, size.h, targetPage);
    const nextIndex = (config.info_boxes ?? []).length;
    setConfig((prev) => ({
      ...prev,
      info_boxes: [...(prev.info_boxes ?? []), { ...draft, x_mm: spot.x, y_mm: spot.y }],
    }));
    setGroupIds([]);
    setSelectedFieldId(infoBoxDragId(nextIndex));
    setRightPanel("props");
  };

  /** Açıq blok / məlumat qutusunu başqa səhifəyə köçürür (koordinat saxlanılır, hədlərə sıxışdırılır). */
  const moveItemToPage = (page: 1 | 2) => {
    if (viewOnly) return;
    const bnd = getPlacementBounds();
    if (selectedOpenBlockIndex != null) {
      setConfig((prev) => {
        const blocks = [...(prev.open_blocks ?? [])];
        const ob = blocks[selectedOpenBlockIndex];
        if (!ob) return prev;
        const s = openBlockSizeMm(ob);
        blocks[selectedOpenBlockIndex] = {
          ...ob,
          page,
          x_mm: roundMm(Math.min(Math.max(ob.x_mm, FREE_BLOCK_MIN_X_MM), Math.max(FREE_BLOCK_MIN_X_MM, bnd.maxX - s.w))),
          y_mm: roundMm(Math.min(Math.max(ob.y_mm, bnd.minY), Math.max(bnd.minY, bnd.maxY - s.h))),
        };
        return { ...prev, open_blocks: blocks };
      });
    } else if (selectedInfoBoxIndex != null) {
      setConfig((prev) => {
        const boxes = [...(prev.info_boxes ?? [])];
        const ib = boxes[selectedInfoBoxIndex];
        if (!ib) return prev;
        const s = infoBoxSizeMm(ib);
        boxes[selectedInfoBoxIndex] = {
          ...ib,
          page,
          x_mm: roundMm(Math.min(Math.max(ib.x_mm, FREE_BLOCK_MIN_X_MM), Math.max(FREE_BLOCK_MIN_X_MM, bnd.maxX - s.w))),
          y_mm: roundMm(Math.min(Math.max(ib.y_mm, bnd.minY), Math.max(bnd.minY, bnd.maxY - s.h))),
        };
        return { ...prev, info_boxes: boxes };
      });
    }
  };

  /** Bütün açıq blok / qutuları verilən səhifəyə təyin edir (kart tək səhifəyə qayıdanda). */
  const assignAllToPage = (page: 1 | 2) => {
    setConfig((prev) => ({
      ...prev,
      open_blocks: (prev.open_blocks ?? []).map((ob) => ({ ...ob, page })),
      info_boxes: (prev.info_boxes ?? []).map((ib) => ({ ...ib, page })),
    }));
  };

  /** Səhifə rejimi: avto / yalnız 1 səhifə / 2 səhifə (ön + arxa). */
  const setPageMode = (mode: "auto" | "one" | "two") => {
    if (viewOnly) return;
    setConfig((prev) => {
      const next = { ...prev };
      if (mode === "two") next.two_page_layout = true;
      else if (mode === "one") next.two_page_layout = false;
      else delete next.two_page_layout;
      if (mode === "one") {
        next.open_blocks = (prev.open_blocks ?? []).map((ob) => ({ ...ob, page: 1 }));
        next.info_boxes = (prev.info_boxes ?? []).map((ib) => ({ ...ib, page: 1 }));
      }
      return next;
    });
    if (mode === "one") setAddPage(1);
  };

  const removeSelection = () => {
    if (viewOnly) return;
    if (isGroup) removeFields(groupFields.map((f) => f.blockId));
    else if (selectedField) removeField(selectedField.blockId);
    else if (selectedOpenBlockIndex != null) removeOpenBlockAt(selectedOpenBlockIndex);
    else if (selectedInfoBoxIndex != null) removeInfoBoxAt(selectedInfoBoxIndex);
  };

  const nudgeSelection = (dx: number, dy: number) => {
    if (viewOnly) return;
    const r1 = roundMm;
    const b = getPlacementBounds();
    if (isGroup || selectedField) {
      const ids = isGroup ? groupFields.map((f) => f.blockId) : [selectedField!.blockId];
      setLayoutFields((prev) =>
        prev.map((f) =>
          ids.includes(f.blockId) ? { ...f, ...clampFieldToBounds(f, f.x_mm + dx, f.y_mm + dy, config, b) } : f,
        ),
      );
    } else if (selectedOpenBlockIndex != null) {
      setConfig((prev) => {
        const blocks = [...(prev.open_blocks ?? [])];
        const ob = blocks[selectedOpenBlockIndex];
        if (!ob) return prev;
        blocks[selectedOpenBlockIndex] = { ...ob, x_mm: r1(Math.max(0, ob.x_mm + dx)), y_mm: r1(Math.max(0, ob.y_mm + dy)) };
        return { ...prev, open_blocks: blocks };
      });
    } else if (selectedInfoBoxIndex != null) {
      setConfig((prev) => {
        const boxes = [...(prev.info_boxes ?? [])];
        const ib = boxes[selectedInfoBoxIndex];
        if (!ib) return prev;
        boxes[selectedInfoBoxIndex] = { ...ib, x_mm: r1(Math.max(0, ib.x_mm + dx)), y_mm: r1(Math.max(0, ib.y_mm + dy)) };
        return { ...prev, info_boxes: boxes };
      });
    } else if (mcqGridSelected) {
      const minTop = mcqMinTopMm() ?? 0;
      setMcqGrid((prev) => ({
        top_mm: r1(Math.max(minTop, (prev.top_mm || minTop) + dy)),
        left_mm: r1(Math.max(FREE_BLOCK_MIN_X_MM, prev.left_mm + dx)),
      }));
    } else if (selectedMcqSection && selectedMcqSectionIndex != null && selectedMcqSection.top_mm != null) {
      const list = [...resolveMcqSections(sectionsViewConfig)];
      const cur = list[selectedMcqSectionIndex];
      list[selectedMcqSectionIndex] = {
        ...cur,
        top_mm: r1((cur.top_mm ?? 0) + dy),
        left_mm: r1(Math.max(FREE_BLOCK_MIN_X_MM, (cur.left_mm ?? contentLeftMm()) + dx)),
      };
      applyMcqSections(list);
    }
  };

  const selectAllFields = () => {
    if (viewOnly || layoutFields.length === 0) return;
    const ids = layoutFields.map((f) => f.blockId);
    setGroupIds(ids.length > 1 ? ids : []);
    setSelectedFieldId(ids[ids.length - 1]);
    setRightPanel("props");
  };

  const alignGroup = (action: AlignAction) => {
    if (!isGroup) return;
    const ids = groupFields.map((f) => f.blockId);
    setLayoutFields((prev) => alignFields(prev, ids, action, config, getPlacementBounds()));
  };

  const hasSelection = isGroup || selectedFieldId != null;

  /** Kanvasın üstündəki «Problemlər» zolağı: bütün xəbərdarlıqlar bir yerdə. */
  const problems: Problem[] = [];
  if (draftOffer && !viewOnly) {
    problems.push({
      id: "draft",
      level: "action",
      text: `Saxlanmamış qaralama tapıldı${draftOffer.ts ? ` (${new Date(draftOffer.ts).toLocaleString("az-AZ")})` : ""}.`,
      actions: [
        { label: "Bərpa et", onClick: applyDraft, primary: true },
        { label: "At", onClick: discardDraft },
      ],
    });
  }
  if (error) {
    problems.push({
      id: "error",
      level: "err",
      text: error,
      actions: [{ label: "Bağla", onClick: () => setError(null) }],
    });
  }
  if (coverageWarning && !viewOnly) {
    problems.push({
      id: "coverage",
      level: "err",
      text: (
        <>
          <strong>Sual bölgüsü uyğunsuzluğu:</strong> {coverageWarning}
        </>
      ),
      actions: [
        {
          label: "Kart ayarları",
          onClick: () => {
            setLeftTab("card");
            setLeftOpen(true);
          },
        },
      ],
    });
  }
  if (forcedTwoPage) {
    problems.push({
      id: "two-page",
      level: "warn",
      text: (
        <>
          Kart avtomatik <strong>2 səhifə</strong> olacaq (sual sayı / şəxsiyyət zonası).
          {config.question_count >= 60
            ? ` ${config.question_count} sualın cavab şəbəkəsi 2-ci səhifədədir — hər iki səhifəni çap edin.`
            : ""}
        </>
      ),
    });
  }
  const strandedOnPage2 =
    pagesCount === 1 && !foldActive
      ? [...(config.open_blocks ?? []), ...(config.info_boxes ?? [])].filter((x) => (Number(x.page) || 1) >= 2).length
      : 0;
  if (strandedOnPage2 > 0 && !viewOnly) {
    problems.push({
      id: "stranded-p2",
      level: "err",
      text: `${strandedOnPage2} element 2-ci səhifəyə təyin olunub, amma kart 1 səhifəlikdir — PDF-də görünməyəcək.`,
      actions: [
        { label: "Hamısını 1-ci səhifəyə köçür", onClick: () => assignAllToPage(1), primary: true },
        { label: "2 səhifə et", onClick: () => setPageMode("two") },
      ],
    });
  }
  if (layoutAdjustedForPdf && examReady) {
    problems.push({
      id: "adjusted",
      level: "info",
      text: "Cavab şəbəkəsi mövqeyi PDF üçün avtomatik tənzimləndi (şəxsiyyət zonası ilə toqquşmanın qarşısı).",
    });
  }
  layoutWarnings.forEach((w, i) => {
    problems.push({ id: `lw-${i}`, level: layoutPublishable ? "warn" : "err", text: w });
  });

  /** Layers: kartdakı bütün elementlər (cavab şəbəkəsi/fənn bölmələri → sahələr → açıq bloklar → qutular). */
  const layerItems: LayerItem[] = [];
  if (showMcqGridLabel) {
    layerItems.push({
      id: MCQ_GRID_DRAG_ID,
      tag: "CV",
      label: String(config.mcq_grid_label ?? "CAVABLAR"),
      pos: `${mcqGrid.left_mm.toFixed(0)},${mcqGrid.top_mm.toFixed(0)}`,
    });
  } else {
    resolveMcqSections(sectionsViewConfig).forEach((sec, i) => {
      if (!String(sec.title ?? "").trim()) return;
      layerItems.push({
        id: mcqSectionDragId(i),
        tag: "FN",
        label: String(sec.title),
        pos: `${(sec.left_mm ?? mcqGrid.left_mm).toFixed(0)},${(sec.top_mm ?? mcqGrid.top_mm).toFixed(0)}`,
      });
    });
  }
  for (const f of layoutFields) {
    layerItems.push({
      id: f.blockId,
      tag: (PALETTE.find((p) => p.kind === f.kind)?.short ?? "·").slice(0, 2),
      label: String(f.label ?? f.kind),
      pos: `${f.x_mm.toFixed(0)},${f.y_mm.toFixed(0)}`,
      canHide: true,
      canLock: true,
    });
  }
  (config.open_blocks ?? []).forEach((b, i) => {
    layerItems.push({
      id: openBlockDragId(b, i),
      tag: b.kind === "essay" ? "ES" : b.kind === "choice_group" ? "BS" : "GI",
      label: `Sual ${b.question_number} · ${openBlockKindLabel(b.kind)}`,
      pos: `${b.x_mm.toFixed(0)},${b.y_mm.toFixed(0)}`,
      page: b.page,
      canHide: true,
      canLock: true,
    });
  });
  (config.info_boxes ?? []).forEach((ib, i) => {
    layerItems.push({
      id: infoBoxDragId(i),
      tag: "QT",
      label: `Məlumat qutusu #${i + 1}`,
      pos: `${ib.x_mm.toFixed(0)},${ib.y_mm.toFixed(0)}`,
      page: ib.page,
      canHide: true,
      canLock: true,
    });
  });

  const [helpOpen, setHelpOpen] = useState(false);

  useEffect(() => {
    if (selectedFieldId) setRightOpen(true);
  }, [selectedFieldId]);

  useEffect(() => {
    if (presetId == null) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.ctrlKey || e.metaKey || e.altKey) return;
      const t = e.target as HTMLElement | null;
      if (t && (t.tagName === "INPUT" || t.tagName === "TEXTAREA" || t.tagName === "SELECT" || t.isContentEditable)) return;
      if (e.key === "[") setLeftOpen((v) => !v);
      else if (e.key === "]") setRightOpen((v) => !v);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [presetId]);

  const loadDimTemplate = () => {
    const hadFields = layoutFields.length > 0;
    const { fields, mcqGridPos } = dimStandardTemplate(config);
    setLayoutFields(fields);
    setMcqGrid(mcqGridPos);
    setSelectedFieldId(null);
    setRightPanel("preview");
    if (hadFields) showUndoToast("DİM şablonu yükləndi (köhnə sahələr əvəz olundu)");
  };

  const clearAll = () => {
    setLayoutFields([]);
    setMcqGrid({ top_mm: 0, left_mm: contentLeftMm() });
    setSelectedFieldId(null);
    showUndoToast("Bütün sahələr silindi");
  };

  // ─── Generate PDF ────────────────────────────────────────────────────────

  /**
   * Server PUT-da köhnə konfiqlə MERGE edir; dizaynerdə silinən açar (məs. «Səhifə rejimi → Avtomatik»
   * two_page_layout-u silir) göndərilməyəndə köhnə dəyər qalırdı → düzəliş «saxlanmır».
   * Silinmiş açarlara açıq `null` göndəririk (backend onları siləcək).
   */
  const buildPresetSaveConfig = (): Record<string, unknown> => {
    const tc: Record<string, unknown> = { ...templatePayload };
    delete tc.sheet_answer_key;
    for (const k of serverCfgKeysRef.current) {
      if (k === "sheet_answer_key" || k === "omr_template" || k === "header_logo_bytes") continue;
      if (!(k in tc) || tc[k] === undefined) tc[k] = null;
    }
    return tc;
  };

  const savePresetLayout = async () => {
    if (presetId == null) return;
    const tc = buildPresetSaveConfig();
    setPresetSaving(true);
    try {
      const updated = await updateAnswerSheetPreset(presetId, { template_config: tc });
      const utc = updated.template_config as Record<string, unknown>;
      serverCfgKeysRef.current = Object.keys(utc);
      const cfgLoaded = sheetConfigFromPayload(utc);
      const prevFields = layoutFields;
      setConfig(cfgLoaded);
      setLayoutFields(
        mergePreservedFieldPositions(fieldsFromApiPayload(utc.identity_fields, cfgLoaded), prevFields),
      );
      setMcqGrid(mcqGridFromPayload(utc.mcq_grid));
      setToast({ kind: "ok", text: "Şablon saxlanıldı." });
      setSavedAt(new Date());
      if (draftStorageKey) window.localStorage.removeItem(draftStorageKey);
      markBaseline();
      if (linkToExam && examId != null && examId > 0) {
        await updateExam(examId, { answer_sheet_preset_id: presetId });
        setToast({ kind: "ok", text: "Şablon saxlanıldı və imtahana bağlandı." });
      }
    } catch (e: unknown) {
      const msg = (e as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      setToast({ kind: "err", text: String(msg || "Şablon saxlanmadı.") });
    } finally {
      setPresetSaving(false);
    }
  };

  const publishAsNewStock = async () => {
    if (presetId == null || fromStockId == null) return;
    const name = window.prompt("Yeni universal kartın adı (orijinal dəyişmir):", presetLabel ?? "");
    if (!name || !name.trim()) return;
    const tc = buildPresetSaveConfig();
    setPresetSaving(true);
    try {
      await updateAnswerSheetPreset(presetId, { template_config: tc });
      const src = await getAnswerSheetStock(fromStockId);
      await createAnswerSheetStock({
        name: name.trim(),
        course_id: src.course_id,
        layout_preset_id: presetId,
        max_question_count: Math.max(1, Number(config.question_count) || src.max_question_count),
      });
      setToast({ kind: "ok", text: "Yeni universal kart nəşr olundu (orijinal dəyişmədi)." });
      window.setTimeout(() => navigate("/exam-structure?tab=designer"), 900);
    } catch (e: unknown) {
      const msg = (e as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail;
      setToast({
        kind: "err",
        text: typeof msg === "string" ? msg : "Yeni stok kart nəşr olunmadı (layout yoxlaması?).",
      });
    } finally {
      setPresetSaving(false);
    }
  };

  const generatePdf = async () => {
    if (viewOnly || !examReady) return;
    setLoading(true);
    setError(null);
    setResult(null);
    try {
      if (linkToExam && examId != null && examId > 0 && presetId != null) {
        await updateExam(examId, { answer_sheet_preset_id: presetId });
      }
      const res = await generateAnswerSheet(examId!, apiPayload);
      setResult(res);
      await downloadAnswerSheetPdf(examId!, res.sheet_uuid);
    } catch (e: unknown) {
      setError(getApiErrorMessage(e));
    } finally {
      setLoading(false);
    }
  };

  useDesignerShortcuts(
    {
      undo: () => history.undo(),
      redo: () => history.redo(),
      save: () => {
        if (!viewOnly && !presetSaving) void savePresetLayout();
      },
      remove: removeSelection,
      clearSelection: () => {
        if (helpOpen) setHelpOpen(false);
        else if (previewOpen) setPreviewOpen(false);
        else handleSelectField(null);
      },
      duplicate: duplicateSelection,
      copy: () => {
        copySelection();
      },
      paste: pasteClipboard,
      selectAll: selectAllFields,
      nudge: nudgeSelection,
      zoomIn: () => viewport.zoomTo(Math.round(canvasZoom / 5) * 5 + 10),
      zoomOut: () => viewport.zoomTo(Math.round(canvasZoom / 5) * 5 - 10),
      zoomReset: () => viewport.zoomTo(100),
      fitPage: () => viewport.fit("page"),
      toggleHelp: () => setHelpOpen((v) => !v),
    },
    editorOpen && !answerKeyModalOpen,
  );

  // ─── UI ─────────────────────────────────────────────────────────────────

  if (sheetUuid && !sheetReady) {
    return <p className="p-6 text-[14px] text-[#6e6e73]">Cavab kartı açılır…</p>;
  }

  if (presetId == null && !sheetUuid) {
    return (
      <div className="flex h-full min-h-0 flex-col overflow-hidden bg-[#f0f0f5] font-sans text-slate-900 antialiased">
        <header className="shrink-0 border-b border-slate-200/80 bg-white/90 px-5 py-3 backdrop-blur-xl">
          <div className="mx-auto flex max-w-5xl items-center justify-between gap-3">
            <div>
              <h1 className="text-[15px] font-semibold text-slate-900">Cavab kartı dizayneri</h1>
              <p className="text-[11px] text-slate-500">Şablonlar siyahısı — redaktə üçün birini seçin və ya yenisini yaradın</p>
            </div>
          </div>
        </header>
        <div className="min-h-0 flex-1 overflow-auto">
          <AnswerSheetDesignerHub />
        </div>
      </div>
    );
  }

  return (
    <div className="flex h-full min-h-0 flex-col overflow-hidden bg-[#f0f0f5] font-sans text-slate-900 antialiased">
      {/* ─── TOP NAV ─── */}
      <header className="z-30 flex shrink-0 items-center justify-between gap-4 border-b border-slate-200/80 bg-white/80 px-5 py-3 backdrop-blur-xl">
        <div className="flex min-w-0 items-center gap-3">
          <Link
            to="/exam-structure?tab=designer"
            onClick={(e) => {
              if (dirty && !window.confirm("Saxlanmamış dəyişikliklər var. Yenə də çıxılsın?")) e.preventDefault();
            }}
            className="shrink-0 whitespace-nowrap rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-[12px] font-medium text-slate-700 shadow-sm hover:bg-slate-50"
          >
            ← Şablonlar
          </Link>
          <div
            className="flex h-8 w-8 items-center justify-center rounded-lg text-white"
            style={{ background: "#c0176a" }}
          >
            <svg width="16" height="16" viewBox="0 0 16 16" fill="none">
              <rect x="2" y="2" width="5" height="5" rx="1" fill="white" fillOpacity=".9" />
              <rect x="9" y="2" width="5" height="2" rx="1" fill="white" fillOpacity=".7" />
              <rect x="9" y="6" width="5" height="1" rx=".5" fill="white" fillOpacity=".5" />
              <rect x="2" y="9" width="12" height="1" rx=".5" fill="white" fillOpacity=".6" />
              <rect x="2" y="12" width="9" height="1" rx=".5" fill="white" fillOpacity=".4" />
            </svg>
          </div>
          <div className="min-w-0">
            <h1 className="truncate text-[15px] font-semibold text-slate-900">Cavab Kartı Dizayneri</h1>
            <p className="truncate text-[11px] text-slate-500">
              {examReady ? (
                <>İmtahan № {examId}</>
              ) : (
                <span className="text-amber-700">İmtahan seçilməyib</span>
              )}
              {presetId != null ? (
                <>
                  {" "}
                  · Şablon №{presetId}
                  {presetLabel ? ` (${presetLabel})` : ""}
                </>
              ) : null}
              {viewOnly ? " · Yalnız baxış" : ""}
              {!viewOnly && presetLoaded ? (
                dirty ? (
                  <span className="ml-2 inline-flex items-center gap-1 font-medium text-amber-700">
                    <span className="h-1.5 w-1.5 rounded-full bg-amber-500" /> Saxlanmamış dəyişikliklər
                  </span>
                ) : savedAt ? (
                  <span className="ml-2 font-medium text-emerald-700">
                    Saxlandı ✓ {savedAt.toLocaleTimeString("az-AZ", { hour: "2-digit", minute: "2-digit" })}
                  </span>
                ) : null
              ) : null}
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2">
          {result && (
            <button
              type="button"
              onClick={() => downloadAnswerSheetPdf(examId!, result.sheet_uuid)}
              className="rounded-full border border-emerald-300 bg-emerald-50 px-4 py-2 text-[13px] font-medium text-emerald-800 hover:bg-emerald-100"
            >
              ↓ Yüklə
            </button>
          )}
          {!viewOnly ? (
            <div className="flex items-center rounded-full border border-slate-200 bg-white p-0.5 shadow-sm">
              <button
                type="button"
                disabled={!history.canUndo}
                onClick={() => history.undo()}
                title="Geri qaytar (Ctrl+Z)"
                aria-label="Geri qaytar"
                className="flex h-8 w-8 items-center justify-center rounded-full text-[15px] text-slate-700 hover:bg-slate-100 disabled:opacity-30"
              >
                ↶
              </button>
              <button
                type="button"
                disabled={!history.canRedo}
                onClick={() => history.redo()}
                title="İrəli qaytar (Ctrl+Shift+Z)"
                aria-label="İrəli qaytar"
                className="flex h-8 w-8 items-center justify-center rounded-full text-[15px] text-slate-700 hover:bg-slate-100 disabled:opacity-30"
              >
                ↷
              </button>
            </div>
          ) : null}
          <button
            type="button"
            onClick={() => setPreviewOpen(true)}
            className="rounded-full border border-slate-200 bg-white px-4 py-2 text-[13px] font-medium text-slate-700 shadow-sm hover:bg-slate-50"
          >
            Önizləmə
          </button>
          {viewOnly ? (
            <Link
              to={`/designer?presetId=${presetId}&examId=${examId ?? ""}`}
              className="rounded-full bg-indigo-600 px-4 py-2 text-[13px] font-semibold text-white shadow-sm hover:bg-indigo-700"
            >
              Redaktə et
            </Link>
          ) : (
            <>
              <button
                type="button"
                disabled={loading || !examReady || !layoutPublishable}
                onClick={generatePdf}
                title={!examReady ? "PDF üçün imtahan seçin" : !layoutPublishable ? "Layout xətalarını düzəldin" : "PDF yarat və yüklə"}
                className="rounded-full border border-slate-300 bg-white px-4 py-2 text-[13px] font-medium text-slate-800 shadow-sm hover:bg-slate-50 disabled:opacity-50"
              >
                {loading ? "Hazırlanır…" : "PDF"}
              </button>
              {presetId != null ? (
                  <button
                  type="button"
                  disabled={presetSaving}
                  onClick={() => void savePresetLayout()}
                  title="Şablonu saxla (Ctrl+S)"
                  className="relative rounded-full px-5 py-2 text-[13px] font-semibold text-white shadow-sm disabled:opacity-60"
                  style={{ background: presetSaving ? "#94a3b8" : "#c0176a" }}
                >
                  {presetSaving ? "Saxlanır…" : "Saxla"}
                  {dirty && !presetSaving ? (
                    <span className="absolute -right-0.5 -top-0.5 h-2.5 w-2.5 rounded-full border-2 border-white bg-amber-400" aria-hidden />
                  ) : null}
                </button>
              ) : null}
              <div className="relative">
                <button
                  type="button"
                  onClick={() => setMoreOpen((v) => !v)}
                  aria-haspopup="menu"
                  aria-expanded={moreOpen}
                  title="Daha çox"
                  className="flex h-9 w-9 items-center justify-center rounded-full border border-slate-200 bg-white text-[16px] font-bold leading-none text-slate-700 shadow-sm hover:bg-slate-50"
                >
                  ···
                </button>
                {moreOpen ? (
                  <>
                    <button
                      type="button"
                      aria-label="Menyunu bağla"
                      className="fixed inset-0 z-40 cursor-default"
                      onClick={() => setMoreOpen(false)}
                    />
                    <div
                      role="menu"
                      className="absolute right-0 top-11 z-50 w-72 space-y-2 rounded-xl border border-slate-200 bg-white p-3 text-[12px] shadow-xl"
                    >
                      {examId != null && examId > 0 && presetId != null ? (
                        <label className="flex items-center gap-2 text-slate-700">
                          <input type="checkbox" checked={linkToExam} onChange={(e) => setLinkToExam(e.target.checked)} />
                          Saxlayanda bu imtahana bağla
                        </label>
                      ) : null}
                      {presetLinkedCount > 0 ? (
                        <p className="rounded-lg bg-amber-50 px-2.5 py-2 text-[11px] text-amber-800">
                          Bu dizayn şablonu {presetLinkedCount} imtahanda istifadə olunur; dəyişiklik yalnız növbəti PDF
                          yaradılışına təsir edəcək.
                        </p>
                      ) : null}
                {fromStockId != null ? (
                  <button
                    type="button"
                    disabled={presetSaving}
                          onClick={() => {
                            setMoreOpen(false);
                            void publishAsNewStock();
                          }}
                          className="w-full rounded-lg bg-violet-600 px-3 py-2 text-left font-semibold text-white hover:bg-violet-700 disabled:opacity-50"
                    title="Redaktə olunmuş dizaynı yeni universal kart kimi nəşr edir; orijinal kart dəyişmir"
                  >
                    Yeni kart kimi nəşr et
                  </button>
                ) : null}
                      <button
                        type="button"
                        onClick={() => {
                          setMoreOpen(false);
                          setHelpOpen(true);
                        }}
                        className="w-full rounded-lg border border-slate-200 px-3 py-2 text-left font-medium text-slate-700 hover:bg-slate-50"
                      >
                        Klaviatura qısayolları (?)
                      </button>
                    </div>
                </>
              ) : null}
              </div>
            </>
          )}
        </div>
      </header>

      {/* ─── BODY ─── */}
      <div className="flex min-h-0 flex-1 overflow-hidden">
        {/* ── LEFT SIDEBAR ── */}
        {viewOnly ? (
          <aside className="flex w-[212px] shrink-0 flex-col border-r border-slate-200/80 bg-slate-50 p-3">
            <p className="text-[12px] leading-relaxed text-slate-600">
              Baxış rejimi: sahələri dəyişmək üçün başlıqda «Redaktə et» düyməsini və ya aşağıdakı keçidi istifadə edin.
            </p>
            <Link
              to={`/designer?presetId=${presetId}&examId=${examId ?? ""}`}
              className="mt-4 rounded-lg bg-indigo-600 px-3 py-2 text-center text-[12px] font-semibold text-white hover:bg-indigo-700"
            >
              Redaktə rejiminə keç
            </Link>
          </aside>
        ) : !leftOpen ? (
          <button
            type="button"
            onClick={() => setLeftOpen(true)}
            title="Sol paneli aç ( [ )"
            aria-label="Sol paneli aç"
            className="flex w-7 shrink-0 items-start justify-center border-r border-slate-200/80 bg-[#f5f5f7] pt-3 text-[14px] text-slate-500 hover:bg-white hover:text-slate-800"
          >
            »
          </button>
        ) : (
          <aside className="flex w-[272px] shrink-0 flex-col border-r border-slate-200/80 bg-[#f5f5f7]">
            <div className="flex shrink-0 items-center gap-1.5 p-3 pb-2">
              <div className="flex min-w-0 flex-1 rounded-[10px] bg-slate-200/70 p-0.5">
                {(["add", "card", "answers"] as const).map((t) => (
                  <button
                    key={t}
                    type="button"
                    onClick={() => setLeftTab(t)}
                    className={`flex-1 rounded-[8px] py-1.5 text-[12px] font-semibold transition ${
                      leftTab === t
                        ? "bg-white text-slate-900 shadow-sm"
                        : "text-slate-600 hover:text-slate-800"
                    }`}
                  >
                    {t === "add" ? "Əlavə et" : t === "card" ? "Kart" : "Açar"}
                  </button>
                ))}
              </div>
              <button
                type="button"
                onClick={() => setLeftOpen(false)}
                title="Sol paneli bağla ( [ )"
                aria-label="Sol paneli bağla"
                className="flex h-8 w-7 shrink-0 items-center justify-center rounded-lg text-[14px] text-slate-500 hover:bg-white hover:text-slate-800"
              >
                «
              </button>
            </div>

            <div className="min-h-0 flex-1 overflow-y-auto px-3 pb-4">
              <div className="pb-3">
                <AiDesignPanel
                  disabled={viewOnly}
                  current={templatePayload}
                  examHint={
                    examQuery.data
                      ? `${examQuery.data.title} · ${examQuery.data.question_count} sual · ${examQuery.data.options_per_question} variant`
                      : undefined
                  }
                  onApply={(raw) => {
                    const merged = sheetConfigFromPayload({
                      ...config,
                      ...raw,
                      mcq_sections: Array.isArray(raw.mcq_sections) ? raw.mcq_sections : [],
                      open_blocks: Array.isArray(raw.open_blocks) ? raw.open_blocks : [],
                      info_boxes: Array.isArray(raw.info_boxes) ? raw.info_boxes : [],
                      fold_panels: raw.sheet_format === "a3_duplex_fold" ? raw.fold_panels : undefined,
                    });
                    const next = isA3DuplexFold(merged)
                      ? ensureFoldPanels(merged)
                      : { ...merged, fold_panels: undefined };
                    setConfig(next);
                    if (Array.isArray(raw.identity_fields)) {
                      setLayoutFields(fieldsFromApiPayload(raw.identity_fields, next));
                    }
                    if (raw.mcq_grid && typeof raw.mcq_grid === "object") {
                      setMcqGrid(mcqGridFromPayload(raw.mcq_grid));
                    }
                    setLeftTab("card");
                  }}
                />
              </div>
              {leftTab === "add" && (
                <div className="space-y-4">
                  <button
                    type="button"
                    onClick={() => setAddOpen(true)}
                    className="flex w-full items-center justify-center gap-2 rounded-xl bg-[#c0176a] px-3 py-3 text-[13px] font-semibold text-white shadow-sm transition hover:bg-[#a31259] active:scale-[0.99]"
                  >
                    <span className="text-[16px] leading-none">+</span> Əlavə et
                  </button>

                  {layoutFields.length === 0 && !(config.open_blocks?.length) && !(config.info_boxes?.length) ? (
                    <button
                      type="button"
                      onClick={loadDimTemplate}
                      className="w-full rounded-xl bg-white px-3 py-2.5 text-left text-[12px] text-slate-600 shadow-sm ring-1 ring-slate-200/80 transition hover:bg-slate-50"
                    >
                      <span className="font-semibold text-slate-900">Standart şablonla başla</span>
                      <span className="block text-[11px] text-slate-500">Ad, soyad, kod sahələri hazır gəlir</span>
                    </button>
                  ) : null}

                  <section className="space-y-1.5">
                    <div className="flex items-center justify-between px-1">
                      <h3 className="text-[11px] font-semibold uppercase tracking-wide text-slate-400">Elementlər</h3>
                      {layoutFields.length > 0 ? (
                        <button
                          type="button"
                          onClick={clearAll}
                          className="text-[11px] font-medium text-red-600 hover:text-red-700"
                        >
                          Sahələri təmizlə
                        </button>
                      ) : null}
                    </div>
                    <LayersPanel
                      items={layerItems}
                      selectedId={selectedFieldId}
                      groupIds={groupIds}
                      hiddenIds={hiddenIds}
                      lockedIds={lockedIds}
                      onSelect={(id, add) => handleSelectField(id, add)}
                      onToggleHidden={toggleId(setHiddenIds)}
                      onToggleLocked={toggleId(setLockedIds)}
                    />
                  </section>
                </div>
              )}

              {leftTab === "card" && (
                  <ConfigPanel
                    config={config}
                    onChange={setConfig}
                    examManaged={examReady}
                    showMcqGridLabel={showMcqGridLabel}
                    activeFoldPanel={foldPanel}
                    onJumpToFoldPanel={setFoldPanel}
                  pagesCount={pagesCount}
                  onPageMode={setPageMode}
                  />
              )}

              {leftTab === "answers" && (
                <div className="pt-1">
                  <AnswerKeyPanel
                    config={config}
                    answers={answerKey}
                    onChange={setAnswerKey}
                    onOpenWorkspace={() => setAnswerKeyModalOpen(true)}
                  />
                </div>
              )}
            </div>
          </aside>
        )}

        {/* ── CANVAS CENTER ── */}
        <main className="relative flex min-h-0 flex-1 flex-col overflow-hidden bg-[#e8e8ed]">
          <ProblemsStrip problems={problems} />
          <div className="relative flex min-h-0 flex-1 flex-col">
          {!viewOnly && hasSelection ? (
            <FloatingToolbar
              label={isGroup ? `${groupFields.length} element` : selectedLabel ?? "Seçim"}
              count={isGroup ? groupFields.length : 1}
              onDuplicate={isGroup || selectedField || selectedOpenBlock || selectedInfoBox ? duplicateSelection : undefined}
              onRemove={isGroup || selectedField || selectedOpenBlock || selectedInfoBox ? removeSelection : undefined}
              onAlign={isGroup ? alignGroup : undefined}
              pageMove={
                !foldActive && (selectedOpenBlock || selectedInfoBox)
                  ? {
                      pages: pagesCount,
                      current: Math.max(1, Number((selectedOpenBlock ?? selectedInfoBox)?.page) || 1) >= 2 ? 2 : 1,
                      onMove: (p) => {
                        if (p === 2 && pagesCount === 1) setPageMode("two");
                        moveItemToPage(p);
                      },
                    }
                  : undefined
              }
              onResetPosition={
                selectedMcqSection && selectedMcqSectionIndex != null
                  ? () => {
                      const list = [...resolveMcqSections(sectionsViewConfig)];
                      const { top_mm: _t, left_mm: _l, ...rest } = list[selectedMcqSectionIndex];
                      list[selectedMcqSectionIndex] = rest;
                      applyMcqSections(list);
                    }
                  : undefined
              }
            />
          ) : null}
          <div
            ref={viewport.containerRef}
            {...viewport.containerHandlers}
            className={`min-h-0 flex-1 overflow-auto overscroll-contain px-4 pb-3 pt-3 ${
              viewport.panning ? "cursor-grabbing select-none" : viewport.spaceDown ? "cursor-grab" : ""
            }`}
          >
            {!examReady && (
              <div className="mx-auto mb-4 max-w-xl rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-[12px] text-amber-950">
                <p className="font-semibold">İmtahan (önizləmə / PDF üçün)</p>
                <p className="mt-1 text-amber-900">
                  Dizaynı indi redaktə edə bilərsiniz. Canlı önizləmə, audit və PDF üçün imtahan seçin — sual sayı həmin imtahandan götürülür.
                </p>
                <select
                  className="mt-2 w-full rounded-lg border border-amber-200 bg-white px-3 py-2 text-[13px]"
                  value={examId ?? ""}
                  onChange={(e) => {
                    const n = Number(e.target.value);
                    selectExam(Number.isFinite(n) && n > 0 ? n : null);
                  }}
                >
                  <option value="">— İmtahan seçin —</option>
                  {(examsPickerQuery.data ?? []).map((ex) => (
                    <option key={ex.id} value={ex.id}>
                      №{ex.id} — {ex.title}
                    </option>
                  ))}
                </select>
              </div>
            )}
            <FreeformCanvas
              sheetConfig={config}
              sheetUuidPreview={result?.sheet_uuid}
              fields={layoutFields}
              mcq={mcqGrid}
              showSecondPage={twoPageLayout && !isA3DuplexFold(config)}
              selectedFieldId={selectedFieldId}
              selectedIds={groupIds}
              onGroupSelect={handleGroupSelect}
              snapGridMm={snapGridMm}
              hiddenIds={hiddenIds}
              lockedIds={lockedIds}
              onFieldsChange={setLayoutFields}
              onMcqChange={setMcqGrid}
              onMcqSectionsChange={applyMcqSections}
              onOpenBlocksChange={(blocks: OpenBlock[]) =>
                setConfig((prev) => ({ ...prev, open_blocks: blocks }))
              }
              onInfoBoxesChange={(boxes) => setConfig((prev) => ({ ...prev, info_boxes: boxes }))}
              onSelectField={handleSelectField}
              readOnly={viewOnly}
              zoom={canvasZoom}
              foldPanel={foldPanel}
              onFoldPanelChange={setFoldPanel}
            />

            {result && (
              <div className="mx-auto mt-3 max-w-lg rounded-xl border border-emerald-200 bg-white px-3 py-2 shadow-sm">
                <p className="text-[12px] font-semibold text-emerald-800">✓ PDF hazır!</p>
                <p className="mt-0.5 font-mono text-[10px] text-slate-400">{result.sheet_uuid}</p>
              </div>
            )}
          </div>
          </div>

          <footer className="shrink-0 border-t border-slate-200/90 bg-white/95 shadow-[0_-4px_12px_rgba(0,0,0,0.04)] backdrop-blur-md">
            <div className="flex items-center gap-3 px-3 py-1.5">
              <p className="min-w-0 flex-1 truncate text-[11px] text-slate-600">
                {viewOnly ? (
                  "Yalnız baxış"
                ) : layoutFields.length === 0 ? (
                  <>Soldan sahə əlavə edin və ya <strong className="font-medium text-slate-800">DİM şablonu</strong> seçin.</>
                ) : (
                  <>
                    <strong className="font-semibold text-slate-800">{layoutFields.length}</strong> sahə
                    {selectedLabel ? (
                      <>
                        {" · "}
                        <span style={{ color: "#9b1257" }}>{isGroup ? `${groupFields.length} element seçilib` : selectedLabel}</span>
                      </>
                    ) : null}
                  </>
                )}
                <span className="text-slate-400">
                {" · "}
                {config.question_count} sual
                {twoPageLayout ? " · 2 səhifə" : ""}
                </span>
              </p>
              <ZoomToolbar
                zoom={canvasZoom}
                onZoomChange={(z) => viewport.zoomTo(z)}
                onFitPage={() => viewport.fit("page")}
                onFitWidth={() => viewport.fit("width")}
                onHelp={() => setHelpOpen(true)}
              />
              <div className="flex min-w-0 flex-1 justify-end">
                {!viewOnly ? (
                  <label
                    className="flex items-center gap-1 text-[10px] text-slate-500"
                    title="Sürükləmədə şəbəkəyə yapışma (Alt = müvəqqəti söndür)"
                  >
                    Şəbəkə
                    <select
                      value={snapGridMm}
                      onChange={(e) => setSnapGridMm(Number(e.target.value))}
                      className="rounded-md border border-slate-200 bg-white px-1 py-0.5 text-[10px]"
                    >
                      <option value={0}>Yoxdur</option>
                      <option value={1}>1 mm</option>
                      <option value={2.5}>2.5 mm</option>
                      <option value={5}>5 mm</option>
                    </select>
                  </label>
                ) : null}
              </div>
            </div>
          </footer>
        </main>

        {/* ── RIGHT SIDEBAR ── */}
        {!rightOpen ? (
          <button
            type="button"
            onClick={() => setRightOpen(true)}
            title="Sağ paneli aç ( ] )"
            aria-label="Sağ paneli aç"
            className="flex w-7 shrink-0 items-start justify-center border-l border-slate-200/80 bg-white pt-3 text-[14px] text-slate-500 hover:bg-slate-50 hover:text-slate-800"
          >
            «
          </button>
        ) : (
        <aside className="flex w-[280px] shrink-0 flex-col border-l border-slate-200/80 bg-white">
          {/* Tab bar */}
          <div className="flex shrink-0 items-stretch border-b border-slate-200/60">
            <button
              type="button"
              onClick={() => setRightPanel("preview")}
              className={`${viewOnly ? "w-full" : "flex-1"} py-3 text-[12px] font-semibold transition ${
                rightPanel === "preview"
                  ? "border-b-2 border-slate-900 text-slate-900"
                  : "text-slate-500 hover:text-slate-700"
              }`}
            >
              Önizləmə
            </button>
            {!viewOnly ? (
              <button
                type="button"
                onClick={() => setRightPanel("props")}
                className={`flex-1 py-3 text-[12px] font-semibold transition ${
                  rightPanel === "props"
                    ? "border-b-2 border-[#c0176a] text-[#c0176a]"
                    : "text-slate-500 hover:text-slate-700"
                }`}
              >
                {selectedLabel ? (
                  <span className="flex items-center justify-center gap-1.5 px-2">
                    <span className="h-2 w-2 shrink-0 rounded-full bg-[#c0176a]" />
                    <span className="truncate" title={selectedLabel}>
                      Ayarlar: {selectedLabel}
                    </span>
                  </span>
                ) : (
                  "Seçilməyib"
                )}
              </button>
            ) : null}
            <button
              type="button"
              onClick={() => setRightOpen(false)}
              title="Sağ paneli bağla ( ] )"
              aria-label="Sağ paneli bağla"
              className="flex w-7 shrink-0 items-center justify-center text-[14px] text-slate-400 hover:bg-slate-50 hover:text-slate-800"
            >
              »
            </button>
          </div>

          <div className="min-h-0 flex-1 overflow-y-auto">
            {rightPanel === "preview" && (
              <div className="p-3">
                {auditQuery.isFetching && layoutWarnings.length === 0 && (
                  <p className="mb-2 text-[11px] text-slate-400">Layout yoxlanılır…</p>
                )}
                <LiveSheetPreview
                  examId={examId ?? 0}
                  templatePayload={templatePayload}
                  layoutPresetId={presetId}
                  depsKey={previewDepsKey}
                  pageCount={isA3DuplexFold(config) || isA4Duplex(config) || twoPageLayout ? 2 : 1}
                  pageLabels={
                    isA3DuplexFold(config)
                      ? ["Üz 1", "Üz 2"]
                      : isA4Duplex(config) || twoPageLayout
                        ? ["Üz 1 (ön)", "Üz 2 (arxa)"]
                        : undefined
                  }
                  layoutWarnings={layoutWarnings}
                  publishable={layoutPublishable}
                />
              </div>
            )}

            {rightPanel === "props" && isGroup ? (
              <GroupPanel
                fields={groupFields}
                onAlign={alignGroup}
                onDuplicate={duplicateSelection}
                onRemove={removeSelection}
                onSelectOne={(id) => {
                  setGroupIds([]);
                  setSelectedFieldId(id);
                }}
                onClose={() => handleSelectField(null)}
              />
            ) : rightPanel === "props" && mcqGridSelected && showMcqGridLabel ? (
              <McqGridPropertiesPanel
                sheetConfig={config}
                mcqGrid={mcqGrid}
                onConfigChange={setConfig}
                onMcqChange={setMcqGrid}
                onClose={() => handleSelectField(null)}
              />
            ) : rightPanel === "props" && selectedField ? (
              <FieldPropertiesPanel
                field={selectedField}
                sheetConfig={config}
                onUpdate={updateField}
                onRemove={() => removeField(selectedField.blockId)}
                onClose={() => handleSelectField(null)}
              />
            ) : rightPanel === "props" && selectedMcqSection && selectedMcqSectionIndex != null ? (
              <McqSectionPanel
                section={selectedMcqSection}
                index={selectedMcqSectionIndex}
                config={config}
                onChange={(next) => {
                  const list = [...resolveMcqSections(sectionsViewConfig)];
                  list[selectedMcqSectionIndex] = next;
                  applyMcqSections(list);
                  if (selectedMcqSectionIndex === 0 && !isA3DuplexFold(config)) {
                    if (next.top_mm != null && next.left_mm != null) {
                      setMcqGrid({ top_mm: next.top_mm, left_mm: next.left_mm });
                    }
                  }
                }}
                onResetPosition={() => {
                  const list = [...resolveMcqSections(sectionsViewConfig)];
                  const { top_mm: _t, left_mm: _l, ...rest } = list[selectedMcqSectionIndex];
                  list[selectedMcqSectionIndex] = rest;
                  applyMcqSections(list);
                }}
                minTopMm={mcqMinTopMm()}
                onClose={() => handleSelectField(null)}
              />
            ) : rightPanel === "props" && selectedOpenBlock && selectedOpenBlockIndex != null ? (
              <OpenBlockPanel
                block={selectedOpenBlock}
                index={selectedOpenBlockIndex}
                foldMode={isA3DuplexFold(config)}
                onChange={(next) =>
                  setConfig((prev) => {
                    const blocks = [...(prev.open_blocks ?? [])];
                    blocks[selectedOpenBlockIndex] = next;
                    return { ...prev, open_blocks: blocks };
                  })
                }
                onRemove={() => {
                  setConfig((prev) => ({
                    ...prev,
                    open_blocks: (prev.open_blocks ?? []).filter((_, i) => i !== selectedOpenBlockIndex),
                  }));
                  handleSelectField(null);
                  showUndoToast("Açıq blok silindi");
                }}
                onClose={() => handleSelectField(null)}
              />
            ) : rightPanel === "props" && selectedInfoBox && selectedInfoBoxIndex != null ? (
              <InfoBoxPanel
                box={selectedInfoBox}
                index={selectedInfoBoxIndex}
                onChange={(next) =>
                  setConfig((prev) => {
                    const boxes = [...(prev.info_boxes ?? [])];
                    boxes[selectedInfoBoxIndex] = next;
                    return { ...prev, info_boxes: boxes };
                  })
                }
                onRemove={() => {
                  setConfig((prev) => ({
                    ...prev,
                    info_boxes: (prev.info_boxes ?? []).filter((_, i) => i !== selectedInfoBoxIndex),
                  }));
                  handleSelectField(null);
                  showUndoToast("Məlumat qutusu silindi");
                }}
                onClose={() => handleSelectField(null)}
              />
            ) : rightPanel === "props" ? (
              <div className="flex h-full flex-col items-center justify-center gap-3 p-6 text-center">
                <div className="text-4xl">👆</div>
                <p className="text-[14px] font-medium text-slate-600">Kənarda bir sahəyə klikləyin</p>
                <p className="text-[12px] text-slate-400">
                  Şəxsiyyət sahəsi, fənn bloku və ya cavab şəbəkəsi başlığına klikləyin
                </p>
              </div>
            ) : null}
          </div>
        </aside>
        )}
      </div>

      <ShortcutsModal open={helpOpen} onClose={() => setHelpOpen(false)} />
      <AddElementModal
        open={addOpen && !viewOnly}
        onClose={() => setAddOpen(false)}
        groups={addGroups}
        pages={{ count: pagesCount, value: addPage, onChange: setAddPage }}
      />
      <PreviewModal open={previewOpen} onClose={() => setPreviewOpen(false)}>
        <div className="p-2">
          <LiveSheetPreview
            examId={examId ?? 0}
            templatePayload={templatePayload}
            layoutPresetId={presetId}
            depsKey={`${previewDepsKey}-modal`}
            pageCount={isA3DuplexFold(config) || isA4Duplex(config) || twoPageLayout ? 2 : 1}
            pageLabels={
              isA3DuplexFold(config)
                ? ["Üz 1", "Üz 2"]
                : isA4Duplex(config) || twoPageLayout
                  ? ["Üz 1 (ön)", "Üz 2 (arxa)"]
                  : undefined
            }
            layoutWarnings={layoutWarnings}
            publishable={layoutPublishable}
          />
        </div>
      </PreviewModal>

      <PreviewModal
        wide
        title="Cavab açarı"
        open={answerKeyModalOpen}
        onClose={() => setAnswerKeyModalOpen(false)}
      >
        <AnswerKeyWorkspace config={config} answers={answerKey} onChange={setAnswerKey} />
      </PreviewModal>

      {toast && (
        <div
          className={`fixed bottom-6 left-1/2 z-[100] -translate-x-1/2 rounded-xl px-4 py-2.5 text-[13px] font-medium shadow-lg ${
            toast.kind === "ok" ? "bg-emerald-700 text-white" : "bg-red-700 text-white"
          }`}
          role="status"
        >
          <span>{toast.text}</span>
          {toast.onAction ? (
            <button
              type="button"
              onClick={toast.onAction}
              className="ml-3 rounded-full bg-white/20 px-2.5 py-0.5 text-[12px] font-semibold hover:bg-white/30"
            >
              {toast.actionLabel ?? "Geri qaytar"}
            </button>
          ) : null}
        </div>
      )}
    </div>
  );
}
