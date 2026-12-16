import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { ArrowRight, Camera, CloudRain, MessageCircle, RefreshCw, Stethoscope } from "lucide-react";
import { motion } from "framer-motion";
import { api, EscalationItem } from "../lib/api";
import { listQueuedScans, syncQueuedScans } from "../lib/offlineQueue";
import { speakText } from "../lib/voice";
import { useAppPrefs } from "../AppContext";
import { Button, Card, StatusPill } from "../components/ui/Primitives";
import { LanguagePicker } from "../components/ui/LanguagePicker";

export function HomePage() {
  const { t } = useTranslation();
  const nav = useNavigate();
  const { languagePicked, markLanguagePicked, lang, includeSimulated } = useAppPrefs();
  const [queueCount, setQueueCount] = useState(0);
  const [syncing, setSyncing] = useState(false);
  const [resolvedReplies, setResolvedReplies] = useState<EscalationItem[]>([]);

  useEffect(() => {
    listQueuedScans().then((items) => setQueueCount(items.length)).catch(() => {});
    api.escalations(includeSimulated)
      .then((res) => setResolvedReplies(res.escalations.filter((e) => e.status === "resolved" && e.expert_reply).slice(0, 3)))
      .catch(() => {});
  }, [includeSimulated]);

  const handleSync = async () => {
    setSyncing(true);
    try {
      const { synced, remaining } = await syncQueuedScans();
      setQueueCount(remaining);
      if (synced.length > 0) {
        nav(`/result/${synced[0].id}`, { state: { result: synced[0] } });
      }
    } finally {
      setSyncing(false);
    }
  };

  if (!languagePicked) {
    return (
      <div className="max-w-2xl mx-auto py-4 space-y-6">
        <div className="space-y-1">
          <h1 className="text-3xl font-bold text-ink">{t("lang_picker.title")}</h1>
          <p className="text-muted">{t("lang_picker.subtitle")}</p>
        </div>
        <LanguagePicker onPicked={() => markLanguagePicked()} />
        <Button className="w-full text-lg" onClick={markLanguagePicked}>
          {t("lang_picker.continue")} <ArrowRight className="w-5 h-5" />
        </Button>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {queueCount > 0 && (
        <Card className="border-status-amber/60 bg-amber-50 flex flex-wrap items-center justify-between gap-3">
          <div className="font-semibold text-amber-950">
            {queueCount} {t("home.offline_queued")}
          </div>
          <Button variant="secondary" onClick={handleSync} disabled={syncing}>
            <RefreshCw className={`w-4 h-4 ${syncing ? "animate-spin" : ""}`} />
            {t("home.sync_now")}
          </Button>
        </Card>
      )}

      <motion.div
        initial={{ opacity: 0, y: 8 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.35 }}
      >
        <Card className="p-6 sm:p-8 bg-surface space-y-5">
          <div className="max-w-2xl space-y-2">
            <h1 className="text-2xl sm:text-3xl font-bold text-ink leading-tight">{t("home.hero_title")}</h1>
            <p className="text-muted leading-relaxed">{t("home.hero_sub")}</p>
          </div>
          <div className="flex flex-col sm:flex-row gap-3">
            <Link to="/scan" className="w-full sm:w-auto">
              <Button className="w-full text-lg px-7">
                <Camera className="w-6 h-6" /> {t("home.start_scan")}
              </Button>
            </Link>
            <Link to="/fields" className="w-full sm:w-auto">
              <Button variant="secondary" className="w-full">
                <CloudRain className="w-5 h-5 text-accent" /> {t("home.check_weather")}
              </Button>
            </Link>
            <Link to="/ask" className="w-full sm:w-auto">
              <Button variant="secondary" className="w-full">
                <MessageCircle className="w-5 h-5 text-accent" /> {t("home.ask_helper")}
              </Button>
            </Link>
          </div>
        </Card>
      </motion.div>

      {resolvedReplies.length > 0 && (
        <section className="space-y-3">
          <h2 className="text-lg font-bold text-ink flex items-center gap-2">
            <Stethoscope className="w-5 h-5 text-accent" /> {t("home.expert_replies")}
          </h2>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {resolvedReplies.map((rep) => (
              <Card key={rep.id} className="space-y-2">
                <div className="flex items-center justify-between gap-2">
                  <StatusPill tone="healthy" label={rep.confirmed_threat_id || "Expert Reply"} />
                  {rep.simulated && (
                    <span className="text-xs px-2 py-0.5 rounded bg-amber-100 text-amber-900 font-semibold">SIMULATED</span>
                  )}
                </div>
                <p className="text-ink">{rep.expert_reply}</p>
                <div className="flex items-center gap-3 pt-1">
                  <Button variant="secondary" onClick={() => speakText(rep.expert_reply || "", rep.reply_language || lang)}>
                    {t("result.listen")}
                  </Button>
                  <Link to={`/result/${rep.scan_id}`} className="text-sm font-semibold text-accent underline min-h-0">
                    Open scan
                  </Link>
                </div>
              </Card>
            ))}
          </div>
        </section>
      )}
    </div>
  );
}
