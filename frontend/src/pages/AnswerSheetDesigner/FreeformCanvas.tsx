import React from "react";
import { DndContext, PointerSensor, useSensor, useSensors, type DragEndEvent, type DragMoveEvent } from "@dnd-kit/core";
import { computeSnap, type Guide, type Rect } from "./snapGuides";
import type { McqSection, SheetConfig } from "./hooks/useSheetConfig";
import type { LayoutField } from "./layoutBlockModel";
import { FIELD_HEADER_BAR_MM, MCQ_GRID_DRAG_ID, mcqSectionDragId, parseMcqSectionDragIndex, applyIdentityMcqBubbleSync, clampFieldPositionAvoidingOverlap, resolveFieldOverlapsMm, estimateBlockHeightMm, estimateBlockWidthMm, minMcqGridTopAnchorMm, type McqGridPos, type McqMatchInfo } from "./layoutBlockModel";
import { type McqRegionBounds, type McqSectionTitleBlock, computeMcqRegionForFreeform, computeMcqRegionSecondPage, contentLeftMm, contentRightMaxMm, identityZoneTopMm, isSectionTitleBlock, mcqSectionsHaveExplicitPages, mcqSectionsUseStacked, paperDimensionsMm, resolveMcqSections, shouldShowMcqGridLabel } from "./mcqLayout";
import { FACE_PANEL_MAP, PANEL_META, foldPanelRange, isA3DuplexFold, panelHasIdentity, panelViewConfig } from "./a3FoldLayout";
import type { InfoBox, OpenBlock } from "./hooks/useSheetConfig";
import { infoBoxDragId, infoBoxSizeMm, openBlockDragId, openBlockSizeMm, parseInfoBoxDragIndex, parseOpenBlockDragIndex } from "./openBlockGeometry";
import { PX_MM, FOOTER_RESERVE_MM, px, dragDeltaToMm, clamp } from "./canvas/geometry";
import { FREE_BLOCK_MIN_X_MM } from "./placementRules";
import { IDENTITY_LEFT_MIN_MM } from "../../constants/sheetLayoutSpec";
import { EMPTY_LIVE, type LiveStore, createLiveStore, LiveStoreContext, GuidesLayer } from "./canvas/liveDrag";
import { PageArtboard } from "./canvas/PageArtboard";
import { DraggableBlock, OpenBlockOverlay, InfoBoxOverlay } from "./canvas/overlays/FieldOverlays";
import { McqGridWysiwyg, DraggableMcqGridHandle, DraggableMcqSectionHandle } from "./canvas/overlays/McqOverlays";
/** MCQ region-dan McqMatchInfo qurur (kanvas → estimasiya köprüsü). */
function mcqMatchInfoFromRegion(region: McqRegionBounds): McqMatchInfo {
  return { bdMcq: region.bubbleDMm, isTower: region.mcqLayout === "towers" };
}


type Props = {
  sheetConfig: SheetConfig;
  /** PDF önizləməsi üçün; boş olanda nümunə mətn */
  sheetUuidPreview?: string | null;
  fields: LayoutField[];
  mcq: McqGridPos;
  showSecondPage?: boolean;
  selectedFieldId: string | null;
  /** Çoxlu seçim (sahə blockId-ləri); ≥2 olanda qrup sayılır */
  selectedIds?: string[];
  /** Çərçivə ilə seçmə nəticəsi */
  onGroupSelect?: (ids: string[], additive: boolean) => void;
  /** Sürükləmədə şəbəkəyə yapışma addımı (mm); 0 = söndürülüb */
  snapGridMm?: number;
  /** Layers: yalnız kanvasda gizlədilən elementlər (PDF-ə təsir etmir) */
  hiddenIds?: string[];
  /** Layers: kilidli elementlər seçilə bilər, amma sürüşdürülmür */
  lockedIds?: string[];
  onFieldsChange: (next: LayoutField[]) => void;
  onMcqChange: (next: McqGridPos) => void;
  onMcqSectionsChange?: (next: McqSection[]) => void;
  /** Açıq sual bloklarını paneldə yenilə */
  onOpenBlocksChange?: (next: OpenBlock[]) => void;
  onInfoBoxesChange?: (next: InfoBox[]) => void;
  onSelectField: (id: string | null, additive?: boolean) => void;
  /** Yalnız baxış — sürükləmə və MCQ işarəsini köçürmə söndürülür */
  readOnly?: boolean;
  zoom: number;
  /** A3 qatlanan: aktiv panel (1–4) */
  foldPanel?: number;
  onFoldPanelChange?: (panel: number) => void;
};

function FoldFaceSchematic({
  face,
  activePanel,
  onSelectPanel,
}: {
  face: 1 | 2;
  activePanel: number;
  onSelectPanel: (p: number) => void;
}) {
  const [left, right] = FACE_PANEL_MAP[face];
  return (
    <div className="mx-auto flex max-w-xl items-stretch gap-0 overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
      {([left, right] as const).map((p, i) => {
        const meta = PANEL_META[p];
        const active = p === activePanel;
        return (
          <button
            key={p}
            type="button"
            onClick={() => onSelectPanel(p)}
            className={`relative flex min-h-[72px] flex-1 flex-col items-center justify-center gap-0.5 px-3 py-3 text-center transition ${
              active ? "bg-[#e0f5e6] text-[#005e36]" : "bg-slate-50 text-slate-600 hover:bg-slate-100"
            } ${i === 0 ? "border-r border-dashed border-[#006b3d88]" : ""}`}
          >
            <span className="text-[11px] font-bold tracking-wide">{meta.short}</span>
            <span className="text-[10px] leading-tight opacity-80">{meta.side} panel</span>
            {active ? (
              <span className="mt-1 rounded-full bg-[#006b3d] px-2 py-0.5 text-[9px] font-semibold text-white">
                redaktə
              </span>
            ) : null}
          </button>
        );
      })}
    </div>
  );
}

export default function FreeformCanvas({
  sheetConfig,
  sheetUuidPreview = null,
  fields,
  mcq,
  showSecondPage = false,
  selectedFieldId,
  selectedIds,
  onGroupSelect,
  snapGridMm = 0,
  hiddenIds,
  lockedIds,
  onFieldsChange,
  onMcqChange,
  onMcqSectionsChange,
  onOpenBlocksChange,
  onInfoBoxesChange,
  onSelectField,
  readOnly = false,
  zoom,
  foldPanel: foldPanelProp,
  onFoldPanelChange,
}: Props) {
  const sensors = useSensors(useSensor(PointerSensor, { activationConstraint: { distance: 4 } }));

  const foldMode = isA3DuplexFold(sheetConfig);
  const [foldPanelLocal, setFoldPanelLocal] = React.useState(1);
  const foldPanel = foldPanelProp ?? foldPanelLocal;
  const setFoldPanel = (p: number) => {
    setFoldPanelLocal(p);
    onFoldPanelChange?.(p);
  };
  const [foldFace, setFoldFace] = React.useState<1 | 2>(1);

  React.useEffect(() => {
    if (!foldMode) return;
    const meta = PANEL_META[foldPanel];
    if (meta) setFoldFace(meta.face);
  }, [foldMode, foldPanel]);

  const viewConfig = React.useMemo(
    () => (foldMode ? panelViewConfig(sheetConfig, foldPanel) : sheetConfig),
    [foldMode, sheetConfig, foldPanel],
  );

  const showIdentity = !foldMode || panelHasIdentity(sheetConfig, foldPanel);
  const canvasFields = showIdentity ? fields : [];

  const { w: PAGE_W_MM, h: PAGE_H_MM } = paperDimensionsMm(viewConfig.paper_size);
  const showMcqGridLabel = shouldShowMcqGridLabel(viewConfig);
  const useSecondPage = showSecondPage && !foldMode;
  // Açıq-aşkar iki üzlü kart (two_page_layout=true): hər səhifənin öz məzmunu var,
  // "2-ci səhifədə qeyd edin" kimi izahat mətnləri üst-üstə düşməsin.
  const explicitFaces = useSecondPage && viewConfig.two_page_layout === true;
  // Standart olaraq izahat çəkilmir (kart yorucu olmasın); yalnız two_page_hide_hint === false olanda.
  const hideFaceHints = explicitFaces || viewConfig.two_page_hide_hint !== false;

  const mcqRegion = React.useMemo(
    () => computeMcqRegionForFreeform(viewConfig, canvasFields, mcq.top_mm, mcq.left_mm),
    [viewConfig, canvasFields, mcq.top_mm, mcq.left_mm],
  );

  const p2Region = React.useMemo(() => computeMcqRegionSecondPage(viewConfig), [viewConfig]);

  const activeMcqRegion = useSecondPage ? p2Region : mcqRegion;
  const hasExplicitSectionPages = useSecondPage && mcqSectionsHaveExplicitPages(viewConfig);

  const p1SectionTitleBlocks = mcqSectionsUseStacked(viewConfig)
    ? mcqRegion.blocks.filter(isSectionTitleBlock)
    : [];
  const p2SectionTitleBlocks = mcqSectionsUseStacked(viewConfig)
    ? p2Region.blocks.filter(isSectionTitleBlock)
    : [];
  const sectionTitleBlocks = hasExplicitSectionPages
    ? [...p1SectionTitleBlocks, ...p2SectionTitleBlocks]
    : useSecondPage
      ? p2SectionTitleBlocks
      : p1SectionTitleBlocks;
  const hideSectionTitles = sectionTitleBlocks.length > 0 && !readOnly;

  const minMcqTopMm = React.useMemo(() => {
    const mcqMatch = mcqMatchInfoFromRegion(activeMcqRegion);
    const labelHeadroom = shouldShowMcqGridLabel(viewConfig) ? FIELD_HEADER_BAR_MM : 0;
    return minMcqGridTopAnchorMm(canvasFields, viewConfig, mcqMatch, labelHeadroom);
  }, [canvasFields, viewConfig, activeMcqRegion]);

  const wysiwygCfg = React.useMemo(
    () => applyIdentityMcqBubbleSync(viewConfig, mcqMatchInfoFromRegion(activeMcqRegion)),
    [viewConfig, activeMcqRegion],
  );

  // Variant sayı / avto-sığdır / sual sayı dəyişəndə balon ölçüsü dəyişir → sahələr bir-birinin
  // içinə düşməsin deyə üst-üstə düşənləri aşağı itələ.
  const reflowGuard = React.useRef<{ cfg: unknown; n: number }>({ cfg: null, n: 0 });
  React.useEffect(() => {
    if (readOnly || foldMode || !fields.length) return;
    if (reflowGuard.current.cfg !== viewConfig) reflowGuard.current = { cfg: viewConfig, n: 0 };
    // Sonsuz dövrə qarşı: eyni konfiqurasiya üçün ən çox 3 avtomatik düzəliş
    if (reflowGuard.current.n >= 3) return;
    const resolved = resolveFieldOverlapsMm(
      fields,
      viewConfig,
      mcqMatchInfoFromRegion(activeMcqRegion),
      PAGE_H_MM - FOOTER_RESERVE_MM,
    );
    if (resolved !== fields) {
      reflowGuard.current.n += 1;
      onFieldsChange(resolved);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [readOnly, foldMode, fields, viewConfig, activeMcqRegion]);

  const panelOpenBlocks = React.useMemo(() => {
    const all = sheetConfig.open_blocks ?? [];
    if (!foldMode) return all.map((b, index) => ({ b, index }));
    return all
      .map((b, index) => ({ b, index }))
      .filter(({ b }) => (b.panel ?? 1) === foldPanel);
  }, [foldMode, sheetConfig.open_blocks, foldPanel]);

  /** Səhifəyə görə açıq bloklar (iki üzlü kartda hər blok öz səhifəsində). */
  const hiddenSet = React.useMemo(() => new Set(hiddenIds ?? []), [hiddenIds]);
  const lockedSet = React.useMemo(() => new Set(lockedIds ?? []), [lockedIds]);
  const blocksForPage = (page: 1 | 2) =>
    panelOpenBlocks.filter(
      ({ b, index }) =>
        (!useSecondPage || Math.max(1, Number(b.page) || 1) === page) && !hiddenSet.has(openBlockDragId(b, index)),
    );
  const infoBoxesForPage = (page: 1 | 2) =>
    (sheetConfig.info_boxes ?? [])
      .map((ib, index) => ({ ib, index }))
      .filter(
        ({ ib, index }) =>
          (!useSecondPage || Math.max(1, Number(ib.page) || 1) === page) && !hiddenSet.has(infoBoxDragId(index)),
      );

  const otherPanelOpenCount = React.useMemo(() => {
    if (!foldMode) return 0;
    return (sheetConfig.open_blocks ?? []).filter((b) => (b.panel ?? 1) !== foldPanel).length;
  }, [foldMode, sheetConfig.open_blocks, foldPanel]);

  const panelRange = foldMode ? foldPanelRange(sheetConfig, foldPanel) : null;
  const panelMeta = foldMode ? PANEL_META[foldPanel] : null;

  const scale = zoom / 100;

  /**
   * 2-ci səhifədə (yalnız cavab şəbəkəsi) şəxsiyyət sahələri yoxdur — yuxarı hədd səhifənin öz
   * yuxarısıdır. Əvvəl 1-ci səhifənin «sahələrin altı» həddi tətbiq olunurdu: hədd səhifə hündürlüyündən
   * böyük olanda suallar yuxarı çəkiləndə birbaşa səhifənin sonuna atılırdı.
   */
  const activeMinTopMm = useSecondPage ? identityZoneTopMm() + 8 : minMcqTopMm;

  // ─── Sürükləmə: bir hesablama həm canlı göstəriş, həm də son tətbiq üçün ──────────────
  const liveStoreRef = React.useRef<LiveStore | null>(null);
  if (!liveStoreRef.current) liveStoreRef.current = createLiveStore();
  const liveStore = liveStoreRef.current;

  const altRef = React.useRef(false);
  React.useEffect(() => {
    const down = (e: KeyboardEvent) => {
      if (e.key === "Alt") altRef.current = true;
    };
    const up = (e: KeyboardEvent) => {
      if (e.key === "Alt") altRef.current = false;
    };
    const blur = () => {
      altRef.current = false;
    };
    window.addEventListener("keydown", down);
    window.addEventListener("keyup", up);
    window.addEventListener("blur", blur);
    return () => {
      window.removeEventListener("keydown", down);
      window.removeEventListener("keyup", up);
      window.removeEventListener("blur", blur);
    };
  }, []);

  const groupIds = selectedIds && selectedIds.length > 1 ? selectedIds : [];
  const isSelected = (id: string) => selectedFieldId === id || groupIds.includes(id);
  const mcqMatchNow = mcqMatchInfoFromRegion(activeMcqRegion);
  const mcqPage: 1 | 2 = useSecondPage ? 2 : 1;
  const r1 = (n: number) => Math.round(n * 10) / 10;

  const fieldRect = (f: LayoutField): Rect => ({
    x: f.x_mm,
    y: f.y_mm,
    w: estimateBlockWidthMm(f, wysiwygCfg, mcqMatchNow),
    h: estimateBlockHeightMm(f, wysiwygCfg, mcqMatchNow),
  });
  const pageOfOpen = (b: OpenBlock): 1 | 2 =>
    useSecondPage && Math.max(1, Number(b.page) || 1) === 2 ? 2 : 1;
  const pageOfInfo = (ib: InfoBox): 1 | 2 =>
    useSecondPage && Math.max(1, Number(ib.page) || 1) === 2 ? 2 : 1;

  /** Yapışma hədəfləri: eyni səhifədəki digər elementlər + cavab şəbəkəsi bölgəsi. */
  const snapTargets = (page: 1 | 2, excludeFieldIds: Set<string>, excludeId: string): Rect[] => {
    const rects: Rect[] = [];
    if (page === 1) {
      for (const f of canvasFields) if (!excludeFieldIds.has(f.blockId)) rects.push(fieldRect(f));
    }
    for (const { b, index } of panelOpenBlocks) {
      if (openBlockDragId(b, index) === excludeId || pageOfOpen(b) !== page) continue;
      const { w, h } = openBlockSizeMm(b);
      rects.push({ x: b.x_mm, y: b.y_mm, w, h });
    }
    (sheetConfig.info_boxes ?? []).forEach((ib, index) => {
      if (infoBoxDragId(index) === excludeId || pageOfInfo(ib) !== page) return;
      const { w, h } = infoBoxSizeMm(ib);
      rects.push({ x: ib.x_mm, y: ib.y_mm, w, h });
    });
    if (mcqPage === page && activeMcqRegion.widthMm > 0 && activeMcqRegion.heightMm > 0) {
      rects.push({
        x: activeMcqRegion.leftMm,
        y: activeMcqRegion.topMm,
        w: activeMcqRegion.widthMm,
        h: activeMcqRegion.heightMm,
      });
    }
    return rects;
  };

  type ResolvedDrag = {
    dx: number;
    dy: number;
    guides: Guide[];
    groupIds: string[];
    label: { text: string; xMm: number; yMm: number; page: 1 | 2 };
    commit: () => void;
  };

  const resolveDrag = (activeId: string, rawDx: number, rawDy: number): ResolvedDrag | null => {
    const snapOn = !altRef.current;
    const thr = 6 / (PX_MM * Math.max(scale, 0.01));
    const grid = snapOn ? (snapGridMm ?? 0) : 0;
    const pageInfo = {
      pageW: PAGE_W_MM,
      pageH: PAGE_H_MM,
      // Şəxsiyyət sahələri 19 mm-ə, digər bloklar 14 mm-ə yapışır (yoxsa 14–19 arası «tutulurdu»).
      marginLeft: fields.some((f) => f.blockId === activeId) ? IDENTITY_LEFT_MIN_MM : FREE_BLOCK_MIN_X_MM,
      marginRight: contentRightMaxMm(PAGE_W_MM),
    };
    const label = (x: number, y: number, page: 1 | 2, prefix = "") => ({
      text: `${prefix}X ${x.toFixed(1)} · Y ${y.toFixed(1)} mm`,
      xMm: x,
      yMm: y,
      page,
    });
    /** Yapışmanı tətbiq edir; hədd (clamp) onu pozursa bələdçiləri göstərmir. */
    const snapped = (rect: Rect, page: 1 | 2, excludeFieldIds: Set<string>) =>
      snapOn || grid > 0
        ? computeSnap(rect, snapOn ? snapTargets(page, excludeFieldIds, activeId) : [], pageInfo, snapOn ? thr : 0, grid)
        : { dx: 0, dy: 0, guides: [] as Guide[] };

    // 1) Fənn bölməsi
    const secIdx = parseMcqSectionDragIndex(activeId);
    if (secIdx !== null && onMcqSectionsChange) {
      const sections = [...resolveMcqSections(viewConfig)];
      const sec = sections[secIdx];
      if (!sec) return null;
      const titleBlock = activeMcqRegion.blocks.find(
        (b): b is McqSectionTitleBlock => isSectionTitleBlock(b) && b.section_index === secIdx,
      );
      // Handle ekranda max(y, min) ilə çəkilir — sürüşdürmə də eyni başlanğıcdan hesablansın.
      const curTop = Math.max(
        activeMinTopMm,
        sec.top_mm ?? titleBlock?.y_mm ?? (secIdx === 0 ? mcq.top_mm : activeMinTopMm),
      );
      const curLeft = sec.left_mm ?? titleBlock?.left_mm ?? mcq.left_mm;
      const newTop = clamp(curTop + rawDy, activeMinTopMm, PAGE_H_MM - FOOTER_RESERVE_MM - 20);
      const newLeft = clamp(curLeft + rawDx, FREE_BLOCK_MIN_X_MM, PAGE_W_MM - 40);
      return {
        dx: newLeft - curLeft,
        dy: newTop - curTop,
        guides: [],
        groupIds: [],
        label: label(newLeft, newTop, mcqPage),
        commit: () => {
          sections[secIdx] = { ...sec, top_mm: newTop, left_mm: newLeft };
          onMcqSectionsChange(sections);
          // A3 qatlanan kartda panel bölmələri fold_panels-də saxlanır; ümumi mcq_grid-ə toxunma.
          if (secIdx === 0 && !foldMode) onMcqChange({ top_mm: newTop, left_mm: newLeft });
        },
      };
    }

    // 2) Cavab şəbəkəsi
    if (activeId === MCQ_GRID_DRAG_ID) {
      const curTop = Math.max(activeMinTopMm, mcq.top_mm);
      const newLeft = clamp(mcq.left_mm + rawDx, FREE_BLOCK_MIN_X_MM, PAGE_W_MM - 40);
      const newTop = clamp(curTop + rawDy, activeMinTopMm, PAGE_H_MM - FOOTER_RESERVE_MM - 40);
      return {
        dx: newLeft - mcq.left_mm,
        dy: newTop - curTop,
        guides: [],
        groupIds: [],
        label: label(newLeft, newTop, mcqPage),
        commit: () => onMcqChange({ left_mm: newLeft, top_mm: newTop }),
      };
    }

    // 3) Məlumat qutusu
    const infoIdx = parseInfoBoxDragIndex(activeId);
    if (infoIdx != null && onInfoBoxesChange) {
      const boxes = [...(sheetConfig.info_boxes ?? [])];
      const ib = boxes[infoIdx];
      if (!ib) return null;
      const { w, h } = infoBoxSizeMm(ib);
      const page = pageOfInfo(ib);
      const sn = snapped({ x: ib.x_mm + rawDx, y: ib.y_mm + rawDy, w, h }, page, new Set());
      const wantX = ib.x_mm + rawDx + sn.dx;
      const wantY = ib.y_mm + rawDy + sn.dy;
      const newX = clamp(wantX, FREE_BLOCK_MIN_X_MM, Math.max(FREE_BLOCK_MIN_X_MM, PAGE_W_MM - w - 4));
      const newY = clamp(
        wantY,
        identityZoneTopMm() + 2,
        Math.max(identityZoneTopMm() + 2, PAGE_H_MM - FOOTER_RESERVE_MM - h),
      );
      const keep = Math.abs(newX - wantX) < 0.05 && Math.abs(newY - wantY) < 0.05;
      return {
        dx: newX - ib.x_mm,
        dy: newY - ib.y_mm,
        guides: keep ? sn.guides : [],
        groupIds: [],
        label: label(newX, newY, page),
        commit: () => {
          boxes[infoIdx] = { ...ib, x_mm: r1(newX), y_mm: r1(newY) };
          onInfoBoxesChange(boxes);
        },
      };
    }

    // 4) Açıq sual bloku
    const openIdx = parseOpenBlockDragIndex(activeId);
    if (openIdx != null && onOpenBlocksChange) {
      const blocks = [...(sheetConfig.open_blocks ?? [])];
      const b = blocks[openIdx];
      if (!b) return null;
      const { w, h } = openBlockSizeMm(b);
      const page = pageOfOpen(b);
      const sn = snapped({ x: b.x_mm + rawDx, y: b.y_mm + rawDy, w, h }, page, new Set());
      const wantX = b.x_mm + rawDx + sn.dx;
      const wantY = b.y_mm + rawDy + sn.dy;
      const newX = clamp(wantX, FREE_BLOCK_MIN_X_MM, Math.max(FREE_BLOCK_MIN_X_MM, PAGE_W_MM - w - 4));
      const newY = clamp(
        wantY,
        identityZoneTopMm() + 2,
        Math.max(identityZoneTopMm() + 2, PAGE_H_MM - FOOTER_RESERVE_MM - h),
      );
      const keep = Math.abs(newX - wantX) < 0.05 && Math.abs(newY - wantY) < 0.05;
      return {
        dx: newX - b.x_mm,
        dy: newY - b.y_mm,
        guides: keep ? sn.guides : [],
        groupIds: [],
        label: label(newX, newY, page),
        commit: () => {
          blocks[openIdx] = {
            ...b,
            x_mm: r1(newX),
            y_mm: r1(newY),
            panel: foldMode ? foldPanel : (b.panel ?? 1),
          };
          onOpenBlocksChange(blocks);
        },
      };
    }

    // 5) Şəxsiyyət sahəsi / sahə qrupu
    const dragged = fields.find((f) => f.blockId === activeId);
    if (!dragged) return null;
    const ids = groupIds.includes(activeId) ? groupIds : [activeId];
    const members = fields.filter((f) => ids.includes(f.blockId));
    const rects = members.map(fieldRect);
    const ux0 = Math.min(...rects.map((r) => r.x));
    const uy0 = Math.min(...rects.map((r) => r.y));
    const ux1 = Math.max(...rects.map((r) => r.x + r.w));
    const uy1 = Math.max(...rects.map((r) => r.y + r.h));
    const sn = snapped(
      { x: ux0 + rawDx, y: uy0 + rawDy, w: ux1 - ux0, h: uy1 - uy0 },
      1,
      new Set(ids),
    );
    const minX = IDENTITY_LEFT_MIN_MM;
    const maxX = contentRightMaxMm(PAGE_W_MM);
    const minY = identityZoneTopMm() + 2;
    const maxY = PAGE_H_MM - FOOTER_RESERVE_MM;
    const wantDx = rawDx + sn.dx;
    const wantDy = rawDy + sn.dy;
    let dx = clamp(
      wantDx,
      Math.max(...rects.map((r) => minX - r.x)),
      Math.min(...rects.map((r) => maxX - (r.x + r.w))),
    );
    let dy = clamp(
      wantDy,
      Math.max(...rects.map((r) => minY - r.y)),
      Math.min(...rects.map((r) => maxY - (r.y + r.h))),
    );
    let positions: Map<string, { x: number; y: number }>;
    if (members.length === 1) {
      const pos = clampFieldPositionAvoidingOverlap(
        dragged,
        dragged.x_mm + dx,
        dragged.y_mm + dy,
        fields.filter((f) => f.blockId !== activeId),
        wysiwygCfg,
        mcqMatchNow,
      );
      dx = pos.x_mm - dragged.x_mm;
      dy = pos.y_mm - dragged.y_mm;
      positions = new Map([[activeId, { x: pos.x_mm, y: pos.y_mm }]]);
    } else {
      positions = new Map(members.map((f) => [f.blockId, { x: r1(f.x_mm + dx), y: r1(f.y_mm + dy) }]));
    }
    const keep = Math.abs(dx - wantDx) < 0.05 && Math.abs(dy - wantDy) < 0.05;
    return {
      dx,
      dy,
      guides: keep ? sn.guides : [],
      groupIds: members.length > 1 ? ids : [],
      label: label(
        ux0 + dx,
        uy0 + dy,
        1,
        members.length > 1 ? `${members.length} element · ` : "",
      ),
      commit: () =>
        onFieldsChange(
          fields.map((f) => {
            const p = positions.get(f.blockId);
            return p ? { ...f, x_mm: p.x, y_mm: p.y } : f;
          }),
        ),
    };
  };

  const pushLive = (activeId: string, rawDx: number, rawDy: number) => {
    const r = resolveDrag(activeId, rawDx, rawDy);
    if (!r) return;
    liveStore.set({
      activeId,
      dxMm: r.dx,
      dyMm: r.dy,
      groupIds: r.groupIds,
      guides: r.guides,
      label: r.label,
    });
  };

  type Box = { left: number; top: number; width: number; height: number };

  /** Sürüklənən açıq blok / qutu başqa səhifənin üzərindədirsə — həmin səhifənin hədəfi. */
  const crossPageTarget = (activeId: string, translated: Box | null | undefined) => {
    if (!useSecondPage || foldMode || readOnly || !translated) return null;
    const openIdx = parseOpenBlockDragIndex(activeId);
    const infoIdx = parseInfoBoxDragIndex(activeId);
    let from: 1 | 2;
    if (openIdx != null) {
      const b = (sheetConfig.open_blocks ?? [])[openIdx];
      if (!b) return null;
      from = pageOfOpen(b);
    } else if (infoIdx != null) {
      const ib = (sheetConfig.info_boxes ?? [])[infoIdx];
      if (!ib) return null;
      from = pageOfInfo(ib);
    } else {
      return null;
    }
    const cx = translated.left + translated.width / 2;
    const cy = translated.top + translated.height / 2;
    const roots = document.querySelectorAll<HTMLElement>("[data-page-artboard]");
    for (const el of Array.from(roots)) {
      const rc = el.getBoundingClientRect();
      const page = Number(el.dataset.pageArtboard) === 2 ? 2 : 1;
      if (cx >= rc.left && cx <= rc.right && cy >= rc.top && cy <= rc.bottom && page !== from) {
        return { el, rc, page: page as 1 | 2, openIdx, infoIdx };
      }
    }
    return null;
  };

  const clearDropHighlight = () => {
    document.querySelectorAll<HTMLElement>("[data-page-artboard]").forEach((el) => {
      el.style.outline = "";
      el.style.outlineOffset = "";
    });
  };

  const onDragStart = (e: { active: { id: string | number } }) => {
    pushLive(String(e.active.id), 0, 0);
  };
  const onDragMove = (e: DragMoveEvent) => {
    pushLive(
      String(e.active.id),
      dragDeltaToMm(e.delta.x, scale),
      dragDeltaToMm(e.delta.y, scale),
    );
    clearDropHighlight();
    const cross = crossPageTarget(String(e.active.id), e.active.rect.current.translated);
    if (cross) {
      cross.el.style.outline = "4px dashed #006b3d";
      cross.el.style.outlineOffset = "-4px";
    }
  };
  const onDragEnd = (e: DragEndEvent) => {
    clearDropHighlight();
    const cross = crossPageTarget(String(e.active.id), e.active.rect.current.translated);
    if (cross) {
      const tr = e.active.rect.current.translated!;
      const k = PX_MM * Math.max(scale, 0.01);
      const rawX = (tr.left - cross.rc.left) / k;
      const rawY = (tr.top - cross.rc.top) / k;
      if (cross.openIdx != null && onOpenBlocksChange) {
        const blocks = [...(sheetConfig.open_blocks ?? [])];
        const b = blocks[cross.openIdx];
        if (b) {
          const { w, h } = openBlockSizeMm(b);
          blocks[cross.openIdx] = {
            ...b,
            page: cross.page,
            x_mm: r1(clamp(rawX, FREE_BLOCK_MIN_X_MM, Math.max(FREE_BLOCK_MIN_X_MM, PAGE_W_MM - w - 4))),
            y_mm: r1(
              clamp(rawY, identityZoneTopMm() + 2, Math.max(identityZoneTopMm() + 2, PAGE_H_MM - FOOTER_RESERVE_MM - h)),
            ),
          };
          onOpenBlocksChange(blocks);
        }
      } else if (cross.infoIdx != null && onInfoBoxesChange) {
        const boxes = [...(sheetConfig.info_boxes ?? [])];
        const ib = boxes[cross.infoIdx];
        if (ib) {
          const { w, h } = infoBoxSizeMm(ib);
          boxes[cross.infoIdx] = {
            ...ib,
            page: cross.page,
            x_mm: r1(clamp(rawX, FREE_BLOCK_MIN_X_MM, Math.max(FREE_BLOCK_MIN_X_MM, PAGE_W_MM - w - 4))),
            y_mm: r1(
              clamp(rawY, identityZoneTopMm() + 2, Math.max(identityZoneTopMm() + 2, PAGE_H_MM - FOOTER_RESERVE_MM - h)),
            ),
          };
          onInfoBoxesChange(boxes);
        }
      }
      liveStore.set(EMPTY_LIVE);
      return;
    }
    const r = resolveDrag(
      String(e.active.id),
      dragDeltaToMm(e.delta.x, scale),
      dragDeltaToMm(e.delta.y, scale),
    );
    r?.commit();
    liveStore.set(EMPTY_LIVE);
  };
  const onDragCancel = () => {
    clearDropHighlight();
    liveStore.set(EMPTY_LIVE);
  };

  const resizeOpenBlock = (index: number, wMm: number, hMm: number) => {
    const blocks = [...(sheetConfig.open_blocks ?? [])];
    const b = blocks[index];
    if (!b || !onOpenBlocksChange) return;
    const boxH = r1(clamp(hMm, 15, Math.max(15, PAGE_H_MM - FOOTER_RESERVE_MM - b.y_mm)));
    const lines = b.kind === "essay" ? Math.max(1, Math.min(40, Math.round((boxH - 8) / 5.5))) : b.max_lines;
    blocks[index] = {
      ...b,
      box_w_mm: r1(clamp(wMm, 20, Math.max(20, PAGE_W_MM - b.x_mm - 4))),
      box_h_mm: boxH,
      ...(b.kind === "essay" ? { max_lines: lines } : {}),
    };
    onOpenBlocksChange(blocks);
  };
  const resizeInfoBox = (index: number, wMm: number) => {
    const boxes = [...(sheetConfig.info_boxes ?? [])];
    const ib = boxes[index];
    if (!ib || !onInfoBoxesChange) return;
    boxes[index] = { ...ib, w_mm: r1(clamp(wMm, 50, Math.max(50, PAGE_W_MM - ib.x_mm - 4))) };
    onInfoBoxesChange(boxes);
  };

  const handleMarqueeEnd = (rect: Rect, additive: boolean) => {
    if (!onGroupSelect) return;
    const hit = canvasFields
      .filter((f) => {
        const r = fieldRect(f);
        return r.x < rect.x + rect.w && r.x + r.w > rect.x && r.y < rect.y + rect.h && r.y + r.h > rect.y;
      })
      .map((f) => f.blockId);
    onGroupSelect(hit, additive);
  };

  const contentW = PAGE_W_MM * PX_MM;
  const pageHpx = PAGE_H_MM * PX_MM;
  const pageCount = useSecondPage ? 2 : 1;
  const PAGE_LABEL_CHROME_PX = 23;
  const CANVAS_TOP_PAD_PX = foldMode ? 8 : 20;
  const PAGE_GAP_PX = 24;
  const foldChromeH = foldMode ? 118 : 0;
  const contentH =
    foldChromeH +
    CANVAS_TOP_PAD_PX +
    pageCount * (pageHpx + PAGE_LABEL_CHROME_PX) +
    (pageCount > 1 ? PAGE_GAP_PX : 0);
  const scaledW = Math.max(contentW, foldMode ? 560 : contentW) * scale;
  const scaledH = contentH * scale;

  const pageLabel = foldMode
    ? `${panelMeta?.short ?? `P${foldPanel}`} · ${panelMeta?.hint ?? ""}`
    : "1-ci Səhifə";

  return (
    <LiveStoreContext.Provider value={liveStore}>
    <DndContext
      sensors={sensors}
      onDragStart={onDragStart}
      onDragMove={onDragMove}
      onDragEnd={onDragEnd}
      onDragCancel={onDragCancel}
    >
      {/*
        w-max + min-w-full: yaxınlaşdıranda kart konteynerdən enli olanda mərkəzləmə sol kənarı
        kəsmir (flex items-center overflow solda əlçatmaz olurdu) — scroll ilə bütün kart görünür.
      */}
      <div className="flex w-max min-w-full flex-col items-center pb-4">
        {foldMode ? (
          <div className="mb-3 w-full max-w-2xl space-y-2 px-2">
            <div className="flex flex-wrap items-center justify-center gap-2">
              <div className="flex rounded-lg bg-slate-200/80 p-0.5 text-[11px] font-semibold">
                {([1, 2] as const).map((f) => (
                  <button
                    key={f}
                    type="button"
                    className={`rounded-md px-3 py-1.5 ${
                      foldFace === f ? "bg-white text-slate-900 shadow-sm" : "text-slate-600"
                    }`}
                    onClick={() => {
                      setFoldFace(f);
                      setFoldPanel(FACE_PANEL_MAP[f][1]);
                    }}
                  >
                    Üz {f}
                  </button>
                ))}
              </div>
              <div className="flex rounded-lg bg-slate-200/80 p-0.5 text-[11px] font-semibold">
                {[1, 2, 3, 4].map((p) => {
                  const rng = foldPanelRange(sheetConfig, p);
                  return (
                    <button
                      key={p}
                      type="button"
                      className={`rounded-md px-2.5 py-1.5 ${
                        foldPanel === p ? "bg-[#006b3d] text-white shadow-sm" : "text-slate-600"
                      }`}
                      onClick={() => setFoldPanel(p)}
                      title={PANEL_META[p]?.hint}
                    >
                      P{p}
                      {rng ? <span className="ml-1 opacity-80">{rng.from_q}–{rng.to_q}</span> : null}
                    </button>
                  );
                })}
              </div>
            </div>
            <FoldFaceSchematic face={foldFace} activePanel={foldPanel} onSelectPanel={setFoldPanel} />
            <p className="text-center text-[11px] text-slate-500">
              Hər panel A4-dür (qatlananda 4 səhifə). Üz sxemində sol/sağ paneli seçib məzmun yerləşdirin.
              {panelRange
                ? ` Bu paneldə suallar: ${panelRange.from_q}–${panelRange.to_q}.`
                : " Bu paneldə MCQ yoxdur."}
              {!showIdentity ? " Şəxsiyyət sahələri P1-dədir." : ""}
              {panelOpenBlocks.length > 0
                ? ` Açıq sual: ${panelOpenBlocks.length} (kanvasda sürükləyin).`
                : ""}
              {otherPanelOpenCount > 0
                ? ` Digər panellərdə ${otherPanelOpenCount} açıq sual — P1–P4 ilə keçin.`
                : ""}
            </p>
          </div>
        ) : null}

        <div className="relative overflow-hidden" style={{ width: contentW * scale, height: (contentH - foldChromeH) * scale }}>
          <div
            style={{
              transform: `scale(${scale})`,
              transformOrigin: "top left",
              width: contentW,
              height: contentH - foldChromeH,
            }}
          >
            <div className="space-y-6" style={{ paddingTop: CANVAS_TOP_PAD_PX }}>
              <PageArtboard
                pageNo={1}
                pageLabel={pageLabel}
                pwMm={PAGE_W_MM}
                phMm={PAGE_H_MM}
                sheetConfig={viewConfig}
                sheetUuidPreview={sheetUuidPreview}
                onBackgroundClick={() => onSelectField(null)}
                scale={scale}
                onMarqueeEnd={readOnly ? undefined : handleMarqueeEnd}
              >
                {!useSecondPage || (hasExplicitSectionPages && mcqRegion.blocks.length > 0) ? (
                  <>
                    <McqGridWysiwyg region={mcqRegion} hideSectionTitles={hideSectionTitles} />
                    {showMcqGridLabel && !hasExplicitSectionPages ? (
                      <DraggableMcqGridHandle
                        mcq={mcq}
                        region={mcqRegion}
                        minTopMm={minMcqTopMm}
                        sheetConfig={viewConfig}
                        pwMm={PAGE_W_MM}
                        selected={selectedFieldId === MCQ_GRID_DRAG_ID}
                        readOnly={readOnly}
                        scale={scale}
                        onSelect={() => onSelectField(MCQ_GRID_DRAG_ID)}
                      />
                    ) : (
                      p1SectionTitleBlocks.map((block) => (
                        <DraggableMcqSectionHandle
                          key={mcqSectionDragId(block.section_index)}
                          block={block}
                          region={mcqRegion}
                          minTopMm={hasExplicitSectionPages ? identityZoneTopMm() + 2 : minMcqTopMm}
                          selected={selectedFieldId === mcqSectionDragId(block.section_index)}
                          readOnly={readOnly}
                          scale={scale}
                          onSelect={() => onSelectField(mcqSectionDragId(block.section_index))}
                        />
                      ))
                    )}
                  </>
                ) : hideFaceHints ? null : (
                  <div
                    className="pointer-events-none absolute left-1/2 -translate-x-1/2 text-center"
                    style={{
                      top: (identityZoneTopMm() + 12) * PX_MM,
                      fontSize: 11,
                      color: "#005e36",
                      maxWidth: "80%",
                    }}
                  >
                    Sual cavablarını 2-ci səhifədə qeyd edin.
                  </div>
                )}
                {canvasFields.filter((f) => !hiddenSet.has(f.blockId)).map((f) => (
                  <DraggableBlock
                    key={f.blockId}
                    locked={lockedSet.has(f.blockId)}
                    field={f}
                    sheetConfig={wysiwygCfg}
                    selected={isSelected(f.blockId)}
                    group={groupIds.length > 1}
                    readOnly={readOnly}
                    scale={scale}
                    onSelect={(additive) => onSelectField(f.blockId, additive)}
                  />
                ))}
                {blocksForPage(1).map(({ b, index }) => (
                  <OpenBlockOverlay
                    key={openBlockDragId(b, index)}
                    locked={lockedSet.has(openBlockDragId(b, index))}
                    block={b}
                    index={index}
                    selected={selectedFieldId === openBlockDragId(b, index)}
                    readOnly={readOnly}
                    scale={scale}
                    onSelect={() => onSelectField(openBlockDragId(b, index))}
                    onResize={resizeOpenBlock}
                  />
                ))}
                {infoBoxesForPage(1).map(({ ib, index }) => (
                  <InfoBoxOverlay
                    key={infoBoxDragId(index)}
                    locked={lockedSet.has(infoBoxDragId(index))}
                    box={ib}
                    index={index}
                    selected={selectedFieldId === infoBoxDragId(index)}
                    readOnly={readOnly}
                    scale={scale}
                    onSelect={() => onSelectField(infoBoxDragId(index))}
                    onResize={resizeInfoBox}
                  />
                ))}
                <GuidesLayer page={1} scale={scale} />
              </PageArtboard>

              {useSecondPage && (
                <PageArtboard
                  pageNo={2}
                  pageLabel={explicitFaces ? "2-ci Səhifə (arxa üz)" : "2-ci Səhifə — yalnız cavab şəbəkəsi"}
                  pwMm={PAGE_W_MM}
                  phMm={PAGE_H_MM}
                  sheetConfig={viewConfig}
                  sheetUuidPreview={sheetUuidPreview}
                >
                  {!hasExplicitSectionPages || p2Region.blocks.length > 0 ? (
                    <>
                      <McqGridWysiwyg region={p2Region} hideSectionTitles={hideSectionTitles} />
                      {showMcqGridLabel && !hasExplicitSectionPages ? (
                        <DraggableMcqGridHandle
                          mcq={mcq}
                          region={p2Region}
                          minTopMm={identityZoneTopMm() + 8}
                          sheetConfig={viewConfig}
                          pwMm={PAGE_W_MM}
                          selected={selectedFieldId === MCQ_GRID_DRAG_ID}
                          readOnly={readOnly}
                          scale={scale}
                          onSelect={() => onSelectField(MCQ_GRID_DRAG_ID)}
                        />
                      ) : (
                        p2SectionTitleBlocks.map((block) => (
                          <DraggableMcqSectionHandle
                            key={`p2-${mcqSectionDragId(block.section_index)}`}
                            block={block}
                            region={p2Region}
                            minTopMm={identityZoneTopMm() + 2}
                            selected={selectedFieldId === mcqSectionDragId(block.section_index)}
                            readOnly={readOnly}
                            scale={scale}
                            onSelect={() => onSelectField(mcqSectionDragId(block.section_index))}
                          />
                        ))
                      )}
                    </>
                  ) : null}
                  {blocksForPage(2).map(({ b, index }) => (
                    <OpenBlockOverlay
                      key={openBlockDragId(b, index)}
                      locked={lockedSet.has(openBlockDragId(b, index))}
                      block={b}
                      index={index}
                      selected={selectedFieldId === openBlockDragId(b, index)}
                      readOnly={readOnly}
                      scale={scale}
                      onSelect={() => onSelectField(openBlockDragId(b, index))}
                      onResize={resizeOpenBlock}
                    />
                  ))}
                  {infoBoxesForPage(2).map(({ ib, index }) => (
                    <InfoBoxOverlay
                      key={infoBoxDragId(index)}
                      locked={lockedSet.has(infoBoxDragId(index))}
                      box={ib}
                      index={index}
                      selected={selectedFieldId === infoBoxDragId(index)}
                      readOnly={readOnly}
                      scale={scale}
                      onSelect={() => onSelectField(infoBoxDragId(index))}
                      onResize={resizeInfoBox}
                    />
                  ))}
                  <GuidesLayer page={2} scale={scale} />
                  {!hideFaceHints ? (
                    <div
                      className="pointer-events-none absolute left-1/2 top-1/2 -translate-x-1/2 -translate-y-1/2 text-center"
                      style={{ fontSize: 11, color: "#94a3b8", maxWidth: "70%" }}
                    >
                      Şəxsiyyət məlumatları 1-ci səhifədə qalır.
                      <br />
                      Bu səhifə yalnız cavab şəbəkəsi üçündür.
                    </div>
                  ) : null}
                </PageArtboard>
              )}
            </div>
          </div>
        </div>
      </div>
    </DndContext>
    </LiveStoreContext.Provider>
  );
}


