const LANG_TAGS: Record<string, string> = {
  gu: "gu-IN",
  mr: "mr-IN",
  hi: "hi-IN",
  en: "en-IN",
};

let activeAudio: HTMLAudioElement | null = null;

export function stopSpeaking(): void {
  if (typeof window !== "undefined" && "speechSynthesis" in window) {
    window.speechSynthesis.cancel();
  }
  if (activeAudio) {
    activeAudio.pause();
    activeAudio = null;
  }
}

export async function speakText(text: string, lang: string, onEnd?: () => void): Promise<void> {
  stopSpeaking();
  const bcp = LANG_TAGS[lang] || "en-IN";

  // Check if local browser voice exists for the selected language
  if (typeof window !== "undefined" && "speechSynthesis" in window) {
    const voices = window.speechSynthesis.getVoices();
    const matched = voices.find((v) => v.lang.toLowerCase().startsWith(lang.toLowerCase()));
    if (matched || lang === "en") {
      const utter = new SpeechSynthesisUtterance(text);
      utter.lang = bcp;
      if (matched) utter.voice = matched;
      utter.rate = 0.94;
      utter.onend = () => onEnd?.();
      utter.onerror = () => onEnd?.();
      window.speechSynthesis.speak(utter);
      return;
    }
  }

  // Fallback to server-side Gemini TTS cache endpoint if available; else still speak with default engine
  try {
    const resp = await fetch("/api/tts", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text, language: lang }),
    });
    if (resp.status === 200) {
      const blob = await resp.blob();
      const url = URL.createObjectURL(blob);
      activeAudio = new Audio(url);
      activeAudio.onended = () => {
        URL.revokeObjectURL(url);
        onEnd?.();
      };
      await activeAudio.play();
      return;
    }
  } catch {
    // ignore offline fallback
  }

  if (typeof window !== "undefined" && "speechSynthesis" in window) {
    const utter = new SpeechSynthesisUtterance(text);
    utter.lang = bcp;
    utter.rate = 0.92;
    utter.onend = () => onEnd?.();
    window.speechSynthesis.speak(utter);
  } else {
    onEnd?.();
  }
}

export function isSpeechInputSupported(): boolean {
  if (typeof window === "undefined") return false;
  return Boolean((window as any).SpeechRecognition || (window as any).webkitSpeechRecognition);
}

export function startSpeechInput(lang: string, onTranscript: (txt: string) => void, onStop?: () => void): () => void {
  const SR = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
  if (!SR) {
    onStop?.();
    return () => {};
  }
  const rec = new SR();
  rec.lang = LANG_TAGS[lang] || "en-IN";
  rec.interimResults = false;
  rec.maxAlternatives = 1;
  rec.onresult = (ev: any) => {
    const text = ev?.results?.[0]?.[0]?.transcript || "";
    if (text) onTranscript(text);
  };
  rec.onend = () => onStop?.();
  rec.onerror = () => onStop?.();
  rec.start();
  return () => {
    try {
      rec.stop();
    } catch {
      // noop
    }
  };
}
