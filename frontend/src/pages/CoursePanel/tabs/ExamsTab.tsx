import { useQuery } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import {
  listPlatformExams,
  type CourseDashboardExamBrief,
  type CourseDashboardPlatformExam,
} from "../../../api/courses";
import { listExams, type Exam } from "../../../api/exams";
import Badge from "../../../components/ui/Badge";
import EmptyState from "../../../components/ui/EmptyState";
import { formatExamDt } from "../coursePanelUtils";

type Props = {
  courseId: number;
  ownExams: CourseDashboardExamBrief[];
  platformExamsFallback?: CourseDashboardPlatformExam[];
  canCreateOwnExams?: boolean;
  canCheckAnswers?: boolean;
  onGoTickets: (examId?: number) => void;
};

type SaleFilter = "all" | "open" | "closed";

type LifeFilter = "all" | "scheduled" | "live" | "ended" | "draft";
type ActiveFilter = "all" | "active" | "inactive";

function lifecycleOf(e: Exam | CourseDashboardExamBrief): string {
  if ("lifecycle_status" in e && e.lifecycle_status) return e.lifecycle_status;
  return "draft";
}

function lifecycleLabel(status: string): string {
  switch (status) {
    case "scheduled":
      return "Planlaşdırılıb";
    case "live":
      return "Keçirilir";
    case "ended":
      return "Bitib";
    default:
      return "Tarixsiz";
  }
}

export default function ExamsTab({
  courseId,
  ownExams,
  platformExamsFallback = [],
  canCreateOwnExams = true,
  canCheckAnswers = true,
  onGoTickets,
}: Props) {
  const [q, setQ] = useState("");
  const [lifeFilter, setLifeFilter] = useState<LifeFilter>("all");
  const [activeFilter, setActiveFilter] = useState<ActiveFilter>("all");
  const [platformQ, setPlatformQ] = useState("");
  const [saleFilter, setSaleFilter] = useState<SaleFilter>("all");

  const examsQ = useQuery({
    queryKey: ["exams", courseId],
    queryFn: () => listExams(courseId),
  });

  const platformQry = useQuery({
    queryKey: ["course-platform-exams", courseId],
    queryFn: () => listPlatformExams(courseId),
  });

  const rows = examsQ.data ?? ownExams;
  const platformExams = platformQry.data ?? platformExamsFallback;

  const filteredRows = useMemo(() => {
    const needle = q.trim().toLowerCase();
    return rows.filter((e) => {
      if (needle) {
        const hay = [String(e.id), e.title, e.city ?? "", e.venue ?? ""].join(" ").toLowerCase();
        if (!hay.includes(needle)) return false;
      }
      const life = lifecycleOf(e as Exam);
      if (lifeFilter !== "all" && life !== lifeFilter) return false;
      if (activeFilter === "active" && !e.is_active) return false;
      if (activeFilter === "inactive" && e.is_active) return false;
      return true;
    });
  }, [rows, q, lifeFilter, activeFilter]);

  const filteredPlatform = useMemo(() => {
    const needle = platformQ.trim().toLowerCase();
    return platformExams.filter((e) => {
      const open = e.resale_enabled !== false;
      if (saleFilter === "open" && !open) return false;
      if (saleFilter === "closed" && open) return false;
      if (!needle) return true;
      const hay = [String(e.id), e.title, e.city ?? "", e.venue ?? ""].join(" ").toLowerCase();
      return hay.includes(needle);
    });
  }, [platformExams, platformQ, saleFilter]);

  const hasFilters = q.trim() !== "" || lifeFilter !== "all" || activeFilter !== "all";

  return (
    <div className="space-y-8">
      <section>
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-lg font-semibold text-slate-900">Kurs imtahanları</h2>
            <p className="text-sm text-slate-600">Bu kursa aid daxili imtahanlar.</p>
          </div>
          {canCreateOwnExams ? (
            <Link
              to={`/exams/yarat?course=${courseId}`}
              className="rounded-lg bg-brand px-4 py-2 text-sm font-semibold text-white hover:bg-brand-dark"
            >
              Yeni imtahan
            </Link>
          ) : (
            <p className="text-sm text-slate-500">Öz imtahan yaratmaq icazəsi bağlıdır.</p>
          )}
        </div>

        <div className="mb-4 grid gap-3 rounded-xl border border-slate-200 bg-white p-3 shadow-sm sm:grid-cols-2 lg:grid-cols-4">
          <label className="flex flex-col gap-1 text-xs font-medium text-slate-600 sm:col-span-2">
            Axtarış
            <input
              className="rounded-lg border border-slate-300 px-3 py-2 text-sm font-normal text-slate-900"
              type="search"
              placeholder="Ad, №, şəhər…"
              value={q}
              onChange={(e) => setQ(e.target.value)}
            />
          </label>
          <label className="flex flex-col gap-1 text-xs font-medium text-slate-600">
            Status
            <select
              className="rounded-lg border border-slate-300 px-3 py-2 text-sm font-normal text-slate-900"
              value={lifeFilter}
              onChange={(e) => setLifeFilter(e.target.value as LifeFilter)}
            >
              <option value="all">Hamısı</option>
              <option value="scheduled">Planlaşdırılıb</option>
              <option value="live">Keçirilir</option>
              <option value="ended">Bitib</option>
              <option value="draft">Tarixsiz</option>
            </select>
          </label>
          <label className="flex flex-col gap-1 text-xs font-medium text-slate-600">
            Aktivlik
            <select
              className="rounded-lg border border-slate-300 px-3 py-2 text-sm font-normal text-slate-900"
              value={activeFilter}
              onChange={(e) => setActiveFilter(e.target.value as ActiveFilter)}
            >
              <option value="all">Hamısı</option>
              <option value="active">Aktiv</option>
              <option value="inactive">Deaktiv</option>
            </select>
          </label>
          <p className="text-xs text-slate-500 sm:col-span-2 lg:col-span-4">
            {filteredRows.length} / {rows.length} imtahan
            {hasFilters ? (
              <>
                {" · "}
                <button
                  type="button"
                  className="font-medium text-brand underline"
                  onClick={() => {
                    setQ("");
                    setLifeFilter("all");
                    setActiveFilter("all");
                  }}
                >
                  sıfırla
                </button>
              </>
            ) : null}
          </p>
        </div>

        {rows.length === 0 ? (
          <EmptyState title="İmtahan yoxdur" description="İlk kurs imtahanını yaradın." />
        ) : filteredRows.length === 0 ? (
          <EmptyState title="Nəticə yoxdur" description="Filtrə uyğun imtahan tapılmadı." />
        ) : (
          <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-100 bg-slate-50/80 text-xs uppercase tracking-wide text-slate-500">
                <tr>
                  <th className="px-4 py-3 font-semibold">Ad</th>
                  <th className="hidden px-4 py-3 font-semibold md:table-cell">Tarix</th>
                  <th className="hidden px-4 py-3 font-semibold lg:table-cell">Yer</th>
                  <th className="px-4 py-3 font-semibold">Suallar</th>
                  <th className="px-4 py-3 font-semibold">Status</th>
                  <th className="px-4 py-3 font-semibold" />
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {filteredRows.map((e) => {
                  const life = lifecycleOf(e as Exam);
                  return (
                    <tr key={e.id} className="hover:bg-slate-50/60">
                      <td className="px-4 py-3 font-medium text-slate-900">
                        {e.is_active ? (
                          <button type="button" className="text-left hover:text-[#007aff]" onClick={() => onGoTickets(e.id)}>
                            {e.title}
                          </button>
                        ) : (
                          e.title
                        )}
                      </td>
                      <td className="hidden px-4 py-3 text-slate-600 md:table-cell">
                        {formatExamDt(e.scheduled_at)}
                      </td>
                      <td className="hidden px-4 py-3 text-slate-600 lg:table-cell">
                        {[e.city, e.venue].filter(Boolean).join(", ") || "—"}
                      </td>
                      <td className="px-4 py-3 tabular-nums text-slate-600">
                        {"questions_registered" in e && e.questions_registered != null
                          ? `${e.questions_registered}/${e.question_count}`
                          : e.question_count}
                      </td>
                      <td className="px-4 py-3">
                        <div className="flex flex-wrap gap-1">
                          <Badge
                            variant={
                              life === "ended" ? "neutral" : life === "live" ? "success" : life === "scheduled" ? "info" : "warning"
                            }
                          >
                            {lifecycleLabel(life)}
                          </Badge>
                          {!e.is_active ? <Badge variant="warning">Deaktiv</Badge> : null}
                        </div>
                      </td>
                      <td className="px-4 py-3 text-right">
                        {e.is_active ? (
                          <button type="button" className="font-semibold text-[#007aff]" onClick={() => onGoTickets(e.id)}>
                            Sat
                          </button>
                        ) : null}
                        <span className="mx-2 text-slate-300">·</span>
                        <Link to={`/exams/${e.id}/dashboard`} className="text-brand hover:underline">
                          Dashboard
                        </Link>
                        {canCreateOwnExams ? (
                          <>
                            <span className="mx-2 text-slate-300">·</span>
                            <Link to={`/exams/yarat?exam=${e.id}`} className="text-brand hover:underline">
                              Redaktə
                            </Link>
                          </>
                        ) : null}
                        <span className="mx-2 text-slate-300">·</span>
                        {canCheckAnswers ? (
                          <Link to={`/scan?exam=${e.id}`} className="text-brand hover:underline">
                            Skan
                          </Link>
                        ) : null}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <section>
        <div className="mb-4 flex flex-wrap items-end justify-between gap-3">
          <div>
            <h2 className="text-lg font-semibold text-slate-900">Platform imtahanları</h2>
            <p className="text-sm text-slate-600">
              Mövcud ümumi imtahanlar — satış açıq olanları kassadan FIN ilə satırsınız.
            </p>
          </div>
          <div className="flex flex-wrap items-end gap-2">
            <div className="flex gap-1 rounded-lg bg-slate-100 p-1">
              {(
                [
                  { id: "all" as const, label: "Hamısı" },
                  { id: "open" as const, label: "Satış açıq" },
                  { id: "closed" as const, label: "Bağlı" },
                ] as const
              ).map((opt) => (
                <button
                  key={opt.id}
                  type="button"
                  onClick={() => setSaleFilter(opt.id)}
                  className={`rounded-md px-2.5 py-1.5 text-xs font-semibold ${
                    saleFilter === opt.id ? "bg-white text-slate-900 shadow-sm" : "text-slate-600"
                  }`}
                >
                  {opt.label}
                </button>
              ))}
            </div>
            {platformExams.length > 0 && (
              <label className="flex min-w-[200px] flex-col gap-1 text-xs font-medium text-slate-600">
                Axtarış
                <input
                  className="rounded-lg border border-slate-300 px-3 py-2 text-sm font-normal text-slate-900"
                  type="search"
                  placeholder="Platform imtahanı…"
                  value={platformQ}
                  onChange={(e) => setPlatformQ(e.target.value)}
                />
              </label>
            )}
          </div>
        </div>

        {platformQry.isLoading ? (
          <p className="text-sm text-slate-500">Yüklənir…</p>
        ) : platformExams.length === 0 ? (
          <EmptyState
            title="Platform imtahanı yoxdur"
            description="Administrator ümumi imtahan yaradanda burada görünəcək."
          />
        ) : filteredPlatform.length === 0 ? (
          <EmptyState title="Nəticə yoxdur" description="Filtrə uyğun platform imtahanı yoxdur." />
        ) : (
          <div className="grid gap-4 md:grid-cols-2">
            {filteredPlatform.map((e) => {
              const saleOpen = e.resale_enabled !== false;
              return (
                <div key={e.id} className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <div className="flex flex-wrap items-center gap-2">
                        {saleOpen ? (
                          <button type="button" className="text-left font-semibold text-slate-900 hover:text-[#007aff]" onClick={() => onGoTickets(e.id)}>
                            {e.title}
                          </button>
                        ) : (
                          <h3 className="font-semibold text-slate-900">{e.title}</h3>
                        )}
                        <Badge variant="info">Ümumi</Badge>
                        <Badge variant={saleOpen ? "success" : "neutral"}>
                          {saleOpen ? "Satış açıq" : "Satış bağlı"}
                        </Badge>
                      </div>
                      <p className="mt-1 text-sm text-slate-600">{formatExamDt(e.scheduled_at)}</p>
                      {(e.city || e.venue) && (
                        <p className="text-xs text-slate-500">{[e.city, e.venue].filter(Boolean).join(" · ")}</p>
                      )}
                      {e.seat_quota != null && (
                        <p className="mt-1 text-xs text-slate-500">
                          Platform limiti: {e.seat_quota}
                          {e.seat_remaining != null ? ` · qalan ${e.seat_remaining}` : ""}
                        </p>
                      )}
                      <p className="mt-1 text-xs text-slate-600">
                        Adminə ödəyəcəksiniz:{" "}
                        <span className="font-semibold tabular-nums text-slate-900">
                          {Number(e.list_price_amount).toFixed(2)} {e.list_price_currency}
                        </span>
                        /bilet
                      </p>
                    </div>
                  </div>
                  <div className="mt-4 flex flex-wrap gap-2">
                    {saleOpen ? (
                      <button
                        type="button"
                        className="inline-flex min-h-11 items-center rounded-[12px] bg-[#007aff] px-4 text-[15px] font-semibold text-white"
                        onClick={() => onGoTickets(e.id)}
                      >
                        Sat
                      </button>
                    ) : (
                      <span className="inline-flex min-h-11 items-center text-[13px] text-slate-500">
                        Admin satış açandan sonra kassadan satılacaq
                      </span>
                    )}
                    {e.can_check ? (
                      <Link
                        to={`/scan?exam=${e.id}`}
                        className="inline-flex min-h-11 items-center rounded-[12px] border border-slate-300 bg-white px-4 text-[15px] font-semibold text-slate-800"
                      >
                        Skana keç
                      </Link>
                    ) : null}
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </section>
    </div>
  );
}
