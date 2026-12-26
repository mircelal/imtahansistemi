import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { listCourses } from "../../api/courses";
import {
  COMMON_SUBJECTS,
  createEssayOperator,
  updateEssayOperator,
  type EssayOperator,
} from "../../api/openQuestions";
import { getApiErrorMessage } from "../../api/answerSheets";
import Button from "../../components/ui/Button";

type Props = {
  editing: EssayOperator | null;
  onClose: () => void;
};

export default function OperatorModal({ editing, onClose }: Props) {
  const qc = useQueryClient();
  const coursesQ = useQuery({ queryKey: ["courses"], queryFn: listCourses });

  const [fullName, setFullName] = useState(editing?.full_name ?? "");
  const [email, setEmail] = useState(editing?.email ?? "");
  const [phone, setPhone] = useState(editing?.phone ?? "");
  const [password, setPassword] = useState("");
  const [courseIds, setCourseIds] = useState<number[]>(editing?.course_ids ?? []);
  const [subjects, setSubjects] = useState<string[]>(editing?.subjects ?? []);
  const [canViewCourses, setCanViewCourses] = useState(editing?.can_view_courses ?? true);
  const [canAssignTasks, setCanAssignTasks] = useState(editing?.can_assign_tasks ?? true);
  const [canManageMarkers, setCanManageMarkers] = useState(editing?.can_manage_markers ?? false);
  const [canApproveResults, setCanApproveResults] = useState(editing?.can_approve_results ?? false);
  const [canViewFinance, setCanViewFinance] = useState(editing?.can_view_finance ?? false);
  const [canPayMarkers, setCanPayMarkers] = useState(editing?.can_pay_markers ?? false);
  const [isActive, setIsActive] = useState(editing?.is_active ?? true);
  const [err, setErr] = useState<string | null>(null);

  const toggleCourse = (cid: number) => {
    setCourseIds((prev) => (prev.includes(cid) ? prev.filter((x) => x !== cid) : [...prev, cid]));
  };

  const toggleSubject = (sub: string) => {
    setSubjects((prev) => (prev.includes(sub) ? prev.filter((x) => x !== sub) : [...prev, sub]));
  };

  const saveMut = useMutation({
    mutationFn: async () => {
      const common = {
        full_name: fullName.trim(),
        phone: phone.trim() || null,
        course_ids: courseIds,
        subjects,
        can_view_courses: canViewCourses,
        can_assign_tasks: canAssignTasks,
        can_manage_markers: canManageMarkers,
        can_approve_results: canApproveResults,
        can_view_finance: canViewFinance,
        can_pay_markers: canPayMarkers,
        is_active: isActive,
      };
      if (editing) {
        return updateEssayOperator(editing.id, {
          ...common,
          ...(password.trim() ? { password: password.trim() } : {}),
        });
      }
      if (!email.trim()) throw new Error("Giriş (e-poçt) daxil edin");
      if (password.trim().length < 4) throw new Error("Şifrə ən azı 4 simvol olmalıdır");
      return createEssayOperator({
        ...common,
        email: email.trim(),
        password: password.trim(),
      });
    },
    onSuccess: async () => {
      await qc.invalidateQueries({ queryKey: ["open-q-operators"] });
      await qc.invalidateQueries({ queryKey: ["open-q-dashboard"] });
      onClose();
    },
    onError: (e) => setErr(getApiErrorMessage(e)),
  });

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4"
      role="dialog"
      aria-modal="true"
      onClick={onClose}
    >
      <div
        className="max-h-[90vh] w-full max-w-2xl overflow-y-auto rounded-2xl bg-white p-6 shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between gap-2 border-b border-slate-100 pb-3">
          <div>
            <h2 className="text-lg font-semibold text-slate-900">
              {editing ? "Operatoru redaktə et" : "Açıq sual operatoru yarat"}
            </h2>
            <p className="text-xs text-slate-500">
              Operator yalnız burada verilmiş kurs, fənn və icazələr çərçivəsində işləyə bilər.
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg px-2.5 py-1 text-sm text-slate-500 hover:bg-slate-100"
          >
            ✕
          </button>
        </div>

        <div className="mt-4 space-y-4">
          <div className="grid gap-3 sm:grid-cols-2">
            <label className="text-xs font-medium text-slate-600">
              Ad, soyad *
              <input
                className="mt-1 min-h-10 w-full rounded-xl border border-slate-200 px-3 text-sm text-slate-900"
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
              />
            </label>
            <label className="text-xs font-medium text-slate-600">
              Telefon
              <input
                className="mt-1 min-h-10 w-full rounded-xl border border-slate-200 px-3 text-sm text-slate-900"
                value={phone}
                onChange={(e) => setPhone(e.target.value)}
              />
            </label>
          </div>

          <div className="grid gap-3 sm:grid-cols-2">
            <label className="text-xs font-medium text-slate-600">
              Giriş (e-poçt) *
              <input
                className="mt-1 min-h-10 w-full rounded-xl border border-slate-200 px-3 text-sm text-slate-900 disabled:bg-slate-100"
                value={email}
                disabled={Boolean(editing)}
                onChange={(e) => setEmail(e.target.value)}
              />
            </label>
            <label className="text-xs font-medium text-slate-600">
              {editing ? "Yeni şifrə (istəyə bağlı)" : "Şifrə *"}
              <input
                type="password"
                className="mt-1 min-h-10 w-full rounded-xl border border-slate-200 px-3 text-sm text-slate-900"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
              />
            </label>
          </div>

          <div className="rounded-xl border border-slate-200 bg-slate-50/70 p-3.5">
            <p className="text-xs font-semibold text-slate-800">Səlahiyyətlər</p>
            <div className="mt-2 grid gap-2 sm:grid-cols-2">
              {[
                { label: "Kurslara baxış", val: canViewCourses, set: setCanViewCourses },
                { label: "Yoxlama təyin etmək / bölgü", val: canAssignTasks, set: setCanAssignTasks },
                { label: "Marker profillərini idarə etmək", val: canManageMarkers, set: setCanManageMarkers },
                { label: "Nəticələri mərkəzi təsdiqləmək", val: canApproveResults, set: setCanApproveResults },
                { label: "Marker balansına baxış", val: canViewFinance, set: setCanViewFinance },
                { label: "Ödəniş qeyd etmək (xüsusi)", val: canPayMarkers, set: setCanPayMarkers },
              ].map((item) => (
                <label key={item.label} className="flex items-center gap-2 text-xs text-slate-700">
                  <input
                    type="checkbox"
                    checked={item.val}
                    onChange={(e) => item.set(e.target.checked)}
                  />
                  {item.label}
                </label>
              ))}
            </div>
          </div>

          <div>
            <p className="text-xs font-medium text-slate-600">
              İdarə edə biləcəyi kurslar (seçilməsə bütün kurslar açılır)
            </p>
            <div className="mt-1.5 flex flex-wrap gap-1.5">
              {(coursesQ.data ?? []).map((c) => {
                const on = courseIds.includes(c.id);
                return (
                  <button
                    key={c.id}
                    type="button"
                    onClick={() => toggleCourse(c.id)}
                    className={`rounded-full px-3 py-1 text-xs font-medium transition ${
                      on
                        ? "bg-slate-900 text-white"
                        : "border border-slate-200 bg-white text-slate-700 hover:bg-slate-50"
                    }`}
                  >
                    {c.name}
                  </button>
                );
              })}
            </div>
          </div>

          <div>
            <p className="text-xs font-medium text-slate-600">
              İdarə edə biləcəyi fənlər (seçilməsə bütün fənlər)
            </p>
            <div className="mt-1.5 flex flex-wrap gap-1.5">
              {COMMON_SUBJECTS.map((sub) => {
                const on = subjects.includes(sub);
                return (
                  <button
                    key={sub}
                    type="button"
                    onClick={() => toggleSubject(sub)}
                    className={`rounded-full px-3 py-1 text-xs font-medium transition ${
                      on
                        ? "bg-[#007aff] text-white"
                        : "border border-slate-200 bg-slate-50 text-slate-700 hover:bg-slate-100"
                    }`}
                  >
                    {sub}
                  </button>
                );
              })}
            </div>
          </div>

          <label className="flex items-center gap-2 text-sm text-slate-700">
            <input
              type="checkbox"
              checked={isActive}
              onChange={(e) => setIsActive(e.target.checked)}
            />
            Aktiv operator
          </label>

          {err ? <p className="text-sm text-red-600">{err}</p> : null}

          <div className="flex justify-end gap-2 border-t border-slate-100 pt-3">
            <Button type="button" variant="secondary" onClick={onClose}>
              Ləğv et
            </Button>
            <Button
              type="button"
              disabled={saveMut.isPending || fullName.trim().length < 2}
              onClick={() => {
                setErr(null);
                saveMut.mutate();
              }}
            >
              {saveMut.isPending ? "Saxlanır…" : editing ? "Yadda saxla" : "Operator yarat"}
            </Button>
          </div>
        </div>
      </div>
    </div>
  );
}
