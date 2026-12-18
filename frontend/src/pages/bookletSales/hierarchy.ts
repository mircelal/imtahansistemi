/** Sessiya → imtahan növü → sinif → PDF iyerarxiyası. */

export type HierarchyLeaf = {
  id: number;
  title: string;
  grade_level: number;
  exam_type_slug: string;
  session_id: number;
  language_section?: string | null;
  is_published?: boolean;
  has_pdf?: boolean;
  price_amount?: number;
  currency?: string;
  offer_id?: number;
  is_active?: boolean;
};

export type GradeGroup = {
  grade_level: number;
  items: HierarchyLeaf[];
};

export type TypeGroup = {
  exam_type_slug: string;
  grades: GradeGroup[];
};

export type SessionGroup = {
  session_id: number;
  types: TypeGroup[];
};

export function examTypeLabel(slug: string): string {
  const map: Record<string, string> = {
    buraxilis: "Buraxılış",
    blok: "Blok",
    dim: "DİM",
    qebul: "Qəbul",
    custom: "Digər",
  };
  return map[slug] ?? slug;
}

export function groupCatalogHierarchy<T extends HierarchyLeaf>(items: T[]): SessionGroup[] {
  const bySession = new Map<number, T[]>();
  for (const it of items) {
    const list = bySession.get(it.session_id) ?? [];
    list.push(it);
    bySession.set(it.session_id, list);
  }
  const sessions = [...bySession.entries()].sort((a, b) => a[0] - b[0]);
  return sessions.map(([session_id, sessionItems]) => {
    const byType = new Map<string, T[]>();
    for (const it of sessionItems) {
      const list = byType.get(it.exam_type_slug) ?? [];
      list.push(it);
      byType.set(it.exam_type_slug, list);
    }
    const types = [...byType.entries()]
      .sort((a, b) => a[0].localeCompare(b[0]))
      .map(([exam_type_slug, typeItems]) => {
        const byGrade = new Map<number, T[]>();
        for (const it of typeItems) {
          const list = byGrade.get(it.grade_level) ?? [];
          list.push(it);
          byGrade.set(it.grade_level, list);
        }
        const grades = [...byGrade.entries()]
          .sort((a, b) => a[0] - b[0])
          .map(([grade_level, gradeItems]) => ({
            grade_level,
            items: [...gradeItems].sort((a, b) => a.title.localeCompare(b.title)),
          }));
        return { exam_type_slug, grades };
      });
    return { session_id, types };
  });
}

export function orderStatusAz(status: string | undefined): string {
  if (status === "pending") return "Gözləyir";
  if (status === "confirmed") return "Təsdiqlənib";
  if (status === "cancelled") return "Ləğv edilib";
  return status ?? "—";
}

export function canManageBookletSales(role: string | undefined): boolean {
  return role === "admin" || role === "manager";
}

export function canViewBookletPdfs(role: string | undefined): boolean {
  return role === "admin" || role === "manager" || role === "operator";
}

export function showBookletSalesNav(flagOn: boolean, role: string | undefined): boolean {
  return Boolean(flagOn) && canViewBookletPdfs(role);
}
