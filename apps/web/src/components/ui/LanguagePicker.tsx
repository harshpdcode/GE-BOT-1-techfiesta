import { useTranslation } from "react-i18next";
import { Check } from "lucide-react";
import { Card } from "./Primitives";

const LANGUAGES = [
  { code: "gu", native: "ગુજરાતી", english: "Gujarati", region: "Anand, Rajkot, Surat" },
  { code: "mr", native: "मराठी", english: "Marathi", region: "Pune, Nashik, Satara" },
  { code: "hi", native: "हिन्दी", english: "Hindi", region: "All India" },
  { code: "en", native: "English", english: "English", region: "Officers & Experts" },
];

export function LanguagePicker({ onPicked }: { onPicked?: (code: string) => void }) {
  const { i18n } = useTranslation();

  const pick = (code: string) => {
    i18n.changeLanguage(code);
    localStorage.setItem("kr_lang", code);
    onPicked?.(code);
  };

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
        {LANGUAGES.map((l) => {
          const active = i18n.language === l.code;
          return (
            <button
              key={l.code}
              type="button"
              onClick={() => pick(l.code)}
              className={`text-left rounded-[18px] p-4 border-2 transition-all flex items-center justify-between ${
                active ? "border-accent bg-accent-soft/60" : "border-borderline bg-surface hover:border-accent/50"
              }`}
            >
              <div>
                <div className="text-2xl font-bold text-ink">{l.native}</div>
                <div className="text-sm text-muted">{l.english} • {l.region}</div>
              </div>
              {active && (
                <span className="w-8 h-8 rounded-full bg-accent text-white flex items-center justify-center">
                  <Check className="w-5 h-5" />
                </span>
              )}
            </button>
          );
        })}
      </div>
      <Card className="bg-canvas/70 text-xs text-muted">
        Architecture prepared for Punjabi (ਪੰਜਾਬੀ), Tamil (தமிழ்), Telugu (తెలుగు), Bengali (বাংলা), and Kannada (ಕನ್ನಡ).
      </Card>
    </div>
  );
}
