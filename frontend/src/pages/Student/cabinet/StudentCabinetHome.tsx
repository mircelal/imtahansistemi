import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { fetchPublicFeed, contentMediaSrc } from "../../../api/content";
import { fetchSeasonRating } from "../../../api/studentCabinet";
import { fetchStudentProfile } from "../../../api/studentPortal";

function greeting(name: string) {
  const hour = new Date().getHours();
  const part = hour < 12 ? "Sabahınız xeyir" : hour < 18 ? "Günortanız xeyir" : "Axşamınız xeyir";
  const first = name.trim().split(/\s+/)[0] ?? "";
  return first ? `${part}, ${first}` : part;
}

function num(v: number) {
  return v.toFixed(v === Math.round(v) ? 0 : 1);
}

const kinds: Record<string, string> = { region: "Bölgə", course: "Kurs", category: "İmtahan növü", subject: "Fənn" };

export default function StudentCabinetHome() {
  const profile = useQuery({ queryKey: ["me-student-profile"], queryFn: fetchStudentProfile });
  const rating = useQuery({ queryKey: ["me-student-rating"], queryFn: fetchSeasonRating });
  const feed = useQuery({ queryKey: ["public-feed"], queryFn: fetchPublicFeed });
  const p = profile.data;
  if (profile.isLoading) return <p className="p-6 text-[#5c6b6a]">Yüklənir…</p>;
  if (!p) return <p className="p-6 text-[#b42318]">Kabinet yüklənmədi.</p>;

  const fin = p.account.fin_code;
  const work = p.student.student_number;
  const isPassword = p.account.password_is_work_number !== false;
  const next = p.registrations.filter((r) => r.status === "confirmed" && !r.has_result);
  const season = rating.data;

  return (
    <div className="mx-auto flex w-full max-w-[720px] flex-col gap-5 px-4 pb-8 pt-2">
      <section className="rounded-[24px] bg-[#0B5F5C] p-5 text-white shadow-sm">
        <div className="mb-3 flex h-9 w-9 items-center justify-center rounded-xl bg-white/15 text-lg">▤</div>
        <h1 className="text-[26px] font-bold leading-tight">{greeting(p.account.full_name || p.student.full_name)}</h1>
        <p className="mt-1 text-[14px] text-white/80">İmtahanları kəşf edin, bilet alın və nəticələrinizi izləyin.</p>
        <div className="mt-4 rounded-2xl border border-white/25 bg-white/10 p-3.5">
          <div className="flex flex-wrap gap-7">
            {fin ? (
              <div>
                <p className="text-[12px] text-white/70">Giriş üçün FIN</p>
                <p className="text-[18px] font-bold tracking-wide">{fin}</p>
              </div>
            ) : null}
            <div>
              <p className="text-[12px] text-white/70">{isPassword ? "Şifrə" : "İş nömrəsi"}</p>
              <p className="text-[18px] font-bold tracking-wide">{work}</p>
            </div>
          </div>
          <p className="mt-2 text-[13px] leading-snug text-white/85">
            {isPassword
              ? "Bu şifrə həm də imtahan cavablarına baxmaq üçün iş nömrənizdir."
              : "Bu, imtahan cavablarına baxmaq üçün iş nömrənizdir. Giriş üçün öz şifrənizi yazın."}
          </p>
        </div>
      </section>

      <div className="grid grid-cols-3 gap-2.5">
        {[
          ["/xerite", "Xəritə", "bg-[#E6F3F2] text-[#0B5F5C]"],
          ["/imtahanlar?yaxin=1", "Yaxınımda", "bg-[#E8F1FB] text-[#1D4E89]"],
          ["/biletlerim", "Biletlər", "bg-[#FFF6DE] text-[#8A6A10]"],
        ].map(([to, label, cls]) => (
          <Link key={to} to={to} className={`rounded-2xl px-2 py-4 text-center text-[13px] font-semibold ${cls}`}>
            {label}
          </Link>
        ))}
      </div>

      <section className="rounded-[20px] border border-[#d7e3e2] bg-white p-4">
        <h2 className="text-[15px] font-extrabold text-[#14302e]">Əsas reytinq</h2>
        {!season || !season.active ? (
          <p className="mt-2 text-[13px] text-[#5c6b6a]">
            Reytinq 10 yanvar{season?.starts_on ? ` ${season.starts_on.slice(0, 4)}` : ""} tarixində başlayır.
          </p>
        ) : season.rank == null ? (
          <p className="mt-2 text-[13px] text-[#5c6b6a]">Reytinqə düşmək üçün imtahanda iştirak edin.</p>
        ) : (
          <div className="mt-2">
            <p className="text-[26px] font-extrabold text-[#0B5F5C]">#{season.rank} / {season.total}</p>
            <p className="text-[14px] font-semibold text-[#14302e]">{num(season.points)} xal · {season.exam_count} imtahan</p>
            <p className="mt-1 text-[13px] text-[#5c6b6a]">
              {season.points_to_next != null ? `Növbəti yerə ${num(season.points_to_next)} xal qalıb. ` : ""}
              Xal imtahan faizlərinin cəmidir. Reytinq 15 iyunda sıfırlanır.
            </p>
            {season.extra.length ? (
              <details className="mt-2">
                <summary className="cursor-pointer text-[14px] font-bold text-[#14302e]">Digər reytinqlər</summary>
                <ul className="mt-2 space-y-2">
                  {season.extra.map((e) => (
                    <li key={`${e.kind}-${e.title}`} className="flex justify-between gap-3 text-[13px]">
                      <span>{e.title}<span className="block text-[#5c6b6a]">{kinds[e.kind] ? `${kinds[e.kind]} · ` : ""}{num(e.points)} {e.unit}</span></span>
                      <span className="font-extrabold text-[#0B5F5C]">#{e.rank} / {e.total}</span>
                    </li>
                  ))}
                </ul>
              </details>
            ) : null}
          </div>
        )}
        {p.exam_summaries.some((e) => e.rank != null) ? (
          <div className="mt-3 border-t border-[#eef3f2] pt-3">
            <div className="mb-1 flex items-center justify-between">
              <p className="text-[13px] text-[#5c6b6a]">Ayrı imtahanlardakı yeriniz</p>
              <Link to="/neticelerim" className="text-[13px] font-semibold text-[#0B5F5C]">Hamısı</Link>
            </div>
            {p.exam_summaries.filter((e) => e.rank != null).slice(0, 3).map((e) => (
              <Link key={e.exam_id} to={`/profil/imtahan/${e.exam_id}`} className="flex items-center justify-between py-1.5 text-[13px]">
                <span className="font-semibold text-[#14302e]">{e.exam_title}</span>
                <span className="font-extrabold text-[#0B5F5C]">#{e.rank} / {e.total_participants}</span>
              </Link>
            ))}
          </div>
        ) : null}
      </section>

      {p.stats.average_percent != null || p.results.length ? (
        <section className="rounded-[20px] bg-[#0B5F5C] p-4 text-white">
          <p className="text-[13px] text-white/75">Ortalama</p>
          <p className="text-[32px] font-bold">{p.stats.average_percent != null ? `${num(p.stats.average_percent)}%` : "—"}</p>
          {p.analytics.performance_band ? <p className="text-[13px] text-white/80">{p.analytics.performance_band}</p> : null}
          <div className="mt-3 grid grid-cols-3 gap-2 text-center text-[13px]">
            <div><p className="text-white/70">Nəticə</p><p className="font-bold">{p.results.length}</p></div>
            <div><p className="text-white/70">Bilet</p><p className="font-bold">{p.registrations.length}</p></div>
            <div><p className="text-white/70">Cəhd</p><p className="font-bold">{p.stats.total_attempts}</p></div>
          </div>
        </section>
      ) : null}

      {feed.data?.announcements.length ? (
        <section>
          <h2 className="mb-2 text-[18px] font-extrabold text-[#14302e]">Elanlar <span className="text-[13px] font-semibold text-[#5c6b6a]">{feed.data.announcements.length}</span></h2>
          <div className="flex gap-3 overflow-x-auto pb-1">
            {feed.data.announcements.map((a) => (
              <Link key={a.id} to={`/elan/${a.id}`} className="w-[240px] shrink-0 overflow-hidden rounded-2xl border border-[#d7e3e2] bg-white">
                {a.cover_image_url ? <img src={contentMediaSrc(a.cover_image_url)} alt="" className="h-24 w-full object-cover" /> : null}
                <p className="p-3 text-[14px] font-bold text-[#14302e]">{a.title}</p>
              </Link>
            ))}
          </div>
        </section>
      ) : null}

      {feed.data?.promos.length ? (
        <section>
          <h2 className="mb-2 text-[18px] font-extrabold text-[#14302e]">Kampaniyalar <span className="text-[13px] font-semibold text-[#5c6b6a]">{feed.data.promos.length}</span></h2>
          {feed.data.promos.map((item) => (
            <Link key={item.id} to={`/elan/${item.id}`} className="mb-2 block overflow-hidden rounded-2xl border border-[#d7e3e2] bg-white">
              {item.cover_image_url ? <img src={contentMediaSrc(item.cover_image_url)} alt="" className="h-28 w-full object-cover" /> : null}
              <div className="p-3">
                <p className="font-bold text-[#14302e]">{item.title}</p>
                {item.summary ? <p className="mt-1 text-[13px] text-[#5c6b6a]">{item.summary}</p> : null}
              </div>
            </Link>
          ))}
        </section>
      ) : null}

      {feed.data?.posts.length ? (
        <section>
          <h2 className="mb-2 text-[18px] font-extrabold text-[#14302e]">Xəbərlər <span className="text-[13px] font-semibold text-[#5c6b6a]">{feed.data.posts.length}</span></h2>
          <Link to={`/elan/${feed.data.posts[0].id}`} className="mb-2 block overflow-hidden rounded-2xl border border-[#d7e3e2] bg-white">
            {feed.data.posts[0].cover_image_url ? <img src={contentMediaSrc(feed.data.posts[0].cover_image_url)} alt="" className="h-36 w-full object-cover" /> : null}
            <div className="p-3">
              <p className="font-bold text-[#14302e]">{feed.data.posts[0].title}</p>
              {feed.data.posts[0].summary ? <p className="mt-1 text-[13px] text-[#5c6b6a]">{feed.data.posts[0].summary}</p> : null}
            </div>
          </Link>
          {feed.data.posts.slice(1).map((item) => (
            <Link key={item.id} to={`/elan/${item.id}`} className="mb-2 flex gap-3 rounded-2xl border border-[#d7e3e2] bg-white p-2">
              {item.cover_image_url ? <img src={contentMediaSrc(item.cover_image_url)} alt="" className="h-16 w-16 rounded-xl object-cover" /> : null}
              <span>
                <span className="block font-bold text-[#14302e]">{item.title}</span>
                {item.summary ? <span className="mt-1 block text-[13px] text-[#5c6b6a]">{item.summary}</span> : null}
              </span>
            </Link>
          ))}
        </section>
      ) : null}

      <section>
        <div className="mb-2 flex items-center justify-between">
          <h2 className="text-[18px] font-extrabold text-[#14302e]">{next.length ? "Növbəti imtahan" : "Növbəti addım"}</h2>
          <Link to={next.length ? "/biletlerim" : "/imtahanlar"} className="text-[13px] font-semibold text-[#0B5F5C]">Hamısı</Link>
        </div>
        {next.length ? next.slice(0, 2).map((r) => (
          <Link key={r.order_id} to="/biletlerim" className="mb-2 block rounded-2xl border border-[#d7e3e2] bg-white p-3">
            <p className="font-bold text-[#14302e]">{r.exam_title ?? r.ticket_title}</p>
            <p className="text-[13px] text-[#5c6b6a]">{[r.scheduled_at, r.venue_label].filter(Boolean).join(" · ")}</p>
          </Link>
        )) : (
          <div className="rounded-2xl border border-[#d7e3e2] bg-white p-4">
            <p className="font-extrabold text-[#14302e]">Hələ bilet yoxdur</p>
            <p className="mt-1 text-[14px] text-[#5c6b6a]">Açıq imtahanları xəritədən və ya siyahıdan seçin.</p>
            <Link to="/imtahanlar" className="mt-3 inline-flex rounded-xl bg-[#0B5F5C] px-4 py-2 text-[14px] font-semibold text-white">İmtahanlara bax</Link>
          </div>
        )}
      </section>
    </div>
  );
}
