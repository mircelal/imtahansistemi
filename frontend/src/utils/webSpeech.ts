/** Brauzer Web Speech API (`az-AZ`) — 0 AZN səsli tanıma (STT) və səsli oxuma (TTS). */

type SpeechRecognitionCtor = new () => {
  lang: string;
  interimResults: boolean;
  maxAlternatives: number;
  continuous: boolean;
  onresult: ((ev: { results: ArrayLike<ArrayLike<{ transcript: string }> & { isFinal?: boolean }> }) => void) | null;
  onerror: ((ev: { error?: string }) => void) | null;
  onend: (() => void) | null;
  start: () => void;
  stop: () => void;
  abort: () => void;
};

function getRecognitionCtor(): SpeechRecognitionCtor | null {
  if (typeof window === "undefined") return null;
  const w = window as unknown as Record<string, unknown>;
  return (w.SpeechRecognition || w.webkitSpeechRecognition || null) as SpeechRecognitionCtor | null;
}

export function isSpeechRecognitionSupported(): boolean {
  return getRecognitionCtor() !== null;
}

export function startVoiceListening(handlers: {
  onInterim?: (text: string) => void;
  onFinal: (text: string) => void;
  onError?: (msg: string) => void;
  onEnd?: () => void;
}): (() => void) | null {
  const Ctor = getRecognitionCtor();
  if (!Ctor) {
    handlers.onError?.("Bu brauzerdə mikrofon tanıması dəstəklənmir (Chrome / Edge istifadə edin).");
    return null;
  }
  const rec = new Ctor();
  rec.lang = "az-AZ";
  rec.interimResults = true;
  rec.maxAlternatives = 1;
  rec.continuous = false;

  let finalText = "";
  let delivered = false;

  rec.onresult = (ev) => {
    let interim = "";
    for (let i = 0; i < ev.results.length; i++) {
      const res = ev.results[i];
      const txt = res[0]?.transcript ?? "";
      if (res.isFinal) finalText += `${txt} `;
      else interim += txt;
    }
    const merged = (finalText + interim).trim();
    if (merged) handlers.onInterim?.(merged);
  };

  rec.onerror = (ev) => {
    const code = ev.error || "unknown";
    if (code === "not-allowed" || code === "service-not-allowed") {
      handlers.onError?.("Mikrofon icazəsi verilməyib. Brauzer ayarlarından mikrofona icazə verin.");
    } else if (code === "no-speech") {
      handlers.onError?.("Səs eşidilmədi. Yenidən danışın.");
    } else if (code !== "aborted") {
      handlers.onError?.(`Səs tanıması xətası: ${code}`);
    }
  };

  rec.onend = () => {
    if (!delivered && finalText.trim()) {
      delivered = true;
      handlers.onFinal(finalText.trim());
    }
    handlers.onEnd?.();
  };

  try {
    rec.start();
  } catch {
    handlers.onError?.("Mikrofonu başlatmaq alınmadı.");
    return null;
  }

  return () => {
    try {
      rec.stop();
    } catch {
      /* ignore */
    }
  };
}

export function speakAz(text: string): void {
  if (typeof window === "undefined" || !("speechSynthesis" in window)) return;
  const clean = text.replace(/\*\*/g, "").replace(/\n+/g, ". ").trim();
  if (!clean) return;
  try {
    window.speechSynthesis.cancel();
    const u = new SpeechSynthesisUtterance(clean.slice(0, 450));
    u.lang = "az-AZ";
    u.rate = 1.02;
    const voices = window.speechSynthesis.getVoices();
    const azVoice =
      voices.find((v) => v.lang.toLowerCase().startsWith("az")) ??
      voices.find((v) => v.lang.toLowerCase().startsWith("tr"));
    if (azVoice) u.voice = azVoice;
    window.speechSynthesis.speak(u);
  } catch {
    /* ignore */
  }
}

export function stopSpeaking(): void {
  if (typeof window === "undefined" || !("speechSynthesis" in window)) return;
  try {
    window.speechSynthesis.cancel();
  } catch {
    /* ignore */
  }
}
