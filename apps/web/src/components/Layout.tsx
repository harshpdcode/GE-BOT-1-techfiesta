import React, { useEffect, useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { useTranslation } from "react-i18next";
import {
  Activity,
  BarChart3,
  Bell,
  Camera,
  CheckCircle2,
  FileCheck2,
  Globe,
  Home,
  LayoutGrid,
  MapPin,
  Menu,
  MessageCircle,
  Moon,
  RefreshCw,
  Settings,
  Sprout,
  Stethoscope,
  Sun,
  X,
} from "lucide-react";
import { useAppPrefs } from "../AppContext";

export function Layout({ children }: { children: React.ReactNode }) {
  const { t, i18n } = useTranslation();
  const loc = useLocation();
  const { includeSimulated, setIncludeSimulated, simpleMode, darkMode, setDarkMode } = useAppPrefs();
  const [menuOpen, setMenuOpen] = useState(false);
  const [clock, setClock] = useState(() => new Date().toLocaleTimeString());
  const [toast, setToast] = useState("");

  useEffect(() => {
    const iv = window.setInterval(() => setClock(new Date().toLocaleTimeString()), 1000);
    return () => window.clearInterval(iv);
  }, []);

  const navItems = [
    { to: "/dashboard", label: "Dashboard", icon: <BarChart3 className="w-5 h-5" /> },
    { to: "/", label: t("nav.home"), icon: <Home className="w-5 h-5" /> },
    { to: "/scan", label: "Foliar AI Scanner", icon: <Camera className="w-5 h-5" /> },
    { to: "/fields", label: t("nav.fields"), icon: <MapPin className="w-5 h-5" /> },
    { to: "/alerts", label: t("nav.alerts"), icon: <Bell className="w-5 h-5" /> },
    { to: "/ask", label: t("home.ask_helper"), icon: <MessageCircle className="w-5 h-5" /> },
    { to: "/expert", label: "Expert Console", icon: <Stethoscope className="w-5 h-5" /> },
    { to: "/evidence", label: "Measured Evidence", icon: <FileCheck2 className="w-5 h-5" /> },
    { to: "/design", label: "UI Components", icon: <LayoutGrid className="w-5 h-5" /> },
    { to: "/settings", label: t("nav.settings"), icon: <Settings className="w-5 h-5" /> },
  ];

  const mobileBottomNav = [
    { to: "/", label: t("nav.home"), icon: <Home className="w-5 h-5" /> },
    { to: "/scan", label: t("nav.scan"), icon: <Camera className="w-5 h-5" /> },
    { to: "/dashboard", label: t("nav.dashboard"), icon: <BarChart3 className="w-5 h-5" /> },
    { to: "/alerts", label: t("nav.alerts"), icon: <Bell className="w-5 h-5" /> },
    { to: "/ask", label: t("nav.ask"), icon: <MessageCircle className="w-5 h-5" /> },
  ];

  const handleRefresh = () => {
    setToast("Telemetry & Alerts Refreshed!");
    window.setTimeout(() => setToast(""), 2400);
    window.dispatchEvent(new CustomEvent("gebot-refresh"));
  };

  return (
    <div className="min-h-screen flex bg-canvas text-ink">
      {/* Desktop Persistent Sidebar (Reference Layout) */}
      <aside className="no-print hidden lg:flex lg:flex-col w-64 shrink-0 bg-surface border-r border-borderline sticky top-0 h-screen">
        <Link to="/" className="px-5 py-4 border-b border-borderline flex items-center gap-3 min-h-0">
          <span className="w-10 h-10 rounded-xl bg-accent text-white flex items-center justify-center shadow-sm shrink-0">
            <Sprout className="w-6 h-6" />
          </span>
          <div className="leading-tight">
            <div className="font-bold text-lg text-ink">GE-BOT-1</div>
            <div className="text-[10px] font-bold tracking-wider uppercase text-accent">
              SMART CROP ADVISORY
            </div>
          </div>
        </Link>

        <nav className="flex-1 overflow-y-auto px-3 py-4 space-y-1">
          {navItems.map((item) => {
            const active = loc.pathname === item.to;
            return (
              <Link
                key={item.to}
                to={item.to}
                className={`px-3.5 py-2.5 rounded-[12px] text-sm font-semibold flex items-center gap-3 min-h-[44px] transition-all ${
                  active
                    ? "bg-[#1565D8] text-white shadow-[0_4px_12px_rgba(21,101,216,0.28)]"
                    : "text-muted hover:text-ink hover:bg-canvas"
                }`}
              >
                {item.icon}
                <span className="truncate">{item.label}</span>
              </Link>
            );
          })}
        </nav>

        <div className="p-3 border-t border-borderline text-xs text-muted space-y-2">
          <div className="flex items-center gap-2 font-semibold text-accent-deep">
            <Activity className="w-4 h-4" /> ONNX CPU Ready
          </div>
          <label className="flex items-center justify-between gap-2 cursor-pointer">
            <span>Demo Fields</span>
            <input
              type="checkbox"
              checked={includeSimulated}
              onChange={(e) => setIncludeSimulated(e.target.checked)}
              className="w-4 h-4 accent-[#1565D8] min-h-0"
            />
          </label>
        </div>
      </aside>

      {/* Main Content Shell */}
      <div className="flex-1 min-w-0 flex flex-col">
        {includeSimulated && (
          <div className="no-print bg-amber-50 border-b border-status-amber/35 text-amber-950 px-4 py-1 text-xs font-semibold flex items-center justify-between gap-2">
            <span>{t("simulated_ribbon")}</span>
            <button
              type="button"
              onClick={() => setIncludeSimulated(false)}
              className="underline min-h-0 py-0.5 font-bold"
            >
              Hide simulated
            </button>
          </div>
        )}

        {/* Crisp Top Utility Header */}
        <header className="no-print sticky top-0 z-30 bg-surface/95 backdrop-blur border-b border-borderline">
          <div className="px-4 sm:px-6 h-16 flex items-center justify-between gap-3">
            <div className="flex items-center gap-2.5">
              <Link to="/" className="lg:hidden flex items-center gap-2 font-bold text-base text-ink min-h-0">
                <span className="w-9 h-9 rounded-xl bg-accent text-white flex items-center justify-center shrink-0">
                  <Sprout className="w-5 h-5" />
                </span>
                <span>GE-BOT-1</span>
              </Link>
              <div className="hidden lg:flex items-center gap-2 text-sm font-bold text-ink">
                <span className="w-2.5 h-2.5 rounded-full bg-accent animate-pulse" />
                <span>GE-BOT-1 Early Warning &amp; Agronomy Telemetry</span>
              </div>
            </div>

            <div className="flex items-center gap-2">
              <span className="hidden sm:inline-block text-xs font-mono text-muted px-2">{clock}</span>

              <button
                type="button"
                onClick={() => setDarkMode(!darkMode)}
                aria-label="Toggle theme"
                className="w-10 h-10 min-h-[40px] rounded-xl border border-borderline bg-surface hover:bg-canvas flex items-center justify-center text-muted"
              >
                {darkMode ? <Sun className="w-4 h-4" /> : <Moon className="w-4 h-4" />}
              </button>

              <div className="relative flex items-center">
                <Globe className="w-4 h-4 text-muted absolute left-2.5 pointer-events-none" />
                <select
                  aria-label="Language"
                  value={i18n.language}
                  onChange={(e) => {
                    i18n.changeLanguage(e.target.value);
                    localStorage.setItem("kr_lang", e.target.value);
                  }}
                  className="pl-8 pr-2 min-h-[40px] h-10 rounded-xl border border-borderline bg-surface text-xs font-bold text-ink"
                >
                  <option value="gu">ગુજરાતી</option>
                  <option value="mr">मराठी</option>
                  <option value="hi">हिन्दी</option>
                  <option value="en">EN</option>
                </select>
              </div>

              <button
                type="button"
                onClick={handleRefresh}
                className="hidden sm:inline-flex items-center gap-1.5 px-3 min-h-[40px] h-10 rounded-xl border border-borderline bg-surface hover:bg-canvas text-xs font-bold text-[#1565D8]"
              >
                <RefreshCw className="w-3.5 h-3.5" /> Refresh
              </button>

              <Link
                to="/settings"
                aria-label={t("nav.settings")}
                className="hidden sm:flex w-10 h-10 min-h-[40px] rounded-xl border border-borderline bg-surface hover:bg-canvas items-center justify-center text-muted"
              >
                <Settings className="w-4 h-4" />
              </Link>

              <button
                type="button"
                onClick={() => setMenuOpen((o) => !o)}
                className="lg:hidden w-10 h-10 min-h-[40px] rounded-xl border border-borderline flex items-center justify-center text-ink"
                aria-label="Menu"
              >
                {menuOpen ? <X className="w-5 h-5" /> : <Menu className="w-5 h-5" />}
              </button>
            </div>
          </div>

          {menuOpen && (
            <div className="lg:hidden border-t border-borderline bg-surface px-4 py-3 grid grid-cols-2 gap-2">
              {navItems.map((item) => (
                <Link
                  key={item.to}
                  to={item.to}
                  onClick={() => setMenuOpen(false)}
                  className="px-3 py-2.5 rounded-xl bg-canvas border border-borderline text-xs font-semibold inline-flex items-center gap-2 min-h-[44px]"
                >
                  {item.icon}
                  <span>{item.label}</span>
                </Link>
              ))}
            </div>
          )}
        </header>

        {toast && (
          <div className="fixed top-20 right-4 z-50 bg-surface border border-accent/40 shadow-lg rounded-xl px-4 py-2.5 flex items-center gap-2 text-sm font-bold text-ink">
            <CheckCircle2 className="w-5 h-5 text-accent" />
            <span>{toast}</span>
          </div>
        )}

        <main className="flex-1 max-w-6xl w-full mx-auto px-3 sm:px-6 py-5 pb-24 lg:pb-10">
          {children}
        </main>

        {/* Floating Assistant Shortcut (Reference Bottom-Right Pill) */}
        <Link
          to="/ask"
          aria-label={t("home.ask_helper")}
          className="no-print hidden lg:flex fixed bottom-6 right-6 z-40 w-14 h-14 min-h-[56px] rounded-full bg-[#1565D8] text-white shadow-[0_6px_20px_rgba(21,101,216,0.35)] items-center justify-center hover:scale-105 transition-transform"
        >
          <MessageCircle className="w-6 h-6" />
        </Link>

        {!simpleMode && (
          <nav className="no-print lg:hidden fixed bottom-0 left-0 right-0 z-30 bg-surface border-t border-borderline grid grid-cols-5">
            {mobileBottomNav.map((item) => {
              const active = loc.pathname === item.to;
              return (
                <Link
                  key={item.to}
                  to={item.to}
                  className={`flex flex-col items-center justify-center py-2 text-[11px] font-semibold min-h-[56px] ${
                    active ? "text-[#1565D8]" : "text-muted"
                  }`}
                >
                  {item.icon}
                  <span className="mt-0.5 truncate max-w-[68px]">{item.label}</span>
                </Link>
              );
            })}
          </nav>
        )}
      </div>
    </div>
  );
}
