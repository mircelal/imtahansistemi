import { useCallback, useEffect, useRef, useState } from "react";
import type { LayoutField, McqGridPos } from "../layoutBlockModel";
import type { SheetConfig } from "./useSheetConfig";

export type DesignerSnapshot = {
  config: SheetConfig;
  fields: LayoutField[];
  mcq: McqGridPos;
  answerKey: Record<number, string>;
};

const MAX_STEPS = 100;
const COMMIT_DEBOUNCE_MS = 350;

function same(a: DesignerSnapshot, b: DesignerSnapshot): boolean {
  return a.config === b.config && a.fields === b.fields && a.mcq === b.mcq && a.answerKey === b.answerKey;
}

/** setConfig normallaşdırma edirsə obyekt eyni qalmır — bərpadan sonra məzmuna görə müqayisə et. */
function sameContent(a: DesignerSnapshot, b: DesignerSnapshot): boolean {
  if (same(a, b)) return true;
  return JSON.stringify([a.config, a.fields, a.mcq, a.answerKey]) === JSON.stringify([b.config, b.fields, b.mcq, b.answerKey]);
}

/**
 * Dizayner vəziyyətinin (config + sahələr + MCQ mövqe + cavab açarı) geri/irəli tarixçəsi.
 * Mövcud useState-lərə toxunmur: dəyişiklikləri müşahidə edir, bir-birinə yaxın dəyişiklikləri
 * (sürükləmə, yazma) tək addımda birləşdirir.
 */
export function useDesignerHistory(
  current: DesignerSnapshot,
  restore: (snap: DesignerSnapshot) => void,
  enabled = true,
) {
  const curRef = useRef(current);
  curRef.current = current;
  const pastRef = useRef<DesignerSnapshot[]>([]);
  const futureRef = useRef<DesignerSnapshot[]>([]);
  const baseRef = useRef<DesignerSnapshot>(current);
  const targetRef = useRef<DesignerSnapshot | null>(null);
  const timerRef = useRef<number | null>(null);
  const autoRef = useRef(false);
  const autoTimerRef = useRef<number | null>(null);
  const restoreRef = useRef(restore);
  restoreRef.current = restore;
  const [, setVersion] = useState(0);
  const bump = () => setVersion((n) => n + 1);

  const clearTimer = () => {
    if (timerRef.current != null) {
      window.clearTimeout(timerRef.current);
      timerRef.current = null;
    }
  };

  const commit = useCallback(() => {
    clearTimer();
    const cur = curRef.current;
    if (same(cur, baseRef.current)) return;
    if (sameContent(cur, baseRef.current)) {
      // Yalnız obyekt istinadı dəyişib (kanvasın normallaşdırması) — məzmun eynidir, addım yaratma.
      baseRef.current = cur;
      return;
    }
    pastRef.current = [...pastRef.current.slice(-(MAX_STEPS - 1)), baseRef.current];
    baseRef.current = cur;
    futureRef.current = [];
    bump();
  }, []);

  useEffect(() => {
    if (!enabled) return;
    const target = targetRef.current;
    if (target && sameContent(current, target)) {
      targetRef.current = null;
      baseRef.current = current;
      return;
    }
    if (same(current, baseRef.current)) return;
    if (autoRef.current && timerRef.current == null) {
      // Server auditinin avtomatik tənzimləməsi (məs. mcq_grid) — istifadəçi addımı deyil:
      // yeni başlanğıc kimi qəbul et, redo/undo zəncirinə toxunma.
      autoRef.current = false;
      baseRef.current = current;
      return;
    }
    clearTimer();
    timerRef.current = window.setTimeout(commit, COMMIT_DEBOUNCE_MS);
    return clearTimer;
  }, [current.config, current.fields, current.mcq, current.answerKey, enabled, commit]);

  const undo = useCallback(() => {
    commit();
    const prev = pastRef.current[pastRef.current.length - 1];
    if (!prev) return false;
    pastRef.current = pastRef.current.slice(0, -1);
    futureRef.current = [...futureRef.current, baseRef.current];
    targetRef.current = prev;
    baseRef.current = prev;
    restoreRef.current(prev);
    bump();
    return true;
  }, [commit]);

  const redo = useCallback(() => {
    commit();
    const next = futureRef.current[futureRef.current.length - 1];
    if (!next) return false;
    futureRef.current = futureRef.current.slice(0, -1);
    pastRef.current = [...pastRef.current, baseRef.current];
    targetRef.current = next;
    baseRef.current = next;
    restoreRef.current(next);
    bump();
    return true;
  }, [commit]);

  /** Yükləmə/saxlamadan sonra: cari vəziyyət yeni başlanğıcdır, tarixçə təmizlənir. */
  const resetBaseline = useCallback(() => {
    clearTimer();
    pastRef.current = [];
    futureRef.current = [];
    targetRef.current = null;
    baseRef.current = curRef.current;
    bump();
  }, []);

  /** Növbəti dəyişiklik avtomatikdir (istifadəçi etməyib) — tarixçə addımı yaratma. */
  const markAutoChange = useCallback(() => {
    autoRef.current = true;
    if (autoTimerRef.current != null) window.clearTimeout(autoTimerRef.current);
    autoTimerRef.current = window.setTimeout(() => {
      autoRef.current = false;
      autoTimerRef.current = null;
    }, 1000);
  }, []);

  useEffect(
    () => () => {
      clearTimer();
      if (autoTimerRef.current != null) window.clearTimeout(autoTimerRef.current);
    },
    [],
  );

  return {
    undo,
    redo,
    resetBaseline,
    markAutoChange,
    canUndo: pastRef.current.length > 0,
    canRedo: futureRef.current.length > 0,
  };
}
