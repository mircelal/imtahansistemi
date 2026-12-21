import { DIM_QEBUL_GROUPS, type DimQebulGroupId } from "../dimQebulAltqrup";

export type GradeQebulSelection = {
  group: DimQebulGroupId | "";
  altqrup: string;
};

type Props = {
  grades: number[];
  value: Record<string, GradeQebulSelection>;
  onChange: (next: Record<string, GradeQebulSelection>) => void;
  disabled?: boolean;
};

/** BLOK: hər sinif üçün ixtisas qrupu + altqrup */
export default function BlokQebulByGrade({ grades, value, onChange, disabled }: Props) {
  const sorted = [...grades].sort((a, b) => a - b);

  const setGrade = (g: number, patch: Partial<GradeQebulSelection>) => {
    const key = String(g);
    const prev = value[key] ?? { group: "", altqrup: "" };
    const next = { ...prev, ...patch };
    const groupMeta = DIM_QEBUL_GROUPS.find((x) => x.id === next.group);
    if (patch.group != null) {
      next.altqrup = groupMeta?.altqrups[0]?.id ?? "";
    }
    onChange({ ...value, [key]: next });
  };

  if (sorted.length === 0) return null;

  return (
    <div className="rounded-[14px] bg-[#f2f2f7]/80 px-3.5 py-3 ring-1 ring-slate-200/70">
      <p className="text-[11px] font-semibold uppercase tracking-wide text-[#6e6e73]">
        Qəbul (ixtisas qrupları) · sinif üzrə
      </p>
      <p className="mt-1 text-[12px] text-[#6e6e73]">
        Bal DİM qəbul II qaydası ilə hesablanır: fənlər sırası ilə 1.5 / 1.5 / 1 çəki, cəmi 400. Şagirdin
        qrupu əvvəl kartdakı «Qrup / Alt qrup»dan, sonra biletindən götürülür; ikisi də yoxdursa burada
        sinif üçün seçilən istifadə olunur. Heç biri yoxdursa hər fənn 100, cəmi 300.
      </p>
      <ul className="mt-3 space-y-2">
        {sorted.map((g) => {
          const sel = value[String(g)] ?? { group: "" as const, altqrup: "" };
          const groupMeta = DIM_QEBUL_GROUPS.find((x) => x.id === sel.group);
          return (
            <li
              key={g}
              className="flex flex-wrap items-end gap-2 rounded-[10px] bg-white px-2.5 py-2"
            >
              <span className="min-w-[4.5rem] pb-1.5 text-[13px] font-semibold text-[#1d1d1f]">
                {g}-ci sinif
              </span>
              <label className="min-w-[140px] flex-1 text-[11px] font-medium text-[#6e6e73]">
                Blok (qrup)
                <select
                  className="mt-0.5 w-full rounded-md bg-[#f2f2f7] px-2 py-1.5 text-[13px] text-[#1d1d1f] outline-none focus:ring-2 focus:ring-[#007aff]/30"
                  value={sel.group}
                  disabled={disabled}
                  onChange={(e) =>
                    setGrade(g, { group: e.target.value as DimQebulGroupId | "" })
                  }
                >
                  <option value="">Seçin</option>
                  {DIM_QEBUL_GROUPS.map((gr) => (
                    <option key={gr.id} value={gr.id}>
                      {gr.label}
                    </option>
                  ))}
                </select>
              </label>
              {groupMeta && groupMeta.hasAltqrup ? (
                <label className="min-w-[120px] flex-1 text-[11px] font-medium text-[#6e6e73]">
                  Altblok
                  <select
                    className="mt-0.5 w-full rounded-md bg-[#f2f2f7] px-2 py-1.5 text-[13px] text-[#1d1d1f] outline-none focus:ring-2 focus:ring-[#007aff]/30"
                    value={sel.altqrup}
                    disabled={disabled}
                    onChange={(e) => setGrade(g, { altqrup: e.target.value })}
                  >
                    {groupMeta.altqrups.map((a) => (
                      <option key={a.id} value={a.id}>
                        {a.label}
                        {a.subjects.length ? ` · ${a.subjects.join(", ")}` : ""}
                      </option>
                    ))}
                  </select>
                </label>
              ) : groupMeta ? (
                <p className="pb-1.5 text-[12px] text-[#8e8e93]">
                  {groupMeta.altqrups[0]?.subjects.join(", ") || "Altblok yoxdur"}
                </p>
              ) : null}
            </li>
          );
        })}
      </ul>
    </div>
  );
}
