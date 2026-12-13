/** Apple-inspired compact form tokens for exam flows */
export const examInput =
  "mt-1 min-h-11 w-full rounded-[12px] border-0 bg-[#e8e8ed] px-3.5 text-[15px] text-[#1d1d1f] outline-none transition placeholder:text-[#8e8e93] focus:bg-white focus:ring-4 focus:ring-[#007aff]/20";

export const examInputCompact =
  "min-h-10 w-full rounded-[10px] border-0 bg-[#e8e8ed] px-3 text-[15px] text-[#1d1d1f] outline-none transition focus:bg-white focus:ring-4 focus:ring-[#007aff]/20";

export const examLabel = "block text-[13px] font-medium text-[#6e6e73]";

export const examSection =
  "overflow-hidden rounded-2xl bg-white shadow-sm ring-1 ring-slate-200/70";

export const examSectionHeader =
  "border-b border-slate-100/80 px-4 py-3 sm:px-5";

export const examSectionBody = "px-4 py-4 sm:px-5 sm:py-4";

export const examSectionTitle = "text-[15px] font-semibold tracking-tight text-slate-900";

export const examSectionHint = "mt-0.5 text-[12px] leading-snug text-slate-500";

export const examDivider = "my-3 h-px bg-slate-100";

export const examPrimaryBtn =
  "inline-flex min-h-11 items-center justify-center rounded-[12px] bg-[#007aff] px-5 text-[15px] font-semibold text-white transition hover:bg-[#0066d6] active:scale-[0.98] disabled:opacity-40";

export const examSecondaryBtn =
  "inline-flex min-h-11 items-center justify-center rounded-[12px] bg-[#e8e8ed] px-4 text-[15px] font-medium text-[#1d1d1f] transition hover:bg-[#dcdcde] active:scale-[0.98]";

export function examFieldGrid(cols = 2) {
  return cols === 3
    ? "grid gap-3 sm:grid-cols-3"
    : cols === 4
      ? "grid gap-3 sm:grid-cols-2 lg:grid-cols-4"
      : "grid gap-3 sm:grid-cols-2";
}
