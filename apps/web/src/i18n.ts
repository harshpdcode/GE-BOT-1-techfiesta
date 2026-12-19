import i18n from "i18next";
import { initReactI18next } from "react-i18next";
import en from "./locales/en.json";
import hi from "./locales/hi.json";
import mr from "./locales/mr.json";
import gu from "./locales/gu.json";
import pa from "./locales/pa.json";
import bn from "./locales/bn.json";
import ta from "./locales/ta.json";
import te from "./locales/te.json";
import kn from "./locales/kn.json";
import ml from "./locales/ml.json";
import or from "./locales/or.json";

export interface LanguageOption {
  code: string;
  nativeName: string;
  englishName: string;
  reviewed: boolean;
  regionHint: string;
}

export const SUPPORTED_LANGUAGES: LanguageOption[] = [
  { code: "en", nativeName: "English", englishName: "English", reviewed: true, regionHint: "Pan-India" },
  { code: "gu", nativeName: "ગુજરાતી", englishName: "Gujarati", reviewed: true, regionHint: "Gujarat" },
  { code: "mr", nativeName: "मराठी", englishName: "Marathi", reviewed: true, regionHint: "Maharashtra" },
  { code: "hi", nativeName: "हिन्दी", englishName: "Hindi", reviewed: true, regionHint: "North & Central India" },
  { code: "pa", nativeName: "ਪੰਜਾਬੀ", englishName: "Punjabi", reviewed: false, regionHint: "Punjab / Haryana" },
  { code: "bn", nativeName: "বাংলা", englishName: "Bengali", reviewed: false, regionHint: "West Bengal" },
  { code: "ta", nativeName: "தமிழ்", englishName: "Tamil", reviewed: false, regionHint: "Tamil Nadu" },
  { code: "te", nativeName: "తెలుగు", englishName: "Telugu", reviewed: false, regionHint: "AP / Telangana" },
  { code: "kn", nativeName: "ಕನ್ನಡ", englishName: "Kannada", reviewed: false, regionHint: "Karnataka" },
  { code: "ml", nativeName: "മലയാളം", englishName: "Malayalam", reviewed: false, regionHint: "Kerala" },
  { code: "or", nativeName: "ଓଡ଼ିଆ", englishName: "Odia", reviewed: false, regionHint: "Odisha" },
];

export const REVIEWED_LANGUAGES = new Set(
  SUPPORTED_LANGUAGES.filter((l) => l.reviewed).map((l) => l.code)
);

const savedLang = typeof window !== "undefined" ? localStorage.getItem("kr_lang") || "en" : "en";

i18n.use(initReactI18next).init({
  resources: {
    en: { translation: en },
    hi: { translation: hi },
    mr: { translation: mr },
    gu: { translation: gu },
    pa: { translation: pa },
    bn: { translation: bn },
    ta: { translation: ta },
    te: { translation: te },
    kn: { translation: kn },
    ml: { translation: ml },
    or: { translation: or },
  },
  lng: savedLang,
  fallbackLng: "en",
  interpolation: {
    escapeValue: false,
  },
});

document.documentElement.lang = savedLang;
i18n.on("languageChanged", (language) => {
  document.documentElement.lang = language;
});

export default i18n;
