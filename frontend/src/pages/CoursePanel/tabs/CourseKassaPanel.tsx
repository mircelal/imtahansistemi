import { useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ensureKassaTicket,
  getCourseFreeTicketAllowance,
  listKassaExams,
  lookupStudentByFin,
  sellKassaTicket,
  type KassaExam,
  type StudentFinLookup,
  type TicketOrder
} from "../../../api/tickets";
import Badge from "../../../components/ui/Badge";
import EmptyState from "../../../components/ui/EmptyState";
import { hig } from "../../../design/tokens";
import { useAuthStore } from "../../../store/authStore";
import {
  BLOCK_OPTIONS,
  FOREIGN_LANGUAGE_OPTIONS,
  SALE_EXAM_OPTIONS,
  SECTION_OPTIONS,
  gradeOptionLabel,
  gradesForSaleType,
  splitPersonName,
  type SaleExamType,
} from "../../../components/tickets/saleProfile";
import { formatExamDt, scopeLabel } from "../coursePanelUtils";

const FIN_RE = /^[A-Za-z0-9]{7}$/;
const fieldClass =
  "min-h-11 w-full rounded-[10px] border-0 bg-[#e8e8ed] px-3 text-[17px] text-[#1d1d1f] outline-none focus:ring-2 focus:ring-[#007aff]/30 disabled:opacity-70";
const primaryBtn =
  "inline-flex min-h-11 items-center justify-center rounded-[12px] bg-[#007aff] px-4 text-[17px] font-semibold text-white disabled:opacity-50";
const secondaryBtn =
  "inline-flex min-h-11 items-center justify-center rounded-[12px] bg-[#e8e8ed] px-4 text-[15px] font-semibold text-[#007aff]";

function errDetail(e: unknown, fallback: string): string {
  if (typeof e === "object" && e && "response" in e) {
    const d = (e as { response?: { data?: { detail?: unknown } } }).response?.data?.detail;
    if (typeof d === "string") return d;
    if (Array.isArray(d)) {
      const msg = d
        .map((item) => {
          if (typeof item === "string") return item;
          if (item && typeof item === "object" && "msg" in item) return String((item as { msg?: unknown }).msg ?? "");
          return "";
        })
        .filter(Boolean)
        .join(" ");
      if (msg) return msg.replace(/^Value error,\s*/i, "");
    }
  }
  return fallback;
}

function money(n: number, currency = "AZN") {
  return `${n.toFixed(2)} ${currency}`;
}

function kassaSittingLine(exam: KassaExam): string {
  const at = exam.event_starts_at ?? exam.scheduled_at;
  if (!at) return "Keçirilmə vaxtı yazılmayıb — Tənzimlə";
  const place = [exam.event_city ?? exam.city, exam.event_venue ?? exam.venue].filter(Boolean).join(", ");
  return `${formatExamDt(at)}${place ? ` · ${place}` : ""}`;
}

function fullCheckoutUrl(path: string | null | undefined, ticketId?: number | null) {
  const raw = (path && path.trim()) || (ticketId != null ? `/biletle/${ticketId}` : "");
  if (!raw) return "";
  if (/^https?:\/\//i.test(raw)) return raw;
  const p = raw.startsWith("/") ? raw : `/${raw}`;
  return `${window.location.origin}${p}`;
}

type Props = {
  courseId: number;
  preselectExamId?: number;
  canWrite: boolean;
  onManage?: (examId?: number) => void;
};

export default function CourseKassaPanel({ courseId, preselectExamId, canWrite, onManage }: Props) {
  const qc = useQueryClient();
  const [posExamId, setPosExamId] = useState<number | null>(preselectExamId ?? null);
  const [copied, setCopied] = useState(false);
  const [examSearch, setExamSearch] = useState("");

  const kassaQ = useQuery({
    queryKey: ["kassa-exams", courseId],
    queryFn: () => listKassaExams(courseId)
  });

  const exams = kassaQ.data ?? [];
  const filteredExams = useMemo(() => {
    const needle = examSearch.trim().toLowerCase();
    if (!needle) return exams;
    return exams.filter((e) => {
      const hay = [String(e.exam_id), e.title, e.city ?? "", e.venue ?? "", e.scope ?? ""]
        .join(" ")
        .toLowerCase();
      return hay.includes(needle);
    });
  }, [exams, examSearch]);
  const posExam = useMemo(
    () => exams.find((e) => e.exam_id === posExamId) ?? null,
    [exams, posExamId]
  );

  useEffect(() => {
    if (preselectExamId == null) return;
    setPosExamId(preselectExamId);
  }, [preselectExamId]);

  async function copyLink(exam: KassaExam) {
    let url = fullCheckoutUrl(exam.checkout_url, exam.ticket_id);
    if (!url && canWrite) {
      const ticket = await ensureKassaTicket(courseId, { exam_id: exam.exam_id });
      url = fullCheckoutUrl(ticket.checkout_url, ticket.id);
      await qc.invalidateQueries({ queryKey: ["kassa-exams", courseId] });
    }
    if (!url) return;
    try {
      await navigator.clipboard.writeText(url);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 2000);
    } catch {
      window.prompt("Satış linkini kopyalayın:", url);
    }
  }

  return (
    <div className="space-y-4">
      <div>
        <h2 className="text-[20px] font-semibold text-[#1d1d1f]">Kassa</h2>
        <p className="mt-1 text-[15px] text-[#6e6e73]">
          Satışa açıq imtahanı seçin, FIN yazın, təsdiqləyin.
        </p>
      </div>

      {kassaQ.isLoading ? (
        <p className="text-[15px] text-[#6e6e73]">Yüklənir…</p>
      ) : exams.length === 0 ? (
        <EmptyState
          title="Satılacaq imtahan yoxdur"
          description="Admin imtahanı aktiv edib satışa açanda burada görünəcək."
        />
      ) : (
        <>
          <label className="block text-[13px] font-medium text-[#6e6e73]">
            İmtahan axtar
            <input
              className={`${fieldClass} mt-1`}
              type="search"
              placeholder="Ad, şəhər və ya №…"
              value={examSearch}
              onChange={(e) => setExamSearch(e.target.value)}
            />
          </label>
          {filteredExams.length === 0 ? (
            <EmptyState title="Nəticə yoxdur" description="Axtarışa uyğun imtahan tapılmadı." />
          ) : null}
        <ul className={hig.card}>
          {filteredExams.map((exam) => {
            const highlight = preselectExamId === exam.exam_id;
            return (
              <li
                key={exam.exam_id}
                className={`${hig.row} flex flex-wrap items-center gap-3 px-4 py-3 ${
                  highlight ? "bg-[#007aff]/5" : ""
                }`}
              >
                <div className="min-w-[12rem] flex-1">
                  <div className="flex flex-wrap items-center gap-1.5">
                    <p className="text-[17px] font-semibold text-[#1d1d1f]">{exam.title}</p>
                    <Badge variant={exam.scope === "platform" ? "info" : "neutral"}>
                      {scopeLabel(exam.scope)}
                    </Badge>
                  </div>
                  <p className="mt-0.5 text-[13px] text-[#6e6e73]">
                    {kassaSittingLine(exam)}
                    {exam.remaining_quota != null ? ` · qalan ${exam.remaining_quota}` : ""}
                  </p>
                </div>
                <div className="min-w-[8rem]">
                  <p className="text-[12px] font-medium text-[#6e6e73]">
                    {exam.scope === "platform" ? "Adminə ödəniş" : "Rəsmi"}
                  </p>
                  <p className="text-[15px] font-semibold tabular-nums text-[#1d1d1f]">
                    {money(exam.list_price_amount, exam.list_price_currency)}
                  </p>
                  {exam.retail_price_amount > exam.list_price_amount ? (
                    <p className="text-[12px] text-[#6e6e73]">
                      satış {money(exam.retail_price_amount, exam.currency)}
                    </p>
                  ) : null}
                </div>
                {canWrite ? (
                  <div className="flex flex-wrap items-center gap-2">
                    <button
                      type="button"
                      className="text-[15px] font-medium text-[#007aff]"
                      onClick={() => void copyLink(exam)}
                    >
                      {copied ? "Kopyalandı" : "Link"}
                    </button>
                    {onManage ? (
                      <button
                        type="button"
                        className="text-[15px] font-medium text-[#007aff]"
                        onClick={() => onManage(exam.exam_id)}
                      >
                        Tənzimlə
                      </button>
                    ) : null}
                    <button
                      type="button"
                      disabled={!exam.can_sell}
                      className={`min-w-[5.5rem] ${primaryBtn}`}
                      onClick={() => setPosExamId(exam.exam_id)}
                    >
                      Sat
                    </button>
                  </div>
                ) : null}
              </li>
            );
          })}
        </ul>
        </>
      )}

      {posExam && canWrite ? (
        <KassaPosSheet
          key={posExam.exam_id}
          courseId={courseId}
          exam={posExam}
          onClose={() => setPosExamId(null)}
          onSold={async () => {
            await qc.invalidateQueries({ queryKey: ["kassa-exams", courseId] });
            await qc.invalidateQueries({ queryKey: ["tickets", courseId] });
            await qc.invalidateQueries({ queryKey: ["course-dashboard", courseId] });
          }}
        />
      ) : null}
    </div>
  );
}

/** İmtahan sətirindən / dashboarddan birbaşa kassa. */
export function KassaSaleDialog({
  courseId,
  examId,
  onClose,
}: {
  courseId: number;
  examId: number;
  onClose: () => void;
}) {
  const qc = useQueryClient();
  const kassaQ = useQuery({
    queryKey: ["kassa-exams", courseId],
    queryFn: () => listKassaExams(courseId),
  });
  const exam = (kassaQ.data ?? []).find((e) => e.exam_id === examId) ?? null;

  if (kassaQ.isLoading) {
    return (
      <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4" onClick={onClose}>
        <p className="rounded-[16px] bg-white px-6 py-4 text-[15px] text-[#6e6e73]" onClick={(e) => e.stopPropagation()}>
          Kassa açılır…
        </p>
      </div>
    );
  }

  if (!exam || !exam.can_sell) {
    return (
      <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4" onClick={onClose}>
        <div className="max-w-sm rounded-[16px] bg-white p-5" onClick={(e) => e.stopPropagation()}>
          <p className="text-[17px] font-semibold text-[#1d1d1f]">Bu imtahan satışda deyil</p>
          <p className="mt-1 text-[14px] text-[#6e6e73]">
            Yalnız aktiv və satışa açıq imtahanlara bilet satılır.
          </p>
          <button type="button" className={`${primaryBtn} mt-4`} onClick={onClose}>
            Bağla
          </button>
        </div>
      </div>
    );
  }

  return (
    <KassaPosSheet
      courseId={courseId}
      exam={exam}
      onClose={onClose}
      onSold={async () => {
        await qc.invalidateQueries({ queryKey: ["kassa-exams", courseId] });
        await qc.invalidateQueries({ queryKey: ["course-dashboard", courseId] });
      }}
    />
  );
}

function KassaPosSheet({
  courseId,
  exam,
  onClose,
  onSold
}: {
  courseId: number;
  exam: KassaExam;
  onClose: () => void;
  onSold: () => Promise<void> | void;
}) {
  const finRef = useRef<HTMLInputElement>(null);
  const [fin, setFin] = useState("");
  const [lookup, setLookup] = useState<StudentFinLookup | null>(null);
  const [lookupError, setLookupError] = useState<string | null>(null);
  const [looking, setLooking] = useState(false);
  const [firstName, setFirstName] = useState("");
  const [lastName, setLastName] = useState("");
  const [gradeLevel, setGradeLevel] = useState("");
  const [section, setSection] = useState<"" | "az" | "rus">("");
  const [foreignLanguage, setForeignLanguage] = useState<"" | "ingilis" | "alman" | "fransiz" | "rus">("");
  const [examType, setExamType] = useState<"" | SaleExamType>("");
  const [blockChoice, setBlockChoice] = useState("");
  const [phone, setPhone] = useState("");
  const [email, setEmail] = useState("");
  const [price, setPrice] = useState(String(exam.retail_price_amount));
  const [busy, setBusy] = useState(false);
  const [showExtra, setShowExtra] = useState(false);
  const [complimentary, setComplimentary] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [lastSale, setLastSale] = useState<{
    order: TicketOrder;
    fin: string;
    name: string;
    grade: string;
  } | null>(null);

  const role = useAuthStore((s) => s.user?.role);
  const isAdmin = role === "admin";
  const allowanceQ = useQuery({
    queryKey: ["free-ticket-allowance", courseId],
    queryFn: () => getCourseFreeTicketAllowance(courseId),
    enabled: role === "manager",
  });
  const freeRemaining = allowanceQ.data?.remaining ?? 0;
  const canGiveFree = isAdmin || (role === "manager" && freeRemaining > 0);
  const finNorm = fin.trim().toUpperCase();
  const finReady = FIN_RE.test(finNorm);
  const registered = Boolean(lookup?.found);
  const listPrice = exam.list_price_amount;
  const retail = Number(price);
  const priceTooLow = !isAdmin && Number.isFinite(retail) && retail + 1e-9 < listPrice;

  const qc = useQueryClient();

  useEffect(() => {
    finRef.current?.focus();
    void ensureKassaTicket(courseId, { exam_id: exam.exam_id })
      .then(() => qc.invalidateQueries({ queryKey: ["kassa-exams", courseId] }))
      .catch(() => undefined);
  }, [exam.exam_id, courseId, qc]);

  useEffect(() => {
    setPrice(String(exam.retail_price_amount));
  }, [exam.exam_id, exam.retail_price_amount]);

  useEffect(() => {
    if (!finReady) {
      setLookup(null);
      setLookupError(null);
      setLooking(false);
      return;
    }
    let cancelled = false;
    setLooking(true);
    setLastSale(null);
    const t = window.setTimeout(() => {
      lookupStudentByFin(finNorm)
        .then((row) => {
          if (cancelled) return;
          setLookup(row);
          setLookupError(null);
          if (row.found) {
            const name = splitPersonName(row.full_name ?? "");
            setFirstName((cur) => cur.trim() || name.first);
            setLastName((cur) => cur.trim() || name.last);
            setGradeLevel((cur) => cur || (row.grade_level != null ? String(row.grade_level) : ""));
            setSection(
              (cur) =>
                cur || (row.language_section === "az" || row.language_section === "rus" ? row.language_section : "")
            );
            const lang = row.foreign_language;
            setForeignLanguage(
              (cur) =>
                cur ||
                (lang === "ingilis" || lang === "alman" || lang === "fransiz" || lang === "rus" ? lang : "")
            );
            setPhone((cur) => cur || row.phone || "");
            setEmail((cur) => cur || row.email || "");
          }
        })
        .catch((e) => {
          if (cancelled) return;
          setLookup(null);
          setLookupError(errDetail(e, "FIN yoxlanılmadı"));
        })
        .finally(() => {
          if (!cancelled) setLooking(false);
        });
    }, 400);
    return () => {
      cancelled = true;
      window.clearTimeout(t);
    };
  }, [finNorm, finReady]);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    if (!finReady) {
      setFormError(`FIN 7 simvol olmalıdır. İndi ${finNorm.length} yazılıb.`);
      return;
    }
    if (looking) {
      setFormError("FIN yoxlanılır, bir az gözləyin.");
      return;
    }
    if (!lookup) {
      setFormError(lookupError || "FIN yoxlanılmadı. Kodu yenidən yazın.");
      return;
    }
    if (complimentary && !canGiveFree) {
      setFormError("Bu kurs üçün ödənişsiz bilet icazəsi yoxdur.");
      return;
    }
    if (!complimentary && priceTooLow) {
      setFormError("Müştəridən alınan məbləğ rəsmi qiymətdən aşağı ola bilməz.");
      return;
    }
    const fullName = `${firstName.trim()} ${lastName.trim()}`.trim();
    if (!firstName.trim() || !lastName.trim()) {
      setFormError("Ad və soyad yazın");
      return;
    }
    const grade = Number(gradeLevel);
    const allowedGrades = gradesForSaleType(examType);
    if (!examType || !Number.isInteger(grade) || !allowedGrades.includes(grade)) {
      setFormError("İmtahan növünü və sinifi seçin");
      return;
    }
    if (!section) {
      setFormError("Bölməni seçin");
      return;
    }
    if (examType === "buraxilis" && !foreignLanguage) {
      setFormError("Buraxılış üçün xarici dili seçin");
      return;
    }
    const [block, subblock] = examType === "blok" ? blockChoice.split("|") : ["", ""];
    if (examType === "blok" && !BLOCK_OPTIONS.some((o) => o.value === blockChoice)) {
      setFormError("Blok seçin");
      return;
    }
    setBusy(true);
    setFormError(null);
    try {
      const order = await sellKassaTicket(courseId, {
        exam_id: exam.exam_id,
        fin_code: finNorm,
        full_name: fullName,
        grade_level: grade,
        language_section: section,
        foreign_language: foreignLanguage || undefined,
        sale_exam_type: examType,
        sale_block: examType === "blok" ? (block as "1" | "2" | "3" | "4") : undefined,
        sale_subblock: subblock === "informatika" || subblock === "cografiya" ? subblock : undefined,
        buyer_phone: phone.trim() || undefined,
        buyer_email: email.trim() || undefined,
        price_amount: complimentary ? undefined : Number.isFinite(retail) ? retail : undefined,
        complimentary
      });
      setLastSale({ order, fin: finNorm, name: fullName, grade: gradeLevel });
      await qc.invalidateQueries({ queryKey: ["course-sales", courseId] });
      await qc.invalidateQueries({ queryKey: ["free-ticket-allowance", courseId] });
      setFin("");
      setLookup(null);
      setFirstName("");
      setLastName("");
      setGradeLevel("");
      setSection("");
      setForeignLanguage("");
      setExamType("");
      setBlockChoice("");
      setPhone("");
      setEmail("");
      await onSold();
      window.setTimeout(() => finRef.current?.focus(), 50);
    } catch (err) {
      setFormError(errDetail(err, "Satış alınmadı"));
    } finally {
      setBusy(false);
    }
  }

  const markup = Number.isFinite(retail) ? retail - listPrice : 0;
  const gradeChoices = gradesForSaleType(examType);
  const finHint = finNorm.length > 0 && finNorm.length < 7 ? `FIN 7 simvol olmalıdır. İndi ${finNorm.length} yazılıb.` : "";
  const canSubmit = !busy && !looking;

  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-black/40 p-0 sm:items-center sm:p-4" onClick={onClose}>
      <div
        className="max-h-[92vh] w-full overflow-y-auto rounded-t-[20px] bg-white p-5 shadow-xl sm:max-w-md sm:rounded-[20px]"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="mb-4 flex items-start justify-between gap-3">
          <div>
            <p className={hig.kicker}>Kassa</p>
            <h3 className="text-[20px] font-semibold text-[#1d1d1f]">{exam.title}</h3>
            <p className="mt-1 text-[13px] text-[#6e6e73]">{kassaSittingLine(exam)}</p>
          </div>
          <button type="button" className="min-h-11 min-w-11 text-[#6e6e73]" onClick={onClose} aria-label="Bağla">
            ✕
          </button>
        </div>

        {lastSale ? (
          <div className="flex flex-col items-center px-1 py-2 text-center">
            <h4 className="text-[22px] font-semibold text-[#1d1d1f]">
              {lastSale.order.payment_method === "free" ? "Ödənişsiz bilet verildi" : "Bilet satıldı"}
            </h4>
            <p className="mt-1 text-[13px] text-[#6e6e73]">Şagird bu bileti imtahana gətirir.</p>
            {lastSale.order.admit_token ? (
              <>
                <img
                  src={`/api/public/admit/${lastSale.order.admit_token}/card.jpg`}
                  alt="İmtahan bileti"
                  className="mt-4 w-full rounded-[16px] border border-[#f2f2f7]"
                />
                <div className="mt-3 grid w-full grid-cols-2 gap-2">
                  <a
                    href={`/api/public/admit/${lastSale.order.admit_token}/card.pdf`}
                    download
                    className={`${secondaryBtn} w-full`}
                  >
                    PDF
                  </a>
                  <a
                    href={`/api/public/admit/${lastSale.order.admit_token}/card.jpg`}
                    download
                    className={`${secondaryBtn} w-full`}
                  >
                    JPG
                  </a>
                </div>
              </>
            ) : (
              <p className="mt-3 text-[15px] text-[#6e6e73]">
                {lastSale.name} · {lastSale.grade}-ci sinif · FIN {lastSale.fin}
              </p>
            )}
            <button
              type="button"
              className={`${primaryBtn} mt-6 w-full`}
              onClick={() => {
                setLastSale(null);
                window.setTimeout(() => finRef.current?.focus(), 50);
              }}
            >
              Növbəti şagird
            </button>
            <button type="button" className={`${secondaryBtn} mt-2 w-full`} onClick={onClose}>
              Bağla
            </button>
          </div>
        ) : (
        <>
        <div className="mb-4 grid grid-cols-3 gap-2 rounded-[12px] bg-[#f2f2f7] p-3">
          <div>
            <p className="text-[12px] text-[#6e6e73]">
              {exam.scope === "platform" ? "Adminə ödəyəcəksiniz" : "Rəsmi"}
            </p>
            <p className="text-[17px] font-semibold tabular-nums text-[#1d1d1f]">
              {money(listPrice, exam.list_price_currency)}
            </p>
          </div>
          <div>
            <p className="text-[12px] text-[#6e6e73]">Müştəridən</p>
            <p className="text-[17px] font-semibold tabular-nums text-[#1d1d1f]">
              {complimentary ? money(0, exam.currency) : Number.isFinite(retail) ? money(retail, exam.currency) : "—"}
            </p>
          </div>
          <div>
            <p className="text-[12px] text-[#6e6e73]">Kurs payı</p>
            <p className="text-[17px] font-semibold tabular-nums text-[#1d1d1f]">
              {complimentary ? money(0) : Number.isFinite(markup) ? money(Math.max(0, markup)) : "—"}
            </p>
            {markup < 0 ? (
              <p className="text-[12px] text-[#ff3b30]">Admin tarifindən aşağı</p>
            ) : null}
          </div>
        </div>

        <form className="grid gap-4" onSubmit={onSubmit}>
          <section className="grid gap-3">
            <p className="text-[13px] font-semibold text-[#6e6e73]">Şagird</p>
            <label>
              <span className={hig.kicker}>FIN</span>
              <input
                ref={finRef}
                className={`${fieldClass} mt-1 uppercase tracking-[0.12em]`}
                value={fin}
                maxLength={7}
                autoComplete="off"
                autoCapitalize="characters"
                placeholder="7 simvol"
                onChange={(e) => setFin(e.target.value.replace(/[^A-Za-z0-9]/g, "").slice(0, 7))}
              />
            </label>
            {finHint ? <p className="text-[13px] text-[#ff3b30]">{finHint}</p> : null}
            {looking ? <p className="text-[13px] text-[#6e6e73]">Axtarılır…</p> : null}
            {lookupError ? <p className="text-[13px] text-[#ff3b30]">{lookupError}</p> : null}
            <div className="grid grid-cols-2 gap-3">
              <label>
                <span className={hig.kicker}>Ad</span>
                <input
                  className={`${fieldClass} mt-1`}
                  value={firstName}
                  required
                  autoComplete="given-name"
                  placeholder="Ad"
                  onChange={(e) => setFirstName(e.target.value)}
                />
              </label>
              <label>
                <span className={hig.kicker}>Soyad</span>
                <input
                  className={`${fieldClass} mt-1`}
                  value={lastName}
                  required
                  autoComplete="family-name"
                  placeholder="Soyad"
                  onChange={(e) => setLastName(e.target.value)}
                />
              </label>
            </div>
            <label>
              <span className={hig.kicker}>İmtahan növü</span>
              <select
                className={`${fieldClass} mt-1`}
                value={examType}
                required
                onChange={(e) => {
                  const next = e.target.value as "" | SaleExamType;
                  setExamType(next);
                  const allowed = gradesForSaleType(next);
                  if (next && allowed.length === 1) setGradeLevel(String(allowed[0]));
                  else if (gradeLevel && !allowed.includes(Number(gradeLevel))) setGradeLevel("");
                  if (next !== "blok") setBlockChoice("");
                }}
              >
                <option value="">İmtahan növü seçin</option>
                {SALE_EXAM_OPTIONS.map((o) => (
                  <option key={o.value} value={o.value}>
                    {o.label}
                  </option>
                ))}
              </select>
            </label>
            <div className="grid grid-cols-2 gap-3">
              <label>
                <span className={hig.kicker}>Sinif</span>
                <select
                  className={`${fieldClass} mt-1`}
                  value={gradeLevel}
                  required
                  onChange={(e) => setGradeLevel(e.target.value)}
                >
                  <option value="">Sinif seçin</option>
                  {gradeChoices.map((n) => (
                    <option key={n} value={n}>
                      {gradeOptionLabel(n)}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                <span className={hig.kicker}>Bölmə</span>
                <select
                  className={`${fieldClass} mt-1`}
                  value={section}
                  required
                  onChange={(e) => setSection(e.target.value as "" | "az" | "rus")}
                >
                  <option value="">Bölmə seçin</option>
                  {SECTION_OPTIONS.map((o) => (
                    <option key={o.value} value={o.value}>
                      {o.label}
                    </option>
                  ))}
                </select>
              </label>
            </div>
            <label>
              <span className={hig.kicker}>Xarici dil{examType === "buraxilis" ? "" : " (istəyə bağlı)"}</span>
              <select
                className={`${fieldClass} mt-1`}
                value={foreignLanguage}
                required={examType === "buraxilis"}
                onChange={(e) =>
                  setForeignLanguage(e.target.value as "" | "ingilis" | "alman" | "fransiz" | "rus")
                }
              >
                <option value="">{examType === "buraxilis" ? "Xarici dil seçin" : "Seçilməyib"}</option>
                {FOREIGN_LANGUAGE_OPTIONS.map((o) => (
                  <option key={o.value} value={o.value}>
                    {o.label}
                  </option>
                ))}
              </select>
            </label>
            {examType === "blok" ? (
              <label>
                <span className={hig.kicker}>Blok</span>
                <select
                  className={`${fieldClass} mt-1`}
                  value={blockChoice}
                  required
                  onChange={(e) => setBlockChoice(e.target.value)}
                >
                  <option value="">Blok seçin</option>
                  {BLOCK_OPTIONS.map((o) => (
                    <option key={o.value} value={o.value}>
                      {o.label}
                    </option>
                  ))}
                </select>
              </label>
            ) : null}
            {finReady && lookup && !looking && registered ? (
              <p className="rounded-[12px] bg-[#34c759]/12 px-3 py-2 text-[13px] text-[#1d1d1f]">
                Bu FIN artıq qeydiyyatdadır
                {lookup.course_name ? ` · ${lookup.course_name}` : ""}
                {lookup.student_number ? ` · ${lookup.student_number}` : ""}
              </p>
            ) : null}
            {finReady && lookup && !looking && !registered ? (
              <p className="rounded-[12px] bg-[#ff9500]/12 px-3 py-2 text-[13px] text-[#1d1d1f]">
                Bu FIN sistemdə yoxdur. Satış zamanı şagird qeydiyyatı yaradılacaq.
              </p>
            ) : null}
          </section>

          <section className="grid gap-3">
            <p className="text-[13px] font-semibold text-[#6e6e73]">Qiymət</p>
            {role === "manager" && allowanceQ.data && freeRemaining <= 0 ? (
              <p className="text-[13px] text-[#6e6e73]">
                {allowanceQ.data.quota <= 0
                  ? "Administrator bu kursa ödənişsiz bilet icazəsi verməyib."
                  : "Bu kursun ödənişsiz bilet icazəsi bitib."}
              </p>
            ) : null}
            {canGiveFree ? (
              <label className="flex min-h-11 items-center gap-3 text-[15px] text-[#1d1d1f]">
                <input
                  type="checkbox"
                  className="h-5 w-5 accent-[#0B5F5C]"
                  checked={complimentary}
                  onChange={(e) => setComplimentary(e.target.checked)}
                />
                Ödənişsiz bilet
                {role === "manager" ? ` · qalan ${freeRemaining}` : ""}
              </label>
            ) : null}
            {complimentary ? (
              <p className="rounded-[12px] bg-[#e8e8ed] px-3 py-2 text-[13px] text-[#1d1d1f]">
                Şagird ödəmir. Kurs rəsmi qiyməti ({money(listPrice)}) platformaya ödəyir.
              </p>
            ) : (
              <>
                <label>
                  <span className={hig.kicker}>Müştəridən</span>
                  <input
                    className={`${fieldClass} mt-1 tabular-nums`}
                    type="number"
                    step="0.01"
                    min={listPrice}
                    value={price}
                    onChange={(e) => setPrice(e.target.value)}
                  />
                </label>
                {priceTooLow ? (
                  <p className="text-[13px] text-[#ff3b30]">Pərakəndə qiymət rəsmi qiymətdən aşağı ola bilməz.</p>
                ) : null}
              </>
            )}
          </section>

          <section>
            <button
              type="button"
              className="text-[15px] font-semibold text-[#007aff]"
              onClick={() => setShowExtra((v) => !v)}
            >
              {showExtra ? "Əlavə məlumatı gizlət" : "Telefon və e-poçt"}
            </button>
            {showExtra ? (
              <div className="mt-3 grid gap-3">
                <label>
                  <span className={hig.kicker}>Telefon</span>
                  <input
                    className={`${fieldClass} mt-1`}
                    value={phone}
                    inputMode="tel"
                    onChange={(e) => setPhone(e.target.value)}
                  />
                </label>
                <label>
                  <span className={hig.kicker}>E-poçt</span>
                  <input
                    className={`${fieldClass} mt-1`}
                    type="email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                  />
                </label>
              </div>
            ) : null}
          </section>

          <button type="submit" disabled={!canSubmit} className={`w-full ${primaryBtn}`}>
            {busy ? (complimentary ? "Verilir…" : "Satılır…") : complimentary ? "Ödənişsiz bilet ver" : "Sat və təsdiqlə"}
          </button>
          {formError ? <p className="text-[13px] text-[#ff3b30]">{formError}</p> : null}
          <button type="button" className={`w-full ${secondaryBtn}`} onClick={onClose}>
            Bağla
          </button>
        </form>
        </>
        )}
      </div>
    </div>
  );
}
