import { useForm } from "react-hook-form";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import axios from "axios";
import { useState } from "react";
import { getDemoLogin } from "../../api/demoLogin";
import { bootstrapAdmin, bootstrapStatus, login, me, registerStudent } from "../../api/auth";
import { getPublicSettings, publicLogoPath } from "../../api/settings";
import PoweredByMirTech from "../../components/PoweredByMirTech";
import { useAuthStore } from "../../store/authStore";

type LoginForm = {
  email?: string;
  fin_code?: string;
  password: string;
  full_name?: string;
  student_number?: string;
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
  return "Xəta baş verdi.";
}

export default function LoginPage() {
  const { register, handleSubmit } = useForm<LoginForm>();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const setToken = useAuthStore((s) => s.setToken);
  const setUser = useAuthStore((s) => s.setUser);
  const [mode, setMode] = useState<"login" | "register">("login");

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
      const fin = values.fin_code?.trim().toUpperCase();
      const email = values.email?.trim();
      if (!fin && !email) throw new Error("FIN və ya e-poçt tələb olunur");
      const result = await registerStudent({
        fin_code: fin || undefined,
        email: email || undefined,
        password: values.password,
        full_name: (values.full_name || "").trim(),
        student_number: values.student_number?.trim() || undefined,
      });
      setToken(result.access_token);
      const user = await me();
      setUser(user);
    },
    onSuccess: () => navigate("/")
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

  const needsBootstrap = bootstrapStatusQuery.data?.needs_bootstrap === true;
  const isRegister = mode === "register" && !needsBootstrap;
  const busy = loginMutation.isPending || registerMutation.isPending || bootstrapMutation.isPending;

  const title = needsBootstrap
    ? "İlk administrator"
    : isRegister
      ? "Hesab yarat"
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
        </div>

        <form
          className="space-y-4"
          onSubmit={handleSubmit((v) =>
            isRegister ? registerMutation.mutate(v) : loginMutation.mutate(v)
          )}
        >
          {(needsBootstrap || isRegister) && (
            <div>
              <label className={labelClass}>
                {needsBootstrap ? "Tam ad (ilk quraşdırma)" : "Tam ad"}
              </label>
              <input
                className={inputClass}
                placeholder="Məs. Əli Məmmədov"
                {...register("full_name", { required: isRegister || needsBootstrap })}
              />
            </div>
          )}
          {isRegister ? (
            <div>
              <label className={labelClass}>FIN kodu</label>
              <input
                className={`${inputClass} font-mono uppercase`}
                placeholder="7 simvol (məs. AB12CDE)"
                maxLength={7}
                {...register("fin_code")}
              />
            </div>
          ) : null}
          {isRegister ? (
            <div>
              <label className={labelClass}>OMR kodu (opsional)</label>
              <input
                className={`${inputClass} font-mono`}
                placeholder="6 rəqəm — boşdursa avtomatik"
                maxLength={6}
                {...register("student_number")}
              />
            </div>
          ) : null}
          <div>
            <label className={labelClass}>
              {mode === "login" && !needsBootstrap
                ? "FIN və ya e-poçt"
                : needsBootstrap
                  ? "E-poçt"
                  : "E-poçt (opsional)"}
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
          <div>
            <label className={labelClass}>Şifrə</label>
            <input
              className={inputClass}
              type="password"
              autoComplete={isRegister ? "new-password" : "current-password"}
              {...register("password", { required: true, minLength: 6 })}
            />
          </div>
          <button
            type="submit"
            disabled={busy}
            className="flex w-full min-h-11 items-center justify-center rounded-[12px] bg-[#007aff] text-[17px] font-semibold text-white disabled:opacity-50"
          >
            {loginMutation.isPending || registerMutation.isPending
              ? "Gözləyin…"
              : isRegister
                ? "Qeydiyyatdan keç"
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

        {!needsBootstrap ? (
          <button
            type="button"
            className="mt-3 flex w-full min-h-11 items-center justify-center text-[15px] font-medium text-[#007aff]"
            onClick={() => setMode(isRegister ? "login" : "register")}
          >
            {isRegister ? "Daxil ol" : "Hesab yarat"}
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
        {isRegister ? (
          <p className="mt-4 text-center text-[13px] text-[#8e8e93]">
            FIN və ya e-poçt ilə qeydiyyat. Kurs sizə yazılanda profilinizdə görünəcək.
          </p>
        ) : null}

        {!needsBootstrap && !isRegister && demoQuery.data ? (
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
