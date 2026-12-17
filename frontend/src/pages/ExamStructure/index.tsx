import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link, useSearchParams } from "react-router-dom";
import { getExam } from "../../api/exams";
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
  const [params] = useSearchParams();
  const examParam = Number(params.get("exam") || params.get("examId") || "");
  const examId = Number.isFinite(examParam) && examParam > 0 ? examParam : "";

  const examQ = useQuery({
    queryKey: ["exam", examId],
    queryFn: () => getExam(Number(examId)),
    enabled: examId !== "",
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

  const selected = examQ.data ?? null;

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
              key={examId === "" ? "open" : examId}
              examId={examId === "" ? null : Number(examId)}
              onOpenDesigner={() => setTab("designer")}
            />
          </Card>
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
                  "Kart linkləri imtahan seçilməyəndə şablonun özünü açır."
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
