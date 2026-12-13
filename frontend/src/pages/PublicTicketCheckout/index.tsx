import { useMutation, useQuery } from "@tanstack/react-query";
import axios from "axios";
import { useEffect, useState, type FormEvent } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { me } from "../../api/auth";
import {
  fetchPublicTicket,
  publicTicketCheckout,
  studentTicketCheckout,
  syncPaymentIntent,
} from "../../api/payments";
import { fetchSellingCourses, type SellingCourse } from "../../api/tickets";
import Button from "../../components/ui/Button";
import { hig } from "../../design/tokens";
import { useAuthStore } from "../../store/authStore";

function errMsg(e: unknown): string {
  if (axios.isAxiosError(e)) {
    const d = e.response?.data as { detail?: string } | undefined;
    if (typeof d?.detail === "string") return d.detail;
  }
  return "Xəta baş verdi.";
}

type BuyPath = "choose" | "online" | "course";

export default function PublicTicketCheckoutPage() {
  const { ticketId } = useParams();
  const id = Number(ticketId);
  const [sp] = useSearchParams();
  const paid = sp.get("paid");
  const intentId = sp.get("intent");

  const token = useAuthStore((s) => s.token);
  const user = useAuthStore((s) => s.user);
  const setUser = useAuthStore((s) => s.setUser);
  const isStudent = Boolean(token && user?.role === "student");

  const [path, setPath] = useState<BuyPath>("choose");
  const [buyerName, setBuyerName] = useState("");
  const [buyerEmail, setBuyerEmail] = useState("");
  const [buyerPhone, setBuyerPhone] = useState("");
  const [quantity, setQuantity] = useState(1);
  const [syncNote, setSyncNote] = useState<string | null>(null);
  const [pickedCourseId, setPickedCourseId] = useState<number | null>(null);

  useEffect(() => {
    if (!token || user) return;
    me()
      .then((u) => setUser(u))
      .catch(() => undefined);
  }, [token, user, setUser]);

  useEffect(() => {
    if (user?.role === "student") {
      setBuyerName(user.full_name || "");
      setBuyerEmail(user.email || "");
    }
  }, [user]);

  useEffect(() => {
    if (paid !== "1" || !intentId) return;
    let cancelled = false;
    syncPaymentIntent(intentId)
      .then((intent) => {
        if (!cancelled) {
          setSyncNote(intent.status === "paid" ? "Ödəniş təsdiqləndi." : `Status: ${intent.status}`);
        }
      })
      .catch(() => {
        if (!cancelled) setSyncNote(null);
      });
    return () => {
      cancelled = true;
    };
  }, [paid, intentId]);

  const ticketQ = useQuery({
    queryKey: ["public-ticket", id],
    queryFn: () => fetchPublicTicket(id),
    enabled: Number.isFinite(id) && id > 0,
  });

  const coursesQ = useQuery({
    queryKey: ["selling-courses", id],
    queryFn: () => fetchSellingCourses(id),
    enabled: Number.isFinite(id) && id > 0 && path === "course",
  });

  const redirectCheckout = (checkoutUrl: string) => {
    window.location.href = checkoutUrl;
  };

  const guestMut = useMutation({
    mutationFn: () =>
      publicTicketCheckout(id, {
        buyer_name: buyerName.trim(),
        buyer_email: buyerEmail.trim(),
        buyer_phone: buyerPhone.trim() || undefined,
        quantity,
        return_url: `${window.location.origin}/biletle/${id}?paid=1`,
        cancel_url: `${window.location.origin}/biletle/${id}?paid=0`,
      }),
    onSuccess: (res) => redirectCheckout(res.checkout_url),
  });

  const studentMut = useMutation({
    mutationFn: () =>
      studentTicketCheckout(id, {
        quantity,
        return_url: `${window.location.origin}/biletle/${id}?paid=1`,
        cancel_url: `${window.location.origin}/biletle/${id}?paid=0`,
      }),
    onSuccess: (res) => redirectCheckout(res.checkout_url),
  });

  const onSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (isStudent) studentMut.mutate();
    else guestMut.mutate();
  };

  const ticket = ticketQ.data;
  const pending = guestMut.isPending || studentMut.isPending;
  const error = guestMut.error || studentMut.error;
  const courses = coursesQ.data ?? [];
  const picked = courses.find((c) => c.course_id === pickedCourseId) ?? null;

  return (
    <div className="min-h-screen bg-[#f2f2f7] px-4 py-10">
      <div className="mx-auto max-w-lg">
        <p className={hig.kicker}>Bilet alışı</p>
        {ticketQ.isLoading ? (
          <p className="mt-4 text-[#6e6e73]">Yüklənir…</p>
        ) : ticketQ.isError ? (
          <p className="mt-4 text-[#ff3b30]">{errMsg(ticketQ.error)}</p>
        ) : ticket ? (
          <>
            <h1 className={`mt-1 ${hig.title}`}>{ticket.title}</h1>
            <p className="mt-2 text-[17px] text-[#6e6e73]">
              {ticket.price_amount.toFixed(2)} {ticket.currency}
              {ticket.exam_title ? ` · ${ticket.exam_title}` : ""}
            </p>
            {paid === "1" ? (
              <p className="mt-6 rounded-[16px] bg-[#34c759]/12 px-4 py-3 text-[15px] text-[#1d1d1f]">
                {syncNote || "Ödəniş uğurlu görünür. Təsdiq e-poçtunu yoxlayın."}
              </p>
            ) : null}
            {paid === "0" ? (
              <p className="mt-6 rounded-[16px] bg-[#ff9500]/12 px-4 py-3 text-[15px] text-[#1d1d1f]">
                Ödəniş ləğv edildi və ya tamamlanmadı.
              </p>
            ) : null}

            {path === "choose" ? (
              <div className="mt-6 space-y-3">
                <p className="text-[15px] text-[#6e6e73]">Necə almaq istəyirsiniz?</p>
                <button
                  type="button"
                  className={`${hig.card} flex min-h-14 w-full flex-col items-start px-5 py-4 text-left`}
                  onClick={() => setPath("online")}
                >
                  <span className="text-[17px] font-semibold text-[#1d1d1f]">Onlayn al</span>
                  <span className="mt-0.5 text-[13px] text-[#6e6e73]">Kartla ödəyin, bilet dərhal təsdiqlənir.</span>
                </button>
                <button
                  type="button"
                  className={`${hig.card} flex min-h-14 w-full flex-col items-start px-5 py-4 text-left`}
                  onClick={() => setPath("course")}
                >
                  <span className="text-[17px] font-semibold text-[#1d1d1f]">Kursdan al</span>
                  <span className="mt-0.5 text-[13px] text-[#6e6e73]">
                    Kursa gedin — ünvan və əlaqə göstərilir. Onlayn ödəniş yoxdur.
                  </span>
                </button>
              </div>
            ) : null}

            {path === "online" ? (
              <>
                <button
                  type="button"
                  className="mt-4 text-[15px] font-medium text-[#007aff]"
                  onClick={() => setPath("choose")}
                >
                  ‹ Geri
                </button>
                {isStudent ? (
                  <p className="mt-4 rounded-[12px] bg-[#e8e8ed] px-3 py-2 text-[15px] text-[#1d1d1f]">
                    Daxil olmusunuz: <strong>{user?.full_name}</strong> — bir kliklə ödəyə bilərsiniz.
                  </p>
                ) : (
                  <p className="mt-4 text-[15px] text-[#6e6e73]">
                    Hesabınız varsa{" "}
                    <Link className="font-medium text-[#007aff]" to="/login">
                      daxil olun
                    </Link>
                    , sonra bu səhifəyə qayıdın.
                  </p>
                )}

                <form onSubmit={onSubmit} className={`mt-6 space-y-4 ${hig.card} p-5`}>
                  {!isStudent ? (
                    <>
                      <div>
                        <label className="mb-1 block text-[13px] font-medium text-[#6e6e73]">Ad soyad</label>
                        <input
                          required
                          className="min-h-11 w-full rounded-[10px] border-0 bg-[#e8e8ed] px-3 text-[17px] outline-none focus:ring-2 focus:ring-[#007aff]/30"
                          value={buyerName}
                          onChange={(e) => setBuyerName(e.target.value)}
                        />
                      </div>
                      <div>
                        <label className="mb-1 block text-[13px] font-medium text-[#6e6e73]">E-poçt</label>
                        <input
                          required
                          type="email"
                          className="min-h-11 w-full rounded-[10px] border-0 bg-[#e8e8ed] px-3 text-[17px] outline-none focus:ring-2 focus:ring-[#007aff]/30"
                          value={buyerEmail}
                          onChange={(e) => setBuyerEmail(e.target.value)}
                        />
                      </div>
                      <div>
                        <label className="mb-1 block text-[13px] font-medium text-[#6e6e73]">Telefon</label>
                        <input
                          className="min-h-11 w-full rounded-[10px] border-0 bg-[#e8e8ed] px-3 text-[17px] outline-none focus:ring-2 focus:ring-[#007aff]/30"
                          value={buyerPhone}
                          onChange={(e) => setBuyerPhone(e.target.value)}
                        />
                      </div>
                    </>
                  ) : null}
                  <div>
                    <label className="mb-1 block text-[13px] font-medium text-[#6e6e73]">Say</label>
                    <input
                      type="number"
                      min={1}
                      className="min-h-11 w-full rounded-[10px] border-0 bg-[#e8e8ed] px-3 text-[17px] outline-none focus:ring-2 focus:ring-[#007aff]/30"
                      value={quantity}
                      onChange={(e) => setQuantity(Math.max(1, Number(e.target.value) || 1))}
                    />
                  </div>
                  <Button type="submit" disabled={pending} className="w-full">
                    {pending
                      ? "Yönləndirilir…"
                      : ticket.price_amount <= 0
                        ? "Pulsuz bileti al"
                        : "Ödənişə keç"}
                  </Button>
                  {error ? <p className="text-[13px] text-[#ff3b30]">{errMsg(error)}</p> : null}
                </form>
              </>
            ) : null}

            {path === "course" ? (
              <>
                <button
                  type="button"
                  className="mt-4 text-[15px] font-medium text-[#007aff]"
                  onClick={() => {
                    setPath("choose");
                    setPickedCourseId(null);
                  }}
                >
                  ‹ Geri
                </button>
                <p className="mt-4 text-[15px] text-[#6e6e73]">
                  Kurs seçin, ünvanına gedin və bileti yerində alın. Bu yolda onlayn ödəniş yoxdur.
                </p>
                {coursesQ.isLoading ? (
                  <p className="mt-4 text-[#6e6e73]">Kurslar yüklənir…</p>
                ) : coursesQ.isError ? (
                  <p className="mt-4 text-[#ff3b30]">{errMsg(coursesQ.error)}</p>
                ) : courses.length === 0 ? (
                  <p className={`mt-4 ${hig.card} px-5 py-6 text-center text-[15px] text-[#6e6e73]`}>
                    Hazırda bu imtahanı satan aktiv kurs yoxdur.
                  </p>
                ) : (
                  <ul className="mt-4 space-y-2">
                    {courses.map((c) => (
                      <li key={`${c.course_id}-${c.ticket_id}`}>
                        <button
                          type="button"
                          onClick={() => setPickedCourseId(c.course_id)}
                          className={`${hig.card} w-full px-5 py-4 text-left ${
                            pickedCourseId === c.course_id ? "ring-2 ring-[#007aff]/40" : ""
                          }`}
                        >
                          <p className="text-[17px] font-semibold text-[#1d1d1f]">{c.course_name}</p>
                          <p className="mt-0.5 text-[13px] text-[#6e6e73]">
                            {c.price_amount.toFixed(2)} {c.currency}
                            {c.address ? ` · ${c.address}` : ""}
                          </p>
                        </button>
                      </li>
                    ))}
                  </ul>
                )}
                {picked ? <CoursePickupCard course={picked} /> : null}
              </>
            ) : null}
          </>
        ) : null}
      </div>
    </div>
  );
}

function CoursePickupCard({ course }: { course: SellingCourse }) {
  return (
    <div className={`mt-4 space-y-3 ${hig.card} p-5`}>
      <p className="text-[13px] font-semibold uppercase tracking-[0.06em] text-[#6e6e73]">Kursa gedib alın</p>
      <h2 className="text-[22px] font-semibold text-[#1d1d1f]">{course.course_name}</h2>
      {course.address ? <p className="text-[17px] text-[#1d1d1f]">{course.address}</p> : (
        <p className="text-[15px] text-[#6e6e73]">Ünvan göstərilməyib — kursla əlaqə saxlayın.</p>
      )}
      <ul className="space-y-1 text-[15px] text-[#1d1d1f]">
        {course.phone ? (
          <li>
            Telefon:{" "}
            <a className="font-medium text-[#007aff]" href={`tel:${course.phone}`}>
              {course.phone}
            </a>
          </li>
        ) : null}
        {course.email ? (
          <li>
            E-poçt:{" "}
            <a className="font-medium text-[#007aff]" href={`mailto:${course.email}`}>
              {course.email}
            </a>
          </li>
        ) : null}
      </ul>
      {course.map_url ? (
        <a
          className="inline-flex min-h-11 items-center text-[15px] font-medium text-[#007aff]"
          href={course.map_url}
          target="_blank"
          rel="noreferrer"
        >
          Xəritədə aç
        </a>
      ) : null}
      <p className="rounded-[12px] bg-[#e8e8ed] px-3 py-2 text-[13px] text-[#1d1d1f]">
        Bu kursa gedin və FIN kodunuzla bileti yerində alın. Saytda ödəniş etməyin.
      </p>
    </div>
  );
}
