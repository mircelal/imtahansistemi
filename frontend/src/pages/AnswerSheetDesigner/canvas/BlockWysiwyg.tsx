import { useDraggable } from "@dnd-kit/core";
import type { SheetConfig } from "../hooks/useSheetConfig";
import type { LayoutField } from "../layoutBlockModel";
import { FIELD_HEADER_BAR_MM, HORIZONTAL_LETTERS_BOTTOM_TAIL_MM, HORIZONTAL_LETTERS_HANDWRITE_ROW_EXTRA_MM, HORIZONTAL_LETTERS_ROW_LABEL_LEFT_MM, HORIZONTAL_LETTERS_TOP_GAP_MM, digitGroupRowChunks, estimateBlockWidthMm, mcqSingleBlockWidthMm, verticalLettersHandwriteSquareSideMm, verticalLettersRowPitchMm } from "../layoutBlockModel";
import { AZ_LATIN, C_MAG, C_MAG_LT, C_MAG_ST, px } from "./geometry";


export type FieldDragHandleBinding = Pick<ReturnType<typeof useDraggable>, "listeners" | "attributes">;

/** DİM-stilli balaca bubble — PDF `_draw_bubble` ilə vizual uyğun mərkəzləmə */
export function Bubble({
  dMm,
  label,
  fsPx,
}: {
  dMm: number;
  label?: string;
  fsPx?: number;
}) {
  const s = px(dMm);
  const fs = fsPx ?? Math.max(4.5, s * 0.38);
  const nudgeY = s * 0.045;
  return (
    <div
      className="grid shrink-0 place-items-center rounded-full"
      style={{
        width: s,
        height: s,
        fontSize: fs,
        background: C_MAG_LT,
        border: `0.4px solid ${C_MAG_ST}`,
        boxSizing: "border-box",
        lineHeight: 1,
      }}
    >
      {label ? (
        <span
          style={{
            color: C_MAG_ST,
            fontWeight: 600,
            lineHeight: 1,
            textAlign: "center",
            display: "block",
            transform: `translateY(${nudgeY}px)`,
            letterSpacing: label.length > 2 ? -0.03 * fs : 0,
          }}
        >
          {label}
        </span>
      ) : null}
    </div>
  );
}

/** DİM-stilli başlıq barı — ~20% incə şrift; sürükləmə tutacağı ola bilər */
export function HeaderBar({
  label,
  widthPx,
  heightPx = px(5),
  compactTitle,
  dragHandle,
}: {
  label: string;
  widthPx: number;
  heightPx?: number;
  /** Uzun mətn (məs. ADINIZ) — kiçik şrift, mərkəz, kəsilməsin */
  compactTitle?: boolean;
  dragHandle?: FieldDragHandleBinding;
}) {
  const fs =
    (compactTitle
      ? Math.max(5.2, Math.min(heightPx * 0.34, (widthPx / Math.max(label.length * 0.52, 10)) * 1.05))
      : Math.max(6, heightPx * 0.4)) * 0.8;
  return (
    <div
      className={`touch-none flex w-full items-center justify-center overflow-hidden ${compactTitle ? "px-1.5 py-0.5" : "px-1"}`}
      style={{
        width: widthPx,
        minHeight: heightPx,
        background: C_MAG,
        borderRadius: "2px 2px 0 0",
        flexShrink: 0,
        cursor: dragHandle ? "grab" : undefined,
      }}
      {...(dragHandle?.attributes ?? {})}
      {...(dragHandle?.listeners ?? {})}
    >
      <span
        style={{
          color: "#fff",
          fontSize: fs,
          fontWeight: 600,
          letterSpacing: compactTitle ? 0.16 : 0.24,
          textTransform: "uppercase",
          whiteSpace: compactTitle ? "normal" : "nowrap",
          textAlign: "center",
          lineHeight: 1.12,
          overflow: compactTitle ? "visible" : "hidden",
          textOverflow: compactTitle ? "clip" : "ellipsis",
          maxWidth: compactTitle ? widthPx - 4 : undefined,
        }}
      >
        {label}
      </span>
    </div>
  );
}

export function BlockWysiwyg({ field, cfg, dragHandle }: { field: LayoutField; cfg: SheetConfig; dragHandle?: FieldDragHandleBinding }) {
  const dd = cfg.identity_digit_d_mm;
  const dvg = cfg.identity_digit_vgap_mm;
  const dcol = cfg.identity_digit_col_gap_mm;
  const ld = cfg.identity_letter_d_mm;
  const lhg = cfg.identity_letter_hgap_mm;
  const lvg = cfg.identity_letter_vgap_mm;

  /* ─── ŞAQULI HƏRF KODU (vertical_letters) ─── */
  if (field.kind === "vertical_letters") {
    const ncol = Number(field.columns ?? 8);
    const colPitch = Number(field.col_pitch_mm ?? Math.max(ld + 0.12, cfg.identity_letter_hgap_mm));
    const totalW = 2 + ncol * colPitch + 1;
    const barH = FIELD_HEADER_BAR_MM;
    const vlStep = verticalLettersRowPitchMm(ld, lvg, field);
    const sqTop = verticalLettersHandwriteSquareSideMm(ld, cfg.identity_letter_hgap_mm, field);

    return (
      <div style={{ width: px(totalW) }}>
        <HeaderBar
          label={String(field.label ?? "")}
          widthPx={px(totalW)}
          heightPx={px(barH)}
          compactTitle
          dragHandle={dragHandle}
        />
        <div
          className="flex"
          style={{
            paddingLeft: px(2),
            paddingTop: px(0.8),
            background: "white",
            border: `0.5px solid ${C_MAG_ST}33`,
            borderTop: "none",
          }}
        >
          {Array.from({ length: ncol }, (_, ci) => (
            <div
              key={ci}
              className="flex shrink-0 flex-col items-center"
              style={{
                width: px(colPitch),
                gap: px(Math.max(0.08, vlStep - ld)),
                background: ci % 2 === 0 ? "rgba(253, 232, 243, 0.95)" : "#ffffff",
                borderRight: ci < ncol - 1 ? `0.35px solid ${C_MAG_ST}20` : undefined,
                paddingTop: px(0.35),
                paddingBottom: px(0.35),
              }}
            >
              <div
                className="shrink-0 rounded-sm bg-white"
                style={{
                  width: px(sqTop),
                  height: px(sqTop),
                  border: `0.45px solid ${C_MAG_ST}`,
                  boxSizing: "border-box",
                }}
              />
              {AZ_LATIN.split("").map((ch) => (
                <div key={ch} className="flex justify-center">
                  <Bubble dMm={ld} label={ch} fsPx={px(ld) * 0.38} />
                </div>
              ))}
            </div>
          ))}
        </div>
      </div>
    );
  }

  /* ─── RƏQƏM SÜTUNLARI (digits) ─── */
  if (field.kind === "digits") {
    const cnt = Number(field.count ?? 6);
    const pitch = dcol + dd;
    const colW = dd;
    const totalW = estimateBlockWidthMm(field, cfg);
    const barH = FIELD_HEADER_BAR_MM;
    const bubbleStep = Math.max(dd + 0.08, dvg);

    return (
      <div style={{ width: px(totalW) }}>
        <HeaderBar
          label={String(field.label ?? "")}
          widthPx={px(totalW)}
          heightPx={px(barH)}
          compactTitle
          dragHandle={dragHandle}
        />
        <div
          className="flex"
          style={{
            gap: px(dcol),
            paddingLeft: px(2),
            paddingRight: px(2),
            paddingTop: px(1.5),
            paddingBottom: px(1),
            background: "white",
            border: `0.5px solid ${C_MAG_ST}33`,
            borderTop: "none",
            boxSizing: "border-box",
          }}
        >
          {Array.from({ length: cnt }, (_, ci) => (
            <div
              key={ci}
              className="flex flex-col items-center"
              style={{
                width: px(colW),
                gap: px(Math.max(0, bubbleStep - dd)),
              }}
            >
              {Array.from({ length: 10 }, (_, di) => (
                <Bubble key={di} dMm={dd} label={String(di)} fsPx={px(dd) * 0.38} />
              ))}
            </div>
          ))}
        </div>
      </div>
    );
  }

  /* ─── SEÇİM QRUPLARI (mcq_groups) — hər qrup ayrı maqenta başlıq + mərkəzlənmiş balonlar ─── */
  if (field.kind === "mcq_groups") {
    const groups = (field.groups as Array<{ id?: string; label?: string; options?: string[] }> | undefined) ?? [];
    const wMm = estimateBlockWidthMm(field, cfg);
    const interGap = 3;
    let firstHdr = true;
    return (
      <div className="flex flex-nowrap items-end" style={{ width: px(wMm), gap: px(interGap) }}>
        {groups.map((g, gi) => {
          const opts = (g.options ?? ["A", "B"]).map(String);
          const bubbleGap = Math.max(0.08, lhg - ld);
          const pseudo: LayoutField = {
            ...field,
            kind: "mcq",
            label: String(g.label ?? ""),
            options: opts,
          };
          const groupW = mcqSingleBlockWidthMm(pseudo, cfg);
          const dh = firstHdr ? dragHandle : undefined;
          firstHdr = false;
          return (
            <div key={String(g.id ?? gi)} style={{ width: px(groupW), flexShrink: 0 }}>
              <HeaderBar
                label={String(g.label ?? "").replace(/:\s*$/, "") || "Seçim"}
                widthPx={px(groupW)}
                heightPx={px(FIELD_HEADER_BAR_MM)}
                compactTitle
                dragHandle={dh}
              />
              <div
                className="flex justify-center"
                style={{
                  gap: px(bubbleGap),
                  padding: `${px(1.2)} ${px(1.5)} ${px(1.5)}`,
                  background: "white",
                  border: `0.5px solid ${C_MAG_ST}33`,
                  borderTop: "none",
                  boxSizing: "border-box",
                }}
              >
                {opts.map((lab, j) => (
                  <Bubble key={j} dMm={ld} label={lab} fsPx={px(ld) * 0.38} />
                ))}
              </div>
            </div>
          );
        })}
      </div>
    );
  }

  /* ─── ÜFÜQİ HƏRF KODU (horizontal_letters) ─── */
  if (field.kind === "horizontal_letters") {
    const nrows = Number(field.rows ?? 4);
    const hwMode = field.row_layout === "handwrite_coding";
    const hwW = Number(field.handwrite_w_mm ?? cfg.identity_handwrite_w_mm);
    const hwH = Number(field.handwrite_h_mm ?? cfg.identity_handwrite_h_mm);
    const hwG = Number(field.handwrite_gap_mm ?? cfg.identity_handwrite_gap_mm);
    const nLetters = Math.max(1, Math.min(AZ_LATIN.length, Number(field.letters_count ?? AZ_LATIN.length)));
    const labelLeft = HORIZONTAL_LETTERS_ROW_LABEL_LEFT_MM;
    const totalW = hwMode
      ? labelLeft + hwW + 2 + ((nLetters - 1) * lhg + ld) + 6
      : labelLeft + ((nLetters - 1) * lhg + ld) + 6;
    const rowPitch = hwMode ? hwH + hwG + ld + HORIZONTAL_LETTERS_HANDWRITE_ROW_EXTRA_MM : lvg;
    const bodyH = nrows * rowPitch + HORIZONTAL_LETTERS_BOTTOM_TAIL_MM;
    const barH = FIELD_HEADER_BAR_MM;

    return (
      <div style={{ width: px(totalW) }}>
        <HeaderBar label={String(field.label ?? "")} widthPx={px(totalW)} heightPx={px(barH)} dragHandle={dragHandle} />
        <div
          className="flex flex-col"
          style={{
            paddingLeft: px(1.5),
            paddingTop: px(HORIZONTAL_LETTERS_TOP_GAP_MM),
            paddingBottom: px(HORIZONTAL_LETTERS_BOTTOM_TAIL_MM),
            background: "white",
            border: `0.5px solid ${C_MAG_ST}33`,
            borderTop: "none",
            boxSizing: "border-box",
            minHeight: px(bodyH),
          }}
        >
          {Array.from({ length: nrows }, (_, ri) => (
            <div
              key={ri}
              className="flex items-center"
              style={{
                height: px(rowPitch),
                gap: px(1),
                background: ri % 2 === 0 ? "rgba(253,240,246,0.35)" : "#fff",
                borderBottom: ri < nrows - 1 ? `0.5px solid ${C_MAG_ST}20` : undefined,
                marginLeft: px(-1),
                marginRight: px(-1),
                paddingLeft: px(1),
                paddingRight: px(1),
                boxSizing: "border-box",
              }}
            >
              <span
                style={{
                  width: px(7),
                  fontSize: px(2.5),
                  fontFamily: "monospace",
                  color: "#94a3b8",
                  flexShrink: 0,
                }}
              >
                {String(ri + 1).padStart(2, "0")}
              </span>
              {hwMode && (
                <div
                  className="shrink-0"
                  style={{
                    width: px(hwW),
                    height: px(hwH),
                    border: `0.8px solid ${C_MAG_ST}`,
                    borderRadius: 2,
                    background: "#fffdf5",
                    marginRight: px(1),
                  }}
                />
              )}
              <div
                className="flex min-w-0 flex-1 items-center overflow-hidden"
                style={{ gap: px(Math.max(0.08, lhg - ld)) }}
              >
                {AZ_LATIN.slice(0, nLetters).split("").map((ch, li) => (
                  <Bubble key={li} dMm={ld} label={ch} fsPx={px(ld) * 0.38} />
                ))}
              </div>
            </div>
          ))}
        </div>
      </div>
    );
  }

  /* ─── RƏQƏM QRUPLARI — AD/SOYAD üslubu: maqenta başlıq, (opsional) əl yazısı kvadratı, sonra 0–9 ─── */
  if (field.kind === "digit_groups") {
    const compact = Boolean(field.compact ?? cfg.identity_digit_compact);
    const groupTail = compact ? 3.5 : 10;
    const wMm = estimateBlockWidthMm(field, cfg);
    const pitch = dcol + dd;
    const dgHdr = FIELD_HEADER_BAR_MM;
    const topGap = 0.8;
    const showHw = Boolean(
      (field as unknown as { handwrite_box?: unknown }).handwrite_box
        ?? (cfg as unknown as { identity_digit_handwrite_box?: unknown }).identity_digit_handwrite_box,
    );
    const sqTop = showHw
      ? verticalLettersHandwriteSquareSideMm(dd, Math.max(dd + 0.12, pitch), undefined)
      : 0;
    const rows = digitGroupRowChunks(field);
    let firstHdr = true;
    return (
      <div style={{ width: px(wMm) }}>
        {rows.map((rowGroups, ri) => {
          const rowGapAfter = compact ? 4 : ri === 0 ? 5 : 6;
          return (
          <div
            key={ri}
            className="flex flex-wrap items-end"
            style={{
              gap: px(4),
              marginBottom: ri < rows.length - 1 ? px(rowGapAfter) : 0,
            }}
          >
            {rowGroups.map((g, gi) => {
              const cnt = Number(g.count ?? 1);
              const groupW = 2 + cnt * pitch + 1;
              const dh = firstHdr ? dragHandle : undefined;
              firstHdr = false;
              return (
                <div
                  key={String(g.id ?? g.label)}
                  className="flex flex-col items-start"
                  style={{
                    width: px(groupW),
                    marginRight: gi < rowGroups.length - 1 ? px(groupTail) : 0,
                  }}
                >
                  <HeaderBar
                    label={String(g.label ?? "").replace(/:\s*$/, "") || "Kod"}
                    widthPx={px(groupW)}
                    heightPx={px(dgHdr)}
                    compactTitle
                    dragHandle={dh}
                  />
                  <div
                    className="flex"
                    style={{
                      paddingLeft: px(2),
                      paddingTop: px(topGap),
                      width: px(groupW),
                      background: "white",
                      border: `0.5px solid ${C_MAG_ST}33`,
                      borderTop: "none",
                      boxSizing: "border-box",
                    }}
                  >
                    {Array.from({ length: cnt }, (_, ci) => (
                      <div
                        key={ci}
                        className="flex shrink-0 flex-col items-center"
                        style={{
                          width: px(pitch),
                          gap: px(Math.max(0.12, dvg - dd)),
                          background: ci % 2 === 0 ? "rgba(253, 232, 243, 0.95)" : "#ffffff",
                          borderRight: ci < cnt - 1 ? `0.35px solid ${C_MAG_ST}20` : undefined,
                          paddingTop: px(0.35),
                          paddingBottom: px(0.35),
                        }}
                      >
                        {showHw ? (
                          <div
                            className="shrink-0 rounded-sm bg-white"
                            style={{
                              width: px(sqTop),
                              height: px(sqTop),
                              border: `0.45px solid ${C_MAG_ST}`,
                              boxSizing: "border-box",
                              marginBottom: px(0.5),
                            }}
                          />
                        ) : null}
                        {Array.from({ length: 10 }, (_, di) => (
                          <div key={di} className="flex justify-center">
                            <Bubble dMm={dd} label={String(di)} fsPx={px(dd) * 0.38} />
                          </div>
                        ))}
                      </div>
                    ))}
                  </div>
                </div>
              );
            })}
          </div>
        );})}
      </div>
    );
  }

  /* ─── TƏK SEÇİM (mcq) ─── */
  if (field.kind === "mcq") {
    const opts = (field.options as string[] | undefined)?.map(String) ?? ["A", "B", "C", "D"];
    const bubbleGap = Math.max(0.08, lhg - ld);
    const wMm = mcqSingleBlockWidthMm(field, cfg);
    return (
      <div style={{ width: px(wMm) }}>
        <HeaderBar
          label={String(field.label ?? "Variant")}
          widthPx={px(wMm)}
          heightPx={px(FIELD_HEADER_BAR_MM)}
          compactTitle
          dragHandle={dragHandle}
        />
        <div
          className="flex justify-center"
          style={{
            padding: `${px(1.2)} ${px(1.5)} ${px(1.5)}`,
            background: "white",
            border: `0.5px solid ${C_MAG_ST}33`,
            borderTop: "none",
            boxSizing: "border-box",
          }}
        >
          <div className="flex items-center justify-center" style={{ gap: px(bubbleGap) }}>
            {opts.map((lab, j) => (
              <Bubble key={j} dMm={ld} label={lab} fsPx={px(ld) * 0.38} />
            ))}
          </div>
        </div>
      </div>
    );
  }

  /* ─── QEYD XANASI (note) ─── */
  if (field.kind === "note") {
    const lines = Math.max(1, Number(field.lines ?? 1));
    const wMm = estimateBlockWidthMm(field, cfg);
    return (
      <div style={{ width: px(wMm) }}>
        <HeaderBar
          label={String(field.label ?? "Qeyd")}
          widthPx={px(wMm)}
          heightPx={px(FIELD_HEADER_BAR_MM)}
          compactTitle
          dragHandle={dragHandle}
        />
        <div
          style={{
            minHeight: px(5 * lines),
            border: `1px dashed ${C_MAG_ST}60`,
            borderTop: "none",
            borderRadius: "0 0 3px 3px",
            padding: "6px 6px",
            background: "#fffdf5",
            fontSize: px(2.5),
            color: "#94a3b8",
          }}
        />
      </div>
    );
  }

  /* ─── BƏYANNAMƏ + İMZA ─── */
  if (field.kind === "declaration") {
    const wMm = estimateBlockWidthMm(field, cfg);
    const bodyH = Number(field.box_h_mm ?? 28);
    const text = String(field.text ?? "Mən bu cavab kartındakı məlumatların düzgünlüyünü təsdiq edirəm.");
    const sig = String(field.signature_label ?? "İmza");
    return (
      <div style={{ width: px(wMm) }}>
        <HeaderBar
          label={String(field.label ?? "Bəyannamə")}
          widthPx={px(wMm)}
          heightPx={px(FIELD_HEADER_BAR_MM)}
          compactTitle
          dragHandle={dragHandle}
        />
        <div
          style={{
            height: px(bodyH),
            border: `1px solid ${C_MAG_ST}80`,
            borderTop: "none",
            borderRadius: "0 0 3px 3px",
            padding: `${px(2)}px ${px(3)}px`,
            background: "#fff",
            display: "flex",
            flexDirection: "column",
            justifyContent: "space-between",
            boxSizing: "border-box",
          }}
        >
          <p style={{ margin: 0, fontSize: px(2.4), lineHeight: 1.35, color: "#334155" }}>{text}</p>
          <div
            style={{
              display: "flex",
              alignItems: "flex-end",
              justifyContent: "flex-end",
              gap: px(2),
              borderTop: "1px solid #cbd5e1",
              paddingTop: px(1.5),
              marginTop: px(2),
            }}
          >
            <span style={{ fontSize: px(2.2), color: "#64748b" }}>{sig}:</span>
            <div style={{ width: px(40), borderBottom: "1px solid #334155", height: px(4) }} />
          </div>
        </div>
      </div>
    );
  }

  return <span style={{ fontSize: 10, color: "#94a3b8" }}>{field.kind}</span>;
}
