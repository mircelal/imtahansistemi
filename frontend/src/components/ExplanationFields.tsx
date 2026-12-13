import { uploadQuestionMedia } from "../api/questionMedia";

type Props = {
  text: string;
  audioUrl: string;
  videoUrl: string;
  onChange: (next: { text: string; audioUrl: string; videoUrl: string }) => void;
  busy?: boolean;
  onBusy?: (v: boolean) => void;
  onError?: (msg: string | null) => void;
};

export default function ExplanationFields({
  text,
  audioUrl,
  videoUrl,
  onChange,
  busy,
  onBusy,
  onError
}: Props) {
  const upload = async (file: File, kind: "audio" | "video") => {
    onBusy?.(true);
    onError?.(null);
    try {
      const res = await uploadQuestionMedia(file);
      if (kind === "audio") onChange({ text, audioUrl: res.url, videoUrl });
      else onChange({ text, audioUrl, videoUrl: res.url });
    } catch (e) {
      onError?.(e instanceof Error ? e.message : "Yüklənmədi");
    } finally {
      onBusy?.(false);
    }
  };

  return (
    <div className="mt-4 space-y-3 rounded-xl border border-slate-200 p-3">
      <p className="text-sm font-semibold text-slate-800">İzah (şagird nəticədən sonra görür)</p>
      <label className="block text-xs font-medium text-slate-600">
        Mətn izahı
        <textarea
          className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
          rows={4}
          value={text}
          disabled={busy}
          onChange={(e) => onChange({ text: e.target.value, audioUrl, videoUrl })}
          placeholder="Sualın ətraflı izahı…"
        />
      </label>
      <div className="grid gap-3 sm:grid-cols-2">
        <label className="block text-xs font-medium text-slate-600">
          Audio izah
          <input
            type="file"
            accept="audio/*"
            className="mt-1 block w-full text-xs"
            disabled={busy}
            onChange={(e) => {
              const f = e.target.files?.[0];
              if (f) void upload(f, "audio");
            }}
          />
          {audioUrl ? (
            <div className="mt-2 space-y-1">
              <audio controls src={audioUrl} className="w-full" />
              <button
                type="button"
                className="text-xs text-rose-600"
                onClick={() => onChange({ text, audioUrl: "", videoUrl })}
              >
                Audionu sil
              </button>
            </div>
          ) : null}
        </label>
        <label className="block text-xs font-medium text-slate-600">
          Video izah
          <input
            type="file"
            accept="video/*"
            className="mt-1 block w-full text-xs"
            disabled={busy}
            onChange={(e) => {
              const f = e.target.files?.[0];
              if (f) void upload(f, "video");
            }}
          />
          {videoUrl ? (
            <div className="mt-2 space-y-1">
              <video controls src={videoUrl} className="max-h-40 w-full rounded-lg bg-black" />
              <button
                type="button"
                className="text-xs text-rose-600"
                onClick={() => onChange({ text, audioUrl, videoUrl: "" })}
              >
                Videonu sil
              </button>
            </div>
          ) : null}
        </label>
      </div>
    </div>
  );
}
