import { useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { listPrograms, listScopes, ruleSummary } from "../../api/certificates";
import Button from "../../components/ui/Button";
import PageHeader from "../../components/ui/PageHeader";
import { hig } from "../../design/tokens";
import IssuedList from "./IssuedList";
import ManualIssue from "./ManualIssue";
import ProgramEditor from "./ProgramEditor";
import { inputCls } from "./styles";

type Tab = "settings" | "issued" | "manual";
const TABS: { id: Tab; label: string }[] = [
  { id: "settings", label: "Ayarlar" },
  { id: "issued", label: "Verilmişlər" },
  { id: "manual", label: "Əl ilə ver" }
];

export default function CertificatesPage() {
  const [searchParams] = useSearchParams();
  const examFromUrl = Number(searchParams.get("exam") || "0");
  const programFromUrl = Number(searchParams.get("program") || "0");
  const courseFromUrl = searchParams.get("course");
  const tabFromUrl = searchParams.get("tab");
  const scopesQ = useQuery({ queryKey: ["cert-scopes"], queryFn: listScopes });
  const [scopeKey, setScopeKey] = useState<string | null>(courseFromUrl);
  const scopes = scopesQ.data ?? [];
  const scope = scopes.find((s) => String(s.course_id) === scopeKey) ?? scopes[0];
  const courseId = scope?.course_id ?? null;

  const programsQ = useQuery({
    queryKey: ["cert-programs", courseId],
    queryFn: () => listPrograms(courseId),
    enabled: Boolean(scope)
  });
  const [selected, setSelected] = useState<number | "new" | null>(null);
  const [tab, setTab] = useState<Tab>("settings");
  const programs = programsQ.data ?? [];
  const program = typeof selected === "number" ? programs.find((p) => p.id === selected) ?? null : null;

  useEffect(() => {
    if (courseFromUrl) setScopeKey(courseFromUrl);
  }, [courseFromUrl]);

  useEffect(() => {
    if (programFromUrl > 0 && programs.some((p) => p.id === programFromUrl)) {
      setSelected(programFromUrl);
      return;
    }
    if (selected === null && programs.length) setSelected(programs[0]!.id);
  }, [programs, selected, programFromUrl]);

  useEffect(() => {
    if (tabFromUrl === "issued" || tabFromUrl === "manual" || tabFromUrl === "settings") setTab(tabFromUrl);
  }, [tabFromUrl]);

  return (
    <div className="page-container space-y-5 pb-12">
      <PageHeader
        title="Sertifikatlar"
        subtitle="Sertifikatın görünüşü, kimə veriləcəyi (faiz, mövqe, iştirak) və verilmiş sertifikatlar"
      />

      {scopes.length > 1 ? (
        <select
          className={`${inputCls} max-w-md`}
          value={String(courseId)}
          onChange={(e) => {
            setScopeKey(e.target.value);
            setSelected(null);
            setTab("settings");
          }}
        >
          {scopes.map((s) => (
            <option key={String(s.course_id)} value={String(s.course_id)}>
              {s.name}
            </option>
          ))}
        </select>
      ) : null}
      {scopesQ.data && scopes.length === 0 ? (
        <p className="text-[15px] text-[#6e6e73]">Sertifikat bölməsi kursunuz üçün açılmayıb.</p>
      ) : null}

      <div className="flex flex-wrap gap-2">
        {programs.map((p) => (
          <button
            key={p.id}
            type="button"
            onClick={() => {
              setSelected(p.id);
              setTab("settings");
            }}
            className={`${hig.card} min-w-[12rem] px-4 py-3 text-left ${
              selected === p.id ? "ring-2 ring-[#16855a]" : ""
            } ${p.is_active ? "" : "opacity-60"}`}
          >
            <p className="text-[15px] font-semibold text-[#1d1d1f]">{p.name}</p>
            <p className="text-[12px] text-[#6e6e73]">
              {ruleSummary(p)} · {p.issued_count} verilib{p.is_active ? "" : " · deaktiv"}
            </p>
          </button>
        ))}
        {scope ? (
          <Button variant="secondary" className="self-center" onClick={() => setSelected("new")}>
            + Yeni sertifikat
          </Button>
        ) : null}
      </div>

      {selected === "new" ? (
        <ProgramEditor key={`new-${courseId}`} program={null} courseId={courseId} onSaved={(p) => setSelected(p?.id ?? null)} />
      ) : null}

      {program ? (
        <>
          <div className="flex gap-1 rounded-[12px] bg-[#e8e8ed] p-1 sm:w-fit">
            {TABS.map((t) => (
              <button
                key={t.id}
                type="button"
                onClick={() => setTab(t.id)}
                className={`flex-1 rounded-[10px] px-4 py-2 text-[14px] font-semibold ${
                  tab === t.id ? "bg-white text-[#1d1d1f] shadow-sm" : "text-[#6e6e73]"
                }`}
              >
                {t.label}
              </button>
            ))}
          </div>
          {tab === "settings" ? (
            <ProgramEditor
              key={program.id}
              program={program}
              courseId={courseId}
              onSaved={(p) => setSelected(p?.id ?? null)}
            />
          ) : null}
          {tab === "issued" ? <IssuedList programId={program.id} examId={examFromUrl > 0 ? examFromUrl : null} /> : null}
          {tab === "manual" ? <ManualIssue programId={program.id} /> : null}
        </>
      ) : null}
    </div>
  );
}
