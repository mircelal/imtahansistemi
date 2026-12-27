import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  deleteExamSession,
  getExamSession,
  listExamSessions,
  putSessionCourses,
} from "../../api/examSessions";
import { deleteExam, uploadExternalBooklet } from "../../api/exams";
import { listCourses } from "../../api/courses";
import {
  listAdminSaleExams,
  patchAdminSaleExamPublish,
  type AdminSalePublishScope,
} from "../../api/adminExamPublish";
import { getApiErrorMessage } from "../../api/answerSheets";
import ExamSessionCreateForm from "../Exams/components/ExamSessionCreateForm";
import {
  SESSION_EXAM_KIND_LABEL,
  childPillLabel,
  groupChildrenByKind,
  type SessionExamKind,
} from "../Exams/sessionExamKinds";
import Card from "../../components/ui/Card";
import Button from "../../components/ui/Button";
import Badge from "../../components/ui/Badge";

export default function ExamSalePublishPanel() {
  const navigate = useNavigate();
  const qc = useQueryClient();
  const [sessionId, setSessionId] = useState<number | "">("");
  const [activeKind, setActiveKind] = useState<SessionExamKind | null>(null);
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [publishExamIds, setPublishExamIds] = useState<number[] | null>(null);
  const [defaultScope, setDefaultScope] = useState<AdminSalePublishScope | null>(null);
  const [allCourses, setAllCourses] = useState(false);
  const [coursePick, setCoursePick] = useState<Set<number>>(new Set());
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const sessionsQ = useQuery({ queryKey: ["exam-sessions"], queryFn: () => listExamSessions() });
  const detailQ = useQuery({
    queryKey: ["exam-session", sessionId],
    queryFn: () => getExamSession(Number(sessionId)),
    enabled: sessionId !== "",
  });
  const examsQ = useQuery({
    queryKey: ["admin-sale-exams", sessionId],
    queryFn: () => listAdminSaleExams({ session_id: Number(sessionId) }),
    enabled: sessionId !== "",
    retry: false,
  });
  const coursesQ = useQuery({
    queryKey: ["courses"],
    queryFn: () => listCourses(),
    enabled: publishExamIds !== null,
  });
  const courses = useMemo(
    () => [...(coursesQ.data ?? [])].sort((a, b) => a.name.localeCompare(b.name, "az")),
    [coursesQ.data],
  );

  const groups = useMemo(
    () => groupChildrenByKind(detailQ.data?.children ?? []),
    [detailQ.data],
  );
  const published = useMemo(
    () => new Map((examsQ.data ?? []).map((row) => [row.exam_id, row])),
    [examsQ.data],
  );
  const activeGroup = groups.find((g) => g.kind === activeKind) ?? groups[0] ?? null;

  useEffect(() => {
    if (!groups.length) {
      setActiveKind(null);
      return;
    }
    if (!activeKind || !groups.some((g) => g.kind === activeKind)) {
      setActiveKind(groups[0].kind);
    }
  }, [groups, activeKind]);

  const refresh = async () => {
    await Promise.all([
      qc.invalidateQueries({ queryKey: ["exam-sessions"] }),
      qc.invalidateQueries({ queryKey: ["exam-session", sessionId] }),
      qc.invalidateQueries({ queryKey: ["admin-sale-exams"] }),
    ]);
  };

  const publishMut = useMutation({
    mutationFn: ({ examId, published: next }: { examId: number; published: boolean }) =>
      patchAdminSaleExamPublish(examId, next),
    onSuccess: async () => {
      setMsg("Satış statusu yeniləndi");
      setErr(null);
      await refresh();
    },
    onError: (e) => setErr(getApiErrorMessage(e) || "Yayımlanmadı"),
  });

  const publishManyMut = useMutation({
    mutationFn: async ({ examIds, scope }: { examIds: number[]; scope: AdminSalePublishScope }) => {
      for (const examId of examIds) {
        await patchAdminSaleExamPublish(examId, true, scope);
      }
      return examIds.length;
    },
    onSuccess: async (count) => {
      setSelected(new Set());
      setPublishExamIds(null);
      setMsg(count === 1 ? "İmtahan satışa yayımlandı" : `${count} imtahan satışa yayımlandı`);
      setErr(null);
      await refresh();
      navigate(sessionId !== "" ? `/sales-tools?tab=tarif&session=${sessionId}` : "/sales-tools?tab=tarif");
    },
    onError: (e) => setErr(getApiErrorMessage(e) || "Yayımlanmadı"),
  });

  const bindScopeMut = useMutation({
    mutationFn: async ({
      targetSessionId,
      examIds,
      scope,
    }: {
      targetSessionId: number;
      examIds: number[];
      scope: AdminSalePublishScope;
    }) => {
      if (!scope.all_courses && scope.course_ids.length > 0) {
        await putSessionCourses(
          targetSessionId,
          scope.course_ids.map((cid) => ({
            course_id: cid,
            per_ticket_amount: null,
            per_scan_amount: null,
          })),
        );
      }
      for (const examId of examIds) {
        await patchAdminSaleExamPublish(examId, true, scope);
      }
      return examIds.length;
    },
    onSuccess: async (_count, vars) => {
      setMsg("Seçilmiş kurslar bağlandı — indi imtahanlara PDF yükləyə bilərsiniz.");
      setErr(null);
      await Promise.all([
        qc.invalidateQueries({ queryKey: ["exam-sessions"] }),
        qc.invalidateQueries({ queryKey: ["exam-session", vars.targetSessionId] }),
        qc.invalidateQueries({ queryKey: ["admin-sale-exams"] }),
        qc.invalidateQueries({ queryKey: ["exam-session-courses", vars.targetSessionId] }),
      ]);
    },
    onError: (e) => setErr(getApiErrorMessage(e) || "Kurslar bağlanmadı"),
  });

  const sessionExamIds = (detailQ.data?.children ?? []).map((exam) => exam.id);
  const selectedIds = sessionExamIds.filter((id) => selected.has(id));

  const toggleSelected = (examId: number) => {
    setSelected((prev) => {
      const next = new Set(prev);
      if (next.has(examId)) next.delete(examId);
      else next.add(examId);
      return next;
    });
  };

  const openPublish = (examIds: number[]) => {
    const firstExisting = examIds.length === 1 ? published.get(examIds[0]) : undefined;
    if (firstExisting?.b2c_sale_published) {
      setAllCourses(Boolean(firstExisting.b2c_sale_all_courses));
      setCoursePick(new Set(firstExisting.course_ids ?? []));
    } else if (defaultScope) {
      setAllCourses(defaultScope.all_courses);
      setCoursePick(new Set(defaultScope.course_ids));
    } else {
      setAllCourses(false);
      setCoursePick(new Set());
    }
    setPublishExamIds(examIds);
    setErr(null);
  };

  const confirmPublish = () => {
    if (!publishExamIds?.length) return;
    if (!allCourses && coursePick.size === 0) {
      setErr("Ən azı bir kurs seçin");
      return;
    }
    publishManyMut.mutate({
      examIds: publishExamIds,
      scope: { all_courses: allCourses, course_ids: allCourses ? [] : [...coursePick] },
    });
  };

  const uploadMut = useMutation({
    mutationFn: ({ examId, file }: { examId: number; file: File }) => uploadExternalBooklet(examId, file),
    onSuccess: async () => {
      setMsg("PDF imtahana bağlandı");
      setErr(null);
      await refresh();
    },
    onError: (e) => setErr(getApiErrorMessage(e) || "PDF yüklənmədi"),
  });

  const deleteManyMut = useMutation({
    mutationFn: async (examIds: number[]) => {
      for (const examId of examIds) {
        await deleteExam(examId);
      }
      return examIds.length;
    },
    onSuccess: async (count) => {
      setSelected(new Set());
      setMsg(`${count} imtahan silindi`);
      setErr(null);
      await refresh();
    },
    onError: (e) => setErr(getApiErrorMessage(e) || "Silinmədi"),
  });

  const deleteSessionMut = useMutation({
    mutationFn: () => deleteExamSession(Number(sessionId)),
    onSuccess: async () => {
      setSessionId("");
      setActiveKind(null);
      setSelected(new Set());
      setMsg("Sessiya silindi");
      setErr(null);
      await qc.invalidateQueries({ queryKey: ["exam-sessions"] });
    },
    onError: (e) => setErr(getApiErrorMessage(e) || "Sessiya silinmedi"),
  });

  const busy =
    publishMut.isPending ||
    publishManyMut.isPending ||
    bindScopeMut.isPending ||
    deleteManyMut.isPending ||
    deleteSessionMut.isPending;

  const continueSession = (id: number, scope: AdminSalePublishScope | null = null) => {
    setSessionId(id);
    setDefaultScope(scope);
    setActiveKind(null);
    setSelected(new Set());
    setErr(null);
  };

  if (sessionId === "") {
    return (
      <div className="space-y-4">
        {msg ? <p className="text-[14px] text-[#1d1d1f]">{msg}</p> : null}
        {err ? <p className="text-[14px] text-[#ff3b30]">{err}</p> : null}
        <ExamSessionCreateForm
          replaceTitleWithCourses
          onCancel={() => {
            setMsg(null);
            setErr(null);
          }}
          onCreated={(created) => {
            const scope = created.targetScope ?? null;
            setMsg(scope ? "Kurslar bağlanır…" : null);
            continueSession(created.session.id, scope);
            void qc.invalidateQueries({ queryKey: ["exam-sessions"] });
            if (scope && created.children.length > 0) {
              bindScopeMut.mutate({
                targetSessionId: created.session.id,
                examIds: created.children.map((c) => c.id),
                scope,
              });
            }
          }}
        />
        <Card padding="none" className="p-4">
          <label className="block">
            <span className="mb-1 block text-[13px] text-[#6e6e73]">Mövcud sessiyadan davam et</span>
            <select
              className="min-h-11 w-full rounded-[12px] border-0 bg-[#e8e8ed] px-3 text-[15px]"
              value=""
              onChange={(e) => {
                if (e.target.value) continueSession(Number(e.target.value));
              }}
            >
              <option value="">Seçin</option>
              {(sessionsQ.data ?? []).map((s) => (
                <option key={s.id} value={s.id}>
                  {s.title}
                </option>
              ))}
            </select>
          </label>
        </Card>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <Card padding="none" className="space-y-3 p-4">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div>
            <h2 className="text-[17px] font-semibold text-[#1d1d1f]">
              {detailQ.data?.title ?? "Sessiya"}
            </h2>
            <p className="text-[14px] text-[#6e6e73]">
              Formatı seçin, PDF istəyə bağlıdır, sonra satışa yayımlayın.
            </p>
          </div>
          <Button
            type="button"
            size="sm"
            variant="secondary"
            onClick={() => {
              setSessionId("");
              setActiveKind(null);
              setSelected(new Set());
              setMsg(null);
              setErr(null);
            }}
          >
            Formaya qayıt
          </Button>
        </div>
        {msg ? <p className="text-[14px] text-[#1d1d1f]">{msg}</p> : null}
        {err ? <p className="text-[14px] text-[#ff3b30]">{err}</p> : null}
        <div className="flex flex-wrap items-center gap-3 text-[13px]">
          <button
            type="button"
            className="font-medium text-[#007aff]"
            onClick={() => setSelected(new Set(sessionExamIds))}
          >
            Hamısını seç
          </button>
          <button type="button" className="text-[#6e6e73]" onClick={() => setSelected(new Set())}>
            Təmizlə
          </button>
          <span className="text-[#8e8e93]">{selectedIds.length} seçildi</span>
          <Button
            type="button"
            size="sm"
            disabled={busy || selectedIds.length === 0}
            onClick={() => openPublish(selectedIds)}
          >
            Seçilənləri yayımla
          </Button>
          <Button
            type="button"
            size="sm"
            disabled={busy || sessionExamIds.length === 0}
            onClick={() => openPublish(sessionExamIds)}
          >
            Sessiyanı yayımla
          </Button>
          <Button
            type="button"
            size="sm"
            variant="danger"
            disabled={busy || selectedIds.length === 0}
            onClick={() => {
              if (window.confirm(`${selectedIds.length} imtahan silinsin?`)) deleteManyMut.mutate(selectedIds);
            }}
          >
            Seçilənləri sil
          </Button>
          <Button
            type="button"
            size="sm"
            variant="danger"
            disabled={busy}
            onClick={() => {
              if (window.confirm("Sessiya və bütün imtahanları silinsin?")) deleteSessionMut.mutate();
            }}
          >
            Sessiyanı sil
          </Button>
        </div>
        <div className="flex flex-wrap gap-1.5">
          {groups.map(({ kind }) => (
            <button
              key={kind}
              type="button"
              className={`rounded-lg px-2.5 py-1 text-[12px] font-semibold ${
                activeGroup?.kind === kind
                  ? "bg-[#007aff] text-white"
                  : "bg-[#f2f2f7] text-[#1d1d1f]"
              }`}
              onClick={() => setActiveKind(kind)}
            >
              {SESSION_EXAM_KIND_LABEL[kind]}
            </button>
          ))}
        </div>
      </Card>

      {(activeGroup?.items ?? []).map((exam) => {
        const sale = published.get(exam.id);
        const hasPdf = Boolean(exam.external_booklet_object_key || sale?.has_pdf);
        const isPublished = Boolean(sale?.b2c_sale_published || exam.b2c_sale_published);
        return (
          <Card key={exam.id} padding="none" className="space-y-3 p-4">
            <div className="flex flex-wrap items-start justify-between gap-2">
              <label className="flex items-start gap-3">
                <input
                  className="mt-1"
                  type="checkbox"
                  checked={selected.has(exam.id)}
                  onChange={() => toggleSelected(exam.id)}
                />
                <span>
                  <span className="block text-[15px] font-semibold text-[#1d1d1f]">{exam.title}</span>
                  <span className="block text-[13px] text-[#6e6e73]">
                    {SESSION_EXAM_KIND_LABEL[activeGroup?.kind ?? "serbest_1"]} · {childPillLabel(exam)}
                  </span>
                </span>
              </label>
              <div className="flex gap-2">
                <Badge variant={hasPdf ? "success" : "neutral"}>{hasPdf ? "PDF var" : "PDF yoxdur"}</Badge>
                <Badge variant={isPublished ? "success" : "neutral"}>
                  {isPublished
                    ? sale?.b2c_sale_all_courses
                      ? "Bütün kurslar"
                      : `${sale?.course_ids?.length ?? 0} kurs`
                    : "Yayımlanmayıb"}
                </Badge>
              </div>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <label className="text-[13px] text-[#6e6e73]">
                PDF
                <input
                  className="ml-2 text-[13px]"
                  type="file"
                  accept="application/pdf"
                  onChange={(e) => {
                    const file = e.target.files?.[0];
                    if (file) uploadMut.mutate({ examId: exam.id, file });
                  }}
                />
              </label>
              <Link
                className="text-[13px] font-medium text-[#007aff]"
                to={`/exams/yarat?exam=${exam.id}&wizardStep=2&session=${sessionId}`}
              >
                Növbəti səhifə
              </Link>
              <Button
                type="button"
                size="sm"
                disabled={busy}
                onClick={() =>
                  isPublished
                    ? publishMut.mutate({ examId: exam.id, published: false })
                    : openPublish([exam.id])
                }
              >
                {isPublished ? "Satışdan çıxar" : "Satışa yayımla"}
              </Button>
              <Button
                type="button"
                size="sm"
                variant="danger"
                disabled={busy}
                onClick={() => {
                  if (window.confirm(`«${exam.title}» silinsin?`)) deleteManyMut.mutate([exam.id]);
                }}
              >
                Sil
              </Button>
            </div>
          </Card>
        );
      })}
      {publishExamIds ? (
        <div className="fixed inset-0 z-40 flex items-center justify-center bg-black/30 p-4">
          <Card padding="none" className="max-h-[80vh] w-full max-w-md space-y-3 overflow-auto p-4">
            <p className="text-[16px] font-semibold text-[#1d1d1f]">Kurs seçin</p>
            <p className="text-[13px] text-[#6e6e73]">
              {publishExamIds.length} imtahan seçilmiş kurslara yayımlanacaq.
            </p>
            <label className="flex items-center gap-2 text-[14px] font-medium text-[#1d1d1f]">
              <input
                type="checkbox"
                checked={allCourses}
                onChange={(e) => {
                  const checked = e.target.checked;
                  setAllCourses(checked);
                  setCoursePick(checked ? new Set(courses.map((course) => course.id)) : new Set());
                }}
              />
              Hamısına yayımla
            </label>
            <div className="flex gap-3 text-[13px]">
              <button
                type="button"
                className="font-medium text-[#007aff]"
                onClick={() => {
                  setAllCourses(true);
                  setCoursePick(new Set(courses.map((course) => course.id)));
                }}
              >
                Hamısını seç
              </button>
              <button
                type="button"
                className="text-[#6e6e73]"
                onClick={() => {
                  setAllCourses(false);
                  setCoursePick(new Set());
                }}
              >
                Təmizlə
              </button>
            </div>
            {coursesQ.isLoading ? <p className="text-[13px] text-[#6e6e73]">Kurslar yüklənir</p> : null}
            {coursesQ.isError ? <p className="text-[13px] text-[#ff3b30]">Kurslar yüklənmədi</p> : null}
            <div className="space-y-2">
              {courses.map((course) => (
                <label key={course.id} className="flex items-center gap-2 text-[14px] text-[#1d1d1f]">
                  <input
                    type="checkbox"
                    checked={allCourses || coursePick.has(course.id)}
                    onChange={() => {
                      setAllCourses(false);
                      setCoursePick((prev) => {
                        const next = new Set(allCourses ? courses.map((item) => item.id) : prev);
                        if (next.has(course.id)) next.delete(course.id);
                        else next.add(course.id);
                        return next;
                      });
                    }}
                  />
                  <span>
                    {course.name}
                    {course.is_active ? "" : " · deaktiv"}
                  </span>
                </label>
              ))}
            </div>
            <div className="flex gap-2">
              <Button type="button" size="sm" disabled={busy} onClick={confirmPublish}>
                Yayımla
              </Button>
              <Button type="button" size="sm" variant="secondary" disabled={busy} onClick={() => setPublishExamIds(null)}>
                Ləğv
              </Button>
            </div>
          </Card>
        </div>
      ) : null}
    </div>
  );
}
