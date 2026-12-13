import { useMutation, useQuery } from "@tanstack/react-query";
import axios from "axios";
import { useEffect, useState, type CSSProperties, type FormEvent } from "react";
import { Link, useLocation } from "react-router-dom";
import { lookupPublicResults, type PublicResultLookup } from "../../api/publicResults";
import { getPublicSettings, publicLogoPath } from "../../api/settings";
import PoweredByMirTech from "../../components/PoweredByMirTech";
import { formatDateTime } from "../../utils/dateFormat";
import "./corporate.css";

function errMsg(e: unknown): string {
  if (axios.isAxiosError(e)) {
    const d = e.response?.data as { detail?: string | { msg?: string }[] } | undefined;
    if (typeof d?.detail === "string") return d.detail;
    if (Array.isArray(d?.detail) && d.detail[0]?.msg) return d.detail[0].msg;
    if (e.response?.status === 404) return "FIN koduna uyğun nəticə tapılmadı";
  }
  return "Sorğu uğursuz oldu. Məlumatları yoxlayıb yenidən cəhd edin.";
}

const PROGRAMS = [
  {
    title: "Sinif imtahanları",
    text: "Payız, qış və digər sessiyalar altında 1–11 sinif üçün tam DİM standartında imtahan təşkili. Hər sinif və dil bölməsi ayrı imtahan kimi qurulur — öz sualları, cavab açarı və cavab kartı ilə.",
    points: [
      "Azərbaycan və rus bölməsi ayrı kitabça / kart",
      "DİM formatında cavab kartı və sual kitabçası",
      "Sessiya üzrə sinif hazırlıq xülasəsi",
      "OMR skan və avtomatik qiymətləndirmə",
    ],
  },
  {
    title: "Kurs və qrup idarəsi",
    text: "Xüsusi kurslar üçün şagird kontingenti, imtahan qrafiki və bilet satışını bir paneldən idarə edin. Ümumi (açıq) və kursa bağlı imtahanlar eyni sistemdə işləyir.",
    points: [
      "Kurs üzrə şagird və operator icazələri",
      "Bilet satışı və iştirakçı qeydiyyatı",
      "Kontingent bilet satışında (kurs öz limitini qoyur)",
      "Menecer və operator kabineti",
    ],
  },
  {
    title: "Nəticə və hesabat",
    text: "İmtahan bitəndən sonra nəticələr tez hesablanır. Şagird və valideyn yalnız FIN kodunu yazaraq nəticəni dərhal yoxlaya bilir; mərkəz isə ümumi hesabatı izləyir.",
    points: [
      "FIN kodu ilə ictimai nəticə yoxlama",
      "Bal, faiz və imtahan üzrə siyahı",
      "Şagird kabinetində ətraflı analitika",
      "Skan və qiymətləndirmə statusu",
    ],
  },
  {
    title: "Onlayn imtahan",
    text: "Lazım gələndə eyni platformada onlayn imtahan da keçirilə bilər — sual bankı, cəhd idarəsi və nəticə eyni ekosistemdə qalır.",
    points: [
      "Vaxt pəncərəsi və cəhd qaydaları",
      "Şagird üçün təhlükəsiz sual göstərimi",
      "Nəticələrin vahid hesabatda toplanması",
      "Kurs və ümumi imtahanlarla inteqrasiya",
    ],
  },
] as const;

const STEPS = [
  {
    title: "Qeydiyyat və iştirak",
    text: "Şagird kurs və ya ümumi imtahana yazılır; iş nömrəsi cavab kartında göstərilir.",
  },
  {
    title: "İmtahan və skan",
    text: "DİM standartında kart doldurulur, mərkəzdə skan olunur və nəticə hesablanır.",
  },
  {
    title: "Onlayn yoxlama",
    text: "Yalnız FIN kodunu yazın — hesab yaratmaq məcburi deyil.",
  },
] as const;

const HERO_SLIDES = [
  {
    kicker: "Kurs mərkəzi",
    title: "İmtahan və kurs prosesi bir platformada",
    lead: "Sinif sessiyaları, DİM kartları və nəticə izləməsi — valideyn üçün şəffaf, mərkəz üçün rahat.",
    asideTitle: "Peşəkar təşkilat",
    asideText: "Sessiya → sinif imtahanı → skan → nəticə axını aydın və ölçülə biləndir.",
  },
  {
    kicker: "DİM formatı",
    title: "Azərbaycan və rus bölməsi ayrı kitabça ilə",
    lead: "Hər sinif və bölmə üçün müstəqil suallar, cavab açarı və cavab kartı.",
    asideTitle: "Standart uyğunluq",
    asideText: "OMR skan və avtomatik qiymətləndirmə ilə sürətli yekun.",
  },
  {
    kicker: "Nəticə",
    title: "FIN kodu ilə dərhal yoxlayın",
    lead: "Giriş tələb olunmur — şagird və valideyn nəticəni birbaşa ana səhifədən görür.",
    asideTitle: "Açıq giriş",
    asideText: "Aşağıdakı sahəyə FIN kodunu yazın və ya «Nəticəni yoxla» düyməsindən başlayın.",
  },
] as const;

const HERO_INTERVAL_MS = 6500;

export default function CorporateSitePage() {
  const location = useLocation();
  const [menuOpen, setMenuOpen] = useState(false);
  const [heroIndex, setHeroIndex] = useState(0);
  const [heroPaused, setHeroPaused] = useState(false);
  const [progressKey, setProgressKey] = useState(0);

  const brandingQ = useQuery({
    queryKey: ["settings", "public"],
    queryFn: getPublicSettings,
    staleTime: 60_000,
  });
  const systemName = brandingQ.data?.system_name?.trim() || "Bilik";
  const about = (brandingQ.data?.about_text || "").trim();
  const hasLogo = brandingQ.data?.has_logo ?? false;

  const [fin, setFin] = useState("");
  const [lookup, setLookup] = useState<PublicResultLookup | null>(null);

  useEffect(() => {
    const id = (location.hash || "").replace(/^#/, "");
    if (!id) return;
    const t = window.setTimeout(() => {
      document.getElementById(id)?.scrollIntoView({ behavior: "smooth", block: "start" });
    }, 50);
    return () => window.clearTimeout(t);
  }, [location.hash]);

  useEffect(() => {
    setMenuOpen(false);
  }, [location.hash, location.pathname]);

  useEffect(() => {
    if (heroPaused) return;
    const id = window.setInterval(() => {
      setHeroIndex((i) => (i + 1) % HERO_SLIDES.length);
      setProgressKey((k) => k + 1);
    }, HERO_INTERVAL_MS);
    return () => window.clearInterval(id);
  }, [heroPaused, heroIndex]);

  const goHero = (next: number) => {
    setHeroIndex(((next % HERO_SLIDES.length) + HERO_SLIDES.length) % HERO_SLIDES.length);
    setProgressKey((k) => k + 1);
  };

  const mut = useMutation({
    mutationFn: () => lookupPublicResults(fin),
    onSuccess: (data) => {
      setLookup(data);
      window.requestAnimationFrame(() => {
        document.getElementById("neticeler")?.scrollIntoView({ behavior: "smooth", block: "start" });
      });
    },
    onError: () => setLookup(null),
  });

  const finReady = fin.length === 7;

  const onFinChange = (raw: string) => {
    setFin(raw.toUpperCase().replace(/[^A-Z0-9]/g, "").slice(0, 7));
    if (lookup) setLookup(null);
    if (mut.isError) mut.reset();
  };

  const onSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (!finReady || mut.isPending) return;
    mut.mutate();
  };

  const closeMenu = () => setMenuOpen(false);

  return (
    <div className="corp min-h-screen">
      <header className="corp-header">
        <div className="corp-shell corp-header__inner">
          <a href="#top" className="corp-brand-link corp-display" onClick={closeMenu}>
            {hasLogo ? (
              <img
                src={`${publicLogoPath()}?v=${brandingQ.dataUpdatedAt ?? 0}`}
                alt={systemName}
              />
            ) : null}
            <span className="corp-brand-word">{systemName}</span>
          </a>

          <nav className="corp-nav" aria-label="Əsas naviqasiya">
            <a href="#haqqinda">Haqqımızda</a>
            <a href="#proqramlar">Proqramlar</a>
            <a href="#necə">Necə işləyir</a>
            <a href="#neticeler">Nəticə</a>
          </nav>

          <div className="corp-header__actions">
            <Link to="/login" className="corp-btn corp-btn--primary" style={{ minHeight: 42, padding: "0.55rem 1rem" }}>
              Login
            </Link>
            <button
              type="button"
              className={`corp-burger${menuOpen ? " is-open" : ""}`}
              aria-label={menuOpen ? "Menyunu bağla" : "Menyunu aç"}
              aria-expanded={menuOpen}
              onClick={() => setMenuOpen((v) => !v)}
            >
              <span />
            </button>
          </div>
        </div>

        <div className={`corp-shell corp-mobile-nav${menuOpen ? " is-open" : ""}`}>
          <a href="#haqqinda" onClick={closeMenu}>
            Haqqımızda
          </a>
          <a href="#proqramlar" onClick={closeMenu}>
            Proqramlar
          </a>
          <a href="#necə" onClick={closeMenu}>
            Necə işləyir
          </a>
          <a href="#neticeler" onClick={closeMenu}>
            Nəticə yoxla
          </a>
          <Link to="/login" onClick={closeMenu}>
            Login / kabinet
          </Link>
        </div>
      </header>

      <main id="top">
        <section
          className="corp-hero"
          aria-label="Ana slider"
          aria-roledescription="carousel"
          onMouseEnter={() => setHeroPaused(true)}
          onMouseLeave={() => setHeroPaused(false)}
          onFocusCapture={() => setHeroPaused(true)}
          onBlurCapture={(e) => {
            if (!e.currentTarget.contains(e.relatedTarget as Node | null)) setHeroPaused(false);
          }}
        >
          <div className="corp-hero__slides">
            {HERO_SLIDES.map((slide, i) => (
              <div
                key={slide.title}
                className={`corp-hero__slide${i === heroIndex ? " is-active" : ""}`}
                aria-hidden={i !== heroIndex}
              >
                <div className={`corp-hero__slide-bg corp-hero__slide-bg--${i}`} aria-hidden />
                <div className="corp-hero__inner">
                  <div>
                    <p className="corp-hero__brand corp-display">{systemName}</p>
                    <div className="corp-hero__copy">
                      <p className="corp-hero__kicker">{slide.kicker}</p>
                      <h1 className="corp-hero__title corp-display">{slide.title}</h1>
                      <p className="corp-hero__lead">{slide.lead}</p>
                    </div>
                    <div className="corp-hero__cta">
                      <a href="#neticeler" className="corp-btn corp-btn--hero-primary">
                        Nəticəni yoxla
                      </a>
                      <Link to="/login" className="corp-btn corp-btn--hero-secondary">
                        Kabinetə daxil ol
                      </Link>
                    </div>
                  </div>
                  <aside className="corp-hero__aside" aria-hidden={i !== heroIndex}>
                    <strong>{slide.asideTitle}</strong>
                    <span>{slide.asideText}</span>
                  </aside>
                </div>
              </div>
            ))}
          </div>

          <div className="corp-hero__controls">
            <div className="corp-hero__dots" role="tablist" aria-label="Slider slaydları">
              {HERO_SLIDES.map((slide, i) => (
                <button
                  key={slide.kicker}
                  type="button"
                  role="tab"
                  aria-selected={i === heroIndex}
                  aria-label={`Slayd ${i + 1}: ${slide.kicker}`}
                  className={`corp-hero__dot${i === heroIndex ? " is-active" : ""}`}
                  onClick={() => goHero(i)}
                />
              ))}
            </div>
            <div className="corp-hero__arrows">
              <button
                type="button"
                className="corp-hero__arrow"
                aria-label="Əvvəlki slayd"
                onClick={() => goHero(heroIndex - 1)}
              >
                ‹
              </button>
              <button
                type="button"
                className="corp-hero__arrow"
                aria-label="Növbəti slayd"
                onClick={() => goHero(heroIndex + 1)}
              >
                ›
              </button>
            </div>
          </div>

          <div className="corp-hero__progress" aria-hidden>
            <i
              key={progressKey}
              className={heroPaused ? undefined : "is-running"}
              style={
                heroPaused
                  ? undefined
                  : ({ animationDuration: `${HERO_INTERVAL_MS}ms` } as CSSProperties)
              }
            />
          </div>
        </section>

        <section id="neticeler" className="corp-check">
          <div className="corp-shell">
            <div className="corp-check-card">
              <p className="corp-check-kicker">Nəticə</p>
              <h2 className="corp-check-title">İmtahan nəticəsini yoxla</h2>
              <p className="corp-check-lead">Yalnız FIN kodunu yazın. Giriş tələb olunmur.</p>

              <form className="corp-check-form" onSubmit={onSubmit}>
                <label className="corp-check-field" htmlFor="public-fin">
                  <span className="corp-check-label">FIN kodu</span>
                  <div className="corp-check-input-wrap">
                    <input
                      id="public-fin"
                      value={fin}
                      onChange={(e) => onFinChange(e.target.value)}
                      maxLength={7}
                      placeholder="AB12CDE"
                      required
                      autoComplete="off"
                      autoCapitalize="characters"
                      autoCorrect="off"
                      spellCheck={false}
                      inputMode="text"
                      enterKeyHint="go"
                      aria-label="FIN kodu"
                      aria-invalid={mut.isError}
                      aria-describedby="public-fin-hint"
                    />
                    {fin ? (
                      <button
                        type="button"
                        className="corp-check-clear"
                        aria-label="FIN kodunu sil"
                        onClick={() => {
                          onFinChange("");
                          mut.reset();
                        }}
                      >
                        <span aria-hidden>×</span>
                      </button>
                    ) : null}
                  </div>
                  <span id="public-fin-hint" className="corp-check-hint">
                    7 simvol · hərf və rəqəm
                  </span>
                </label>
                <button
                  type="submit"
                  className="corp-check-submit"
                  disabled={!finReady || mut.isPending}
                >
                  {mut.isPending ? "Yoxlanır…" : "Yoxla"}
                </button>
              </form>

              {mut.isError ? (
                <p className="corp-check-error" role="alert">
                  {errMsg(mut.error)}
                </p>
              ) : null}

              {lookup ? (
                <div className="corp-check-results" role="region" aria-live="polite">
                  <div className="corp-check-results__head">
                    <strong>{lookup.student_name}</strong>
                    <span>İş nömrəsi {lookup.student_number}</span>
                  </div>
                  {lookup.results.length === 0 ? (
                    <p className="corp-check-empty">Bu şagird üçün hələ skan olunmuş nəticə yoxdur.</p>
                  ) : (
                    <ul className="corp-check-list">
                      {lookup.results.slice(0, 1).map((r) => (
                        <li key={`${r.exam_id}-${r.processed_at}-${r.score}`}>
                          <p className="corp-check-latest">Ən son imtahan</p>
                          <div className="corp-check-row">
                            <div>
                              <h3>{r.exam_title}</h3>
                              <p className="meta">{r.exam_scope_label}</p>
                            </div>
                            <p className="corp-check-pct">{r.percent != null ? `${r.percent}%` : "—"}</p>
                          </div>
                          <p className="corp-check-detail">
                            Bal: {r.score ?? "—"}
                            {r.max_score != null ? ` / ${r.max_score}` : ""}
                            {r.processed_at ? ` · ${formatDateTime(r.processed_at)}` : ""}
                          </p>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              ) : null}
            </div>
          </div>
        </section>

        <section id="haqqinda" className="corp-section corp-section--surface">
          <div className="corp-shell">
            <p className="corp-kicker">Haqqımızda</p>
            <h2 className="corp-h2 corp-display">Təhsil mərkəzi kimi düşünülüb</h2>
            <p className="corp-section-lead">
              {systemName} kurslar və imtahan təşkilatçıları üçün nəticə, bilet və skanı bir yerdə toplayır.
            </p>
            <div className="corp-prose">
              {about ||
                `${systemName} təhsil müəssisələri və kurslar üçün imtahan təşkilatı, bilet satışı və nəticə analitikasını birləşdirir.\n\nŞagirdlər nəticələrini FIN kodu ilə yoxlaya bilir; operatorlar skan və hesabatı idarə edir.`}
            </div>
          </div>
        </section>

        <section id="proqramlar" className="corp-section">
          <div className="corp-shell">
            <p className="corp-kicker">Proqramlar</p>
            <h2 className="corp-h2 corp-display">Nə təklif edirik</h2>
            <p className="corp-section-lead">
              İmtahan təşkilatından nəticənin şagirdə çatmasına qədər — kurs və təhsil mərkəzləri üçün tam xidmət
              zənciri.
            </p>
            <ul className="corp-programs">
              {PROGRAMS.map((p, i) => (
                <li key={p.title} className="corp-program">
                  <span className="corp-program__index">0{i + 1}</span>
                  <h3>{p.title}</h3>
                  <p className="corp-program__text">{p.text}</p>
                  <ul className="corp-program__points">
                    {p.points.map((point) => (
                      <li key={point}>{point}</li>
                    ))}
                  </ul>
                </li>
              ))}
            </ul>
          </div>
        </section>

        <section id="necə" className="corp-section corp-section--surface">
          <div className="corp-shell">
            <p className="corp-kicker">Proses</p>
            <h2 className="corp-h2 corp-display">Necə işləyir</h2>
            <p className="corp-section-lead">Üç addımda imtahandan nəticəyə qədər.</p>
            <ol className="corp-steps">
              {STEPS.map((s) => (
                <li key={s.title} className="corp-step">
                  <h3>{s.title}</h3>
                  <p>{s.text}</p>
                </li>
              ))}
            </ol>
          </div>
        </section>

        <section id="elaqe" className="corp-section corp-contact">
          <div className="corp-shell">
            <p className="corp-kicker">Başlayın</p>
            <h2 className="corp-h2 corp-display">Kurs və ya imtahan təşkil etmək istəyirsiniz?</h2>
            <p className="corp-section-lead">
              {systemName} təhsil mərkəzləri, kurslar və imtahan təşkilatçıları üçündür. Rolunuza uyğun
              kabinetə daxil olun — və ya şagird nəticəsini girişsiz yoxlayın.
            </p>

            <ul className="corp-audience">
              <li>
                <h3>Kurs meneceri / admin</h3>
                <p>
                  İmtahan sessiyası yaradın, sinif və dil bölmələrini seçin, suallar ilə cavab kartını
                  hazırlayın, bilet və kontingenti idarə edin.
                </p>
                <ul>
                  <li>Sessiya və sinif imtahanları</li>
                  <li>Sual kitabçası və DİM cavab kartı</li>
                  <li>Bilet, satış və hesabat</li>
                </ul>
              </li>
              <li>
                <h3>Operator</h3>
                <p>
                  İmtahan günü skanı aparın, cavab kartlarını yükləyin və nəticələrin düzgün
                  hesablanmasını izləyin.
                </p>
                <ul>
                  <li>OMR skan paneli</li>
                  <li>Səhv və yenidən oxuma</li>
                  <li>Yerində check-in / bilet</li>
                </ul>
              </li>
              <li>
                <h3>Şagird / valideyn</h3>
                <p>
                  Hesab yaratmadan yalnız FIN kodu ilə nəticəni yoxlayın. Kabinet varsa, ətraflı
                  analitika da açıqdır.
                </p>
                <ul>
                  <li>FIN kodu ilə yoxlama</li>
                  <li>Şagird kabineti (opsional)</li>
                  <li>İmtahan üzrə bal və faiz</li>
                </ul>
              </li>
            </ul>

            <div className="corp-contact__start">
              <div>
                <h3 className="corp-contact__start-title">Necə başlamaq olar?</h3>
                <ol className="corp-contact__steps">
                  <li>
                    <strong>Login</strong> — menecer və ya operator kimi sistemə daxil olun.
                  </li>
                  <li>
                    <strong>Kurs / sessiya</strong> — kurs seçin və ya ümumi imtahan sessiyası yaradın.
                  </li>
                  <li>
                    <strong>Hazırlıq</strong> — suallar, cavab açarı və cavab kartını tamamlayın.
                  </li>
                  <li>
                    <strong>Keçirin</strong> — skan edin; nəticələr avtomatik görünəcək.
                  </li>
                </ol>
              </div>
              <div className="corp-contact__cta">
                <p className="corp-contact__note">
                  Təşkilatçı hesabı üçün administratorunuzla əlaqə saxlayın. Şagird nəticəsi üçün
                  yuxarıdakı «Nəticəni yoxla» bölməsindən istifadə edin.
                </p>
                <div className="corp-contact__actions">
                  <Link to="/login" className="corp-btn corp-btn--primary">
                    Kabinetə daxil ol
                  </Link>
                  <a href="#neticeler" className="corp-btn corp-btn--ink">
                    Nəticə formasını aç
                  </a>
                </div>
              </div>
            </div>
          </div>
        </section>
      </main>

      <footer className="corp-footer">
        <div className="corp-shell corp-footer__inner">
          <div>
            <p className="corp-footer__brand corp-display">{systemName}</p>
            <p className="corp-footer__tag">
              Kurs və imtahan həlləri ·{" "}
              <Link to="/gizlilik" style={{ textDecoration: "underline" }}>
                Gizlilik
              </Link>
            </p>
          </div>
          <div className="powered-wrap">
            <PoweredByMirTech variant="login" />
          </div>
        </div>
      </footer>
    </div>
  );
}
