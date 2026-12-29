import { useEffect, useMemo, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  createCourseExamListing,
  deleteCourseExamGradePrice,
  isCourseExamSalesDisabled,
  listCourseExamListings,
  listEligibleCourseExams,
  patchCourseExamListing,
  upsertCourseExamGradePrice,
  cancelCourseExamApplication,
  confirmCourseExamApplication,
  listCourseExamApplications,
  listCourseExamParticipants,
  rejectCourseExamApplication,
  type CourseExamEligible,
  type CourseExamListing,
  type ExamSaleApplication,
} from "../../../api/courseExamSales";
import { getPublicSettings } from "../../../api/settings";
import { getApiErrorMessage } from "../../../api/answerSheets";
import { useAuthStore } from "../../../store/authStore";
import Card from "../../../components/ui/Card";
import Button from "../../../components/ui/Button";
import Badge from "../../../components/ui/Badge";
import EmptyState from "../../../components/ui/EmptyState";
import { examTypeLabel } from "../../bookletSales/hierarchy";
import SeatingPanel, { useSeatLabels } from "./SeatingPanel";

type Props = { courseId: number };

const GRADES = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11];

function defaultSalePrice(item: CourseExamEligible) {
  const admin = Number(item.list_price_amount ?? 0);
  return admin > 0 ? String(admin) : "5";
}

function canManageExamSales(role: string | undefined) {
  return role === "admin" || role === "manager" || role === "operator";
}

export default function ExamSalesTab({ courseId }: Props) {
  const user = useAuthStore((s) => s.user);
  const canManage = canManageExamSales(user?.role);
  const qc = useQueryClient();
  const [sessionId, setSessionId] = useState<number | "">("");
  const [examType, setExamType] = useState("");
  const [priceDraft, setPriceDraft] = useState<Record<number, string>>({});
  const [gradeDraft, setGradeDraft] = useState<Record<string, string>>({});
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const flagQ = useQuery({
    queryKey: ["settings", "public"],
    queryFn: getPublicSettings,
    staleTime: 60_000,
  });
  const enabled = Boolean(flagQ.data?.course_exam_b2c_sales_enabled);

  const eligibleQ = useQuery({
    queryKey: ["course-exam-eligible", courseId],
    queryFn: () => listEligibleCourseExams(courseId),
    enabled: enabled && canManage,
    retry: false,
  });

  const listingsQ = useQuery({
    queryKey: ["course-exam-listings", courseId],
    queryFn: () => listCourseExamListings(courseId),
    enabled: enabled && canManage,
    retry: false,
  });

  const sessions = useMemo(() => {
    const map = new Map<number, string>();
    for (const row of eligibleQ.data ?? []) {
      if (!map.has(row.session_id)) {
        map.set(row.session_id, row.session_title || `Sessiya #${row.session_id}`);
      }
    }
    return [...map.entries()].sort((a, b) => b[0] - a[0]);
  }, [eligibleQ.data]);

  const types = useMemo(() => {
    const set = new Set<string>();
    for (const row of eligibleQ.data ?? []) {
      if (sessionId !== "" && row.session_id !== sessionId) continue;
      set.add(row.exam_type_slug);
    }
    return [...set].sort();
  }, [eligibleQ.data, sessionId]);

  const primedSession = useRef(false);
  useEffect(() => {
    if (primedSession.current || sessionId !== "" || sessions.length === 0) return;
    primedSession.current = true;
    setSessionId(sessions[0][0]);
  }, [sessionId, sessions]);

  useEffect(() => {
    if (sessionId === "" || examType !== "" || types.length !== 1) return;
    setExamType(types[0]);
  }, [sessionId, examType, types]);

  const visibleEligible = useMemo(() => {
    return (eligibleQ.data ?? []).filter((row) => {
      if (sessionId !== "" && row.session_id !== sessionId) return false;
      if (examType && row.exam_type_slug !== examType) return false;
      return true;
    });
  }, [eligibleQ.data, sessionId, examType]);

  const visibleListings = useMemo(() => {
    return (listingsQ.data ?? []).filter((row) => {
      if (sessionId !== "" && row.session_id !== sessionId) return false;
      if (examType && row.exam_type_slug !== examType) return false;
      return true;
    });
  }, [listingsQ.data, sessionId, examType]);

  const invalidate = async () => {
    await Promise.all([
      qc.invalidateQueries({ queryKey: ["course-exam-eligible", courseId] }),
      qc.invalidateQueries({ queryKey: ["course-exam-listings", courseId] }),
    ]);
  };

  const createMut = useMutation({
    mutationFn: ({ examId, price }: { examId: number; price: number }) =>
      createCourseExamListing(courseId, {
        exam_id: examId,
        default_price_amount: price,
        is_active: true,
      }),
    onSuccess: async () => {
      setMsg("İmtahan satışa çıxarıldı");
      setErr(null);
      await invalidate();
    },
    onError: (e) => setErr(getApiErrorMessage(e) || "Satışa çıxarıla bilmədi"),
  });

  if (flagQ.isLoading) {
    return <p className="text-[15px] text-[#6e6e73]">Yüklənir…</p>;
  }
  if (!enabled || (eligibleQ.isError && isCourseExamSalesDisabled(eligibleQ.error))) {
    return (
      <EmptyState
        title="Modul aktiv deyil"
        description="Kurs imtahan satışı hazırda bağlıdır."
      />
    );
  }
  if (!canManage) {
    return <EmptyState title="İcazə yoxdur" description="Bu bölmə yalnız kurs heyəti üçündür." />;
  }

  return (
    <div className="space-y-6">
      <div className="rounded-[20px] bg-white px-5 py-4 shadow-[0_1px_2px_rgb(0_0_0/0.06)]">
        <h2 className="text-[17px] font-semibold text-[#1d1d1f]">İmtahan satışları</h2>
        <p className="mt-1 text-[14px] text-[#6e6e73]">
          Adminin satışa yayımladığı imtahanlar burada görünür. PDF olmasa da satışa çıxarıla bilər. Qiymətlər digər kurslarla paylaşılmır.
        </p>
      </div>

      {msg ? <div className="rounded-[14px] bg-[#34c759]/12 px-4 py-3 text-[14px]">{msg}</div> : null}
      {err ? <div className="rounded-[14px] bg-[#ff3b30]/10 px-4 py-3 text-[14px]">{err}</div> : null}

      <Card padding="none" className="grid gap-3 p-4 sm:grid-cols-2">
        <label className="block">
          <span className="mb-1 block text-[13px] font-medium text-[#6e6e73]">1. Sessiya</span>
          <select
            className="min-h-11 w-full rounded-[12px] border-0 bg-[#e8e8ed] px-3.5 text-[15px]"
            value={sessionId === "" ? "" : String(sessionId)}
            onChange={(e) => {
              setSessionId(e.target.value ? Number(e.target.value) : "");
              setExamType("");
            }}
          >
            <option value="">Seçin</option>
            {sessions.map(([id, title]) => (
              <option key={id} value={id}>
                {title} · #{id}
              </option>
            ))}
          </select>
        </label>
        <label className="block">
          <span className="mb-1 block text-[13px] font-medium text-[#6e6e73]">2. İmtahan növü</span>
          <select
            className="min-h-11 w-full rounded-[12px] border-0 bg-[#e8e8ed] px-3.5 text-[15px]"
            value={examType}
            disabled={sessionId === ""}
            onChange={(e) => setExamType(e.target.value)}
          >
            <option value="">Seçin</option>
            {types.map((slug) => (
              <option key={slug} value={slug}>
                {examTypeLabel(slug)}
              </option>
            ))}
          </select>
        </label>
      </Card>

      {sessionId === "" || !examType ? (
        <EmptyState title="Sessiya və imtahan növü seçin" description="Sonra satışa yayımlanmış imtahanlar görünəcək." />
      ) : eligibleQ.isLoading ? (
        <p className="text-[15px] text-[#6e6e73]">Yüklənir…</p>
      ) : visibleEligible.length === 0 ? (
        <EmptyState title="Satışa uyğun imtahan yoxdur" description="Bu sessiya və növ üzrə yayımlanmış imtahan tapılmadı." />
      ) : (
        <section className="space-y-3">
          <h3 className="text-[15px] font-semibold text-[#1d1d1f]">3–4. Yayımlanmış imtahanlar</h3>
          {visibleEligible.map((item) => {
            const listing = visibleListings.find((l) => l.exam_id === item.exam_id);
            return (
              <Card key={item.exam_id} padding="none" className="space-y-3 p-4">
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div>
                    <p className="text-[15px] font-semibold text-[#1d1d1f]">{item.title}</p>
                    <p className="text-[13px] text-[#6e6e73]">
                      {item.session_title || `Sessiya #${item.session_id}`}
                      {` · ${examTypeLabel(item.exam_type_slug)}`}
                      {` · ${item.grade_level}-ci sinif`}
                      {item.language_section ? ` · ${item.language_section}` : ""}
                      {item.has_pdf ? " · PDF var" : " · PDF yoxdur"}
                    </p>
                    <p className="text-[13px] text-[#6e6e73]">
                      Admin tarifi: {Number(item.list_price_amount ?? 0).toFixed(2)} {item.list_price_currency || "AZN"}
                    </p>
                  </div>
                  {item.listed ? <Badge variant="success">Listing var</Badge> : <Badge>Satışda deyil</Badge>}
                </div>
                {!item.listed ? (
                  <div className="flex flex-wrap items-end gap-2">
                    <label className="block">
                      <span className="mb-1 block text-[13px] text-[#6e6e73]">Ümumi qiymət (AZN)</span>
                      <input
                        className="min-h-11 w-32 rounded-[12px] border-0 bg-[#e8e8ed] px-3 text-[15px]"
                        inputMode="decimal"
                        value={priceDraft[item.exam_id] ?? defaultSalePrice(item)}
                        onChange={(e) =>
                          setPriceDraft((prev) => ({ ...prev, [item.exam_id]: e.target.value }))
                        }
                      />
                    </label>
                    <Button
                      type="button"
                      size="sm"
                      disabled={createMut.isPending}
                      onClick={() => {
                        const raw = Number(priceDraft[item.exam_id] ?? defaultSalePrice(item));
                        if (!Number.isFinite(raw) || raw < 0) {
                          setErr("Qiymət düzgün deyil");
                          return;
                        }
                        createMut.mutate({ examId: item.exam_id, price: raw });
                      }}
                    >
                      Satışa çıxar
                    </Button>
                  </div>
                ) : listing ? (
                  <ListingEditor
                    listing={listing}
                    gradeDraft={gradeDraft}
                    setGradeDraft={setGradeDraft}
                    onChanged={async (text) => {
                      setMsg(text);
                      setErr(null);
                      await invalidate();
                    }}
                    onError={(e) => setErr(getApiErrorMessage(e) || "Yenilənmədi")}
                  />
                ) : null}
              </Card>
            );
          })}
        </section>
      )}

      <SeatingPanel courseId={courseId} />

      <ExamSaleApplicationsPanel
        courseId={courseId}
        onMessage={(text) => {
          setMsg(text);
          setErr(null);
        }}
        onError={(text) => setErr(text)}
      />
    </div>
  );
}

function statusAz(status: string) {
  if (status === "pending") return "Gözləyir";
  if (status === "confirmed") return "Təsdiqlənib";
  if (status === "rejected") return "Rədd edilib";
  if (status === "cancelled") return "Ləğv edilib";
  return status;
}

function cancelLabel(row: ExamSaleApplication) {
  if (row.status !== "cancelled") return statusAz(row.status);
  if (row.cancel_reason?.includes("başqa kurs")) return "Avtomatik ləğv — başqa kurs təsdiqləndi";
  return "Ləğv edilib";
}

export function ExamSaleApplicationsPanel({
  courseId,
  onMessage,
  onError,
}: {
  courseId: number;
  onMessage: (text: string) => void;
  onError: (text: string) => void;
}) {
  const qc = useQueryClient();
  const [filter, setFilter] = useState<"pending" | "confirmed" | "rejected" | "cancelled" | "all">("pending");
  const [selected, setSelected] = useState<ExamSaleApplication | null>(null);
  const [reason, setReason] = useState("");

  const appsQ = useQuery({
    queryKey: ["course-exam-applications", courseId, filter],
    queryFn: () => listCourseExamApplications(courseId, filter === "all" ? undefined : filter),
    retry: false,
  });
  const partsQ = useQuery({
    queryKey: ["course-exam-participants", courseId],
    queryFn: () => listCourseExamParticipants(courseId),
    retry: false,
  });

  const seats = useSeatLabels(courseId);
  const seatOf = (orderId: number | null) => (orderId != null ? seats.get(orderId) : undefined);

  const refresh = async () => {
    await Promise.all([
      qc.invalidateQueries({ queryKey: ["course-exam-applications", courseId] }),
      qc.invalidateQueries({ queryKey: ["course-exam-participants", courseId] }),
      qc.invalidateQueries({ queryKey: ["course-seating", courseId] }),
    ]);
  };

  return (
    <section className="space-y-4">
      <div className="rounded-[20px] bg-white px-5 py-4 shadow-[0_1px_2px_rgb(0_0_0/0.06)]">
        <h3 className="text-[17px] font-semibold text-[#1d1d1f]">Müraciətlər</h3>
        <p className="mt-1 text-[14px] text-[#6e6e73]">
          Təsdiqlənmiş müraciətlər kursun dövriyyəsinə, balansına və yekun iştirakçı siyahısına düşür.
        </p>
      </div>
      <div className="flex flex-wrap gap-2">
        {(
          [
            ["pending", "Yeni"],
            ["confirmed", "Təsdiqlənmiş"],
            ["rejected", "Rədd edilmiş"],
            ["cancelled", "Ləğv edilmiş"],
            ["all", "Hamısı"],
          ] as const
        ).map(([id, label]) => (
          <button
            key={id}
            type="button"
            onClick={() => setFilter(id)}
            className={`min-h-9 rounded-[10px] px-3 text-[13px] font-semibold ${
              filter === id ? "bg-[#007aff] text-white" : "bg-[#e8e8ed] text-[#1d1d1f]"
            }`}
          >
            {label}
          </button>
        ))}
      </div>
      {appsQ.isLoading ? (
        <p className="text-[15px] text-[#6e6e73]">Yüklənir…</p>
      ) : (appsQ.data ?? []).length === 0 ? (
        <EmptyState title="Müraciət yoxdur" />
      ) : (
        (appsQ.data ?? []).map((row) => (
          <Card
            key={row.id}
            padding="none"
            className="flex flex-col gap-2 p-4 sm:flex-row sm:items-center sm:justify-between"
          >
            <button type="button" className="text-left" onClick={() => setSelected(row)}>
              <p className="text-[15px] font-semibold text-[#1d1d1f]">{row.student_full_name}</p>
              <p className="text-[13px] text-[#6e6e73]">
                {row.grade_level}-ci sinif · {row.price_amount.toFixed(2)} {row.currency} · {cancelLabel(row)}
              </p>
              {seatOf(row.ticket_order_id) ? (
                <p className="text-[13px] font-semibold text-[#007aff]">{seatOf(row.ticket_order_id)}</p>
              ) : null}
            </button>
            {row.status === "pending" ? (
              <div className="flex flex-wrap gap-2">
                <Button
                  type="button"
                  size="sm"
                  onClick={() =>
                    void confirmCourseExamApplication(row.id)
                      .then(async () => {
                        onMessage("Müraciət təsdiqləndi");
                        await refresh();
                      })
                      .catch((e) => onError(getApiErrorMessage(e) || "Təsdiqlənmədi"))
                  }
                >
                  Təsdiq et
                </Button>
                <Button
                  type="button"
                  size="sm"
                  variant="secondary"
                  onClick={() =>
                    void rejectCourseExamApplication(row.id)
                      .then(async () => {
                        onMessage("Müraciət rədd edildi");
                        await refresh();
                      })
                      .catch((e) => onError(getApiErrorMessage(e) || "Rədd edilmədi"))
                  }
                >
                  Rədd et
                </Button>
                <Button
                  type="button"
                  size="sm"
                  variant="ghost"
                  onClick={() =>
                    void cancelCourseExamApplication(row.id)
                      .then(async () => {
                        onMessage("Müraciət ləğv edildi");
                        await refresh();
                      })
                      .catch((e) => onError(getApiErrorMessage(e) || "Ləğv edilmədi"))
                  }
                >
                  Ləğv et
                </Button>
              </div>
            ) : row.status === "confirmed" ? (
              <Button
                type="button"
                size="sm"
                variant="secondary"
                disabled={Boolean(row.checked_in_at)}
                onClick={() =>
                  void cancelCourseExamApplication(row.id)
                    .then(async () => {
                      onMessage("Təsdiqlənmiş müraciət ləğv edildi");
                      await refresh();
                    })
                    .catch((e) => onError(getApiErrorMessage(e) || "Ləğv edilmədi"))
                }
              >
                {row.checked_in_at ? "Check-in olub" : "Təsdiqi ləğv et"}
              </Button>
            ) : null}
          </Card>
        ))
      )}

      {selected ? (
        <Card padding="none" className="space-y-2 p-4">
          <p className="text-[15px] font-semibold text-[#1d1d1f]">Müraciət detalları</p>
          <p className="text-[14px] text-[#1d1d1f]">{selected.student_full_name}</p>
          <p className="text-[13px] text-[#6e6e73]">
            FIN: {selected.fin_code || "—"} · sinif {selected.grade_level} · {cancelLabel(selected)}
          </p>
          {selected.cancel_reason ? (
            <p className="text-[13px] text-[#6e6e73]">Ləğv səbəbi: {selected.cancel_reason}</p>
          ) : null}
          {selected.checked_in_at ? (
            <p className="text-[13px] text-[#6e6e73]">Check-in: {selected.checked_in_at}</p>
          ) : null}
          <p className="text-[13px] text-[#6e6e73]">
            Snapshot qiymət: {selected.price_amount.toFixed(2)} {selected.currency}
          </p>
          {seatOf(selected.ticket_order_id) ? (
            <p className="text-[13px] font-semibold text-[#007aff]">{seatOf(selected.ticket_order_id)}</p>
          ) : null}
          {selected.ticket_order_id ? (
            <p className="text-[13px] text-[#6e6e73]">Bilet sifarişi: #{selected.ticket_order_id}</p>
          ) : null}
          {selected.status === "pending" ? (
            <div className="flex flex-wrap items-end gap-2">
              <input
                className="min-h-11 flex-1 rounded-[12px] border-0 bg-[#e8e8ed] px-3 text-[15px]"
                placeholder="Rədd səbəbi (istəyə bağlı)"
                value={reason}
                onChange={(e) => setReason(e.target.value)}
              />
              <Button
                type="button"
                size="sm"
                variant="secondary"
                onClick={() =>
                  void rejectCourseExamApplication(selected.id, reason)
                    .then(async () => {
                      onMessage("Müraciət rədd edildi");
                      setSelected(null);
                      setReason("");
                      await refresh();
                    })
                    .catch((e) => onError(getApiErrorMessage(e) || "Rədd edilmədi"))
                }
              >
                Səbəblə rədd et
              </Button>
            </div>
          ) : selected.status === "confirmed" ? (
            <div className="flex flex-wrap items-end gap-2">
              <input
                className="min-h-11 flex-1 rounded-[12px] border-0 bg-[#e8e8ed] px-3 text-[15px]"
                placeholder="Ləğv səbəbi (istəyə bağlı)"
                value={reason}
                onChange={(e) => setReason(e.target.value)}
                disabled={Boolean(selected.checked_in_at)}
              />
              <Button
                type="button"
                size="sm"
                variant="secondary"
                disabled={Boolean(selected.checked_in_at)}
                onClick={() =>
                  void cancelCourseExamApplication(selected.id, reason)
                    .then(async () => {
                      onMessage("Təsdiqlənmiş müraciət ləğv edildi");
                      setSelected(null);
                      setReason("");
                      await refresh();
                    })
                    .catch((e) => onError(getApiErrorMessage(e) || "Ləğv edilmədi"))
                }
              >
                {selected.checked_in_at ? "Check-in olub" : "Təsdiqi ləğv et"}
              </Button>
            </div>
          ) : null}
        </Card>
      ) : null}

      <div className="space-y-3">
        <h3 className="text-[15px] font-semibold text-[#1d1d1f]">Yekun iştirakçı siyahısı</h3>
        {(partsQ.data ?? []).length === 0 ? (
          <EmptyState title="Təsdiqlənmiş iştirakçı yoxdur" />
        ) : (
          (partsQ.data ?? []).map((p) => (
            <Card key={p.application_id} padding="none" className="p-4">
              <p className="text-[15px] font-semibold text-[#1d1d1f]">{p.student_full_name}</p>
              <p className="text-[13px] text-[#6e6e73]">
                İmtahan #{p.exam_id} · {p.grade_level}-ci sinif · FIN {p.fin_code || "—"}
              </p>
              {seatOf(p.ticket_order_id) ? (
                <p className="text-[13px] font-semibold text-[#007aff]">{seatOf(p.ticket_order_id)}</p>
              ) : null}
            </Card>
          ))
        )}
      </div>
    </section>
  );
}

function ListingEditor({
  listing,
  gradeDraft,
  setGradeDraft,
  onChanged,
  onError,
}: {
  listing: CourseExamListing;
  gradeDraft: Record<string, string>;
  setGradeDraft: (fn: (prev: Record<string, string>) => Record<string, string>) => void;
  onChanged: (text: string) => Promise<void>;
  onError: (e: unknown) => void;
}) {
  const [defaultPrice, setDefaultPrice] = useState(String(listing.default_price_amount));

  return (
    <div className="space-y-3">
      {!listing.entitlement_valid ? (
        <p className="text-[13px] text-[#ff3b30]">Hüquq ləğv olunub və ya PDF etibarsızdır — aktiv satış mümkün deyil.</p>
      ) : null}
      <div className="flex flex-wrap items-end gap-2">
        <label className="block">
          <span className="mb-1 block text-[13px] text-[#6e6e73]">5. Ümumi qiymət</span>
          <input
            className="min-h-11 w-32 rounded-[12px] border-0 bg-[#e8e8ed] px-3 text-[15px]"
            inputMode="decimal"
            value={defaultPrice}
            onChange={(e) => setDefaultPrice(e.target.value)}
          />
        </label>
        <Button
          type="button"
          size="sm"
          onClick={() => {
            const raw = Number(defaultPrice);
            if (!Number.isFinite(raw) || raw < 0) {
              onError(new Error("Qiymət düzgün deyil"));
              return;
            }
            void patchCourseExamListing(listing.id, { default_price_amount: raw })
              .then(() => onChanged("Ümumi qiymət yeniləndi"))
              .catch(onError);
          }}
        >
          Qiyməti saxla
        </Button>
        <Button
          type="button"
          size="sm"
          variant="secondary"
          onClick={() =>
            void patchCourseExamListing(listing.id, { is_active: !listing.is_active })
              .then(() => onChanged(listing.is_active ? "Listing deaktiv edildi" : "Listing aktiv edildi"))
              .catch(onError)
          }
        >
          {listing.is_active ? "Deaktiv et" : "Aktiv et"}
        </Button>
        <Badge variant={listing.is_active ? "success" : "neutral"}>
          {listing.is_active ? "Aktiv" : "Deaktiv"}
        </Badge>
      </div>
      <div>
        <p className="mb-2 text-[13px] font-medium text-[#6e6e73]">6. Sinif üzrə fərdi qiymət</p>
        <div className="grid gap-2 sm:grid-cols-2">
          {GRADES.map((g) => {
            const existing = listing.grade_prices.find((p) => p.grade_level === g);
            const key = `${listing.id}:${g}`;
            const resolved = existing ? existing.price_amount : listing.default_price_amount;
            return (
              <div key={g} className="flex items-center gap-2 rounded-[12px] bg-[#f5f5f7] px-3 py-2">
                <span className="w-16 text-[13px] text-[#1d1d1f]">{g}-ci</span>
                <input
                  className="min-h-9 w-20 rounded-[10px] border-0 bg-white px-2 text-[14px]"
                  inputMode="decimal"
                  placeholder={String(listing.default_price_amount)}
                  value={gradeDraft[key] ?? (existing ? String(existing.price_amount) : "")}
                  onChange={(e) => setGradeDraft((prev) => ({ ...prev, [key]: e.target.value }))}
                />
                <span className="text-[12px] text-[#6e6e73]">{resolved.toFixed(2)}</span>
                <button
                  type="button"
                  className="text-[13px] font-semibold text-[#007aff]"
                  onClick={() => {
                    const raw = Number(gradeDraft[key] ?? existing?.price_amount ?? "");
                    if (!Number.isFinite(raw) || raw < 0) {
                      onError(new Error("Qiymət düzgün deyil"));
                      return;
                    }
                    void upsertCourseExamGradePrice(listing.id, g, raw)
                      .then(() => onChanged(`${g}-ci sinif qiyməti saxlanıldı`))
                      .catch(onError);
                  }}
                >
                  Saxla
                </button>
                {existing ? (
                  <button
                    type="button"
                    className="text-[13px] font-semibold text-[#ff3b30]"
                    onClick={() =>
                      void deleteCourseExamGradePrice(listing.id, g)
                        .then(() => onChanged(`${g}-ci sinif qiyməti silindi`))
                        .catch(onError)
                    }
                  >
                    Sil
                  </button>
                ) : null}
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}
