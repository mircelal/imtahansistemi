/** Fənn seçimi: imtahan/bank siyahısı + özün yaz (custom). */

export type SubjectOption = {
  code: string;
  title: string;
};

type Props = {
  value: string;
  options: SubjectOption[];
  onChange: (code: string) => void;
  label?: string;
  className?: string;
  inputClassName?: string;
  labelClassName?: string;
  allowEmpty?: boolean;
};

const CUSTOM = "__custom__";

export default function ExamSubjectCodeSelect({
  value,
  options,
  onChange,
  label = "Fənn",
  className,
  inputClassName,
  labelClassName,
  allowEmpty = true,
}: Props) {
  const known = options.filter((o) => o.code.trim().length > 0);
  const inList = known.some((o) => o.code === value);
  const mode = !value && allowEmpty ? "" : inList ? value : CUSTOM;
  const selectValue = mode === CUSTOM ? CUSTOM : value;

  return (
    <div className={className}>
      <label className={labelClassName}>
        {label}
        <select
          className={inputClassName}
          value={selectValue}
          onChange={(e) => {
            const v = e.target.value;
            if (v === CUSTOM) {
              onChange(value && !inList ? value : "");
              return;
            }
            onChange(v);
          }}
        >
          {allowEmpty ? <option value="">— seçin —</option> : null}
          {known.map((o) => (
            <option key={o.code} value={o.code}>
              {o.title && o.title !== o.code ? `${o.title} (${o.code})` : o.code}
            </option>
          ))}
          <option value={CUSTOM}>Digər — özün yaz…</option>
        </select>
      </label>
      {selectValue === CUSTOM ? (
        <label className={`${labelClassName ?? ""} mt-1.5`}>
          Fənn kodu (özün yaz)
          <input
            className={inputClassName}
            value={value}
            placeholder="məs. riyaz / az_dil"
            onChange={(e) => onChange(e.target.value.trim())}
          />
        </label>
      ) : null}
    </div>
  );
}

export function slugSubjectCode(name: string): string {
  const raw = name
    .trim()
    .toLowerCase()
    .replace(/ə/g, "e")
    .replace(/ı/g, "i")
    .replace(/ö/g, "o")
    .replace(/ü/g, "u")
    .replace(/ç/g, "c")
    .replace(/ş/g, "s")
    .replace(/ğ/g, "g")
    .replace(/[^a-z0-9]+/g, "_")
    .replace(/^_|_$/g, "");
  return raw.slice(0, 24) || "fenn";
}
