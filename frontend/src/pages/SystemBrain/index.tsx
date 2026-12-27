import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  brainChat,
  brainHistory,
  type BrainCard,
  type BrainChatResponse,
} from "../../api/systemBrain";
import MiniPagePreview from "../../components/MiniPagePreview";
import Badge from "../../components/ui/Badge";
import { useAuthStore } from "../../store/authStore";
import {
  hasNativeInstallPrompt,
  isIosDevice,
  isRunningStandalone,
  subscribePwaInstall,
  triggerNativeInstall,
} from "../../utils/pwaInstall";
import {
  isSpeechRecognitionSupported,
  speakAz,
  startVoiceListening,
  stopSpeaking,
} from "../../utils/webSpeech";

const QUICK_PROMPTS_ADMIN = [
  "Maliyyəni aç",
  "Menyuları göstər",
  "Hansı şagird yüksək nəticə toplayıb?",
  "Kursları göstər",
  "Son imtahanları göstər",
  "Bu ay satış və balans nə qədərdir?",
];

const QUICK_PROMPTS_MANAGER = [
  "İmtahan mövzularını aç",
  "Menyuları göstər",
  "Hansı şagird yüksək nəticə toplayıb?",
  "Son imtahanları göstər",
  "Şagirdləri göstər",
];

function cardMeta(kind: string): { icon: string; tone: string; metricTone: string } {
  switch (kind) {
    case "menu":
      return {
        icon: "🧭",
        tone: "border-blue-200/80 bg-blue-50/55 hover:border-blue-400 hover:bg-blue-50",
        metricTone: "text-[#007aff]",
      };
    case "course":
      return {
        icon: "🏫",
        tone: "border-indigo-200/80 bg-indigo-50/55 hover:border-indigo-400 hover:bg-indigo-50",
        metricTone: "text-indigo-700",
      };
    case "exam":
      return {
        icon: "📝",
        tone: "border-violet-200/80 bg-violet-50/55 hover:border-violet-400 hover:bg-violet-50",
        metricTone: "text-violet-700",
      };
    case "student":
      return {
        icon: "👤",
        tone: "border-teal-200/80 bg-teal-50/55 hover:border-teal-400 hover:bg-teal-50",
        metricTone: "text-teal-700",
      };
    case "top_student":
      return {
        icon: "🏆",
        tone: "border-amber-200/90 bg-amber-50/60 hover:border-amber-400 hover:bg-amber-50",
        metricTone: "text-amber-800",
      };
    case "stat":
      return {
        icon: "💰",
        tone: "border-emerald-200/90 bg-emerald-50/60 hover:border-emerald-400 hover:bg-emerald-50",
        metricTone: "text-emerald-800",
      };
    default:
      return {
        icon: "📊",
        tone: "border-emerald-200/80 bg-emerald-50/55 hover:border-emerald-400 hover:bg-emerald-50",
        metricTone: "text-emerald-800",
      };
  }
}

function MessageCardsBlock({
  cards,
  defaultPreview,
  onOpenFull,
}: {
  cards: BrainCard[];
  defaultPreview: boolean;
  onOpenFull: (to: string) => void;
}) {
  const firstWithLink = cards.find((c) => Boolean(c.to)) ?? null;
  const [selected, setSelected] = useState<BrainCard | null>(
    defaultPreview ? firstWithLink : null
  );

  useEffect(() => {
    if (defaultPreview && !selected && firstWithLink) {
      setSelected(firstWithLink);
    }
  }, [defaultPreview, firstWithLink, selected]);

  if (!cards.length) return null;

  return (
    <div className="w-full min-w-0 space-y-2 pt-0.5">
      {cards.length > 1 || !selected ? (
        <div className="grid grid-cols-1 gap-1.5 sm:grid-cols-2 sm:gap-2">
          {cards.map((c, idx) => {
            const meta = cardMeta(c.kind);
            const isSelected = Boolean(selected && selected.to === c.to && selected.title === c.title);
            const clickable = Boolean(c.to);
            return (
              <div
                key={`${c.title}-${idx}`}
                className={`flex min-w-0 items-center justify-between gap-2 rounded-xl border px-2.5 py-2 transition sm:px-3 ${meta.tone} ${
                  isSelected ? "ring-2 ring-[#007aff] ring-offset-1" : ""
                }`}
              >
                <button
                  type="button"
                  disabled={!clickable}
                  onClick={() => {
                    if (!c.to) return;
                    if (isSelected) {
                      onOpenFull(c.to);
                    } else {
                      setSelected(c);
                    }
                  }}
                  className={`flex min-w-0 flex-1 items-start gap-2 text-left ${
                    clickable ? "cursor-pointer" : "cursor-default opacity-80"
                  }`}
                >
                  <span className="mt-0.5 shrink-0 text-[14px]" aria-hidden>
                    {meta.icon}
                  </span>
                  <div className="min-w-0">
                    <p className="truncate text-[13px] font-semibold text-[#1d1d1f]">
                      {c.title}
                    </p>
                    {c.subtitle ? (
                      <p className="truncate text-[11px] text-[#6e6e73]">{c.subtitle}</p>
                    ) : null}
                  </div>
                </button>
                {c.to ? (
                  <button
                    type="button"
                    onClick={() => onOpenFull(c.to!)}
                    title="Tam səhifəni aç"
                    className={`shrink-0 rounded-lg px-2 py-1 text-[11px] font-bold transition hover:bg-white/80 ${meta.metricTone}`}
                  >
                    {c.metric || "Aç →"}
                  </button>
                ) : null}
              </div>
            );
          })}
        </div>
      ) : null}

      {selected?.to ? (
        <MiniPagePreview
          to={selected.to}
          title={selected.title}
          subtitle={selected.subtitle}
          height={210}
          onOpenFull={onOpenFull}
        />
      ) : null}
    </div>
  );
}

export default function SystemBrainPage() {
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const role = useAuthStore((s) => s.user?.role);

  const [text, setText] = useState("");
  const [listening, setListening] = useState(false);
  const [voiceErr, setVoiceErr] = useState<string | null>(null);
  const [speakEnabled, setSpeakEnabled] = useState(true);
  const [canInstallNative, setCanInstallNative] = useState(() => hasNativeInstallPrompt());
  const [standalone] = useState(() => isRunningStandalone());
  const [installGuideOpen, setInstallGuideOpen] = useState(false);
  const stopListenRef = useRef<(() => void) | null>(null);
  const bottomRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    return subscribePwaInstall(() => setCanInstallNative(hasNativeInstallPrompt()));
  }, []);

  const handleAddToHome = async () => {
    if (canInstallNative) {
      const res = await triggerNativeInstall();
      if (res !== "unavailable") return;
    }
    setInstallGuideOpen((v) => !v);
  };

  const history = useQuery({ queryKey: ["system-brain"], queryFn: brainHistory });

  const messages = history.data?.messages ?? [];
  let lastCardMsgIdx = -1;
  for (let i = messages.length - 1; i >= 0; i -= 1) {
    if (messages[i].role === "assistant" && (messages[i].cards?.length ?? 0) > 0) {
      lastCardMsgIdx = i;
      break;
    }
  }

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages.length]);

  const chat = useMutation({
    mutationFn: brainChat,
    onSuccess: (res: BrainChatResponse) => {
      setText("");
      setVoiceErr(null);
      void queryClient.invalidateQueries({ queryKey: ["system-brain"] });
      if (speakEnabled && (res.spoken_text || res.answer)) {
        speakAz(res.spoken_text || res.answer);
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
    <div className="mx-auto flex h-[calc(100dvh-5.75rem)] w-full max-w-4xl min-w-0 flex-col gap-2.5 overflow-x-hidden sm:h-[calc(100dvh-4rem)] sm:gap-3.5">
      {/* Yığcam, mobilə tam uyğun başlıq */}
      <div className="flex shrink-0 flex-wrap items-center justify-between gap-2">
        <div className="min-w-0">
          <h1 className="truncate text-[19px] font-bold tracking-tight text-[#1d1d1f] sm:text-[26px]">
            Ümumi beyin
          </h1>
          <p className="hidden text-[13px] text-[#6e6e73] sm:block">
            Səslə və ya yazı ilə soruşun — səhifə kiçik formada açılacaq, klikləyəndə tam səhifəyə keçəcək.
          </p>
        </div>

        <div className="flex shrink-0 flex-wrap items-center gap-1.5">
          {quota ? (
            <Badge variant={quota.limit == null ? "success" : (quota.remaining ?? 0) > 10 ? "info" : "warning"}>
              {quota.limit == null
                ? "Limitsiz"
                : `${quota.remaining}/${quota.limit}`}
            </Badge>
          ) : null}
          <button
            type="button"
            onClick={() => {
              if (speakEnabled) stopSpeaking();
              setSpeakEnabled((v) => !v);
            }}
            title={speakEnabled ? "Səsli cavab: Açıq" : "Səsli cavab: Bağlı"}
            className={`flex h-8 items-center gap-1 rounded-[10px] px-2.5 text-[12px] font-semibold transition sm:h-9 sm:px-3 ${
              speakEnabled
                ? "bg-emerald-50 text-emerald-800 ring-1 ring-emerald-200"
                : "bg-[#f2f2f7] text-[#6e6e73]"
            }`}
          >
            <span>{speakEnabled ? "🔊" : "🔇"}</span>
            <span className="hidden sm:inline">{speakEnabled ? "Səsli: Açıq" : "Səsli: Bağlı"}</span>
          </button>
          {!standalone ? (
            <button
              type="button"
              onClick={() => void handleAddToHome()}
              className="flex h-8 items-center gap-1 rounded-[10px] bg-[#0f766e] px-2.5 text-[12px] font-semibold text-white transition hover:bg-[#0d5f59] sm:h-9 sm:px-3"
            >
              <span>📲</span>
              <span>Ana ekran</span>
            </button>
          ) : null}
        </div>
      </div>

      {installGuideOpen ? (
        <div className="shrink-0 rounded-2xl border border-teal-200 bg-teal-50/90 p-3 text-[12.5px] text-[#1d1d1f]">
          <div className="flex items-start justify-between gap-2.5">
            <div className="flex min-w-0 items-center gap-2.5">
              <img
                src="/icons/beyin-192.png"
                alt="Ümumi Beyin"
                className="h-10 w-10 shrink-0 rounded-xl shadow-sm"
              />
              <div className="min-w-0">
                <p className="font-semibold">Əsas ekrana 1×1 ikon əlavə et</p>
                {isIosDevice() ? (
                  <p className="mt-0.5 text-[12px] text-[#3c3c43]">
                    Safari-də aşağıda <strong>Paylaş (↑)</strong> → <strong>«Ana ekrana əlavə et»</strong>.
                  </p>
                ) : (
                  <p className="mt-0.5 text-[12px] text-[#3c3c43]">
                    Yuxarı sağda <strong>⋮</strong> menyusu → <strong>«Əsas ekrana əlavə et»</strong> → <strong>«Əlavə et»</strong>.
                  </p>
                )}
              </div>
            </div>
            <button
              type="button"
              onClick={() => setInstallGuideOpen(false)}
              className="shrink-0 rounded-lg px-2 py-1 text-[13px] text-[#6e6e73] hover:bg-white/70"
            >
              ✕
            </button>
          </div>
        </div>
      ) : null}

      {/* Mobildə tək üfüqi sürüşdürülən sətr — qarışıq sətir qırılması olmasın */}
      <div className="-mx-1 flex shrink-0 flex-nowrap gap-1.5 overflow-x-auto px-1 pb-0.5 sm:mx-0 sm:flex-wrap sm:overflow-visible sm:px-0">
        {quickPrompts.map((p) => (
          <button
            key={p}
            type="button"
            disabled={chat.isPending}
            onClick={() => submitMessage(p)}
            className="shrink-0 whitespace-nowrap rounded-full border border-slate-200 bg-white px-3 py-1.5 text-[12px] font-medium text-[#1d1d1f] transition hover:border-[#007aff] hover:text-[#007aff]"
          >
            {p}
          </button>
        ))}
      </div>

      {/* Əsas söhbət və mini-səhifə pəncərəsi — telefonda bütün qalan hündürlüyü tutur */}
      <div className="min-h-0 min-w-0 flex-1 space-y-3 overflow-y-auto overflow-x-hidden rounded-2xl border border-black/[0.06] bg-white p-3 sm:p-4">
        {messages.map((msg, i) => (
          <div key={`${msg.role}-${i}`} className="min-w-0 space-y-2">
            <div
              className={`max-w-[92%] break-words whitespace-pre-wrap rounded-2xl px-3 py-2 text-[13.5px] leading-snug sm:max-w-[85%] sm:px-3.5 sm:py-2.5 sm:text-[14px] ${
                msg.role === "user" ? "ml-auto bg-[#1d1d1f] text-white" : "bg-[#f5f5f7] text-[#1d1d1f]"
              }`}
            >
              {msg.content}
            </div>
            {msg.role === "assistant" && msg.cards && msg.cards.length > 0 ? (
              <MessageCardsBlock
                cards={msg.cards}
                defaultPreview={i === lastCardMsgIdx}
                onOpenFull={(to) => navigate(to)}
              />
            ) : null}
          </div>
        ))}

        {history.isLoading ? <p className="text-sm text-slate-500">Yüklənir…</p> : null}
        {history.isError ? <p className="text-sm text-red-600">Yaddaş yüklənmədi. Səhifəni yenilə.</p> : null}
        {!history.isLoading && !history.isError && !messages.length ? (
          <p className="text-[13px] text-slate-500">
            Mikrofona toxunub danışın və ya yazın — məs: «Maliyyəni aç», «Menyuları göstər», «Hansı şagird yüksək nəticə toplayıb?».
          </p>
        ) : null}
        <div ref={bottomRef} />
      </div>

      {voiceErr ? <p className="shrink-0 text-[12px] text-[#d70015]">{voiceErr}</p> : null}
      {chat.isError ? <p className="shrink-0 text-[12px] text-red-600">Cavab alınmadı. Yenidən yoxlayın.</p> : null}

      {/* Alt səs + yazı çubuğu — telefonda həmişə görünür */}
      <form
        className="flex shrink-0 items-center gap-1.5 pb-1 sm:gap-2"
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
            className={`flex h-11 shrink-0 items-center justify-center gap-1.5 rounded-xl px-3 text-[14px] font-semibold transition sm:px-3.5 ${
              listening
                ? "animate-pulse bg-[#ff3b30] text-white"
                : "bg-[#0f766e] text-white hover:bg-[#0d5f59]"
            }`}
          >
            <span>🎤</span>
            <span className="hidden sm:inline">{listening ? "Dinləyir…" : "Danış"}</span>
          </button>
        ) : null}

        <input
          className="h-11 min-w-0 flex-1 rounded-xl border border-black/[0.08] bg-white px-3 text-[14px]"
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder={listening ? "Dinləyir…" : "Sual və ya əmr yazın…"}
          maxLength={2000}
        />
        <button
          type="submit"
          className="h-11 shrink-0 rounded-xl bg-[#1d1d1f] px-3.5 text-[13.5px] font-semibold text-white disabled:opacity-50 sm:px-4 sm:text-[14px]"
          disabled={chat.isPending || !text.trim()}
        >
          {chat.isPending ? "…" : "Soruş"}
        </button>
      </form>
    </div>
  );
}
