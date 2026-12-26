import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link, useSearchParams } from "react-router-dom";
import {
  getOpenQuestionAccess,
  getOpenQuestionDashboard,
  listEssayOperators,
  listMarkers,
  listOpenQuestionCourseExams,
  listOpenQuestionCourses,
  type EssayOperator,
  type MarkerProfile,
  type OpenQuestionCourseExam,
} from "../../api/openQuestions";
import Badge from "../../components/ui/Badge";
import Button from "../../components/ui/Button";
import Card from "../../components/ui/Card";
import PageHeader from "../../components/ui/PageHeader";
import { useAuthStore } from "../../store/authStore";
import TeacherGradingQueuePage from "../TeacherGrading/QueuePage";
import AiEvaluationTab from "./AiEvaluationTab";
import AssignGradingModal from "./AssignGradingModal";
import CentralApprovalTab from "./CentralApprovalTab";
import FinanceReportsTab from "./FinanceReportsTab";
import MarkerCabinetPage from "./MarkerCabinetPage";
import MarkerModal from "./MarkerModal";
import OperatorModal from "./OperatorModal";
import TasksDistributionTab from "./TasksDistributionTab";

type TabId =
  | "dashboard"
  | "courses"
  | "tasks"
  | "ai"
  | "approvals"
  | "finance"
  | "markers"
  | "operators"
  | "cabinet"
  | "queue";

function modeLabel(mode: string) {
  if (mode === "ai") return { text: "Süni intellekt", variant: "success" as const };
  if (mode === "marker") return { text: "Müəllimlər", variant: "info" as const };
  if (mode === "mixed") return { text: "Qarışıq (AI + Müəllim)", variant: "warning" as const };
  return { text: "Təyin edilməyib", variant: "neutral" as const };
}

function money(n: number) {
  return `${Number(n || 0).toFixed(2)} ₼`;
}

export default function OpenQuestionsPage() {
  const user = useAuthStore((s) => s.user);
  const [params, setParams] = useSearchParams();
  const [selectedCourseId, setSelectedCourseId] = useState<number | null>(null);
  const [assignExam, setAssignExam] = useState<OpenQuestionCourseExam | null>(null);
  const [markerModalOpen, setMarkerModalOpen] = useState(false);
  const [editingMarker, setEditingMarker] = useState<MarkerProfile | null>(null);
  const [operatorModalOpen, setOperatorModalOpen] = useState(false);
  const [editingOperator, setEditingOperator] = useState<EssayOperator | null>(null);

  const accessQ = useQuery({
    queryKey: ["open-q-access", user?.id],
    queryFn: getOpenQuestionAccess,
    enabled: Boolean(user),
    staleTime: 60_000,
  });

  const access = accessQ.data;
  const isHubUser = Boolean(access && (access.is_admin || access.is_manager || access.is_operator));

  const tabs: { id: TabId; label: string }[] = [
    { id: "dashboard", label: "İdarəetmə paneli" },
    ...(access?.can_view_courses ? [{ id: "courses" as const, label: "Kurslar və imtahanlar" }] : []),
    ...(access?.can_assign_tasks ? [{ id: "tasks" as const, label: "İş bölgüsü" }] : []),
    { id: "ai", label: "Süni intellekt" },
    ...(access?.can_approve_results ? [{ id: "approvals" as const, label: "Mərkəzi təsdiq" }] : []),
    ...(access?.can_view_finance || access?.can_pay_markers
      ? [{ id: "finance" as const, label: "Maliyyə və ödənişlər" }]
      : []),
    ...(access?.is_admin || access?.is_manager || access?.can_manage_markers || access?.can_assign_tasks
      ? [{ id: "markers" as const, label: "Marker müəllimlər" }]
      : []),
    ...(access?.is_admin ? [{ id: "operators" as const, label: "Operatorlar" }] : []),
    ...(access?.is_marker || access?.is_admin
      ? [{ id: "cabinet" as const, label: "Marker kabineti" }]
      : []),
    { id: "queue", label: "Yoxlama növbəsi" },
  ];

  const rawTab = params.get("tab") as TabId | null;
  const activeTab: TabId = rawTab && tabs.some((t) => t.id === rawTab) ? rawTab : "dashboard";

  const setTab = (next: TabId) => {
    const p = new URLSearchParams(params);
    p.delete("taskId");
    if (next === "dashboard") p.delete("tab");
    else p.set("tab", next);
    setParams(p, { replace: true });
  };

  const dashQ = useQuery({
    queryKey: ["open-q-dashboard"],
    queryFn: getOpenQuestionDashboard,
    enabled: isHubUser && activeTab === "dashboard",
  });

  const coursesQ = useQuery({
    queryKey: ["open-q-courses"],
    queryFn: listOpenQuestionCourses,
    enabled: isHubUser && Boolean(access?.can_view_courses) && activeTab === "courses",
  });

  useEffect(() => {
    if (selectedCourseId != null) return;
    const first = coursesQ.data?.[0];
    if (first) setSelectedCourseId(first.course_id);
  }, [coursesQ.data, selectedCourseId]);

  const courseExamsQ = useQuery({
    queryKey: ["open-q-course-exams", selectedCourseId],
    queryFn: () => listOpenQuestionCourseExams(selectedCourseId!),
    enabled: isHubUser && activeTab === "courses" && selectedCourseId != null,
  });

  const markersQ = useQuery({
    queryKey: ["open-q-markers"],
    queryFn: listMarkers,
    enabled:
      isHubUser &&
      Boolean(access?.is_admin || access?.is_manager || access?.can_manage_markers || access?.can_assign_tasks) &&
      (activeTab === "markers" || activeTab === "courses" || activeTab === "tasks" || activeTab === "approvals"),
  });

  const operatorsQ = useQuery({
    queryKey: ["open-q-operators"],
    queryFn: listEssayOperators,
    enabled: Boolean(access?.is_admin) && activeTab === "operators",
  });

  if (accessQ.isLoading) {
    return <p className="page-container-wide text-sm text-slate-500">Yüklənir…</p>;
  }

  // Müəllimlər (markerlər) öz şəxsi kabinetini və anonim yoxlama ekranını görür
  if (!isHubUser) {
    return <MarkerCabinetPage />;
  }

  const dash = dashQ.data;
  const totalGradedBySource = (dash?.ai_graded_count ?? 0) + (dash?.marker_graded_count ?? 0);
  const aiPct = totalGradedBySource > 0 ? Math.round(((dash?.ai_graded_count ?? 0) * 100) / totalGradedBySource) : 0;
  const markerPct = totalGradedBySource > 0 ? 100 - aiPct : 0;

  return (
    <div className="page-container-wide space-y-5">
      <PageHeader
        title="Açıq sualların yoxlanması"
        subtitle="Kurs imtahanlarına AI və ya marker müəllim təyini, marker tarif/balansları və operator nəzarəti."
        action={
          activeTab === "markers" && (access?.is_admin || access?.can_manage_markers) ? (
            <Button
              type="button"
              onClick={() => {
                setEditingMarker(null);
                setMarkerModalOpen(true);
              }}
            >
              + Marker profili yarat
            </Button>
          ) : activeTab === "operators" && access?.is_admin ? (
            <Button
              type="button"
              onClick={() => {
                setEditingOperator(null);
                setOperatorModalOpen(true);
              }}
            >
              + Operator yarat
            </Button>
          ) : null
        }
      />

      <nav
        aria-label="Açıq suallar bölmələri"
        className="flex flex-wrap gap-1 rounded-[14px] bg-[#e8e8ed] p-1"
      >
        {tabs.map((t) => (
          <button
            key={t.id}
            type="button"
            onClick={() => setTab(t.id)}
            className={`min-h-10 flex-1 whitespace-nowrap rounded-[10px] px-3.5 py-2 text-[14px] font-semibold transition ${
              activeTab === t.id
                ? "bg-white text-[#1d1d1f] shadow-sm"
                : "text-[#6e6e73] hover:bg-white/60 hover:text-[#1d1d1f]"
            }`}
          >
            {t.label}
          </button>
        ))}
      </nav>

      {/* TAB 1: İDARƏETMƏ PANELİ */}
      {activeTab === "dashboard" ? (
        <div className="space-y-5">
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <Card className="space-y-1">
              <p className="text-xs font-medium text-slate-500">Ümumi açıq cavab</p>
              <p className="text-3xl font-bold tabular-nums text-slate-900">
                {dash?.total_questions ?? 0}
              </p>
              <p className="text-xs text-slate-500">
                {dash?.exams_with_open_questions ?? 0} imtahanda
              </p>
            </Card>
            <Card className="space-y-1">
              <p className="text-xs font-medium text-slate-500">Yoxlanılır / Gözləyir</p>
              <p className="text-3xl font-bold tabular-nums text-[#007aff]">
                {dash?.in_progress_questions ?? 0}
              </p>
              <p className="text-xs text-slate-500">Qiymətləndirmə gözləyir</p>
            </Card>
            <Card className="space-y-1">
              <p className="text-xs font-medium text-slate-500">Təsdiq gözləyir</p>
              <p className="text-3xl font-bold tabular-nums text-amber-600">
                {dash?.awaiting_approval_questions ?? 0}
              </p>
              <p className="text-xs text-slate-500">Yoxlanılıb, göndərilməyib</p>
            </Card>
            <Card className="space-y-1">
              <p className="text-xs font-medium text-slate-500">Tamamlanıb</p>
              <p className="text-3xl font-bold tabular-nums text-emerald-600">
                {dash?.completed_questions ?? 0}
              </p>
              <p className="text-xs text-slate-500">Nəticəyə ötürülüb</p>
            </Card>
          </div>

          <div className="grid gap-4 lg:grid-cols-2">
            <Card className="space-y-3">
              <h3 className="text-sm font-semibold text-slate-900">Yoxlama üsullarına görə pay</h3>
              <div>
                <div className="flex justify-between text-xs text-slate-700">
                  <span>Süni intellekt ({dash?.ai_graded_count ?? 0})</span>
                  <span className="font-semibold">{aiPct}%</span>
                </div>
                <div className="mt-1 h-2 overflow-hidden rounded-full bg-slate-100">
                  <div className="h-full rounded-full bg-emerald-500" style={{ width: `${aiPct}%` }} />
                </div>
              </div>
              <div>
                <div className="flex justify-between text-xs text-slate-700">
                  <span>Marker müəllimlər ({dash?.marker_graded_count ?? 0})</span>
                  <span className="font-semibold">{markerPct}%</span>
                </div>
                <div className="mt-1 h-2 overflow-hidden rounded-full bg-slate-100">
                  <div className="h-full rounded-full bg-[#007aff]" style={{ width: `${markerPct}%` }} />
                </div>
              </div>
            </Card>

            <Card className="grid grid-cols-2 gap-3 sm:grid-cols-3">
              <div>
                <p className="text-xs text-slate-500">Aktiv markerlər</p>
                <p className="mt-1 text-2xl font-bold tabular-nums text-slate-900">
                  {dash?.active_markers_count ?? 0}
                </p>
              </div>
              <div>
                <p className="text-xs text-slate-500">Aktiv operatorlar</p>
                <p className="mt-1 text-2xl font-bold tabular-nums text-slate-900">
                  {dash?.active_operators_count ?? 0}
                </p>
              </div>
              <div>
                <p className="text-xs text-slate-500">Təsdiqli ödənilməmiş</p>
                <p className="mt-1 text-2xl font-bold tabular-nums text-emerald-700">
                  {money(dash?.approved_unpaid_azn ?? 0)}
                </p>
              </div>
            </Card>
          </div>

          <Card className="space-y-3">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-semibold text-slate-900">Son açıq suallı imtahanlar</h3>
              <button
                type="button"
                onClick={() => setTab("courses")}
                className="text-xs font-semibold text-[#007aff] hover:underline"
              >
                Bütün kurslara keç →
              </button>
            </div>
            {(dash?.recent_exams.length ?? 0) === 0 ? (
              <p className="text-sm text-slate-500">Hələ açıq suallı imtahan yoxdur.</p>
            ) : (
              <div className="divide-y divide-slate-100">
                {dash?.recent_exams.map((ex) => (
                  <div key={ex.exam_id} className="flex flex-wrap items-center justify-between gap-2 py-2.5 text-sm">
                    <div>
                      <p className="font-medium text-slate-900">{ex.exam_title}</p>
                      <p className="text-xs text-slate-500">
                        {ex.course_name} · {ex.graded}/{ex.total} yoxlanılıb
                      </p>
                    </div>
                    <Link
                      to={`/yoxlama/${ex.exam_id}`}
                      className="rounded-lg border border-slate-200 px-3 py-1 text-xs font-semibold text-slate-800 hover:bg-slate-50"
                    >
                      Aç
                    </Link>
                  </div>
                ))}
              </div>
            )}
          </Card>
        </div>
      ) : null}

      {/* TAB 2: KURSLAR VƏ İMTAHANLAR */}
      {activeTab === "courses" ? (
        <div className="grid gap-4 lg:grid-cols-[290px_1fr]">
          <Card padding="none" className="overflow-hidden">
            <div className="border-b border-slate-100 px-4 py-3">
              <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">Kurslar</p>
            </div>
            {coursesQ.isLoading ? (
              <p className="p-4 text-sm text-slate-500">Yüklənir…</p>
            ) : (coursesQ.data?.length ?? 0) === 0 ? (
              <p className="p-4 text-sm text-slate-500">Kurs tapılmadı.</p>
            ) : (
              <ul className="divide-y divide-slate-100 max-h-[65vh] overflow-y-auto">
                {coursesQ.data?.map((c) => {
                  const active = selectedCourseId === c.course_id;
                  return (
                    <li key={c.course_id}>
                      <button
                        type="button"
                        onClick={() => setSelectedCourseId(c.course_id)}
                        className={`w-full px-4 py-3 text-left transition ${
                          active ? "bg-[#007aff]/8 text-[#007aff]" : "hover:bg-slate-50"
                        }`}
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="truncate text-sm font-semibold text-slate-900">
                            {c.course_name}
                          </span>
                          <Badge variant={c.pending_items > 0 ? "warning" : "neutral"}>
                            {c.exams_count}
                          </Badge>
                        </div>
                        <p className="mt-0.5 text-xs text-slate-500">
                          {c.graded_items}/{c.total_items} yoxlanılıb
                          {c.pending_items > 0 ? ` · ${c.pending_items} gözləyir` : ""}
                        </p>
                      </button>
                    </li>
                  );
                })}
              </ul>
            )}
          </Card>

          <Card padding="none" className="overflow-hidden">
            <div className="border-b border-slate-100 px-4 py-3">
              <p className="text-sm font-semibold text-slate-900">
                {coursesQ.data?.find((c) => c.course_id === selectedCourseId)?.course_name ?? "Kurs imtahanları"}
              </p>
              <p className="text-xs text-slate-500">
                Açıq sualları olan imtahanlar — AI, marker müəllimlər və ya qarışıq yoxlama təyin edin.
              </p>
            </div>
            {courseExamsQ.isLoading ? (
              <p className="p-5 text-sm text-slate-500">Yüklənir…</p>
            ) : (courseExamsQ.data?.length ?? 0) === 0 ? (
              <p className="p-6 text-center text-sm text-slate-500">
                Bu kursda açıq suallı imtahan yoxdur.
              </p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full min-w-[680px] text-left text-sm">
                  <thead className="bg-slate-50 text-xs uppercase tracking-wide text-slate-500">
                    <tr>
                      <th className="px-4 py-3">İmtahan</th>
                      <th className="px-3 py-3">Sinif</th>
                      <th className="px-3 py-3">Açıq sual</th>
                      <th className="px-3 py-3">Cavablar</th>
                      <th className="px-3 py-3">Üsul / Marker</th>
                      <th className="px-4 py-3 text-right">Əməliyyat</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {courseExamsQ.data?.map((ex) => {
                      const m = modeLabel(ex.grading_mode);
                      return (
                        <tr key={ex.exam_id} className="hover:bg-slate-50/70">
                          <td className="px-4 py-3">
                            <p className="font-medium text-slate-900">{ex.title}</p>
                            <p className="text-xs text-slate-500">#{ex.exam_id}</p>
                          </td>
                          <td className="px-3 py-3 text-slate-700">
                            {ex.grade_level != null ? `${ex.grade_level}-ci sinif` : "—"}
                          </td>
                          <td className="px-3 py-3 tabular-nums text-slate-700">
                            {ex.open_question_count}
                          </td>
                          <td className="px-3 py-3 tabular-nums">
                            <span className="font-semibold text-slate-900">
                              {ex.graded_items}/{ex.total_items}
                            </span>
                            {ex.pending_items > 0 ? (
                              <span className="block text-xs text-amber-700">{ex.pending_items} gözləyir</span>
                            ) : null}
                          </td>
                          <td className="px-3 py-3">
                            <Badge variant={m.variant}>{m.text}</Badge>
                            {ex.assigned_markers.length > 0 ? (
                              <p className="mt-1 text-xs text-slate-500">
                                {ex.assigned_markers.map((mk) => mk.full_name).join(", ")}
                              </p>
                            ) : null}
                          </td>
                          <td className="px-4 py-3 text-right">
                            <div className="inline-flex items-center gap-1.5">
                              {access?.can_assign_tasks ? (
                                <Button
                                  type="button"
                                  size="sm"
                                  onClick={() => setAssignExam(ex)}
                                >
                                  Yoxlama təyin et
                                </Button>
                              ) : null}
                              <Link
                                to={`/yoxlama/${ex.exam_id}`}
                                className="rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
                              >
                                Yoxla
                              </Link>
                            </div>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </Card>
        </div>
      ) : null}

      {/* TAB 2B: İŞ BÖLGÜSÜ (TAPŞIRIQLAR) */}
      {activeTab === "tasks" ? (
        <TasksDistributionTab
          markers={markersQ.data ?? []}
          canAssign={Boolean(access?.can_assign_tasks)}
        />
      ) : null}

      {/* TAB 2C: SÜNİ İNTELLEKT */}
      {activeTab === "ai" ? (
        <AiEvaluationTab canRunAi={Boolean(access?.can_assign_tasks)} />
      ) : null}

      {/* TAB 2D: MƏRKƏZİ TƏSDİQ */}
      {activeTab === "approvals" ? (
        <CentralApprovalTab markers={markersQ.data ?? []} />
      ) : null}

      {/* TAB 2E: MALİYYƏ VƏ ÖDƏNİŞLƏR */}
      {activeTab === "finance" ? (
        <FinanceReportsTab canPay={Boolean(access?.can_pay_markers)} />
      ) : null}

      {/* TAB 3: MARKER MÜƏLLİMLƏR */}
      {activeTab === "markers" ? (
        <Card padding="none" className="overflow-hidden">
          {markersQ.isLoading ? (
            <p className="p-5 text-sm text-slate-500">Markerlər yüklənir…</p>
          ) : (markersQ.data?.length ?? 0) === 0 ? (
            <div className="p-8 text-center">
              <p className="text-sm text-slate-600">Hələ marker müəllim profili yaradılmayıb.</p>
              {access?.is_admin || access?.can_manage_markers ? (
                <Button
                  type="button"
                  className="mt-3"
                  onClick={() => {
                    setEditingMarker(null);
                    setMarkerModalOpen(true);
                  }}
                >
                  + İlk marker profilini yarat
                </Button>
              ) : null}
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full min-w-[780px] text-left text-sm">
                <thead className="bg-slate-50 text-xs uppercase tracking-wide text-slate-500">
                  <tr>
                    <th className="px-4 py-3">Marker müəllim</th>
                    <th className="px-3 py-3">Fənlər / Siniflər</th>
                    <th className="px-3 py-3">Tarif</th>
                    <th className="px-3 py-3">Yoxlama</th>
                    <th className="px-3 py-3">Balans</th>
                    <th className="px-3 py-3">Status</th>
                    <th className="px-4 py-3 text-right" />
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {markersQ.data?.map((mk) => (
                    <tr key={mk.id} className="hover:bg-slate-50/70">
                      <td className="px-4 py-3">
                        <p className="font-semibold text-slate-900">{mk.full_name}</p>
                        <p className="text-xs text-slate-500">
                          {mk.email}
                          {mk.phone ? ` · ${mk.phone}` : ""}
                        </p>
                      </td>
                      <td className="px-3 py-3">
                        <div className="flex flex-wrap gap-1">
                          {mk.subjects.length ? (
                            mk.subjects.map((s) => (
                              <Badge key={s} variant="info">
                                {s}
                              </Badge>
                            ))
                          ) : (
                            <span className="text-xs text-slate-400">Fənn seçilməyib</span>
                          )}
                        </div>
                        {mk.grades.length ? (
                          <p className="mt-1 text-xs text-slate-500">Siniflər: {mk.grades.join(", ")}</p>
                        ) : null}
                      </td>
                      <td className="px-3 py-3 tabular-nums">
                        <span className="font-semibold text-slate-900">
                          {mk.default_rate_azn.toFixed(2)} ₼
                        </span>
                        <span className="block text-xs text-slate-500">limit: {mk.daily_limit}/gün</span>
                      </td>
                      <td className="px-3 py-3 tabular-nums text-xs">
                        <p className="font-medium text-slate-900">{mk.graded_count} yoxlanılıb</p>
                        <p className="text-amber-700">{mk.pending_count} gözləyir</p>
                      </td>
                      <td className="px-3 py-3 tabular-nums text-xs">
                        <p className="font-semibold text-emerald-700">
                          Təsdiqli: {money(mk.approved_balance_azn)}
                        </p>
                        <p className="text-slate-500">Gözləyən: {money(mk.pending_balance_azn)}</p>
                      </td>
                      <td className="px-3 py-3">
                        <Badge variant={mk.is_active ? "success" : "neutral"}>
                          {mk.is_active ? "Aktiv" : "Deaktiv"}
                        </Badge>
                      </td>
                      <td className="px-4 py-3 text-right">
                        {access?.is_admin || access?.can_manage_markers ? (
                          <Button
                            type="button"
                            size="sm"
                            variant="secondary"
                            onClick={() => {
                              setEditingMarker(mk);
                              setMarkerModalOpen(true);
                            }}
                          >
                            Redaktə
                          </Button>
                        ) : null}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>
      ) : null}

      {/* TAB 4: OPERATORLAR (ADMİN) */}
      {activeTab === "operators" && access?.is_admin ? (
        <Card padding="none" className="overflow-hidden">
          {operatorsQ.isLoading ? (
            <p className="p-5 text-sm text-slate-500">Operatorlar yüklənir…</p>
          ) : (operatorsQ.data?.length ?? 0) === 0 ? (
            <div className="p-8 text-center">
              <p className="text-sm text-slate-600">
                Hələ açıq sual operatoru yaradılmayıb. Operatorlar sizin verdiyiniz icazələrlə bütün kurs və
                siniflərin açıq suallarını idarə edə bilər.
              </p>
              <Button
                type="button"
                className="mt-3"
                onClick={() => {
                  setEditingOperator(null);
                  setOperatorModalOpen(true);
                }}
              >
                + Operator yarat
              </Button>
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full min-w-[700px] text-left text-sm">
                <thead className="bg-slate-50 text-xs uppercase tracking-wide text-slate-500">
                  <tr>
                    <th className="px-4 py-3">Operator</th>
                    <th className="px-3 py-3">Səlahiyyətlər</th>
                    <th className="px-3 py-3">Əhatə</th>
                    <th className="px-3 py-3">Status</th>
                    <th className="px-4 py-3 text-right" />
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {operatorsQ.data?.map((op) => (
                    <tr key={op.id} className="hover:bg-slate-50/70">
                      <td className="px-4 py-3">
                        <p className="font-semibold text-slate-900">{op.full_name}</p>
                        <p className="text-xs text-slate-500">
                          {op.email}
                          {op.phone ? ` · ${op.phone}` : ""}
                        </p>
                      </td>
                      <td className="px-3 py-3">
                        <div className="flex flex-wrap gap-1">
                          {op.can_view_courses ? <Badge variant="neutral">Kurslar</Badge> : null}
                          {op.can_assign_tasks ? <Badge variant="info">Bölgü</Badge> : null}
                          {op.can_manage_markers ? <Badge variant="info">Markerlər</Badge> : null}
                          {op.can_approve_results ? <Badge variant="success">Təsdiq</Badge> : null}
                          {op.can_view_finance ? <Badge variant="warning">Maliyyə</Badge> : null}
                          {op.can_pay_markers ? <Badge variant="warning">Ödəniş</Badge> : null}
                        </div>
                      </td>
                      <td className="px-3 py-3 text-xs text-slate-600">
                        <p>{op.course_ids.length ? `${op.course_ids.length} kurs` : "Bütün kurslar"}</p>
                        <p>{op.subjects.length ? op.subjects.join(", ") : "Bütün fənlər"}</p>
                      </td>
                      <td className="px-3 py-3">
                        <Badge variant={op.is_active ? "success" : "neutral"}>
                          {op.is_active ? "Aktiv" : "Deaktiv"}
                        </Badge>
                      </td>
                      <td className="px-4 py-3 text-right">
                        <Button
                          type="button"
                          size="sm"
                          variant="secondary"
                          onClick={() => {
                            setEditingOperator(op);
                            setOperatorModalOpen(true);
                          }}
                        >
                          Redaktə
                        </Button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>
      ) : null}

      {/* TAB 4B: MARKER KABİNETİ */}
      {activeTab === "cabinet" ? <MarkerCabinetPage embedded /> : null}

      {/* TAB 5: YOXLAMA NÖVBƏSİ */}
      {activeTab === "queue" ? <TeacherGradingQueuePage /> : null}

      {assignExam ? (
        <AssignGradingModal
          exam={assignExam}
          markers={markersQ.data ?? []}
          onClose={() => setAssignExam(null)}
        />
      ) : null}

      {markerModalOpen ? (
        <MarkerModal
          editing={editingMarker}
          onClose={() => {
            setMarkerModalOpen(false);
            setEditingMarker(null);
          }}
        />
      ) : null}

      {operatorModalOpen ? (
        <OperatorModal
          editing={editingOperator}
          onClose={() => {
            setOperatorModalOpen(false);
            setEditingOperator(null);
          }}
        />
      ) : null}
    </div>
  );
}
