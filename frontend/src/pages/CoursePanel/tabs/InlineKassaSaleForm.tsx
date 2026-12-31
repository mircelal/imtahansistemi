import { useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ensureKassaTicket,
  getCourseFreeTicketAllowance,
  lookupStudentByFin,
  sellKassaTicket,
  type KassaExam,
  type StudentFinLookup,
  type TicketOrder,
} from "../../../api/tickets";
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
import { formatExamDt } from "../coursePanelUtils";
import KassaSittingEditor from "./KassaSittingEditor";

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

function normSection(raw: string | null | undefined): "" | "az" | "rus" {
  const s = (raw ?? "").trim().toLowerCase();
  if (s === "az" || s.startsWith("az")) return "az";
  if (s === "rus" || s === "ru" || s.startsWith("ru")) return "rus";
  return "";
}

function kassaSittingLine(exam: KassaExam): string {
  const at = exam.event_starts_at ?? exam.scheduled_at;
  if (!at) return "Keçirilmə vaxtı yazılmayıb";
  const place = [exam.event_city ?? exam.city, exam.event_venue ?? exam.venue].filter(Boolean).join(", ");
  return `${formatExamDt(at)}${place ? ` · ${place}` : ""}`;
}

type Props = {
  courseId: number;
  exams: KassaExam[];
  isLoading?: boolean;
};

export default function InlineKassaSaleForm({ courseId, exams, isLoading }: Props) {
  const qc = useQueryClient();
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
  const [selectedExamId, setSelectedExamId] = useState<number | null>(null);
  const [phone, setPhone] = useState("");
  const [email, setEmail] = useState("");
  const [price, setPrice] = useState("");
  const [busy, setBusy] = useState(false);
  const [showExtra, setShowExtra] = useState(false);
  const [complimentary, setComplimentary] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [lastSale, setLastSale] = useState<{
    order: TicketOrder;
    fin: string;
    name: string;
    grade: string;
    examTitle: string;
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

  const sellableExams = useMemo(() => exams.filter((e) => e.can_sell), [exams]);

  // Sinif seçildikdə həmin sinfə uyğun imtahanlar açılır (bölmə seçilibsə bölməyə görə daralır)
  const gradeExams = useMemo(() => {
    const g = Number(gradeLevel);
    if (!gradeLevel || !Number.isInteger(g)) return [];
    const byGrade = sellableExams.filter((e) => e.grade_level == null || e.grade_level === g);
    if (section) {
      const bySec = byGrade.filter((e) => normSection(e.language_section) === section);
      if (bySec.length > 0) return bySec;
    }
    return byGrade;
  }, [sellableExams, gradeLevel, section]);

  const selectedExam = useMemo(
    () => gradeExams.find((e) => e.exam_id === selectedExamId) ?? null,
    [gradeExams, selectedExamId],
  );

  // Sinfə uyğun cəmi 1 imtahan varsa avtomatik seç; köhnə seçim artıq uyğun deyilsə sıfırla
  useEffect(() => {
    if (gradeExams.length === 1) {
      const only = gradeExams[0]!;
      if (selectedExamId !== only.exam_id) setSelectedExamId(only.exam_id);
      return;
    }
    if (selectedExamId != null && !gradeExams.some((e) => e.exam_id === selectedExamId)) {
      setSelectedExamId(null);
    }
  }, [gradeExams, selectedExamId]);

  // İmtahan seçiləndə qiyməti yenilə, kassa biletini hazırla və bölmə boşdursa tamamla
  useEffect(() => {
    if (!selectedExam) {
      setPrice("");
      return;
    }
    setPrice(String(selectedExam.retail_price_amount));
    const examSec = normSection(selectedExam.language_section);
    if (examSec) {
      setSection((cur) => cur || examSec);
    }
    void ensureKassaTicket(courseId, { exam_id: selectedExam.exam_id })
      .then(() => qc.invalidateQueries({ queryKey: ["kassa-exams", courseId] }))
      .catch(() => undefined);
  }, [selectedExam?.exam_id, selectedExam?.retail_price_amount, courseId, qc]);

  useEffect(() => {
    finRef.current?.focus();
  }, [courseId]);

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
                cur ||
                (row.language_section === "az" || row.language_section === "rus" ? row.language_section : ""),
            );
            const lang = row.foreign_language;
            setForeignLanguage(
              (cur) =>
                cur ||
                (lang === "ingilis" || lang === "alman" || lang === "fransiz" || lang === "rus" ? lang : ""),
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

  const listPrice = selectedExam?.list_price_amount ?? 0;
  const retail = price.trim() === "" ? NaN : Number(price);
  const priceTooLow =
    Boolean(selectedExam) && !isAdmin && Number.isFinite(retail) && retail + 1e-9 < listPrice;
  const markup = selectedExam && Number.isFinite(retail) ? retail - listPrice : 0;
  const gradeChoices = gradesForSaleType(examType);
  const finHint =
    finNorm.length > 0 && finNorm.length < 7 ? `FIN 7 simvol olmalıdır. İndi ${finNorm.length} yazılıb.` : "";
  const canSubmit = !busy && !looking;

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
    if (!selectedExam) {
      setFormError("Sinifə uyğun imtahanı seçin");
      return;
    }
    if (examType === "buraxilis" && !foreignLanguage) {
      setFormError("Buraxılış üçün xarici dili seçin");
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
    const [block, subblock] = examType === "blok" ? blockChoice.split("|") : ["", ""];
    if (examType === "blok" && !BLOCK_OPTIONS.some((o) => o.value === blockChoice)) {
      setFormError("Blok seçin");
      return;
    }
    setBusy(true);
    setFormError(null);
    try {
      const order = await sellKassaTicket(courseId, {
        exam_id: selectedExam.exam_id,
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
        complimentary,
      });
      setLastSale({
        order,
        fin: finNorm,
        name: fullName,
        grade: gradeLevel,
        examTitle: selectedExam.title,
      });
      await Promise.all([
        qc.invalidateQueries({ queryKey: ["course-sales", courseId] }),
        qc.invalidateQueries({ queryKey: ["kassa-exams", courseId] }),
        qc.invalidateQueries({ queryKey: ["course-dashboard", courseId] }),
        qc.invalidateQueries({ queryKey: ["course-wallet", courseId] }),
        qc.invalidateQueries({ queryKey: ["free-ticket-allowance", courseId] }),
      ]);
      setFin("");
      setLookup(null);
      setFirstName("");
      setLastName("");
      setGradeLevel("");
      setSection("");
      setForeignLanguage("");
      setExamType("");
      setBlockChoice("");
      setSelectedExamId(null);
      setPhone("");
      setEmail("");
      setPrice("");
      setComplimentary(false);
      window.setTimeout(() => finRef.current?.focus(), 50);
    } catch (err) {
      setFormError(errDetail(err, "Satış alınmadı"));
    } finally {
      setBusy(false);
    }
  }

  if (lastSale) {
    return (
      <div className="mx-auto flex max-w-md flex-col items-center px-5 py-6 text-center">
        <h4 className="text-[22px] font-semibold text-[#1d1d1f]">
          {lastSale.order.payment_method === "free" ? "Ödənişsiz bilet verildi" : "Bilet satıldı"}
        </h4>
        <p className="mt-1 text-[13px] text-[#6e6e73]">
          {lastSale.examTitle} · Şagird bu bileti imtahana gətirir.
        </p>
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
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-lg px-5 py-5">
      <div className="mb-4">
        <p className={hig.kicker}>Kassa</p>
        <h3 className="text-[20px] font-semibold text-[#1d1d1f]">
          {selectedExam ? selectedExam.title : "Yeni bilet satışı"}
        </h3>
        <p className="mt-1 text-[13px] text-[#6e6e73]">
          {selectedExam
            ? kassaSittingLine(selectedExam)
            : isLoading
              ? "İmtahanlar yüklənir…"
              : "Şagirdin məlumatlarını və sinfini seçin — uyğun imtahanlar açılacaq."}
        </p>
      </div>

      <div className="mb-4 grid grid-cols-3 gap-2 rounded-[12px] bg-[#f2f2f7] p-3">
        <div>
          <p className="text-[12px] text-[#6e6e73]">
            {selectedExam?.scope === "course" ? "Rəsmi" : "Adminə ödəyəcəksiniz"}
          </p>
          <p className="text-[17px] font-semibold tabular-nums text-[#1d1d1f]">
            {selectedExam ? money(listPrice, selectedExam.list_price_currency) : "—"}
          </p>
        </div>
        <div>
          <p className="text-[12px] text-[#6e6e73]">Müştəridən</p>
          <p className="text-[17px] font-semibold tabular-nums text-[#1d1d1f]">
            {selectedExam && complimentary
              ? money(0, selectedExam.currency)
              : selectedExam && Number.isFinite(retail)
                ? money(retail, selectedExam.currency)
                : "—"}
          </p>
        </div>
        <div>
          <p className="text-[12px] text-[#6e6e73]">Kurs payı</p>
          <p className="text-[17px] font-semibold tabular-nums text-[#1d1d1f]">
            {selectedExam && complimentary
              ? money(0, selectedExam.currency)
              : selectedExam && Number.isFinite(markup)
                ? money(Math.max(0, markup), selectedExam.currency)
                : "—"}
          </p>
          {selectedExam && markup < 0 ? (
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
                if (next && allowed.length === 1) {
                  if (gradeLevel !== String(allowed[0])) setSelectedExamId(null);
                  setGradeLevel(String(allowed[0]));
                } else if (gradeLevel && !allowed.includes(Number(gradeLevel))) {
                  setGradeLevel("");
                  setSelectedExamId(null);
                }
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

          {gradeLevel ? (
            <div className="space-y-2 rounded-[14px] bg-[#f5f5f7] p-3">
              <span className={hig.kicker}>
                {gradeOptionLabel(Number(gradeLevel))} üçün imtahanlar
              </span>
              {isLoading ? (
                <p className="text-[13px] text-[#6e6e73]">Yüklənir…</p>
              ) : gradeExams.length === 0 ? (
                <p className="text-[13px] text-[#ff3b30]">
                  Bu sinif üçün satışa açıq imtahan tapılmadı.
                </p>
              ) : (
                <div className="grid gap-2">
                  {gradeExams.map((ex) => {
                    const active = selectedExamId === ex.exam_id;
                    return (
                      <button
                        key={ex.exam_id}
                        type="button"
                        onClick={() => setSelectedExamId(ex.exam_id)}
                        className={`flex w-full items-center justify-between gap-3 rounded-[12px] border px-3 py-2.5 text-left transition ${
                          active
                            ? "border-[#007aff] bg-[#007aff]/10"
                            : "border-transparent bg-white hover:border-[#d1d1d6]"
                        }`}
                      >
                        <div className="min-w-0">
                          <p className="truncate text-[15px] font-semibold text-[#1d1d1f]">
                            {ex.title}
                          </p>
                          <p className="truncate text-[12px] text-[#6e6e73]">
                            {kassaSittingLine(ex)}
                            {ex.remaining_quota != null ? ` · qalan ${ex.remaining_quota}` : ""}
                          </p>
                        </div>
                        <span className="shrink-0 text-[14px] font-semibold tabular-nums text-[#007aff]">
                          {money(ex.retail_price_amount, ex.currency)}
                        </span>
                      </button>
                    );
                  })}
                </div>
              )}
              {selectedExam ? <KassaSittingEditor courseId={courseId} exam={selectedExam} /> : null}
            </div>
          ) : null}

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
              {lookup.student_number ? (
                <>
                  {" · İş nömrəsi "}
                  <b className="tabular-nums">{lookup.student_number}</b>
                </>
              ) : null}
            </p>
          ) : null}
          {finReady && lookup && !looking && !registered ? (
            <p className="rounded-[12px] bg-[#ff9500]/12 px-3 py-2 text-[13px] text-[#1d1d1f]">
              Bu FIN sistemdə yoxdur. Satışda şagirdə 7 rəqəmli iş nömrəsi veriləcək.
            </p>
          ) : null}
        </section>

        {selectedExam ? (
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
                    min={isAdmin ? 0 : listPrice}
                    value={price}
                    onChange={(e) => setPrice(e.target.value)}
                  />
                </label>
                {priceTooLow ? (
                  <p className="text-[13px] text-[#ff3b30]">
                    Pərakəndə qiymət rəsmi qiymətdən aşağı ola bilməz.
                  </p>
                ) : null}
              </>
            )}
          </section>
        ) : null}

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
      </form>
    </div>
  );
}
