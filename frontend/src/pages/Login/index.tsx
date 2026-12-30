import { useForm } from "react-hook-form";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import axios from "axios";
import { useState } from "react";
import { getDemoLogin } from "../../api/demoLogin";
import { bootstrapAdmin, bootstrapStatus, login, me, registerStudent } from "../../api/auth";
import { listAreas, listRegions } from "../../api/regions";
import { getPublicSettings, publicLogoPath } from "../../api/settings";
import PoweredByMirTech from "../../components/PoweredByMirTech";
import { useAuthStore } from "../../store/authStore";

type LoginForm = {
  email?: string;
  fin_code?: string;
  password: string;
  full_name?: string;
  grade_level?: string;
  language_section?: string;
  preferred_region_id?: string;
  preferred_area_id?: string;
};

const inputClass =
  "w-full min-h-11 rounded-[12px] border-0 bg-[#e8e8ed] px-3.5 text-[17px] text-[#1c1c1e] outline-none placeholder:text-[#8e8e93] focus:ring-4 focus:ring-[#007aff]/20";

const labelClass = "mb-1.5 block text-[13px] font-medium text-[#3c3c43]";

function apiErrorMessage(err: unknown): string {
  if (axios.isAxiosError(err)) {
    const detail = err.response?.data as { detail?: string | { msg: string }[] } | undefined;
    if (typeof detail?.detail === "string") return detail.detail;
    if (Array.isArray(detail?.detail) && detail.detail[0]?.msg) return detail.detail[0].msg;
  }
  if (err instanceof Error && err.message) return err.message;
  return "Xəta baş verdi.";
}

export default function LoginPage() {
  const { register, handleSubmit, watch, setValue, reset } = useForm<LoginForm>();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const setToken = useAuthStore((s) => s.setToken);
  const setUser = useAuthStore((s) => s.setUser);
  const [mode, setMode] = useState<"login" | "register">("login");
  const [created, setCreated] = useState<{ token: string; number: string } | null>(null);
  const [copied, setCopied] = useState(false);

  const bootstrapStatusQuery = useQuery({
    queryKey: ["bootstrap-status"],
    queryFn: bootstrapStatus
  });

  const brandingQuery = useQuery({
    queryKey: ["settings", "public"],
    queryFn: getPublicSettings,
    staleTime: 60_000
  });
  const demoQuery = useQuery({
    queryKey: ["public", "demo-login"],
    queryFn: getDemoLogin,
    staleTime: 300_000,
  });
  const systemName = brandingQuery.data?.system_name ?? "OMR imtahan sistemi";
  const hasLogo = brandingQuery.data?.has_logo ?? false;

  const [searchParams] = useSearchParams();
  const nextPath = searchParams.get("next");
  const afterLogin = nextPath && nextPath.startsWith("/bilet/") && !nextPath.startsWith("//") ? nextPath : "/";

  const needsBootstrap = bootstrapStatusQuery.data?.needs_bootstrap === true;
  const isRegister = mode === "register" && !needsBootstrap;
  const regionId = Number(watch("preferred_region_id") || "") || null;

  const regionsQuery = useQuery({
    queryKey: ["regions"],
    queryFn: listRegions,
    enabled: isRegister,
    staleTime: 300_000,
  });
  const areasQuery = useQuery({
    queryKey: ["areas", regionId],
    queryFn: () => listAreas(regionId!),
    enabled: isRegister && regionId != null,
  });

  const loginMutation = useMutation({
    mutationFn: async (values: LoginForm) => {
      const raw = (values.email || values.fin_code || "").trim();
      const upper = raw.toUpperCase();
      const isFin = /^[A-Z0-9]{7}$/.test(upper) && !raw.includes("@");
      const result = await login({
        password: values.password,
        ...(isFin ? { fin_code: upper } : { email: raw }),
      });
      setToken(result.access_token);
      const user = await me();
      setUser(user);
    },
    onSuccess: () => navigate(afterLogin)
  });

  const registerMutation = useMutation({
    mutationFn: async (values: LoginForm) => {
      const fin = (values.fin_code || "").trim().toUpperCase();
      if (fin.length !== 7) throw new Error("FIN 7 simvol olmalıdır");
      const name = (values.full_name || "").trim();
      if (name.length < 2) throw new Error("Adınızı daxil edin");
      const grade = Number(values.grade_level);
      if (!grade) throw new Error("Sinfi seçin");
      const section = values.language_section === "rus" ? "rus" : values.language_section === "az" ? "az" : null;
      if (!section) throw new Error("Bölməni seçin");
      const email = values.email?.trim();
      if (email && !email.includes("@")) throw new Error("Düzgün e-poçt daxil edin");
      const region = Number(values.preferred_region_id || "") || undefined;
      const area = Number(values.preferred_area_id || "") || undefined;
      const result = await registerStudent({
        fin_code: fin,
        email: email || undefined,
        full_name: name,
        grade_level: grade,
        language_section: section,
        preferred_region_id: region,
        preferred_area_id: region ? area : undefined,
      });
      if (!result.student_number) throw new Error("Qeydiyyat alındı, iş nömrəsi gəlmədi");
      return { token: result.access_token, number: result.student_number };
    },
    onSuccess: (data) => {
      setCopied(false);
      setCreated(data);
    },
  });

  const bootstrapMutation = useMutation({
    mutationFn: async (values: LoginForm) => {
      await bootstrapAdmin({
        email: values.email || "",
        full_name: values.full_name || "Admin",
        password: values.password
      });
    },
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["bootstrap-status"] });
    }
  });

  const busy = loginMutation.isPending || registerMutation.isPending || bootstrapMutation.isPending;

  async function enterAfterRegister() {
    if (!created) return;
    setToken(created.token);
    const user = await me();
    setUser(user);
    navigate("/");
  }

  const title = needsBootstrap
    ? "İlk administrator"
    : created
      ? "Hesabınız yaradıldı"
      : isRegister
        ? "Hesab yaradın"
        : systemName || "Daxil ol";

  return (
    <div className="flex min-h-screen flex-col items-center justify-center bg-[#f2f2f7] px-4 py-10">
      <Link
        to="/"
        className="mb-6 inline-flex min-h-11 items-center text-[15px] font-medium text-[#007aff]"
      >
        ← Ana səhifə
      </Link>

      <div className="w-full max-w-md rounded-[20px] bg-white px-6 py-8 shadow-[0_4px_24px_rgba(0,0,0,0.06)] sm:px-8">
        <div className="mb-6 text-center">
          {hasLogo ? (
            <img
              src={`${publicLogoPath()}?v=${brandingQuery.dataUpdatedAt ?? 0}`}
              alt=""
              className="mx-auto h-14 w-auto max-w-[180px] object-contain"
            />
          ) : (
            <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-[16px] bg-[#e8e8ed] text-sm font-semibold text-[#1c1c1e]">
              OMR
            </div>
          )}
          <h1 className="mt-4 text-[28px] font-bold leading-tight tracking-tight text-[#1c1c1e]">
            {title}
          </h1>
          {needsBootstrap ? (
            <p className="mt-1.5 text-[15px] text-[#8e8e93]">İlk administrator yaradın</p>
          ) : null}
          {isRegister && !created ? (
            <p className="mt-1.5 text-[15px] text-[#8e8e93]">
              FIN kodu ilə 1 dəqiqəyə qeydiyyatdan keçin.
            </p>
          ) : null}
        </div>

        {created ? (
          <div className="space-y-4 text-center">
            <p className="text-[15px] leading-relaxed text-[#3c3c43]">
              İş nömrəniz giriş şifrənizdir. Onu yadda saxlayın.
            </p>
            <p className="font-mono text-[32px] font-bold tracking-[0.12em] text-[#1c1c1e]">{created.number}</p>
            <button
              type="button"
              className="text-[15px] font-medium text-[#007aff]"
              onClick={async () => {
                await navigator.clipboard.writeText(created.number);
                setCopied(true);
              }}
            >
              {copied ? "Kopyalandı" : "Kopyala"}
            </button>
            <button
              type="button"
              className="flex w-full min-h-11 items-center justify-center rounded-[12px] bg-[#007aff] text-[17px] font-semibold text-white"
              onClick={() => void enterAfterRegister()}
            >
              Davam et
            </button>
          </div>
        ) : (
          <form
            className="space-y-4"
            onSubmit={handleSubmit((v) =>
              isRegister ? registerMutation.mutate(v) : loginMutation.mutate(v)
            )}
          >
            {isRegister ? (
              <div>
                <label className={labelClass}>FIN kodu</label>
                <input
                  className={`${inputClass} font-mono uppercase`}
                  placeholder="Məs: 1ABC2DE"
                  maxLength={7}
                  autoComplete="off"
                  {...register("fin_code", { required: true, minLength: 7, maxLength: 7 })}
                />
              </div>
            ) : null}
            {(needsBootstrap || isRegister) && (
              <div>
                <label className={labelClass}>
                  {needsBootstrap ? "Tam ad (ilk quraşdırma)" : "Ad, soyad"}
                </label>
                <input
                  className={inputClass}
                  placeholder="Məs. Əli Məmmədov"
                  {...register("full_name", { required: isRegister || needsBootstrap })}
                />
              </div>
            )}
            <div>
              <label className={labelClass}>
                {mode === "login" && !needsBootstrap
                  ? "FIN və ya e-poçt"
                  : needsBootstrap
                    ? "E-poçt"
                    : "E-poçt (istəyə bağlı)"}
              </label>
              {mode === "login" && !needsBootstrap ? (
                <input
                  className={inputClass}
                  placeholder="email@… və ya 7 simvollu FIN"
                  autoComplete="username"
                  {...register("email")}
                />
              ) : (
                <input
                  className={inputClass}
                  type="email"
                  autoComplete="email"
                  {...register("email", { required: needsBootstrap })}
                />
              )}
            </div>
            {isRegister ? (
              <>
                <div>
                  <label className={labelClass}>Sinif</label>
                  <select className={inputClass} {...register("grade_level", { required: true })}>
                    <option value="">Sinfi seçin</option>
                    {Array.from({ length: 11 }, (_, i) => i + 1).map((g) => (
                      <option key={g} value={g}>{g}-ci sinif</option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className={labelClass}>Bölmə</label>
                  <select className={inputClass} {...register("language_section", { required: true })}>
                    <option value="">Bölməni seçin</option>
                    <option value="az">Azərbaycan</option>
                    <option value="rus">Rus</option>
                  </select>
                </div>
                <div>
                  <label className={labelClass}>Bölgə</label>
                  {regionsQuery.isError ? (
                    <p className="text-[13px] text-[#8e8e93]">Bölgələr yüklənmədi — sonra seçə bilərsiniz.</p>
                  ) : (
                    <select
                      className={inputClass}
                      {...register("preferred_region_id", {
                        onChange: () => setValue("preferred_area_id", ""),
                      })}
                    >
                      <option value="">{regionsQuery.isLoading ? "Yüklənir…" : "Seçin (istəyə bağlı)"}</option>
                      {(regionsQuery.data ?? []).map((r) => (
                        <option key={r.id} value={r.id}>{r.name}</option>
                      ))}
                    </select>
                  )}
                </div>
                {regionId != null ? (
                  <div>
                    <label className={labelClass}>Ərazi</label>
                    <select className={inputClass} {...register("preferred_area_id")}>
                      <option value="">{areasQuery.isLoading ? "Yüklənir…" : "Seçin (istəyə bağlı)"}</option>
                      {(areasQuery.data ?? []).map((a) => (
                        <option key={a.id} value={a.id}>{a.name}</option>
                      ))}
                    </select>
                  </div>
                ) : null}
              </>
            ) : null}
            {!isRegister ? (
              <div>
                <label className={labelClass}>Şifrə</label>
                <input
                  className={inputClass}
                  type="password"
                  autoComplete={needsBootstrap ? "new-password" : "current-password"}
                  {...register("password", { required: true, minLength: 6 })}
                />
              </div>
            ) : null}
            <button
              type="submit"
              disabled={busy}
              className="flex w-full min-h-11 items-center justify-center rounded-[12px] bg-[#007aff] text-[17px] font-semibold text-white disabled:opacity-50"
            >
              {loginMutation.isPending || registerMutation.isPending
                ? "Gözləyin…"
                : isRegister
                  ? "Hesab yarat və davam et"
                  : "Daxil ol"}
            </button>
            {needsBootstrap && (
              <button
                type="button"
                className="flex w-full min-h-11 items-center justify-center rounded-[12px] bg-[#e8e8ed] text-[17px] font-semibold text-[#1c1c1e] disabled:opacity-50"
                onClick={handleSubmit((v) => bootstrapMutation.mutate(v))}
                disabled={busy || bootstrapStatusQuery.isFetching}
              >
                {bootstrapMutation.isPending ? "Gözləyin…" : "İlk administrator yarat"}
              </button>
            )}
          </form>
        )}

        {!needsBootstrap && !created ? (
          <button
            type="button"
            className="mt-3 flex w-full min-h-11 items-center justify-center text-[15px] font-medium text-[#007aff]"
            onClick={() => {
              reset();
              setMode(isRegister ? "login" : "register");
            }}
          >
            {isRegister ? "Artıq hesabım var — Giriş" : "Hesab yarat"}
          </button>
        ) : null}

        {loginMutation.isError && (
          <p className="mt-4 text-center text-[13px] text-[#ff3b30]">{apiErrorMessage(loginMutation.error)}</p>
        )}
        {registerMutation.isError && (
          <p className="mt-4 text-center text-[13px] text-[#ff3b30]">{apiErrorMessage(registerMutation.error)}</p>
        )}
        {bootstrapMutation.isError && (
          <p className="mt-4 text-center text-[13px] text-[#ff3b30]">
            {apiErrorMessage(bootstrapMutation.error) === "System already initialized"
              ? "Sistem artıq qurulub — birbaşa daxil olun və ya şifrəni administrator ilə dəyişdirin."
              : apiErrorMessage(bootstrapMutation.error)}
          </p>
        )}
        {bootstrapMutation.isSuccess && (
          <p className="mt-4 text-center text-[13px] text-[#34c759]">Administrator yaradıldı. İndi daxil ola bilərsiniz.</p>
        )}
        {isRegister && !created ? (
          <p className="mt-4 text-center text-[13px] text-[#8e8e93]">
            Şifrə avtomatik yaranan iş nömrəsi olur. Qeydiyyatdan sonra onu yadda saxlayın.
          </p>
        ) : null}

        {!needsBootstrap && !isRegister && !created && demoQuery.data ? (
          <div className="mt-6 rounded-[14px] border border-[#d1d1d6] bg-[#f9f9fb] px-4 py-3.5 text-left">
            <p className="text-[13px] font-semibold text-[#1c1c1e]">Demo şagird (sınaq)</p>
            <p className="mt-1 text-[12px] leading-relaxed text-[#8e8e93]">
              Play Store və kabinet yoxlaması üçün:
            </p>
            <dl className="mt-2 grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-[13px]">
              <dt className="text-[#8e8e93]">FIN</dt>
              <dd className="font-mono font-semibold text-[#1c1c1e]">{demoQuery.data.fin_code}</dd>
              <dt className="text-[#8e8e93]">Şifrə</dt>
              <dd className="font-mono font-semibold text-[#1c1c1e]">{demoQuery.data.password}</dd>
            </dl>
            <Link to="/gizlilik" className="mt-2 inline-block text-[12px] font-medium text-[#007aff]">
              Gizlilik siyasəti →
            </Link>
          </div>
        ) : null}
      </div>

      <p className="mt-8 text-center text-[13px] text-[#8e8e93]">
        <Link to="/gizlilik" className="text-[#007aff]">
          Gizlilik Siyasəti
        </Link>
      </p>
      <PoweredByMirTech variant="login" className="mt-4" />
    </div>
  );
}
