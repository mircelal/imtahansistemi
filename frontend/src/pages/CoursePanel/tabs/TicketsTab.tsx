import type { ReactNode } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import { useForm } from "react-hook-form";
import { listStudents, type Student } from "../../../api/courses";
import {
  cancelOrder,
  confirmOrder,
  createBulkTicketOrders,
  deleteTicket,
  listCourseTickets,
  listTicketOrders,
  updateTicket,
  type ExamTicket,
  type TicketOrder
} from "../../../api/tickets";
import TicketFinPos from "../../../components/tickets/TicketFinPos";
import Badge from "../../../components/ui/Badge";
import DropdownMenu from "../../../components/ui/DropdownMenu";
import EmptyState from "../../../components/ui/EmptyState";
import { hig } from "../../../design/tokens";
import { useAuthStore } from "../../../store/authStore";
import { bakuDatetimeLocalToIso, toBakuDatetimeLocal } from "../../../utils/dateFormat";
import {
  formatTicketDt,
  orderStatusLabel,
  saleStatusLabel,
  saleStatusVariant,
  scopeLabel
} from "../coursePanelUtils";
import CourseKassaPanel from "./CourseKassaPanel";

type Props = {
  courseId: number;
  preselectExamId?: number;
};

type EditForm = {
  title: string;
  price_amount: number;
  quota: string;
  is_active: boolean;
  event_starts_at: string;
  event_venue: string;
  event_city: string;
  starts_at: string;
  ends_at: string;
};

type TicketsView = "kassa" | "tenzimle";

const fieldClass =
  "min-h-11 w-full rounded-[10px] border-0 bg-[#e8e8ed] px-3 text-[17px] text-[#1d1d1f] outline-none focus:ring-2 focus:ring-[#007aff]/30";
const primaryBtn =
  "inline-flex min-h-11 items-center justify-center rounded-[12px] bg-[#007aff] px-4 text-[17px] font-semibold text-white disabled:opacity-50";

function errDetail(e: unknown, fallback: string): string {
  if (typeof e === "object" && e && "response" in e) {
    const d = (e as { response?: { data?: { detail?: unknown } } }).response?.data?.detail;
    if (typeof d === "string") return d;
  }
  return fallback;
}

function fullCheckoutUrl(t: ExamTicket): string {
  const raw = (t.checkout_url && t.checkout_url.trim()) || `/biletle/${t.id}`;
  if (/^https?:\/\//i.test(raw)) return raw;
  const path = raw.startsWith("/") ? raw : `/${raw}`;
  return `${window.location.origin}${path}`;
}

function optionalIso(local: string): string | null | undefined {
  const v = local.trim();
  if (!v) return null;
  return bakuDatetimeLocalToIso(v);
}

export default function TicketsTab({ courseId, preselectExamId }: Props) {
  const user = useAuthStore((s) => s.user);
  const canWrite = Boolean(
    user && (user.role === "admin" || user.role === "manager" || user.role === "operator")
  );
  const [view, setView] = useState<TicketsView>("kassa");
  const [manageExamId, setManageExamId] = useState<number | undefined>(preselectExamId);

  return (
    <div className="space-y-5">
      <nav aria-label="Bilet bölmələri" className="flex h-11 max-w-sm gap-1 rounded-[12px] bg-[#e8e8ed] p-1">
        {(
          [
            { id: "kassa" as const, label: "Kassa" },
            { id: "tenzimle" as const, label: "Tənzimlə" }
          ] as const
        ).map((t) => {
          const active = view === t.id;
          return (
            <button
              key={t.id}
              type="button"
              onClick={() => setView(t.id)}
              className={`min-h-9 flex-1 rounded-[10px] px-3 text-center text-[15px] font-semibold transition ${
                active ? "bg-white text-[#1d1d1f] shadow-sm" : "text-[#6e6e73] hover:bg-white/60"
              }`}
            >
              {t.label}
            </button>
          );
        })}
      </nav>

      {view === "kassa" ? (
        <CourseKassaPanel
          courseId={courseId}
          preselectExamId={preselectExamId}
          canWrite={canWrite}
          onManage={(examId) => {
            setManageExamId(examId);
            setView("tenzimle");
          }}
        />
      ) : (
        <TicketManagePanel courseId={courseId} canWrite={canWrite} highlightExamId={manageExamId} />
      )}
    </div>
  );
}

export function TicketManagePanel({
  courseId,
  canWrite,
  highlightExamId
}: {
  courseId: number;
  canWrite: boolean;
  highlightExamId?: number;
}) {
  const qc = useQueryClient();
  const [copied, setCopied] = useState(false);
  const [orderModalTicket, setOrderModalTicket] = useState<ExamTicket | null>(null);
  const [ordersModalTicket, setOrdersModalTicket] = useState<ExamTicket | null>(null);
  const [editTicket, setEditTicket] = useState<ExamTicket | null>(null);
  const [orderMode, setOrderMode] = useState<"umumi" | "xususi">("xususi");
  const [selectedStudentIds, setSelectedStudentIds] = useState<Set<number>>(new Set());
  const [autoConfirmBulk, setAutoConfirmBulk] = useState(false);

  const ticketsQ = useQuery({
    queryKey: ["tickets", courseId],
    queryFn: () => listCourseTickets(courseId)
  });

  const ordersQ = useQuery({
    queryKey: ["ticket-orders", ordersModalTicket?.id],
    queryFn: () => listTicketOrders(ordersModalTicket!.id),
    enabled: ordersModalTicket != null
  });

  const studentsQ = useQuery({
    queryKey: ["students-list", courseId],
    queryFn: () => listStudents(courseId),
    enabled: orderModalTicket != null && orderMode === "xususi"
  });

  const studentsByGrade = useMemo(() => {
    const map = new Map<number | "none", Student[]>();
    for (const s of studentsQ.data ?? []) {
      const g = s.grade_level ?? "none";
      const list = map.get(g) ?? [];
      list.push(s);
      map.set(g, list);
    }
    return map;
  }, [studentsQ.data]);

  const gradeKeys = useMemo(() => {
    const keys = [...studentsByGrade.keys()].filter((k) => k !== "none") as number[];
    keys.sort((a, b) => a - b);
    if (studentsByGrade.has("none")) return [...keys, "none" as const];
    return keys;
  }, [studentsByGrade]);

  const editForm = useForm<EditForm>({
    defaultValues: {
      title: "",
      price_amount: 0,
      quota: "",
      is_active: true,
      event_starts_at: "",
      event_venue: "",
      event_city: "",
      starts_at: "",
      ends_at: "",
    },
  });

  const tickets = ticketsQ.data ?? [];

  const invalidateAll = async () => {
    await qc.invalidateQueries({ queryKey: ["tickets", courseId] });
    await qc.invalidateQueries({ queryKey: ["kassa-exams", courseId] });
    await qc.invalidateQueries({ queryKey: ["course-dashboard", courseId] });
  };

  const updateT = useMutation({
    mutationFn: ({ id, payload }: { id: number; payload: Parameters<typeof updateTicket>[1] }) =>
      updateTicket(id, payload),
    onSuccess: async () => {
      setEditTicket(null);
      await invalidateAll();
    }
  });

  const delT = useMutation({
    mutationFn: deleteTicket,
    onSuccess: invalidateAll
  });

  const createBulkO = useMutation({
    mutationFn: ({ ticketId, studentIds }: { ticketId: number; studentIds: number[] }) =>
      createBulkTicketOrders(ticketId, {
        student_ids: studentIds,
        auto_confirm: autoConfirmBulk,
        notes: "Xüsusi sifariş"
      }),
    onSuccess: async () => {
      setSelectedStudentIds(new Set());
      setOrderModalTicket(null);
      await qc.invalidateQueries({ queryKey: ["ticket-orders"] });
      await invalidateAll();
    }
  });

  function toggleGrade(grade: number | "none") {
    const list = studentsByGrade.get(grade) ?? [];
    const ids = list.map((s) => s.id);
    const allSelected = ids.length > 0 && ids.every((id) => selectedStudentIds.has(id));
    setSelectedStudentIds((prev) => {
      const next = new Set(prev);
      if (allSelected) ids.forEach((id) => next.delete(id));
      else ids.forEach((id) => next.add(id));
      return next;
    });
  }

  function openOrderModal(t: ExamTicket) {
    setOrderMode("xususi");
    setSelectedStudentIds(new Set());
    setOrderModalTicket(t);
  }

  const conf = useMutation({
    mutationFn: confirmOrder,
    onSuccess: async () => {
      await qc.invalidateQueries({ queryKey: ["ticket-orders"] });
      await invalidateAll();
    }
  });

  const canc = useMutation({
    mutationFn: cancelOrder,
    onSuccess: async () => {
      await qc.invalidateQueries({ queryKey: ["ticket-orders"] });
      await invalidateAll();
    }
  });

  const openEdit = (t: ExamTicket) => {
    setEditTicket(t);
    editForm.reset({
      title: t.title,
      price_amount: t.price_amount,
      quota: t.quota != null ? String(t.quota) : "",
      is_active: t.is_active,
      event_starts_at: toBakuDatetimeLocal(t.event_starts_at),
      event_venue: t.event_venue ?? "",
      event_city: t.event_city ?? "",
      starts_at: toBakuDatetimeLocal(t.starts_at),
      ends_at: toBakuDatetimeLocal(t.ends_at),
    });
  };

  async function copyUrl(url: string) {
    try {
      await navigator.clipboard.writeText(url);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 2000);
    } catch {
      window.prompt("Satış linkini kopyalayın:", url);
    }
  }

  const editListFloor = editTicket?.list_price_amount ?? 0;
  const editPrice = Number(editForm.watch("price_amount"));
  const editPriceTooLow = Number.isFinite(editPrice) && editPrice < editListFloor;

  return (
    <div className="space-y-4">
      <div>
        <h2 className="text-[20px] font-semibold text-[#1d1d1f]">Bilet tənzimləməsi</h2>
        <p className="mt-1 text-[15px] text-[#6e6e73]">
          Keçirilmə vaxtı, kontingent, satış pəncərəsi və ictimai link.
        </p>
      </div>

      {ticketsQ.isLoading ? (
        <p className="text-[15px] text-[#6e6e73]">Yüklənir…</p>
      ) : tickets.length === 0 ? (
        <EmptyState
          title="Hələ bilet yoxdur"
          description="Kassada Sat düyməsi ilk satışı (və bileti) avtomatik yaradır."
        />
      ) : (
        <div className={`${hig.card} overflow-hidden`}>
          <table className="w-full text-left text-sm">
            <thead className="border-b border-[rgb(60_60_67/0.12)] bg-[#f2f2f7] text-xs uppercase tracking-wide text-[#6e6e73]">
              <tr>
                <th className="px-4 py-3 font-semibold">Bilet</th>
                <th className="hidden px-4 py-3 font-semibold md:table-cell">İmtahan</th>
                <th className="px-4 py-3 font-semibold">Qiymət</th>
                <th className="hidden px-4 py-3 font-semibold lg:table-cell">Kontingent</th>
                <th className="hidden px-4 py-3 font-semibold lg:table-cell">Keçirilmə</th>
                <th className="px-4 py-3 font-semibold">Status</th>
                <th className="px-4 py-3 font-semibold" />
              </tr>
            </thead>
            <tbody className="divide-y divide-[rgb(60_60_67/0.12)]">
              {tickets.map((t) => {
                const quotaPct =
                  t.quota != null && t.quota > 0
                    ? Math.min(100, Math.round(((t.confirmed_count ?? 0) / t.quota) * 100))
                    : null;
                const highlight = highlightExamId != null && t.exam_id === highlightExamId;
                return (
                  <tr key={t.id} className={highlight ? "bg-[#007aff]/5" : "hover:bg-[#f2f2f7]"}>
                    <td className="px-4 py-3">
                      <p className="font-medium text-[#1d1d1f]">{t.title}</p>
                      {!t.is_active ? <span className="text-xs text-[#6e6e73]">Deaktiv</span> : null}
                    </td>
                    <td className="hidden px-4 py-3 md:table-cell">
                      <div className="flex flex-wrap items-center gap-1.5">
                        {t.exam_scope ? (
                          <Badge variant={t.exam_scope === "platform" ? "info" : "neutral"}>{scopeLabel(t.exam_scope)}</Badge>
                        ) : null}
                        <span className="text-[#1d1d1f]">{t.exam_title ?? "—"}</span>
                      </div>
                    </td>
                    <td className="px-4 py-3 tabular-nums text-[#1d1d1f]">
                      {t.price_amount} {t.currency}
                      {t.list_price_amount != null && t.list_price_amount > 0 ? (
                        <span className="block text-[12px] text-[#6e6e73]">
                          rəsmi {t.list_price_amount} {t.currency}
                        </span>
                      ) : null}
                    </td>
                    <td className="hidden px-4 py-3 lg:table-cell">
                      {t.quota != null ? (
                        <div className="min-w-[120px]">
                          <div className="flex justify-between text-xs text-[#6e6e73]">
                            <span>
                              {t.confirmed_count ?? 0}/{t.quota}
                            </span>
                            {t.remaining_quota != null ? <span>qalan {t.remaining_quota}</span> : null}
                          </div>
                          <div className="mt-1 h-1.5 overflow-hidden rounded-full bg-[#e8e8ed]">
                            <div className="h-full rounded-full bg-[#007aff] transition-all" style={{ width: `${quotaPct ?? 0}%` }} />
                          </div>
                        </div>
                      ) : (
                        <span className="text-[#6e6e73]">Limitsiz</span>
                      )}
                    </td>
                    <td className="hidden px-4 py-3 text-xs text-[#6e6e73] lg:table-cell">
                      {t.event_starts_at ? (
                        <>
                          {formatTicketDt(t.event_starts_at)}
                          {[t.event_city, t.event_venue].filter(Boolean).length ? (
                            <span className="block text-[11px]">
                              {[t.event_city, t.event_venue].filter(Boolean).join(" · ")}
                            </span>
                          ) : null}
                        </>
                      ) : (
                        <span className="text-amber-700">Vaxt yazılmayıb</span>
                      )}
                    </td>
                    <td className="px-4 py-3">
                      <Badge variant={saleStatusVariant(t.sale_status)}>{saleStatusLabel(t.sale_status)}</Badge>
                    </td>
                    <td className="px-4 py-3 text-right">
                      {canWrite ? (
                        <DropdownMenu
                          items={[
                            { label: "Redaktə", onClick: () => openEdit(t) },
                            { label: "Xüsusi sifariş", onClick: () => openOrderModal(t) },
                            { label: "Sifarişlər", onClick: () => setOrdersModalTicket(t) },
                            {
                              label: copied ? "Kopyalandı" : "Linki kopyala",
                              onClick: () => copyUrl(fullCheckoutUrl(t))
                            },
                            { type: "divider" },
                            {
                              label: t.is_active ? "Deaktiv et" : "Aktiv et",
                              onClick: () => updateT.mutate({ id: t.id, payload: { is_active: !t.is_active } })
                            },
                            {
                              label: "Sil",
                              variant: "danger",
                              onClick: () => {
                                if (window.confirm("Bilet silinsin?")) delT.mutate(t.id);
                              }
                            }
                          ]}
                        />
                      ) : null}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

      {orderModalTicket ? (
        <Modal title={`Xüsusi sifariş — ${orderModalTicket.title}`} onClose={() => setOrderModalTicket(null)} wide>
          <div className="mb-3 flex rounded-[12px] bg-[#e8e8ed] p-1">
            <button
              type="button"
              className={`min-h-11 flex-1 rounded-[10px] text-[15px] font-semibold ${
                orderMode === "umumi" ? "bg-white text-[#1d1d1f] shadow-sm" : "text-[#6e6e73]"
              }`}
              onClick={() => setOrderMode("umumi")}
            >
              FIN
            </button>
            <button
              type="button"
              className={`min-h-11 flex-1 rounded-[10px] text-[15px] font-semibold ${
                orderMode === "xususi" ? "bg-white text-[#1d1d1f] shadow-sm" : "text-[#6e6e73]"
              }`}
              onClick={() => setOrderMode("xususi")}
            >
              Siniflər
            </button>
          </div>

          {orderMode === "umumi" ? (
            <TicketFinPos
              ticketId={orderModalTicket.id}
              ticketTitle={`${orderModalTicket.price_amount.toFixed(2)} ${orderModalTicket.currency}`}
              onSold={async () => {
                await qc.invalidateQueries({ queryKey: ["ticket-orders"] });
                await invalidateAll();
              }}
            />
          ) : (
            <div className="space-y-3">
              <p className="text-[13px] text-[#6e6e73]">
                Sinif seçin və ya şagirdləri tək-tək işarələyin. Seçilmiş: {selectedStudentIds.size}
              </p>
              {studentsQ.isLoading ? (
                <p className="text-[15px] text-[#6e6e73]">Şagirdlər yüklənir…</p>
              ) : (
                <div className="max-h-72 space-y-3 overflow-y-auto rounded-[12px] bg-[#f2f2f7] p-2">
                  {gradeKeys.map((g) => {
                    const list = studentsByGrade.get(g) ?? [];
                    const ids = list.map((s) => s.id);
                    const allSelected = ids.length > 0 && ids.every((id) => selectedStudentIds.has(id));
                    const label = g === "none" ? "Sinifsiz" : `${g}-ci sinif`;
                    return (
                      <div key={String(g)}>
                        <label className="flex min-h-11 items-center gap-2 rounded-[10px] bg-white px-2 py-1.5 text-sm font-medium">
                          <input type="checkbox" checked={allSelected} onChange={() => toggleGrade(g)} />
                          {label}
                          <span className="text-xs font-normal text-[#6e6e73]">({list.length})</span>
                        </label>
                        <ul className="mt-1 space-y-0.5 pl-2">
                          {list.map((s) => (
                            <li key={s.id}>
                              <label className="flex min-h-11 items-center gap-2 text-sm text-[#1d1d1f]">
                                <input
                                  type="checkbox"
                                  checked={selectedStudentIds.has(s.id)}
                                  onChange={() => {
                                    setSelectedStudentIds((prev) => {
                                      const next = new Set(prev);
                                      if (next.has(s.id)) next.delete(s.id);
                                      else next.add(s.id);
                                      return next;
                                    });
                                  }}
                                />
                                <span className="font-mono text-xs text-[#6e6e73]">{s.student_number}</span>
                                {s.full_name}
                              </label>
                            </li>
                          ))}
                        </ul>
                      </div>
                    );
                  })}
                  {(studentsQ.data ?? []).length === 0 ? (
                    <p className="p-2 text-[15px] text-[#6e6e73]">
                      Bu kursdan əvvəl bilet almış şagird yoxdur. Yeni şagirdə bileti FIN ilə satın.
                    </p>
                  ) : null}
                </div>
              )}
              <label className="flex min-h-11 items-center gap-2 text-[15px] text-[#1d1d1f]">
                <input
                  type="checkbox"
                  checked={autoConfirmBulk}
                  onChange={(e) => setAutoConfirmBulk(e.target.checked)}
                />
                Dərhal təsdiqlə (pul kisəsinə yaz)
              </label>
              <button
                type="button"
                disabled={createBulkO.isPending || selectedStudentIds.size === 0}
                className={`w-full ${primaryBtn}`}
                onClick={() =>
                  createBulkO.mutate({
                    ticketId: orderModalTicket.id,
                    studentIds: [...selectedStudentIds]
                  })
                }
              >
                {createBulkO.isPending ? "Yaradılır…" : `${selectedStudentIds.size} şagird üçün sifariş yarat`}
              </button>
              {createBulkO.isError ? (
                <p className="text-[13px] text-[#ff3b30]">Toplu sifariş alınmadı — kontingenti yoxlayın.</p>
              ) : null}
            </div>
          )}
        </Modal>
      ) : null}

      {ordersModalTicket ? (
        <Modal title={`Sifarişlər — ${ordersModalTicket.title}`} onClose={() => setOrdersModalTicket(null)}>
          {ordersQ.isLoading ? <p className="text-[15px] text-[#6e6e73]">Yüklənir…</p> : null}
          <ul className="max-h-80 space-y-2 overflow-y-auto">
            {(ordersQ.data ?? []).map((o) => (
              <OrderRow key={o.id} order={o} canWrite={canWrite} onConfirm={() => conf.mutate(o.id)} onCancel={() => canc.mutate(o.id)} />
            ))}
            {(ordersQ.data ?? []).length === 0 && !ordersQ.isLoading ? (
              <li className="text-[15px] text-[#6e6e73]">Sifariş yoxdur.</li>
            ) : null}
          </ul>
        </Modal>
      ) : null}

      {editTicket ? (
        <Modal title="Bilet redaktəsi" onClose={() => setEditTicket(null)}>
          <form
            className="grid gap-3"
            onSubmit={editForm.handleSubmit((v) =>
              updateT.mutate({
                id: editTicket.id,
                payload: {
                  title: v.title,
                  price_amount: Number(v.price_amount),
                  quota: v.quota.trim() === "" ? null : Number(v.quota),
                  is_active: v.is_active,
                  event_starts_at: optionalIso(v.event_starts_at),
                  event_venue: v.event_venue.trim() || null,
                  event_city: v.event_city.trim() || null,
                  starts_at: optionalIso(v.starts_at),
                  ends_at: optionalIso(v.ends_at),
                },
              })
            )}
          >
            <label className="text-[13px] font-medium text-[#6e6e73]">
              Başlıq
              <input className={`${fieldClass} mt-1`} {...editForm.register("title", { required: true })} />
            </label>
            <label className="text-[13px] font-medium text-[#6e6e73]">
              Pərakəndə qiymət
              <input
                type="number"
                step="0.01"
                min={editListFloor}
                className={`${fieldClass} mt-1`}
                {...editForm.register("price_amount", { valueAsNumber: true })}
              />
            </label>
            {editListFloor > 0 ? (
              <p className="text-[13px] text-[#6e6e73]">Rəsmi qiymət: {editListFloor.toFixed(2)} AZN</p>
            ) : null}
            {editPriceTooLow ? (
              <p className="text-[13px] text-[#ff3b30]">Pərakəndə qiymət rəsmi qiymətdən aşağı ola bilməz.</p>
            ) : null}
            <label className="text-[13px] font-medium text-[#6e6e73]">
              Kontingent
              <input className={`${fieldClass} mt-1`} placeholder="Boş = limitsiz" {...editForm.register("quota")} />
            </label>
            <p className="text-[13px] font-semibold text-[#1d1d1f]">Keçirilmə (kursun imtahanı)</p>
            <label className="text-[13px] font-medium text-[#6e6e73]">
              Gün və saat
              <input
                type="datetime-local"
                className={`${fieldClass} mt-1`}
                {...editForm.register("event_starts_at")}
              />
              <span className="mt-1 block text-[12px] font-normal text-[#8e8e93]">
                Bu kurs imtahanı nə vaxt keçirir — şagird biletdə bunu görür.
              </span>
            </label>
            <div className="grid gap-3 sm:grid-cols-2">
              <label className="text-[13px] font-medium text-[#6e6e73]">
                Şəhər
                <input className={`${fieldClass} mt-1`} placeholder="Bakı" {...editForm.register("event_city")} />
              </label>
              <label className="text-[13px] font-medium text-[#6e6e73]">
                Məkan
                <input className={`${fieldClass} mt-1`} placeholder="Kurs binası" {...editForm.register("event_venue")} />
              </label>
            </div>
            <p className="text-[13px] font-semibold text-[#1d1d1f]">Satış pəncərəsi (istəyə bağlı)</p>
            <label className="text-[13px] font-medium text-[#6e6e73]">
              Satış başlanğıcı
              <input type="datetime-local" className={`${fieldClass} mt-1`} {...editForm.register("starts_at")} />
            </label>
            <label className="text-[13px] font-medium text-[#6e6e73]">
              Satış bitməsi
              <input type="datetime-local" className={`${fieldClass} mt-1`} {...editForm.register("ends_at")} />
            </label>
            <label className="flex min-h-11 items-center gap-2 text-[15px] text-[#1d1d1f]">
              <input type="checkbox" {...editForm.register("is_active")} />
              Aktiv
            </label>
            <button type="submit" disabled={updateT.isPending || editPriceTooLow} className={primaryBtn}>
              Saxla
            </button>
            {updateT.isError ? (
              <p className="text-[13px] text-[#ff3b30]">{errDetail(updateT.error, "Yenilənmədi.")}</p>
            ) : null}
          </form>
        </Modal>
      ) : null}
    </div>
  );
}

function Modal({
  title,
  children,
  onClose,
  wide
}: {
  title: string;
  children: ReactNode;
  onClose: () => void;
  wide?: boolean;
}) {
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4" onClick={onClose}>
      <div
        className={`w-full rounded-[20px] bg-white p-5 shadow-xl ${wide ? "max-w-xl" : "max-w-md"}`}
        onClick={(e) => e.stopPropagation()}
      >
        <div className="mb-4 flex items-center justify-between">
          <h3 className="font-semibold text-[#1d1d1f]">{title}</h3>
          <button type="button" className="min-h-11 min-w-11 text-[#6e6e73]" onClick={onClose}>
            ✕
          </button>
        </div>
        {children}
      </div>
    </div>
  );
}

function OrderRow({
  order,
  canWrite,
  onConfirm,
  onCancel
}: {
  order: TicketOrder;
  canWrite: boolean;
  onConfirm: () => void;
  onCancel: () => void;
}) {
  const variant = order.status === "confirmed" ? "success" : order.status === "pending" ? "warning" : "neutral";
  return (
    <li className="flex flex-wrap items-center justify-between gap-2 rounded-[12px] bg-[#f2f2f7] px-3 py-2 text-sm">
      <span>
        {order.buyer_name} · {order.quantity} əd · <Badge variant={variant}>{orderStatusLabel(order.status)}</Badge>
      </span>
      {canWrite && order.status === "pending" ? (
        <span className="flex gap-2">
          <button type="button" className="min-h-11 text-[#34c759]" onClick={onConfirm}>
            Təsdiq
          </button>
          <button type="button" className="min-h-11 text-[#ff9500]" onClick={onCancel}>
            Ləğv
          </button>
        </span>
      ) : null}
    </li>
  );
}
