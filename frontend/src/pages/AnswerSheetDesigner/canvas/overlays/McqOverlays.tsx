import React from "react";
import { useDraggable } from "@dnd-kit/core";
import type { SheetConfig } from "../../hooks/useSheetConfig";
import { FIELD_HEADER_BAR_MM, MCQ_GRID_DRAG_ID, mcqSectionDragId, type McqGridPos } from "../../layoutBlockModel";
import { type McqRegionBounds, type McqSectionTitleBlock, mcqGridHandleWidthMm, towerNumLabelBoxWidthMm, isSectionTitleBlock, isColumnBlock, isTowerRowBlock, MCQ_SECTION_TITLE_H_MM } from "../../mcqLayout";
import { PX_MM, C_MAG, C_MAG_ST, px } from "../geometry";
import { useDragTransform } from "../liveDrag";
import { type FieldDragHandleBinding, Bubble, HeaderBar } from "../BlockWysiwyg";
import { SelectionTag } from "./FieldOverlays";

/** PDF-dəki kimi tam sual şəbəkəsi — digər sahələr kimi WYSIWYG */
export function McqGridWysiwyg({
  region,
  hideSectionTitles = false,
}: {
  region: McqRegionBounds;
  hideSectionTitles?: boolean;
}) {
  if (!region.blocks.length) {
    return (
      <div
        className="pointer-events-none absolute z-[5] flex items-center justify-center rounded border border-dashed border-amber-400/50 bg-amber-50/40 text-[9px] text-amber-900"
        style={{
          left: region.leftMm * PX_MM,
          top: region.gtMm * PX_MM,
          width: Math.max(40, region.widthMm) * PX_MM,
          height: 24,
        }}
      >
        Sual şəbəkəsi — parametrləri yoxlayın
      </div>
    );
  }

  const bd = region.bubbleDMm;
  const vg = region.vgapMm;
  const hg = region.hgapMm;
  const qnw = region.qNumWMm;
  const gtp = region.gridTopPadMm;
  const opts = "ABCDE".slice(0, region.optionsPerQuestion).split("");

  if (region.mcqLayout === "towers") {
    return (
      <>
        {region.blocks.map((b, idx) => {
          if (isSectionTitleBlock(b)) {
            if (hideSectionTitles) return null;
            return (
              <div
                key={`sec-${idx}-${b.title}`}
                className="pointer-events-none absolute z-[7] flex items-center overflow-hidden"
                style={{
                  left: b.left_mm * PX_MM,
                  top: b.y_mm * PX_MM,
                  width: b.width_mm * PX_MM,
                  height: MCQ_SECTION_TITLE_H_MM * PX_MM,
                  background: C_MAG,
                  borderRadius: "2px 2px 0 0",
                  padding: `0 ${px(2)}`,
                }}
              >
                <span style={{ color: "#fff", fontSize: px(2.6), fontWeight: 600 }}>{b.title}</span>
              </div>
            );
          }
          if (!isTowerRowBlock(b)) return null;
          const rowH = b.num_cell_mm + b.pad_below_num + (opts.length - 1) * b.opt_vgap + b.bd;
          const bandW = b.qs.length * b.strip_pitch_mm;
          return (
            <div
              key={`mcq-tower-${b.qs[0]}-${b.qs[b.qs.length - 1]}`}
              className="pointer-events-none absolute z-[6] overflow-hidden"
              style={{
                left: b.row_left_mm * PX_MM,
                top: b.row_y0_mm * PX_MM,
                width: bandW * PX_MM,
                height: rowH * PX_MM,
                // content-box: kənar xətti daxili hündürlüyü yemir → 5-ci variant balonu kəsilmir
                boxSizing: "content-box",
                border: `0.45px solid ${C_MAG_ST}55`,
                borderRadius: 2,
                background: "transparent",
              }}
            >
              {b.qs.map((qnum, j) => {
                const ncPx = b.num_cell_mm * PX_MM;
                const spPx = b.strip_pitch_mm * PX_MM;
                const nwMm = b.num_label_w_mm ?? towerNumLabelBoxWidthMm(b.strip_pitch_mm, b.num_cell_mm);
                const nwPx = nwMm * PX_MM;
                const colBg =
                  (qnum - 1) % 2 === 0 ? "rgba(253, 240, 246, 0.78)" : "rgba(255, 250, 252, 0.98)";
                return (
                  <div
                    key={qnum}
                    style={{
                      position: "absolute",
                      left: j * spPx,
                      top: 0,
                      width: spPx,
                      height: "100%",
                      display: "flex",
                      flexDirection: "column",
                      alignItems: "center",
                      background: colBg,
                    }}
                  >
                    <div
                      style={{
                        width: nwPx,
                        height: ncPx,
                        boxSizing: "border-box",
                        border: `0.4px solid ${C_MAG_ST}88`,
                        background: "#fff",
                        display: "flex",
                        alignItems: "center",
                        justifyContent: "center",
                        fontSize: Math.max(6, Math.min(ncPx * 0.38, nwPx * 0.22)),
                        fontWeight: 700,
                        color: "#1e293b",
                      }}
                    >
                      {qnum}
                    </div>
                    <div style={{ height: b.pad_below_num * PX_MM, flexShrink: 0 }} />
                    {opts.map((lab, i) => (
                      <React.Fragment key={lab}>
                        {i > 0 ? (
                          <div style={{ height: Math.max(0, (b.opt_vgap - b.bd) * PX_MM), flexShrink: 0 }} />
                        ) : null}
                        <Bubble dMm={b.bd} label={lab} fsPx={px(b.bd) * 0.38} />
                      </React.Fragment>
                    ))}
                  </div>
                );
              })}
            </div>
          );
        })}
      </>
    );
  }

  return (
    <>
      {region.blocks.map((b, idx) => {
        if (isSectionTitleBlock(b)) {
          if (hideSectionTitles) return null;
          return (
            <div
              key={`sec-col-${idx}`}
              className="pointer-events-none absolute z-[7] flex items-center overflow-hidden"
              style={{
                left: b.left_mm * PX_MM,
                top: b.y_mm * PX_MM,
                width: b.width_mm * PX_MM,
                height: MCQ_SECTION_TITLE_H_MM * PX_MM,
                background: C_MAG,
                borderRadius: "2px 2px 0 0",
                padding: `0 ${px(2)}`,
              }}
            >
              <span style={{ color: "#fff", fontSize: px(2.6), fontWeight: 600 }}>{b.title}</span>
            </div>
          );
        }
        if (!isColumnBlock(b)) return null;
        const bdUse = b._bd ?? bd;
        const vgUse = b._vg ?? vg;
        const hgUse = b._hg ?? hg;
        const nQ = b.qs.length;
        const gridTopMm = b.fby - bdUse / 2 - gtp;
        const gridBotMm = b.fby + Math.max(0, nQ - 1) * vgUse + bdUse / 2 + 1.0;
        const colH = Math.max(4, gridBotMm - gridTopMm) * PX_MM;
        const showColHdr = !b.section_title;
        const hdrHMm = showColHdr ? 5.5 : 0;
        const hdrLabel = `Sual ${b.qs[0]}–${b.qs[b.qs.length - 1]}`;
        const bubbleSpan =
          opts.length > 0 ? qnw + 2 + (opts.length - 1) * hgUse + bdUse : b.col_w * 0.5;
        const hdrWmm = Math.min(b.col_w, Math.max(bubbleSpan, qnw + 6, hdrLabel.length * 1.2 + 6));
        return (
          <div
            key={`mcq-${b.qs[0]}-${b.qs[b.qs.length - 1]}`}
            className="pointer-events-none absolute z-[6]"
            style={{
              left: b.col_x * PX_MM,
              top: (gridTopMm - hdrHMm) * PX_MM,
              width: b.col_w * PX_MM,
              height: colH + hdrHMm * PX_MM,
              boxSizing: "border-box",
            }}
          >
            {/* PDF: magenta başlıq şəbəkənin ÜSTÜNDƏ (bölmə başlığı varsa təkrar çəkmə) */}
            {showColHdr ? (
              <div
                className="flex items-center justify-center font-bold uppercase"
                style={{
                  width: px(hdrWmm),
                  maxWidth: "100%",
                  margin: "0 auto",
                  height: px(hdrHMm),
                  background: C_MAG,
                  color: "#fff",
                  fontSize: Math.max(5, px(2.4)),
                  letterSpacing: 0.3,
                  borderRadius: "2px 2px 0 0",
                }}
              >
                {hdrLabel}
              </div>
            ) : null}
            <div
              className="relative overflow-hidden"
              style={{
                height: colH,
                boxSizing: "border-box",
                border: `0.45px solid ${C_MAG_ST}55`,
                borderRadius: "0 0 2px 2px",
                background: "rgba(255,252,254,0.96)",
              }}
            >
              {opts.map((lab, j) => (
                <span
                  key={lab}
                  className="absolute font-bold uppercase"
                  style={{
                    left: px(b.fbx + j * hgUse - b.col_x),
                    top: px(gtp - 0.5 - 1.8),
                    transform: "translateX(-50%)",
                    fontSize: px(2.4),
                    color: C_MAG_ST,
                  }}
                >
                  {lab}
                </span>
              ))}
              {b.qs.map((qnum, i) => {
                const cy = b.fby + i * vgUse - gridTopMm;
                return (
                  <div key={qnum} className="absolute inset-x-0" style={{ top: 0, height: 0 }}>
                    <span
                      className="absolute"
                      style={{
                        left: px(1.5),
                        top: px(cy - 1.2),
                        width: px(qnw),
                        fontSize: px(2.5),
                        fontWeight: 700,
                        color: "#1e293b",
                      }}
                    >
                      {qnum}.
                    </span>
                    {opts.map((lab, j) => (
                      <div
                        key={lab}
                        className="absolute"
                        style={{
                          left: px(b.fbx + j * hgUse - bdUse / 2 - b.col_x),
                          top: px(cy - bdUse / 2),
                        }}
                      >
                        <Bubble dMm={bdUse} label={lab} fsPx={px(bdUse) * 0.4} />
                      </div>
                    ))}
                    {i < b.qs.length - 1 ? (
                      <div
                        className="absolute"
                        style={{
                          left: px(1),
                          right: px(1),
                          top: px(cy + bdUse / 2 + 1.2),
                          height: 0.45,
                          background: "#e8dfe4",
                        }}
                      />
                    ) : null}
                  </div>
                );
              })}
            </div>
          </div>
        );
      })}
    </>
  );
}


export function DraggableMcqGridHandle({
  mcq,
  region,
  minTopMm,
  sheetConfig,
  pwMm,
  selected,
  onSelect,
  readOnly,
  scale,
}: {
  mcq: McqGridPos;
  region: McqRegionBounds;
  minTopMm: number;
  sheetConfig: SheetConfig;
  pwMm: number;
  selected: boolean;
  onSelect: () => void;
  readOnly?: boolean;
  scale: number;
}) {
  const { attributes, listeners, setNodeRef, transform, isDragging } = useDraggable({
    id: MCQ_GRID_DRAG_ID,
    disabled: Boolean(readOnly),
  });
  const dragTransform = useDragTransform(MCQ_GRID_DRAG_ID, transform, scale);
  const anchorTopMm = mcq.top_mm <= 0 ? minTopMm : Math.max(mcq.top_mm, minTopMm);
  const label = String(sheetConfig.mcq_grid_label ?? "CAVABLAR").trim() || "CAVABLAR";
  const hdrW = mcqGridHandleWidthMm(label, region, pwMm);
  const hdrH = FIELD_HEADER_BAR_MM;
  const leftMm = region.leftMm;
  const topMm = anchorTopMm - hdrH;
  const dragBind: FieldDragHandleBinding = { attributes, listeners };

  return (
    <>
      {selected && region.blocks.length > 0 ? (
        <div
          aria-hidden
          className="pointer-events-none absolute rounded-sm"
          style={{
            left: region.leftMm * PX_MM,
            top: region.topMm * PX_MM,
            width: Math.max(hdrW, region.widthMm) * PX_MM,
            height: region.heightMm * PX_MM,
            boxShadow: "0 0 0 1.5px rgba(192,23,106,0.45)",
            zIndex: 7,
          }}
        />
      ) : null}
      <div
        ref={setNodeRef}
        data-canvas-item
        style={{
          position: "absolute",
          left: leftMm * PX_MM,
          top: topMm * PX_MM,
          width: px(hdrW),
          transform: dragTransform,
          zIndex: isDragging ? 50 : selected ? 28 : 22,
          opacity: isDragging ? 0.92 : 1,
        }}
        className={`relative touch-none rounded-sm transition-shadow ${
          selected
            ? "shadow-[0_0_0_2px_#006b3d,0_0_0_6px_rgba(192,23,106,0.20),0_6px_20px_rgba(192,23,106,0.30)]"
            : "shadow-[0_0_0_1px_#e9c2d8] hover:shadow-[0_0_0_1.5px_#006b3d60]"
        }`}
        onClick={(e) => {
          e.stopPropagation();
          if (!readOnly) onSelect();
        }}
      >
        {selected ? <SelectionTag label={label} scale={scale} /> : null}
        <HeaderBar
          label={label}
          widthPx={px(hdrW)}
          heightPx={px(hdrH)}
          compactTitle
          dragHandle={(readOnly ? { attributes: {}, listeners: {} } : dragBind) as FieldDragHandleBinding}
        />
      </div>
    </>
  );
}

export function DraggableMcqSectionHandle({
  block,
  region,
  minTopMm,
  selected,
  onSelect,
  readOnly,
  scale,
}: {
  block: McqSectionTitleBlock;
  region: McqRegionBounds;
  minTopMm: number;
  selected: boolean;
  onSelect: () => void;
  readOnly?: boolean;
  scale: number;
}) {
  const dragId = mcqSectionDragId(block.section_index);
  const { attributes, listeners, setNodeRef, transform, isDragging } = useDraggable({
    id: dragId,
    disabled: Boolean(readOnly),
  });
  const dragTransform = useDragTransform(dragId, transform, scale);
  const hdrH = MCQ_SECTION_TITLE_H_MM;
  const leftMm = block.left_mm;
  const topMm = Math.max(block.y_mm, minTopMm);
  const hdrW = block.width_mm;
  const dragBind: FieldDragHandleBinding = { attributes, listeners };

  return (
    <>
      {selected ? (
        <div
          aria-hidden
          className="pointer-events-none absolute rounded-sm"
          style={{
            left: region.leftMm * PX_MM,
            top: region.topMm * PX_MM,
            width: Math.max(hdrW, region.widthMm) * PX_MM,
            height: region.heightMm * PX_MM,
            boxShadow: "0 0 0 1.5px rgba(192,23,106,0.45)",
            zIndex: 7,
          }}
        />
      ) : null}
      <div
        ref={setNodeRef}
        data-canvas-item
        style={{
          position: "absolute",
          left: leftMm * PX_MM,
          top: topMm * PX_MM,
          width: px(hdrW),
          height: px(hdrH),
          transform: dragTransform,
          zIndex: isDragging ? 50 : selected ? 28 : 22,
          opacity: isDragging ? 0.92 : 1,
        }}
        className={`relative touch-none rounded-sm transition-shadow ${
          selected
            ? "shadow-[0_0_0_2px_#006b3d,0_0_0_6px_rgba(192,23,106,0.20),0_6px_20px_rgba(192,23,106,0.30)]"
            : "shadow-[0_0_0_1px_#e9c2d8] hover:shadow-[0_0_0_1.5px_#006b3d60]"
        }`}
        onClick={(e) => {
          e.stopPropagation();
          if (!readOnly) onSelect();
        }}
      >
        {selected ? <SelectionTag label={block.title || "Fənn bölməsi"} scale={scale} /> : null}
        <HeaderBar
          label={block.title}
          widthPx={px(hdrW)}
          heightPx={px(hdrH)}
          compactTitle
          dragHandle={(readOnly ? { attributes: {}, listeners: {} } : dragBind) as FieldDragHandleBinding}
        />
      </div>
    </>
  );
}
