import { useMemo, useState, type Dispatch, type SetStateAction } from "react";
import { Navigate } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { listCourses } from "../../api/courses";
import { listExamSessions } from "../../api/examSessions";
import {
  archiveBookletCatalog,
  isModuleDisabledError,
  listBookletCatalog,
  listBookletOffers,
  listBookletOrders,
  listMyBookletEntitlements,
  patchBookletCatalogPublish,
  patchBookletOffer,
  upsertBookletOffer,
  type BookletCatalogItem,
} from "../../api/bookletSales";
import { getPublicSettings } from "../../api/settings";
import { getApiErrorMessage } from "../../api/answerSheets";
import PageHeader from "../../components/ui/PageHeader";
import Card from "../../components/ui/Card";
import Button from "../../components/ui/Button";
import Badge from "../../components/ui/Badge";
import EmptyState from "../../components/ui/EmptyState";
import {
  examTypeLabel,
  groupCatalogHierarchy,
  orderStatusAz,
} from "../bookletSales/hierarchy";
import ExamSalePublishPanel from "./ExamSalePublishPanel";

type TabId = "exam-sale" | "catalog" | "offers" | "orders" | "entitlements";

export default function AdminBookletSalesPage() {
  const qc = useQueryClient();
  const [tab, setTab] = useState<TabId>("exam-sale");
  const [sessionFilter, setSessionFilter] = useState<number | "">("");
  const [typeFilter, setTypeFilter] = useState("");
  const [gradeFilter, setGradeFilter] = useState<number | "">("");
  const [courseId, setCourseId] = useState<number | "">("");
  const [priceDraft, setPriceDraft] = useState<Record<number, string>>({});
  const [offerCourse, setOfferCourse] = useState<number | "">("");
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const flagQ = useQuery({
    queryKey: ["settings", "public"],
    queryFn: getPublicSettings,
    staleTime: 60_000,
  });

  const sessionsQ = useQuery({
    queryKey: ["exam-sessions"],
    queryFn: () => listExamSessions(),
    enabled: Boolean(flagQ.data?.booklet_course_sales_enabled),
  });

  const coursesQ = useQuery({
    queryKey: ["courses"],
    queryFn: listCourses,
    enabled: Boolean(flagQ.data?.booklet_course_sales_enabled),
  });

  const catalogQ = useQuery({
    queryKey: ["booklet-catalog", sessionFilter],
    queryFn: () =>
      listBookletCatalog({
        session_id: sessionFilter === "" ? undefined : Number(sessionFilter),
      }),
    enabled: Boolean(flagQ.data?.booklet_course_sales_enabled),
    retry: false,
  });

  const offersQ = useQuery({
    queryKey: ["booklet-offers", courseId],
    queryFn: () =>
      listBookletOffers({
        course_id: courseId === "" ? undefined : Number(courseId),
      }),
    enabled: Boolean(flagQ.data?.booklet_course_sales_enabled) && tab === "offers",
    retry: false,
  });

  const ordersQ = useQuery({
    queryKey: ["booklet-orders", courseId],
    queryFn: () => listBookletOrders(Number(courseId)),
    enabled:
      Boolean(flagQ.data?.booklet_course_sales_enabled) &&
      tab === "orders" &&
      courseId !== "",
    retry: false,
  });

  const entsQ = useQuery({
    queryKey: ["booklet-ents", courseId],
    queryFn: () => listMyBookletEntitlements(Number(courseId)),
    enabled:
      Boolean(flagQ.data?.booklet_course_sales_enabled) &&
      tab === "entitlements" &&
      courseId !== "",
    retry: false,
  });

  const publishMut = useMutation({
    mutationFn: ({ id, on }: { id: number; on: boolean }) => patchBookletCatalogPublish(id, on),
    onSuccess: async () => {
      setMsg("Status yeniləndi");
      setErr(null);
      await qc.invalidateQueries({ queryKey: ["booklet-catalog"] });
    },
    onError: (e) => setErr(getApiErrorMessage(e)),
  });

  const archiveMut = useMutation({
    mutationFn: (id: number) => archiveBookletCatalog(id),
    onSuccess: async () => {
      setMsg("Arxivləndi");
      await qc.invalidateQueries({ queryKey: ["booklet-catalog"] });
    },
    onError: (e) => setErr(getApiErrorMessage(e)),
  });

  const upsertMut = useMutation({
    mutationFn: (p: { catalog_item_id: number; course_id: number; price_amount: number }) =>
      upsertBookletOffer({ ...p, currency: "AZN", is_active: true }),
    onSuccess: async () => {
      setMsg("Qiymət təyin edildi");
      await qc.invalidateQueries({ queryKey: ["booklet-offers"] });
    },
    onError: (e) => setErr(getApiErrorMessage(e)),
  });

  const toggleOfferMut = useMutation({
    mutationFn: ({ id, is_active }: { id: number; is_active: boolean }) =>
      patchBookletOffer(id, { is_active }),
    onSuccess: async () => {
      await qc.invalidateQueries({ queryKey: ["booklet-offers"] });
    },
    onError: (e) => setErr(getApiErrorMessage(e)),
  });

  const sessionName = useMemo(() => {
    const m = new Map<number, string>();
    for (const s of sessionsQ.data ?? []) m.set(s.id, s.title || `Sessiya #${s.id}`);
    return m;
  }, [sessionsQ.data]);

  const filteredCatalog = useMemo(() => {
    let rows = catalogQ.data ?? [];
    if (typeFilter) rows = rows.filter((r) => r.exam_type_slug === typeFilter);
    if (gradeFilter !== "") rows = rows.filter((r) => r.grade_level === Number(gradeFilter));
    return rows;
  }, [catalogQ.data, typeFilter, gradeFilter]);

  const tree = useMemo(() => groupCatalogHierarchy(filteredCatalog), [filteredCatalog]);

  const typeOptions = useMemo(() => {
    const set = new Set((catalogQ.data ?? []).map((r) => r.exam_type_slug));
    return [...set].sort();
  }, [catalogQ.data]);

  const gradeOptions = useMemo(() => {
    const set = new Set((catalogQ.data ?? []).map((r) => r.grade_level));
    return [...set].sort((a, b) => a - b);
  }, [catalogQ.data]);

  if (flagQ.isLoading) {
    return <p className="page-container-wide text-[15px] text-[#6e6e73]">Yüklənir…</p>;
  }
  const bookletOn = Boolean(flagQ.data?.booklet_course_sales_enabled);
  const b2cOn = Boolean(flagQ.data?.course_exam_b2c_sales_enabled);
  if (!bookletOn && !b2cOn) {
    return <Navigate to="/" replace />;
  }
  if (bookletOn && catalogQ.isError && isModuleDisabledError(catalogQ.error) && !b2cOn) {
    return <Navigate to="/" replace />;
  }

  const tabs: { id: TabId; label: string }[] = [
    ...(b2cOn ? [{ id: "exam-sale" as const, label: "İmtahan satışı" }] : []),
    ...(bookletOn
      ? ([
          { id: "catalog" as const, label: "Kataloq" },
          { id: "offers" as const, label: "Təkliflər" },
          { id: "orders" as const, label: "Sifarişlər" },
          { id: "entitlements" as const, label: "Əldə edilənlər" },
        ] as { id: TabId; label: string }[])
      : []),
  ];
  const activeTab = tabs.some((t) => t.id === tab) ? tab : (tabs[0]?.id ?? "catalog");

  return (
    <div className="page-container-wide space-y-5">
      <PageHeader
        title="PDF kitabça satışı"
        subtitle="Sessiya → imtahan növü → sinif → PDF. Kurslara fərdi qiymət təyin edin."
      />

      <nav className="flex gap-1 overflow-x-auto rounded-[12px] bg-[#e8e8ed] p-1">
        {tabs.map((t) => (
          <button
            key={t.id}
            type="button"
            onClick={() => setTab(t.id)}
            className={`min-h-11 flex-1 whitespace-nowrap rounded-[10px] px-3 py-2 text-[13px] font-semibold ${
              activeTab === t.id ? "bg-white text-[#1d1d1f] shadow-sm" : "text-[#6e6e73]"
            }`}
          >
            {t.label}
          </button>
        ))}
      </nav>

      {msg ? (
        <div className="rounded-[14px] bg-[#34c759]/12 px-4 py-3 text-[14px] text-[#1d1d1f]">{msg}</div>
      ) : null}
      {err ? (
        <div className="rounded-[14px] bg-[#ff3b30]/10 px-4 py-3 text-[14px] text-[#1d1d1f]">{err}</div>
      ) : null}

      {activeTab === "exam-sale" ? <ExamSalePublishPanel /> : null}

      {(activeTab === "orders" || activeTab === "entitlements" || activeTab === "offers") && (
        <label className="flex flex-col gap-1 text-[13px] text-[#6e6e73] sm:max-w-xs">
          Kurs
          <select
            className="min-h-11 rounded-[12px] border border-[#d2d2d7] bg-white px-3 text-[15px] text-[#1d1d1f]"
            value={courseId === "" ? "" : String(courseId)}
            onChange={(e) => setCourseId(e.target.value ? Number(e.target.value) : "")}
          >
            <option value="">Hamısı / seçin</option>
            {(coursesQ.data ?? []).map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </select>
        </label>
      )}

      {activeTab === "catalog" && (
        <div className="space-y-4">
          <div className="grid gap-3 sm:grid-cols-3">
            <FilterSelect
              label="Sessiya"
              value={sessionFilter === "" ? "" : String(sessionFilter)}
              onChange={(v) => setSessionFilter(v ? Number(v) : "")}
              options={[
                { value: "", label: "Bütün sessiyalar" },
                ...(sessionsQ.data ?? []).map((s) => ({
                  value: String(s.id),
                  label: s.title || `Sessiya #${s.id}`,
                })),
              ]}
            />
            <FilterSelect
              label="İmtahan növü"
              value={typeFilter}
              onChange={setTypeFilter}
              options={[
                { value: "", label: "Hamısı" },
                ...typeOptions.map((t) => ({ value: t, label: examTypeLabel(t) })),
              ]}
            />
            <FilterSelect
              label="Sinif"
              value={gradeFilter === "" ? "" : String(gradeFilter)}
              onChange={(v) => setGradeFilter(v ? Number(v) : "")}
              options={[
                { value: "", label: "Hamısı" },
                ...gradeOptions.map((g) => ({ value: String(g), label: `${g}-ci sinif` })),
              ]}
            />
          </div>

          {catalogQ.isLoading ? (
            <p className="text-[15px] text-[#6e6e73]">Kataloq yüklənir…</p>
          ) : catalogQ.isError ? (
            <EmptyState title="Kataloq yüklənmədi" description={getApiErrorMessage(catalogQ.error)} />
          ) : tree.length === 0 ? (
            <EmptyState
              title="Kataloq boşdur"
              description="İmtahan PDF yüklənəndə kataloq avtomatik doldurulur."
            />
          ) : (
            tree.map((sess) => (
              <Card key={sess.session_id} padding="none" className="space-y-4 p-4 sm:p-5">
                <h2 className="text-[17px] font-semibold text-[#1d1d1f]">
                  {sessionName.get(sess.session_id) ?? `Sessiya #${sess.session_id}`}
                </h2>
                {sess.types.map((ty) => (
                  <div key={ty.exam_type_slug} className="space-y-3 border-t border-[#e8e8ed] pt-3">
                    <h3 className="text-[15px] font-semibold text-[#007aff]">
                      {examTypeLabel(ty.exam_type_slug)}
                    </h3>
                    {ty.grades.map((gr) => (
                      <div key={gr.grade_level} className="space-y-2">
                        <p className="text-[13px] font-medium text-[#6e6e73]">{gr.grade_level}-ci sinif</p>
                        <ul className="space-y-2">
                          {gr.items.map((item) => (
                            <CatalogRow
                              key={item.id}
                              item={item as BookletCatalogItem}
                              courses={coursesQ.data ?? []}
                              offerCourse={offerCourse}
                              setOfferCourse={setOfferCourse}
                              priceDraft={priceDraft}
                              setPriceDraft={setPriceDraft}
                              onPublish={(on) => publishMut.mutate({ id: item.id, on })}
                              onArchive={() => archiveMut.mutate(item.id)}
                              onSetPrice={() => {
                                if (offerCourse === "") {
                                  setErr("Kurs seçin");
                                  return;
                                }
                                const raw = priceDraft[item.id] ?? "0";
                                const price = Number(raw);
                                if (!Number.isFinite(price) || price < 0) {
                                  setErr("Qiymət yanlışdır");
                                  return;
                                }
                                upsertMut.mutate({
                                  catalog_item_id: item.id,
                                  course_id: Number(offerCourse),
                                  price_amount: price,
                                });
                              }}
                              busy={publishMut.isPending || archiveMut.isPending || upsertMut.isPending}
                            />
                          ))}
                        </ul>
                      </div>
                    ))}
                  </div>
                ))}
              </Card>
            ))
          )}
        </div>
      )}

      {activeTab === "offers" && (
        <div className="space-y-3">
          {offersQ.isLoading ? (
            <p className="text-[15px] text-[#6e6e73]">Yüklənir…</p>
          ) : (offersQ.data ?? []).length === 0 ? (
            <EmptyState title="Təklif yoxdur" description="Kataloqdan kurs üçün qiymət təyin edin." />
          ) : (
            (offersQ.data ?? []).map((o) => (
              <Card key={o.id} padding="none" className="flex flex-col gap-3 p-4 sm:flex-row sm:items-center sm:justify-between">
                <div>
                  <p className="text-[15px] font-semibold text-[#1d1d1f]">
                    {o.title ?? `Kataloq #${o.catalog_item_id}`}
                  </p>
                  <p className="text-[13px] text-[#6e6e73]">
                    Kurs #{o.course_id}
                    {o.grade_level != null ? ` · ${o.grade_level}-ci` : ""}
                    {o.exam_type_slug ? ` · ${examTypeLabel(o.exam_type_slug)}` : ""}
                    {" · "}
                    {o.price_amount.toFixed(2)} {o.currency}
                  </p>
                </div>
                <div className="flex flex-wrap gap-2">
                  <Badge variant={o.is_active ? "success" : "neutral"}>
                    {o.is_active ? "Aktiv" : "Passiv"}
                  </Badge>
                  <Button
                    variant="secondary"
                    type="button"
                    onClick={() => toggleOfferMut.mutate({ id: o.id, is_active: !o.is_active })}
                  >
                    {o.is_active ? "Passiv et" : "Aktiv et"}
                  </Button>
                </div>
              </Card>
            ))
          )}
        </div>
      )}

      {activeTab === "orders" && (
        <div className="space-y-3">
          {courseId === "" ? (
            <EmptyState title="Kurs seçin" description="Sifarişləri görmək üçün kurs seçin." />
          ) : ordersQ.isLoading ? (
            <p className="text-[15px] text-[#6e6e73]">Yüklənir…</p>
          ) : (ordersQ.data ?? []).length === 0 ? (
            <EmptyState title="Sifariş yoxdur" />
          ) : (
            (ordersQ.data ?? []).map((o) => (
              <Card key={o.id} padding="none" className="flex flex-wrap items-center justify-between gap-2 p-4">
                <div>
                  <p className="text-[15px] font-semibold text-[#1d1d1f]">Sifariş #{o.id}</p>
                  <p className="text-[13px] text-[#6e6e73]">
                    PDF #{o.catalog_item_id} · {o.unit_price_amount.toFixed(2)} {o.currency}
                    {o.payment_method ? ` · ${o.payment_method}` : ""}
                  </p>
                </div>
                <Badge
                  variant={
                    o.status === "confirmed" ? "success" : o.status === "cancelled" ? "error" : "warning"
                  }
                >
                  {orderStatusAz(o.status)}
                </Badge>
              </Card>
            ))
          )}
        </div>
      )}

      {activeTab === "entitlements" && (
        <div className="space-y-3">
          {courseId === "" ? (
            <EmptyState title="Kurs seçin" description="Əldə edilmiş PDF-ləri görmək üçün kurs seçin." />
          ) : entsQ.isLoading ? (
            <p className="text-[15px] text-[#6e6e73]">Yüklənir…</p>
          ) : (entsQ.data ?? []).length === 0 ? (
            <EmptyState title="Hüquq yoxdur" />
          ) : (
            (entsQ.data ?? []).map((e) => (
              <Card key={e.id} padding="none" className="p-4">
                <p className="text-[15px] font-semibold text-[#1d1d1f]">
                  {e.title ?? `PDF #${e.catalog_item_id}`}
                </p>
                <p className="text-[13px] text-[#6e6e73]">
                  Sifariş #{e.order_id}
                  {e.grade_level != null ? ` · ${e.grade_level}-ci sinif` : ""}
                </p>
              </Card>
            ))
          )}
        </div>
      )}
    </div>
  );
}

function FilterSelect({
  label,
  value,
  onChange,
  options,
}: {
  label: string;
  value: string;
  onChange: (v: string) => void;
  options: { value: string; label: string }[];
}) {
  return (
    <label className="flex flex-col gap-1 text-[13px] text-[#6e6e73]">
      {label}
      <select
        className="min-h-11 rounded-[12px] border border-[#d2d2d7] bg-white px-3 text-[15px] text-[#1d1d1f]"
        value={value}
        onChange={(e) => onChange(e.target.value)}
      >
        {options.map((o) => (
          <option key={o.value || "all"} value={o.value}>
            {o.label}
          </option>
        ))}
      </select>
    </label>
  );
}

function CatalogRow({
  item,
  courses,
  offerCourse,
  setOfferCourse,
  priceDraft,
  setPriceDraft,
  onPublish,
  onArchive,
  onSetPrice,
  busy,
}: {
  item: BookletCatalogItem;
  courses: { id: number; name: string }[];
  offerCourse: number | "";
  setOfferCourse: (v: number | "") => void;
  priceDraft: Record<number, string>;
  setPriceDraft: Dispatch<SetStateAction<Record<number, string>>>;
  onPublish: (on: boolean) => void;
  onArchive: () => void;
  onSetPrice: () => void;
  busy: boolean;
}) {
  return (
    <li className="rounded-[14px] bg-[#f5f5f7] p-3 sm:p-4">
      <div className="flex flex-col gap-3 lg:flex-row lg:items-start lg:justify-between">
        <div className="min-w-0">
          <p className="text-[15px] font-semibold text-[#1d1d1f]">{item.title}</p>
          <div className="mt-1 flex flex-wrap gap-2">
            <Badge variant={item.is_published ? "success" : "neutral"}>
              {item.is_published ? "Yayımlanıb" : "Gizli"}
            </Badge>
            <Badge variant={item.has_pdf ? "info" : "warning"}>
              {item.has_pdf ? "PDF var" : "PDF yox"}
            </Badge>
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button
            type="button"
            variant="secondary"
            disabled={busy || (!item.has_pdf && !item.is_published)}
            onClick={() => onPublish(!item.is_published)}
          >
            {item.is_published ? "Yayımdan çıxar" : "Yayımla"}
          </Button>
          <Button type="button" variant="secondary" disabled={busy} onClick={onArchive}>
            Arxiv
          </Button>
        </div>
      </div>
      <div className="mt-3 flex flex-col gap-2 sm:flex-row sm:flex-wrap sm:items-end">
        <label className="flex min-w-[10rem] flex-1 flex-col gap-1 text-[12px] text-[#6e6e73]">
          Kurs
          <select
            className="min-h-10 rounded-[10px] border border-[#d2d2d7] bg-white px-2 text-[14px]"
            value={offerCourse === "" ? "" : String(offerCourse)}
            onChange={(e) => setOfferCourse(e.target.value ? Number(e.target.value) : "")}
          >
            <option value="">Seçin</option>
            {courses.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </select>
        </label>
        <label className="flex w-full flex-col gap-1 text-[12px] text-[#6e6e73] sm:w-28">
          Qiymət (AZN)
          <input
            className="min-h-10 rounded-[10px] border border-[#d2d2d7] bg-white px-2 text-[14px]"
            inputMode="decimal"
            value={priceDraft[item.id] ?? "0"}
            onChange={(e) => setPriceDraft((d) => ({ ...d, [item.id]: e.target.value }))}
          />
        </label>
        <Button type="button" disabled={busy} onClick={onSetPrice}>
          Qiymət təyin et
        </Button>
      </div>
    </li>
  );
}
