import { Link, useSearchParams } from "react-router-dom";
import PageHeader from "../../components/ui/PageHeader";
import Card from "../../components/ui/Card";
import AnswerSheetDesignerHub from "../AnswerSheetDesigner/AnswerSheetDesignerHub";
import ExamStructureEditor from "./ExamStructureEditor";

type Tab = "structure" | "designer";

function designerHref(opts: { examId?: number | ""; presetId?: number | null }) {
  const q = new URLSearchParams();
  if (opts.presetId != null) q.set("presetId", String(opts.presetId));
  if (opts.examId !== "" && opts.examId != null) q.set("examId", String(opts.examId));
  const search = q.toString();
  return search ? `/designer?${search}` : "/designer";
}

/**
 * Alət: İmtahan quruluşu — (1) struktur redaktoru, (2) cavab vərəqi (şablonlar və stok kartlar).
 */
export default function ExamStructurePage() {
  const [params, setParams] = useSearchParams();
  const tabParam = params.get("tab");
  const tab: Tab = tabParam === "designer" || tabParam === "sheets" ? "designer" : "structure";

  const examParam = Number(params.get("exam") || params.get("examId") || "");
  const examId = Number.isFinite(examParam) && examParam > 0 ? examParam : "";

  const setTab = (next: Tab) => {
    const q = new URLSearchParams(params);
    if (next === "designer") q.set("tab", "designer");
    else q.delete("tab");
    setParams(q, { replace: true });
  };

  return (
    <div className="page-container-wide space-y-5">
      <PageHeader
        title="İmtahan quruluşu"
        subtitle="Strukturu qurun, cavab vərəqi şablonlarını və stok kartları idarə edin."
      />

      <div className="inline-flex rounded-[12px] bg-[#e8e8ed] p-1">
        {(
          [
            { id: "structure" as const, label: "İmtahan strukturu" },
            { id: "designer" as const, label: "Cavab vərəqi" },
          ] as const
        ).map((item) => (
          <button
            key={item.id}
            type="button"
            className={`rounded-[10px] px-4 py-2 text-[14px] font-semibold transition ${
              tab === item.id ? "bg-white text-[#1d1d1f] shadow-sm" : "text-[#6e6e73]"
            }`}
            onClick={() => setTab(item.id)}
          >
            {item.label}
          </button>
        ))}
      </div>

      {tab === "structure" ? (
        <div className="space-y-4">
          <Card className="space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-base font-semibold text-[#1d1d1f]">Struktur redaktoru</h2>
              <Link
                to={designerHref({ examId })}
                className="inline-flex min-h-9 items-center rounded-[12px] px-3 text-[13px] font-semibold text-[#007aff] hover:bg-[#007aff]/10"
              >
                Kart dizaynına keç →
              </Link>
            </div>
            <ExamStructureEditor
              key={examId === "" ? "open" : examId}
              examId={examId === "" ? null : Number(examId)}
              onOpenDesigner={() => setTab("designer")}
            />
          </Card>
        </div>
      ) : (
        <AnswerSheetDesignerHub embedded />
      )}
    </div>
  );
}
