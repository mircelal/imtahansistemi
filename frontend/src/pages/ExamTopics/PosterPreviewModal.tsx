import { useEffect, useState } from "react";
import { downloadPosterPng, fetchPosterHtml, type PosterThemeOption } from "../../api/examTopics";
import { getApiErrorMessage } from "../../api/answerSheets";
import Button from "../../components/ui/Button";

type Props = {
  role: "admin" | "course" | "student";
  packId: number;
  title: string;
  initialTheme: string;
  initialCourseId?: number;
  courses?: { id: number; name: string }[];
  themes: PosterThemeOption[];
  customNote?: string;
  onClose: () => void;
};

export default function PosterPreviewModal({
  role,
  packId,
  title,
  initialTheme,
  initialCourseId,
  courses,
  themes,
  customNote,
  onClose,
}: Props) {
  const [theme, setTheme] = useState(initialTheme || "emerald_gold");
  const [aspect, setAspect] = useState<"post" | "story">("post");
  const [courseId, setCourseId] = useState<number | undefined>(initialCourseId);
  const [html, setHtml] = useState<string>("");
  const [loading, setLoading] = useState(true);
  const [downloading, setDownloading] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setErr(null);
    fetchPosterHtml(role, packId, {
      course_id: courseId,
      theme: role === "student" ? undefined : theme,
      aspect,
      note: role === "course" ? customNote : undefined,
    })
      .then((res) => {
        if (active) setHtml(res);
      })
      .catch((e) => {
        if (active) setErr(getApiErrorMessage(e));
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [role, packId, courseId, theme, aspect, customNote]);

  const handleDownload = async () => {
    setDownloading(true);
    setErr(null);
    try {
      await downloadPosterPng(
        role,
        packId,
        {
          course_id: courseId,
          theme: role === "student" ? undefined : theme,
          aspect,
          note: role === "course" ? customNote : undefined,
        },
        `movzular-${packId}-${aspect}.png`
      );
    } catch (e) {
      setErr(getApiErrorMessage(e));
    } finally {
      setDownloading(false);
    }
  };

  // Scale 1080px poster cleanly into preview box
  const scale = aspect === "story" ? 0.34 : 0.42;
  const boxW = Math.round(1080 * scale);
  const boxH = Math.round((aspect === "story" ? 1920 : 1350) * scale);

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4 backdrop-blur-xs"
      onClick={onClose}
    >
      <div
        className="flex max-h-[94vh] w-full max-w-4xl flex-col overflow-hidden rounded-[20px] bg-white shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 px-5 py-3.5">
          <div>
            <h3 className="text-[16px] font-semibold text-[#1d1d1f]">{title} — Brendli Foto</h3>
            <p className="text-[12px] text-[#6e6e73]">
              Kursun loqosu, ünvanı və əlaqə nömrəsi avtomatik əlavə olunur.
            </p>
          </div>
          <div className="flex items-center gap-2">
            <Button type="button" onClick={handleDownload} disabled={downloading || loading}>
              {downloading ? "Hazırlanır…" : "PNG foto yüklə"}
            </Button>
            <Button type="button" variant="secondary" onClick={onClose}>
              Bağla
            </Button>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-3 border-b border-slate-100 bg-[#f9f9fb] px-5 py-2.5">
          {role === "admin" && courses && courses.length > 0 ? (
            <label className="flex items-center gap-1.5 text-[12px] font-medium text-[#6e6e73]">
              <span>Kurs brendi:</span>
              <select
                value={courseId ?? ""}
                onChange={(e) => setCourseId(e.target.value ? Number(e.target.value) : undefined)}
                className="min-h-9 rounded-[9px] border border-slate-200 bg-white px-2.5 text-[13px] text-[#1d1d1f]"
              >
                <option value="">Platforma (ümumi)</option>
                {courses.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}
                  </option>
                ))}
              </select>
            </label>
          ) : null}

          {role !== "student" ? (
            <div className="flex flex-wrap items-center gap-1.5">
              <span className="text-[12px] font-medium text-[#6e6e73]">Dizayn:</span>
              {themes.map((t) => (
                <button
                  key={t.key}
                  type="button"
                  onClick={() => setTheme(t.key)}
                  className={`rounded-[9px] px-2.5 py-1.5 text-[12px] font-semibold transition ${
                    theme === t.key
                      ? "bg-[#1d1d1f] text-white"
                      : "border border-slate-200 bg-white text-[#1d1d1f] hover:bg-slate-50"
                  }`}
                >
                  {t.label}
                </button>
              ))}
            </div>
          ) : null}

          <div className="ml-auto flex items-center gap-1 rounded-[10px] bg-slate-200/70 p-0.5">
            <button
              type="button"
              onClick={() => setAspect("post")}
              className={`rounded-[8px] px-2.5 py-1 text-[12px] font-semibold ${
                aspect === "post" ? "bg-white text-[#1d1d1f] shadow-xs" : "text-[#6e6e73]"
              }`}
            >
              Post (4:5)
            </button>
            <button
              type="button"
              onClick={() => setAspect("story")}
              className={`rounded-[8px] px-2.5 py-1 text-[12px] font-semibold ${
                aspect === "story" ? "bg-white text-[#1d1d1f] shadow-xs" : "text-[#6e6e73]"
              }`}
            >
              Story (9:16)
            </button>
          </div>
        </div>

        <div className="flex flex-1 items-start justify-center overflow-auto bg-[#e9edf2] p-5">
          {err ? (
            <p className="rounded-[12px] bg-white px-4 py-3 text-[13px] text-[#d70015]">{err}</p>
          ) : loading ? (
            <p className="rounded-[12px] bg-white px-4 py-3 text-[13px] text-[#6e6e73]">
              Poster hazırlanır…
            </p>
          ) : (
            <div
              className="overflow-hidden rounded-[14px] shadow-xl ring-1 ring-black/10"
              style={{ width: boxW, height: boxH, flexShrink: 0 }}
            >
              <iframe
                title="Poster önizləmə"
                srcDoc={html}
                style={{
                  width: 1080,
                  height: aspect === "story" ? 1920 : 1350,
                  transform: `scale(${scale})`,
                  transformOrigin: "top left",
                  border: 0,
                  pointerEvents: "none",
                }}
              />
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
