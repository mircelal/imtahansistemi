import React from "react";
import { useDraggable } from "@dnd-kit/core";
import type { SheetConfig } from "../../hooks/useSheetConfig";
import type { LayoutField } from "../../layoutBlockModel";
import { estimateBlockHeightMm, estimateBlockWidthMm } from "../../layoutBlockModel";
import type { InfoBox, OpenBlock } from "../../hooks/useSheetConfig";
import { CHOICE_GROUP_LABEL_CELLS, CHOICE_LETTERS, choiceGroupBubbleD, choiceGroupCell, choiceGroupChoices, choiceGroupParts, GRID_IN_BUBBLE_D_MM, GRID_IN_COL_GAP_MM, GRID_IN_HANDWRITE_H_MM, GRID_IN_LABEL_H_MM, GRID_IN_VGAP_MM, gridInBubbleValues, infoBoxDragId, infoBoxSizeMm, INFO_BOX_ROWS, openBlockDragId, openBlockKindLabel, openBlockSizeMm } from "../../openBlockGeometry";
import { PX_MM, px } from "../geometry";
import { useDragTransform, ResizeHandle } from "../liveDrag";
import { type FieldDragHandleBinding, BlockWysiwyg } from "../BlockWysiwyg";

/**
 * Seçilmiş blokun üstündə «hansı blok seçilib + ayarlar sağdadır» nişanı.
 * Kanvas böyüdülüb-kiçildilsə də oxunaqlı qalsın deyə əks miqyasla çəkilir.
 */
export function SelectionTag({ label, scale }: { label: string; scale: number }) {
  return (
    <div
      aria-hidden
      className="pointer-events-none absolute left-0 flex items-center gap-1.5 whitespace-nowrap rounded-md bg-[#006b3d] px-2 py-1 text-[11px] font-semibold leading-none text-white shadow-lg"
      style={{
        bottom: "100%",
        marginBottom: 8,
        zIndex: 60,
        transform: `scale(${1 / Math.max(scale, 0.1)})`,
        transformOrigin: "left bottom",
      }}
    >
      <span className="h-1.5 w-1.5 rounded-full bg-white" />
      <span className="max-w-[220px] truncate">{label}</span>
      <span className="font-normal opacity-90">· ayarlar sağ paneldə →</span>
    </div>
  );
}

export function DraggableBlock({
  field,
  sheetConfig,
  selected,
  group,
  locked,
  onSelect,
  readOnly,
  scale,
}: {
  locked?: boolean;
  field: LayoutField;
  sheetConfig: SheetConfig;
  selected: boolean;
  /** Qrup seçimində hər elementdə «ayarlar sağda» nişanı göstərilmir */
  group?: boolean;
  onSelect: (additive?: boolean) => void;
  readOnly?: boolean;
  scale: number;
}) {
  const { attributes, listeners, setNodeRef, transform, isDragging } = useDraggable({
    id: field.blockId,
    disabled: Boolean(readOnly || locked),
  });
  const dragTransform = useDragTransform(field.blockId, transform, scale);
  const noDrag = Boolean(readOnly || locked);
  const left = field.x_mm * PX_MM;
  const top = field.y_mm * PX_MM;
  const wPx = px(estimateBlockWidthMm(field, sheetConfig));
  const hPx = px(estimateBlockHeightMm(field, sheetConfig));
  const dragBind: FieldDragHandleBinding = { attributes, listeners };

  const style: React.CSSProperties = {
    position: "absolute",
    left,
    top,
    width: wPx,
    minHeight: hPx,
    transform: dragTransform,
    zIndex: isDragging ? 50 : selected ? 20 : 10,
    opacity: isDragging ? 0.9 : 1,
  };

  return (
    <div
      ref={setNodeRef}
      data-canvas-item
      style={style}
      className={`flex min-h-0 flex-col rounded-sm transition-shadow ${noDrag ? "" : "cursor-grab active:cursor-grabbing"} ${
        selected
          ? "shadow-[0_0_0_2px_#006b3d,0_0_0_6px_rgba(192,23,106,0.20),0_6px_20px_rgba(192,23,106,0.30)]"
          : "shadow-[0_0_0_1px_#e9c2d8] hover:shadow-[0_0_0_1.5px_#006b3d60]"
      }`}
      onClick={(e) => {
        e.stopPropagation();
        if (!readOnly) onSelect(e.shiftKey);
      }}
      {...(noDrag ? {} : { ...listeners, ...attributes })}
    >
      {selected && !group ? <SelectionTag label={String(field.label ?? field.id ?? "Sahə")} scale={scale} /> : null}
      <div className="min-h-0 flex-1 overflow-hidden">
        <BlockWysiwyg
          field={field}
          cfg={sheetConfig}
          dragHandle={(noDrag ? { attributes: {}, listeners: {} } : dragBind) as FieldDragHandleBinding}
        />
      </div>
    </div>
  );
}

/**
 * Bəndli sual (PDF ilə eyni həndəsə): hüceyrə kvadratları, balon hüceyrə mərkəzində.
 * Qabıq (border) yoxdur — mutlaq yerləşdirmə qabığın kənarından başlayır (PDF-lə piksel dəqiq).
 */
function ChoiceGroupFace({ block }: { block: OpenBlock }) {
  const parts = choiceGroupParts(block);
  const choices = choiceGroupChoices(block);
  const u = choiceGroupCell(block);
  const d = choiceGroupBubbleD(block);
  const letters = CHOICE_LETTERS.slice(0, choices).split("");
  const line = "0.4px solid #006b3d";
  const labW = CHOICE_GROUP_LABEL_CELLS * u;
  const cellBox = (x: number, y: number, key: string, content?: React.ReactNode) => (
    <div
      key={key}
      className="absolute flex items-center justify-center bg-white text-[#005e36]"
      style={{ left: px(x), top: px(y), width: px(u), height: px(u), border: line, boxSizing: "border-box", fontSize: Math.max(6, px(u) * 0.42) }}
    >
      {content}
    </div>
  );
  return (
    <div className="pointer-events-none absolute inset-0">
      <div
        className="absolute flex items-center justify-center bg-white text-[#005e36]"
        style={{ left: 0, top: 0, width: px(labW), height: px((1 + choices) * u), border: line, boxSizing: "border-box", fontSize: Math.max(8, px(u) * 0.7) }}
      >
        {block.question_number}
      </div>
      {Array.from({ length: parts }).flatMap((_, j) => [
        cellBox(labW + j * u, 0, `h${j}`, j + 1),
        ...letters.map((v, k) => cellBox(labW + j * u, (1 + k) * u, `c${j}-${k}`, null)),
      ])}
      {Array.from({ length: parts }).flatMap((_, j) =>
        letters.map((v, k) => (
          <div
            key={`b${j}-${k}`}
            className="absolute grid place-items-center rounded-full bg-white text-[#005e36]"
            style={{
              width: px(d),
              height: px(d),
              left: px(labW + j * u + (u - d) / 2),
              top: px((1 + k) * u + (u - d) / 2),
              border: "0.5px solid #006b3d",
              boxSizing: "border-box",
              fontSize: Math.max(5, px(d) * 0.55),
              lineHeight: 1,
            }}
          >
            {v}
          </div>
        )),
      )}
    </div>
  );
}
export function OpenBlockOverlay({
  block,
  index,
  selected,
  readOnly,
  locked,
  scale,
  onSelect,
  onResize,
}: {
  locked?: boolean;
  block: OpenBlock;
  index: number;
  selected: boolean;
  readOnly: boolean;
  scale: number;
  onSelect: (additive?: boolean) => void;
  /** Yalnız esse blokunun ölçüsü dəyişir */
  onResize?: (index: number, wMm: number, hMm: number) => void;
}) {
  const dragId = openBlockDragId(block, index);
  const { attributes, listeners, setNodeRef, transform, isDragging } = useDraggable({
    id: dragId,
    disabled: Boolean(readOnly || locked),
  });
  const noDrag = Boolean(readOnly || locked);
  const dragTransform = useDragTransform(dragId, transform, scale);
  const { w, h } = openBlockSizeMm(block);
  const values = block.kind === "grid_in" ? gridInBubbleValues(block.alphabet) : [];
  const stacked = block.kind === "grid_in" && Math.max(1, Math.min(8, Number(block.rows) || 1)) > 1;
  const nRows = stacked ? Math.max(1, Math.min(8, Number(block.rows) || 1)) : 1;
  const nCols = stacked ? 1 : Math.max(1, Number(block.answer_length) || 3);
  const lineMm =
    GRID_IN_HANDWRITE_H_MM + 1.0 + (Math.max(1, values.length) - 1) * GRID_IN_VGAP_MM + GRID_IN_BUBBLE_D_MM + 1.2;

  return (
    <div
      ref={setNodeRef}
      data-canvas-item
      className={`absolute ${noDrag ? "" : "cursor-grab active:cursor-grabbing"} ${
        block.kind === "choice_group"
          ? // Bəndli sual: qabıqsız (PDF ilə piksel dəqiq); seçim konturu kənardan çəkilir
            selected
            ? "outline outline-2 outline-[#006b3d] ring-4 ring-[#006b3d40]"
            : "outline outline-1 outline-sky-500"
          : `rounded-md border-2 shadow-sm ${
              selected
                ? "border-[#006b3d] bg-[#fff5fa] ring-4 ring-[#006b3d40]"
                : "border-sky-500 bg-sky-50/95"
            }`
      }`}
      style={{
        left: px(block.x_mm),
        top: px(block.y_mm),
        width: px(w),
        height: px(h),
        zIndex: isDragging ? 55 : selected ? 25 : 14,
        opacity: isDragging ? 0.92 : 1,
        transform: dragTransform,
      }}
      onClick={(e) => {
        e.stopPropagation();
        if (!readOnly) onSelect(e.shiftKey);
      }}
      {...(noDrag ? {} : { ...listeners, ...attributes })}
      title={`${openBlockKindLabel(block.kind)} · Sual ${block.question_number} — sürükləyin`}
    >
      {selected ? (<SelectionTag label={`Sual ${block.question_number} · ${openBlockKindLabel(block.kind)}`} scale={scale} />) : null}
      {block.kind === "choice_group" ? (
        <ChoiceGroupFace block={block} />
      ) : block.kind === "grid_in" ? (
        <>
          <div
            className="flex items-center justify-center font-bold text-white"
            style={{
              height: px(GRID_IN_LABEL_H_MM),
              background: "#006b3d",
              fontSize: Math.max(8, px(GRID_IN_LABEL_H_MM) * 0.7),
            }}
          >
            {block.question_number}
          </div>
          {Array.from({ length: nRows }).map((_, row) => (
            <div key={row} style={{ marginTop: row === 0 ? 0 : px(1.2) }}>
              <div className="flex justify-center gap-0.5 px-0.5" style={{ height: px(GRID_IN_HANDWRITE_H_MM) }}>
                {Array.from({ length: nCols }).map((_, j) => (
                  <div
                    key={j}
                    className="rounded-[1px] border border-[#005e36] bg-white"
                    style={{
                      width: px(GRID_IN_HANDWRITE_H_MM),
                      height: px(GRID_IN_HANDWRITE_H_MM),
                    }}
                  />
                ))}
              </div>
              <div className="relative mt-0.5 flex justify-center" style={{ gap: px(GRID_IN_COL_GAP_MM), minHeight: px(lineMm - GRID_IN_HANDWRITE_H_MM - 1.2) }}>
                {Array.from({ length: nCols }).map((_, j) => (
                  <div key={j} className="flex flex-col items-center" style={{ gap: px(GRID_IN_VGAP_MM - GRID_IN_BUBBLE_D_MM) }}>
                    {values.slice(0, 10).map((v) => (
                      <div
                        key={`${row}-${v}`}
                        className="grid place-items-center rounded-full border border-slate-500 text-[5px] text-slate-600"
                        style={{ width: px(GRID_IN_BUBBLE_D_MM), height: px(GRID_IN_BUBBLE_D_MM) }}
                      >
                        {v}
                      </div>
                    ))}
                    {values.length > 10 ? (
                      <span className="text-[6px] text-slate-400">+{values.length - 10}</span>
                    ) : null}
                  </div>
                ))}
              </div>
            </div>
          ))}
        </>
      ) : (
        <>
          <div className="pointer-events-none absolute inset-x-0 top-0 flex justify-center pt-1">
            <span className="rounded bg-[#006b3d] px-1.5 py-0.5 text-[9px] font-bold text-white">
              Esse · {block.question_number}
            </span>
          </div>
          <div
            className="pointer-events-none absolute inset-x-2 bottom-2 top-6 opacity-40"
            style={{
              backgroundImage:
                "repeating-linear-gradient(to bottom, transparent, transparent 7px, #006b3d55 7px, #006b3d55 8px)",
            }}
          />
        </>
      )}
      {selected && !readOnly && block.kind === "essay" && onResize ? (
        <ResizeHandle scale={scale} baseW={w} baseH={h} onResize={(nw, nh) => onResize(index, nw, nh)} />
      ) : null}
    </div>
  );
}

export function InfoBoxOverlay({
  box,
  index,
  selected,
  readOnly,
  locked,
  scale,
  onSelect,
  onResize,
}: {
  locked?: boolean;
  box: InfoBox;
  index: number;
  selected: boolean;
  readOnly: boolean;
  scale: number;
  onSelect: (additive?: boolean) => void;
  onResize?: (index: number, wMm: number) => void;
}) {
  const { attributes, listeners, setNodeRef, transform, isDragging } = useDraggable({
    id: infoBoxDragId(index),
    disabled: Boolean(readOnly || locked),
  });
  const noDrag = Boolean(readOnly || locked);
  const dragTransform = useDragTransform(infoBoxDragId(index), transform, scale);
  const { w, hForm, hLegend, h } = infoBoxSizeMm(box);
  const row = Number(box.row_mm) > 0 ? Number(box.row_mm) : 6;
  const border = selected ? "#006b3d" : "#005e36";
  return (
    <div
      ref={setNodeRef}
      data-canvas-item
      className={`absolute ${noDrag ? "" : "cursor-grab active:cursor-grabbing"} ${selected ? "ring-4 ring-[#006b3d40]" : ""}`}
      style={{
        left: px(box.x_mm),
        top: px(box.y_mm),
        width: px(w),
        height: px(h),
        zIndex: isDragging ? 55 : selected ? 25 : 13,
        opacity: isDragging ? 0.92 : 1,
        transform: dragTransform,
      }}
      onClick={(e) => {
        e.stopPropagation();
        if (!readOnly) onSelect(e.shiftKey);
      }}
      {...(noDrag ? {} : { ...listeners, ...attributes })}
      title="Məlumat qutusu (Ad, Soyad…) — yalnız çap, sürükləyin"
    >
      {selected ? <SelectionTag label={`Məlumat qutusu #${index + 1}`} scale={scale} /> : null}
      <div
        className="absolute left-0 top-0 bg-white"
        style={{ width: px(w), height: px(hForm), border: `1px solid ${border}` }}
      >
        {INFO_BOX_ROWS.map((lab, i) => (
          <div
            key={lab}
            className="absolute flex items-end text-[#1f1f1f]"
            style={{
              left: px(2.5),
              right: px(2.5),
              top: px(2.0 + row * i),
              height: px(row),
              fontSize: Math.max(6, px(2.9)),
              gap: px(1.5),
            }}
          >
            <span className="whitespace-nowrap leading-none">{lab}</span>
            <span className="mb-[1px] flex-1 border-b border-slate-600" />
            {lab === "Sinif:" ? (
              <>
                <span className="whitespace-nowrap leading-none">Bölmə:</span>
                <span className="mb-[1px] flex-1 border-b border-slate-600" />
              </>
            ) : null}
          </div>
        ))}
      </div>
      <div
        className="absolute left-0 bg-white"
        style={{
          top: px(hForm + 2.0),
          width: px(w),
          height: px(hLegend),
          border: `1px solid ${border}`,
          fontSize: Math.max(6, px(2.6)),
        }}
      >
        <span className="absolute leading-none" style={{ left: px(2.5), top: px(3.2) }}>
          Düzgün qaralama
        </span>
        <span className="absolute leading-none" style={{ left: px(2.5), top: px(9.2) }}>
          Səhv qaralama
        </span>
        <span
          className="absolute rounded-full bg-black"
          style={{ left: px(2.5 + 31 - 1.9), top: px(4.6 - 1.9), width: px(3.8), height: px(3.8) }}
        />
        {Array.from({ length: 6 }).map((_, k) => (
          <span
            key={k}
            className="absolute rounded-full border border-black bg-white"
            style={{
              left: px(2.5 + 31 + 5.4 * k - 1.9),
              top: px(10.6 - 1.9),
              width: px(3.8),
              height: px(3.8),
            }}
          />
        ))}
      </div>
      {selected && !readOnly && onResize ? (
        <ResizeHandle scale={scale} baseW={w} baseH={h} onResize={(nw) => onResize(index, nw)} />
      ) : null}
    </div>
  );
}
