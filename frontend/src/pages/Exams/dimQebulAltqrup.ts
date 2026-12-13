/** DİM qəbul II mərhələ — ixtisas qrupu / altqrup məntiqi (rəsmi elan). */

export type DimQebulGroupId = "I" | "II" | "III" | "IV";

export type DimAltqrupOption = {
  id: string;
  label: string;
  /** scoring profile slug */
  slug: string;
  /** qısa fənn siyahısı (UI) */
  subjects: string[];
  /** əlavə imtahan fənni (məs. DT+TC → Coğrafiya) */
  extraSubjects?: string[];
  hint?: string;
};

export type DimQebulGroup = {
  id: DimQebulGroupId;
  label: string;
  /** Altqrup seçimi yoxdursa false */
  hasAltqrup: boolean;
  altqrups: DimAltqrupOption[];
  note?: string;
};

/**
 * DİM 2025/2026:
 * - I: RK və ya Rİ — yalnız biri
 * - II / IV: altqrup yoxdur
 * - III: DT, TC və ya hər ikisi (əlavə Coğrafiya ödənişlə)
 * - V: II mərhələ yoxdur (burada siyahıda deyil)
 */
export const DIM_QEBUL_GROUPS: DimQebulGroup[] = [
  {
    id: "I",
    label: "I ixtisas qrupu",
    hasAltqrup: true,
    note: "Qeydiyyatda RK və Rİ-dən yalnız biri seçilir.",
    altqrups: [
      {
        id: "RK",
        label: "RK",
        slug: "qebul_i",
        subjects: ["Riyaziyyat", "Fizika", "Kimya"],
      },
      {
        id: "RI",
        label: "Rİ",
        slug: "qebul_i_ri",
        subjects: ["Riyaziyyat", "Fizika", "İnformatika"],
      },
    ],
  },
  {
    id: "II",
    label: "II ixtisas qrupu",
    hasAltqrup: false,
    altqrups: [
      {
        id: "-",
        label: "Altqrup yoxdur",
        slug: "qebul_ii",
        subjects: ["Riyaziyyat", "Coğrafiya", "Tarix"],
      },
    ],
  },
  {
    id: "III",
    label: "III ixtisas qrupu",
    hasAltqrup: true,
    note: "DT və TC birlikdə seçiləndə Coğrafiya əlavə imtahan fənni olur.",
    altqrups: [
      {
        id: "DT",
        label: "DT",
        slug: "qebul_iii_dt",
        subjects: ["Azərbaycan (rus) dili", "Tarix", "Ədəbiyyat"],
      },
      {
        id: "TC",
        label: "TC",
        slug: "qebul_iii_tc",
        subjects: ["Azərbaycan (rus) dili", "Tarix", "Coğrafiya"],
      },
      {
        id: "DT+TC",
        label: "DT + TC",
        slug: "qebul_iii_dt_tc",
        subjects: ["Azərbaycan (rus) dili", "Tarix", "Ədəbiyyat"],
        extraSubjects: ["Coğrafiya"],
        hint: "Əlavə Coğrafiya (4×30 = 120 sual sınağı)",
      },
    ],
  },
  {
    id: "IV",
    label: "IV ixtisas qrupu",
    hasAltqrup: false,
    altqrups: [
      {
        id: "-",
        label: "Altqrup yoxdur",
        slug: "qebul_iv",
        subjects: ["Biologiya", "Kimya", "Fizika"],
      },
    ],
  },
];

export function dimGroupById(id: string | null | undefined): DimQebulGroup | null {
  if (!id) return null;
  return DIM_QEBUL_GROUPS.find((g) => g.id === id) ?? null;
}

export function dimAltqrupBySlug(slug: string | null | undefined): {
  group: DimQebulGroup;
  alt: DimAltqrupOption;
} | null {
  if (!slug) return null;
  for (const group of DIM_QEBUL_GROUPS) {
    const alt = group.altqrups.find((a) => a.slug === slug);
    if (alt) return { group, alt };
  }
  return null;
}

export function dimSelectionFromFormulaConfig(fc: Record<string, unknown> | null | undefined): {
  groupId: DimQebulGroupId | null;
  altqrupId: string | null;
} {
  if (!fc || typeof fc !== "object") return { groupId: null, altqrupId: null };
  const slug = String(fc.slug || "").trim();
  const bySlug = dimAltqrupBySlug(slug);
  if (bySlug) {
    return { groupId: bySlug.group.id, altqrupId: bySlug.alt.id };
  }
  const g = String(fc.ixtisas_qrup || "").trim().toUpperCase() as DimQebulGroupId;
  const group = dimGroupById(g);
  if (!group) return { groupId: null, altqrupId: null };
  const rawAlt = fc.altqrup;
  const altId =
    rawAlt == null || rawAlt === ""
      ? group.altqrups[0]?.id ?? null
      : String(rawAlt).trim();
  return { groupId: group.id, altqrupId: altId };
}
