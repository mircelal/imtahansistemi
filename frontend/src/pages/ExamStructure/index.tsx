import { useQuery } from "@tanstack/react-query";
import { Link, useSearchParams } from "react-router-dom";
import { listCourses } from "../../api/courses";
import CourseExamsPanel from "../../components/CourseExamsPanel";
import { isCourseStaffRole } from "../../components/layout/courseMenu";
import PageHeader from "../../components/ui/PageHeader";
import Card from "../../components/ui/Card";
import { useAuthStore } from "../../store/authStore";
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
  const isCourse = isCourseStaffRole(useAuthStore((s) => s.user?.role));
  const coursesQ = useQuery({ queryKey: ["courses"], queryFn: listCourses, enabled: isCourse });
  const myCourse = isCourse
    ? (coursesQ.data ?? []).find((c) => c.menu_permissions?.includes("exam_structure"))
    : undefined;
  const canDesign = !isCourse || Boolean(myCourse?.menu_permissions?.includes("answer_sheet"));
  const tabParam = params.get("tab");
  const tab: Tab = canDesign && (tabParam === "designer" || tabParam === "sheets") ? "designer" : "structure";

  const examParam = Number(params.get("exam") || params.get("examId") || "");
  const examId = !isCourse && Number.isFinite(examParam) && examParam > 0 ? examParam : "";

  const setTab = (next: Tab) => {
    const q = new URLSearchParams(params);
    if (next === "designer") q.set("tab", "designer");
    else q.delete("tab");
    setParams(q, { replace: true });
  };

  return (
    <div className="page-container-wide space-y-5">
      <PageHeader
        title="Cavab kağızı quruluşu"
        subtitle={
          isCourse
            ? "İmtahanlarınız üçün cavab kartı götürün və ya öz imtahanınızı yaradın."
            : "Formatı seçin, cavab vərəqi şablonlarını və stok kartları idarə edin."
        }
      />

      {canDesign ? (
      <div className="inline-flex rounded-[12px] bg-[#e8e8ed] p-1">
        {(
          [
            { id: "structure" as const, label: "Quruluş" },
            { id: "designer" as const, label: "Cavab vərəqi" },
          ] as const
        ).map((item) => (
          <button
            key={item.id}
            type="button"
            className={`rounded-[10px] px-3 py-2 text-[14px] font-semibold transition ${
              tab === item.id ? "bg-white text-[#1d1d1f] shadow-sm" : "text-[#6e6e73] hover:bg-white/60"
            }`}
            onClick={() => setTab(item.id)}
          >
            {item.label}
          </button>
        ))}
      </div>
      ) : null}

      {tab === "structure" && isCourse ? (
        <div className="space-y-6">
          <CourseExamsPanel />
          {myCourse ? (
            <Card className="space-y-3">
              <ExamStructureEditor course={{ id: myCourse.id, canDesign }} />
            </Card>
          ) : null}
        </div>
      ) : tab === "structure" ? (
        <div className="space-y-4">
          <Card className="space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-3">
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
