import { useEffect, useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { listExamSessions, getExamSession } from "../../api/examSessions";
import { listAnswerSheetPresets } from "../../api/sheetPresets";
import { listAnswerSheetStocks } from "../../api/sheetStocks";
import PageHeader from "../../components/ui/PageHeader";
import Card from "../../components/ui/Card";
import Badge from "../../components/ui/Badge";
import ExamStructureEditor from "./ExamStructureEditor";

type Tab = "structure" | "designer";

function designerHref(opts: { examId?: number | ""; presetId?: number | null }) {
  const q = new URLSearchParams();
  if (opts.presetId != null) q.set("presetId", String(opts.presetId));
  if (opts.examId !== "" && opts.examId != null) q.set("examId", String(opts.examId));
  const search = q.toString();
  return search ? `/designer?${search}` : "/designer";
}

/**
 * Alət: İmtahan quruluşu — (1) struktur redaktoru, (2) cavab kartı dizayneri.
 */
export default function ExamStructurePage() {
  const [tab, setTab] = useState<Tab>("structure");
  const [sessionId, setSessionId] = useState<number | "">("");
  const [examId, setExamId] = useState<number | "">("");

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
  const selected = children.find((ex) => ex.id === examId) ?? null;
  const hint = useMemo(() => {
    if (!detailQ.data) return null;
    return "Sessiya (Payız imtahanı format və cavab açarı növə uyğun hazırlanır.)";
  }, [detailQ.data]);

  useEffect(() => {
    if (sessionId === "" || detailQ.data?.id !== sessionId) return;
    const kids = detailQ.data.children ?? [];
    if (kids.length === 1) {
      setExamId(kids[0].id);
      return;
    }
    setExamId((current) => (current !== "" && kids.some((ex) => ex.id === current) ? current : ""));
  }, [detailQ.data, sessionId]);

  const presets = presetsQ.data ?? [];
  const stocks = stocksQ.data ?? [];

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
        ).map((item) => (
          <button
            key={item.id}
            type="button"
            className={`rounded-[10px] px-4 py-2 text-[14px] font-semibold transition ${
              tab === item.id ? "bg-white text-[#1d1d1f] shadow-sm" : "text-[#6e6e73]"
            }`}
            onClick={() => setTab(item.id)}
          >
            {item.label}
          </button>
        ))}
      </div>

      {tab === "structure" ? (
        <div className="space-y-4">
          <Card className="space-y-4">
            <div className="grid gap-3 sm:grid-cols-2">
              <label className="block text-[13px] font-medium text-[#6e6e73]">
                Sessiya
                <select
                  className="mt-1 min-h-11 w-full rounded-[12px] border-0 bg-[#e8e8ed] px-3 text-[15px] text-[#1d1d1f] outline-none focus:bg-white focus:ring-4 focus:ring-[#007aff]/20"
                  value={sessionId === "" ? "" : String(sessionId)}
                  onChange={(e) => {
                    setSessionId(e.target.value ? Number(e.target.value) : "");
                    setExamId("");
                  }}
                >
                  <option value="">Seçin…</option>
                  {(sessionsQ.data ?? []).map((session) => (
                    <option key={session.id} value={session.id}>
                      {session.title} · {session.children_count} imtahan
                    </option>
                  ))}
                </select>
              </label>
              <label className="block text-[13px] font-medium text-[#6e6e73]">
                Uşaq imtahan
                <select
                  className="mt-1 min-h-11 w-full rounded-[12px] border-0 bg-[#e8e8ed] px-3 text-[15px] text-[#1d1d1f] outline-none focus:bg-white focus:ring-4 focus:ring-[#007aff]/20 disabled:opacity-50"
                  value={examId === "" ? "" : String(examId)}
                  disabled={sessionId === ""}
                  onChange={(e) => setExamId(e.target.value ? Number(e.target.value) : "")}
                >
                  <option value="">Seçin…</option>
                  {children.map((ex) => (
                    <option key={ex.id} value={ex.id}>
                      {ex.title}
                      {ex.grade_level != null ? ` · ${ex.grade_level}-ci` : ""}
                      {` · ${ex.question_count} sual`}
                    </option>
                  ))}
                </select>
              </label>
            </div>
            {hint ? <p className="text-[13px] text-[#6e6e73]">{hint}</p> : null}
            {selected?.exam_category ? (
              <p className="text-[13px] text-[#6e6e73]">
                Seçilmiş imtahan növü: {selected.exam_category}. Format və cavab açarı bu növə uyğun hazırlanır.
              </p>
            ) : null}
          </Card>

          {sessionId !== "" && detailQ.isLoading ? (
            <Card>
              <p className="text-[14px] text-[#6e6e73]">Yüklənir…</p>
            </Card>
          ) : sessionId !== "" && children.length === 0 ? (
            <Card>
              <p className="text-[14px] text-[#8e8e93]">Uşaq imtahan yoxdur.</p>
            </Card>
          ) : examId === "" ? (
            <Card>
              <p className="text-[14px] text-[#8e8e93]">
                Sessiya və imtahan seçin — başlıq, şəxsiyyət, fənn və sual bloklarını burada redaktə
                edəcəksiniz.
              </p>
            </Card>
          ) : (
            <Card className="space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h2 className="text-base font-semibold text-[#1d1d1f]">Struktur redaktoru</h2>
                <Link
                  to={designerHref({ examId })}
                  className="inline-flex min-h-9 items-center rounded-[12px] px-3 text-[13px] font-semibold text-[#007aff] hover:bg-[#007aff]/10"
                >
                  Kart dizaynına keç →
                </Link>
              </div>
              <ExamStructureEditor
                key={examId}
                examId={Number(examId)}
                onOpenDesigner={() => setTab("designer")}
              />
            </Card>
          )}
        </div>
      ) : (
        <div className="space-y-4">
          <Card className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-[17px] font-semibold text-[#1d1d1f]">Cavab Kartı Dizayneri</h2>
              <p className="mt-1 max-w-2xl text-[13px] leading-snug text-[#6e6e73]">
                Struktur saxlanandan sonra kartı redaktə edin. Hazır şablon və stok kartlar aşağıdadır.
                Boş başlıq kartda «CAVAB KARTI» kimi qalır.
              </p>
              <p className="mt-2 text-[13px] text-[#6e6e73]">
                {examId !== "" ? (
                  <>
                    Seçilmiş imtahan:{" "}
                    <span className="font-semibold text-[#1d1d1f]">{selected?.title ?? `#${examId}`}</span>
                    {" — "}
                    linklərə <span className="font-mono text-[12px]">examId={examId}</span> əlavə olunur.
                  </>
                ) : (
                  "İmtahan strukturu tabında sessiya və uşaq imtahan seçin — dizayner linklərinə examId düşsün."
                )}
              </p>
            </div>
            <Link
              to={designerHref({ examId })}
              className="inline-flex min-h-11 items-center rounded-[12px] bg-[#007aff] px-4 text-[15px] font-semibold text-white hover:bg-[#0066d6]"
            >
              Dizayneri aç
            </Link>
          </Card>

          <Card padding="none" className="overflow-hidden">
            <div className="flex items-center justify-between border-b border-[#e8e8ed] px-5 py-3">
              <h3 className="font-semibold text-[#1d1d1f]">Hazır şablonlar</h3>
              <Badge variant="info">{presets.length}</Badge>
            </div>
            <ul className="max-h-[420px] divide-y divide-[#e8e8ed] overflow-auto">
              {presets.map((preset) => (
                <li key={preset.id} className="flex items-center justify-between gap-3 px-5 py-3">
                  <div className="min-w-0">
                    <p className="truncate font-medium text-[#1d1d1f]">{preset.name}</p>
                    {preset.description ? (
                      <p className="truncate text-[12px] text-[#6e6e73]">{preset.description}</p>
                    ) : null}
                  </div>
                  <Link
                    to={designerHref({ examId, presetId: preset.id })}
                    className="inline-flex min-h-9 shrink-0 items-center rounded-[12px] px-3 text-[13px] font-semibold text-[#007aff] hover:bg-[#007aff]/10"
                  >
                    Redaktə
                  </Link>
                </li>
              ))}
              {presetsQ.isLoading ? (
                <li className="px-5 py-6 text-center text-[#6e6e73]">Yüklənir…</li>
              ) : null}
              {!presetsQ.isLoading && presets.length === 0 ? (
                <li className="px-5 py-6 text-center text-[#8e8e93]">Şablon yoxdur.</li>
              ) : null}
            </ul>
          </Card>

          <Card padding="none" className="overflow-hidden">
            <div className="flex items-center justify-between border-b border-[#e8e8ed] px-5 py-3">
              <h3 className="font-semibold text-[#1d1d1f]">Hazır stok kartlar</h3>
              <Badge variant="info">{stocks.length}</Badge>
            </div>
            <ul className="max-h-[420px] divide-y divide-[#e8e8ed] overflow-auto">
              {stocks.map((stock) => (
                <li key={stock.id} className="flex items-center justify-between gap-3 px-5 py-3">
                  <div className="min-w-0">
                    <span className="font-medium text-[#1d1d1f]">{stock.name}</span>
                    <Badge variant="neutral" className="ml-2">
                      max {stock.max_question_count}
                    </Badge>
                  </div>
                  <Link
                    to={designerHref({ examId, presetId: stock.layout_preset_id })}
                    className="inline-flex min-h-9 shrink-0 items-center rounded-[12px] px-3 text-[13px] font-semibold text-[#007aff] hover:bg-[#007aff]/10"
                  >
                    Redaktə
                  </Link>
                </li>
              ))}
              {stocksQ.isLoading ? (
                <li className="px-5 py-6 text-center text-[#6e6e73]">Yüklənir…</li>
              ) : null}
              {!stocksQ.isLoading && stocks.length === 0 ? (
                <li className="px-5 py-6 text-center text-[#8e8e93]">Stok kart yoxdur.</li>
              ) : null}
            </ul>
          </Card>
        </div>
      )}
    </div>
  );
}
