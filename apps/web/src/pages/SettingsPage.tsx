import { useTranslation } from "react-i18next";
import { useAppPrefs } from "../AppContext";
import { LanguagePicker } from "../components/ui/LanguagePicker";
import { Card } from "../components/ui/Primitives";
import { Link } from "react-router-dom";

export function SettingsPage() {
  const { t } = useTranslation();
  const { simpleMode, setSimpleMode, largeText, setLargeText, darkMode, setDarkMode, includeSimulated, setIncludeSimulated } = useAppPrefs();

  return (
    <div className="max-w-2xl mx-auto space-y-5">
      <h1 className="text-2xl font-bold text-ink">{t("settings.title")}</h1>

      <Card className="space-y-3">
        <h2 className="font-bold text-ink">{t("settings.language")}</h2>
        <LanguagePicker />
      </Card>

      <Card className="space-y-4">
        <label className="flex items-center justify-between gap-4 cursor-pointer">
          <span className="font-semibold text-ink">{t("settings.simple_mode")}</span>
          <input type="checkbox" checked={simpleMode} onChange={(e) => setSimpleMode(e.target.checked)} className="w-6 h-6 accent-accent min-h-0" />
        </label>
        <label className="flex items-center justify-between gap-4 cursor-pointer">
          <span className="font-semibold text-ink">{t("settings.large_text")}</span>
          <input type="checkbox" checked={largeText} onChange={(e) => setLargeText(e.target.checked)} className="w-6 h-6 accent-accent min-h-0" />
        </label>
        <label className="flex items-center justify-between gap-4 cursor-pointer">
          <span className="font-semibold text-ink">{t("settings.dark_mode")}</span>
          <input type="checkbox" checked={darkMode} onChange={(e) => setDarkMode(e.target.checked)} className="w-6 h-6 accent-accent min-h-0" />
        </label>
        <label className="flex items-center justify-between gap-4 cursor-pointer">
          <span className="font-semibold text-ink">{t("toggle_simulated")}</span>
          <input type="checkbox" checked={includeSimulated} onChange={(e) => setIncludeSimulated(e.target.checked)} className="w-6 h-6 accent-accent min-h-0" />
        </label>
      </Card>

      <Card className="text-sm text-muted flex items-center justify-between">
        <span>Component Library Preview</span>
        <Link to="/design" className="text-accent font-bold underline min-h-0">Open /design</Link>
      </Card>
    </div>
  );
}
