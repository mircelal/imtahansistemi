import { COURSE_MENU_GROUPS } from "../../components/layout/courseMenu";

type Props = {
  value: string[];
  onChange: (next: string[]) => void;
  disabled?: boolean;
  /** Yalnız verilmiş menyu açarları göstərilir (məs: menecerin özünə açıq menyular). */
  allowedKeys?: string[];
  description?: string;
};

const ALL_KEYS = COURSE_MENU_GROUPS.flatMap((g) => g.items.map((i) => i.key));

export default function CourseMenuPermissionsField({
  value,
  onChange,
  disabled,
  allowedKeys,
  description,
}: Props) {
  const allowedSet = allowedKeys !== undefined ? new Set(allowedKeys) : null;
  const groups = allowedSet
    ? COURSE_MENU_GROUPS.map((g) => ({ ...g, items: g.items.filter((i) => allowedSet.has(i.key)) })).filter(
        (g) => g.items.length > 0,
      )
    : COURSE_MENU_GROUPS;
  const visibleKeys = allowedSet ? ALL_KEYS.filter((k) => allowedSet.has(k)) : ALL_KEYS;

  const selected = new Set(value);
  const allOn = visibleKeys.length > 0 && visibleKeys.every((k) => selected.has(k));

  function toggle(key: string, on: boolean) {
    const next = new Set(selected);
    if (on) next.add(key);
    else next.delete(key);
    onChange(visibleKeys.filter((k) => next.has(k)));
  }

  function setGroup(keys: string[], on: boolean) {
    const next = new Set(selected);
    for (const k of keys) {
      if (on) next.add(k);
      else next.delete(k);
    }
    onChange(visibleKeys.filter((k) => next.has(k)));
  }

  if (visibleKeys.length === 0) {
    return (
      <p className="rounded-[12px] bg-[#f2f2f7] px-3.5 py-3 text-[13px] text-[#6e6e73]">
        Bu kurs üçün administrator tərəfindən açıq menyu yoxdur.
      </p>
    );
  }

  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between gap-3">
        <p className="text-[13px] leading-snug text-[#6e6e73]">
          {description ?? "Menecer və operator yalnız açılan menyuları görür. İdarə paneli həmişə açıqdır."}
        </p>
        <button
          type="button"
          disabled={disabled}
          className="shrink-0 text-[14px] font-medium text-[#007aff] disabled:opacity-50"
          onClick={() => onChange(allOn ? [] : visibleKeys)}
        >
          {allOn ? "Hamısını bağla" : "Hamısını aç"}
        </button>
      </div>
      {groups.map((group) => {
        const keys = group.items.map((i) => i.key);
        const groupOn = keys.every((k) => selected.has(k));
        return (
          <div key={group.id} className="overflow-hidden rounded-[12px] bg-[#f2f2f7]">
            <div className="flex min-h-11 items-center justify-between gap-3 px-3.5">
              <span className="text-[13px] font-semibold uppercase tracking-[0.06em] text-[#6e6e73]">
                {group.label}
              </span>
              <button
                type="button"
                disabled={disabled}
                className="text-[13px] font-medium text-[#007aff] disabled:opacity-50"
                onClick={() => setGroup(keys, !groupOn)}
              >
                {groupOn ? "Bağla" : "Hamısı"}
              </button>
            </div>
            {group.items.map((item) => (
              <label
                key={item.key}
                className="flex min-h-11 items-center justify-between gap-3 border-t border-[rgb(60_60_67/0.12)] px-3.5"
              >
                <span className="text-[15px] text-[#1d1d1f]">{item.label}</span>
                <input
                  type="checkbox"
                  className="h-5 w-5 accent-[#007aff]"
                  checked={selected.has(item.key)}
                  disabled={disabled}
                  onChange={(e) => toggle(item.key, e.target.checked)}
                />
              </label>
            ))}
          </div>
        );
      })}
    </div>
  );
}
