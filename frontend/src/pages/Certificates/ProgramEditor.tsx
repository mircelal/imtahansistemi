import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import {
  deleteProgram,
  deleteProgramBackground,
  FIELD_LABELS,
  openProgramPreview,
  RULE_LABELS,
  RULE_VALUE_LABEL,
  saveProgram,
  uploadProgramBackground,
  type CertificateProgram,
  type ProgramInput,
  type RuleType
} from "../../api/certificates";
import Button from "../../components/ui/Button";
import { hig } from "../../design/tokens";
import { inputCls } from "./styles";

const DEFAULT_FIELDS = Object.keys(FIELD_LABELS);

export function emptyProgram(courseId: number | null): ProgramInput {
  return {
    course_id: courseId,
    name: "Uğur sertifikatı",
    is_active: true,
    rule_type: "percent",
    rule_value: 50,
    title: "SERTİFİKAT",
    subtitle: "UĞUR SERTİFİKATI",
    body_text: null,
    signer_name: null,
    signer_title: null,
    fields: DEFAULT_FIELDS
  };
}

type Props = {
  program: CertificateProgram | null;
  courseId: number | null;
  onSaved: (p: CertificateProgram | null) => void;
};

export default function ProgramEditor({ program, courseId, onSaved }: Props) {
  const qc = useQueryClient();
  const [form, setForm] = useState<ProgramInput>(() => (program ? { ...program } : emptyProgram(courseId)));
  const [msg, setMsg] = useState<string | null>(null);
  const set = <K extends keyof ProgramInput>(k: K, v: ProgramInput[K]) => setForm((f) => ({ ...f, [k]: v }));
  const needsValue = form.rule_type in RULE_VALUE_LABEL;

  const done = (p: CertificateProgram | null, text: string) => {
    setMsg(text);
    void qc.invalidateQueries({ queryKey: ["cert-programs"] });
    void qc.invalidateQueries({ queryKey: ["cert-issued"] });
    onSaved(p);
  };
  const saveMut = useMutation({
    mutationFn: () => saveProgram(program?.id ?? null, { ...form, course_id: courseId }),
    onSuccess: (p) => done(p, "Yadda saxlanıldı. Uyğun şagirdlər yoxlanıldı.")
  });
  const delMut = useMutation({
    mutationFn: () => deleteProgram(program!.id),
    onSuccess: (r) => done(null, r.message)
  });
  const bgMut = useMutation({
    mutationFn: (file: File | null) =>
      file ? uploadProgramBackground(program!.id, file) : deleteProgramBackground(program!.id),
    onSuccess: (p) => done(p, "Fon yeniləndi")
  });
  const err = (saveMut.error || delMut.error || bgMut.error) as { response?: { data?: { detail?: unknown } } } | null;

  return (
    <section className={`${hig.card} space-y-4 p-5`}>
      <div className="grid gap-3 sm:grid-cols-2">
        <label className="text-[13px] text-[#6e6e73]">
          Sertifikatın adı (siyahıda)
          <input className={inputCls} value={form.name} onChange={(e) => set("name", e.target.value)} />
        </label>
        <label className="flex items-end gap-2 pb-3 text-[15px]">
          <input type="checkbox" checked={form.is_active} onChange={(e) => set("is_active", e.target.checked)} />
          Aktiv
        </label>
        <label className="text-[13px] text-[#6e6e73]">
          Kimə verilsin
          <select
            className={inputCls}
            value={form.rule_type}
            onChange={(e) => set("rule_type", e.target.value as RuleType)}
          >
            {Object.entries(RULE_LABELS).map(([k, v]) => (
              <option key={k} value={k}>
                {v}
              </option>
            ))}
          </select>
        </label>
        {needsValue ? (
          <label className="text-[13px] text-[#6e6e73]">
            {RULE_VALUE_LABEL[form.rule_type]}
            <input
              className={inputCls}
              type="number"
              min={0}
              value={form.rule_value ?? ""}
              onChange={(e) => set("rule_value", e.target.value === "" ? null : Number(e.target.value))}
            />
          </label>
        ) : (
          <div />
        )}
        <label className="text-[13px] text-[#6e6e73]">
          Başlıq
          <input className={inputCls} value={form.title} onChange={(e) => set("title", e.target.value)} />
        </label>
        <label className="text-[13px] text-[#6e6e73]">
          Alt başlıq
          <input
            className={inputCls}
            value={form.subtitle ?? ""}
            onChange={(e) => set("subtitle", e.target.value)}
          />
        </label>
        <label className="text-[13px] text-[#6e6e73] sm:col-span-2">
          Mətn (boş qalsa: «uğurlu nəticə göstərdiyinə görə»)
          <input
            className={inputCls}
            value={form.body_text ?? ""}
            onChange={(e) => set("body_text", e.target.value)}
          />
        </label>
        <label className="text-[13px] text-[#6e6e73]">
          İmza sahibi
          <input
            className={inputCls}
            placeholder="məs. Əliyev Əli"
            value={form.signer_name ?? ""}
            onChange={(e) => set("signer_name", e.target.value)}
          />
        </label>
        <label className="text-[13px] text-[#6e6e73]">
          Vəzifəsi
          <input
            className={inputCls}
            placeholder="məs. Direktor"
            value={form.signer_title ?? ""}
            onChange={(e) => set("signer_title", e.target.value)}
          />
        </label>
      </div>

      <div>
        <p className="mb-2 text-[13px] text-[#6e6e73]">Sertifikatda göstərilsin</p>
        <div className="flex flex-wrap gap-2">
          {DEFAULT_FIELDS.map((k) => {
            const on = form.fields.includes(k);
            return (
              <button
                key={k}
                type="button"
                className={`rounded-full px-3 py-1.5 text-[13px] font-medium ${
                  on ? "bg-[#16855a] text-white" : "bg-[#e8e8ed] text-[#1d1d1f]"
                }`}
                onClick={() => set("fields", on ? form.fields.filter((f) => f !== k) : [...form.fields, k])}
              >
                {FIELD_LABELS[k]}
              </button>
            );
          })}
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-3">
        <Button disabled={saveMut.isPending || !form.name.trim()} onClick={() => saveMut.mutate()}>
          {program ? "Yadda saxla" : "Yarat"}
        </Button>
        {program ? (
          <>
            <Button variant="secondary" onClick={() => void openProgramPreview(program.id)}>
              Nümunəyə bax
            </Button>
            <label className="cursor-pointer rounded-[12px] bg-[#e8e8ed] px-4 py-2.5 text-[15px] font-semibold">
              {program.has_background ? "Fonu dəyiş" : "Fon şəkli yüklə"}
              <input
                type="file"
                accept="image/png,image/jpeg"
                className="hidden"
                onChange={(e) => {
                  const f = e.target.files?.[0];
                  if (f) bgMut.mutate(f);
                  e.target.value = "";
                }}
              />
            </label>
            {program.has_background ? (
              <Button variant="ghost" onClick={() => bgMut.mutate(null)}>
                Fonu sil
              </Button>
            ) : null}
            <Button
              variant="danger"
              className="ml-auto"
              disabled={delMut.isPending}
              onClick={() => window.confirm("Bu sertifikat proqramı silinsin?") && delMut.mutate()}
            >
              Sil
            </Button>
          </>
        ) : null}
      </div>
      <p className="text-[12px] text-[#6e6e73]">
        Fon şəkli A4 üfüqi (297×210) olmalıdır; yüklənəndə hazır çərçivə və başlıq çəkilmir, yalnız şagird məlumatları
        yazılır. Mövqe qaydaları imtahanın son nəticəsindən 24 saat sonra tətbiq olunur.
      </p>
      {msg ? <p className="text-[14px] text-[#16855a]">{msg}</p> : null}
      {err ? <p className="text-[14px] text-[#d70015]">{String(err.response?.data?.detail ?? "Xəta baş verdi")}</p> : null}
    </section>
  );
}
