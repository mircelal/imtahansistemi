import { useEffect, useRef } from "react";

export type DesignerShortcutHandlers = {
  undo: () => void;
  redo: () => void;
  save: () => void;
  remove: () => void;
  clearSelection: () => void;
  duplicate: () => void;
  copy: () => void;
  paste: () => void;
  selectAll: () => void;
  nudge: (dxMm: number, dyMm: number) => void;
  zoomIn: () => void;
  zoomOut: () => void;
  zoomReset: () => void;
  fitPage: () => void;
  toggleHelp: () => void;
};

function isTypingTarget(t: EventTarget | null): boolean {
  const n = t as HTMLElement | null;
  if (!n) return false;
  const tag = n.tagName;
  return tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || n.isContentEditable;
}

/** Dizayner klaviatura qısayolları. Yazı sahəsində fokus olanda (Ctrl+S istisna) işləmir. */
export function useDesignerShortcuts(handlers: DesignerShortcutHandlers, enabled: boolean) {
  const ref = useRef(handlers);
  ref.current = handlers;

  useEffect(() => {
    if (!enabled) return;
    const onKey = (e: KeyboardEvent) => {
      const h = ref.current;
      const mod = e.ctrlKey || e.metaKey;
      const key = e.key.toLowerCase();
      const typing = isTypingTarget(e.target);

      if (mod && key === "s") {
        e.preventDefault();
        h.save();
        return;
      }
      if (typing) return;

      if (mod && key === "z" && !e.shiftKey) {
        e.preventDefault();
        h.undo();
      } else if (mod && (key === "y" || (key === "z" && e.shiftKey))) {
        e.preventDefault();
        h.redo();
      } else if (mod && key === "d") {
        e.preventDefault();
        h.duplicate();
      } else if (mod && key === "c") {
        h.copy();
      } else if (mod && key === "v") {
        h.paste();
      } else if (mod && key === "a") {
        e.preventDefault();
        h.selectAll();
      } else if (mod && (key === "=" || key === "+")) {
        e.preventDefault();
        h.zoomIn();
      } else if (mod && key === "-") {
        e.preventDefault();
        h.zoomOut();
      } else if (mod && key === "0") {
        e.preventDefault();
        h.zoomReset();
      } else if (!mod && key === "delete") {
        e.preventDefault();
        h.remove();
      } else if (!mod && key === "backspace") {
        e.preventDefault();
        h.remove();
      } else if (!mod && key === "escape") {
        h.clearSelection();
      } else if (!mod && e.key.startsWith("Arrow")) {
        e.preventDefault();
        const step = e.shiftKey ? 5 : 1;
        if (e.key === "ArrowLeft") h.nudge(-step, 0);
        else if (e.key === "ArrowRight") h.nudge(step, 0);
        else if (e.key === "ArrowUp") h.nudge(0, -step);
        else h.nudge(0, step);
      } else if (!mod && (key === "+" || key === "=")) {
        h.zoomIn();
      } else if (!mod && key === "-") {
        h.zoomOut();
      } else if (!mod && key === "0") {
        h.fitPage();
      } else if (!mod && (e.key === "?" || key === "/")) {
        h.toggleHelp();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [enabled]);
}
