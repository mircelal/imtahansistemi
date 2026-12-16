import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { listExamSessions, getExamSession } from "../../api/examSessions";
import { listAnswerSheetPresets } from "../../api/sheetPresets";
import { listAnswerSheetStocks } from "../../api/sheetStocks";
import PageHeader from "../../components/ui/PageHeader";
import Card from "../../components/ui/Card";
import Button from "../../components/ui/Button";
import Badge from "../../components/ui/Badge";

type Tab = "structure" | "designer";

/**
 * Alət: İmtahan quruluşu — (1) struktur (fənn/blok/kart başlığı), (2) cavab kartı dizayneri.
 */
export default function ExamStructurePage() {
  const [tab, setTab] = useState<Tab>("structure");
  const [sessionId, setSessionId] = useState<number | "">("");

  const sessionsQ = useQuery({ queryKey: ["exam-sessions"], queryFn: () => listExamSessions() });
  const detailQ = useQuery({
    queryKey: ["exam-session", sessionId],
    queryFn: () => getExamSession(Number(sessionId)),
    enabled: sessionId !== "",
  });
  const presetsQ = useQuery({
    queryKey: ["sheet-presets", "structure"],
    queryFn: () => listAnswerSheetPresets(),
    enabled: tab === "designer",
  });
  const stocksQ = useQuery({
    queryKey: ["sheet-stocks", "structure"],
    queryFn: () => listAnswerSheetStocks(),
    enabled: tab === "designer",
  });

  const children = detailQ.data?.children ?? [];
  const hint = useMemo(() => {
    if (!detailQ.data) return null;
    return "Sessiya (Payız imtahanı) format və cavab açarı növə uyğun hazırlanır.";
  }, [detailQ.data]);

  return (
    <div className="page-container-wide space-y-5">
      <PageHeader
        title="İmtahan quruluşu"
        subtitle="Strukturu qurun, sonra ona uyğun cavab kartını dizayn edin."
      />

      <div className="inline-flex rounded-[12px] bg-[#e8e8ed] p-1">
        {(
          [
            { id: "structure" as const, label: "İmtahan strukturu" },
            { id: "designer" as const, label: "Cavab Kartı Dizayneri" },
          ] as const
        ).map((t) => (
          <button
            key={t.id}
            type="button"
            className={`rounded-[10px] px-4 py-2 text-[14px] font-semibold transition ${
              tab === t.id ? "bg-white text-[#1d1d1f] shadow-sm" : "text-[#6e6e73]"
            }`}
            onClick={() => setTab(t.id)}
          >
            {t.label}
          </button>
        ))}
      </div>

      {tab === "structure" ? (
        <Card className="space-y-4">
          <label className="block text-[13px] font-medium text-[#6e6e73]">
            Sessiya
            <select
              className="mt-1 min-h-11 w-full max-w-xl rounded-[12px] border-0 bg-[#e8e8ed] px-3 text-[15px] outline-none focus:bg-white focus:ring-4 focus:ring-[#007aff]/20"
              value={sessionId === "" ? "" : String(sessionId)}
              onChange={(e) => setSessionId(e.target.value ? Number(e.target.value) : "")}
            >
              <option value="">Seçin…</option>
              {(sessionsQ.data ?? []).map((s) => (
                <option key={s.id} value={s.id}>
                  {s.title} · {s.children_count} imtahan
                </option>
              ))}
            </select>
          </label>
          {hint ? <p className="text-[13px] text-[#6e6e73]">{hint}</p> : null}

          {sessionId === "" ? (
            <p className="text-[14px] text-[#8e8e93]">
              Sessiyanı seçin. Fənnlər, şəxsiyyət sahələri, kart başlığı və sual blokları uşaq
              imtahanın redaktəsindədir.
            </p>
          ) : detailQ.isLoading ? (
            <p className="text-[14px] text-[#6e6e73]">Yüklənir…</p>
          ) : (
            <ul className="divide-y divide-slate-100 rounded-xl border border-slate-200 bg-white">
              {children.map((ex) => (
                <li key={ex.id} className="flex flex-wrap items-center justify-between gap-2 px-4 py-3">
                  <div>
                    <p className="font-medium text-[#1d1d1f]">{ex.title}</p>
                    <p className="text-[12px] text-[#6e6e73]">
                      #{ex.id}
                      {ex.grade_level != null ? ` · ${ex.grade_level}-ci` : ""}
                      {ex.language_section ? ` · ${ex.language_section}` : ""}
                      {" · "}
                      {ex.question_count} sual
                    </p>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    <Link
                      to={`/exams/yarat?exam=${ex.id}&wizardStep=0&session=${sessionId}`}
                      className="inline-flex min-h-9 items-center rounded-[10px] bg-[#e8e8ed] px-3 text-[13px] font-semibold text-[#1d1d1f]"
                    >
                      Struktur / fənn
                    </Link>
                    <Link
                      to={`/designer?examId=${ex.id}`}
                      className="inline-flex min-h-9 items-center rounded-[10px] bg-[#007aff] px-3 text-[13px] font-semibold text-white"
                    >
                      Kart dizaynı
                    </Link>
                  </div>
                </li>
              ))}
              {children.length === 0 ? (
                <li className="px-4 py-6 text-center text-[#8e8e93]">Uşaq imtahan yoxdur.</li>
              ) : null}
            </ul>
          )}

          <div className="rounded-[14px] bg-[#f2f2f7] px-4 py-3 text-[13px] text-[#6e6e73]">
            <p className="font-semibold text-[#1d1d1f]">Strukturda olanlar</p>
            <ul className="mt-1 list-disc space-y-0.5 pl-5">
              <li>Cavab kartı — üst başlıq (boşdursa «CAVAB KARTI»)</li>
              <li>Cavab kartı — şəxsiyyət sahələri</li>
              <li>Fənnlər (kod, çəki, üstünlük, formula)</li>
              <li>Sual blokları (fənnə görə aralıqlar; sıra dəyişəndə nömrələr yenilənir)</li>
            </ul>
          </div>
        </Card>
      ) : (
        <div className="space-y-4">
          <Card className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-base font-semibold text-[#1d1d1f]">Cavab Kartı Dizayneri</h2>
              <p className="mt-1 text-[13px] text-[#6e6e73]">
                Struktur saxlanandan sonra kartı redaktə edin. Hazır şablon və stok kartlar aşağıdadır.
              </p>
            </div>
            <Button type="button" onClick={() => (window.location.href = "/designer")}>
              Dizayneri aç
            </Button>
          </Card>

          <Card padding="none" className="overflow-hidden">
            <div className="border-b border-slate-100 px-5 py-3">
              <h3 className="font-semibold text-[#1d1d1f]">Hazır şablonlar</h3>
            </div>
            <ul className="divide-y divide-slate-100">
              {(presetsQ.data ?? []).slice(0, 12).map((p) => (
                <li key={p.id} className="flex items-center justify-between gap-2 px-5 py-3">
                  <span className="font-medium text-[#1d1d1f]">{p.name}</span>
                  <Link
                    to={`/designer?presetId=${p.id}`}
                    className="text-[13px] font-semibold text-[#007aff]"
                  >
                    Redaktə
                  </Link>
                </li>
              ))}
              {!presetsQ.isLoading && (presetsQ.data ?? []).length === 0 ? (
                <li className="px-5 py-6 text-center text-[#8e8e93]">Şablon yoxdur.</li>
              ) : null}
            </ul>
          </Card>

          <Card padding="none" className="overflow-hidden">
            <div className="border-b border-slate-100 px-5 py-3">
              <h3 className="font-semibold text-[#1d1d1f]">Hazır stok kartlar</h3>
            </div>
            <ul className="divide-y divide-slate-100">
              {(stocksQ.data ?? []).slice(0, 12).map((s) => (
                <li key={s.id} className="flex items-center justify-between gap-2 px-5 py-3">
                  <div>
                    <span className="font-medium text-[#1d1d1f]">{s.name}</span>
                    <Badge variant="neutral" className="ml-2">
                      max {s.max_question_count}
                    </Badge>
                  </div>
                  <Link to="/designer" className="text-[13px] font-semibold text-[#007aff]">
                    Hub
                  </Link>
                </li>
              ))}
              {!stocksQ.isLoading && (stocksQ.data ?? []).length === 0 ? (
                <li className="px-5 py-6 text-center text-[#8e8e93]">Stok kart yoxdur.</li>
              ) : null}
            </ul>
          </Card>
        </div>
      )}
    </div>
  );
}
