import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Navigate, Route, Routes, useLocation } from "react-router-dom";
import { me } from "../../api/auth";
import { getPublicSettings } from "../../api/settings";
import CourseMenuRoute, { ExamWizardMenuRoute } from "../CourseMenuRoute";
import AdminRoute from "../AdminRoute";
import CourseStaffRoute from "../CourseStaffRoute";
import StaffRoute from "../StaffRoute";
import StudentRoute from "../StudentRoute";
import TeacherRoute from "../TeacherRoute";
import { SIDEBAR_STORAGE_KEY } from "../../design/tokens";
import { useAuthStore } from "../../store/authStore";
import LoginPage from "../../pages/Login";
import DashboardPage from "../../pages/Dashboard";
import CoursesPage from "../../pages/Courses";
import CourseCreatePage from "../../pages/Courses/CourseCreatePage";
import CoursePanelPage from "../../pages/CoursePanel";
import ManagerOperatorsPage from "../../pages/CoursePanel/ManagerOperatorsPage";
import ExamsPage from "../../pages/Exams";
import ExamDashboardPage from "../../pages/ExamDashboard";
import OnlineExamAttemptsPage from "../../pages/OnlineExamAttempts";
import StudentsPage from "../../pages/Students";
import AnswerSheetDesignerPage from "../../pages/AnswerSheetDesigner";
import ExamStructurePage from "../../pages/ExamStructure";
import QuestionBookletsPage from "../../pages/QuestionBooklets";
import SalesToolPage from "../../pages/SalesTool";
import ScanPanelPage from "../../pages/ScanPanel";
import AnswerEditsPage from "../../pages/AnswerEdits";
import TicketCheckPage from "../../pages/TicketCheck";
import ReportsPage from "../../pages/Reports";
import QuestionBankPage from "../../pages/QuestionBank";
import QuestionFormPage from "../../pages/QuestionBank/QuestionFormPage";
import ExamScoringProfilesPage from "../../pages/ExamScoringProfiles";
import AdminUsersPage from "../../pages/AdminUsers";
import AdminSettingsPage from "../../pages/AdminSettings";
import AdminTicketSalesPage from "../../pages/AdminTicketSales";
import AdminFinancePage from "../../pages/AdminFinance";
import AdminContentPage from "../../pages/AdminContent";
import AdminNotificationsPage from "../../pages/AdminNotifications";
import StudentExamDetailPage from "../../pages/Student/StudentExamDetailPage";
import StudentAttemptReviewPage from "../../pages/Student/StudentAttemptReviewPage";
import StudentBonusesPage from "../../pages/Student/StudentBonusesPage";
import AdminBonusesPage from "../../pages/AdminBonuses";
import SystemBrainPage from "../../pages/SystemBrain";
import HowItWorksPage from "../../pages/HowItWorks";
import CertificatesPage from "../../pages/Certificates";
import StudentCertificatesPage from "../../pages/Student/StudentCertificatesPage";
import StudentCourseExamsPage from "../../pages/Student/StudentCourseExamsPage";
import StudentCabinetChrome from "./StudentCabinetChrome";
import StudentCabinetHome from "../../pages/Student/cabinet/StudentCabinetHome";
import StudentMapPage from "../../pages/Student/cabinet/StudentMapPage";
import StudentOnlineExamPage from "../../pages/Student/cabinet/StudentOnlineExamPage";
import StudentCabinetProfile from "../../pages/Student/cabinet/StudentCabinetProfile";
import {
  StudentAboutPage,
  StudentExamBuyPage,
  StudentExamsPage,
  StudentFeedPage,
  StudentNotesPage,
  StudentOnlinePage,
  StudentResultsPage,
  StudentSelfCheckPage,
  StudentTicketsPage,
} from "../../pages/Student/cabinet/StudentCabinetPages";
import ExamTopicsPage from "../../pages/ExamTopics";
import StudentExamTopicsPage from "../../pages/ExamTopics/StudentExamTopicsPage";
import CertificateVerifyPage from "../../pages/CertificateVerify";
import TeacherGradingQueuePage from "../../pages/TeacherGrading/QueuePage";
import OpenQuestionsPage from "../../pages/OpenQuestions";
import TeacherGradingExamPage from "../../pages/TeacherGrading/ExamPage";
import TeacherGradingItemPage from "../../pages/TeacherGrading/ItemPage";
import AdmitTicketPage from "../../pages/AdmitTicket";
import BookletResultPage from "../../pages/BookletResult";
import PublicTicketCheckoutPage from "../../pages/PublicTicketCheckout";
import MockPaymentPage from "../../pages/MockPayment";
import PaymentReturnPage from "../../pages/PaymentReturn";
import CorporateSitePage from "../../pages/CorporateSite";
import PrivacyPage from "../../pages/Privacy";
import AuthBootScreen from "../AuthBootScreen";
import MobileHeader from "./MobileHeader";
import Sidebar from "./Sidebar";
import VoiceAssistantWidget from "../VoiceAssistantWidget";

function isPublicPath(pathname: string): boolean {
  return (
    pathname.startsWith("/biletle/") ||
    pathname.startsWith("/bilet/") ||
    pathname.startsWith("/neticem/") ||
    pathname.startsWith("/verify/") ||
    pathname.startsWith("/payments/mock/") ||
    pathname.startsWith("/payments/return")
  );
}

export default function AppShell() {
  const token = useAuthStore((s) => s.token);
  const user = useAuthStore((s) => s.user);
  const setUser = useAuthStore((s) => s.setUser);
  const logout = useAuthStore((s) => s.logout);
  const [menuOpen, setMenuOpen] = useState(false);
  const [collapsed, setCollapsed] = useState(() => localStorage.getItem(SIDEBAR_STORAGE_KEY) === "1");

  const brandingQuery = useQuery({
    queryKey: ["settings", "public"],
    queryFn: getPublicSettings,
    staleTime: 60_000
  });
  const systemName = brandingQuery.data?.system_name ?? "OMR imtahan sistemi";
  const hasLogo = brandingQuery.data?.has_logo ?? false;
  const logoVersion = brandingQuery.dataUpdatedAt ?? 0;
  const bookletCourseSalesEnabled = Boolean(brandingQuery.data?.booklet_course_sales_enabled);
  const courseExamB2cSalesEnabled = Boolean(brandingQuery.data?.course_exam_b2c_sales_enabled);

  useEffect(() => {
    if (!token || user) return;
    me()
      .then((u) => setUser(u))
      .catch(() => logout());
  }, [token, user, setUser, logout]);

  const toggleCollapsed = () => {
    setCollapsed((c) => {
      const next = !c;
      localStorage.setItem(SIDEBAR_STORAGE_KEY, next ? "1" : "0");
      return next;
    });
  };

  const sidebarWidthPx = collapsed ? 80 : 264;
  const authBooting = Boolean(token && !user);
  const location = useLocation();
  const isDesignerRoute = location.pathname.startsWith("/designer");
  const isWizardRoute = /\/exams\/yarat\/?$/.test(location.pathname);
  const isBrainRoute = location.pathname === "/beyin";
  const isEmbeddedPreview = new URLSearchParams(location.search).get("embed") === "1";
  const isStudent = user?.role === "student";
  const lockMainScroll = isDesignerRoute;

  useEffect(() => {
    if (!isWizardRoute) return;
    const html = document.documentElement;
    const prevHtml = html.style.overflow;
    const prevBody = document.body.style.overflow;
    html.style.overflow = "hidden";
    document.body.style.overflow = "hidden";
    return () => {
      html.style.overflow = prevHtml;
      document.body.style.overflow = prevBody;
    };
  }, [isWizardRoute]);
  const publicCheckout = isPublicPath(location.pathname);

  const handleLogout = () => {
    logout();
    setMenuOpen(false);
  };

  if (publicCheckout) {
    return (
      <Routes>
        <Route path="/biletle/:ticketId" element={<PublicTicketCheckoutPage />} />
        <Route path="/bilet/:token" element={<AdmitTicketPage />} />
        <Route path="/neticem/:token" element={<BookletResultPage />} />
        <Route path="/verify/:token" element={<CertificateVerifyPage />} />
        <Route path="/payments/mock/:publicId" element={<MockPaymentPage />} />
        <Route path="/payments/return" element={<PaymentReturnPage />} />
      </Routes>
    );
  }

  if (!token) {
    return (
      <Routes>
        <Route path="/" element={<CorporateSitePage />} />
        <Route path="/gizlilik" element={<PrivacyPage />} />
        <Route path="/neticeler" element={<Navigate to="/#neticeler" replace />} />
        <Route path="/login" element={<LoginPage />} />
        <Route path="/bilet/:token" element={<AdmitTicketPage />} />
        <Route path="/neticem/:token" element={<BookletResultPage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    );
  }

  return (
    <div
      className={`flex bg-surface print:h-auto print:max-h-none print:overflow-visible ${
        isStudent
          ? "h-dvh max-h-dvh flex-col overflow-hidden"
          : isWizardRoute
            ? "h-dvh max-h-dvh flex-col overflow-hidden md:flex-row"
            : "min-h-screen flex-col md:h-screen md:max-h-screen md:flex-row md:overflow-hidden"
      }`}
    >
      {!isEmbeddedPreview && isStudent ? (
        <StudentCabinetChrome
          open={menuOpen}
          onOpen={() => setMenuOpen(true)}
          onClose={() => setMenuOpen(false)}
          onLogout={handleLogout}
        />
      ) : null}

      {!isEmbeddedPreview && !isStudent ? (
        <>
          <MobileHeader
            systemName={systemName}
            hasLogo={hasLogo}
            logoVersion={logoVersion}
            menuOpen={menuOpen}
            onToggleMenu={() => setMenuOpen((o) => !o)}
            user={user}
          />

          {menuOpen ? (
            <div
              className="fixed inset-0 z-40 bg-black/25 backdrop-blur-[2px] md:hidden"
              aria-hidden
              onClick={() => setMenuOpen(false)}
            />
          ) : null}

          <Sidebar
            collapsed={collapsed}
            onToggleCollapsed={toggleCollapsed}
            onNavClick={() => setMenuOpen(false)}
            systemName={systemName}
            hasLogo={hasLogo}
            logoVersion={logoVersion}
            user={user}
            onLogout={handleLogout}
            sidebarWidthPx={sidebarWidthPx}
            menuOpen={menuOpen}
            bookletCourseSalesEnabled={bookletCourseSalesEnabled}
            courseExamB2cSalesEnabled={courseExamB2cSalesEnabled}
          />
        </>
      ) : null}

      <main
        className={`app-main flex min-h-0 min-w-0 flex-1 flex-col ${
          isStudent
            ? "overflow-y-auto bg-[#f4f7f6] pb-16"
            : isDesignerRoute
            ? "overflow-hidden p-0"
            : isBrainRoute
              ? "overflow-hidden p-3 sm:p-6 lg:px-8"
              : isWizardRoute
                ? "overflow-y-auto p-3 sm:p-5 lg:px-8 lg:py-5 print:overflow-visible print:bg-white print:p-4"
                : "overflow-y-auto p-4 sm:p-6 lg:p-8 xl:px-10 print:overflow-visible print:bg-white print:p-4"
        }`}
      >
        {authBooting ? (
          <AuthBootScreen />
        ) : (
        <div className={lockMainScroll ? "flex min-h-0 flex-1 flex-col overflow-hidden" : "contents"}>
        <Routes>
          <Route path="/" element={isStudent ? <StudentCabinetHome /> : <DashboardPage />} />
          <Route path="/imtahanlar" element={<StudentRoute><StudentExamsPage /></StudentRoute>} />
          <Route path="/imtahanlar/:id" element={<StudentRoute><StudentExamBuyPage /></StudentRoute>} />
          <Route path="/xerite" element={<StudentRoute><StudentMapPage /></StudentRoute>} />
          <Route path="/onlayn" element={<StudentRoute><StudentOnlinePage /></StudentRoute>} />
          <Route path="/onlayn/:examId" element={<StudentRoute><StudentOnlineExamPage /></StudentRoute>} />
          <Route path="/biletlerim" element={<StudentRoute><StudentTicketsPage /></StudentRoute>} />
          <Route path="/neticelerim" element={<StudentRoute><StudentResultsPage /></StudentRoute>} />
          <Route path="/bildirisler" element={<StudentRoute><StudentNotesPage /></StudentRoute>} />
          <Route path="/elan/:id" element={<StudentRoute><StudentFeedPage /></StudentRoute>} />
          <Route path="/haqqinda" element={<StudentRoute><StudentAboutPage /></StudentRoute>} />
          <Route path="/neticem/:token" element={<BookletResultPage />} />
          <Route path="/beyin" element={<SystemBrainPage />} />
          <Route path="/beledci" element={<HowItWorksPage />} />
          <Route
            path="/yoxlama"
            element={
              isStudent ? (
                <StudentRoute><StudentSelfCheckPage /></StudentRoute>
              ) : (
                <TeacherRoute>
                  <CourseMenuRoute menuKey="essay_grading"><OpenQuestionsPage /></CourseMenuRoute>
                </TeacherRoute>
              )
            }
          />
          <Route
            path="/yoxlama/yekun"
            element={
              <TeacherRoute>
                <CourseMenuRoute menuKey="essay_grading"><TeacherGradingQueuePage done /></CourseMenuRoute>
              </TeacherRoute>
            }
          />
          <Route
            path="/yoxlama/:examId"
            element={
              <TeacherRoute>
                <CourseMenuRoute menuKey="essay_grading"><TeacherGradingExamPage /></CourseMenuRoute>
              </TeacherRoute>
            }
          />
          <Route
            path="/yoxlama/:examId/cavab/:itemId"
            element={
              <TeacherRoute>
                <CourseMenuRoute menuKey="essay_grading"><TeacherGradingItemPage /></CourseMenuRoute>
              </TeacherRoute>
            }
          />
          <Route
            path="/profil"
            element={
              <StudentRoute>
                <StudentCabinetProfile />
              </StudentRoute>
            }
          />
          <Route
            path="/profil/imtahan/:examId"
            element={
              <StudentRoute>
                <StudentExamDetailPage />
              </StudentRoute>
            }
          />
          <Route
            path="/profil/imtahan/:examId/cehd/:scanResultId"
            element={
              <StudentRoute>
                <StudentAttemptReviewPage />
              </StudentRoute>
            }
          />
          <Route
            path="/bonuslar"
            element={
              <StudentRoute>
                <StudentBonusesPage />
              </StudentRoute>
            }
          />
          <Route
            path="/sertifikatlar"
            element={
              <StudentRoute>
                <StudentCertificatesPage />
              </StudentRoute>
            }
          />
          <Route
            path="/movzular"
            element={
              <StudentRoute>
                <StudentExamTopicsPage />
              </StudentRoute>
            }
          />
          <Route
            path="/kurs-imtahanlari"
            element={
              <StudentRoute>
                <StudentCourseExamsPage />
              </StudentRoute>
            }
          />
          <Route path="/login" element={<Navigate to="/" replace />} />
          <Route
            path="/courses"
            element={
              <CourseStaffRoute>
                <CourseMenuRoute menuKey="courses"><CoursesPage /></CourseMenuRoute>
              </CourseStaffRoute>
            }
          />
          <Route
            path="/courses/new"
            element={
              <AdminRoute>
                <CourseCreatePage />
              </AdminRoute>
            }
          />
          <Route
            path="/courses/:courseId"
            element={
              <CourseStaffRoute>
                <CourseMenuRoute menuKey="courses"><CoursePanelPage /></CourseMenuRoute>
              </CourseStaffRoute>
            }
          />
          <Route
            path="/operators"
            element={
              <CourseStaffRoute>
                <ManagerOperatorsPage />
              </CourseStaffRoute>
            }
          />
          <Route
            path="/students"
            element={
              <CourseStaffRoute>
                <CourseMenuRoute menuKey="students"><StudentsPage /></CourseMenuRoute>
              </CourseStaffRoute>
            }
          />
          <Route
            path="/exams"
            element={
              <StaffRoute>
                <CourseMenuRoute menuKey="answers"><ExamsPage /></CourseMenuRoute>
              </StaffRoute>
            }
          />
          <Route
            path="/exams/yarat"
            element={
              <StaffRoute>
                <ExamWizardMenuRoute><ExamsPage /></ExamWizardMenuRoute>
              </StaffRoute>
            }
          />
          <Route
            path="/exams/:examId/dashboard"
            element={
              <StaffRoute>
                <ExamDashboardPage />
              </StaffRoute>
            }
          />
          <Route
            path="/exams/:examId/online"
            element={
              <StaffRoute>
                <OnlineExamAttemptsPage />
              </StaffRoute>
            }
          />
          <Route
            path="/question-bank"
            element={
              <CourseMenuRoute menuKey="question_bank">
                <QuestionBankPage />
              </CourseMenuRoute>
            }
          />
          <Route
            path="/question-bank/new"
            element={
              <CourseMenuRoute menuKey="question_bank">
                <QuestionFormPage />
              </CourseMenuRoute>
            }
          />
          <Route
            path="/question-bank/:bankId"
            element={
              <CourseMenuRoute menuKey="question_bank">
                <QuestionFormPage />
              </CourseMenuRoute>
            }
          />
          <Route
            path="/scoring-profiles"
            element={
              <CourseMenuRoute menuKey="scoring">
                <ExamScoringProfilesPage />
              </CourseMenuRoute>
            }
          />
          <Route
            path="/designer"
            element={
              <CourseStaffRoute>
                <CourseMenuRoute menuKey="answer_sheet"><AnswerSheetDesignerPage /></CourseMenuRoute>
              </CourseStaffRoute>
            }
          />
          <Route path="/answer-sheet-presets" element={<Navigate to="/designer" replace />} />
          <Route
            path="/exam-structure"
            element={
              <StaffRoute>
                <CourseMenuRoute menuKey="exam_structure"><ExamStructurePage /></CourseMenuRoute>
              </StaffRoute>
            }
          />
          <Route
            path="/question-booklets"
            element={
              <StaffRoute>
                <CourseMenuRoute menuKey="question_booklets"><QuestionBookletsPage /></CourseMenuRoute>
              </StaffRoute>
            }
          />
          <Route
            path="/sales-tools"
            element={
              <StaffRoute>
                <CourseMenuRoute menuKey="sales"><SalesToolPage /></CourseMenuRoute>
              </StaffRoute>
            }
          />
          <Route
            path="/exam-topics"
            element={
              <CourseStaffRoute>
                <ExamTopicsPage />
              </CourseStaffRoute>
            }
          />
          <Route
            path="/scan"
            element={
              <CourseStaffRoute>
                <CourseMenuRoute menuKey="scan"><ScanPanelPage /></CourseMenuRoute>
              </CourseStaffRoute>
            }
          />
          <Route
            path="/cavab-redakte"
            element={
              <CourseStaffRoute>
                <CourseMenuRoute menuKey="scan"><AnswerEditsPage /></CourseMenuRoute>
              </CourseStaffRoute>
            }
          />
          <Route
            path="/bilet-yoxla"
            element={
              <CourseStaffRoute>
                <CourseMenuRoute menuKey="ticket_check"><TicketCheckPage /></CourseMenuRoute>
              </CourseStaffRoute>
            }
          />
          <Route
            path="/reports"
            element={
              <StaffRoute>
                <CourseMenuRoute menuKey="reports"><ReportsPage /></CourseMenuRoute>
              </StaffRoute>
            }
          />
          <Route
            path="/admin/users"
            element={
              <AdminRoute>
                <AdminUsersPage />
              </AdminRoute>
            }
          />
          <Route
            path="/admin/content"
            element={
              <AdminRoute>
                <AdminContentPage />
              </AdminRoute>
            }
          />
          <Route
            path="/admin/notifications"
            element={
              <AdminRoute>
                <AdminNotificationsPage />
              </AdminRoute>
            }
          />
          <Route
            path="/admin/bonuses"
            element={
              <AdminRoute>
                <AdminBonusesPage />
              </AdminRoute>
            }
          />
          <Route
            path="/certificates"
            element={
              <CourseStaffRoute>
                <CourseMenuRoute menuKey="certificates"><CertificatesPage /></CourseMenuRoute>
              </CourseStaffRoute>
            }
          />
          <Route
            path="/admin/finance"
            element={
              <AdminRoute>
                <AdminFinancePage />
              </AdminRoute>
            }
          />
          <Route
            path="/admin/ticket-sales"
            element={
              <AdminRoute>
                <AdminTicketSalesPage />
              </AdminRoute>
            }
          />
          <Route
            path="/admin/booklet-sales"
            element={
              <AdminRoute>
                <Navigate to="/sales-tools?tab=pdf" replace />
              </AdminRoute>
            }
          />
          <Route
            path="/admin/exam-sales"
            element={
              <AdminRoute>
                <Navigate to="/sales-tools?tab=b2c" replace />
              </AdminRoute>
            }
          />
          <Route
            path="/admin/settings"
            element={
              <AdminRoute>
                <AdminSettingsPage />
              </AdminRoute>
            }
          />
        </Routes>
        </div>
        )}
      </main>
      {!isEmbeddedPreview && !isStudent ? <VoiceAssistantWidget /> : null}
    </div>
  );
}
