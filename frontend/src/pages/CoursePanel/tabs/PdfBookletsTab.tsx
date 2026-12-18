import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  cancelBookletOrder,
  confirmBookletOrder,
  createBookletOrder,
  isModuleDisabledError,
  listMyBookletEntitlements,
  listMyBookletOffers,
  listBookletOrders,
  openBookletPdfViewer,
  type BookletCourseOffer,
} from "../../../api/bookletSales";
import { fetchCourseWallet } from "../../../api/finance";
import { getPublicSettings } from "../../../api/settings";
import { getApiErrorMessage } from "../../../api/answerSheets";
import { useAuthStore } from "../../../store/authStore";
import Card from "../../../components/ui/Card";
import Button from "../../../components/ui/Button";
import Badge from "../../../components/ui/Badge";
import EmptyState from "../../../components/ui/EmptyState";
import {
  canManageBookletSales,
  examTypeLabel,
  groupCatalogHierarchy,
  orderStatusAz,
} from "../../bookletSales/hierarchy";

type Props = { courseId: number };

export default function PdfBookletsTab({ courseId }: Props) {
  const user = useAuthStore((s) => s.user);
  const role = user?.role;
  const canManage = canManageBookletSales(role);
  const isOperator = role === "operator";
  const qc = useQueryClient();
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busyOffer, setBusyOffer] = useState<number | null>(null);
  const [viewBusy, setViewBusy] = useState<number | null>(null);

  const flagQ = useQuery({
    queryKey: ["settings", "public"],
    queryFn: getPublicSettings,
    staleTime: 60_000,
  });
  const enabled = Boolean(flagQ.data?.booklet_course_sales_enabled);

  const walletQ = useQuery({
    queryKey: ["course-wallet", courseId],
    queryFn: () => fetchCourseWallet(courseId),
    enabled: enabled && canManage,
  });

  const offersQ = useQuery({
    queryKey: ["booklet-offers-mine", courseId],
    queryFn: () => listMyBookletOffers(courseId, true),
    enabled: enabled && canManage,
    retry: false,
  });

  const ordersQ = useQuery({
    queryKey: ["booklet-orders", courseId],
    queryFn: () => listBookletOrders(courseId),
    enabled: enabled && canManage,
    retry: false,
  });

  const entsQ = useQuery({
    queryKey: ["booklet-ents", courseId],
    queryFn: () => listMyBookletEntitlements(courseId),
    enabled,
    retry: false,
  });

  const tree = useMemo(() => {
    const offers = offersQ.data ?? [];
    const leaves = offers.map((o) => ({
      id: o.catalog_item_id,
      title: o.title || `PDF #${o.catalog_item_id}`,
      grade_level: o.grade_level ?? 0,
      exam_type_slug: o.exam_type_slug || "custom",
      session_id: o.session_id ?? 0,
      language_section: o.language_section,
      price_amount: o.price_amount,
      currency: o.currency,
      offer_id: o.id,
      is_active: o.is_active,
    }));
    return groupCatalogHierarchy(leaves);
  }, [offersQ.data]);

  const ownedCatalogIds = useMemo(
    () => new Set((entsQ.data ?? []).map((e) => e.catalog_item_id)),
    [entsQ.data],
  );

  async function orderAndConfirm(offer: BookletCourseOffer) {
    setBusyOffer(offer.id);
    setErr(null);
    setMsg(null);
    try {
      const order = await createBookletOrder(courseId, offer.id);
      const result = await confirmBookletOrder(order.id);
      setMsg(
        result.order.unit_price_amount <= 0
          ? "0 AZN sifariş təsdiqləndi"
          : "Wallet ilə ödəniş uğurlu oldu",
      );
      await Promise.all([
        qc.invalidateQueries({ queryKey: ["booklet-orders", courseId] }),
        qc.invalidateQueries({ queryKey: ["booklet-ents", courseId] }),
        qc.invalidateQueries({ queryKey: ["course-wallet", courseId] }),
      ]);
    } catch (e) {
      setErr(getApiErrorMessage(e));
    } finally {
      setBusyOffer(null);
    }
  }

  async function onCancel(orderId: number) {
    setErr(null);
    try {
      await cancelBookletOrder(orderId);
      setMsg("Sifariş ləğv edildi");
      await qc.invalidateQueries({ queryKey: ["booklet-orders", courseId] });
    } catch (e) {
      setErr(getApiErrorMessage(e));
    }
  }

  async function onView(entitlementId: number) {
    setViewBusy(entitlementId);
    setErr(null);
    try {
      await openBookletPdfViewer(entitlementId);
    } catch (e) {
      setErr(e instanceof Error ? e.message : getApiErrorMessage(e));
    } finally {
      setViewBusy(null);
    }
  }

  if (flagQ.isLoading) {
    return <p className="text-[15px] text-[#6e6e73]">Yüklənir…</p>;
  }
  if (!enabled) {
    return (
      <EmptyState
        title="Modul aktiv deyil"
        description="PDF kitabça satışı hazırda bağlıdır."
      />
    );
  }
  if (entsQ.isError && isModuleDisabledError(entsQ.error)) {
    return (
      <EmptyState title="Modul aktiv deyil" description="PDF kitabça satışı hazırda bağlıdır." />
    );
  }

  return (
    <div className="space-y-6">
      <div className="rounded-[20px] bg-white px-5 py-4 shadow-[0_1px_2px_rgb(0_0_0/0.06)]">
        <h2 className="text-[17px] font-semibold text-[#1d1d1f]">Sual kitabçası PDF-ləri</h2>
        <p className="mt-1 text-[14px] text-[#6e6e73]">
          {isOperator
            ? "Yalnız əldə edilmiş PDF-lərə baxış və çap."
            : "Sessiya → növ → sinif üzrə təkliflər, sifariş və baxış."}
        </p>
      </div>

      {msg ? (
        <div className="rounded-[14px] bg-[#34c759]/12 px-4 py-3 text-[14px]">{msg}</div>
      ) : null}
      {err ? (
        <div className="rounded-[14px] bg-[#ff3b30]/10 px-4 py-3 text-[14px]">{err}</div>
      ) : null}

      {canManage && (
        <Card padding="none" className="p-4 sm:p-5">
          <p className="text-[13px] text-[#6e6e73]">Kurs kisəsi (backend)</p>
          <p className="text-[22px] font-semibold text-[#1d1d1f]">
            {walletQ.isLoading
              ? "…"
              : `${(walletQ.data?.balance ?? 0).toFixed(2)} ${walletQ.data?.currency ?? "AZN"}`}
          </p>
        </Card>
      )}

      {canManage && (
        <section className="space-y-3">
          <h3 className="text-[15px] font-semibold text-[#1d1d1f]">Təklif olunan PDF-lər</h3>
          {offersQ.isLoading ? (
            <p className="text-[15px] text-[#6e6e73]">Yüklənir…</p>
          ) : tree.length === 0 ? (
            <EmptyState title="Təklif yoxdur" description="Admin hələ qiymət təyin etməyib." />
          ) : (
            tree.map((sess) => (
              <Card key={sess.session_id} padding="none" className="space-y-3 p-4">
                <p className="text-[14px] font-semibold text-[#6e6e73]">
                  Sessiya #{sess.session_id || "—"}
                </p>
                {sess.types.map((ty) => (
                  <div key={ty.exam_type_slug} className="space-y-2">
                    <p className="text-[15px] font-semibold text-[#007aff]">
                      {examTypeLabel(ty.exam_type_slug)}
                    </p>
                    {ty.grades.map((gr) => (
                      <div key={gr.grade_level} className="space-y-2">
                        <p className="text-[13px] text-[#6e6e73]">{gr.grade_level}-ci sinif</p>
                        {gr.items.map((item) => {
                          const owned = ownedCatalogIds.has(item.id);
                          const offer = (offersQ.data ?? []).find((o) => o.id === item.offer_id);
                          const free = (item.price_amount ?? 0) <= 0;
                          return (
                            <div
                              key={item.offer_id}
                              className="flex flex-col gap-2 rounded-[12px] bg-[#f5f5f7] p-3 sm:flex-row sm:items-center sm:justify-between"
                            >
                              <div>
                                <p className="text-[15px] font-medium text-[#1d1d1f]">{item.title}</p>
                                <p className="text-[13px] text-[#6e6e73]">
                                  {(item.price_amount ?? 0).toFixed(2)} {item.currency ?? "AZN"}
                                  {free ? " · pulsuz" : ""}
                                </p>
                              </div>
                              <div className="flex flex-wrap gap-2">
                                {owned ? (
                                  <Badge variant="success">Əldə edilib</Badge>
                                ) : (
                                  <Button
                                    type="button"
                                    size="sm"
                                    disabled={busyOffer === item.offer_id || !offer}
                                    onClick={() => offer && void orderAndConfirm(offer)}
                                  >
                                    {busyOffer === item.offer_id
                                      ? "…"
                                      : free
                                        ? "Pulsuz sifariş"
                                        : "Sifariş et"}
                                  </Button>
                                )}
                              </div>
                            </div>
                          );
                        })}
                      </div>
                    ))}
                  </div>
                ))}
              </Card>
            ))
          )}
        </section>
      )}

      {canManage && (
        <section className="space-y-3">
          <h3 className="text-[15px] font-semibold text-[#1d1d1f]">Sifariş tarixçəsi</h3>
          {ordersQ.isLoading ? (
            <p className="text-[15px] text-[#6e6e73]">Yüklənir…</p>
          ) : (ordersQ.data ?? []).length === 0 ? (
            <EmptyState title="Sifariş yoxdur" />
          ) : (
            (ordersQ.data ?? []).map((o) => (
              <Card
                key={o.id}
                padding="none"
                className="flex flex-col gap-2 p-4 sm:flex-row sm:items-center sm:justify-between"
              >
                <div>
                  <p className="text-[15px] font-semibold text-[#1d1d1f]">#{o.id}</p>
                  <p className="text-[13px] text-[#6e6e73]">
                    {o.unit_price_amount.toFixed(2)} {o.currency}
                    {o.payment_method ? ` · ${o.payment_method}` : ""}
                  </p>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <Badge
                    variant={
                      o.status === "confirmed"
                        ? "success"
                        : o.status === "cancelled"
                          ? "error"
                          : "warning"
                    }
                  >
                    {orderStatusAz(o.status)}
                  </Badge>
                  {o.status === "pending" ? (
                    <Button
                      type="button"
                      size="sm"
                      variant="secondary"
                      onClick={() => void onCancel(o.id)}
                    >
                      Ləğv et
                    </Button>
                  ) : null}
                </div>
              </Card>
            ))
          )}
        </section>
      )}

      <section className="space-y-3">
        <h3 className="text-[15px] font-semibold text-[#1d1d1f]">Əldə edilmiş PDF-lər</h3>
        {entsQ.isLoading ? (
          <p className="text-[15px] text-[#6e6e73]">Yüklənir…</p>
        ) : (entsQ.data ?? []).length === 0 ? (
          <EmptyState
            title="Hələ PDF yoxdur"
            description={isOperator ? "Kurs hələ PDF əldə etməyib." : "Sifarişi təsdiqləyin."}
          />
        ) : (
          (entsQ.data ?? []).map((e) => (
            <Card
              key={e.id}
              padding="none"
              className="flex flex-col gap-3 p-4 sm:flex-row sm:items-center sm:justify-between"
            >
              <div>
                <p className="text-[15px] font-semibold text-[#1d1d1f]">
                  {e.title ?? `PDF #${e.catalog_item_id}`}
                </p>
                <p className="text-[13px] text-[#6e6e73]">
                  {e.grade_level != null ? `${e.grade_level}-ci sinif` : ""}
                  {e.exam_type_slug ? ` · ${examTypeLabel(e.exam_type_slug)}` : ""}
                </p>
              </div>
              <Button
                type="button"
                size="sm"
                variant="secondary"
                disabled={viewBusy === e.id}
                onClick={() => void onView(e.id)}
              >
                {viewBusy === e.id ? "Açılır…" : "Bax / Çap"}
              </Button>
            </Card>
          ))
        )}
      </section>
    </div>
  );
}
