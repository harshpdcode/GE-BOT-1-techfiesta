import { useTranslation } from "react-i18next";
import { Check } from "lucide-react";
import { SUPPORTED_LANGUAGES } from "../../i18n";

export function LanguagePicker({ onPicked }: { onPicked?: (code: string) => void }) {
  const { i18n, t } = useTranslation();

  const pick = (code: string) => {
    i18n.changeLanguage(code);
    localStorage.setItem("kr_lang", code);
    onPicked?.(code);
  };

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
        {SUPPORTED_LANGUAGES.map((l) => {
          const active = i18n.language === l.code;
          return (
            <button
              key={l.code}
              type="button"
              onClick={() => pick(l.code)}
              className={`text-left rounded-[16px] p-3.5 border-2 transition-all flex items-center justify-between gap-2 ${
                active ? "border-accent bg-accent-soft/60" : "border-borderline bg-surface hover:border-accent/50"
              }`}
            >
              <div className="min-w-0">
                <div className="text-xl font-bold text-ink truncate">{l.nativeName}</div>
                <div className="text-xs text-muted truncate">
                  {l.englishName} • {l.regionHint}
                </div>
                {!l.reviewed && (
                  <span className="inline-block mt-1 text-[10px] font-semibold px-2 py-0.5 rounded-full bg-amber-50 text-amber-800 border border-amber-200">
                    {t("lang_picker.under_review")}
                  </span>
                )}
              </div>
              {active && (
                <span className="w-7 h-7 rounded-full bg-accent text-white flex items-center justify-center shrink-0">
                  <Check className="w-4 h-4" />
                </span>
              )}
            </button>
          );
        })}
      </div>
    </div>
  );
}
