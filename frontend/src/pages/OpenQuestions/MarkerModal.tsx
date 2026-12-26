import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import {
  COMMON_SUBJECTS,
  createMarker,
  updateMarker,
  type MarkerProfile,
} from "../../api/openQuestions";
import { getApiErrorMessage } from "../../api/answerSheets";
import Button from "../../components/ui/Button";

type Props = {
  editing: MarkerProfile | null;
  onClose: () => void;
};

const ALL_GRADES = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11];

export default function MarkerModal({ editing, onClose }: Props) {
  const qc = useQueryClient();
  const [fullName, setFullName] = useState(editing?.full_name ?? "");
  const [email, setEmail] = useState(editing?.email ?? "");
  const [phone, setPhone] = useState(editing?.phone ?? "");
  const [password, setPassword] = useState("");
  const [subjects, setSubjects] = useState<string[]>(editing?.subjects ?? []);
  const [customSubject, setCustomSubject] = useState("");
  const [grades, setGrades] = useState<number[]>(editing?.grades ?? [9, 10, 11]);
  const [defaultRate, setDefaultRate] = useState(String(editing?.default_rate_azn ?? 0.03));
  const [subjectRates, setSubjectRates] = useState<Record<string, string>>(() => {
    const out: Record<string, string> = {};
    for (const [k, v] of Object.entries(editing?.subject_rates ?? {})) {
      out[k] = String(v);
    }
    return out;
  });
  const [dailyLimit, setDailyLimit] = useState(String(editing?.daily_limit ?? 200));
  const [isActive, setIsActive] = useState(editing?.is_active ?? true);
  const [notes, setNotes] = useState(editing?.notes ?? "");
  const [err, setErr] = useState<string | null>(null);

  const toggleSubject = (sub: string) => {
    setSubjects((prev) => (prev.includes(sub) ? prev.filter((x) => x !== sub) : [...prev, sub]));
  };

  const addCustomSubject = () => {
    const s = customSubject.trim();
    if (!s) return;
    if (!subjects.includes(s)) setSubjects((prev) => [...prev, s]);
    setCustomSubject("");
  };

  const toggleGrade = (g: number) => {
    setGrades((prev) =>
      prev.includes(g) ? prev.filter((x) => x !== g) : [...prev, g].sort((a, b) => a - b)
    );
  };

  const saveMut = useMutation({
    mutationFn: async () => {
      const rateNum = Math.max(0, Number(defaultRate) || 0);
      const limitNum = Math.max(1, Math.floor(Number(dailyLimit) || 200));
      const cleanRates: Record<string, number> = {};
      for (const s of subjects) {
        const raw = subjectRates[s];
        if (raw !== undefined && raw.trim() !== "") {
          const v = Number(raw);
          if (Number.isFinite(v) && v >= 0) cleanRates[s] = v;
        }
      }
      if (editing) {
        return updateMarker(editing.id, {
          full_name: fullName.trim(),
          phone: phone.trim() || null,
          ...(password.trim() ? { password: password.trim() } : {}),
          subjects,
          grades,
          default_rate_azn: rateNum,
          subject_rates: cleanRates,
          daily_limit: limitNum,
          is_active: isActive,
          notes: notes.trim() || null,
        });
      }
      if (!email.trim()) throw new Error("Giriş (e-poçt) daxil edin");
      if (password.trim().length < 4) throw new Error("Şifrə ən azı 4 simvol olmalıdır");
      return createMarker({
        full_name: fullName.trim(),
        email: email.trim(),
        phone: phone.trim() || null,
        password: password.trim(),
        subjects,
        grades,
        default_rate_azn: rateNum,
        subject_rates: cleanRates,
        daily_limit: limitNum,
        is_active: isActive,
        notes: notes.trim() || null,
      });
    },
    onSuccess: async () => {
      await qc.invalidateQueries({ queryKey: ["open-q-markers"] });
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
              {editing ? "Marker profilini redaktə et" : "Marker profili yarat"}
            </h2>
            <p className="text-xs text-slate-500">
              Müəllimin fənnləri, sinifləri, giriş məlumatı və hər sual üçün ödəniş tarifi.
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
                placeholder="Məs. Rəşad Əliyev"
              />
            </label>
            <label className="text-xs font-medium text-slate-600">
              Əlaqə nömrəsi
              <input
                className="mt-1 min-h-10 w-full rounded-xl border border-slate-200 px-3 text-sm text-slate-900"
                value={phone}
                onChange={(e) => setPhone(e.target.value)}
                placeholder="+994 50 000 00 00"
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
                placeholder="muellim@mail.az"
              />
            </label>
            <label className="text-xs font-medium text-slate-600">
              {editing ? "Yeni şifrə (istəyə bağlı)" : "Şifrə *"}
              <input
                type="password"
                className="mt-1 min-h-10 w-full rounded-xl border border-slate-200 px-3 text-sm text-slate-900"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder={editing ? "Dəyişmək üçün yazın" : "Ən azı 4 simvol"}
              />
            </label>
          </div>

          <div>
            <p className="text-xs font-medium text-slate-600">İxtisas / Fənlər</p>
            <div className="mt-1.5 flex flex-wrap gap-1.5">
              {Array.from(new Set([...COMMON_SUBJECTS, ...subjects])).map((sub) => {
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
            <div className="mt-2 flex gap-2">
              <input
                className="min-h-9 flex-1 rounded-xl border border-slate-200 px-3 text-xs"
                value={customSubject}
                onChange={(e) => setCustomSubject(e.target.value)}
                placeholder="Digər fənn əlavə et…"
                onKeyDown={(e) => {
                  if (e.key === "Enter") {
                    e.preventDefault();
                    addCustomSubject();
                  }
                }}
              />
              <Button type="button" size="sm" variant="secondary" onClick={addCustomSubject}>
                Əlavə et
              </Button>
            </div>
          </div>

          <div>
            <div className="flex items-center justify-between">
              <p className="text-xs font-medium text-slate-600">Yoxlaya bildiyi siniflər</p>
              <button
                type="button"
                className="text-xs font-medium text-[#007aff] hover:underline"
                onClick={() => setGrades(grades.length === ALL_GRADES.length ? [] : [...ALL_GRADES])}
              >
                {grades.length === ALL_GRADES.length ? "Hamısını sil" : "Hamısını seç (1–11)"}
              </button>
            </div>
            <div className="mt-1.5 flex flex-wrap gap-1.5">
              {ALL_GRADES.map((g) => {
                const on = grades.includes(g);
                return (
                  <button
                    key={g}
                    type="button"
                    onClick={() => toggleGrade(g)}
                    className={`h-8 w-9 rounded-lg text-xs font-semibold transition ${
                      on
                        ? "bg-slate-900 text-white"
                        : "border border-slate-200 bg-white text-slate-700 hover:bg-slate-50"
                    }`}
                  >
                    {g}
                  </button>
                );
              })}
            </div>
          </div>

          <div className="grid gap-3 sm:grid-cols-2">
            <label className="text-xs font-medium text-slate-600">
              Bir sualın standart qiyməti (AZN)
              <input
                type="number"
                min={0}
                step="0.01"
                className="mt-1 min-h-10 w-full rounded-xl border border-slate-200 px-3 text-sm text-slate-900"
                value={defaultRate}
                onChange={(e) => setDefaultRate(e.target.value)}
              />
            </label>
            <label className="text-xs font-medium text-slate-600">
              Gündəlik sual limiti
              <input
                type="number"
                min={1}
                step="1"
                className="mt-1 min-h-10 w-full rounded-xl border border-slate-200 px-3 text-sm text-slate-900"
                value={dailyLimit}
                onChange={(e) => setDailyLimit(e.target.value)}
              />
            </label>
          </div>

          {subjects.length > 0 ? (
            <div className="rounded-xl border border-slate-100 bg-slate-50 p-3">
              <p className="text-xs font-semibold text-slate-700">
                Fənn üzrə fərdi qiymət (AZN — boş buraxılsa standart qiymət tətbiq olunur)
              </p>
              <div className="mt-2 grid gap-2 sm:grid-cols-2">
                {subjects.map((sub) => (
                  <label key={sub} className="flex items-center justify-between gap-2 text-xs text-slate-700">
                    <span className="truncate">{sub}</span>
                    <input
                      type="number"
                      min={0}
                      step="0.01"
                      placeholder={defaultRate}
                      className="min-h-8 w-24 rounded-lg border border-slate-200 bg-white px-2 text-xs"
                      value={subjectRates[sub] ?? ""}
                      onChange={(e) =>
                        setSubjectRates((prev) => ({ ...prev, [sub]: e.target.value }))
                      }
                    />
                  </label>
                ))}
              </div>
            </div>
          ) : null}

          <label className="flex items-center gap-2 text-sm text-slate-700">
            <input
              type="checkbox"
              checked={isActive}
              onChange={(e) => setIsActive(e.target.checked)}
            />
            Aktiv marker (yoxlama bölgüsündə iştirak etsin)
          </label>

          <label className="block text-xs font-medium text-slate-600">
            Qeyd
            <input
              className="mt-1 min-h-10 w-full rounded-xl border border-slate-200 px-3 text-sm text-slate-900"
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              placeholder="İstəyə bağlı qeyd"
            />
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
              {saveMut.isPending ? "Saxlanır…" : editing ? "Yadda saxla" : "Marker yarat"}
            </Button>
          </div>
        </div>
      </div>
    </div>
  );
}
