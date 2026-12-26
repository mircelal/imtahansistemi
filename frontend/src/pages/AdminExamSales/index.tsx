import { useMemo, useState } from "react";
import { Navigate, useSearchParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  getAdminExamSaleStats,
  listAdminExamSaleApplications,
  listAdminExamSaleListings,
  type ExamSaleAdminListing,
} from "../../api/adminCourseExamSales";
import { getApiErrorMessage } from "../../api/answerSheets";
import { listCourses } from "../../api/courses";
import {
  cancelCourseExamApplication,
  confirmCourseExamApplication,
  patchCourseExamListing,
  rejectCourseExamApplication,
} from "../../api/courseExamSales";
import { listExamSessions } from "../../api/examSessions";
import { listAreas, listRegions } from "../../api/regions";
import { getPublicSettings } from "../../api/settings";
import Badge from "../../components/ui/Badge";
import Button from "../../components/ui/Button";
import EmptyState from "../../components/ui/EmptyState";
import PageHeader from "../../components/ui/PageHeader";
import { examTypeLabel } from "../bookletSales/hierarchy";
import { formatDateTime } from "../../utils/dateFormat";
import AdminBookletSalesPage from "../AdminBookletSales";
import ExamSalePublishPanel from "../AdminBookletSales/ExamSalePublishPanel";

type SectionId = "b2c" | "pdf";
type TabId = "publish" | "overview" | "listings" | "applications";

function statusLabel(status: string) {
  if (status === "pending") return "Gözləyir";
  if (status === "confirmed") return "Təsdiqlənib";
  if (status === "rejected") return "Rədd";
  if (status === "cancelled") return "Ləğv";
  return status;
}

function statusVariant(status: string): "success" | "warning" | "error" | "neutral" {
  if (status === "confirmed") return "success";
  if (status === "pending") return "warning";
  if (status === "rejected") return "error";
  return "neutral";
}

function money(n: number, currency = "AZN") {
  return `${Number(n || 0).toFixed(2)} ${currency}`;
}

export default function AdminExamSalesPage() {
  const qc = useQueryClient();
  const [searchParams, setSearchParams] = useSearchParams();
  const sectionParam: SectionId = searchParams.get("section") === "pdf" ? "pdf" : "b2c";
  const [tab, setTab] = useState<TabId>("publish");
  const [courseId, setCourseId] = useState<number | "">("");
  const [sessionId, setSessionId] = useState<number | "">("");
  const [regionId, setRegionId] = useState<number | "">("");
  const [areaId, setAreaId] = useState<number | "">("");
  const [examType, setExamType] = useState("");
  const [gradeLevel, setGradeLevel] = useState<number | "">("");
  const [activeFilter, setActiveFilter] = useState<"all" | "active" | "inactive">("all");
  const [appStatus, setAppStatus] = useState<string>("");
  const [q, setQ] = useState("");
  const [includeFin, setIncludeFin] = useState(false);
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [actionErr, setActionErr] = useState<string | null>(null);

  const flagQ = useQuery({
    queryKey: ["settings", "public"],
    queryFn: getPublicSettings,
    staleTime: 60_000,
  });
  const b2cOn = Boolean(flagQ.data?.course_exam_b2c_sales_enabled);
  const bookletOn = Boolean(flagQ.data?.booklet_course_sales_enabled);
  const flagOn = b2cOn;

  const coursesQ = useQuery({
    queryKey: ["courses"],
    queryFn: listCourses,
    enabled: flagOn,
  });
  const sessionsQ = useQuery({
    queryKey: ["exam-sessions"],
    queryFn: () => listExamSessions(),
    enabled: flagOn,
  });
  const regionsQ = useQuery({
    queryKey: ["regions"],
    queryFn: listRegions,
    enabled: flagOn,
  });
  const areasQ = useQuery({
    queryKey: ["areas", regionId],
    queryFn: () => listAreas(Number(regionId)),
    enabled: flagOn && regionId !== "",
  });

  const statsQ = useQuery({
    queryKey: ["admin-exam-sales-stats"],
    queryFn: getAdminExamSaleStats,
    enabled: flagOn,
    retry: false,
  });

  const listingParams = useMemo(
    () => ({
      course_id: courseId === "" ? undefined : Number(courseId),
      session_id: sessionId === "" ? undefined : Number(sessionId),
      region_id: regionId === "" ? undefined : Number(regionId),
      area_id: areaId === "" ? undefined : Number(areaId),
      exam_type_slug: examType || undefined,
      grade_level: gradeLevel === "" ? undefined : Number(gradeLevel),
      is_active:
        activeFilter === "all" ? undefined : activeFilter === "active" ? true : false,
      q: q.trim() || undefined,
    }),
    [courseId, sessionId, regionId, areaId, examType, gradeLevel, activeFilter, q],
  );

  const listingsQ = useQuery({
    queryKey: ["admin-exam-sales-listings", listingParams],
    queryFn: () => listAdminExamSaleListings(listingParams),
    enabled: flagOn && tab === "listings",
    retry: false,
  });

  const appParams = useMemo(
    () => ({
      status: appStatus || undefined,
      course_id: courseId === "" ? undefined : Number(courseId),
      session_id: sessionId === "" ? undefined : Number(sessionId),
      region_id: regionId === "" ? undefined : Number(regionId),
      area_id: areaId === "" ? undefined : Number(areaId),
      q: q.trim() || undefined,
      include_fin: includeFin || undefined,
      date_from: dateFrom ? `${dateFrom}T00:00:00` : undefined,
      date_to: dateTo ? `${dateTo}T23:59:59` : undefined,
    }),
    [appStatus, courseId, sessionId, regionId, areaId, q, includeFin, dateFrom, dateTo],
  );

  const appsQ = useQuery({
    queryKey: ["admin-exam-sales-apps", appParams],
    queryFn: () => listAdminExamSaleApplications(appParams),
    enabled: flagOn && tab === "applications",
    retry: false,
  });

  const sellingQ = useQuery({
    queryKey: ["admin-exam-sales-selling"],
    queryFn: () => listAdminExamSaleListings({ is_active: true, limit: 500 }),
    enabled: flagOn && tab === "overview",
    retry: false,
  });

  const invalidateSales = async () => {
    await Promise.all([
      qc.invalidateQueries({ queryKey: ["admin-exam-sales-stats"] }),
      qc.invalidateQueries({ queryKey: ["admin-exam-sales-listings"] }),
      qc.invalidateQueries({ queryKey: ["admin-exam-sales-apps"] }),
      qc.invalidateQueries({ queryKey: ["admin-exam-sales-selling"] }),
    ]);
  };

  const listingMut = useMutation({
    mutationFn: ({ id, is_active }: { id: number; is_active: boolean }) =>
      patchCourseExamListing(id, { is_active }),
    onSuccess: async () => {
      setActionErr(null);
      await invalidateSales();
    },
    onError: (e) => setActionErr(getApiErrorMessage(e)),
  });
  const confirmMut = useMutation({
    mutationFn: (id: number) => confirmCourseExamApplication(id),
    onSuccess: async () => {
      setActionErr(null);
      await invalidateSales();
    },
    onError: (e) => setActionErr(getApiErrorMessage(e)),
  });
  const rejectMut = useMutation({
    mutationFn: (id: number) => rejectCourseExamApplication(id, "Admin rəddi"),
    onSuccess: async () => {
      setActionErr(null);
      await invalidateSales();
    },
    onError: (e) => setActionErr(getApiErrorMessage(e)),
  });
  const cancelMut = useMutation({
    mutationFn: (id: number) => cancelCourseExamApplication(id, "Admin ləğvi"),
    onSuccess: async () => {
      setActionErr(null);
      await invalidateSales();
    },
    onError: (e) => setActionErr(getApiErrorMessage(e)),
  });

  const sellingCourses = useMemo(() => {
    const map = new Map<
      number,
      { course_id: number; course_name: string; region: string; listings: ExamSaleAdminListing[] }
    >();
    for (const row of sellingQ.data ?? []) {
      const cur = map.get(row.course_id) ?? {
        course_id: row.course_id,
        course_name: row.course_name ?? `Kurs ${row.course_id}`,
        region: [row.region_name, row.area_name].filter(Boolean).join(" / "),
        listings: [],
      };
      cur.listings.push(row);
      map.set(row.course_id, cur);
    }
    return [...map.values()].sort((a, b) => a.course_name.localeCompare(b.course_name));
  }, [sellingQ.data]);

  if (flagQ.isSuccess && !b2cOn && !bookletOn) {
    return <Navigate to="/" replace />;
  }

  const activeSection: SectionId =
    b2cOn && bookletOn ? sectionParam : bookletOn && !b2cOn ? "pdf" : "b2c";

  const setSection = (next: SectionId) => {
    const p = new URLSearchParams(searchParams);
    if (next === "pdf") p.set("section", "pdf");
    else p.delete("section");
    setSearchParams(p, { replace: true });
  };

  const stats = statsQ.data;
  const tabs: { id: TabId; label: string }[] = [
    { id: "publish", label: "Yarat və yayımla" },
    { id: "overview", label: "Ümumi" },
    { id: "listings", label: "Listinglər" },
    { id: "applications", label: "Müraciətlər" },
  ];

  return (
    <div className="page-container-wide space-y-6">
      <PageHeader
        title="İmtahan satışları"
        subtitle="İmtahan yayımlama, B2C müraciət/listing monitorinqi və kurslara PDF kitabça satışı."
      />

      {b2cOn && bookletOn ? (
        <div
          role="tablist"
          aria-label="Satış bölmələri"
          className="inline-flex rounded-[14px] border border-black/10 bg-white p-1 shadow-xs"
        >
          <button
            type="button"
            role="tab"
            aria-selected={activeSection === "b2c"}
            onClick={() => setSection("b2c")}
            className={`min-h-10 rounded-[10px] px-4 text-[14px] font-semibold transition ${
              activeSection === "b2c"
                ? "bg-[#1d1d1f] text-white shadow-xs"
                : "text-[#6e6e73] hover:text-[#1d1d1f]"
            }`}
          >
            İmtahan satışı (B2C)
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={activeSection === "pdf"}
            onClick={() => setSection("pdf")}
            className={`min-h-10 rounded-[10px] px-4 text-[14px] font-semibold transition ${
              activeSection === "pdf"
                ? "bg-[#1d1d1f] text-white shadow-xs"
                : "text-[#6e6e73] hover:text-[#1d1d1f]"
            }`}
          >
            PDF kitabça satışı (B2B)
          </button>
        </div>
      ) : null}

      {activeSection === "pdf" ? <AdminBookletSalesPage embedded /> : null}

      {activeSection === "b2c" ? (
        <>
          <nav aria-label="B2C bölmələri" className="flex h-11 max-w-lg gap-1 rounded-[12px] bg-[#e8e8ed] p-1">
            {tabs.map((t) => {
              const active = tab === t.id;
              return (
                <button
                  key={t.id}
                  type="button"
                  onClick={() => setTab(t.id)}
                  className={`min-h-9 flex-1 rounded-[10px] px-3 text-center text-[15px] font-semibold transition ${
                    active ? "bg-white text-[#1d1d1f] shadow-sm" : "text-[#6e6e73] hover:bg-white/60"
                  }`}
                >
                  {t.label}
                </button>
              );
            })}
          </nav>

          {tab === "publish" ? <ExamSalePublishPanel /> : null}

      {tab !== "overview" && tab !== "publish" ? (
        <div className="flex flex-wrap gap-3">
          <input
            className="min-h-10 min-w-[12rem] flex-1 rounded-xl border border-black/10 bg-white px-3 text-sm"
            placeholder="Axtarış"
            value={q}
            onChange={(e) => setQ(e.target.value)}
          />
          <select
            className="min-h-10 rounded-xl border border-black/10 bg-white px-3 text-sm"
            value={courseId}
            onChange={(e) => setCourseId(e.target.value ? Number(e.target.value) : "")}
          >
            <option value="">Bütün kurslar</option>
            {(coursesQ.data ?? []).map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </select>
          <select
            className="min-h-10 rounded-xl border border-black/10 bg-white px-3 text-sm"
            value={sessionId}
            onChange={(e) => setSessionId(e.target.value ? Number(e.target.value) : "")}
          >
            <option value="">Bütün sessiyalar</option>
            {(sessionsQ.data ?? []).map((s) => (
              <option key={s.id} value={s.id}>
                {s.title}
              </option>
            ))}
          </select>
          <select
            className="min-h-10 rounded-xl border border-black/10 bg-white px-3 text-sm"
            value={regionId}
            onChange={(e) => {
              setRegionId(e.target.value ? Number(e.target.value) : "");
              setAreaId("");
            }}
          >
            <option value="">Bütün regionlar</option>
            {(regionsQ.data ?? []).map((r) => (
              <option key={r.id} value={r.id}>
                {r.name}
              </option>
            ))}
          </select>
          <select
            className="min-h-10 rounded-xl border border-black/10 bg-white px-3 text-sm"
            value={areaId}
            onChange={(e) => setAreaId(e.target.value ? Number(e.target.value) : "")}
            disabled={regionId === ""}
          >
            <option value="">Bütün ərazilər</option>
            {(areasQ.data ?? []).map((a) => (
              <option key={a.id} value={a.id}>
                {a.name}
              </option>
            ))}
          </select>
          {tab === "listings" ? (
            <>
              <select
                className="min-h-10 rounded-xl border border-black/10 bg-white px-3 text-sm"
                value={examType}
                onChange={(e) => setExamType(e.target.value)}
              >
                <option value="">Bütün növlər</option>
                <option value="buraxilis">Buraxılış</option>
                <option value="blok">Blok</option>
                <option value="dim">DİM</option>
                <option value="qebul">Qəbul</option>
                <option value="custom">Digər</option>
              </select>
              <select
                className="min-h-10 rounded-xl border border-black/10 bg-white px-3 text-sm"
                value={gradeLevel}
                onChange={(e) => setGradeLevel(e.target.value ? Number(e.target.value) : "")}
              >
                <option value="">Bütün siniflər</option>
                {[1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11].map((g) => (
                  <option key={g} value={g}>
                    {g}-ci sinif
                  </option>
                ))}
              </select>
              <select
                className="min-h-10 rounded-xl border border-black/10 bg-white px-3 text-sm"
                value={activeFilter}
                onChange={(e) => setActiveFilter(e.target.value as typeof activeFilter)}
              >
                <option value="all">Aktiv + deaktiv</option>
                <option value="active">Yalnız aktiv</option>
                <option value="inactive">Yalnız deaktiv</option>
              </select>
            </>
          ) : null}
          {tab === "applications" ? (
            <>
              <select
                className="min-h-10 rounded-xl border border-black/10 bg-white px-3 text-sm"
                value={appStatus}
                onChange={(e) => setAppStatus(e.target.value)}
              >
                <option value="">Bütün statuslar</option>
                <option value="pending">Pending</option>
                <option value="confirmed">Confirmed</option>
                <option value="rejected">Rejected</option>
                <option value="cancelled">Cancelled</option>
              </select>
              <input
                type="date"
                className="min-h-10 rounded-xl border border-black/10 bg-white px-3 text-sm"
                value={dateFrom}
                onChange={(e) => setDateFrom(e.target.value)}
                aria-label="Tarixdən"
              />
              <input
                type="date"
                className="min-h-10 rounded-xl border border-black/10 bg-white px-3 text-sm"
                value={dateTo}
                onChange={(e) => setDateTo(e.target.value)}
                aria-label="Tarixədək"
              />
              <label className="flex items-center gap-2 text-sm text-[#6e6e73]">
                <input
                  type="checkbox"
                  checked={includeFin}
                  onChange={(e) => setIncludeFin(e.target.checked)}
                />
                FIN göstər
              </label>
            </>
          ) : null}
        </div>
      ) : null}

      {tab === "overview" ? (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {[
            ["Aktiv satışdakı imtahanlar", stats?.active_listings],
            ["Satış edən kurslar", stats?.selling_courses],
            ["Gələn müraciətlər", stats?.applications_total],
            ["Təsdiqlənmiş iştirakçılar", stats?.confirmed_participants],
            ["Pending", stats?.pending_applications],
            ["Rejected", stats?.rejected_applications],
            ["Cancelled", stats?.cancelled_applications],
          ].map(([label, value]) => (
            <div key={String(label)} className="rounded-2xl border border-black/5 bg-white p-4 shadow-sm">
              <div className="text-sm text-[#6e6e73]">{label}</div>
              <div className="mt-1 text-2xl font-semibold tabular-nums">{value ?? "—"}</div>
            </div>
          ))}
          <div className="rounded-2xl border border-dashed border-black/10 bg-[#fafafa] p-4 sm:col-span-2 lg:col-span-3">
            <p className="text-sm text-[#6e6e73]">
              Mənbə: <code>{stats?.source ?? "course_exam_b2c"}</code>. Bu rəqəmlər kassa, resale və
              B2B PDF satışlarına qarışdırılmır və gəlir kimi göstərilmir.
            </p>
          </div>
        </div>
      ) : null}

      {tab === "overview" ? (
        sellingQ.isLoading ? (
          <p className="text-sm text-[#6e6e73]">Satış edən kurslar yüklənir…</p>
        ) : !sellingCourses.length ? (
          <EmptyState title="Aktiv satış yoxdur" description="Hazırda imtahan satışı aparan kurs yoxdur." />
        ) : (
          <div className="space-y-3">
            <h2 className="text-base font-semibold">Satış edən kurslar</h2>
            {sellingCourses.map((c) => (
              <div key={c.course_id} className="rounded-2xl border border-black/5 bg-white p-4">
                <div className="flex flex-wrap items-baseline justify-between gap-2">
                  <div className="font-semibold">{c.course_name}</div>
                  <div className="text-sm text-[#6e6e73]">{c.region || "Yerləşmə yoxdur"}</div>
                </div>
                <div className="mt-2 space-y-1 text-sm">
                  {c.listings.map((row) => (
                    <div key={row.listing_id} className="flex flex-wrap justify-between gap-2 text-[#3a3a3c]">
                      <span>
                        {row.session_title ?? row.session_id} · {examTypeLabel(row.exam_type_slug)} ·{" "}
                        {row.grade_level ?? "—"}-ci sinif · {row.exam_title}
                      </span>
                      <span className="tabular-nums">{money(row.default_price_amount, row.currency)}</span>
                    </div>
                  ))}
                </div>
              </div>
            ))}
          </div>
        )
      ) : null}

      {actionErr ? <p className="text-sm text-[#ff3b30]">{actionErr}</p> : null}

      {tab === "listings" ? (
        listingsQ.isLoading ? (
          <p className="text-sm text-[#6e6e73]">Yüklənir…</p>
        ) : !(listingsQ.data ?? []).length ? (
          <EmptyState title="Listing yoxdur" description="Filtrlərə uyğun listing tapılmadı." />
        ) : (
          <div className="overflow-x-auto rounded-2xl border border-black/5 bg-white">
            <table className="min-w-full text-left text-sm">
              <thead className="border-b border-black/5 text-[#6e6e73]">
                <tr>
                  <th className="px-3 py-2 font-medium">Kurs</th>
                  <th className="px-3 py-2 font-medium">İmtahan</th>
                  <th className="px-3 py-2 font-medium">Sessiya</th>
                  <th className="px-3 py-2 font-medium">Region</th>
                  <th className="px-3 py-2 font-medium">Qiymət</th>
                  <th className="px-3 py-2 font-medium">Sinif qiymətləri</th>
                  <th className="px-3 py-2 font-medium">Status</th>
                  <th className="px-3 py-2 font-medium">Müdaxilə</th>
                </tr>
              </thead>
              <tbody>
                {(listingsQ.data ?? []).map((row) => (
                  <tr key={row.listing_id} className="border-b border-black/5 last:border-0">
                    <td className="px-3 py-2">{row.course_name}</td>
                    <td className="px-3 py-2">
                      <div>{row.exam_title}</div>
                      <div className="text-xs text-[#6e6e73]">{row.exam_type_slug}</div>
                    </td>
                    <td className="px-3 py-2">{row.session_title ?? row.session_id}</td>
                    <td className="px-3 py-2">
                      {[row.region_name, row.area_name].filter(Boolean).join(" / ") || "—"}
                    </td>
                    <td className="px-3 py-2 tabular-nums">
                      {money(row.default_price_amount, row.currency)}
                    </td>
                    <td className="px-3 py-2 text-xs">
                      {(row.grade_prices ?? []).length
                        ? row.grade_prices
                            .map((g) => `${g.grade_level}: ${money(g.resolved_price_amount, row.currency)}`)
                            .join(", ")
                        : "—"}
                    </td>
                    <td className="px-3 py-2">
                      <div className="flex flex-wrap gap-1">
                        <Badge variant={row.is_active ? "success" : "neutral"}>
                          {row.is_active ? "Aktiv" : "Deaktiv"}
                        </Badge>
                        {!row.entitlement_valid ? (
                          <Badge variant="error">Hüquq yox</Badge>
                        ) : null}
                      </div>
                    </td>
                    <td className="px-3 py-2">
                      <Button
                        size="sm"
                        variant={row.is_active ? "danger" : "secondary"}
                        disabled={listingMut.isPending}
                        onClick={() =>
                          listingMut.mutate({ id: row.listing_id, is_active: !row.is_active })
                        }
                      >
                        {row.is_active ? "Deaktiv et" : "Aktiv et"}
                      </Button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )
      ) : null}

      {tab === "applications" ? (
        appsQ.isLoading ? (
          <p className="text-sm text-[#6e6e73]">Yüklənir…</p>
        ) : !(appsQ.data ?? []).length ? (
          <EmptyState title="Müraciət yoxdur" description="Filtrlərə uyğun müraciət tapılmadı." />
        ) : (
          <div className="overflow-x-auto rounded-2xl border border-black/5 bg-white">
            <table className="min-w-full text-left text-sm">
              <thead className="border-b border-black/5 text-[#6e6e73]">
                <tr>
                  <th className="px-3 py-2 font-medium">Şagird</th>
                  <th className="px-3 py-2 font-medium">Kurs / İmtahan</th>
                  <th className="px-3 py-2 font-medium">Qiymət</th>
                  <th className="px-3 py-2 font-medium">Status</th>
                  <th className="px-3 py-2 font-medium">Tarix / icraçı</th>
                  <th className="px-3 py-2 font-medium">Müdaxilə</th>
                </tr>
              </thead>
              <tbody>
                {(appsQ.data ?? []).map((row) => {
                  const actor =
                    row.status === "confirmed"
                      ? row.confirmed_by_name
                      : row.status === "rejected"
                        ? row.rejected_by_name
                        : row.status === "cancelled"
                          ? row.cancelled_by_name
                          : null;
                  const when =
                    row.status === "confirmed"
                      ? row.confirmed_at
                      : row.status === "rejected"
                        ? row.rejected_at
                        : row.status === "cancelled"
                          ? row.cancelled_at
                          : row.created_at;
                  return (
                    <tr key={row.id} className="border-b border-black/5 last:border-0">
                      <td className="px-3 py-2">
                        <div>{row.student_full_name}</div>
                        <div className="text-xs text-[#6e6e73]">
                          Sinif {row.grade_level}
                          {includeFin && row.fin_code ? ` · FIN ${row.fin_code}` : ""}
                        </div>
                      </td>
                      <td className="px-3 py-2">
                        <div>{row.course_name}</div>
                        <div className="text-xs text-[#6e6e73]">
                          {row.exam_title}
                          {row.session_title ? ` · ${row.session_title}` : ""}
                          {row.region_name ? ` · ${row.region_name}` : ""}
                          {row.area_name ? ` / ${row.area_name}` : ""}
                        </div>
                      </td>
                      <td className="px-3 py-2 tabular-nums">
                        {money(row.price_amount, row.currency)}
                      </td>
                      <td className="px-3 py-2">
                        <Badge variant={statusVariant(row.status)}>{statusLabel(row.status)}</Badge>
                        {row.reject_reason || row.cancel_reason ? (
                          <div className="mt-1 text-xs text-[#6e6e73]">
                            {row.reject_reason || row.cancel_reason}
                          </div>
                        ) : null}
                      </td>
                      <td className="px-3 py-2 text-xs text-[#6e6e73]">
                        <div>{when ? formatDateTime(when) : "—"}</div>
                        {actor ? <div>{actor}</div> : null}
                        <div className="mt-1">mənbə: {row.source}</div>
                      </td>
                      <td className="px-3 py-2">
                        <div className="flex flex-wrap gap-1">
                          {row.status === "pending" ? (
                            <>
                              <Button
                                size="sm"
                                disabled={confirmMut.isPending}
                                onClick={() => confirmMut.mutate(row.id)}
                              >
                                Təsdiq
                              </Button>
                              <Button
                                size="sm"
                                variant="danger"
                                disabled={rejectMut.isPending}
                                onClick={() => rejectMut.mutate(row.id)}
                              >
                                Rədd
                              </Button>
                            </>
                          ) : null}
                          {row.status === "pending" || row.status === "confirmed" ? (
                            <Button
                              size="sm"
                              variant="secondary"
                              disabled={cancelMut.isPending}
                              onClick={() => cancelMut.mutate(row.id)}
                            >
                              Ləğv
                            </Button>
                          ) : null}
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )
      ) : null}
        </>
      ) : null}
    </div>
  );
}
