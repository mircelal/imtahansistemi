import { useNavigate } from "react-router-dom";
import {
  useCourseMenuPermissions,
  type CourseMenuKey,
} from "../../components/layout/courseMenu";
import PageHeader from "../../components/ui/PageHeader";
import { useAuthStore } from "../../store/authStore";

type GuideCard = {
  icon: string;
  title: string;
  desc: string;
  bullets: string[];
  to: string;
  cta: string;
  /** Menecer/operator üçün: göstərilmiş açarlardan ən azı biri kursa açıq olmalıdır. Yoxdursa həmişə görünür. */
  requiredAny?: CourseMenuKey[];
};

const STAFF_GUIDES: GuideCard[] = [
  {
    icon: "🎤",
    title: "Ümumi beyin · Səsli idarəetmə",
    desc: "Səslə və ya yazı ilə məlumatları soruşun, icazəli bölmələri kiçik canlı pəncərədə açın.",
    bullets: [
      "«Menyuları göstər» — sizə açıq olan bütün bölmələri kliklənən kartlarla göstərir",
      "«Əli Vəliyevin son iki imtahan nəticəsini çıxar» — Skan + Onlayn balları birləşdirir",
      "«Hansı şagird yüksək nəticə toplayıb?» — ən yüksək ballı şagirdləri çıxarır",
      "Mini-səhifənin üstünə klikləyəndə birbaşa tam səhifəyə keçir",
    ],
    to: "/beyin",
    cta: "Ümumi beyini aç →",
  },
  {
    icon: "👥",
    title: "Şagirdlər və profillər",
    desc: "Kursunuzun şagird siyahısını idarə edin, kabinet girişi və fərdi nəticə profilinə baxın.",
    bullets: [
      "Yeni şagird əlavə edin və ya Excel ilə toplu yükləyin",
      "Hər şagirdin profilində bütün skan və onlayn nəticələr toplanır",
    ],
    to: "/students",
    cta: "Şagirdlərə keç →",
    requiredAny: ["students"],
  },
  {
    icon: "📝",
    title: "İmtahan, Sual bazası və Cavablar",
    desc: "İmtahan sessiyalarını, cavab açarlarını, blok bölgüsünü və sual bazasını idarə edin.",
    bullets: [
      "«Cavablar» bölməsində variant və blok üzrə cavab açarını saxlamaq olur",
      "«Sual bazası»nda fənn və mövzu üzrə suallar əlavə edib idarə edin",
    ],
    to: "/exams",
    cta: "Cavablara keç →",
    requiredAny: ["answers", "question_bank", "exam_structure", "question_booklets"],
  },
  {
    icon: "📷",
    title: "Skan və Nəticələr",
    desc: "Optik cavab vərəqlərini oxudun, avtomatik bal və reytinq hesabatlarını çıxarın.",
    bullets: [
      "«Skan» bölməsindən skan olunmuş vərəqləri yükləyin — sistem şagirdi və cavabları tanıyır",
      "«Nəticələr»də imtahan üzrə reytinq, faiz göstəriciləri və Excel ixracı hazırdır",
    ],
    to: "/scan",
    cta: "Skana keç →",
    requiredAny: ["scan", "reports"],
  },
  {
    icon: "🎨",
    title: "İmtahan mövzuları və PNG Afişa",
    desc: "İmtahana düşən mövzuları idarə edin, kurs loqonuzla Post (4:5) və Story (9:16) PNG afişa yükləyin.",
    bullets: [
      "Kursunuzun loqosu, ünvanı və əlaqə nömrəsi ilə 4 fərqli dizaynda PNG afişa hazırdır",
      "«Şagirdlərə paylaş» açıldıqda şagirdlər öz kabinetində mövzuları izləyib qeyd edir",
    ],
    to: "/exam-topics",
    cta: "İmtahan mövzularına keç →",
  },
  {
    icon: "💰",
    title: "Satış, Bilet və Balans",
    desc: "Kurs qiymətlərini, bilet satışını, QR yoxlamanı və cari balansı idarə edin.",
    bullets: [
      "Təsdiqlənmiş bilet sifarişləri və cari balans avtomatik hesablanır",
      "«Bu ay neçə bilet satmışıq?» deyərək səslə də anında yoxlamaq olur",
    ],
    to: "/sales-tools",
    cta: "Satışa keç →",
    requiredAny: ["sales", "ticket_sell", "ticket_check"],
  },
  {
    icon: "✍️",
    title: "Açıq sual yoxlaması",
    desc: "Şagirdlərin açıq sual cavablarını yoxlayıb bal verin.",
    bullets: [
      "Yoxlanılmamış cavablar növbə ilə açılır",
      "Bal təsdiqlənən kimi şagirdin ümumi nəticəsinə əlavə olunur",
    ],
    to: "/yoxlama",
    cta: "Yoxlamaya keç →",
    requiredAny: ["essay_grading"],
  },
  {
    icon: "🏅",
    title: "Sertifikatlar",
    desc: "Yüksək nəticə göstərən şagirdlər üçün QR təsdiqli sertifikatlar yaradın.",
    bullets: [
      "Şagirdlər sertifikatlarını öz kabinetindən yükləyə bilir",
    ],
    to: "/certificates",
    cta: "Sertifikatlara keç →",
    requiredAny: ["certificates"],
  },
  {
    icon: "📲",
    title: "Telefonun əsas ekranına 1×1 ikon əlavə et",
    desc: "Ümumi Beyini tətbiq kimi telefonun ana ekranına qoyub bir toxunuşla açın.",
    bullets: [
      "Android Chrome: /beyin səhifəsində «📲 Ana ekran» düyməsinə toxunun → «Əlavə et»",
      "iPhone Safari: Aşağıda Paylaş (↑) → «Ana ekrana əlavə et» → «Əlavə et»",
      "İkona toxunduqda brauzer çubuğu olmadan tam ekran Ümumi Beyin açılır",
    ],
    to: "/beyin",
    cta: "Ana ekrana əlavə et →",
  },
];

const STUDENT_GUIDES: GuideCard[] = [
  {
    icon: "📚",
    title: "İmtahan mövzuları",
    desc: "Qarşıdan gələn imtahana düşəcək mövzuları görün və oxuduqlarınızı işarələyin.",
    bullets: [
      "Hər fənn üzrə mövzu siyahısını yoxlayın",
      "Bitirdiyiniz mövzulara işarə qoyaraq hazırlıq faizinizi izləyin",
    ],
    to: "/movzular",
    cta: "Mövzulara keç →",
  },
  {
    icon: "📈",
    title: "Profil, Nəticələr və Sertifikatlar",
    desc: "İmtahan ballarınızı, inkişaf qrafikinizi və qazandığınız sertifikatları izləyin.",
    bullets: [
      "«Profil və inkişaf» bölməsində bütün cəhdləriniz və fənn üzrə ballarınız var",
      "«Sertifikatlarım» bölməsindən QR təsdiqli sertifikatları yükləyin",
    ],
    to: "/profil",
    cta: "Profilə keç →",
  },
  {
    icon: "🎤",
    title: "Ümumi beyin köməkçisi",
    desc: "Suallarınızı səslə və ya yazı ilə soruşub kabinet bölmələrinə sürətli keçin.",
    bullets: [
      "«İmtahan mövzularını aç» və ya «Sertifikatlarım» deyərək bölməyə keçin",
      "«📲 Ana ekran» düyməsi ilə telefonun əsas ekranına əlavə edin",
    ],
    to: "/beyin",
    cta: "Ümumi beyinə keç →",
  },
];

const TEACHER_GUIDES: GuideCard[] = [
  {
    icon: "✍️",
    title: "Açıq sualların yoxlanması",
    desc: "Şagirdlərin açıq sual cavablarını növbə ilə yoxlayıb bal verin.",
    bullets: [
      "«Yoxlama» bölməsindən sizə təyin olunan imtahanı seçin",
      "Hər cavaba bal və qısa qeyd yazıb yadda saxlayın",
    ],
    to: "/yoxlama",
    cta: "Yoxlamaya keç →",
  },
  {
    icon: "🎤",
    title: "Ümumi beyin",
    desc: "Səsli köməkçi və yaddaş qeydləri ilə işinizi sürətləndirin.",
    bullets: ["«Yoxlama» bölməsinə birbaşa keçid və sual-cavab"],
    to: "/beyin",
    cta: "Ümumi beyinə keç →",
  },
];

function resolveCardTarget(card: GuideCard, allowed: Set<string> | null): { to: string; cta: string } {
  if (!allowed) return { to: card.to, cta: card.cta };
  if (card.to === "/scan" && !allowed.has("scan") && allowed.has("reports")) {
    return { to: "/reports", cta: "Nəticələrə keç →" };
  }
  if (card.to === "/exams" && !allowed.has("answers")) {
    if (allowed.has("question_bank")) return { to: "/question-bank", cta: "Sual bazasına keç →" };
    if (allowed.has("exam_structure")) return { to: "/exam-structure", cta: "Quruluşa keç →" };
    if (allowed.has("question_booklets")) return { to: "/question-booklets", cta: "Kitabçalara keç →" };
  }
  if (card.to === "/sales-tools" && !allowed.has("sales")) {
    if (allowed.has("ticket_sell")) return { to: "/?tab=satish", cta: "Bilet satışına keç →" };
    if (allowed.has("ticket_check")) return { to: "/bilet-yoxla", cta: "Bilet yoxlaya keç →" };
  }
  return { to: card.to, cta: card.cta };
}

export default function HowItWorksPage() {
  const navigate = useNavigate();
  const role = useAuthStore((s) => s.user?.role);
  const menu = useCourseMenuPermissions();

  const rawCards =
    role === "student"
      ? STUDENT_GUIDES
      : role === "teacher"
        ? TEACHER_GUIDES
        : STAFF_GUIDES;

  const visibleCards = rawCards.filter((c) => {
    if (!c.requiredAny || menu.allowed === null) return true;
    return c.requiredAny.some((k) => menu.allowed!.has(k));
  });

  return (
    <div className="mx-auto flex w-full max-w-5xl flex-col gap-4 pb-8">
      <PageHeader
        title="Necə işləyir?"
        subtitle="Sizə açıq olan bölmələr və səsli idarəetmə üzrə qısa addım-addım bələdçi."
        action={
          <button
            type="button"
            onClick={() => navigate("/beyin")}
            className="min-h-9 rounded-[10px] bg-[#0f766e] px-3.5 text-[13px] font-semibold text-white transition hover:bg-[#0d5f59]"
          >
            🎤 Ümumi beyini sına
          </button>
        }
      />

      {!menu.ready ? (
        <p className="text-sm text-[#6e6e73]">Yüklənir…</p>
      ) : (
        <div className="grid gap-3 sm:grid-cols-2">
          {visibleCards.map((card, idx) => {
            const target = resolveCardTarget(card, menu.allowed);
            return (
              <div
                key={card.title}
                className="flex flex-col justify-between gap-3 rounded-2xl border border-black/[0.06] bg-white p-4 shadow-2xs transition hover:border-slate-300"
              >
                <div className="space-y-2">
                  <div className="flex items-center gap-2.5">
                    <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-[#f2f2f7] text-[18px]">
                      {card.icon}
                    </span>
                    <div className="min-w-0">
                      <span className="text-[11px] font-semibold uppercase tracking-wide text-[#0f766e]">
                        Addım {idx + 1}
                      </span>
                      <h2 className="truncate text-[15px] font-bold text-[#1d1d1f]">{card.title}</h2>
                    </div>
                  </div>
                  <p className="text-[13px] leading-snug text-[#6e6e73]">{card.desc}</p>
                  <ul className="space-y-1.5 pt-1 text-[12.5px] leading-snug text-[#1d1d1f]">
                    {card.bullets.map((b) => (
                      <li key={b} className="flex items-start gap-2">
                        <span className="mt-1 h-1.5 w-1.5 shrink-0 rounded-full bg-[#0f766e]" />
                        <span>{b}</span>
                      </li>
                    ))}
                  </ul>
                </div>

                <button
                  type="button"
                  onClick={() => navigate(target.to)}
                  className="mt-1 inline-flex w-fit items-center rounded-xl bg-[#f5f5f7] px-3 py-1.5 text-[12.5px] font-semibold text-[#007aff] transition hover:bg-blue-50"
                >
                  {target.cta}
                </button>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
