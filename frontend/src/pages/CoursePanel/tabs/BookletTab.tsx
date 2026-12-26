import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import axios from "axios";
import { useMemo, useState, type FormEvent } from "react";
import {
  createBookletEntry,
  downloadBookletCoversPdf,
  getBookletSummary,
  listBookletEntries,
  type BookletMode,
  type BookletSection,
  type CourseBookletEntry,
  type CourseBookletSummaryCell,
} from "../../../api/courses";
import { examTypeLabelsMap, listExamTypes } from "../../../api/examTypes";
import { hig } from "../../../design/tokens";
import { useAuthStore } from "../../../store/authStore";

const fieldClass =
  "min-h-11 w-full rounded-[10px] border-0 bg-[#e8e8ed] px-3 text-[17px] text-[#1d1d1f] outline-none focus:ring-2 focus:ring-[#007aff]/30 disabled:opacity-70";
const primaryBtn =
  "inline-flex min-h-11 items-center justify-center rounded-[12px] bg-[#007aff] px-4 text-[17px] font-semibold text-white disabled:opacity-50";
const secondaryBtn =
  "inline-flex min-h-11 items-center justify-center rounded-[12px] bg-[#e8e8ed] px-4 text-[15px] font-semibold text-[#007aff] disabled:opacity-50";

const GRADES = Array.from({ length: 11 }, (_, i) => i + 1);
const SECTION_LABEL: Record<BookletSection, string> = {
  az: "Azərbaycan",
  rus: "Rus",
};

function errDetail(e: unknown, fallback: string): string {
  if (axios.isAxiosError(e)) {
    const d = e.response?.data as { detail?: string | { msg: string }[] } | undefined;
    if (typeof d?.detail === "string") return d.detail;
    if (Array.isArray(d?.detail) && d.detail[0]?.msg) return d.detail[0].msg;
  }
  if (e instanceof Error) return e.message;
  return fallback;
}

function modeLabel(mode: BookletMode) {
  if (mode === "both") return "Adsız + Adlı";
  return mode === "named" ? "Adlı" : "Adsız";
}

function entryTitle(row: CourseBookletEntry) {
  if (row.mode === "named") {
    return [row.last_name, row.first_name, row.father_name].filter(Boolean).join(" ") || "—";
  }
  return row.display_name || "Adsız";
}

function groupCells(cells: CourseBookletSummaryCell[]) {
  const bySection = new Map<BookletSection, Map<number, CourseBookletSummaryCell[]>>();
  for (const sec of ["az", "rus"] as BookletSection[]) {
    bySection.set(sec, new Map());
  }
  for (const c of cells) {
    const grades = bySection.get(c.language_section) ?? new Map();
    const list = grades.get(c.grade_level) ?? [];
    list.push(c);
    grades.set(c.grade_level, list);
    bySection.set(c.language_section, grades);
  }
  return bySection;
}

type Props = {
  courseId: number;
  bookletMode: BookletMode;
  bookletUnitPrice: number;
  canWrite: boolean;
};

export default function BookletTab({ courseId, bookletMode, bookletUnitPrice, canWrite }: Props) {
  const qc = useQueryClient();
  const user = useAuthStore((s) => s.user);
  const isStaff = user?.role === "admin" || user?.role === "manager" || user?.role === "operator";

  const [grade, setGrade] = useState(1);
  const [section, setSection] = useState<BookletSection>("az");
  const [entryModeChoice, setEntryModeChoice] = useState<"named" | "anonymous">("anonymous");
  const [examTypeSlug, setExamTypeSlug] = useState("");
  const [blockCode, setBlockCode] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [firstName, setFirstName] = useState("");
  const [lastName, setLastName] = useState("");
  const [fatherName, setFatherName] = useState("");
  const [finCode, setFinCode] = useState("");
  const [formError, setFormError] = useState<string | null>(null);
  const [formOk, setFormOk] = useState<string | null>(null);

  const [filterGrade, setFilterGrade] = useState<number | "all">("all");
  const [filterSection, setFilterSection] = useState<BookletSection | "all">("all");
  const [pdfBusy, setPdfBusy] = useState(false);

  const typesQ = useQuery({
    queryKey: ["exam-types", "active"],
    queryFn: () => listExamTypes({ active_only: true }),
  });
  const labels = useMemo(() => examTypeLabelsMap(typesQ.data ?? []), [typesQ.data]);

  const summaryQ = useQuery({
    queryKey: ["booklet-summary", courseId],
    queryFn: () => getBookletSummary(courseId),
  });

  const entriesQ = useQuery({
    queryKey: ["booklet-entries", courseId, filterGrade, filterSection],
    queryFn: () =>
      listBookletEntries(courseId, {
        grade: filterGrade === "all" ? undefined : filterGrade,
        section: filterSection === "all" ? undefined : filterSection,
      }),
  });

  const activeMode = summaryQ.data?.booklet_mode ?? bookletMode;
  const effectiveEntryMode: "named" | "anonymous" =
    activeMode === "both" ? entryModeChoice : activeMode;

  const selectedType = (typesQ.data ?? []).find((t) => t.slug === examTypeSlug);
  const needsBlock = selectedType?.slug === "blok";

  const createMut = useMutation({
    mutationFn: () =>
      createBookletEntry(courseId, {
        mode: effectiveEntryMode,
        grade_level: grade,
        language_section: section,
        exam_type_slug: examTypeSlug,
        block_code: needsBlock ? blockCode.trim() || null : null,
        display_name: effectiveEntryMode === "anonymous" ? displayName.trim() || null : null,
        first_name: effectiveEntryMode === "named" ? firstName.trim() || null : null,
        last_name: effectiveEntryMode === "named" ? lastName.trim() || null : null,
        father_name: effectiveEntryMode === "named" ? fatherName.trim() || null : null,
        fin_code: effectiveEntryMode === "named" ? finCode.trim().toUpperCase() || null : null,
      }),
    onSuccess: async () => {
      setFormError(null);
      setFormOk("Qeydiyyat saxlanıldı");
      setDisplayName("");
      setFirstName("");
      setLastName("");
      setFatherName("");
      setFinCode("");
      setBlockCode("");
      await qc.invalidateQueries({ queryKey: ["booklet-summary", courseId] });
      await qc.invalidateQueries({ queryKey: ["booklet-entries", courseId] });
    },
    onError: (e) => {
      setFormOk(null);
      setFormError(errDetail(e, "Qeydiyyat alınmadı"));
    },
  });

  const onSubmit = (e: FormEvent) => {
    e.preventDefault();
    setFormError(null);
    setFormOk(null);
    if (!examTypeSlug) {
      setFormError("İmtahan növü seçin");
      return;
    }
    if (needsBlock && !blockCode.trim()) {
      setFormError("Blok üçün alt-blok yazın");
      return;
    }
    if (effectiveEntryMode === "named") {
      if (!firstName.trim() || !lastName.trim() || !fatherName.trim()) {
        setFormError("Ad, soyad və ata adı məcburidir");
        return;
      }
      if (!/^[A-Za-z0-9]{7}$/.test(finCode.trim())) {
        setFormError("FİN 7 simvol olmalıdır");
        return;
      }
    }
    createMut.mutate();
  };

  const onDownloadPdf = async () => {
    setPdfBusy(true);
    try {
      await downloadBookletCoversPdf(courseId, {
        grade: filterGrade === "all" ? undefined : filterGrade,
        section: filterSection === "all" ? undefined : filterSection,
      });
    } catch (e) {
      setFormError(errDetail(e, "PDF endirilmədi"));
    } finally {
      setPdfBusy(false);
    }
  };

  const grouped = useMemo(() => groupCells(summaryQ.data?.cells ?? []), [summaryQ.data]);
  const activePrice = summaryQ.data?.booklet_unit_price ?? bookletUnitPrice;

  return (
    <div className="space-y-6">
      <section className={`${hig.card} p-5`}>
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <p className={hig.kicker}>Kitabça qeydiyyatı</p>
            <h2 className="mt-1 text-[20px] font-semibold tracking-tight text-[#1d1d1f]">
              {modeLabel(activeMode)} · {Number(activePrice).toFixed(2)} AZN
            </h2>
            <p className="mt-1 text-[14px] text-[#6e6e73]">
              Rejim və qiymət yalnız administrator tərəfindən dəyişilir. Cəmi:{" "}
              <span className="font-semibold tabular-nums text-[#1d1d1f]">
                {summaryQ.data?.total ?? "—"}
              </span>
            </p>
          </div>
        </div>
      </section>

      {canWrite ? (
        <section className={`${hig.card} p-5`}>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-[17px] font-semibold text-[#1d1d1f]">Yeni qeydiyyat</h3>
            {activeMode === "both" ? (
              <div className="inline-flex rounded-[10px] bg-[#e8e8ed] p-0.5 text-[13px] font-semibold">
                {(["anonymous", "named"] as const).map((m) => (
                  <button
                    key={m}
                    type="button"
                    onClick={() => setEntryModeChoice(m)}
                    className={`rounded-[8px] px-3 py-1 transition ${
                      entryModeChoice === m ? "bg-white text-[#1d1d1f] shadow-sm" : "text-[#6e6e73]"
                    }`}
                  >
                    {m === "named" ? "Adlı" : "Adsız"}
                  </button>
                ))}
              </div>
            ) : null}
          </div>
          <form className="mt-4 grid gap-3 sm:grid-cols-2" onSubmit={onSubmit}>
            {effectiveEntryMode === "named" ? (
              <>
                <div>
                  <label className="hig-label">Soyad</label>
                  <input className={fieldClass} value={lastName} onChange={(e) => setLastName(e.target.value)} />
                </div>
                <div>
                  <label className="hig-label">Ad</label>
                  <input className={fieldClass} value={firstName} onChange={(e) => setFirstName(e.target.value)} />
                </div>
                <div>
                  <label className="hig-label">Ata adı</label>
                  <input
                    className={fieldClass}
                    value={fatherName}
                    onChange={(e) => setFatherName(e.target.value)}
                  />
                </div>
                <div>
                  <label className="hig-label">FİN</label>
                  <input
                    className={fieldClass}
                    maxLength={7}
                    value={finCode}
                    onChange={(e) => setFinCode(e.target.value.toUpperCase())}
                    placeholder="7 simvol"
                  />
                </div>
              </>
            ) : (
              <div className="sm:col-span-2">
                <label className="hig-label">Ad (istəyə bağlı)</label>
                <input
                  className={fieldClass}
                  value={displayName}
                  onChange={(e) => setDisplayName(e.target.value)}
                  placeholder="Adsız qeydiyyat üçün boş buraxıla bilər"
                />
              </div>
            )}

            <div>
              <label className="hig-label">Sinif</label>
              <select
                className={fieldClass}
                value={grade}
                onChange={(e) => setGrade(Number(e.target.value))}
              >
                {GRADES.map((g) => (
                  <option key={g} value={g}>
                    {g}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="hig-label">Bölmə</label>
              <select
                className={fieldClass}
                value={section}
                onChange={(e) => setSection(e.target.value as BookletSection)}
              >
                <option value="az">Azərbaycan</option>
                <option value="rus">Rus</option>
              </select>
            </div>
            <div>
              <label className="hig-label">İmtahan növü</label>
              <select
                className={fieldClass}
                value={examTypeSlug}
                onChange={(e) => setExamTypeSlug(e.target.value)}
              >
                <option value="">Seçin…</option>
                {(typesQ.data ?? []).map((t) => (
                  <option key={t.id} value={t.slug}>
                    {t.label}
                  </option>
                ))}
              </select>
            </div>
            {needsBlock ? (
              <div>
                <label className="hig-label">Alt-blok</label>
                <input
                  className={fieldClass}
                  value={blockCode}
                  onChange={(e) => setBlockCode(e.target.value)}
                  placeholder="məs. 1"
                />
              </div>
            ) : null}

            <div className="sm:col-span-2 flex flex-wrap items-center gap-3 pt-1">
              <button type="submit" className={primaryBtn} disabled={createMut.isPending}>
                {createMut.isPending ? "Saxlanılır…" : "Saxla"}
              </button>
              <span className="text-[14px] tabular-nums text-[#6e6e73]">
                Qiymət: {Number(activePrice).toFixed(2)} AZN
              </span>
            </div>
            {formError ? <p className="sm:col-span-2 text-[14px] text-[#ff3b30]">{formError}</p> : null}
            {formOk ? <p className="sm:col-span-2 text-[14px] text-[#34c759]">{formOk}</p> : null}
          </form>
        </section>
      ) : null}

      <section className={`${hig.card} p-5`}>
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <h3 className="text-[17px] font-semibold text-[#1d1d1f]">Siyahı və üzlük PDF</h3>
            <p className="mt-1 text-[13px] text-[#6e6e73]">
              Bölmə üzrə siniflər: əvvəl Azərbaycan 1–11, sonra Rus.
            </p>
          </div>
          {isStaff ? (
            <button type="button" className={secondaryBtn} disabled={pdfBusy} onClick={onDownloadPdf}>
              {pdfBusy ? "Hazırlanır…" : "PDF endir"}
            </button>
          ) : null}
        </div>

        <div className="mt-4 flex flex-wrap gap-3">
          <div>
            <label className="hig-label">Sinif filtri</label>
            <select
              className={fieldClass}
              value={filterGrade === "all" ? "all" : String(filterGrade)}
              onChange={(e) => {
                const v = e.target.value;
                setFilterGrade(v === "all" ? "all" : Number(v));
              }}
            >
              <option value="all">Hamısı</option>
              {GRADES.map((g) => (
                <option key={g} value={g}>
                  {g}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="hig-label">Bölmə filtri</label>
            <select
              className={fieldClass}
              value={filterSection}
              onChange={(e) => setFilterSection(e.target.value as BookletSection | "all")}
            >
              <option value="all">Hamısı</option>
              <option value="az">Azərbaycan</option>
              <option value="rus">Rus</option>
            </select>
          </div>
        </div>

        <div className="mt-5 space-y-4">
          {(["az", "rus"] as BookletSection[]).map((sec) => {
            const grades = grouped.get(sec);
            if (!grades || grades.size === 0) return null;
            return (
              <div key={sec}>
                <p className="text-[13px] font-semibold uppercase tracking-[0.04em] text-[#86868b]">
                  {SECTION_LABEL[sec]}
                </p>
                <ul className="mt-2 space-y-1.5">
                  {GRADES.map((g) => {
                    const cells = grades.get(g);
                    if (!cells?.length) return null;
                    const total = cells.reduce((s, c) => s + c.count, 0);
                    return (
                      <li
                        key={`${sec}-${g}`}
                        className="rounded-[12px] bg-[#f2f2f7] px-3 py-2 text-[14px] text-[#1d1d1f]"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-semibold">
                            {g}. sinif · {total}
                          </span>
                          {isStaff ? (
                            <button
                              type="button"
                              className="text-[13px] font-medium text-[#007aff]"
                              onClick={() => {
                                setFilterGrade(g);
                                setFilterSection(sec);
                              }}
                            >
                              Filtrlə
                            </button>
                          ) : null}
                        </div>
                        <ul className="mt-1 space-y-0.5 text-[13px] text-[#6e6e73]">
                          {cells.map((c) => (
                            <li key={`${c.exam_type_slug}-${c.block_code ?? ""}`}>
                              {labels[c.exam_type_slug] ?? c.exam_type_slug}
                              {c.block_code ? ` · Blok ${c.block_code}` : ""} — {c.count}
                            </li>
                          ))}
                        </ul>
                      </li>
                    );
                  })}
                </ul>
              </div>
            );
          })}
          {!summaryQ.isLoading && (summaryQ.data?.total ?? 0) === 0 ? (
            <p className="text-[14px] text-[#6e6e73]">Hələ qeydiyyat yoxdur.</p>
          ) : null}
        </div>

        <div className="mt-6 overflow-x-auto">
          <table className="min-w-full text-left text-[14px]">
            <thead>
              <tr className="border-b border-[#f2f2f7] text-[12px] font-medium uppercase tracking-[0.04em] text-[#86868b]">
                <th className="px-2 py-2 font-medium">Şagird</th>
                <th className="px-2 py-2 font-medium">Sinif</th>
                <th className="px-2 py-2 font-medium">Bölmə</th>
                <th className="px-2 py-2 font-medium">Növ</th>
                <th className="px-2 py-2 font-medium">Qiymət</th>
              </tr>
            </thead>
            <tbody>
              {(entriesQ.data ?? []).map((row) => (
                <tr key={row.id} className="border-b border-[#f2f2f7]">
                  <td className="px-2 py-2.5 text-[#1d1d1f]">
                    <div className="font-medium">{entryTitle(row)}</div>
                    {row.mode === "named" && row.fin_code ? (
                      <div className="text-[12px] text-[#86868b]">FİN {row.fin_code}</div>
                    ) : null}
                  </td>
                  <td className="px-2 py-2.5 tabular-nums">{row.grade_level}</td>
                  <td className="px-2 py-2.5">{SECTION_LABEL[row.language_section]}</td>
                  <td className="px-2 py-2.5">
                    {labels[row.exam_type_slug] ?? row.exam_type_slug}
                    {row.block_code ? ` · ${row.block_code}` : ""}
                  </td>
                  <td className="px-2 py-2.5 tabular-nums">{Number(row.unit_price).toFixed(2)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {entriesQ.isLoading ? <p className="mt-2 text-[14px] text-[#6e6e73]">Yüklənir…</p> : null}
          {!entriesQ.isLoading && (entriesQ.data?.length ?? 0) === 0 ? (
            <p className="mt-2 text-[14px] text-[#6e6e73]">Filtrə uyğun sətir yoxdur.</p>
          ) : null}
        </div>
      </section>
    </div>
  );
}
