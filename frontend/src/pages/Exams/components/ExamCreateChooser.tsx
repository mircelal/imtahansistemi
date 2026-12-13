import { useQuery } from "@tanstack/react-query";
import { listExamScoringProfiles } from "../../../api/examScoringProfiles";
import {
  AZ_TEMPLATE_GROUP_LABELS,
  azTemplatesByGroup,
  azTemplatesFromProfiles,
  type AzExamTemplate,
  type AzTemplateGroup,
} from "../examAzTemplates";

type Intent = "booklet" | "questions" | "online" | "session";

type Props = {
  canCreateSession: boolean;
  /** AI və onlayn yol yalnız administratora açıqdır */
  allowAiOnline?: boolean;
  onChooseTemplate: (template: AzExamTemplate) => void;
  onChoose: (intent: Intent) => void;
  onCancel?: () => void;
};

const cardCls =
  "flex w-full flex-col rounded-2xl border border-slate-200/90 bg-white p-4 text-left shadow-sm transition hover:border-sky-300 hover:shadow-md focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-sky-500";

const SECTION_ORDER: AzTemplateGroup[] = ["buraxilis", "sinif", "kurs", "other"];

function badgeClass(badge?: string): string {
  switch (badge) {
    case "Tövsiyə":
      return "text-emerald-700";
    case "DİM":
      return "text-rose-700";
    case "Qəbul":
      return "text-indigo-700";
    case "Blok":
      return "text-violet-700";
    case "Kurs":
      return "text-sky-700";
    case "Sinif":
      return "text-amber-700";
    default:
      return "text-slate-400";
  }
}

export default function ExamCreateChooser({
  canCreateSession,
  allowAiOnline = false,
  onChooseTemplate,
  onChoose,
  onCancel,
}: Props) {
  const profilesQuery = useQuery({
    queryKey: ["exam-scoring-profiles", "active", "chooser"],
    queryFn: () => listExamScoringProfiles({ active_only: true }),
  });
  const qebulTemplates = azTemplatesFromProfiles(profilesQuery.data ?? []);

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-lg font-semibold text-slate-900">Necə başlamaq istəyirsiniz?</h2>
        <p className="mt-1 text-sm text-slate-500">
          {allowAiOnline
            ? "Əvvəl yolu seçin. AI ilə sual yaratmaq, hazır kitabça və ya onlayn — sonra addımlar açılır."
            : "Hazır kitabça tipini seçin, cavab açarını və cavab kartını qurun."}
        </p>
      </div>

      {allowAiOnline ? (
      <section className="grid gap-3 sm:grid-cols-2" aria-label="Başlama yolları">
        <button
          type="button"
          onClick={() => onChoose("questions")}
          className="flex flex-col rounded-2xl border border-[#c0176a]/25 bg-gradient-to-br from-[#fff5fa] to-white p-4 text-left shadow-sm transition hover:border-[#c0176a]/50 hover:shadow-md focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#c0176a]"
        >
          <span className="text-[11px] font-semibold uppercase tracking-wide text-[#c0176a]">Tövsiyə · AI</span>
          <span className="mt-1 text-[16px] font-semibold text-slate-900">AI ilə sual yarat</span>
          <span className="mt-1 text-[13px] leading-snug text-slate-600">
            Prompt, dərs mətni, PDF və ya foto yazın — Sonnet sualları hazırlayıb imtahana əlavə edir.
            Word və sual bazası da bu yolda açılır.
          </span>
        </button>
        <button
          type="button"
          onClick={() => onChoose("online")}
          className="flex flex-col rounded-2xl border border-sky-200 bg-sky-50/60 p-4 text-left shadow-sm transition hover:border-sky-300 hover:bg-sky-50 hover:shadow-md focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-sky-500"
        >
          <span className="text-[11px] font-semibold uppercase tracking-wide text-sky-700">Onlayn</span>
          <span className="mt-1 text-[16px] font-semibold text-slate-900">Onlayn imtahan</span>
          <span className="mt-1 text-[13px] leading-snug text-slate-600">
            Şagirdlər brauzerdə cavab verir. Sualları AI, Word və ya bazadan əlavə edə bilərsiniz.
          </span>
        </button>
        {canCreateSession ? (
          <button
            type="button"
            onClick={() => onChoose("session")}
            className={`${cardCls} sm:col-span-2 sm:flex-row sm:items-center sm:justify-between sm:gap-4`}
          >
            <span>
              <span className="block text-[11px] font-semibold uppercase tracking-wide text-slate-400">Sessiya</span>
              <span className="mt-1 block text-[15px] font-semibold text-slate-900">Çoxsinif sessiyası</span>
            </span>
            <span className="mt-1 text-[13px] text-slate-500 sm:mt-0 sm:max-w-sm sm:text-right">
              Bir neçə sinifi eyni vaxtda eyni imtahan çərçivəsində toplayın.
            </span>
          </button>
        ) : null}
      </section>
      ) : null}

      <div className="border-t border-slate-100 pt-5">
        <h2 className="text-lg font-semibold text-slate-900">Hazır kitabça / DİM şablonu</h2>
        <p className="mt-1 text-sm text-slate-500">
          Sual mətni yazmırsınız — hazır tip seçin, cavab açarını və cavab kartını qurun.
          {allowAiOnline ? " Kitabçanı AI ilə də analiz etmək olar." : ""}
        </p>
      </div>

      {SECTION_ORDER.map((group) => {
        const rows = azTemplatesByGroup(group);
        if (rows.length === 0) return null;
        return (
          <section key={group} className="space-y-2">
            <h3 className="text-[12px] font-semibold uppercase tracking-wide text-slate-400">
              {AZ_TEMPLATE_GROUP_LABELS[group]}
            </h3>
            <div className="grid gap-3 sm:grid-cols-2">
              {rows.map((t) => (
                <TemplateCard key={t.id} template={t} onChoose={onChooseTemplate} />
              ))}
            </div>
          </section>
        );
      })}

      <section className="space-y-2">
        <h3 className="text-[12px] font-semibold uppercase tracking-wide text-slate-400">
          {AZ_TEMPLATE_GROUP_LABELS.qebul}
        </h3>
        {profilesQuery.isLoading ? (
          <p className="text-sm text-slate-500">Profillər yüklənir…</p>
        ) : qebulTemplates.length === 0 ? (
          <p className="text-sm text-slate-500">Qəbul profili tapılmadı.</p>
        ) : (
          <div className="grid gap-3 sm:grid-cols-2">
            {qebulTemplates.map((t) => (
              <TemplateCard key={t.id} template={t} onChoose={onChooseTemplate} />
            ))}
          </div>
        )}
      </section>

      {onCancel ? (
        <button
          type="button"
          className="text-sm font-medium text-slate-500 hover:text-slate-800"
          onClick={onCancel}
        >
          ← Siyahıya qayıt
        </button>
      ) : null}
    </div>
  );
}

function TemplateCard({
  template,
  onChoose,
}: {
  template: AzExamTemplate;
  onChoose: (t: AzExamTemplate) => void;
}) {
  return (
    <button type="button" className={cardCls} onClick={() => onChoose(template)}>
      <span className={`text-[11px] font-semibold uppercase tracking-wide ${badgeClass(template.badge)}`}>
        {template.badge || "Kağız / OMR"}
      </span>
      <span className="mt-1 text-[16px] font-semibold text-slate-900">{template.title}</span>
      <span className="mt-1 text-[13px] leading-snug text-slate-600">{template.subtitle}</span>
    </button>
  );
}
