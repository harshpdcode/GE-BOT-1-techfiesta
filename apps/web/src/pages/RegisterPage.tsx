import React, { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { ShieldCheck, Sprout } from "lucide-react";
import { useAppPrefs } from "../AppContext";
import { api } from "../lib/api";
import { Button, Card } from "../components/ui/Primitives";
import { SUPPORTED_LANGUAGES } from "../i18n";

export function RegisterPage() {
  const { t, i18n } = useTranslation();
  const nav = useNavigate();
  const { setUser, markLanguagePicked } = useAppPrefs();
  const [name, setName] = useState("");
  const [phone, setPhone] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [language, setLanguage] = useState(i18n.language || "en");
  const [consentData, setConsentData] = useState(false);
  const [consentPhoto, setConsentPhoto] = useState(false);
  const [consentExif, setConsentExif] = useState(false);
  const [privacyPoints, setPrivacyPoints] = useState<string[]>([]);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    api
      .privacyNotice(language)
      .then((res) => setPrivacyPoints(res.points || []))
      .catch(() => {});
  }, [language]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    if (!consentData || !consentPhoto) {
      setError("Please accept data use and photo analysis consent to continue.");
      return;
    }
    setLoading(true);
    try {
      const res = await api.register({
        name: name.trim(),
        phone: phone.trim(),
        email: email.trim() || undefined,
        password,
        language,
        consent_data_use: consentData,
        consent_photo_use: consentPhoto,
        consent_exif_location: consentExif,
      });
      setUser(res.user);
      i18n.changeLanguage(language);
      localStorage.setItem("kr_lang", language);
      markLanguagePicked();
      nav("/onboarding");
    } catch (err: any) {
      setError(err.message || "Registration failed");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-canvas grid lg:grid-cols-2">
      <aside className="relative hidden overflow-hidden bg-accent p-12 text-white lg:flex lg:flex-col lg:justify-between"><Link to="/" className="text-xl font-bold">GE-BOT-1</Link><div className="relative z-10 max-w-xl"><Sprout className="h-12 w-12"/><h2 className="mt-6 text-5xl font-bold leading-tight">Start with your farm. Grow with better information.</h2><p className="mt-5 text-lg text-white/80">Map your fields, follow what is measured and plan the next step.</p></div><div className="absolute -bottom-20 -right-12 h-80 w-80 rounded-full border-[40px] border-white/10"/><span className="text-sm text-white/70">Your field workspace begins here</span></aside>
      <div className="flex min-h-screen items-center justify-center px-4 py-8">
      <div className="w-full max-w-lg space-y-5">
        <div className="text-center space-y-2">
          <div className="w-12 h-12 rounded-2xl bg-accent text-white mx-auto flex items-center justify-center shadow-sm">
            <Sprout className="w-7 h-7" />
          </div>
          <h1 className="text-2xl font-bold text-ink">{t("auth.register_title")}</h1>
          <p className="text-sm text-muted">{t("auth.register_sub")}</p>
        </div>

        <Card className="space-y-4">
          <form onSubmit={handleSubmit} className="space-y-4">
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label className="text-xs font-bold uppercase text-muted">{t("auth.full_name")}</label>
                <input
                  required
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  className="w-full mt-1 px-3 py-2.5 rounded-xl border border-borderline bg-canvas"
                />
              </div>
              <div>
                <label className="text-xs font-bold uppercase text-muted">{t("auth.phone")}</label>
                <input
                  required
                  value={phone}
                  onChange={(e) => setPhone(e.target.value)}
                  placeholder="98XXXXXXXX"
                  className="w-full mt-1 px-3 py-2.5 rounded-xl border border-borderline bg-canvas"
                />
              </div>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label className="text-xs font-bold uppercase text-muted">{t("auth.email_optional")}</label>
                <input
                  type="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  className="w-full mt-1 px-3 py-2.5 rounded-xl border border-borderline bg-canvas"
                />
              </div>
              <div>
                <label className="text-xs font-bold uppercase text-muted">{t("settings.language")}</label>
                <select
                  value={language}
                  onChange={(e) => {
                    setLanguage(e.target.value);
                    i18n.changeLanguage(e.target.value);
                  }}
                  className="w-full mt-1 px-3 py-2.5 rounded-xl border border-borderline bg-canvas"
                >
                  {SUPPORTED_LANGUAGES.map((l) => (
                    <option key={l.code} value={l.code}>
                      {l.nativeName} ({l.englishName})
                    </option>
                  ))}
                </select>
              </div>
            </div>

            <div>
              <label className="text-xs font-bold uppercase text-muted">{t("auth.password")}</label>
              <input
                required
                minLength={8}
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="w-full mt-1 px-3 py-2.5 rounded-xl border border-borderline bg-canvas"
              />
            </div>

            {/* Privacy Notice & Consents */}
            <div className="rounded-2xl bg-canvas border border-borderline p-3.5 space-y-2.5 text-xs">
              <div className="flex items-center gap-1.5 font-bold text-ink">
                <ShieldCheck className="w-4 h-4 text-accent" />
                <span>{t("auth.privacy_heading")}</span>
              </div>
              {privacyPoints.length > 0 && (
                <ul className="list-disc pl-4 text-muted space-y-1">
                  {privacyPoints.map((pt, idx) => (
                    <li key={idx}>{pt}</li>
                  ))}
                </ul>
              )}
              <label className="flex items-start gap-2.5 cursor-pointer pt-1">
                <input
                  type="checkbox"
                  checked={consentData}
                  onChange={(e) => setConsentData(e.target.checked)}
                  className="w-4 h-4 min-h-0 mt-0.5 accent-accent"
                />
                <span className="text-ink">{t("auth.consent_data")}</span>
              </label>
              <label className="flex items-start gap-2.5 cursor-pointer">
                <input
                  type="checkbox"
                  checked={consentPhoto}
                  onChange={(e) => setConsentPhoto(e.target.checked)}
                  className="w-4 h-4 min-h-0 mt-0.5 accent-accent"
                />
                <span className="text-ink">{t("auth.consent_photo")}</span>
              </label>
              <label className="flex items-start gap-2.5 cursor-pointer">
                <input
                  type="checkbox"
                  checked={consentExif}
                  onChange={(e) => setConsentExif(e.target.checked)}
                  className="w-4 h-4 min-h-0 mt-0.5 accent-accent"
                />
                <span className="text-muted">{t("auth.consent_exif")}</span>
              </label>
            </div>

            {error && (
              <div className="rounded-xl bg-red-50 border border-status-red/30 p-3 text-sm text-red-900 font-medium">
                {error}
              </div>
            )}

            <Button type="submit" disabled={loading} className="w-full">
              {loading ? t("auth.registering") : t("auth.register_btn")}
            </Button>
          </form>

          <div className="pt-3 border-t border-borderline text-center text-sm">
            <Link to="/login" className="font-semibold text-accent hover:underline">
              {t("auth.have_account")}
            </Link>
          </div>
        </Card>
      </div>
      </div>
    </div>
  );
}
