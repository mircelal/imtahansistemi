import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { getPublicSettings, publicLogoPath } from "../../api/settings";
import { getDemoLogin } from "../../api/demoLogin";
import PoweredByMirTech from "../../components/PoweredByMirTech";
import "../CorporateSite/corporate.css";

const SECTIONS = [
  {
    title: "1. Ümumi məlumat",
    body: `Bu Gizlilik Siyasəti «Bilik» (imtahan, bilet və şagird kabineti) platformasının veb saytı və mobil tətbiqini istifadə edərkən şəxsi məlumatlarınızın necə toplandığını, işləndiyini və qorunduğunu izah edir. Xidmət https://bilik.sayt.cam ünvanında təqdim olunur.`,
  },
  {
    title: "2. Topladığımız məlumatlar",
    list: [
      "Identifikasiya: FIN kodu, ad-soyad, e-poçt, telefon (istəyə bağlı), profil şəkli və bio.",
      "Təhsil: sinif/səviyyə, məktəb/kurs, üstünlük verilən bölgə, imtahan qeydiyyatları və nəticələr.",
      "Ödəniş: bilet alışı zamanı ödəniş provayderi (Payriff, ePoint və s.) vasitəsilə emal olunan tranzaksiya məlumatları; tam kart məlumatları serverlərimizdə saxlanılmır.",
      "Texniki: cihaz növü, push bildiriş tokeni, tətbiq versiyası, sessiya (JWT) məlumatları.",
      "İmtahan zamanı (onlayn imtahan aktivdirsə): kamera, ekran qoruma, cəhd qeydləri.",
      "Yer (istəyə bağlı): yaxınlıqdakı imtahanları göstərmək üçün — yalnız icazə verildikdə.",
    ],
  },
  {
    title: "3. Məlumatların istifadə məqsədi",
    list: [
      "Hesab yaratmaq və daxil olmaq",
      "İmtahan kataloqu, bilet satışı və ödənişin tamamlanması",
      "Admit bilet / QR və imtahan günü yoxlama",
      "Nəticələrin hesablanması, göstərilməsi və analitika",
      "Push bildirişlər (nəticə, xəbər, bilet təsdiqi — parametrlərdən idarə olunur)",
      "Platformanın təhlükəsizliyi və saxtakarlığın qarşısının alınması",
    ],
  },
  {
    title: "4. Hüquqi əsas",
    body: "Məlumatlar razılığınıza, müqavilə öhdəliyimizə (xidmət göstərmək) və qanuni maraqlara (təhlükəsizlik, hesabat) əsasən emal olunur.",
  },
  {
    title: "5. Üçüncü tərəflər",
    list: [
      "Ödəniş provayderləri (Payriff, ePoint, Kapital Bank və s.) — yalnız ödəniş axını üçün",
      "Firebase Cloud Messaging — push bildirişlər (Android/iOS, konfiqurasiya aktiv olduqda)",
      "Bulud / obyekt saxlama — skan, media və profil şəkilləri",
    ],
    footer:
      "Bu tərəfdaşlar yalnız zəruri həcmdə məlumat alır və müqavilə/standart təhlükəsizlik tələblərinə uyğun fəaliyyət göstərir.",
  },
  {
    title: "6. Saxlama müddəti",
    body: "Hesab aktiv olduqca məlumatlar saxlanılır. Hesabı silmək tətbiqdə «Hesabı sil» vasitəsilə mümkündür; silinmə soft-delete və sessiya ləğvi ilə həyata keçirilir. Qanuni hesabat/audit tələbləri üçün minimum qeydlər müddətli saxlanıla bilər.",
  },
  {
    title: "7. Təhlükəsizlik",
    body: "Şifrələr hash-lənir, API HTTPS üzərindən işləyir, sessiyalar refresh token ilə idarə olunur. FIN və ödəniş məlumatları şifrələnmiş kanallarla ötürülür.",
  },
  {
    title: "8. Uşaqlar",
    body: "Platforma əsasən məktəb şagirdləri üçündür. 13 yaşdan kiçik uşaqlar valideyn/nəzarətçi razılığı ilə qeydiyyatdan keçməlidir.",
  },
  {
    title: "9. Hüquqlarınız",
    list: [
      "Profil məlumatlarınızı görmək və yeniləmək",
      "Bildiriş parametrlərini idarə etmək",
      "Hesabı silmək (mobil tətbiqdə)",
      "Məlumatlarınız barədə sorğu — administrator ilə əlaqə",
    ],
  },
  {
    title: "10. Dəyişikliklər",
    body: "Bu səhifə yenilənə bilər. Əhəmiyyətli dəyişikliklər barədə tətbiq və ya sayt vasitəsilə məlumat veriləcək. Son yeniləmə tarixi aşağıda göstərilir.",
  },
  {
    title: "11. Əlaqə",
    body: "Gizlilik və məlumat sorğuları üçün sistem administratorunuz və ya platforma operatoru ilə əlaqə saxlayın: https://bilik.sayt.cam",
  },
] as const;

export default function PrivacyPage() {
  const brandingQ = useQuery({
    queryKey: ["settings", "public"],
    queryFn: getPublicSettings,
    staleTime: 60_000,
  });
  const demoQ = useQuery({
    queryKey: ["public", "demo-login"],
    queryFn: getDemoLogin,
    staleTime: 300_000,
  });

  const systemName = brandingQ.data?.system_name?.trim() || "Bilik";
  const hasLogo = brandingQ.data?.has_logo ?? false;
  const demo = demoQ.data;

  return (
    <div className="corp min-h-screen">
      <header className="corp-header">
        <div className="corp-shell corp-header__inner">
          <Link to="/" className="corp-brand-link corp-display">
            {hasLogo ? (
              <img src={`${publicLogoPath()}?v=${brandingQ.dataUpdatedAt ?? 0}`} alt={systemName} />
            ) : null}
            <span className="corp-brand-word">{systemName}</span>
          </Link>
          <div className="corp-header__actions">
            <Link to="/login" className="corp-btn corp-btn--primary corp-btn--sm">
              Daxil ol
            </Link>
          </div>
        </div>
      </header>

      <main className="corp-section corp-section--surface" style={{ paddingTop: "2.5rem", paddingBottom: "3rem" }}>
        <div className="corp-shell" style={{ maxWidth: "720px" }}>
          <p className="corp-kicker">Hüquqi</p>
          <h1 className="corp-h2 corp-display" style={{ marginBottom: "0.5rem" }}>
            Gizlilik Siyasəti
          </h1>
          <p className="corp-section-lead" style={{ marginBottom: "2rem" }}>
            Son yeniləmə: 27 avqust 2026 · {systemName} mobil tətbiqi və veb platforması
          </p>

          {demo ? (
            <section
              style={{
                marginBottom: "2rem",
                padding: "1.25rem 1.35rem",
                borderRadius: "14px",
                border: "1px solid var(--corp-line)",
                background: "var(--corp-surface)",
              }}
            >
              <h2 className="corp-display" style={{ fontSize: "1.125rem", marginBottom: "0.75rem" }}>
                Demo şagird girişi (sınaq)
              </h2>
              <p style={{ color: "var(--corp-muted)", marginBottom: "1rem", lineHeight: 1.5 }}>
                Google Play və veb kabineti yoxlamaq üçün aşağıdakı hesabdan istifadə edin.
              </p>
              <dl
                style={{
                  display: "grid",
                  gridTemplateColumns: "auto 1fr",
                  gap: "0.5rem 1rem",
                  fontSize: "0.95rem",
                }}
              >
                <dt style={{ color: "var(--corp-muted)", fontWeight: 600 }}>FIN</dt>
                <dd style={{ margin: 0, fontFamily: "ui-monospace, monospace", fontWeight: 700 }}>{demo.fin_code}</dd>
                <dt style={{ color: "var(--corp-muted)", fontWeight: 600 }}>Şifrə</dt>
                <dd style={{ margin: 0, fontFamily: "ui-monospace, monospace", fontWeight: 700 }}>{demo.password}</dd>
                <dt style={{ color: "var(--corp-muted)", fontWeight: 600 }}>Ad</dt>
                <dd style={{ margin: 0 }}>{demo.full_name}</dd>
              </dl>
              <div style={{ marginTop: "1.25rem" }}>
                <Link to="/login" className="corp-btn corp-btn--primary">
                  Veb kabinetə daxil ol
                </Link>
              </div>
            </section>
          ) : null}

          <article>
            {SECTIONS.map((s) => (
              <section key={s.title} style={{ marginBottom: "1.75rem" }}>
                <h2 className="corp-display" style={{ fontSize: "1.05rem", marginBottom: "0.5rem" }}>
                  {s.title}
                </h2>
                {"body" in s && s.body ? (
                  <p style={{ color: "var(--corp-muted)", lineHeight: 1.65, margin: 0 }}>{s.body}</p>
                ) : null}
                {"list" in s && s.list ? (
                  <ul
                    style={{
                      color: "var(--corp-muted)",
                      lineHeight: 1.65,
                      paddingLeft: "1.25rem",
                      margin: "0.5rem 0 0",
                    }}
                  >
                    {s.list.map((item) => (
                      <li key={item} style={{ marginBottom: "0.35rem" }}>
                        {item}
                      </li>
                    ))}
                  </ul>
                ) : null}
                {"footer" in s && s.footer ? (
                  <p style={{ color: "var(--corp-muted)", lineHeight: 1.65, marginTop: "0.75rem", marginBottom: 0 }}>
                    {s.footer}
                  </p>
                ) : null}
              </section>
            ))}
          </article>

          <p style={{ marginTop: "2rem" }}>
            <Link to="/" className="corp-btn corp-btn--ink">
              ← Ana səhifə
            </Link>
          </p>
        </div>
      </main>

      <footer className="corp-footer">
        <div className="corp-shell corp-footer__inner">
          <div>
            <p className="corp-footer__brand corp-display">{systemName}</p>
            <p className="corp-footer__tag">
              <Link to="/gizlilik">Gizlilik Siyasəti</Link>
            </p>
          </div>
          <PoweredByMirTech variant="login" />
        </div>
      </footer>
    </div>
  );
}
