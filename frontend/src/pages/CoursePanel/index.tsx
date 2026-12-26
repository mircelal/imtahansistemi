import { useQuery } from "@tanstack/react-query";
import { useEffect, useMemo, useState } from "react";
import { useParams, useSearchParams } from "react-router-dom";
import { getCourseDashboard } from "../../api/courses";
import { getPublicSettings } from "../../api/settings";
import { useAuthStore } from "../../store/authStore";
import CourseAdminEditSheet from "./CourseAdminEditSheet";
import CourseLocationEditSheet from "./CourseLocationEditSheet";
import CoursePanelHeader from "./CoursePanelHeader";
import {
  COURSE_PANEL_MORE_TABS,
  COURSE_PANEL_TABS,
  type CoursePanelTabId,
} from "./coursePanelUtils";
import BookletTab from "./tabs/BookletTab";
import PdfBookletsTab from "./tabs/PdfBookletsTab";
import ExamSalesTab from "./tabs/ExamSalesTab";
import ExamsTab from "./tabs/ExamsTab";
import OperatorsTab, { CreateOperatorModal } from "./tabs/OperatorsTab";
import OverviewTab from "./tabs/OverviewTab";
import ResultsTab from "./tabs/ResultsTab";
import SalesTab from "./tabs/SalesTab";
import { TicketManagePanel } from "./tabs/TicketsTab";
import SheetsTab from "./tabs/SheetsTab";
import StudentsTab from "./tabs/StudentsTab";
import FinanceTab from "./tabs/FinanceTab";

export default function CoursePanelPage({ courseIdOverride }: { courseIdOverride?: number } = {}) {
  const { courseId: courseIdParam } = useParams<{ courseId: string }>();
  const courseId = courseIdOverride ?? Number(courseIdParam);
  const [params, setParams] = useSearchParams();
  const user = useAuthStore((s) => s.user);
  const isAdmin = user?.role === "admin";
  const isManager = user?.role === "manager";
  const canManageOperators = user?.role === "admin" || user?.role === "manager";
  const canWriteBooklet =
    user?.role === "admin" || user?.role === "manager" || user?.role === "operator";
  const [editOpen, setEditOpen] = useState(false);
  const [locationOpen, setLocationOpen] = useState(false);
  const [addOperatorOpen, setAddOperatorOpen] = useState(false);
  const [moreOpen, setMoreOpen] = useState(false);

  const flagQ = useQuery({
    queryKey: ["settings", "public"],
    queryFn: getPublicSettings,
    staleTime: 60_000,
  });
  const bookletSalesOn = Boolean(flagQ.data?.booklet_course_sales_enabled);
  const examSalesOn = Boolean(flagQ.data?.course_exam_b2c_sales_enabled);

  const tabParam = params.get("tab") as CoursePanelTabId | null;
  const rawTab: CoursePanelTabId =
    tabParam &&
    ([...COURSE_PANEL_TABS, ...COURSE_PANEL_MORE_TABS] as { id: string }[]).some((t) => t.id === tabParam)
      ? tabParam
      : "overview";
  const activeTab: CoursePanelTabId =
    (rawTab === "pdf-booklets" && !bookletSalesOn) || (rawTab === "exam-sales" && !examSalesOn)
      ? "overview"
      : rawTab;
  const examRaw = params.get("exam");
  const examNum = examRaw != null ? Number(examRaw) : NaN;
  const preselectExamId = Number.isFinite(examNum) ? examNum : undefined;

  useEffect(() => {
    if (!isAdmin) return;
    if (params.get("edit") === "1") setEditOpen(true);
  }, [isAdmin, params]);

  const dashboardQ = useQuery({
    queryKey: ["course-dashboard", courseId],
    queryFn: () => getCourseDashboard(courseId),
  });

  const moreTabs = useMemo(
    () =>
      COURSE_PANEL_MORE_TABS.filter((t) => {
        if (t.id === "pdf-booklets") return bookletSalesOn;
        if (t.id === "exam-sales") return examSalesOn;
        return true;
      }),
    [bookletSalesOn, examSalesOn],
  );

  const setTab = (tab: CoursePanelTabId, examId?: number) => {
    setMoreOpen(false);
    setParams((prev) => {
      const next = new URLSearchParams(prev);
      if (tab === "overview") next.delete("tab");
      else next.set("tab", tab);
      if ((tab === "sales" || tab === "tickets" || tab === "bilets") && examId != null && Number.isFinite(examId)) {
        next.set("exam", String(examId));
      } else if (tab !== "sales" && tab !== "bilets") {
        next.delete("exam");
      }
      return next;
    });
  };

  const closeEdit = () => {
    setEditOpen(false);
    setParams((prev) => {
      if (!prev.has("edit")) return prev;
      const next = new URLSearchParams(prev);
      next.delete("edit");
      return next;
    });
  };

  const dashboard = dashboardQ.data;
  const moreActive = moreTabs.some((t) => t.id === activeTab);

  if (!Number.isFinite(courseId)) {
    return <p className="page-container-wide text-[15px] text-[#6e6e73]">Yanlış kurs identifikatoru.</p>;
  }

  return (
    <div className="page-container-wide space-y-6">
      <CoursePanelHeader
        courseId={courseId}
        dashboard={dashboard}
        isLoading={dashboardQ.isLoading}
        canEdit={isAdmin}
        onEdit={() => setEditOpen(true)}
        canEditLocation={isManager}
        onEditLocation={() => setLocationOpen(true)}
        canAddOperator={canManageOperators}
        onAddOperator={() => setAddOperatorOpen(true)}
        showBackLink={isAdmin}
      />
      {isAdmin && editOpen && dashboard ? (
        <CourseAdminEditSheet courseId={courseId} dashboard={dashboard} onClose={closeEdit} />
      ) : null}
      {isManager && locationOpen && dashboard ? (
        <CourseLocationEditSheet
          courseId={courseId}
          dashboard={dashboard}
          onClose={() => setLocationOpen(false)}
        />
      ) : null}
      {canManageOperators && addOperatorOpen && dashboard ? (
        <CreateOperatorModal
          courseId={courseId}
          courseMenuPermissions={dashboard.menu_permissions ?? []}
          onClose={() => setAddOperatorOpen(false)}
          onCreated={() => setTab("operators")}
        />
      ) : null}

      <div className="relative">
        <nav aria-label="Kurs paneli" className="flex gap-1 overflow-x-auto rounded-[12px] bg-[#e8e8ed] p-1">
          {COURSE_PANEL_TABS.filter((t) => t.id !== "operators" || canManageOperators).map((t) => {
            const active = activeTab === t.id;
            return (
              <button
                key={t.id}
                type="button"
                onClick={() => setTab(t.id)}
                className={`min-h-11 min-w-0 flex-1 whitespace-nowrap rounded-[10px] px-3 py-2 text-center text-[13px] font-semibold transition ${
                  active ? "bg-white text-[#1d1d1f] shadow-sm" : "text-[#6e6e73] hover:bg-white/60"
                }`}
              >
                {t.label}
              </button>
            );
          })}
          <button
            type="button"
            onClick={() => setMoreOpen((v) => !v)}
            className={`min-h-11 whitespace-nowrap rounded-[10px] px-3 py-2 text-center text-[13px] font-semibold transition ${
              moreActive || moreOpen ? "bg-white text-[#1d1d1f] shadow-sm" : "text-[#6e6e73] hover:bg-white/60"
            }`}
          >
            Daha çox
          </button>
        </nav>
        {moreOpen ? (
          <div className="absolute right-0 z-20 mt-2 min-w-[12rem] overflow-hidden rounded-[14px] bg-white py-1 shadow-[0_8px_30px_rgb(0_0_0/0.12)] ring-1 ring-black/5">
            {moreTabs.map((t) => (
                <button
                  key={t.id}
                  type="button"
                  className="flex min-h-11 w-full items-center px-4 text-left text-[15px] text-[#1d1d1f] hover:bg-[#f2f2f7]"
                  onClick={() => setTab(t.id)}
                >
                  {t.label}
                </button>
              ))}
          </div>
        ) : null}
      </div>

      {dashboardQ.isError ? (
        <div className="rounded-[20px] bg-white px-5 py-4 text-[15px] text-[#1d1d1f] shadow-[0_1px_2px_rgb(0_0_0/0.06)]">
          Kurs məlumatı yüklənmədi.
        </div>
      ) : dashboardQ.isLoading ? (
        <p className="text-[15px] text-[#6e6e73]">Yüklənir…</p>
      ) : dashboard ? (
        <>
          {activeTab === "overview" && (
            <OverviewTab
              dashboard={dashboard}
              onGoSales={(examId) => setTab("sales", examId)}
              onGoSalesList={() => setTab("sales")}
            />
          )}
          {activeTab === "tickets" && (
            <SalesTab courseId={courseId} preselectExamId={preselectExamId} initialView="kassa" />
          )}
          {activeTab === "bilets" && (
            <TicketManagePanel
              courseId={courseId}
              canWrite={canWriteBooklet}
              highlightExamId={preselectExamId}
            />
          )}
          {activeTab === "sales" && (
            <SalesTab courseId={courseId} preselectExamId={preselectExamId} initialView="siyahi" />
          )}
          {activeTab === "exams" && (
            <ExamsTab
              courseId={courseId}
              ownExams={dashboard.exams_own}
              platformExamsFallback={dashboard.exams_platform_open}
              canCreateOwnExams={dashboard.can_create_own_exams !== false}
              canCheckAnswers={dashboard.can_check_answers !== false}
              onGoTickets={(examId) => setTab("sales", examId)}
            />
          )}
          {activeTab === "booklet" && (
            <BookletTab
              courseId={courseId}
              bookletMode={
                dashboard.booklet_mode === "both"
                  ? "both"
                  : dashboard.booklet_mode === "named"
                    ? "named"
                    : "anonymous"
              }
              bookletUnitPrice={Number(dashboard.booklet_unit_price ?? 0)}
              canWrite={canWriteBooklet}
            />
          )}
          {activeTab === "pdf-booklets" && <PdfBookletsTab courseId={courseId} />}
          {activeTab === "exam-sales" && <ExamSalesTab courseId={courseId} />}
          {activeTab === "finance" && <FinanceTab courseId={courseId} dashboard={dashboard} />}
          {activeTab === "students" && <StudentsTab />}
          {activeTab === "results" && <ResultsTab courseId={courseId} />}
          {activeTab === "sheets" && (
            <SheetsTab courseId={courseId} canDesignSheets={dashboard.can_design_sheets !== false} />
          )}
          {activeTab === "operators" && (
            <OperatorsTab
              courseId={courseId}
              canManage={canManageOperators}
              courseMenuPermissions={dashboard.menu_permissions ?? []}
            />
          )}
        </>
      ) : null}
    </div>
  );
}
