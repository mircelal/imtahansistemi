import type { Course } from "../../api/courses";

export type StudentsFilterState = {
  courseId: number | "";
  search: string;
  hasLogin: "" | "yes" | "no";
  sort: string;
  order: "asc" | "desc";
  pageSize: number;
  examCategory: string;
  gradeLevel: "" | number;
  foreignLanguage: "" | "ingilis" | "alman" | "fransiz" | "rus";
  section: "" | "az" | "rus";
};

type Props = {
  courses: Course[];
  isAdmin: boolean;
  filters: StudentsFilterState;
  examTypeOptions: Array<{ slug: string; label: string }>;
  onChange: (next: Partial<StudentsFilterState>) => void;
};

const inputCls =
  "min-h-11 rounded-[12px] border-0 bg-[#e8e8ed] px-3.5 text-[15px] text-[#1d1d1f] outline-none placeholder:text-[#8e8e93] focus:bg-white focus:ring-4 focus:ring-[#007aff]/20";

const GRADES = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11];

export default function StudentsFilters({ courses, isAdmin, filters, examTypeOptions, onChange }: Props) {
  const extraActive =
    filters.hasLogin !== "" ||
    filters.sort !== "full_name" ||
    filters.order !== "asc" ||
    filters.pageSize !== 50 ||
    (isAdmin && filters.courseId !== "");

  return (
    <div className="space-y-3">
      <input
        type="search"
        placeholder="Ad, FIN və ya imtahan…"
        aria-label="Axtarış"
        className={`w-full ${inputCls}`}
        value={filters.search}
        onChange={(e) => onChange({ search: e.target.value })}
      />

      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <select
          className={inputCls}
          aria-label="İmtahan növü"
          value={filters.examCategory}
          onChange={(e) => onChange({ examCategory: e.target.value })}
        >
          <option value="">İmtahan növü: hamısı</option>
          {examTypeOptions.map((t) => (
            <option key={t.slug} value={t.slug}>
              {t.label}
            </option>
          ))}
        </select>
        <select
          className={inputCls}
          aria-label="Sinif"
          value={filters.gradeLevel === "" ? "" : String(filters.gradeLevel)}
          onChange={(e) => onChange({ gradeLevel: e.target.value === "" ? "" : Number(e.target.value) })}
        >
          <option value="">Sinif: hamısı</option>
          {GRADES.map((g) => (
            <option key={g} value={g}>
              {g}-ci sinif
            </option>
          ))}
        </select>
        <select
          className={inputCls}
          aria-label="Xarici dil"
          value={filters.foreignLanguage}
          onChange={(e) =>
            onChange({ foreignLanguage: e.target.value as StudentsFilterState["foreignLanguage"] })
          }
        >
          <option value="">Xarici dil: hamısı</option>
          <option value="ingilis">İngilis</option>
          <option value="alman">Alman</option>
          <option value="fransiz">Fransız</option>
          <option value="rus">Rus</option>
        </select>
        <select
          className={inputCls}
          aria-label="Bölmə"
          value={filters.section}
          onChange={(e) => onChange({ section: e.target.value as StudentsFilterState["section"] })}
        >
          <option value="">Bölmə: hamısı</option>
          <option value="az">Azərbaycan</option>
          <option value="rus">Rus</option>
        </select>
      </div>

      <details className="group rounded-[20px] bg-white px-4 shadow-[0_1px_2px_rgb(0_0_0/0.06)]">
        <summary className="flex cursor-pointer list-none items-center justify-between gap-3 py-3 text-[15px] font-medium text-[#1d1d1f] [&::-webkit-details-marker]:hidden">
          <span>
            Filterlər
            {extraActive ? <span className="ml-1 font-normal text-[#6e6e73]">· aktiv</span> : null}
          </span>
          <span className="text-[13px] font-normal text-[#007aff] group-open:hidden">Göstər</span>
          <span className="hidden text-[13px] font-normal text-[#007aff] group-open:inline">Gizlət</span>
        </summary>
        <div className="grid gap-3 border-t border-[#f2f2f7] pb-4 pt-3 sm:grid-cols-2 lg:grid-cols-5">
          {isAdmin ? (
            <select
              className={inputCls}
              aria-label="Kurs"
              value={filters.courseId === "" ? "" : String(filters.courseId)}
              onChange={(e) => onChange({ courseId: e.target.value === "" ? "" : Number(e.target.value) })}
            >
              <option value="">Bütün kurslar</option>
              {courses.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </select>
          ) : (
            <select
              className={inputCls}
              aria-label="Kurs"
              value={filters.courseId === "" ? "" : String(filters.courseId)}
              onChange={(e) => onChange({ courseId: Number(e.target.value) })}
            >
              {courses.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </select>
          )}

          <select
            className={inputCls}
            aria-label="Kabinet"
            value={filters.hasLogin}
            onChange={(e) => onChange({ hasLogin: e.target.value as StudentsFilterState["hasLogin"] })}
          >
            <option value="">Kabinet: hamısı</option>
            <option value="yes">Kabineti var</option>
            <option value="no">Kabineti yox</option>
          </select>

          <select
            className={inputCls}
            aria-label="Sıralama"
            value={filters.sort}
            onChange={(e) => onChange({ sort: e.target.value })}
          >
            <option value="full_name">Ad üzrə</option>
            <option value="student_number">Kod üzrə</option>
            <option value="created_at">Qeydiyyat tarixi</option>
            <option value="last_result_at">Son nəticə</option>
          </select>

          <select
            className={inputCls}
            aria-label="Sıra"
            value={filters.order}
            onChange={(e) => onChange({ order: e.target.value as "asc" | "desc" })}
          >
            <option value="asc">Artan</option>
            <option value="desc">Azalan</option>
          </select>

          <select
            className={inputCls}
            aria-label="Səhifə ölçüsü"
            value={filters.pageSize}
            onChange={(e) => onChange({ pageSize: Number(e.target.value) })}
          >
            <option value={25}>25 / səhifə</option>
            <option value={50}>50 / səhifə</option>
            <option value={100}>100 / səhifə</option>
          </select>
        </div>
      </details>
    </div>
  );
}
