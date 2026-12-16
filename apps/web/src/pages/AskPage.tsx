import React, { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { ExternalLink, Mic, MicOff, Send, Volume2 } from "lucide-react";
import { Link } from "react-router-dom";
import { api, CropItem } from "../lib/api";
import { isSpeechInputSupported, speakText, startSpeechInput } from "../lib/voice";
import { useAppPrefs } from "../AppContext";
import { Button, Card } from "../components/ui/Primitives";

export function AskPage() {
  const { t } = useTranslation();
  const { lang } = useAppPrefs();
  const [question, setQuestion] = useState("");
  const [cropId, setCropId] = useState("");
  const [crops, setCrops] = useState<CropItem[]>([]);
  const [listening, setListening] = useState(false);
  const [loading, setLoading] = useState(false);
  const [reply, setReply] = useState<{
    answer: string;
    sources: { title: string; source_name: string; url: string }[];
    offer_escalation: boolean;
    kcc_helpline: string;
  } | null>(null);

  useEffect(() => {
    api.crops(lang).then((r) => setCrops(r.crops)).catch(() => {});
  }, [lang]);

  const submitQuestion = async (qText?: string) => {
    const q = (qText ?? question).trim();
    if (!q) return;
    setLoading(true);
    try {
      const res = await api.chat({ question: q, crop_id: cropId || null, language: lang });
      setReply(res);
    } finally {
      setLoading(false);
    }
  };

  const handleMic = () => {
    if (listening) return;
    setListening(true);
    startSpeechInput(
      lang,
      (txt) => {
        setQuestion(txt);
        submitQuestion(txt);
      },
      () => setListening(false)
    );
  };

  return (
    <div className="max-w-3xl mx-auto space-y-5">
      <div className="space-y-1">
        <h1 className="text-2xl font-bold text-ink">{t("home.ask_helper")}</h1>
        <p className="text-sm text-muted">
          Answers come strictly from KhetRaksha&apos;s verified knowledge base (ICAR / SAU / CIB&amp;RC). No invented doses.
        </p>
      </div>

      <Card className="space-y-3">
        <select
          value={cropId}
          onChange={(e) => setCropId(e.target.value)}
          className="w-full rounded-[14px] border border-borderline bg-canvas px-3 py-2.5 text-ink"
        >
          <option value="">All crops (optional filter)</option>
          {crops.map((c) => (
            <option key={c.crop_id} value={c.crop_id}>{c.display_name}</option>
          ))}
        </select>

        <div className="flex flex-col sm:flex-row gap-2">
          <input
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && submitQuestion()}
            placeholder="e.g. Tomato early blight, Potato late blight, Groundnut tikka..."
            className="flex-1 rounded-[14px] border border-borderline bg-canvas px-4 py-2.5 text-ink"
          />
          {isSpeechInputSupported() && (
            <Button type="button" variant="secondary" onClick={handleMic}>
              {listening ? <MicOff className="w-5 h-5 text-status-red" /> : <Mic className="w-5 h-5 text-accent" />}
            </Button>
          )}
          <Button type="button" onClick={() => submitQuestion()} disabled={loading}>
            <Send className="w-5 h-5" /> Ask
          </Button>
        </div>

        <div className="flex flex-wrap gap-2">
          {["Tomato early blight", "Potato late blight", "Grape downy mildew", "Cotton whitefly"].map((ex) => (
            <button
              key={ex}
              type="button"
              onClick={() => {
                setQuestion(ex);
                submitQuestion(ex);
              }}
              className="text-xs px-3 py-1.5 rounded-full bg-canvas border border-borderline hover:border-accent min-h-0"
            >
              {ex}
            </button>
          ))}
        </div>
      </Card>

      {reply && (
        <Card className="space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="font-bold text-ink">Khet-Mitra Answer</h2>
            <Button variant="secondary" onClick={() => speakText(reply.answer, lang)}>
              <Volume2 className="w-4 h-4" /> {t("result.listen")}
            </Button>
          </div>
          <p className="whitespace-pre-line text-ink leading-relaxed">{reply.answer}</p>

          {reply.sources.length > 0 && (
            <div className="pt-3 border-t border-borderline space-y-1.5">
              <div className="text-xs font-bold uppercase text-muted">Verified Sources</div>
              <div className="flex flex-wrap gap-2">
                {reply.sources.map((s, idx) => (
                  <a
                    key={idx}
                    href={s.url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex items-center gap-1 text-xs px-2.5 py-1 rounded-lg bg-accent-soft text-accent-deep font-semibold min-h-0"
                  >
                    {s.source_name}: {s.title} <ExternalLink className="w-3 h-3" />
                  </a>
                ))}
              </div>
            </div>
          )}

          {reply.offer_escalation && (
            <div className="pt-2">
              <Link to="/scan">
                <Button>{t("home.start_scan")} &amp; Escalate to Expert</Button>
              </Link>
            </div>
          )}

          <p className="text-xs text-muted">
            Helpline: Kisan Call Centre {reply.kcc_helpline} • {t("result.kvk_notice")}
          </p>
        </Card>
      )}
    </div>
  );
}
