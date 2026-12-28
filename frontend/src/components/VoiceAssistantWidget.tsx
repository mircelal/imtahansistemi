import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useRef, useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { brainChat, type BrainCard, type BrainChatResponse } from "../api/systemBrain";
import MiniPagePreview from "./MiniPagePreview";
import BrainSetCard from "../pages/SystemBrain/BrainSetCard";
import { useAuthStore } from "../store/authStore";
import {
  isSpeechRecognitionSupported,
  speakAz,
  startVoiceListening,
  stopSpeaking,
} from "../utils/webSpeech";

export default function VoiceAssistantWidget() {
  const user = useAuthStore((s) => s.user);
  const navigate = useNavigate();
  const location = useLocation();
  const qc = useQueryClient();

  const [open, setOpen] = useState(false);
  const [text, setText] = useState("");
  const [listening, setListening] = useState(false);
  const [speakOn, setSpeakOn] = useState(true);
  const [err, setErr] = useState<string | null>(null);
  const [lastRes, setLastRes] = useState<BrainChatResponse | null>(null);
  const [activeCard, setActiveCard] = useState<BrainCard | null>(null);
  const stopRef = useRef<(() => void) | null>(null);

  const chatMut = useMutation({
    mutationFn: brainChat,
    onSuccess: (res) => {
      setErr(null);
      setLastRes(res);
      setActiveCard(res.cards?.find((c) => Boolean(c.to) && c.kind !== "ai_items" && c.kind !== "pending") ?? null);
      setText("");
      void qc.invalidateQueries({ queryKey: ["system-brain"] });
      if (speakOn && (res.spoken_text || res.answer)) {
        speakAz(res.spoken_text || res.answer);
      }
    },
    onError: () => setErr("Cavab alınmadı."),
  });

  // Yalnız Admin, Menecer və Operator üçün göstər; artıq /beyin səhifəsindəyiksə gizlət
  if (
    !user ||
    !["admin", "manager", "operator"].includes(user.role) ||
    location.pathname === "/beyin"
  ) {
    return null;
  }

  const listCards = (lastRes?.cards ?? []).filter((c) => c.kind !== "ai_items" && c.kind !== "pending");

  const run = (raw: string) => {
    const clean = raw.trim();
    if (!clean || chatMut.isPending) return;
    chatMut.mutate(clean);
  };

  const toggleListen = () => {
    setErr(null);
    stopSpeaking();
    if (listening) {
      stopRef.current?.();
      stopRef.current = null;
      setListening(false);
      return;
    }
    setOpen(true);
    setListening(true);
    const stop = startVoiceListening({
      onInterim: (t) => setText(t),
      onFinal: (t) => {
        setText(t);
        run(t);
      },
      onError: (m) => setErr(m),
      onEnd: () => {
        setListening(false);
        stopRef.current = null;
      },
    });
    stopRef.current = stop;
    if (!stop) setListening(false);
  };

  return (
    <div className="fixed right-5 bottom-5 z-40 flex flex-col items-end gap-2.5 print:hidden">
      {open ? (
        <div className="w-[min(92vw,370px)] rounded-[20px] border border-slate-200/90 bg-white p-4 shadow-2xl">
          <div className="mb-2.5 flex items-center justify-between gap-2">
            <div>
              <p className="text-[14px] font-semibold text-[#1d1d1f]">Səsli köməkçi</p>
              <p className="text-[11px] text-[#6e6e73]">
                {lastRes?.quota?.limit != null
                  ? `AI limit: ${lastRes.quota.remaining}/${lastRes.quota.limit} qalıb · Lokal əmrlər 0 AZN`
                  : "Səslə idarəetmə və canlı nəticə sorğusu"}
              </p>
            </div>
            <div className="flex items-center gap-1">
              <button
                type="button"
                onClick={() => {
                  if (speakOn) stopSpeaking();
                  setSpeakOn((v) => !v);
                }}
                title="Səsli cavabı aç/bağla"
                className="rounded-lg px-2 py-1 text-[13px] hover:bg-slate-100"
              >
                {speakOn ? "🔊" : "🔇"}
              </button>
              <button
                type="button"
                onClick={() => {
                  setOpen(false);
                  navigate("/beyin");
                }}
                className="rounded-lg px-2 py-1 text-[11px] font-semibold text-[#007aff] hover:bg-blue-50"
              >
                Tam ekran
              </button>
              <button
                type="button"
                onClick={() => {
                  stopRef.current?.();
                  stopSpeaking();
                  setListening(false);
                  setOpen(false);
                }}
                className="rounded-lg px-2 py-1 text-[13px] text-[#6e6e73] hover:bg-slate-100"
              >
                ✕
              </button>
            </div>
          </div>

          {lastRes ? (
            <div className="mb-3 max-h-[360px] space-y-2.5 overflow-y-auto rounded-xl bg-[#f5f5f7] p-3 text-[13px] text-[#1d1d1f]">
              <p className="whitespace-pre-wrap leading-snug">{lastRes.answer}</p>
              {lastRes.cards
                ?.filter((c) => c.kind === "ai_items")
                .map((c) => (
                  <BrainSetCard
                    key={c.to}
                    card={c}
                    onOpenFull={(to) => {
                      navigate(to);
                      setOpen(false);
                    }}
                  />
                ))}
              {listCards.length > 1 || listCards.some((c) => c.kind === "reply") ? (
                <div className="space-y-1.5 pt-1">
                  {listCards.map((c, i) => {
                    const selected = activeCard?.to === c.to && activeCard?.title === c.title;
                    return (
                      <button
                        key={i}
                        type="button"
                        disabled={c.kind === "reply" && chatMut.isPending}
                        onClick={() => {
                          if (c.kind === "reply") {
                            run(c.title);
                            return;
                          }
                          if (!c.to) return;
                          if (selected) {
                            navigate(c.to);
                            setOpen(false);
                          } else {
                            setActiveCard(c);
                          }
                        }}
                        className={`flex w-full items-center justify-between gap-2 rounded-lg bg-white px-2.5 py-2 text-left shadow-2xs transition hover:bg-blue-50 ${
                          selected ? "ring-2 ring-[#007aff]" : ""
                        }`}
                      >
                        <div className="min-w-0">
                          <p className="truncate text-[12px] font-semibold text-[#1d1d1f]">{c.title}</p>
                          <p className="truncate text-[11px] text-[#6e6e73]">{c.subtitle}</p>
                        </div>
                        <span className="shrink-0 text-[12px] font-bold text-[#007aff]">{c.metric}</span>
                      </button>
                    );
                  })}
                </div>
              ) : null}
              {activeCard?.to ? (
                <MiniPagePreview
                  to={activeCard.to}
                  title={activeCard.title}
                  subtitle={activeCard.subtitle}
                  height={165}
                  onOpenFull={(to) => {
                    navigate(to);
                    setOpen(false);
                  }}
                />
              ) : null}
            </div>
          ) : (
            <p className="mb-3 text-[12px] text-[#6e6e73]">
              Məs: «Əli Vəliyevin son iki imtahan nəticəsini çıxar», «Bu ay bilet satışı», «İmtahan mövzularını aç».
            </p>
          )}

          {err ? <p className="mb-2 text-[12px] text-[#d70015]">{err}</p> : null}

          <form
            className="flex items-center gap-1.5"
            onSubmit={(e) => {
              e.preventDefault();
              run(text);
            }}
          >
            {isSpeechRecognitionSupported() ? (
              <button
                type="button"
                onClick={toggleListen}
                disabled={chatMut.isPending}
                className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-xl text-[16px] text-white transition ${
                  listening ? "animate-pulse bg-[#ff3b30]" : "bg-[#0f766e] hover:bg-[#0d5f59]"
                }`}
                title="Danış"
              >
                🎤
              </button>
            ) : null}
            <input
              type="text"
              value={text}
              onChange={(e) => setText(e.target.value)}
              placeholder={listening ? "Dinləyir…" : "Sual və ya əmr yazın…"}
              className="h-10 min-w-0 flex-1 rounded-xl border border-slate-200 bg-[#f9f9fb] px-2.5 text-[13px]"
            />
            <button
              type="submit"
              disabled={chatMut.isPending || !text.trim()}
              className="h-10 shrink-0 rounded-xl bg-[#1d1d1f] px-3 text-[12px] font-semibold text-white disabled:opacity-40"
            >
              {chatMut.isPending ? "…" : "Göndər"}
            </button>
          </form>
        </div>
      ) : null}

      <button
        type="button"
        onClick={() => (open ? setOpen(false) : toggleListen())}
        title="Səsli idarəetmə (Ümumi beyin)"
        className={`flex h-13 w-13 items-center justify-center rounded-full text-[22px] text-white shadow-lg transition hover:scale-105 ${
          listening ? "animate-pulse bg-[#ff3b30]" : "bg-[#0f766e] hover:bg-[#0d5f59]"
        }`}
      >
        🎤
      </button>
    </div>
  );
}
