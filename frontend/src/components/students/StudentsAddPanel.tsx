import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useForm } from "react-hook-form";
import { useState } from "react";
import axios from "axios";
import { createStudent, uploadStudentsBulk } from "../../api/courses";

type StudentForm = {
  student_number: string;
  full_name: string;
  grade_level: string;
  language_section: string;
};

type Props = {
  courseId: number;
  onSuccess?: () => void;
};

const inputCls =
  "min-h-11 rounded-[12px] border-0 bg-[#e8e8ed] px-3.5 text-[15px] text-[#1d1d1f] outline-none placeholder:text-[#8e8e93] focus:bg-white focus:ring-4 focus:ring-[#007aff]/20";

function apiErr(e: unknown, fallback: string): string {
  if (axios.isAxiosError(e)) {
    const d = e.response?.data as { detail?: string | { msg?: string }[] } | undefined;
    if (typeof d?.detail === "string") return d.detail;
    if (Array.isArray(d?.detail) && d.detail[0]?.msg) return d.detail[0].msg;
  }
  return fallback;
}

export default function StudentsAddPanel({ courseId, onSuccess }: Props) {
  const qc = useQueryClient();
  const form = useForm<StudentForm>({
    defaultValues: { student_number: "", full_name: "", grade_level: "", language_section: "" },
  });
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const addMut = useMutation({
    mutationFn: (v: StudentForm) => {
      const name = v.full_name.trim();
      if (!name) throw new Error("Ad və soyad yazın");
      const code = v.student_number.trim();
      if (code && !/^\d{6}$/.test(code)) {
        throw new Error("OMR kodu boş qala bilər və ya tam 6 rəqəm olmalıdır");
      }
      return createStudent(courseId, {
        student_number: code || null,
        full_name: name,
        grade_level: v.grade_level ? Number(v.grade_level) : null,
        language_section: v.language_section || null,
      });
    },
    onSuccess: async (created) => {
      form.reset();
      setErr(null);
      setMsg(`Şagird əlavə olundu. OMR kodu: ${created.student_number}`);
      await qc.invalidateQueries({ queryKey: ["students-list"] });
      await qc.invalidateQueries({ queryKey: ["students-summary"] });
      await qc.invalidateQueries({ queryKey: ["course-students", courseId] });
      onSuccess?.();
    },
    onError: (e) => {
      setMsg(null);
      setErr(e instanceof Error && !axios.isAxiosError(e) ? e.message : apiErr(e, "Əlavə olunmadı"));
    },
  });

  const bulkMut = useMutation({
    mutationFn: (file: File) => uploadStudentsBulk(courseId, file),
    onSuccess: async (r) => {
      setErr(null);
      setMsg(`CSV: ${r.inserted} şagird əlavə olundu.`);
      await qc.invalidateQueries({ queryKey: ["students-list"] });
      await qc.invalidateQueries({ queryKey: ["students-summary"] });
      onSuccess?.();
    },
    onError: () => {
      setMsg(null);
      setErr("CSV yüklənmədi.");
    },
  });

  return (
    <section className="rounded-[20px] bg-white p-5 shadow-[0_1px_2px_rgb(0_0_0/0.06)]">
      <h2 className="text-[17px] font-semibold text-[#1d1d1f]">Yeni qeydiyyat</h2>
      <p className="mt-0.5 text-[13px] text-[#6e6e73]">
        Ad kifayətdir. OMR kodunu boş buraxsanız sistem 6 rəqəmli kod verir.
      </p>
      <form
        className="mt-4 space-y-3"
        onSubmit={form.handleSubmit((v) => addMut.mutate(v))}
      >
        <div className="flex flex-wrap items-end gap-2">
          <input
            className={`w-28 font-mono ${inputCls}`}
            placeholder="OMR kod (boş ola bilər)"
            maxLength={6}
            aria-label="OMR kod"
            {...form.register("student_number")}
          />
          <input
            className={`min-w-[160px] flex-1 ${inputCls}`}
            placeholder="Ad Soyad"
            aria-label="Ad Soyad"
            {...form.register("full_name", { required: "Ad və soyad yazın" })}
          />
          <button
            type="submit"
            disabled={addMut.isPending}
            className="inline-flex min-h-11 items-center justify-center rounded-[12px] bg-[#007aff] px-4 text-[15px] font-semibold text-white hover:bg-[#0066d6] disabled:opacity-40"
          >
            Əlavə et
          </button>
        </div>

        <details className="group">
          <summary className="flex cursor-pointer list-none items-center justify-between text-[13px] font-medium text-[#6e6e73] [&::-webkit-details-marker]:hidden">
            Əlavə sahələr
            <span className="text-[#8e8e93] transition group-open:rotate-90">›</span>
          </summary>
          <div className="mt-3 flex flex-wrap items-end gap-2">
            <select className={`w-28 ${inputCls}`} aria-label="Sinif" {...form.register("grade_level")}>
              <option value="">Sinif</option>
              {[1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11].map((g) => (
                <option key={g} value={g}>
                  {g}
                </option>
              ))}
            </select>
            <select className={`w-36 ${inputCls}`} aria-label="Bölmə" {...form.register("language_section")}>
              <option value="">Bölmə</option>
              <option value="az">Azərbaycan</option>
              <option value="rus">Rus</option>
            </select>
            <label className="inline-flex min-h-11 cursor-pointer items-center rounded-[12px] bg-[#e8e8ed] px-4 text-[13px] font-semibold text-[#1d1d1f] hover:bg-[#dcdcde]">
              CSV yüklə
              <input
                type="file"
                accept=".csv,text/csv"
                className="hidden"
                onChange={(e) => {
                  const f = e.target.files?.[0];
                  if (f) bulkMut.mutate(f);
                  e.target.value = "";
                }}
              />
            </label>
          </div>
          <p className="mt-2 text-[12px] leading-snug text-[#86868b]">
            CSV: student_number, full_name, grade_level/sinif, language_section/bolme.
          </p>
        </details>
      </form>
      {form.formState.errors.full_name?.message ? (
        <p className="mt-2 text-[13px] text-[#d70015]">{form.formState.errors.full_name.message}</p>
      ) : null}
      {msg ? <p className="mt-2 text-[13px] text-[#248a3d]">{msg}</p> : null}
      {err ? <p className="mt-2 text-[13px] text-[#d70015]">{err}</p> : null}
    </section>
  );
}
