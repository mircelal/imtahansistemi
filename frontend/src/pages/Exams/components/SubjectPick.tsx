import { useEffect, useMemo, useRef, useState } from "react";
import { BOOK_SUBJECTS, subjectLabel, type BookSector, type BookSubject } from "../../../api/aiBrainBooks";

type Pick = BookSubject | "" | "other";

function fold(text: string) {
  return text
    .replace(/İ/g, "i")
    .replace(/I/g, "i")
    .replace(/ı/g, "i")
    .toLowerCase()
    .replace(/ə/g, "e")
    .replace(/ö/g, "o")
    .replace(/ü/g, "u")
    .replace(/ğ/g, "g")
    .replace(/ş/g, "s")
    .replace(/ç/g, "c");
}

export default function SubjectPick({
  value,
  sector,
  onChange,
  className,
  emptyLabel = "Bütün fənlər",
  allowEmpty = true,
  allowOther = false,
  ariaLabel = "Fənn",
}: {
  value: Pick;
  sector: BookSector | "";
  onChange: (value: Pick) => void;
  className: string;
  emptyLabel?: string;
  allowEmpty?: boolean;
  allowOther?: boolean;
  ariaLabel?: string;
}) {
  const box = useRef<HTMLDivElement>(null);
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const label =
    value === "other" ? "Təyin olunmayıb" : value ? subjectLabel(value, sector || "az") : emptyLabel;

  const options = useMemo(() => {
    const rows: { id: Pick; label: string }[] = [];
    if (allowEmpty) rows.push({ id: "", label: emptyLabel });
    for (const code of BOOK_SUBJECTS) rows.push({ id: code, label: subjectLabel(code, sector || "az") });
    if (allowOther) rows.push({ id: "other", label: "Təyin olunmayıb" });
    const q = fold(query.trim());
    return q ? rows.filter((row) => fold(row.label).includes(q)) : rows;
  }, [allowEmpty, allowOther, emptyLabel, query, sector]);

  useEffect(() => {
    if (!open) return;
    const close = (e: MouseEvent) => {
      if (!box.current?.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", close);
    return () => document.removeEventListener("mousedown", close);
  }, [open]);

  const choose = (id: Pick) => {
    onChange(id);
    setQuery("");
    setOpen(false);
  };

  return (
    <div ref={box} className="relative">
      <input
        className={className}
        role="combobox"
        aria-expanded={open}
        aria-label={ariaLabel}
        placeholder="Fənn adı yaz…"
        value={open ? query : label}
        onFocus={() => {
          setQuery("");
          setOpen(true);
        }}
        onChange={(e) => {
          setQuery(e.target.value);
          setOpen(true);
        }}
        onKeyDown={(e) => {
          if (e.key === "Escape") setOpen(false);
          if (e.key === "Enter" && options[0]) {
            e.preventDefault();
            choose(options[0].id);
          }
        }}
      />
      {open ? (
        <ul className="absolute z-30 mt-1 max-h-64 min-w-[220px] overflow-auto rounded-[10px] bg-white py-1 shadow-lg ring-1 ring-slate-200">
          {options.length === 0 ? <li className="px-3 py-2 text-[13px] text-[#6e6e73]">Fənn tapılmadı</li> : null}
          {options.map((row) => (
            <li key={row.id || "all"}>
              <button
                type="button"
                className={`block w-full px-3 py-1.5 text-left text-[13px] hover:bg-[#f2f2f7] ${row.id === value ? "font-semibold text-[#007aff]" : "text-[#1d1d1f]"}`}
                onMouseDown={(e) => e.preventDefault()}
                onClick={() => choose(row.id)}
              >
                {row.label}
              </button>
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}
