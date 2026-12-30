import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { listAreas, listRegions } from "../../../api/regions";
import { fetchStudentAvatar, fetchStudentProfile, updateStudentProfile, uploadStudentAvatar } from "../../../api/studentPortal";

const grades = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11];

export default function StudentCabinetProfile() {
  const qc = useQueryClient();
  const profile = useQuery({ queryKey: ["me-student-profile"], queryFn: fetchStudentProfile });
  const p = profile.data;
  const [photo, setPhoto] = useState("");
  const [edit, setEdit] = useState(false);
  const [name, setName] = useState("");
  const [phone, setPhone] = useState("");
  const [bio, setBio] = useState("");
  const [school, setSchool] = useState("");
  const [regionId, setRegionId] = useState<number | "">("");
  const [areaId, setAreaId] = useState<number | "">("");
  const [grade, setGrade] = useState<number | "">("");
  const [section, setSection] = useState("");
  const [language, setLanguage] = useState("");
  const regions = useQuery({ queryKey: ["regions"], queryFn: listRegions, enabled: edit });
  const areas = useQuery({
    queryKey: ["areas", regionId],
    queryFn: () => listAreas(Number(regionId)),
    enabled: edit && regionId !== "",
  });

  useEffect(() => {
    if (!p?.account.has_avatar) return;
    let url = "";
    fetchStudentAvatar().then((blob) => {
      url = URL.createObjectURL(blob);
      setPhoto(url);
    }).catch(() => setPhoto(""));
    return () => {
      if (url) URL.revokeObjectURL(url);
    };
  }, [p?.account.has_avatar]);

  const save = useMutation({
    mutationFn: () => updateStudentProfile({
      full_name: name.trim(),
      phone: phone.trim(),
      bio: bio.trim(),
      school_name: school.trim(),
      preferred_region_id: regionId === "" ? null : Number(regionId),
      preferred_area_id: areaId === "" ? null : Number(areaId),
      grade_level: grade === "" ? undefined : Number(grade),
      language_section: section || undefined,
      foreign_language: language || undefined,
    }),
    onSuccess: () => {
      setEdit(false);
      qc.invalidateQueries({ queryKey: ["me-student-profile"] });
    },
  });
  const avatar = useMutation({
    mutationFn: (file: File) => uploadStudentAvatar(file),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["me-student-profile"] }),
  });

  if (profile.isLoading) return <p className="p-6 text-sm text-[#5c6b6a]">Yüklənir…</p>;
  if (!p) return <p className="p-6 text-sm text-[#b42318]">Profil yüklənmədi.</p>;

  const initial = (p.account.full_name || p.student.full_name || "Ş").trim().charAt(0).toUpperCase();
  const study = [p.student.grade_level ? `${p.student.grade_level}-ci sinif` : p.account.grade_label, p.student.language_section, p.student.foreign_language]
    .filter(Boolean)
    .join(" · ");

  function openEdit() {
    setName(p!.account.full_name || p!.student.full_name);
    setPhone(p!.account.phone ?? "");
    setBio(p!.account.bio ?? "");
    setSchool(p!.account.school_name ?? "");
    setRegionId(p!.account.preferred_region_id ?? "");
    setAreaId(p!.account.preferred_area_id ?? "");
    setGrade(p!.student.grade_level ?? "");
    setSection(p!.student.language_section ?? "");
    setLanguage(p!.student.foreign_language ?? "");
    setEdit(true);
  }

  return (
    <div className="mx-auto w-full max-w-[720px] px-4 pb-8 pt-3">
      <section className="rounded-[24px] bg-white p-5">
        <div className="flex items-center gap-4">
          <label className="relative h-16 w-16 shrink-0 cursor-pointer overflow-hidden rounded-full bg-[#E6F3F2]">
            {photo ? <img src={photo} alt="" className="h-full w-full object-cover" /> : <span className="flex h-full items-center justify-center text-xl font-bold text-[#0B5F5C]">{initial}</span>}
            <input type="file" accept="image/*" className="hidden" onChange={(e) => e.target.files?.[0] && avatar.mutate(e.target.files[0])} />
          </label>
          <div>
            <h1 className="text-[22px] font-extrabold text-[#14302e]">{p.account.full_name || p.student.full_name}</h1>
            <p className="text-sm text-[#5c6b6a]">{p.account.fin_code || p.account.email}</p>
            {p.account.bio ? <p className="mt-1 text-sm text-[#14302e]">{p.account.bio}</p> : null}
          </div>
        </div>
      </section>

      <section className="mt-4 rounded-[20px] bg-[#0B5F5C] p-4 text-white">
        <p className="text-[13px] text-white/75">Orta</p>
        <p className="text-[32px] font-bold">{p.stats.average_percent != null ? `${p.stats.average_percent}%` : "—"}</p>
        <p className="text-[13px] text-white/80">Ən yaxşı {p.stats.best_percent ?? "—"} · İmtahan {p.stats.distinct_exams} · Cəhd {p.stats.total_attempts}</p>
      </section>

      <div className="mt-4 overflow-hidden rounded-[20px] bg-white">
        {[
          ["/neticelerim", "Nəticələr və analitika", p.results.length ? `${p.results.length} nəticə` : "Hələ nəticə yoxdur"],
          ["/biletlerim", "Biletlərim", `${p.registrations.length} qeydiyyat`],
          ["/sertifikatlar", "Sertifikatlarım", "Sistem və kurs sertifikatları"],
          ["/imtahanlar", "İmtahan kataloqu", "Yeni imtahan tap və al"],
        ].map(([to, title, sub]) => (
          <Link key={to} to={to} className="block border-b border-[#eef3f2] px-4 py-3 last:border-0">
            <p className="font-bold text-[#14302e]">{title}</p>
            <p className="text-[13px] text-[#5c6b6a]">{sub}</p>
          </Link>
        ))}
      </div>

      <section className="mt-4 overflow-hidden rounded-[20px] bg-white">
        <p className="px-4 pt-3 text-[12px] font-bold uppercase tracking-wide text-[#5c6b6a]">Şəxsi məlumat</p>
        {[
          ["Telefon", p.account.phone || "Əlavə edilməyib"],
          ["Məktəb / kurs", p.account.school_name || "Əlavə edilməyib"],
          ["Sinif", study || "Əlavə edilməyib"],
        ].map(([label, value]) => (
          <div key={label} className="border-b border-[#eef3f2] px-4 py-3 last:border-0">
            <p className="text-[12px] text-[#5c6b6a]">{label}</p>
            <p className="font-semibold text-[#14302e]">{value}</p>
          </div>
        ))}
        <button type="button" className="w-full px-4 py-3 text-left font-semibold text-[#0B5F5C]" onClick={openEdit}>
          Məlumatları tamamla
        </button>
      </section>

      {edit ? (
        <form
          className="mt-4 space-y-2 rounded-[20px] bg-white p-4"
          onSubmit={(e) => {
            e.preventDefault();
            save.mutate();
          }}
        >
          <input className="w-full rounded-xl border border-[#d7e3e2] px-3 py-2" value={name} onChange={(e) => setName(e.target.value)} placeholder="Ad" />
          <input className="w-full rounded-xl border border-[#d7e3e2] px-3 py-2" value={phone} onChange={(e) => setPhone(e.target.value)} placeholder="Telefon" />
          <input className="w-full rounded-xl border border-[#d7e3e2] px-3 py-2" value={school} onChange={(e) => setSchool(e.target.value)} placeholder="Məktəb / kurs" />
          <textarea className="w-full rounded-xl border border-[#d7e3e2] px-3 py-2" value={bio} onChange={(e) => setBio(e.target.value)} placeholder="Bio" />
          <select className="w-full rounded-xl border border-[#d7e3e2] px-3 py-2" value={regionId} onChange={(e) => { setRegionId(e.target.value ? Number(e.target.value) : ""); setAreaId(""); }}>
            <option value="">Bölgə</option>
            {(regions.data ?? []).map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}
          </select>
          <select className="w-full rounded-xl border border-[#d7e3e2] px-3 py-2" value={areaId} onChange={(e) => setAreaId(e.target.value ? Number(e.target.value) : "")}>
            <option value="">Ərazi</option>
            {(areas.data ?? []).map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}
          </select>
          <select className="w-full rounded-xl border border-[#d7e3e2] px-3 py-2" value={grade} onChange={(e) => setGrade(e.target.value ? Number(e.target.value) : "")}>
            <option value="">Sinif</option>
            {grades.map((g) => <option key={g} value={g}>{g}-ci sinif</option>)}
          </select>
          <select className="w-full rounded-xl border border-[#d7e3e2] px-3 py-2" value={section} onChange={(e) => setSection(e.target.value)}>
            <option value="">Bölmə</option>
            <option value="az">Azərbaycan</option>
            <option value="rus">Rus</option>
          </select>
          <select className="w-full rounded-xl border border-[#d7e3e2] px-3 py-2" value={language} onChange={(e) => setLanguage(e.target.value)}>
            <option value="">Xarici dil</option>
            <option value="ingilis">İngilis</option>
            <option value="alman">Alman</option>
            <option value="fransiz">Fransız</option>
            <option value="rus">Rus</option>
          </select>
          <button type="submit" className="rounded-xl bg-[#0B5F5C] px-4 py-2 text-sm font-semibold text-white" disabled={save.isPending}>Yadda saxla</button>
          {save.isError ? <p className="text-sm text-[#b42318]">Yadda saxlanmadı.</p> : null}
        </form>
      ) : null}
    </div>
  );
}
