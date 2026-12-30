import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { contentMediaSrc } from "../../../api/content";
import { api } from "../../../api/client";
import {
  fetchCatalogExam,
  fetchCatalogExams,
  fetchOnlineSessions,
  fetchSelfCheckExams,
  fetchSelfCheckForm,
  fetchStudentNotes,
  markNoteRead,
  markNotesRead,
  readSelfCheckPhotos,
  submitSelfCheck,
} from "../../../api/studentCabinet";
import { fetchStudentProfile } from "../../../api/studentPortal";
import { listAreas, listRegions } from "../../../api/regions";
import { getPublicSettings } from "../../../api/settings";

function Page({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="mx-auto w-full max-w-[720px] px-4 pb-8 pt-3">
      <h1 className="mb-3 text-[22px] font-extrabold text-[#14302e]">{title}</h1>
      {children}
    </div>
  );
}

function when(iso: string | null | undefined) {
  if (!iso) return "";
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? "" : d.toLocaleString("az-AZ", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });
}

export function StudentExamsPage({ map = false }: { map?: boolean }) {
  const [params] = useSearchParams();
  const nearWanted = params.get("yaxin") === "1";
  const [near, setNear] = useState<{ lat: number; lng: number } | null>(null);
  const [nearError, setNearError] = useState("");
  const [regionId, setRegionId] = useState<number | "">("");
  const [areaId, setAreaId] = useState<number | "">("");
  const regions = useQuery({ queryKey: ["regions"], queryFn: listRegions });
  const areas = useQuery({
    queryKey: ["areas", regionId],
    queryFn: () => listAreas(Number(regionId)),
    enabled: regionId !== "",
  });
  useEffect(() => {
    if (nearWanted && !near) locate();
  }, [nearWanted]);

  const q = useQuery({
    queryKey: ["student-exams", near, regionId, areaId],
    queryFn: () => fetchCatalogExams({
      lat: near?.lat,
      lng: near?.lng,
      region_id: regionId === "" ? undefined : Number(regionId),
      area_id: areaId === "" ? undefined : Number(areaId),
    }),
  });

  function locate() {
    if (!navigator.geolocation) {
      setNearError("Məkan bu brauzerdə yoxdur.");
      return;
    }
    navigator.geolocation.getCurrentPosition(
      (pos) => setNear({ lat: pos.coords.latitude, lng: pos.coords.longitude }),
      () => setNearError("Məkan icazəsi verilmədi."),
    );
  }

  const rows = q.data ?? [];
  return (
    <Page title={map ? "Xəritə" : nearWanted || near ? "Yaxınımda" : "İmtahanlar"}>
      <div className="mb-3 flex flex-wrap gap-2">
        <button type="button" onClick={locate} className={`rounded-xl px-3 py-2 text-sm font-semibold ${near ? "bg-[#0B5F5C] text-white" : "bg-white text-[#0B5F5C]"}`}>
          Yaxınımdakılar
        </button>
        <button type="button" onClick={() => { setNear(null); setRegionId(""); setAreaId(""); setNearError(""); }} className="rounded-xl bg-white px-3 py-2 text-sm font-semibold text-[#0B5F5C]">
          Sıfırla
        </button>
        <Link to="/xerite" className="rounded-xl bg-white px-3 py-2 text-sm font-semibold text-[#0B5F5C]">Xəritə</Link>
      </div>
      <div className="mb-3 grid grid-cols-2 gap-2">
        <select className="rounded-xl border border-[#d7e3e2] bg-white px-3 py-2 text-sm" value={regionId} onChange={(e) => { setRegionId(e.target.value ? Number(e.target.value) : ""); setAreaId(""); }}>
          <option value="">Bütün bölgələr</option>
          {(regions.data ?? []).map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}
        </select>
        <select className="rounded-xl border border-[#d7e3e2] bg-white px-3 py-2 text-sm" value={areaId} onChange={(e) => setAreaId(e.target.value ? Number(e.target.value) : "")} disabled={regionId === ""}>
          <option value="">Bütün ərazilər</option>
          {(areas.data ?? []).map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}
        </select>
      </div>
      {nearWanted && !near && !nearError ? <p className="mb-2 text-sm text-[#5c6b6a]">Yaxınlıqdakı imtahanlar üçün məkanı açın.</p> : null}
      {nearError ? <p className="mb-2 text-sm text-[#b42318]">{nearError}</p> : null}
      {q.isLoading ? <p className="text-sm text-[#5c6b6a]">Yüklənir…</p> : null}
      {map ? (
        <ul className="mb-3 space-y-2">
          {rows.filter((e) => e.city || e.venue || e.venue_name).map((e) => (
            <li key={`m-${e.id}`} className="rounded-2xl bg-[#E6F3F2] px-3 py-2 text-sm text-[#0B5F5C]">
              <b>{e.city || e.region_name || "Məkan"}</b> · {e.venue_name || e.venue || e.title}
            </li>
          ))}
        </ul>
      ) : null}
      <ul className="space-y-2">
        {rows.map((e) => (
          <li key={e.id}>
            <Link to={`/imtahanlar/${e.id}`} className="block rounded-2xl border border-[#d7e3e2] bg-white p-3">
              <p className="font-bold text-[#14302e]">{e.title}</p>
              <p className="text-[13px] text-[#5c6b6a]">
                {[when(e.scheduled_at), e.city, e.venue_name || e.venue, e.distance_km != null ? `${e.distance_km.toFixed(1)} km` : ""]
                  .filter(Boolean)
                  .join(" · ")}
              </p>
              <p className="mt-1 text-[13px] font-semibold text-[#0B5F5C]">
                {e.min_ticket_price != null ? `${e.min_ticket_price} ${e.list_price_currency}` : "Bilet"} · {e.tickets_available} bilet
              </p>
            </Link>
          </li>
        ))}
      </ul>
      {!q.isLoading && !rows.length ? <p className="text-sm text-[#5c6b6a]">Açıq imtahan yoxdur.</p> : null}
    </Page>
  );
}

export function StudentExamBuyPage() {
  const id = Number(useParams().id);
  const q = useQuery({ queryKey: ["student-exam", id], queryFn: () => fetchCatalogExam(id), enabled: id > 0 });
  const e = q.data;
  return (
    <Page title={e?.title ?? "İmtahan"}>
      {q.isLoading ? <p className="text-sm text-[#5c6b6a]">Yüklənir…</p> : null}
      {e ? (
        <div className="space-y-3">
          <p className="text-sm text-[#5c6b6a]">{[when(e.scheduled_at), e.city, e.venue_name || e.venue].filter(Boolean).join(" · ")}</p>
          {e.description ? <p className="text-sm text-[#14302e]">{e.description}</p> : null}
          {e.tickets.map((t) => (
            <Link key={t.id} to={`/biletle/${t.id}`} className="block rounded-2xl border border-[#d7e3e2] bg-white p-3">
              <p className="font-bold text-[#14302e]">{t.title}</p>
              <p className="text-sm text-[#0B5F5C]">{t.price_amount} {t.currency} · Bilet al</p>
            </Link>
          ))}
          {!e.tickets.length ? <p className="text-sm text-[#5c6b6a]">Bu imtahana satış açıq deyil.</p> : null}
        </div>
      ) : null}
    </Page>
  );
}

function langLabel(lang: string | null) {
  if (lang === "az") return "Azərbaycan";
  if (lang === "rus") return "Rus";
  return lang ?? "";
}

export function StudentOnlinePage() {
  const q = useQuery({ queryKey: ["student-online"], queryFn: fetchOnlineSessions });
  const grade = q.data?.student_grade ?? null;
  const lang = q.data?.student_language ?? null;
  return (
    <Page title="Onlayn">
      {q.isLoading ? <p className="text-sm text-[#5c6b6a]">Yüklənir…</p> : null}
      {(q.data?.sessions ?? []).map((s) => (
        <section key={s.title} className="mb-3 rounded-2xl border border-[#d7e3e2] bg-white p-3">
          <p className="font-bold text-[#14302e]">{s.title}</p>
          <p className="text-[13px] text-[#5c6b6a]">{when(s.scheduled_at)}</p>
          {s.kinds.map((k) => {
            const matched = k.exams.filter((e) => (grade == null || e.grade_level == null || e.grade_level === grade) && (lang == null || e.language_section == null || e.language_section === lang));
            const exams = matched.length ? matched : k.exams;
            return (
              <div key={k.label} className="mt-2">
                <p className="text-[13px] font-semibold text-[#14302e]">{k.label}</p>
                {exams.map((e) => (
                  <Link key={e.exam_id} to={`/onlayn/${e.exam_id}`} className="mt-1 block text-[13px] font-semibold text-[#0B5F5C]">
                    {[e.grade_level != null ? `${e.grade_level}-ci sinif` : "", langLabel(e.language_section)].filter(Boolean).join(" · ") || "İmtahan"}
                  </Link>
                ))}
              </div>
            );
          })}
        </section>
      ))}
      {!q.isLoading && !q.data?.sessions.length ? <p className="text-sm text-[#5c6b6a]">Açıq onlayn imtahan yoxdur.</p> : null}
    </Page>
  );
}

export function StudentSelfCheckPage() {
  const list = useQuery({ queryKey: ["self-check"], queryFn: fetchSelfCheckExams });
  const [examId, setExamId] = useState<number | null>(null);
  const form = useQuery({
    queryKey: ["self-check-form", examId],
    queryFn: () => fetchSelfCheckForm(examId!),
    enabled: examId != null,
  });
  const [variant, setVariant] = useState("");
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [photos, setPhotos] = useState<File[]>([]);
  const [readNote, setReadNote] = useState("");
  const check = useMutation({
    mutationFn: () => submitSelfCheck(examId!, variant || form.data?.variants[0] || null, answers),
  });
  const read = useMutation({
    mutationFn: () => readSelfCheckPhotos(examId!, photos),
    onSuccess: (r) => {
      if (r.variant) setVariant(r.variant);
      setAnswers((prev) => ({ ...prev, ...r.answers }));
      setReadNote("Cavablar oxundu — yoxlayın və lazım olsa düzəldin.");
    },
    onError: () => setReadNote("Şəkil oxunmadı. Cavabları əllə daxil edin."),
  });

  if (examId && form.data) {
    return (
      <Page title={form.data.title}>
        <button type="button" className="mb-3 text-sm font-semibold text-[#0B5F5C]" onClick={() => { setExamId(null); check.reset(); }}>
          Siyahıya qayıt
        </button>
        <p className="mb-3 text-sm text-[#5c6b6a]">Kitabçanızın şəklini seçin — sistem cavabları oxuyub ilkin nəticəni göstərəcək.</p>
        <input
          type="file"
          accept="image/*"
          multiple
          className="mb-2 block w-full text-sm"
          onChange={(e) => setPhotos(Array.from(e.target.files ?? []).slice(0, 8))}
        />
        <button
          type="button"
          className="mb-3 rounded-xl border border-[#d7e3e2] px-3 py-2 text-sm font-semibold text-[#0B5F5C] disabled:opacity-50"
          disabled={!photos.length || read.isPending}
          onClick={() => read.mutate()}
        >
          {read.isPending ? "Oxunur…" : "Şəkildən oxu"}
        </button>
        {readNote ? <p className="mb-3 text-sm text-[#14302e]">{readNote}</p> : null}
        {form.data.variants.length > 1 ? (
          <select className="mb-3 w-full rounded-xl border border-[#d7e3e2] px-3 py-2" value={variant} onChange={(e) => setVariant(e.target.value)}>
            <option value="">Variant</option>
            {form.data.variants.map((v) => <option key={v}>{v}</option>)}
          </select>
        ) : null}
        <div className="space-y-2">
          {form.data.questions.map((q) => (
            <label key={q.n} className="flex items-center gap-2 text-sm">
              <span className="w-8 font-semibold">{q.n}</span>
              {q.type === "essay" ? (
                <input className="flex-1 rounded-lg border border-[#d7e3e2] px-2 py-1" value={answers[q.n] ?? ""} onChange={(e) => setAnswers({ ...answers, [q.n]: e.target.value })} />
              ) : (
                <select className="flex-1 rounded-lg border border-[#d7e3e2] px-2 py-1" value={answers[q.n] ?? ""} onChange={(e) => setAnswers({ ...answers, [q.n]: e.target.value })}>
                  <option value="">—</option>
                  {form.data.options.map((o) => <option key={o}>{o}</option>)}
                </select>
              )}
            </label>
          ))}
        </div>
        <button type="button" className="mt-4 rounded-xl bg-[#0B5F5C] px-4 py-2 text-sm font-semibold text-white" onClick={() => check.mutate()} disabled={check.isPending}>
          Yoxla
        </button>
        {check.data ? (
          <div className="mt-3">
            <p className="text-sm font-bold text-[#14302e]">Nəticə: {check.data.score} / {check.data.max_score}</p>
            <ul className="mt-2 space-y-1">
              {check.data.questions.map((q) => (
                <li key={q.n} className="flex justify-between text-[13px] text-[#14302e]">
                  <span>{q.n}. {q.answer || "—"}</span>
                  <span>{q.status} · {q.earned}/{q.max}</span>
                </li>
              ))}
            </ul>
          </div>
        ) : null}
        {check.isError ? <p className="mt-2 text-sm text-[#b42318]">Yoxlama alınmadı.</p> : null}
        <p className="mt-3 text-[12px] text-[#5c6b6a]">{form.data.note}</p>
      </Page>
    );
  }

  return (
    <Page title="Yoxlama">
      <p className="mb-3 text-sm text-[#5c6b6a]">İmtahandan sonra kitabçanızdakı cavabların şəklini çəkin — sistem ilkin nəticəni göstərəcək.</p>
      {list.data?.note ? <p className="mb-3 text-sm text-[#5c6b6a]">{list.data.note}</p> : null}
      <ul className="space-y-2">
        {(list.data?.exams ?? []).map((e) => (
          <li key={e.exam_id}>
            <button
              type="button"
              disabled={!e.available}
              onClick={() => { setExamId(e.exam_id); setAnswers({}); setVariant(""); setPhotos([]); setReadNote(""); }}
              className="w-full rounded-2xl border border-[#d7e3e2] bg-white p-3 text-left disabled:opacity-50"
            >
              <p className="font-bold text-[#14302e]">{e.title}</p>
              <p className="text-[13px] text-[#5c6b6a]">{e.available ? "Yoxlamağa hazırdır" : e.has_answer_key ? "İmtahan bitəndən sonra açılır" : "Cavab açarı hələ yoxdur"}</p>
            </button>
          </li>
        ))}
      </ul>
      {!list.isLoading && !list.data?.exams.length ? <p className="text-sm text-[#5c6b6a]">Hələ iştirak etdiyiniz imtahan yoxdur.</p> : null}
    </Page>
  );
}

export function StudentTicketsPage() {
  const q = useQuery({ queryKey: ["me-student-profile"], queryFn: fetchStudentProfile });
  return (
    <Page title="Biletlər">
      <ul className="space-y-2">
        {(q.data?.registrations ?? []).map((r) => (
          <li key={r.order_id} className="rounded-2xl border border-[#d7e3e2] bg-white p-3">
            {r.admit_qr_payload ? (
              <a href={admitPath(r.admit_qr_payload)} className="font-bold text-[#14302e]">{r.exam_title ?? r.ticket_title}</a>
            ) : (
              <p className="font-bold text-[#14302e]">{r.exam_title ?? r.ticket_title}</p>
            )}
            <p className="text-[13px] text-[#5c6b6a]">{[r.course_name, when(r.scheduled_at), r.venue_label, r.status].filter(Boolean).join(" · ")}</p>
          </li>
        ))}
      </ul>
      {!q.isLoading && !q.data?.registrations.length ? <p className="text-sm text-[#5c6b6a]">Hələ bilet yoxdur. İmtahan seçib bilet alın.</p> : null}
    </Page>
  );
}

function pct(v: number | null | undefined) {
  return v == null ? "—" : `${v.toFixed(v === Math.round(v) ? 0 : 1)}%`;
}

export function StudentResultsPage() {
  const q = useQuery({ queryKey: ["me-student-profile"], queryFn: fetchStudentProfile });
  const p = q.data;
  const rows = useMemo(() => p?.results ?? [], [p]);
  if (!q.isLoading && p && !rows.length) {
    return (
      <Page title="Nəticələr">
        <p className="font-bold text-[#14302e]">Nəticə hələ yoxdur</p>
        <p className="mt-1 text-sm text-[#5c6b6a]">İmtahan bitəndən sonra analitika və inkişaf trendi burada görünəcək.</p>
        <Link to="/imtahanlar" className="mt-3 inline-flex rounded-xl bg-[#0B5F5C] px-4 py-2 text-sm font-semibold text-white">İmtahanlara bax</Link>
      </Page>
    );
  }
  return (
    <Page title="Nəticələr">
      {p ? (
        <>
          <section className="mb-3 rounded-[20px] bg-[#0B5F5C] p-4 text-white">
            <p className="text-[13px] text-white/75">Ortalama</p>
            <p className="text-[32px] font-bold">{pct(p.stats.average_percent)}</p>
            {p.analytics.performance_band ? <p className="text-[13px] text-white/80">{p.analytics.performance_band}</p> : null}
            <div className="mt-3 grid grid-cols-3 gap-2 text-center text-[13px]">
              <div><p className="text-white/70">Ən yaxşı</p><p className="font-bold">{pct(p.stats.best_percent)}</p></div>
              <div><p className="text-white/70">Median</p><p className="font-bold">{pct(p.stats.median_percent)}</p></div>
              <div><p className="text-white/70">İmtahan</p><p className="font-bold">{p.stats.distinct_exams}</p></div>
            </div>
          </section>
          <div className="mb-3 grid grid-cols-3 gap-2 text-center text-[13px]">
            <div className="rounded-2xl bg-white p-3"><p className="text-[#5c6b6a]">Cəhdlər</p><p className="font-bold">{p.stats.total_attempts}</p></div>
            <div className="rounded-2xl bg-white p-3"><p className="text-[#5c6b6a]">Ən aşağı</p><p className="font-bold">{pct(p.stats.lowest_percent)}</p></div>
            <div className="rounded-2xl bg-white p-3"><p className="text-[#5c6b6a]">Nəticə</p><p className="font-bold">{p.results.length}</p></div>
          </div>
          {p.analytics.subject_breakdown.length ? (
            <section className="mb-3 rounded-2xl bg-white p-3">
              <p className="mb-2 font-extrabold text-[#14302e]">Fənn üzrə performans</p>
              {p.analytics.subject_breakdown.map((s) => (
                <p key={s.subject_code} className="flex justify-between text-sm"><span>{s.subject_name}</span><span className="font-bold text-[#0B5F5C]">{pct(s.percent)}</span></p>
              ))}
            </section>
          ) : null}
          {p.analytics.insights[0] ? (
            <section className="mb-3 rounded-2xl bg-white p-3">
              <p className="font-extrabold text-[#14302e]">{p.analytics.insights[0].title}</p>
              <p className="mt-1 text-sm text-[#5c6b6a]">{p.analytics.insights[0].message}</p>
            </section>
          ) : null}
        </>
      ) : null}
      <p className="mb-2 font-extrabold text-[#14302e]">İmtahan nəticələri</p>
      <ul className="space-y-2">
        {rows.map((e) => (
          <li key={e.scan_result_id}>
            <Link to={`/profil/imtahan/${e.exam_id}`} className="flex items-center justify-between rounded-2xl border border-[#d7e3e2] bg-white p-3">
              <span>
                <span className="block font-bold text-[#14302e]">{e.exam_title}</span>
                <span className="text-[13px] text-[#5c6b6a]">{[e.rank_in_exam != null ? `#${e.rank_in_exam}` : "", e.subjects.slice(0, 3).map((s) => s.subject_name).join(" · ")].filter(Boolean).join(" · ")}</span>
              </span>
              <span className="text-sm font-semibold text-[#0B5F5C]">{pct(e.percent)}</span>
            </Link>
          </li>
        ))}
      </ul>
    </Page>
  );
}

function notePath(n: { kind: string; data: Record<string, unknown> }) {
  const examId = n.data.exam_id != null ? String(n.data.exam_id) : "";
  const postId = n.data.post_id != null ? String(n.data.post_id) : "";
  if (n.kind === "result") return examId ? `/profil/imtahan/${examId}` : "/neticelerim";
  if (n.kind === "exam") return examId ? `/onlayn/${examId}` : "/imtahanlar";
  if (n.kind === "news" || n.kind === "promo") return postId ? `/elan/${postId}` : "/";
  if (n.kind === "ticket") return "/biletlerim";
  return "/";
}

function admitPath(url: string) {
  try {
    return new URL(url, window.location.origin).pathname;
  } catch {
    return url;
  }
}

export function StudentNotesPage() {
  const qc = useQueryClient();
  const nav = useNavigate();
  const q = useQuery({ queryKey: ["student-notes"], queryFn: fetchStudentNotes });
  return (
    <Page title="Bildirişlər">
      <button
        type="button"
        className="mb-3 text-sm font-semibold text-[#0B5F5C]"
        onClick={() => markNotesRead().then(() => {
          qc.invalidateQueries({ queryKey: ["student-notes"] });
          qc.invalidateQueries({ queryKey: ["student-unread"] });
        })}
      >
        Hamısını oxu
      </button>
      <ul className="space-y-2">
        {(q.data ?? []).map((n) => (
          <li key={n.id}>
            <button
              type="button"
              className={`w-full rounded-2xl border border-[#d7e3e2] bg-white p-3 text-left ${n.is_read ? "" : "border-[#0B5F5C]"}`}
              onClick={() => {
                markNoteRead(n.id).then(() => {
                  qc.invalidateQueries({ queryKey: ["student-notes"] });
                  qc.invalidateQueries({ queryKey: ["student-unread"] });
                });
                nav(notePath(n));
              }}
            >
              <p className="font-bold text-[#14302e]">{n.title}</p>
              <p className="text-sm text-[#5c6b6a]">{n.body}</p>
            </button>
          </li>
        ))}
      </ul>
      {!q.isLoading && !q.data?.length ? <p className="text-sm text-[#5c6b6a]">Bildiriş yoxdur.</p> : null}
    </Page>
  );
}

export function StudentFeedPage() {
  const id = Number(useParams().id);
  const q = useQuery({
    queryKey: ["feed-post", id],
    queryFn: async () => (await api.get<{ title: string; body: string; cover_image_url: string | null }>(`/api/public/feed/${id}`)).data,
    enabled: id > 0,
  });
  return (
    <Page title={q.data?.title ?? "Elan"}>
      {q.data?.cover_image_url ? <img src={contentMediaSrc(q.data.cover_image_url)} alt="" className="mb-3 w-full rounded-2xl object-cover" /> : null}
      <p className="whitespace-pre-wrap text-sm leading-relaxed text-[#14302e]">{q.data?.body}</p>
    </Page>
  );
}

export function StudentAboutPage() {
  const settings = useQuery({ queryKey: ["settings", "public"], queryFn: getPublicSettings });
  return (
    <Page title="Haqqında">
      <section className="rounded-[24px] border border-[#d7e3e2] bg-white p-5">
        <p className="text-[11px] font-bold tracking-wide text-[#5c6b6a]">HAQQINDA</p>
        <h2 className="mt-2 text-[22px] font-extrabold text-[#14302e]">{settings.data?.system_name ?? "…"}</h2>
        <p className="mt-3 whitespace-pre-wrap text-[15px] leading-relaxed text-[#14302e]">{settings.data?.about_text}</p>
      </section>
    </Page>
  );
}
