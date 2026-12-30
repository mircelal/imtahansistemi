import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { contentMediaSrc } from "../../../api/content";
import { api } from "../../../api/client";
import {
  fetchCatalogExam,
  fetchCatalogExams,
  fetchOnlineSessions,
  fetchSelfCheckExams,
  fetchSelfCheckForm,
  fetchStudentNotes,
  markNotesRead,
  readSelfCheckPhotos,
  submitSelfCheck,
} from "../../../api/studentCabinet";
import { fetchStudentProfile } from "../../../api/studentPortal";
import { useAuthStore } from "../../../store/authStore";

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
  const q = useQuery({
    queryKey: ["student-exams", near],
    queryFn: () => fetchCatalogExams(near ?? undefined),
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
      {nearWanted && !near ? (
        <button type="button" onClick={locate} className="mb-3 rounded-xl bg-[#0B5F5C] px-4 py-2 text-sm font-semibold text-white">
          Yaxınlıqdakıları göstər
        </button>
      ) : null}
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
          <p className="mt-3 text-sm font-bold text-[#14302e]">Nəticə: {check.data.score} / {check.data.max_score}</p>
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
              <a href={r.admit_qr_payload} className="font-bold text-[#14302e]">{r.exam_title ?? r.ticket_title}</a>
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

export function StudentResultsPage() {
  const q = useQuery({ queryKey: ["me-student-profile"], queryFn: fetchStudentProfile });
  const rows = useMemo(() => q.data?.exam_summaries ?? [], [q.data]);
  return (
    <Page title="Nəticələr">
      <ul className="space-y-2">
        {rows.map((e) => (
          <li key={e.exam_id}>
            <Link to={`/profil/imtahan/${e.exam_id}`} className="flex items-center justify-between rounded-2xl border border-[#d7e3e2] bg-white p-3">
              <span className="font-bold text-[#14302e]">{e.exam_title}</span>
              <span className="text-sm font-semibold text-[#0B5F5C]">{e.best_percent != null ? `${e.best_percent}%` : "—"}</span>
            </Link>
          </li>
        ))}
      </ul>
      {!q.isLoading && !rows.length ? <p className="text-sm text-[#5c6b6a]">Nəticə yoxdur.</p> : null}
    </Page>
  );
}

export function StudentNotesPage() {
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["student-notes"], queryFn: fetchStudentNotes });
  return (
    <Page title="Bildirişlər">
      <button
        type="button"
        className="mb-3 text-sm font-semibold text-[#0B5F5C]"
        onClick={() => markNotesRead().then(() => qc.invalidateQueries({ queryKey: ["student-notes"] }))}
      >
        Hamısını oxunmuş et
      </button>
      <ul className="space-y-2">
        {(q.data ?? []).map((n) => (
          <li key={n.id} className="rounded-2xl border border-[#d7e3e2] bg-white p-3">
            <p className="font-bold text-[#14302e]">{n.title}</p>
            <p className="text-sm text-[#5c6b6a]">{n.body}</p>
          </li>
        ))}
      </ul>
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
  const name = useAuthStore((s) => s.user?.full_name);
  return (
    <Page title="Haqqında">
      <p className="text-sm text-[#14302e]">Bilik İmtahan Mərkəzi şagird kabineti.</p>
      {name ? <p className="mt-2 text-sm text-[#5c6b6a]">{name}</p> : null}
    </Page>
  );
}
