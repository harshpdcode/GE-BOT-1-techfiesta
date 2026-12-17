import React, { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { Globe, Lock, Phone, Sprout } from "lucide-react";
import { useAppPrefs } from "../AppContext";
import { api } from "../lib/api";
import { Button, Card } from "../components/ui/Primitives";
import { SUPPORTED_LANGUAGES } from "../i18n";

export function LoginPage() {
  const { t, i18n } = useTranslation();
  const nav = useNavigate();
  const { setUser, markLanguagePicked } = useAppPrefs();
  const [identifier, setIdentifier] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      const res = await api.login({ identifier: identifier.trim(), password });
      setUser(res.user);
      if (res.user.language) {
        i18n.changeLanguage(res.user.language);
        localStorage.setItem("kr_lang", res.user.language);
      }
      markLanguagePicked();
      if (res.user.role === "admin") {
        nav("/admin");
      } else if (res.user.onboarding_status !== "completed") {
        nav("/onboarding");
      } else {
        nav("/");
      }
    } catch (err: any) {
      setError(err.message || "Invalid credentials");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-canvas flex flex-col justify-center items-center px-4 py-8">
      <div className="w-full max-w-md space-y-5">
        <div className="text-center space-y-2">
          <div className="w-14 h-14 rounded-2xl bg-accent text-white mx-auto flex items-center justify-center shadow-md">
            <Sprout className="w-8 h-8" />
          </div>
          <h1 className="text-2xl font-bold text-ink">{t("auth.login_title")}</h1>
          <p className="text-sm text-muted">{t("auth.login_sub")}</p>
        </div>

        {/* Language Quick Switcher */}
        <div className="flex items-center justify-center gap-2">
          <Globe className="w-4 h-4 text-muted" />
          <select
            aria-label="Language"
            value={i18n.language}
            onChange={(e) => {
              i18n.changeLanguage(e.target.value);
              localStorage.setItem("kr_lang", e.target.value);
            }}
            className="px-3 py-1.5 rounded-xl border border-borderline bg-surface text-sm min-h-[40px]"
          >
            {SUPPORTED_LANGUAGES.map((l) => (
              <option key={l.code} value={l.code}>
                {l.nativeName} ({l.englishName})
              </option>
            ))}
          </select>
        </div>

        <Card className="space-y-4">
          <form onSubmit={handleSubmit} className="space-y-4">
            <div className="space-y-1">
              <label className="text-xs font-bold uppercase text-muted">{t("auth.phone_or_email")}</label>
              <div className="relative">
                <Phone className="w-4 h-4 text-muted absolute left-3.5 top-4" />
                <input
                  required
                  value={identifier}
                  onChange={(e) => setIdentifier(e.target.value)}
                  placeholder="98XXXXXXXX"
                  className="w-full pl-10 pr-3 py-3 rounded-xl border border-borderline bg-canvas text-ink"
                />
              </div>
            </div>

            <div className="space-y-1">
              <label className="text-xs font-bold uppercase text-muted">{t("auth.password")}</label>
              <div className="relative">
                <Lock className="w-4 h-4 text-muted absolute left-3.5 top-4" />
                <input
                  required
                  type="password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="••••••••"
                  className="w-full pl-10 pr-3 py-3 rounded-xl border border-borderline bg-canvas text-ink"
                />
              </div>
            </div>

            {error && (
              <div className="rounded-xl bg-red-50 border border-status-red/30 p-3 text-sm text-red-900 font-medium">
                {error}
              </div>
            )}

            <Button type="submit" disabled={loading} className="w-full">
              {loading ? t("auth.signing_in") : t("auth.login_btn")}
            </Button>
          </form>

          <div className="pt-3 border-t border-borderline text-center text-sm">
            <Link to="/register" className="font-semibold text-accent hover:underline">
              {t("auth.no_account")}
            </Link>
          </div>
        </Card>
      </div>
    </div>
  );
}
