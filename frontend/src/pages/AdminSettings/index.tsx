import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useForm } from "react-hook-form";
import axios from "axios";
import { useEffect, useRef, useState } from "react";
import {
  deleteLogo,
  getAdminSettings,
  getAISettings,
  publicLogoPath,
  updateAdminSettings,
  updateAISettings,
  uploadLogo
} from "../../api/settings";
import { getPaymentSettings, updatePaymentSettings } from "../../api/payments";
import {
  RETENTION_MONTH_OPTIONS,
  deleteScanMonth,
  formatBytes,
  getScanStorageStats,
  getStorageCapacity,
  getStorageSettings,
  monthLabelAz,
  purgeExpiredScans,
  updateStorageSettings
} from "../../api/storageAdmin";
import Button from "../../components/ui/Button";
import Card from "../../components/ui/Card";
import PageHeader from "../../components/ui/PageHeader";

type FormValues = { system_name: string; about_text: string; scan_price_per_sheet: number };

const inputClass =
  "w-full min-h-11 rounded-[12px] border-0 bg-[#e8e8ed] px-3.5 text-[15px] text-[#1d1d1f] outline-none placeholder:text-[#8e8e93] focus:ring-4 focus:ring-[#007aff]/20";

const labelClass = "mb-1.5 block text-[13px] font-medium text-[#6e6e73]";

const hintClass = "mb-1.5 text-[13px] text-[#6e6e73]";

const detailsCard = "group overflow-hidden rounded-[20px] bg-white shadow-[0_1px_2px_rgb(0_0_0/0.06)]";

const detailsSummary =
  "flex min-h-11 cursor-pointer list-none items-center justify-between px-6 py-4 text-[17px] font-semibold text-[#1d1d1f] [&::-webkit-details-marker]:hidden";

function errMsg(e: unknown): string {
  if (axios.isAxiosError(e)) {
    const d = e.response?.data as { detail?: string } | undefined;
    if (typeof d?.detail === "string") return d.detail;
  }
  return "Xəta baş verdi.";
}

function usageBarColor(pct: number): string {
  if (pct >= 90) return "bg-red-600";
  if (pct >= 75) return "bg-amber-500";
  return "bg-[#007aff]";
}

export default function AdminSettingsPage() {
  const queryClient = useQueryClient();
  const fileRef = useRef<HTMLInputElement>(null);
  const settingsQuery = useQuery({ queryKey: ["settings", "admin"], queryFn: getAdminSettings });
  const { register, handleSubmit, reset } = useForm<FormValues>({
    defaultValues: { system_name: "", about_text: "", scan_price_per_sheet: 0 }
  });

  useEffect(() => {
    if (settingsQuery.data) {
      reset({
        system_name: settingsQuery.data.system_name,
        about_text: settingsQuery.data.about_text ?? "",
        scan_price_per_sheet: settingsQuery.data.scan_price_per_sheet ?? 0
      });
    }
  }, [settingsQuery.data, reset]);

  const saveMut = useMutation({
    mutationFn: updateAdminSettings,
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["settings", "admin"] });
      await queryClient.invalidateQueries({ queryKey: ["settings", "public"] });
    }
  });

  const logoUploadMut = useMutation({
    mutationFn: uploadLogo,
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["settings", "admin"] });
      await queryClient.invalidateQueries({ queryKey: ["settings", "public"] });
      if (fileRef.current) fileRef.current.value = "";
    }
  });

  const logoDeleteMut = useMutation({
    mutationFn: deleteLogo,
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["settings", "admin"] });
      await queryClient.invalidateQueries({ queryKey: ["settings", "public"] });
    }
  });

  const hasLogo = settingsQuery.data?.has_logo ?? false;

  const aiQ = useQuery({ queryKey: ["settings", "ai"], queryFn: getAISettings });
  const [aiEnabled, setAiEnabled] = useState(true);
  const [aiProvider, setAiProvider] = useState("gemini");
  const [aiModel, setAiModel] = useState("gemini-2.0-flash");
  const [aiApiKey, setAiApiKey] = useState("");
  const [aiBaseUrl, setAiBaseUrl] = useState("");

  useEffect(() => {
    if (aiQ.data) {
      setAiEnabled(aiQ.data.enabled);
      setAiProvider(aiQ.data.provider);
      setAiModel(aiQ.data.model);
      setAiBaseUrl(aiQ.data.base_url);
      setAiApiKey("");
    }
  }, [aiQ.data]);

  const selectedAiProvider = (aiQ.data?.providers ?? []).find((p) => p.id === aiProvider);
  const aiModels = selectedAiProvider?.models?.length
    ? selectedAiProvider.models
    : aiModel
      ? [aiModel]
      : [];

  const aiMut = useMutation({
    mutationFn: () =>
      updateAISettings({
        enabled: aiEnabled,
        provider: aiProvider,
        model: aiModel,
        base_url: aiBaseUrl.trim() || null,
        api_key: aiApiKey.trim() ? aiApiKey.trim() : null
      }),
    onSuccess: async () => {
      setAiApiKey("");
      await queryClient.invalidateQueries({ queryKey: ["settings", "ai"] });
    }
  });

  const payQ = useQuery({ queryKey: ["settings", "payments"], queryFn: getPaymentSettings });
  const [payDriver, setPayDriver] = useState("mock");
  const [walletOn, setWalletOn] = useState(true);
  const [merchantHint, setMerchantHint] = useState("");
  const [payriffMerchantId, setPayriffMerchantId] = useState("");
  const [payriffSecretKey, setPayriffSecretKey] = useState("");
  const [payriffApiBase, setPayriffApiBase] = useState("");
  const [epointPublicKey, setEpointPublicKey] = useState("");
  const [epointPrivateKey, setEpointPrivateKey] = useState("");
  const [kapitalUsername, setKapitalUsername] = useState("");
  const [kapitalPassword, setKapitalPassword] = useState("");
  const [kapitalTestMode, setKapitalTestMode] = useState(true);

  useEffect(() => {
    if (payQ.data) {
      setPayDriver(payQ.data.active_driver);
      setWalletOn(payQ.data.wallet_enabled);
      const mid = payQ.data.config?.merchant_display;
      setMerchantHint(typeof mid === "string" ? mid : "");
      setPayriffMerchantId(payQ.data.payriff?.merchant_id ?? "");
      setPayriffApiBase(payQ.data.payriff?.api_base ?? "");
      setPayriffSecretKey("");
      setEpointPublicKey(payQ.data.epoint?.public_key ?? "");
      setEpointPrivateKey("");
      setKapitalUsername(payQ.data.kapital?.username ?? "");
      setKapitalPassword("");
      setKapitalTestMode(payQ.data.kapital?.test_mode ?? true);
    }
  }, [payQ.data]);

  const payMut = useMutation({
    mutationFn: () =>
      updatePaymentSettings({
        active_driver: payDriver,
        wallet_enabled: walletOn,
        enabled_drivers: [payDriver],
        config: merchantHint.trim() ? { merchant_display: merchantHint.trim() } : {},
        payriff_merchant_id: payriffMerchantId,
        payriff_secret_key: payriffSecretKey.trim() ? payriffSecretKey.trim() : null,
        payriff_api_base: payriffApiBase,
        epoint_public_key: epointPublicKey,
        epoint_private_key: epointPrivateKey.trim() ? epointPrivateKey.trim() : null,
        kapital_username: kapitalUsername,
        kapital_password: kapitalPassword.trim() ? kapitalPassword.trim() : null,
        kapital_test_mode: kapitalTestMode
      }),
    onSuccess: async () => {
      setPayriffSecretKey("");
      setEpointPrivateKey("");
      setKapitalPassword("");
      await queryClient.invalidateQueries({ queryKey: ["settings", "payments"] });
    }
  });

  const storageQ = useQuery({ queryKey: ["settings", "storage"], queryFn: getStorageSettings });
  const statsQ = useQuery({ queryKey: ["settings", "storage-stats"], queryFn: getScanStorageStats });
  const capacityQ = useQuery({
    queryKey: ["settings", "storage-capacity"],
    queryFn: getStorageCapacity,
    refetchInterval: 60_000
  });
  const [retentionOn, setRetentionOn] = useState(true);
  const [retentionMonths, setRetentionMonths] = useState(12);

  useEffect(() => {
    if (storageQ.data) {
      setRetentionOn(storageQ.data.retention_enabled);
      setRetentionMonths(storageQ.data.retention_months);
    }
  }, [storageQ.data]);

  const storageMut = useMutation({
    mutationFn: () =>
      updateStorageSettings({
        retention_enabled: retentionOn,
        retention_months: retentionMonths
      }),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["settings", "storage"] });
    }
  });

  const purgeMut = useMutation({
    mutationFn: () => purgeExpiredScans(false),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["settings", "storage-stats"] });
      await queryClient.invalidateQueries({ queryKey: ["settings", "storage-capacity"] });
    }
  });

  const deleteMonthMut = useMutation({
    mutationFn: ({ year, month }: { year: number; month: number }) => deleteScanMonth(year, month),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["settings", "storage-stats"] });
      await queryClient.invalidateQueries({ queryKey: ["settings", "storage-capacity"] });
    }
  });

  const disk = capacityQ.data?.disk;
  const obj = capacityQ.data?.object_storage;
  const usedPct = disk?.used_percent ?? 0;

  return (
    <div className="page-container space-y-8">
      <PageHeader title="Ayarlar" subtitle="Sistem adı, loqo və skan qiyməti." />

      <section>
        <h2 className="mb-2 px-1 text-[13px] font-semibold text-[#6e6e73]">Ümumi</h2>
        <Card>
          <form
            className="space-y-5"
            onSubmit={handleSubmit((v) =>
              saveMut.mutate({
                system_name: v.system_name,
                about_text: v.about_text,
                scan_price_per_sheet: Number(v.scan_price_per_sheet) || 0
              })
            )}
          >
            <div>
              <label className={labelClass}>Sistem adı</label>
              <input
                className={inputClass}
                placeholder="Məs. Təhsil Mərkəzi OMR"
                {...register("system_name", { required: true })}
              />
            </div>
            <div>
              <label className={labelClass}>Haqqında (app)</label>
              <p className={hintClass}>
                Şagird tətbiqində «Haqqında» səhifəsində göstərilir. Menyu və Haqqında sonunda Powered by MirTech görünür.
              </p>
              <textarea
                rows={8}
                className={`${inputClass} min-h-[160px] py-3`}
                placeholder="Platforma haqqında qısa mətn…"
                {...register("about_text")}
              />
            </div>
            <div>
              <label className={labelClass}>Logo</label>
              <p className={hintClass}>PNG, JPEG və ya WEBP · max 2 MB · təxminən 200–400 px hündürlük.</p>
              <div className="flex flex-wrap items-center gap-4">
                <div className="flex h-24 w-40 items-center justify-center rounded-[12px] bg-[#e8e8ed]">
                  {hasLogo ? (
                    <img
                      src={`${publicLogoPath()}?v=${settingsQuery.dataUpdatedAt ?? 0}`}
                      alt=""
                      className="max-h-20 max-w-[9rem] object-contain"
                    />
                  ) : (
                    <span className="text-[13px] text-[#8e8e93]">Logo yoxdur</span>
                  )}
                </div>
                <div className="flex flex-col gap-2">
                  <input
                    ref={fileRef}
                    type="file"
                    accept="image/png,image/jpeg,image/webp"
                    className="text-[13px] text-[#1d1d1f] file:mr-3 file:min-h-11 file:rounded-[12px] file:border-0 file:bg-[#e8e8ed] file:px-4 file:text-[15px] file:font-semibold file:text-[#1d1d1f] hover:file:bg-[#dcdcde]"
                    onChange={(e) => {
                      const f = e.target.files?.[0];
                      if (f) logoUploadMut.mutate(f);
                    }}
                  />
                  {hasLogo ? (
                    <button
                      type="button"
                      className="text-left text-[15px] font-medium text-[#ff3b30]"
                      disabled={logoDeleteMut.isPending}
                      onClick={() => logoDeleteMut.mutate()}
                    >
                      Logonu sil
                    </button>
                  ) : null}
                </div>
              </div>
              {logoUploadMut.isError ? <p className="mt-3 text-[15px] text-[#ff3b30]">{errMsg(logoUploadMut.error)}</p> : null}
              {logoDeleteMut.isError ? <p className="mt-3 text-[15px] text-[#ff3b30]">{errMsg(logoDeleteMut.error)}</p> : null}
            </div>
            <div>
              <label className={labelClass}>Cavab kartı yoxlama qiyməti (AZN)</label>
              <p className={hintClass}>
                Hər uğurla oxunan cavab kartı üçün kurs balansından tutulur. 0 = pulsuz. Balans kifayət
                etməyəndə skan bloklanır.
              </p>
              <input
                type="number"
                min={0}
                step={0.01}
                className={inputClass}
                {...register("scan_price_per_sheet", { valueAsNumber: true, min: 0 })}
              />
            </div>
            <Button type="submit" disabled={saveMut.isPending || settingsQuery.isLoading}>
              {saveMut.isPending ? "Saxlanılır…" : "Saxla"}
            </Button>
          </form>
          {saveMut.isError ? <p className="mt-3 text-[15px] text-[#ff3b30]">{errMsg(saveMut.error)}</p> : null}
        </Card>
      </section>

      <section className="space-y-3">
        <h2 className="px-1 text-[13px] font-semibold text-[#6e6e73]">Əlavə</h2>

        <details className={detailsCard} open>
          <summary className={detailsSummary}>
            AI (Gemini / OpenAI)
            <span className="text-[15px] font-normal text-[#c7c7cc] transition group-open:rotate-90">›</span>
          </summary>
          <div className="border-t border-[rgb(60_60_67/0.12)] px-6 pb-6 pt-4">
            <p className="text-[15px] text-[#6e6e73]">
              Şagird sual izahı chatı üçün provayder, API açarı və model. Açarlar saxlandıqdan sonra gizlədilir.
            </p>
            {aiQ.isLoading ? (
              <p className="mt-4 text-[15px] text-[#6e6e73]">Yüklənir…</p>
            ) : (
              <>
                <label className="mt-5 flex items-center gap-2 text-[15px] text-[#1d1d1f]">
                  <input type="checkbox" checked={aiEnabled} onChange={(e) => setAiEnabled(e.target.checked)} />
                  AI chat aktiv
                </label>

                <div className="mt-5 grid gap-3 sm:grid-cols-2">
                  {(aiQ.data?.providers ?? []).map((p) => {
                    const selected = aiProvider === p.id;
                    return (
                      <label
                        key={p.id}
                        className={`flex cursor-pointer flex-col gap-2 rounded-[12px] px-3 py-3 text-[15px] transition ${
                          selected ? "bg-[#007aff]/10 ring-2 ring-[#007aff]/30" : "bg-[#e8e8ed] hover:bg-[#dcdcde]"
                        }`}
                      >
                        <span className="flex items-center justify-between gap-2">
                          <span className="font-medium text-[#1d1d1f]">{p.label}</span>
                          <input
                            type="radio"
                            name="ai-provider"
                            checked={selected}
                            onChange={() => {
                              setAiProvider(p.id);
                              setAiModel(p.default_model);
                              setAiBaseUrl(p.default_base_url);
                            }}
                          />
                        </span>
                        <span className="text-[13px] text-[#6e6e73]">
                          Default: {p.default_model}
                        </span>
                      </label>
                    );
                  })}
                </div>

                <div className="mt-6 rounded-[12px] bg-[#f2f2f7] p-4">
                  <div className="flex flex-wrap items-baseline justify-between gap-2">
                    <h3 className="text-[15px] font-semibold text-[#1d1d1f]">
                      {selectedAiProvider?.label || "AI"} açarları
                    </h3>
                    <span className="text-[13px] text-[#6e6e73]">
                      {aiQ.data?.configured ? "Hazır" : "Boş"}
                    </span>
                  </div>
                  <div className="mt-4 grid gap-4 sm:grid-cols-2">
                    <div className="sm:col-span-2">
                      <label className={labelClass}>API Key</label>
                      <input
                        type="password"
                        className={inputClass}
                        autoComplete="new-password"
                        placeholder={
                          aiQ.data?.api_key_hint
                            ? `Saxlanılıb: ${aiQ.data.api_key_hint}`
                            : aiProvider === "gemini"
                              ? "AIza… (Google AI Studio)"
                              : "sk-…"
                        }
                        value={aiApiKey}
                        onChange={(e) => setAiApiKey(e.target.value)}
                      />
                    </div>
                    <div>
                      <label className={labelClass}>Model</label>
                      <select
                        className={inputClass}
                        value={aiModel}
                        onChange={(e) => setAiModel(e.target.value)}
                      >
                        {aiModels.map((m) => (
                          <option key={m} value={m}>
                            {m}
                          </option>
                        ))}
                        {aiModel && !aiModels.includes(aiModel) ? (
                          <option value={aiModel}>{aiModel}</option>
                        ) : null}
                      </select>
                    </div>
                    <div>
                      <label className={labelClass}>API base URL</label>
                      <input
                        className={inputClass}
                        value={aiBaseUrl}
                        onChange={(e) => setAiBaseUrl(e.target.value)}
                        placeholder={selectedAiProvider?.default_base_url || ""}
                      />
                    </div>
                  </div>
                  <p className="mt-3 text-[13px] text-[#6e6e73]">
                    Gemini üçün açarı{" "}
                    <a
                      className="text-[#007aff]"
                      href="https://aistudio.google.com/apikey"
                      target="_blank"
                      rel="noreferrer"
                    >
                      Google AI Studio
                    </a>
                    -dan götürün.
                  </p>
                </div>
              </>
            )}
            <div className="mt-4 flex flex-wrap items-center gap-3">
              <Button type="button" disabled={aiMut.isPending || aiQ.isLoading} onClick={() => aiMut.mutate()}>
                {aiMut.isPending ? "Saxlanılır…" : "AI ayarlarını saxla"}
              </Button>
              {aiQ.data ? (
                <p className="text-[13px] text-[#6e6e73]">
                  {aiQ.data.provider} · {aiQ.data.model}
                  {aiQ.data.configured ? " · açar var" : " · açar yoxdur"}
                </p>
              ) : null}
            </div>
            {aiMut.isError ? <p className="mt-3 text-[15px] text-[#ff3b30]">{errMsg(aiMut.error)}</p> : null}
            {aiMut.isSuccess ? <p className="mt-3 text-[15px] text-[#34c759]">Saxlanıldı.</p> : null}
          </div>
        </details>

        <details className={detailsCard}>
          <summary className={detailsSummary}>
            Ödəniş
            <span className="text-[15px] font-normal text-[#c7c7cc] transition group-open:rotate-90">›</span>
          </summary>
          <div className="border-t border-[rgb(60_60_67/0.12)] px-6 pb-6 pt-4">
            <p className="text-[15px] text-[#6e6e73]">
              Yalnız bir provayder seçin — açarlar seçimdən sonra açılır. Şagird ödənişi saytda (`/biletle/…`).
            </p>
            {payQ.isLoading ? (
              <p className="mt-4 text-[15px] text-[#6e6e73]">Yüklənir…</p>
            ) : (
              <>
                <div className="mt-5 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                  {(payQ.data?.providers ?? []).map((p) => {
                    const selected = payDriver === p.id;
                    return (
                      <label
                        key={p.id}
                        className={`flex cursor-pointer flex-col gap-2 rounded-[12px] px-3 py-3 text-[15px] transition ${
                          selected ? "bg-[#007aff]/10 ring-2 ring-[#007aff]/30" : "bg-[#e8e8ed] hover:bg-[#dcdcde]"
                        }`}
                      >
                        <span className="flex items-center justify-between gap-2">
                          <span className="font-medium text-[#1d1d1f]">{p.label}</span>
                          <input
                            type="radio"
                            name="payment-driver"
                            checked={selected}
                            onChange={() => setPayDriver(p.id)}
                          />
                        </span>
                        <span className="text-[13px] text-[#6e6e73]">
                          {p.id === "mock" || p.id === "offline"
                            ? "Açar tələb olunmur"
                            : p.configured
                              ? "Açarlar hazır"
                              : "Seçin və açarları yazın"}
                        </span>
                      </label>
                    );
                  })}
                </div>

                {payDriver === "payriff" ? (
                  <div className="mt-6 rounded-[12px] bg-[#f2f2f7] p-4">
                    <div className="flex flex-wrap items-baseline justify-between gap-2">
                      <h3 className="text-[15px] font-semibold text-[#1d1d1f]">Payriff açarları</h3>
                      <span className="text-[13px] text-[#6e6e73]">
                        {payQ.data?.payriff_configured ? "Hazır" : "Boş"}
                      </span>
                    </div>
                    <p className="mt-1 text-[13px] text-[#6e6e73]">
                      Payriff kabinetindən götürün. Secret saxlandıqdan sonra gizlədilir.
                    </p>
                    <div className="mt-4 grid gap-4 sm:grid-cols-2">
                      <div>
                        <label className={labelClass}>Merchant ID</label>
                        <input
                          className={inputClass}
                          placeholder="ES… / merchant id"
                          autoComplete="off"
                          value={payriffMerchantId}
                          onChange={(e) => setPayriffMerchantId(e.target.value)}
                        />
                      </div>
                      <div>
                        <label className={labelClass}>Secret Key</label>
                        <input
                          type="password"
                          className={inputClass}
                          placeholder={
                            payQ.data?.payriff?.secret_hint
                              ? `Saxlanılıb: ${payQ.data.payriff.secret_hint}`
                              : "Secret key"
                          }
                          autoComplete="new-password"
                          value={payriffSecretKey}
                          onChange={(e) => setPayriffSecretKey(e.target.value)}
                        />
                      </div>
                      <div className="sm:col-span-2">
                        <label className={labelClass}>API linki</label>
                        <input
                          className={inputClass}
                          placeholder="https://api.payriff.com/api/v3"
                          value={payriffApiBase}
                          onChange={(e) => setPayriffApiBase(e.target.value)}
                        />
                      </div>
                    </div>
                  </div>
                ) : null}

                {payDriver === "epoint" ? (
                  <div className="mt-6 rounded-[12px] bg-[#f2f2f7] p-4">
                    <div className="flex flex-wrap items-baseline justify-between gap-2">
                      <h3 className="text-[15px] font-semibold text-[#1d1d1f]">ePoint açarları</h3>
                      <span className="text-[13px] text-[#6e6e73]">
                        {payQ.data?.epoint_configured ? "Hazır" : "Boş"}
                      </span>
                    </div>
                    <p className="mt-1 text-[13px] text-[#6e6e73]">
                      API: <code className="text-[11px]">https://epoint.az/api/1/request</code>
                    </p>
                    <div className="mt-4 grid gap-4 sm:grid-cols-2">
                      <div>
                        <label className={labelClass}>Public Key</label>
                        <input
                          className={inputClass}
                          placeholder="Public key"
                          autoComplete="off"
                          value={epointPublicKey}
                          onChange={(e) => setEpointPublicKey(e.target.value)}
                        />
                      </div>
                      <div>
                        <label className={labelClass}>Private Key</label>
                        <input
                          type="password"
                          className={inputClass}
                          placeholder={
                            payQ.data?.epoint?.private_hint
                              ? `Saxlanılıb: ${payQ.data.epoint.private_hint}`
                              : "Private key"
                          }
                          autoComplete="new-password"
                          value={epointPrivateKey}
                          onChange={(e) => setEpointPrivateKey(e.target.value)}
                        />
                      </div>
                    </div>
                  </div>
                ) : null}

                {payDriver === "kapital" ? (
                  <div className="mt-6 rounded-[12px] bg-[#f2f2f7] p-4">
                    <div className="flex flex-wrap items-baseline justify-between gap-2">
                      <h3 className="text-[15px] font-semibold text-[#1d1d1f]">Kapital Bank açarları</h3>
                      <span className="text-[13px] text-[#6e6e73]">
                        {payQ.data?.kapital_configured ? "Hazır" : "Boş"}
                      </span>
                    </div>
                    <p className="mt-1 text-[13px] text-[#6e6e73]">
                      Test: <code className="text-[11px]">https://txpgtst.kapitalbank.az/api</code> · Prod:{" "}
                      <code className="text-[11px]">https://e-commerce.kapitalbank.az/api</code>
                    </p>
                    <div className="mt-4 grid gap-4 sm:grid-cols-2">
                      <div>
                        <label className={labelClass}>Username</label>
                        <input
                          className={inputClass}
                          placeholder="HPP username"
                          autoComplete="off"
                          value={kapitalUsername}
                          onChange={(e) => setKapitalUsername(e.target.value)}
                        />
                      </div>
                      <div>
                        <label className={labelClass}>Password</label>
                        <input
                          type="password"
                          className={inputClass}
                          placeholder={
                            payQ.data?.kapital?.password_hint
                              ? `Saxlanılıb: ${payQ.data.kapital.password_hint}`
                              : "Password"
                          }
                          autoComplete="new-password"
                          value={kapitalPassword}
                          onChange={(e) => setKapitalPassword(e.target.value)}
                        />
                      </div>
                      <label className="flex items-center gap-2 text-[15px] text-[#1d1d1f] sm:col-span-2">
                        <input
                          type="checkbox"
                          checked={kapitalTestMode}
                          onChange={(e) => setKapitalTestMode(e.target.checked)}
                        />
                        Test rejimi (txpgtst)
                      </label>
                    </div>
                  </div>
                ) : null}

                {payDriver === "mock" ? (
                  <div className="mt-6 rounded-[12px] bg-[#f2f2f7] px-4 py-3 text-[15px] text-[#6e6e73]">
                    Mock — test ödəniş. Real bank açarı lazım deyil.
                  </div>
                ) : null}
                {payDriver === "offline" ? (
                  <div className="mt-6 rounded-[12px] bg-[#f2f2f7] px-4 py-3 text-[15px] text-[#6e6e73]">
                    Offline — yalnız kassa/əl ilə təsdiq. Online checkout yoxdur.
                  </div>
                ) : null}

                <div className="mt-5 grid gap-4 sm:grid-cols-2">
                  <div>
                    <label className={labelClass}>Merchant etiketi (UI)</label>
                    <input
                      className={inputClass}
                      placeholder="İstəyə bağlı görünən ad"
                      value={merchantHint}
                      onChange={(e) => setMerchantHint(e.target.value)}
                    />
                  </div>
                  <label className="flex items-end gap-2 pb-2 text-[15px] text-[#1d1d1f]">
                    <input type="checkbox" checked={walletOn} onChange={(e) => setWalletOn(e.target.checked)} />
                    Online balans artımı (UI)
                  </label>
                </div>
              </>
            )}
            <div className="mt-4 flex flex-wrap items-center gap-3">
              <Button type="button" disabled={payMut.isPending || payQ.isLoading} onClick={() => payMut.mutate()}>
                {payMut.isPending ? "Saxlanılır…" : "Ödəniş ayarlarını saxla"}
              </Button>
              {payQ.data ? (
                <p className="text-[13px] text-[#6e6e73]">
                  Aktiv: {payDriver}
                  {payQ.data.web_checkout_base ? ` · ${payQ.data.web_checkout_base}` : ""}
                </p>
              ) : null}
            </div>
            {payQ.data && !payQ.data.web_checkout_base ? (
              <p className="mt-3 rounded-[12px] bg-amber-50 px-3 py-2 text-[15px] text-amber-900">
                İctimai sayt ünvanı (`PUBLIC_APP_URL` / `PUBLIC_URL`) təyin olunmayıb. Mobil tətbiqdə «Bilet al»
                localhost-a aça bilər. `.env`-də məsələn <code className="font-mono">PUBLIC_APP_URL=https://bilik.sayt.cam</code>{" "}
                yazıb backend-i yenidən başladın.
              </p>
            ) : null}
            {payQ.data?.web_checkout_base ? (
              <p className="mt-3 text-[13px] text-[#6e6e73]">
                Mobil pay-link bazası:{" "}
                <span className="font-mono text-[#1d1d1f]">{payQ.data.web_checkout_base}</span>
              </p>
            ) : null}
            {payMut.isError ? <p className="mt-3 text-[15px] text-[#ff3b30]">{errMsg(payMut.error)}</p> : null}
            {payMut.isSuccess ? <p className="mt-3 text-[15px] text-[#34c759]">Saxlanıldı.</p> : null}
          </div>
        </details>

        <details className={detailsCard}>
          <summary className={detailsSummary}>
            Saxlama
            <span className="text-[15px] font-normal text-[#c7c7cc] transition group-open:rotate-90">›</span>
          </summary>
          <div className="border-t border-[rgb(60_60_67/0.12)] px-6 pb-6 pt-4">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <p className="max-w-2xl text-[15px] text-[#6e6e73]">
                Skan şəkilləri müddət bitəndə silinir; nəticə balları, düzəlişlər və hesabatlar DB-də qalır.
              </p>
              <Button
                type="button"
                variant="secondary"
                size="sm"
                disabled={capacityQ.isFetching}
                onClick={() => {
                  void capacityQ.refetch();
                  void statsQ.refetch();
                }}
              >
                {capacityQ.isFetching ? "Yenilənir…" : "Yenilə"}
              </Button>
            </div>

            <div className="mt-6">
              <h3 className="text-[13px] font-semibold text-[#6e6e73]">Server yaddaşı</h3>
              {capacityQ.isLoading ? (
                <p className="mt-3 text-[15px] text-[#6e6e73]">Həcm yüklənir…</p>
              ) : capacityQ.isError ? (
                <p className="mt-3 text-[15px] text-[#ff3b30]">{errMsg(capacityQ.error)}</p>
              ) : disk ? (
                <div className="mt-3 space-y-4">
                  <div className="grid gap-3 sm:grid-cols-3">
                    <div className="rounded-[12px] bg-[#f2f2f7] px-4 py-3">
                      <p className="text-[13px] font-medium text-[#6e6e73]">Ümumi</p>
                      <p className="mt-1 text-lg font-semibold tabular-nums text-[#1d1d1f]">
                        {formatBytes(disk.total_bytes)}
                      </p>
                    </div>
                    <div className="rounded-[12px] bg-[#f2f2f7] px-4 py-3">
                      <p className="text-[13px] font-medium text-[#6e6e73]">İstifadə</p>
                      <p className="mt-1 text-lg font-semibold tabular-nums text-[#1d1d1f]">
                        {formatBytes(disk.used_bytes)}
                        <span className="ml-2 text-sm font-normal text-[#6e6e73]">({usedPct}%)</span>
                      </p>
                    </div>
                    <div className="rounded-[12px] bg-[#f2f2f7] px-4 py-3">
                      <p className="text-[13px] font-medium text-[#6e6e73]">Boş</p>
                      <p className="mt-1 text-lg font-semibold tabular-nums text-[#34c759]">
                        {formatBytes(disk.free_bytes)}
                      </p>
                    </div>
                  </div>
                  <div>
                    <div className="mb-1.5 flex justify-between text-[13px] text-[#6e6e73]">
                      <span>Disk doluluğu</span>
                      <span className="tabular-nums">{usedPct}%</span>
                    </div>
                    <div className="h-2.5 overflow-hidden rounded-full bg-[#e8e8ed]">
                      <div
                        className={`h-full rounded-full transition-all ${usageBarColor(usedPct)}`}
                        style={{ width: `${Math.min(100, Math.max(0, usedPct))}%` }}
                      />
                    </div>
                  </div>
                  {obj ? (
                    <div className="grid gap-2 rounded-[12px] bg-[#f2f2f7] px-4 py-3 text-[15px] text-[#1d1d1f] sm:grid-cols-2 lg:grid-cols-4">
                      <div>
                        <span className="text-[13px] text-[#6e6e73]">Skan şəkilləri</span>
                        <p className="font-medium tabular-nums">
                          {formatBytes(obj.scans_bytes)}
                          <span className="ml-1 text-[13px] font-normal text-[#8e8e93]">
                            ({obj.scans_objects} fayl)
                          </span>
                        </p>
                      </div>
                      <div>
                        <span className="text-[13px] text-[#6e6e73]">Digər yükləmələr</span>
                        <p className="font-medium tabular-nums">{formatBytes(obj.other_uploads_bytes)}</p>
                      </div>
                      <div>
                        <span className="text-[13px] text-[#6e6e73]">Hesabatlar</span>
                        <p className="font-medium tabular-nums">{formatBytes(obj.reports_bytes)}</p>
                      </div>
                      <div>
                        <span className="text-[13px] text-[#6e6e73]">Cavab vərəqləri</span>
                        <p className="font-medium tabular-nums">{formatBytes(obj.sheets_bytes)}</p>
                      </div>
                    </div>
                  ) : null}
                </div>
              ) : null}
            </div>

            <div className="mt-8 border-t border-[rgb(60_60_67/0.12)] pt-6">
              <h3 className="text-[13px] font-semibold text-[#6e6e73]">Saxlama siyasəti</h3>
              <p className="mt-1 text-[15px] text-[#6e6e73]">
                Tövsiyə olunan müddət: 12 ay (apellyasiya / audit üçün kifayət edir). 0 ay = avtomatik silmə sönük.
              </p>
              {storageQ.isError ? <p className="mt-3 text-[15px] text-[#ff3b30]">{errMsg(storageQ.error)}</p> : null}
              {storageQ.isLoading ? (
                <p className="mt-4 text-[15px] text-[#6e6e73]">Yüklənir…</p>
              ) : (
                <div className="mt-4 flex flex-col gap-4 rounded-[12px] bg-[#f2f2f7] p-4 sm:flex-row sm:flex-wrap sm:items-end">
                  <label className="flex items-center gap-2.5 text-[15px] font-medium text-[#1d1d1f]">
                    <input
                      type="checkbox"
                      className="h-4 w-4 rounded"
                      checked={retentionOn}
                      onChange={(e) => {
                        const on = e.target.checked;
                        setRetentionOn(on);
                        if (on && retentionMonths === 0) setRetentionMonths(12);
                        if (!on) setRetentionMonths(0);
                      }}
                    />
                    Avtomatik silmə
                  </label>
                  <div>
                    <label className={labelClass}>Saxlama müddəti</label>
                    <select
                      className={`${inputClass} min-w-[220px]`}
                      value={retentionMonths}
                      disabled={!retentionOn}
                      onChange={(e) => {
                        const v = Number(e.target.value);
                        setRetentionMonths(v);
                        setRetentionOn(v > 0);
                      }}
                    >
                      {RETENTION_MONTH_OPTIONS.map((o) => (
                        <option key={o.value} value={o.value}>
                          {o.label}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    <Button type="button" disabled={storageMut.isPending} onClick={() => storageMut.mutate()}>
                      {storageMut.isPending ? "Saxlanılır…" : "Siyasəti saxla"}
                    </Button>
                    <Button
                      type="button"
                      variant="secondary"
                      disabled={purgeMut.isPending || !retentionOn}
                      onClick={() => {
                        if (
                          window.confirm(
                            "Müddəti bitmiş skan şəkilləri indi silinsin?\n\nNəticə balları və hesabatlar qalacaq."
                          )
                        ) {
                          purgeMut.mutate();
                        }
                      }}
                    >
                      {purgeMut.isPending ? "Təmizlənir…" : "İndi təmizlə"}
                    </Button>
                  </div>
                </div>
              )}
              {storageMut.isError ? <p className="mt-3 text-[15px] text-[#ff3b30]">{errMsg(storageMut.error)}</p> : null}
              {storageMut.isSuccess ? (
                <p className="mt-3 text-[15px] text-[#34c759]">Saxlama siyasəti yeniləndi.</p>
              ) : null}
              {purgeMut.isError ? <p className="mt-3 text-[15px] text-[#ff3b30]">{errMsg(purgeMut.error)}</p> : null}
              {purgeMut.isSuccess && purgeMut.data ? (
                <p className="mt-3 text-[15px] text-[#34c759]">
                  Təmizləndi: {purgeMut.data.sessions} sessiya · {purgeMut.data.objects_deleted} obyekt ·{" "}
                  {formatBytes(purgeMut.data.bytes_deleted)}.
                </p>
              ) : null}
            </div>

            <div className="mt-8 border-t border-[rgb(60_60_67/0.12)] pt-6">
              <h3 className="text-[13px] font-semibold text-[#6e6e73]">Aylıq inventar</h3>
              <p className="mt-1 text-[15px] text-[#6e6e73]">Ay üzrə silmə yalnız şəkilləri silir; ballar qorunur.</p>
              <div className="mt-4 overflow-hidden rounded-[12px] bg-[#f2f2f7]">
                <table className="min-w-full text-left text-[15px]">
                  <thead className="text-[13px] text-[#6e6e73]">
                    <tr>
                      <th className="px-3 py-2.5 font-semibold">Dövr</th>
                      <th className="px-3 py-2.5 font-semibold">Session</th>
                      <th className="px-3 py-2.5 font-semibold">Nəticə</th>
                      <th className="px-3 py-2.5 font-semibold">Həcm</th>
                      <th className="px-3 py-2.5 font-semibold text-right">Əməliyyat</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[rgb(60_60_67/0.12)] bg-white">
                    {(statsQ.data ?? []).map((row) => (
                      <tr key={`${row.year}-${row.month}`}>
                        <td className="px-3 py-2.5 font-medium text-[#1d1d1f]">
                          {monthLabelAz(row.month)} {row.year}
                        </td>
                        <td className="px-3 py-2.5 tabular-nums text-[#1d1d1f]">{row.session_count}</td>
                        <td className="px-3 py-2.5 tabular-nums text-[#1d1d1f]">{row.result_count}</td>
                        <td className="px-3 py-2.5 tabular-nums text-[#1d1d1f]">
                          {formatBytes(row.bytes_total)}
                          {row.object_count ? (
                            <span className="ml-1 text-[13px] text-[#8e8e93]">· {row.object_count} fayl</span>
                          ) : null}
                        </td>
                        <td className="px-3 py-2.5 text-right">
                          <button
                            type="button"
                            className="rounded-[12px] px-2 py-1 text-[15px] font-medium text-[#ff3b30] hover:bg-[#ff3b30]/10 disabled:cursor-not-allowed disabled:opacity-40"
                            disabled={deleteMonthMut.isPending || row.bytes_total <= 0}
                            onClick={() => {
                              if (
                                window.confirm(
                                  `${monthLabelAz(row.month)} ${row.year} — skan şəkilləri silinəcək.\n\nNəticə balları qalacaq. Davam edilsin?`
                                )
                              ) {
                                deleteMonthMut.mutate({ year: row.year, month: row.month });
                              }
                            }}
                          >
                            Şəkilləri sil
                          </button>
                        </td>
                      </tr>
                    ))}
                    {!statsQ.isLoading && !(statsQ.data ?? []).length ? (
                      <tr>
                        <td colSpan={5} className="px-3 py-8 text-center text-[#6e6e73]">
                          Skan sessiyası qeydə alınmayıb.
                        </td>
                      </tr>
                    ) : null}
                  </tbody>
                </table>
              </div>
              {statsQ.isLoading ? <p className="mt-2 text-[15px] text-[#6e6e73]">Inventar yüklənir…</p> : null}
              {statsQ.isError ? <p className="mt-2 text-[15px] text-[#ff3b30]">{errMsg(statsQ.error)}</p> : null}
              {deleteMonthMut.isError ? (
                <p className="mt-2 text-[15px] text-[#ff3b30]">{errMsg(deleteMonthMut.error)}</p>
              ) : null}
            </div>
          </div>
        </details>
      </section>
    </div>
  );
}
