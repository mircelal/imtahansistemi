import DOMPurify from "dompurify";
import katex from "katex";
import { useEffect, useRef } from "react";
import "katex/dist/katex.min.css";

type Props = {
  html: string;
  className?: string;
};

/**
 * Saxlanılmış HTML-i təhlükəsiz göstərir (sual mətni, variant mətnləri)
 * və data-tex / data-tex-display span-larını KaTeX ilə render edir.
 */
export function SafeHtml({ html, className }: Props) {
  const ref = useRef<HTMLDivElement>(null);
  const clean = DOMPurify.sanitize(html || "", {
    USE_PROFILES: { html: true, svg: true, svgFilters: false },
    ADD_ATTR: ["data-tex", "data-tex-display"],
    FORBID_TAGS: ["foreignObject", "script", "iframe", "object", "embed"],
  });

  useEffect(() => {
    const root = ref.current;
    if (!root) return;
    root.querySelectorAll("[data-tex]").forEach((el) => {
      const tex = el.getAttribute("data-tex") || "";
      try {
        katex.render(tex, el as HTMLElement, { throwOnError: false, displayMode: false });
      } catch {
        (el as HTMLElement).textContent = tex;
      }
    });
    root.querySelectorAll("[data-tex-display]").forEach((el) => {
      const tex = el.getAttribute("data-tex-display") || "";
      try {
        katex.render(tex, el as HTMLElement, { throwOnError: false, displayMode: true });
      } catch {
        (el as HTMLElement).textContent = tex;
      }
    });
  }, [clean]);

  return (
    <div
      ref={ref}
      className={[
        "bank-html max-w-none text-sm leading-relaxed [&_p]:my-1 [&_img]:max-w-full [&_img]:h-auto [&_svg]:my-2 [&_svg]:max-w-full [&_svg]:h-auto [&_table]:border-collapse [&_td]:border [&_td]:border-slate-200 [&_td]:px-2 [&_td]:py-1 [&_ul]:my-1 [&_ul]:list-disc [&_ul]:pl-6 [&_ol]:my-1 [&_ol]:list-decimal [&_ol]:pl-6",
        className ?? ""
      ].join(" ")}
      dangerouslySetInnerHTML={{ __html: clean }}
    />
  );
}
