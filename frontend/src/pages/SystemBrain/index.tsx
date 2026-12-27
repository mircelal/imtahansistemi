import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  brainChat,
  brainHistory,
  type BrainCard,
  type BrainChatResponse,
} from "../../api/systemBrain";
import Badge from "../../components/ui/Badge";
import PageHeader from "../../components/ui/PageHeader";
import { useAuthStore } from "../../store/authStore";
import {
  isSpeechRecognitionSupported,
  speakAz,
  startVoiceListening,
  stopSpeaking,
} from "../../utils/webSpeech";

const QUICK_PROMPTS_ADMIN = [
  "Bu ay satış və balans nə qədərdir?",
  "9-cu sinifdə ən yüksək bal toplayan 5 şagird",
  "İmtahan mövzularını aç",
  "Maliyyəni aç",
];

const QUICK_PROMPTS_MANAGER = [
  "Bu ay neçə bilet satmışıq?",
  "Kursun balansı nə qədərdir?",
  "Ən yüksək bal toplayan 5 şagird",
  "İmtahan mövzularını aç",
];

export default function SystemBrainPage() {
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const role = useAuthStore((s) => s.user?.role);

  const [text, setText] = useState("");
  const [listening, setListening] = useState(false);
  const [voiceErr, setVoiceErr] = useState<string | null>(null);
  const [speakEnabled, setSpeakEnabled] = useState(true);
  const [lastCards, setLastCards] = useState<BrainCard[]>([]);
  const [lastNav, setLastNav] = useState<{ to: string; label: string } | null>(null);
  const stopListenRef = useRef<(() => void) | null>(null);

  const history = useQuery({ queryKey: ["system-brain"], queryFn: brainHistory });

  const chat = useMutation({
    mutationFn: brainChat,
    onSuccess: (res: BrainChatResponse) => {
      setText("");
      setVoiceErr(null);
      setLastCards(res.cards ?? []);
      setLastNav(
        res.navigate_to ? { to: res.navigate_to, label: res.navigate_label || "Keçid et" } : null
      );
      void queryClient.invalidateQueries({ queryKey: ["system-brain"] });
      if (speakEnabled && (res.spoken_text || res.answer)) {
        speakAz(res.spoken_text || res.answer);
      }
      if (res.navigate_to) {
        const target = res.navigate_to;
        window.setTimeout(() => navigate(target), 650);
      }
    },
  });

  const submitMessage = (raw: string) => {
    const clean = raw.trim();
    if (!clean || chat.isPending) return;
    chat.mutate(clean);
  };

  const toggleMic = () => {
    setVoiceErr(null);
    stopSpeaking();
    if (listening) {
      stopListenRef.current?.();
      stopListenRef.current = null;
      setListening(false);
      return;
    }
    setListening(true);
    const stop = startVoiceListening({
      onInterim: (t) => setText(t),
      onFinal: (t) => {
        setText(t);
        submitMessage(t);
      },
      onError: (m) => setVoiceErr(m),
      onEnd: () => {
        setListening(false);
        stopListenRef.current = null;
      },
    });
    stopListenRef.current = stop;
    if (!stop) setListening(false);
  };

  const quota = history.data?.quota;
  const micSupported = isSpeechRecognitionSupported();
  const quickPrompts = role === "admin" ? QUICK_PROMPTS_ADMIN : QUICK_PROMPTS_MANAGER;

  return (
    <div className="mx-auto flex max-w-3xl flex-col gap-4">
      <PageHeader
        title="Ümumi beyin · Səsli idarəetmə"
        subtitle="Səslə və ya yazı ilə şagird nəticələrini çıxarın, satış/balansa baxın və bölmələrə ani keçin."
        action={
          <div className="flex flex-wrap items-center gap-2">
            {quota ? (
              <Badge variant={quota.limit == null ? "success" : (quota.remaining ?? 0) > 10 ? "info" : "warning"}>
                {quota.limit == null
                  ? "Admin · Limitsiz"
                  : `AI limit: ${quota.remaining}/${quota.limit} qalıb (lokal 0 AZN)`}
              </Badge>
            ) : null}
            <button
              type="button"
              onClick={() => {
                if (speakEnabled) stopSpeaking();
                setSpeakEnabled((v) => !v);
              }}
              className={`min-h-9 rounded-[10px] px-3 text-[12px] font-semibold transition ${
                speakEnabled
                  ? "bg-emerald-50 text-emerald-800 ring-1 ring-emerald-200"
                  : "bg-[#f2f2f7] text-[#6e6e73]"
              }`}
            >
              {speakEnabled ? "🔊 Səsli cavab: Açıq" : "🔇 Səsli cavab: Bağlı"}
            </button>
          </div>
        }
      />

      {history.data?.notes?.length ? (
        <div className="flex flex-wrap gap-2">
          {history.data.notes.map((note) => (
            <span key={note} className="rounded-full bg-[#eef2ff] px-3 py-1 text-[12px] text-[#3730a3]">
              {note}
            </span>
          ))}
        </div>
      ) : null}

      <div className="flex flex-wrap gap-1.5">
        {quickPrompts.map((p) => (
          <button
            key={p}
            type="button"
            disabled={chat.isPending}
            onClick={() => submitMessage(p)}
            className="rounded-full border border-slate-200 bg-white px-3 py-1 text-[12px] font-medium text-[#1d1d1f] transition hover:border-[#007aff] hover:text-[#007aff]"
          >
            {p}
          </button>
        ))}
      </div>

      <div className="min-h-[320px] space-y-3 rounded-2xl border border-black/[0.06] bg-white p-4">
        {(history.data?.messages ?? []).map((msg, i) => (
          <div
            key={`${msg.role}-${i}`}
            className={`max-w-[88%] whitespace-pre-wrap rounded-2xl px-3.5 py-2.5 text-[14px] leading-snug ${
              msg.role === "user" ? "ml-auto bg-[#1d1d1f] text-white" : "bg-[#f5f5f7] text-[#1d1d1f]"
            }`}
          >
            {msg.content}
          </div>
        ))}

        {lastCards.length > 0 ? (
          <div className="grid gap-2 pt-1 sm:grid-cols-2">
            {lastCards.map((c, idx) => (
              <button
                key={idx}
                type="button"
                onClick={() => (c.to ? navigate(c.to) : undefined)}
                className="flex flex-col items-start rounded-xl border border-emerald-200 bg-emerald-50/60 p-3 text-left transition hover:bg-emerald-50"
              >
                <span className="text-[13px] font-semibold text-[#1d1d1f]">{c.title}</span>
                <span className="text-[12px] text-[#6e6e73]">{c.subtitle}</span>
                <span className="mt-1 text-[14px] font-bold text-emerald-800">{c.metric}</span>
              </button>
            ))}
          </div>
        ) : null}

        {lastNav ? (
          <button
            type="button"
            onClick={() => navigate(lastNav.to)}
            className="inline-flex items-center gap-1.5 rounded-xl bg-[#007aff] px-3.5 py-2 text-[13px] font-semibold text-white"
          >
            → «{lastNav.label}» bölməsinə keç
          </button>
        ) : null}

        {history.isLoading ? <p className="text-sm text-slate-500">Yüklənir…</p> : null}
        {history.isError ? <p className="text-sm text-red-600">Yaddaş yüklənmədi. Səhifəni yenilə.</p> : null}
        {!history.isLoading && !history.isError && !history.data?.messages.length ? (
          <p className="text-sm text-slate-500">
            Mikrofona basıb danışın və ya yazın — məsələn: «Əli Vəliyevin son iki imtahan nəticəsini çıxar» və ya «Maliyyəni aç».
          </p>
        ) : null}
      </div>

      {voiceErr ? <p className="text-[13px] text-[#d70015]">{voiceErr}</p> : null}

      <form
        className="flex gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          submitMessage(text);
        }}
      >
        {micSupported ? (
          <button
            type="button"
            onClick={toggleMic}
            disabled={chat.isPending}
            title="Səslə əmr ver (az-AZ)"
            className={`flex h-11 shrink-0 items-center gap-1.5 rounded-xl px-3.5 text-[14px] font-semibold transition ${
              listening
                ? "animate-pulse bg-[#ff3b30] text-white"
                : "bg-[#0f766e] text-white hover:bg-[#0d5f59]"
            }`}
          >
            <span>🎤</span>
            <span>{listening ? "Dinləyir…" : "Danış"}</span>
          </button>
        ) : null}

        <input
          className="h-11 flex-1 rounded-xl border border-black/[0.08] bg-white px-3 text-[14px]"
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder="Məsələn: Əli Vəliyevin son iki imtahan nəticəsini çıxar"
          maxLength={2000}
        />
        <button
          type="submit"
          className="h-11 rounded-xl bg-[#1d1d1f] px-4 text-[14px] font-medium text-white disabled:opacity-50"
          disabled={chat.isPending || !text.trim()}
        >
          {chat.isPending ? "Düşünür…" : "Soruş"}
        </button>
      </form>
      {chat.isError ? <p className="text-sm text-red-600">Cavab alınmadı. Bir az sonra yenidən yoxlayın.</p> : null}
    </div>
  );
}
