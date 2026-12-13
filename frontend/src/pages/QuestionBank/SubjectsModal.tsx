import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useForm } from "react-hook-form";
import {
  BankSubject,
  createBankSubject,
  deleteBankSubject,
  listBankSubjects,
  updateBankSubject
} from "../../api/questionBank";
import Button from "../../components/ui/Button";
import { hig } from "../../design/tokens";
import { inputClass, labelClass } from "./shared";

type SubjectForm = { name: string; short_code: string; sort_order: number };

export default function SubjectsModal({ onClose }: { onClose: () => void }) {
  const qc = useQueryClient();
  const subjectsQuery = useQuery({
    queryKey: ["bank-subjects"],
    queryFn: () => listBankSubjects(false)
  });
  const subjects = subjectsQuery.data ?? [];

  const subjectForm = useForm<SubjectForm>({
    defaultValues: { name: "", short_code: "", sort_order: 0 }
  });

  const createSubjectMut = useMutation({
    mutationFn: (v: SubjectForm) =>
      createBankSubject({
        name: v.name.trim(),
        short_code: v.short_code.trim() || null,
        sort_order: Number(v.sort_order) || 0,
        is_active: true
      }),
    onSuccess: async () => {
      subjectForm.reset({ name: "", short_code: "", sort_order: 0 });
      await qc.invalidateQueries({ queryKey: ["bank-subjects"] });
    }
  });

  return (
    <div
      className="fixed inset-0 z-50 flex items-end justify-center bg-black/40 p-4 sm:items-center"
      role="dialog"
      aria-modal="true"
      aria-labelledby="bank-subjects-title"
      onClick={onClose}
    >
      <div
        className={`${hig.card} max-h-[90vh] w-full max-w-lg overflow-y-auto p-5 shadow-xl`}
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-start justify-between gap-3">
          <div>
            <h2 id="bank-subjects-title" className="text-[20px] font-semibold tracking-tight text-[#1d1d1f]">
              Fənnlər
            </h2>
            <p className="mt-0.5 text-[13px] text-[#6e6e73]">
              Suallara təyin etmək üçün fənn yaradın. Qısa kod istəyə bağlıdır (məs. RIZ).
            </p>
          </div>
          <button
            type="button"
            className="min-h-11 shrink-0 text-[15px] font-semibold text-[#007aff]"
            onClick={onClose}
          >
            Bağla
          </button>
        </div>

        <form
          className="mt-4 grid gap-2"
          onSubmit={subjectForm.handleSubmit((v) => createSubjectMut.mutate(v))}
        >
          <label className={labelClass}>
            Ad
            <input
              className={inputClass}
              placeholder="məs. Riyaziyyat"
              {...subjectForm.register("name", { required: true })}
            />
          </label>
          <label className={labelClass}>
            Qısa kod
            <input
              className={inputClass}
              placeholder="istəyə bağlı, məs. RIZ"
              {...subjectForm.register("short_code")}
            />
          </label>
          <label className={labelClass}>
            Sıra
            <input
              className={inputClass}
              type="number"
              {...subjectForm.register("sort_order", { valueAsNumber: true })}
            />
          </label>
          {createSubjectMut.isError ? (
            <p className="text-[13px] text-[#ff3b30]">
              {(() => {
                const err = createSubjectMut.error as {
                  response?: { data?: { detail?: unknown } };
                  message?: string;
                };
                const d = err?.response?.data?.detail;
                if (typeof d === "string") return d;
                return err?.message || "Fənn yaradıla bilmədi.";
              })()}
            </p>
          ) : null}
          <Button type="submit" disabled={createSubjectMut.isPending}>
            {createSubjectMut.isPending ? "Əlavə olunur…" : "Fənn əlavə et"}
          </Button>
        </form>

        <div className="mt-5 border-t border-[rgb(60_60_67/0.12)] pt-3">
          {subjectsQuery.isLoading ? (
            <p className="text-[15px] text-[#6e6e73]">Yüklənir…</p>
          ) : subjects.length === 0 ? (
            <p className="py-4 text-center text-[15px] text-[#6e6e73]">Hələ fənn yoxdur. Yuxarıdan əlavə edin.</p>
          ) : (
            <ul className="divide-y divide-[rgb(60_60_67/0.12)]">
              {subjects.map((s) => (
                <SubjectRow
                  key={s.id}
                  subject={s}
                  onChanged={() => {
                    void qc.invalidateQueries({ queryKey: ["bank-subjects"] });
                    void qc.invalidateQueries({ queryKey: ["question-bank"] });
                  }}
                />
              ))}
            </ul>
          )}
        </div>
      </div>
    </div>
  );
}

function SubjectRow({
  subject,
  onChanged
}: {
  subject: BankSubject;
  onChanged: () => void;
}) {
  const [edit, setEdit] = useState(false);
  const qc = useQueryClient();
  const [name, setName] = useState(subject.name);
  const [code, setCode] = useState(subject.short_code ?? "");
  const [active, setActive] = useState(subject.is_active);

  const saveMut = useMutation({
    mutationFn: () =>
      updateBankSubject(subject.id, {
        name: name.trim(),
        short_code: code.trim() || null,
        is_active: active
      }),
    onSuccess: async () => {
      setEdit(false);
      await qc.invalidateQueries({ queryKey: ["bank-subjects"] });
      onChanged();
    }
  });

  const delMut = useMutation({
    mutationFn: () => deleteBankSubject(subject.id),
    onSuccess: async () => {
      await qc.invalidateQueries({ queryKey: ["bank-subjects"] });
      onChanged();
    }
  });

  if (!edit) {
    return (
      <li className="flex items-start justify-between gap-2 py-3">
        <div>
          <div className="font-medium text-[#1d1d1f]">{subject.name}</div>
          <div className="mt-0.5 text-[13px] text-[#6e6e73]">
            {subject.short_code ? `Kod: ${subject.short_code}` : "Kodsuz"}
            {!subject.is_active ? " · qeyri-aktiv" : ""}
          </div>
        </div>
        <div className="flex shrink-0 gap-3">
          <button type="button" className="text-[13px] font-medium text-[#007aff]" onClick={() => setEdit(true)}>
            Redaktə
          </button>
          <button
            type="button"
            className="text-[13px] font-medium text-[#ff3b30]"
            onClick={() => {
              if (window.confirm(`"${subject.name}" silinsin?`)) delMut.mutate();
            }}
          >
            Sil
          </button>
        </div>
      </li>
    );
  }

  return (
    <li className="space-y-2 py-3">
      <input className={`${inputClass} !mt-0`} value={name} onChange={(e) => setName(e.target.value)} />
      <input className={`${inputClass} !mt-0`} value={code} onChange={(e) => setCode(e.target.value)} placeholder="Qısa kod" />
      <label className="flex items-center gap-2 text-[13px] text-[#6e6e73]">
        <input type="checkbox" checked={active} onChange={(e) => setActive(e.target.checked)} />
        Aktiv
      </label>
      <div className="flex gap-2">
        <Button type="button" size="sm" disabled={saveMut.isPending} onClick={() => saveMut.mutate()}>
          Saxla
        </Button>
        <Button type="button" variant="secondary" size="sm" onClick={() => setEdit(false)}>
          Ləğv
        </Button>
      </div>
    </li>
  );
}
