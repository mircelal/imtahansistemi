import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import axios from "axios";
import { useEffect, useMemo, useRef, useState } from "react";
import { useForm } from "react-hook-form";
import { Link, Navigate, useNavigate } from "react-router-dom";
import { listOperators } from "../../api/auth";
import { setupCourse, uploadCourseLogo } from "../../api/courses";
import { getAdminSettings } from "../../api/settings";
import { uploadUserAvatar } from "../../api/users";
import Button from "../../components/ui/Button";
import PageHeader from "../../components/ui/PageHeader";
import { hig } from "../../design/tokens";
import CourseLocationFields from "../CoursePanel/CourseLocationFields";
import CourseMenuPermissionsField from "../CoursePanel/CourseMenuPermissionsField";
import { useAuthStore } from "../../store/authStore";

type ManagerMode = "new" | "existing" | "self";

type CapPreset = "full" | "exam_only" | "check_only" | "reseller" | "custom";

type FormValues = {
  name: string;
  description: string;
  is_active: boolean;
  address: string;
  phone: string;
  email: string;
  map_url: string;
  can_create_own_exams: boolean;
  can_check_answers: boolean;
  can_design_sheets: boolean;
  scan_price_azn: string;
  initial_wallet_azn: string;
  booklet_mode: "named" | "anonymous";
  booklet_unit_price: string;
  manager_mode: ManagerMode;
  manager_user_id: number | "";
  manager_full_name: string;
  manager_email: string;
  manager_password: string;
  manager_phone: string;
};

const fieldClass =
  "min-h-11 w-full rounded-[12px] border-0 bg-[#e8e8ed] px-3.5 text-[17px] text-[#1d1d1f] outline-none placeholder:text-[#8e8e93] focus:bg-white focus:ring-4 focus:ring-[#007aff]/20";

const CAP_PRESETS: {
  id: Exclude<CapPreset, "custom">;
  title: string;
  blurb: string;
  flags: Pick<FormValues, "can_create_own_exams" | "can_check_answers" | "can_design_sheets">;
}[] = [
  {
    id: "full",
    title: "Tam paket",
    blurb: "Öz imtahanı, yoxlama və cavab kartı dizaynı.",
    flags: { can_create_own_exams: true, can_check_answers: true, can_design_sheets: true },
  },
  {
    id: "exam_only",
    title: "İmtahan təşkilatçısı",
    blurb: "İmtahan və kart dizaynı açıq; skanı admin və ya qrantla.",
    flags: { can_create_own_exams: true, can_check_answers: false, can_design_sheets: true },
  },
  {
    id: "check_only",
    title: "Yoxlama məntəqəsi",
    blurb: "Yalnız cavab yoxlaması — imtahan yaratmır, dizayn etmir.",
    flags: { can_create_own_exams: false, can_check_answers: true, can_design_sheets: false },
  },
  {
    id: "reseller",
    title: "Bilet satıcısı",
    blurb: "Yalnız platform imtahanına bilet satır; skan və dizayn bağlı.",
    flags: { can_create_own_exams: false, can_check_answers: false, can_design_sheets: false },
  },
];

const CAP_TOGGLES: {
  key: "can_create_own_exams" | "can_check_answers" | "can_design_sheets";
  title: string;
  desc: string;
  hint: string;
}[] = [
  {
    key: "can_create_own_exams",
    title: "Öz imtahanı təşkil etsin",
    desc: "Kurs daxili imtahan və sessiya yarada bilir.",
    hint: "Bağlıdırsa admin kurs üçün imtahanı özü quraşdırır.",
  },
  {
    key: "can_check_answers",
    title: "Cavab yoxlaması (OMR skan)",
    desc: "Öz imtahanının cavab kartlarını skan edib yoxlayır.",
    hint: "Platform imtahanı üçün ayrıca qrant da lazımdır.",
  },
  {
    key: "can_design_sheets",
    title: "Cavab kartı dizaynı",
    desc: "Öz şablon və stok kart yaradıb redaktə edir.",
    hint: "Bağlıdırsa admin hazır kart təyin edə bilər.",
  },
];

function apiError(err: unknown): string {
  if (err instanceof Error && !axios.isAxiosError(err)) return err.message;
  if (axios.isAxiosError(err)) {
    const d = err.response?.data as { detail?: string | { msg: string }[] } | undefined;
    if (typeof d?.detail === "string") return d.detail;
    if (Array.isArray(d?.detail) && d.detail[0]?.msg) return d.detail[0].msg;
  }
  return "Xəta baş verdi.";
}

function genPassword() {
  const chars = "abcdefghijkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789";
  return Array.from({ length: 10 }, () => chars[Math.floor(Math.random() * chars.length)]).join("");
}

function asBool(v: unknown): boolean {
  if (typeof v === "boolean") return v;
  if (v === "true" || v === "1" || v === 1) return true;
  return false;
}

function matchPreset(v: FormValues): CapPreset {
  for (const p of CAP_PRESETS) {
    if (
      p.flags.can_create_own_exams === asBool(v.can_create_own_exams) &&
      p.flags.can_check_answers === asBool(v.can_check_answers) &&
      p.flags.can_design_sheets === asBool(v.can_design_sheets)
    ) {
      return p.id;
    }
  }
  return "custom";
}

function PhotoWell({
  preview,
  label,
  onPick,
  circle,
}: {
  preview: string | null;
  label: string;
  onPick: (file: File | null) => void;
  circle?: boolean;
}) {
  const inputRef = useRef<HTMLInputElement>(null);
  return (
    <div className="flex flex-col items-center gap-2">
      <button
        type="button"
        onClick={() => inputRef.current?.click()}
        className={`relative flex h-[88px] w-[88px] items-center justify-center overflow-hidden bg-[#e8e8ed] transition hover:bg-[#dcdcde] ${
          circle ? "rounded-full" : "rounded-[22px]"
        }`}
      >
        {preview ? (
          <img src={preview} alt="" className="h-full w-full object-cover" />
        ) : (
          <span className="text-[13px] font-semibold text-[#007aff]">Əlavə et</span>
        )}
      </button>
      <p className="text-[13px] text-[#6e6e73]">{label}</p>
      {preview ? (
        <button type="button" className="text-[13px] text-[#ff3b30]" onClick={() => onPick(null)}>
          Sil
        </button>
      ) : null}
      <input
        ref={inputRef}
        type="file"
        accept="image/png,image/jpeg,image/webp"
        className="hidden"
        onChange={(e) => {
          const f = e.target.files?.[0] ?? null;
          e.target.value = "";
          onPick(f);
        }}
      />
    </div>
  );
}

function CapSwitch({
  checked,
  onChange,
  disabled,
}: {
  checked: boolean;
  onChange: (next: boolean) => void;
  disabled?: boolean;
}) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      disabled={disabled}
      onClick={() => onChange(!checked)}
      className={`relative h-7 w-12 shrink-0 rounded-full transition ${
        checked ? "bg-[#34c759]" : "bg-[#e8e8ed]"
      } ${disabled ? "opacity-50" : ""}`}
    >
      <span
        className={`absolute top-0.5 left-0.5 h-6 w-6 rounded-full bg-white shadow transition ${
          checked ? "translate-x-5" : "translate-x-0"
        }`}
      />
    </button>
  );
}

export default function CourseCreatePage() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const user = useAuthStore((s) => s.user);
  const isAdmin = user?.role === "admin";
  const [logoFile, setLogoFile] = useState<File | null>(null);
  const [avatarFile, setAvatarFile] = useState<File | null>(null);
  const [logoPreview, setLogoPreview] = useState<string | null>(null);
  const [avatarPreview, setAvatarPreview] = useState<string | null>(null);
  const [passwordVisible, setPasswordVisible] = useState(false);
  const [generatedOnce, setGeneratedOnce] = useState(false);
  const [showContacts, setShowContacts] = useState(false);
  const [regionId, setRegionId] = useState<number | "">("");
  const [areaId, setAreaId] = useState<number | "">("");
  const [menuPerms, setMenuPerms] = useState<string[]>([]);

  const { register, handleSubmit, setValue, watch } = useForm<FormValues>({
    defaultValues: {
      name: "",
      description: "",
      is_active: true,
      address: "",
      phone: "",
      email: "",
      map_url: "",
      can_create_own_exams: true,
      can_check_answers: true,
      can_design_sheets: true,
      scan_price_azn: "",
      initial_wallet_azn: "",
      booklet_mode: "anonymous",
      booklet_unit_price: "2",
      manager_mode: isAdmin ? "new" : "self",
      manager_user_id: "",
      manager_full_name: "",
      manager_email: "",
      manager_password: "",
      manager_phone: "",
    },
  });

  const managerMode = watch("manager_mode");
  const watched = watch();
  const activePreset = useMemo(() => matchPreset(watched), [watched]);

  useEffect(() => {
    if (!logoFile) {
      setLogoPreview(null);
      return;
    }
    const url = URL.createObjectURL(logoFile);
    setLogoPreview(url);
    return () => URL.revokeObjectURL(url);
  }, [logoFile]);

  useEffect(() => {
    if (!avatarFile) {
      setAvatarPreview(null);
      return;
    }
    const url = URL.createObjectURL(avatarFile);
    setAvatarPreview(url);
    return () => URL.revokeObjectURL(url);
  }, [avatarFile]);

  const staffQ = useQuery({
    queryKey: ["auth-operators-pool"],
    queryFn: listOperators,
    enabled: isAdmin,
  });

  const settingsQ = useQuery({
    queryKey: ["admin-settings"],
    queryFn: getAdminSettings,
    enabled: isAdmin,
  });

  const globalScanPrice = settingsQ.data?.scan_price_per_sheet ?? 0;

  const managerCandidates = (staffQ.data ?? []).filter(
    (u) => u.role === "manager" || u.role === "admin",
  );

  const applyPreset = (id: CapPreset) => {
    const preset = CAP_PRESETS.find((p) => p.id === id);
    if (!preset) return;
    const opts = { shouldDirty: true, shouldTouch: true } as const;
    setValue("can_create_own_exams", preset.flags.can_create_own_exams, opts);
    setValue("can_check_answers", preset.flags.can_check_answers, opts);
    setValue("can_design_sheets", preset.flags.can_design_sheets, opts);
  };

  const effectiveScanPrice = useMemo(() => {
    const raw = watched.scan_price_azn.trim();
    if (raw === "") return globalScanPrice;
    const n = Number(raw);
    return Number.isFinite(n) ? Math.max(0, n) : globalScanPrice;
  }, [watched.scan_price_azn, globalScanPrice]);

  const createMut = useMutation({
    mutationFn: async (v: FormValues) => {
      const mode: ManagerMode = isAdmin ? v.manager_mode : "self";
      if (mode === "new") {
        if (!v.manager_full_name.trim() || !v.manager_email.trim() || v.manager_password.length < 6) {
          throw new Error("Menecerin adı, e-poçtu və ən azı 6 simvollu şifrə lazımdır");
        }
      }
      if (mode === "existing" && (v.manager_user_id === "" || !v.manager_user_id)) {
        throw new Error("Mövcud menecer seçin");
      }
      if (!v.name.trim()) {
        throw new Error("Kurs adı lazımdır");
      }
      const scanRaw = v.scan_price_azn.trim();
      const scanCents =
        scanRaw === "" || !isAdmin ? null : Math.max(0, Math.round(Number(scanRaw) * 100));
      const walletRaw = v.initial_wallet_azn.trim();
      const walletAmt =
        walletRaw === "" || !isAdmin
          ? null
          : Math.max(0, Number(walletRaw));
      const created = await setupCourse({
        name: v.name.trim(),
        description: v.description.trim() || undefined,
        is_active: isAdmin ? asBool(v.is_active) : true,
        can_create_own_exams: isAdmin ? asBool(v.can_create_own_exams) : false,
        can_check_answers: isAdmin ? asBool(v.can_check_answers) : false,
        can_design_sheets: isAdmin ? asBool(v.can_design_sheets) : false,
        menu_permissions: isAdmin ? menuPerms : [],
        scan_price_cents: Number.isFinite(scanCents as number) ? scanCents : null,
        booklet_mode: isAdmin ? v.booklet_mode : "anonymous",
        booklet_unit_price: isAdmin
          ? Math.max(0, Number(v.booklet_unit_price) || 0)
          : 0,
        address: v.address.trim() || null,
        phone: v.phone.trim() || null,
        email: v.email.trim() || null,
        map_url: v.map_url.trim() || null,
        region_id: regionId === "" ? null : Number(regionId),
        area_id: areaId === "" ? null : Number(areaId),
        initial_wallet_amount:
          walletAmt != null && Number.isFinite(walletAmt) && walletAmt > 0 ? walletAmt : null,
        manager_mode: mode,
        manager_user_id:
          mode === "existing" && v.manager_user_id !== "" ? Number(v.manager_user_id) : undefined,
        manager:
          mode === "new"
            ? {
                full_name: v.manager_full_name.trim(),
                email: v.manager_email.trim(),
                password: v.manager_password,
                phone: v.manager_phone.trim() || undefined,
              }
            : undefined,
      });
      const avatarTarget =
        mode === "self" ? user?.id : mode === "existing" ? Number(v.manager_user_id) : created.manager_id;
      try {
        if (logoFile) await uploadCourseLogo(created.id, logoFile);
        if (avatarFile && avatarTarget) await uploadUserAvatar(avatarTarget, avatarFile);
      } catch {
        /* kurs yarandı — şəkillər paneldən də yüklənə bilər */
      }
      return created;
    },
    onSuccess: async (created) => {
      await queryClient.invalidateQueries({ queryKey: ["courses"] });
      navigate(`/courses/${created.id}`);
    },
  });

  if (user?.role !== "admin") {
    return <Navigate to="/courses" replace />;
  }

  const openCaps = [
    asBool(watched.can_create_own_exams) ? "İmtahan" : null,
    asBool(watched.can_check_answers) ? "Yoxlama" : null,
    asBool(watched.can_design_sheets) ? "Dizayn" : null,
  ].filter(Boolean);

  return (
    <div className="page-container-wide pb-16">
      <Link to="/courses" className="mb-4 inline-flex text-[15px] font-medium text-[#007aff]">
        ‹ Kurslar
      </Link>
      <PageHeader
        title="Yeni kurs"
        subtitle="Profil, əlaqə, menecer və funksiya icazələrini bir axında təyin edin."
      />

      <form
        className="mt-6 grid gap-6 lg:grid-cols-[minmax(0,1fr)_320px]"
        onSubmit={handleSubmit((v) => createMut.mutate(v))}
      >
        <div className="space-y-6">
          {/* Identity */}
          <section className={`${hig.card} p-5 sm:p-6`}>
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <p className={hig.kicker}>1 · Kurs profili</p>
                <h2 className="mt-1 text-[20px] font-semibold tracking-tight text-[#1d1d1f]">
                  Ad və görünüş
                </h2>
              </div>
              {isAdmin ? (
                <label className="inline-flex items-center gap-2 rounded-full bg-[#f2f2f7] px-3 py-1.5 text-[13px] font-medium text-[#1d1d1f]">
                  <CapSwitch
                    checked={asBool(watched.is_active)}
                    onChange={(n) => setValue("is_active", n, { shouldDirty: true, shouldTouch: true })}
                  />
                  {asBool(watched.is_active) ? "Aktiv" : "Qeyri-aktiv"}
                </label>
              ) : null}
            </div>
            <div className="mt-5 flex flex-col items-center sm:flex-row sm:items-start sm:gap-6">
              <PhotoWell preview={logoPreview} label="Logo" onPick={setLogoFile} />
              <div className="mt-4 w-full space-y-3 sm:mt-0">
                <div>
                  <label className="hig-label">Ad</label>
                  <input
                    className={fieldClass}
                    placeholder="Məs. Nəsimi kursu"
                    {...register("name", { required: true })}
                  />
                </div>
                <div>
                  <label className="hig-label">Qısa təsvir</label>
                  <textarea
                    rows={3}
                    className={`${fieldClass} min-h-[88px] resize-none py-2.5 text-[15px]`}
                    placeholder="İxtisas, siniflər, qısa təqdimat…"
                    {...register("description")}
                  />
                </div>
              </div>
            </div>

            <button
              type="button"
              className="mt-5 text-[15px] font-semibold text-[#007aff]"
              onClick={() => setShowContacts((v) => !v)}
            >
              {showContacts ? "Əlaqəni gizlət" : "Əlaqə məlumatı əlavə et"}
            </button>
            <div className="mt-5">
              <p className="hig-label mb-2">Yerləşmə (istəyə bağlı)</p>
              <CourseLocationFields
                regionId={regionId}
                areaId={areaId}
                onRegionChange={setRegionId}
                onAreaChange={setAreaId}
              />
            </div>
            {showContacts ? (
              <div className="mt-4 grid gap-3 sm:grid-cols-2">
                <div className="sm:col-span-2">
                  <label className="hig-label">Ünvan</label>
                  <input className={fieldClass} placeholder="Küçə, bina…" {...register("address")} />
                </div>
                <div>
                  <label className="hig-label">Telefon</label>
                  <input className={fieldClass} placeholder="+994…" {...register("phone")} />
                </div>
                <div>
                  <label className="hig-label">E-poçt</label>
                  <input
                    type="email"
                    className={fieldClass}
                    placeholder="info@kurs.az"
                    {...register("email")}
                  />
                </div>
                <div className="sm:col-span-2">
                  <label className="hig-label">Xəritə linki</label>
                  <input
                    className={fieldClass}
                    placeholder="https://maps.google.com/…"
                    {...register("map_url")}
                  />
                </div>
              </div>
            ) : null}
          </section>

          {/* Manager */}
          <section className={`${hig.card} p-5 sm:p-6`}>
            <p className={hig.kicker}>2 · Menecer</p>
            <h2 className="mt-1 text-[20px] font-semibold tracking-tight text-[#1d1d1f]">
              Kim idarə edəcək?
            </h2>
            {!isAdmin ? (
              <p className="mt-3 text-[15px] leading-snug text-[#6e6e73]">
                Bu kursu siz idarə edəcəksiniz. Admin funksiya icazələrini sonra aça bilər.
              </p>
            ) : (
              <>
                <div className="mt-4 flex gap-1 rounded-[12px] bg-[#e8e8ed] p-1">
                  {(
                    [
                      ["new", "Yeni hesab"],
                      ["existing", "Mövcud"],
                      ["self", "Mən özüm"],
                    ] as const
                  ).map(([id, label]) => (
                    <button
                      key={id}
                      type="button"
                      className={`min-h-10 flex-1 rounded-[10px] px-2 text-[13px] font-semibold transition ${
                        managerMode === id ? "bg-white text-[#1d1d1f] shadow-sm" : "text-[#6e6e73]"
                      }`}
                      onClick={() => setValue("manager_mode", id)}
                    >
                      {label}
                    </button>
                  ))}
                </div>
                <input type="hidden" {...register("manager_mode")} />
              </>
            )}

            {isAdmin && managerMode === "new" ? (
              <div className="mt-5 flex flex-col items-center sm:flex-row sm:items-start sm:gap-6">
                <PhotoWell preview={avatarPreview} label="Profil" onPick={setAvatarFile} circle />
                <div className="mt-4 w-full space-y-3 sm:mt-0">
                  <div>
                    <label className="hig-label">Ad, soyad</label>
                    <input
                      className={fieldClass}
                      placeholder="Menecerin adı"
                      {...register("manager_full_name")}
                    />
                  </div>
                  <div>
                    <label className="hig-label">E-poçt</label>
                    <input
                      type="email"
                      autoComplete="off"
                      className={fieldClass}
                      placeholder="menecer@kurs.az"
                      {...register("manager_email")}
                    />
                  </div>
                  <div>
                    <label className="hig-label">Şifrə</label>
                    <div className="flex gap-2">
                      <input
                        type={passwordVisible ? "text" : "password"}
                        autoComplete="new-password"
                        className={fieldClass}
                        {...register("manager_password")}
                      />
                      <Button
                        type="button"
                        variant="secondary"
                        className="shrink-0"
                        onClick={() => {
                          setValue("manager_password", genPassword());
                          setPasswordVisible(true);
                          setGeneratedOnce(true);
                        }}
                      >
                        Yarat
                      </Button>
                    </div>
                    <button
                      type="button"
                      className="mt-1.5 text-[13px] font-medium text-[#007aff]"
                      onClick={() => setPasswordVisible((v) => !v)}
                    >
                      {passwordVisible ? "Gizlət" : "Göstər"}
                    </button>
                    {generatedOnce ? (
                      <p className="mt-1 text-[13px] leading-snug text-[#6e6e73]">
                        Bu şifrəni menecerə verin — sonra dəyişə bilər.
                      </p>
                    ) : null}
                  </div>
                  <div>
                    <label className="hig-label">Telefon</label>
                    <input
                      className={fieldClass}
                      placeholder="İstəyə bağlı"
                      {...register("manager_phone")}
                    />
                  </div>
                </div>
              </div>
            ) : null}

            {isAdmin && managerMode === "existing" ? (
              <div className="mt-4">
                <label className="hig-label">Menecer seçin</label>
                <select className={fieldClass} {...register("manager_user_id")}>
                  <option value="">Seçin…</option>
                  {managerCandidates.map((u) => (
                    <option key={u.id} value={u.id}>
                      {u.full_name} · {u.email}
                    </option>
                  ))}
                </select>
                <div className="mt-4 flex justify-center">
                  <PhotoWell preview={avatarPreview} label="Profil şəkli" onPick={setAvatarFile} circle />
                </div>
              </div>
            ) : null}

            {!isAdmin || managerMode === "self" ? (
              <div className="mt-4 flex justify-center">
                <PhotoWell preview={avatarPreview} label="Profil şəkli" onPick={setAvatarFile} circle />
              </div>
            ) : null}
          </section>

          {/* Capabilities — admin only */}
          {isAdmin ? (
            <section className={`${hig.card} p-5 sm:p-6`}>
              <p className={hig.kicker}>3 · Funksiya icazələri</p>
              <h2 className="mt-1 text-[20px] font-semibold tracking-tight text-[#1d1d1f]">
                Nə edə bilər?
              </h2>
              <p className="mt-2 text-[14px] leading-snug text-[#6e6e73]">
                Hazır paket seçin və ya hər funksiyanı ayrıca açın. Bilet satışı həmişə mümkündür;
                platform imtahanına skan üçün sonra qrant verilir.
              </p>

              <div className="mt-5 grid gap-2 sm:grid-cols-2">
                {CAP_PRESETS.map((p) => {
                  const selected = activePreset === p.id;
                  return (
                    <button
                      key={p.id}
                      type="button"
                      onClick={() => applyPreset(p.id)}
                      className={`rounded-[16px] border px-4 py-3 text-left transition ${
                        selected
                          ? "border-[#007aff] bg-[#007aff]/08 ring-2 ring-[#007aff]/25"
                          : "border-transparent bg-[#f2f2f7] hover:bg-[#e8e8ed]"
                      }`}
                    >
                      <p className="text-[15px] font-semibold text-[#1d1d1f]">{p.title}</p>
                      <p className="mt-1 text-[13px] leading-snug text-[#6e6e73]">{p.blurb}</p>
                    </button>
                  );
                })}
                <div
                  className={`rounded-[16px] border px-4 py-3 text-left ${
                    activePreset === "custom"
                      ? "border-[#007aff] bg-[#007aff]/08 ring-2 ring-[#007aff]/25"
                      : "border-transparent bg-[#f2f2f7]"
                  }`}
                >
                  <p className="text-[15px] font-semibold text-[#1d1d1f]">Fərdi</p>
                  <p className="mt-1 text-[13px] leading-snug text-[#6e6e73]">
                    Aşağıdakı açarlarla öz kombinasiyanızı seçin.
                  </p>
                </div>
              </div>

              <div className="mt-5 overflow-hidden rounded-[16px] bg-[#f2f2f7]">
                {CAP_TOGGLES.map((t, i) => (
                  <div
                    key={t.key}
                    className={`flex items-start gap-3 px-4 py-3.5 ${
                      i > 0 ? "border-t border-[rgb(60_60_67/0.12)]" : ""
                    }`}
                  >
                    <div className="min-w-0 flex-1">
                      <p className="text-[15px] font-semibold text-[#1d1d1f]">{t.title}</p>
                      <p className="mt-0.5 text-[13px] leading-snug text-[#6e6e73]">{t.desc}</p>
                      <p className="mt-1 text-[12px] text-[#86868b]">{t.hint}</p>
                    </div>
                    <CapSwitch
                      checked={asBool(watched[t.key])}
                      onChange={(n) => setValue(t.key, n, { shouldDirty: true, shouldTouch: true })}
                    />
                  </div>
                ))}
              </div>

              <h3 className="mt-6 text-[17px] font-semibold tracking-tight text-[#1d1d1f]">Menyu icazələri</h3>
              <div className="mt-3">
                <CourseMenuPermissionsField value={menuPerms} onChange={setMenuPerms} />
              </div>
            </section>
          ) : null}

          {/* Booklet registration — admin */}
          {isAdmin ? (
            <section className={`${hig.card} p-5 sm:p-6`}>
              <p className={hig.kicker}>4 · Kitabça qeydiyyatı</p>
              <h2 className="mt-1 text-[20px] font-semibold tracking-tight text-[#1d1d1f]">
                Rejim və qiymət
              </h2>
              <p className="mt-2 text-[14px] leading-snug text-[#6e6e73]">
                Eyni anda yalnız bir rejim aktivdir. Sonradan dəyişə bilərsiniz; köhnə
                qeydiyyatlar silinmir.
              </p>
              <div className="mt-5 grid gap-2 sm:grid-cols-2">
                {(
                  [
                    {
                      id: "anonymous" as const,
                      title: "Adsız",
                      blurb: "Ad məcburi deyil — sinif, bölmə və imtahan növü.",
                    },
                    {
                      id: "named" as const,
                      title: "Adlı",
                      blurb: "Ad, soyad, ata adı və FİN ilə qeydiyyat.",
                    },
                  ] as const
                ).map((opt) => {
                  const selected = watched.booklet_mode === opt.id;
                  return (
                    <button
                      key={opt.id}
                      type="button"
                      onClick={() => setValue("booklet_mode", opt.id)}
                      className={`rounded-[16px] border px-4 py-3 text-left transition ${
                        selected
                          ? "border-[#007aff] bg-[#007aff]/08 ring-2 ring-[#007aff]/25"
                          : "border-transparent bg-[#f2f2f7] hover:bg-[#e8e8ed]"
                      }`}
                    >
                      <p className="text-[15px] font-semibold text-[#1d1d1f]">{opt.title}</p>
                      <p className="mt-1 text-[13px] leading-snug text-[#6e6e73]">{opt.blurb}</p>
                    </button>
                  );
                })}
              </div>
              <input type="hidden" {...register("booklet_mode")} />
              <div className="mt-5 max-w-xs">
                <label className="hig-label">Vahid qiymət (AZN)</label>
                <input
                  type="number"
                  step="0.01"
                  min={0}
                  className={fieldClass}
                  {...register("booklet_unit_price")}
                />
              </div>
            </section>
          ) : null}

          {/* Billing — admin */}
          {isAdmin ? (
            <section className={`${hig.card} p-5 sm:p-6`}>
              <p className={hig.kicker}>5 · Tarif və balans</p>
              <h2 className="mt-1 text-[20px] font-semibold tracking-tight text-[#1d1d1f]">
                Yoxlama qiyməti
              </h2>
              <p className="mt-2 text-[14px] leading-snug text-[#6e6e73]">
                Qlobal qiymət indiki sistemdə{" "}
                <span className="font-semibold tabular-nums text-[#1d1d1f]">
                  {globalScanPrice.toFixed(2)} AZN
                </span>
                /vərəq. Kurs üçün fərqli tarif yazın və ya boş buraxın.
              </p>
              <div className="mt-5 grid gap-4 sm:grid-cols-2">
                <div>
                  <label className="hig-label">Kurs tarifi (AZN / vərəq)</label>
                  <input
                    type="number"
                    step="0.01"
                    min={0}
                    className={fieldClass}
                    placeholder={`Qlobal: ${globalScanPrice.toFixed(2)}`}
                    {...register("scan_price_azn")}
                  />
                  <p className="mt-1.5 text-[12px] text-[#86868b]">
                    Tətbiq olunacaq: {effectiveScanPrice.toFixed(2)} AZN
                  </p>
                </div>
                <div>
                  <label className="hig-label">İlkin balans (AZN)</label>
                  <input
                    type="number"
                    step="0.01"
                    min={0}
                    className={fieldClass}
                    placeholder="0.00"
                    {...register("initial_wallet_azn")}
                  />
                  <p className="mt-1.5 text-[12px] text-[#86868b]">
                    Yaradılandan dərhal kisəyə köçürülür (istəyə bağlı).
                  </p>
                </div>
              </div>
            </section>
          ) : null}

          {createMut.isError ? (
            <p className="text-[15px] text-[#ff3b30]">{apiError(createMut.error)}</p>
          ) : null}

          <div className="lg:hidden">
            <Button type="submit" className="w-full" disabled={createMut.isPending}>
              {createMut.isPending ? "Yaradılır…" : "Kursu yarat"}
            </Button>
          </div>
        </div>

        {/* Sticky summary */}
        <aside className="lg:sticky lg:top-6 lg:self-start">
          <div className={`${hig.card} p-5`}>
            <p className={hig.kicker}>Xülasə</p>
            <h3 className="mt-1 truncate text-[18px] font-semibold text-[#1d1d1f]">
              {watched.name.trim() || "Adsız kurs"}
            </h3>
            {watched.description.trim() ? (
              <p className="mt-1 line-clamp-3 text-[13px] leading-snug text-[#6e6e73]">
                {watched.description.trim()}
              </p>
            ) : null}

            <dl className="mt-4 space-y-3 text-[13px]">
              <div className="flex justify-between gap-3">
                <dt className="text-[#6e6e73]">Status</dt>
                <dd className="font-semibold text-[#1d1d1f]">
                  {asBool(watched.is_active) ? "Aktiv" : "Qeyri-aktiv"}
                </dd>
              </div>
              <div className="flex justify-between gap-3">
                <dt className="text-[#6e6e73]">Menecer</dt>
                <dd className="text-right font-semibold text-[#1d1d1f]">
                  {!isAdmin || managerMode === "self"
                    ? "Siz"
                    : managerMode === "existing"
                      ? "Mövcud hesab"
                      : watched.manager_full_name.trim() || "Yeni hesab"}
                </dd>
              </div>
              {isAdmin ? (
                <>
                  <div>
                    <dt className="text-[#6e6e73]">Açıq funksiyalar</dt>
                    <dd className="mt-1.5 flex flex-wrap gap-1.5">
                      {openCaps.length === 0 ? (
                        <span className="rounded-full bg-[#f2f2f7] px-2.5 py-1 text-[12px] font-medium text-[#6e6e73]">
                          Yalnız bilet
                        </span>
                      ) : (
                        openCaps.map((c) => (
                          <span
                            key={String(c)}
                            className="rounded-full bg-[#007aff]/12 px-2.5 py-1 text-[12px] font-semibold text-[#007aff]"
                          >
                            {c}
                          </span>
                        ))
                      )}
                    </dd>
                  </div>
                  <div className="flex justify-between gap-3">
                    <dt className="text-[#6e6e73]">Kitabça</dt>
                    <dd className="text-right font-semibold text-[#1d1d1f]">
                      {watched.booklet_mode === "named" ? "Adlı" : "Adsız"} ·{" "}
                      {Number(watched.booklet_unit_price || 0).toFixed(2)} AZN
                    </dd>
                  </div>
                  <div className="flex justify-between gap-3">
                    <dt className="text-[#6e6e73]">Yoxlama tarifi</dt>
                    <dd className="font-semibold tabular-nums text-[#1d1d1f]">
                      {effectiveScanPrice.toFixed(2)} AZN
                    </dd>
                  </div>
                  {watched.initial_wallet_azn.trim() && Number(watched.initial_wallet_azn) > 0 ? (
                    <div className="flex justify-between gap-3">
                      <dt className="text-[#6e6e73]">İlkin balans</dt>
                      <dd className="font-semibold tabular-nums text-[#1d1d1f]">
                        {Number(watched.initial_wallet_azn).toFixed(2)} AZN
                      </dd>
                    </div>
                  ) : null}
                </>
              ) : (
                <p className="rounded-[12px] bg-[#f2f2f7] px-3 py-2 text-[12px] leading-snug text-[#6e6e73]">
                  Funksiya icazələri admin tərəfindən açılana qədər bağlı qalacaq.
                </p>
              )}
            </dl>

            <Button
              type="submit"
              className="mt-5 hidden w-full lg:inline-flex"
              disabled={createMut.isPending}
            >
              {createMut.isPending ? "Yaradılır…" : "Kursu yarat"}
            </Button>
          </div>
        </aside>
      </form>
    </div>
  );
}
