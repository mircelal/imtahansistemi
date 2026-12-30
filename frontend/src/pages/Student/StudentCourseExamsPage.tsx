import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  cancelCourseExamApplication,
  createStudentExamApplication,
  listMarketplaceCourseListings,
  listMarketplaceCourses,
  listMyExamApplications,
  type MarketplaceCourse,
} from "../../api/courseExamSales";
import { getPublicSettings } from "../../api/settings";
import { getApiErrorMessage } from "../../api/answerSheets";
import PageHeader from "../../components/ui/PageHeader";
import Card from "../../components/ui/Card";
import Button from "../../components/ui/Button";
import Badge from "../../components/ui/Badge";
import EmptyState from "../../components/ui/EmptyState";

function statusLabel(status: string) {
  if (status === "pending") return "Gözləyir";
  if (status === "confirmed") return "Təsdiqlənib";
  if (status === "rejected") return "Rədd edilib";
  if (status === "cancelled") return "Ləğv edilib";
  return status;
}

function statusVariant(status: string): "warning" | "success" | "error" | "neutral" {
  if (status === "pending") return "warning";
  if (status === "confirmed") return "success";
  if (status === "rejected") return "error";
  return "neutral";
}

function formatDate(iso: string | null) {
  if (!iso) return null;
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return null;
  return d.toLocaleString("az-AZ", { day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit" });
}

export default function StudentCourseExamsPage() {
  const qc = useQueryClient();
  const [tab, setTab] = useState<"market" | "mine">("market");
  const [search, setSearch] = useState("");
  const [selectedCourse, setSelectedCourse] = useState<MarketplaceCourse | null>(null);
  const [params] = useSearchParams();
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const settingsQ = useQuery({
    queryKey: ["settings", "public"],
    queryFn: getPublicSettings,
    staleTime: 60_000,
  });
  const enabled = Boolean(settingsQ.data?.course_exam_b2c_sales_enabled);

  const coursesQ = useQuery({
    queryKey: ["student-marketplace-courses", search.trim()],
    queryFn: () => listMarketplaceCourses(search.trim() ? { q: search.trim() } : undefined),
    enabled,
    retry: false,
  });

  useEffect(() => {
    if (params.get("muraciet") === "1") setTab("mine");
    const id = Number(params.get("kurs"));
    if (!id || selectedCourse || !coursesQ.data) return;
    const hit = coursesQ.data.find((c) => c.course_id === id);
    if (hit) setSelectedCourse(hit);
  }, [params, coursesQ.data, selectedCourse]);

  const listingsQ = useQuery({
    queryKey: ["student-marketplace-listings", selectedCourse?.course_id],
    queryFn: () => listMarketplaceCourseListings(selectedCourse!.course_id),
    enabled: enabled && selectedCourse != null,
    retry: false,
  });

  const mineQ = useQuery({
    queryKey: ["student-my-exam-applications"],
    queryFn: listMyExamApplications,
    enabled,
    retry: false,
  });

  const applyMut = useMutation({
    mutationFn: (listingId: number) => createStudentExamApplication(listingId),
    onSuccess: async () => {
      setMsg("Müraciətiniz kursa göndərildi — təsdiq gözləyir.");
      setErr(null);
      await Promise.all([
        qc.invalidateQueries({ queryKey: ["student-marketplace-listings", selectedCourse?.course_id] }),
        qc.invalidateQueries({ queryKey: ["student-my-exam-applications"] }),
      ]);
    },
    onError: (e) => {
      setErr(getApiErrorMessage(e) || "Müraciət göndərilmədi");
      setMsg(null);
    },
  });

  const cancelMut = useMutation({
    mutationFn: (appId: number) => cancelCourseExamApplication(appId),
    onSuccess: async () => {
      setMsg("Müraciət ləğv edildi.");
      setErr(null);
      await Promise.all([
        qc.invalidateQueries({ queryKey: ["student-my-exam-applications"] }),
        qc.invalidateQueries({ queryKey: ["student-marketplace-listings"] }),
      ]);
    },
    onError: (e) => {
      setErr(getApiErrorMessage(e) || "Ləğv edilmədi");
      setMsg(null);
    },
  });

  const pendingCount = (mineQ.data ?? []).filter((a) => a.status === "pending").length;

  return (
    <div className="page-container-wide space-y-5">
      <PageHeader
        title="Kurs imtahanları"
        subtitle="Aktiv kursların sinfinizə uyğun imtahanlarına baxın və müraciət edin."
      />

      {settingsQ.isLoading ? (
        <p className="text-[14px] text-[#6e6e73]">Yüklənir…</p>
      ) : !enabled ? (
        <Card>
          <EmptyState
            title="Tezliklə"
            description="Kurs imtahanlarına onlayn müraciət hazırda aktiv deyil."
          />
        </Card>
      ) : (
        <>
          <div className="inline-flex flex-wrap gap-1 rounded-[12px] bg-[#e8e8ed] p-1" role="tablist">
            <button
              type="button"
              role="tab"
              aria-selected={tab === "market"}
              onClick={() => setTab("market")}
              className={`min-h-9 rounded-[10px] px-4 text-[13px] font-semibold transition-colors ${
                tab === "market"
                  ? "bg-white text-[#1d1d1f] shadow-[0_1px_2px_rgb(0_0_0/0.08)]"
                  : "text-[#6e6e73] hover:text-[#1d1d1f]"
              }`}
            >
              Kurslar və imtahanlar
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={tab === "mine"}
              onClick={() => setTab("mine")}
              className={`inline-flex min-h-9 items-center gap-2 rounded-[10px] px-4 text-[13px] font-semibold transition-colors ${
                tab === "mine"
                  ? "bg-white text-[#1d1d1f] shadow-[0_1px_2px_rgb(0_0_0/0.08)]"
                  : "text-[#6e6e73] hover:text-[#1d1d1f]"
              }`}
            >
              <span>Müraciətlərim</span>
              {pendingCount > 0 ? (
                <span className="inline-flex min-w-5 items-center justify-center rounded-full bg-[#007aff] px-1.5 py-0.5 text-[11px] font-bold leading-none text-white">
                  {pendingCount}
                </span>
              ) : null}
            </button>
          </div>

          {msg ? <div className="rounded-[14px] bg-[#34c759]/12 px-4 py-3 text-[14px] text-[#1d1d1f]">{msg}</div> : null}
          {err ? <div className="rounded-[14px] bg-[#ff3b30]/10 px-4 py-3 text-[14px] text-[#ff3b30]">{err}</div> : null}

          {tab === "market" ? (
            selectedCourse == null ? (
              <Card className="space-y-4">
                <input
                  type="search"
                  placeholder="Kurs adı ilə axtar…"
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  className="min-h-11 w-full rounded-[12px] border-0 bg-[#e8e8ed] px-3.5 text-[15px] text-[#1d1d1f]"
                />
                {coursesQ.isLoading ? (
                  <p className="text-[14px] text-[#6e6e73]">Kurslar yüklənir…</p>
                ) : (coursesQ.data ?? []).length === 0 ? (
                  <EmptyState
                    title="Aktiv kurs tapılmadı"
                    description="Hazırda satışa açıq kurs imtahanı yoxdur."
                  />
                ) : (
                  <ul className="divide-y divide-[#f2f2f7]">
                    {(coursesQ.data ?? []).map((c) => (
                      <li key={c.course_id}>
                        <button
                          type="button"
                          onClick={() => {
                            setSelectedCourse(c);
                            setMsg(null);
                            setErr(null);
                          }}
                          className="flex min-h-14 w-full items-center justify-between gap-3 py-3 text-left hover:bg-[#f5f5f7]/60"
                        >
                          <div className="min-w-0">
                            <p className="truncate text-[15px] font-semibold text-[#1d1d1f]">{c.course_name}</p>
                            <p className="truncate text-[13px] text-[#6e6e73]">
                              {[c.region_name, c.area_name, c.address].filter(Boolean).join(" · ") || "Ünvan qeyd olunmayıb"}
                            </p>
                          </div>
                          <Badge variant="neutral">{c.active_listing_count} imtahan</Badge>
                        </button>
                      </li>
                    ))}
                  </ul>
                )}
              </Card>
            ) : (
              <Card className="space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <button
                      type="button"
                      className="text-[14px] font-medium text-[#007aff]"
                      onClick={() => setSelectedCourse(null)}
                    >
                      ← Kurslar
                    </button>
                    <h2 className="mt-1 text-[17px] font-semibold text-[#1d1d1f]">{selectedCourse.course_name}</h2>
                    {selectedCourse.address || selectedCourse.phone ? (
                      <p className="text-[13px] text-[#6e6e73]">
                        {[selectedCourse.address, selectedCourse.phone].filter(Boolean).join(" · ")}
                      </p>
                    ) : null}
                  </div>
                </div>

                {listingsQ.isLoading ? (
                  <p className="text-[14px] text-[#6e6e73]">İmtahanlar yüklənir…</p>
                ) : listingsQ.isError ? (
                  <p className="text-[14px] text-[#ff3b30]">
                    {getApiErrorMessage(listingsQ.error) || "İmtahanlar yüklənmədi"}
                  </p>
                ) : (listingsQ.data ?? []).length === 0 ? (
                  <EmptyState
                    title="Sinfiniz üçün aktiv imtahan yoxdur"
                    description="Bu kursda hazırda sizin sinfinizə uyğun satışa açıq imtahan tapılmadı."
                  />
                ) : (
                  <ul className="divide-y divide-[#f2f2f7]">
                    {(listingsQ.data ?? []).map((item) => {
                      const dt = formatDate(item.scheduled_at);
                      return (
                        <li
                          key={item.listing_id}
                          className="flex flex-col gap-3 py-3 sm:flex-row sm:items-center sm:justify-between"
                        >
                          <div className="min-w-0 space-y-0.5">
                            <p className="text-[15px] font-semibold text-[#1d1d1f]">{item.exam_title}</p>
                            <p className="text-[13px] text-[#6e6e73]">
                              {item.grade_level}-ci sinif
                              {dt ? ` · ${dt}` : ""}
                              {item.venue ? ` · ${item.venue}` : ""}
                            </p>
                            <p className="text-[14px] font-semibold text-[#007aff]">
                              {item.price_amount.toFixed(2)} {item.currency}
                            </p>
                          </div>
                          <div>
                            {item.application_status ? (
                              <Badge variant={statusVariant(item.application_status)}>
                                {statusLabel(item.application_status)}
                              </Badge>
                            ) : (
                              <Button
                                type="button"
                                size="sm"
                                disabled={applyMut.isPending}
                                onClick={() => applyMut.mutate(item.listing_id)}
                              >
                                {applyMut.isPending ? "Göndərilir…" : "Müraciət et"}
                              </Button>
                            )}
                          </div>
                        </li>
                      );
                    })}
                  </ul>
                )}
              </Card>
            )
          ) : (
            <Card className="space-y-3">
              {mineQ.isLoading ? (
                <p className="text-[14px] text-[#6e6e73]">Müraciətlər yüklənir…</p>
              ) : (mineQ.data ?? []).length === 0 ? (
                <EmptyState
                  title="Müraciətiniz yoxdur"
                  description="Kurslar bölməsindən sinfinizə uyğun imtahana müraciət edə bilərsiniz."
                />
              ) : (
                <ul className="divide-y divide-[#f2f2f7]">
                  {(mineQ.data ?? []).map((app) => (
                    <li
                      key={app.id}
                      className="flex flex-col gap-2 py-3 sm:flex-row sm:items-center sm:justify-between"
                    >
                      <div>
                        <p className="text-[15px] font-semibold text-[#1d1d1f]">
                          Müraciət #{app.id} · İmtahan #{app.exam_id}
                        </p>
                        <p className="text-[13px] text-[#6e6e73]">
                          {app.grade_level}-ci sinif · {app.price_amount.toFixed(2)} {app.currency}
                          {app.reject_reason ? ` · Səbəb: ${app.reject_reason}` : ""}
                          {app.cancel_reason ? ` · ${app.cancel_reason}` : ""}
                        </p>
                      </div>
                      <div className="flex items-center gap-2">
                        <Badge variant={statusVariant(app.status)}>{statusLabel(app.status)}</Badge>
                        {app.status === "pending" ? (
                          <Button
                            type="button"
                            size="sm"
                            variant="secondary"
                            disabled={cancelMut.isPending}
                            onClick={() => cancelMut.mutate(app.id)}
                          >
                            Ləğv et
                          </Button>
                        ) : null}
                      </div>
                    </li>
                  ))}
                </ul>
              )}
            </Card>
          )}
        </>
      )}
    </div>
  );
}
