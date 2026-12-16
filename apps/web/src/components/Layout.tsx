import React, { useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { useTranslation } from "react-i18next";
import {
  BarChart3,
  Bell,
  Camera,
  FileCheck2,
  Home,
  MapPin,
  Menu,
  MessageCircle,
  Settings,
  Sprout,
  Stethoscope,
  X,
} from "lucide-react";
import { useAppPrefs } from "../AppContext";

export function Layout({ children }: { children: React.ReactNode }) {
  const { t } = useTranslation();
  const loc = useLocation();
  const { includeSimulated, setIncludeSimulated, simpleMode } = useAppPrefs();
  const [menuOpen, setMenuOpen] = useState(false);

  const primaryNav = [
    { to: "/", label: t("nav.home"), icon: <Home className="w-5 h-5" /> },
    { to: "/scan", label: t("nav.scan"), icon: <Camera className="w-5 h-5" /> },
    { to: "/fields", label: t("nav.fields"), icon: <MapPin className="w-5 h-5" /> },
    { to: "/alerts", label: t("nav.alerts"), icon: <Bell className="w-5 h-5" /> },
    { to: "/ask", label: t("nav.ask"), icon: <MessageCircle className="w-5 h-5" /> },
  ];

  const secondaryNav = [
    { to: "/expert", label: t("nav.expert"), icon: <Stethoscope className="w-4 h-4" /> },
    { to: "/dashboard", label: t("nav.dashboard"), icon: <BarChart3 className="w-4 h-4" /> },
    { to: "/evidence", label: t("nav.evidence"), icon: <FileCheck2 className="w-4 h-4" /> },
    { to: "/settings", label: t("nav.settings"), icon: <Settings className="w-4 h-4" /> },
  ];

  return (
    <div className="min-h-screen flex flex-col bg-canvas text-ink">
      {includeSimulated && (
        <div className="no-print bg-amber-100 border-b border-status-amber/40 text-amber-950 px-4 py-1.5 text-xs sm:text-sm font-semibold flex flex-wrap items-center justify-between gap-2">
          <span>{t("simulated_ribbon")}</span>
          <button
            type="button"
            onClick={() => setIncludeSimulated(false)}
            className="underline min-h-0 py-0.5 text-xs font-bold"
          >
            Hide simulated
          </button>
        </div>
      )}

      <header className="no-print sticky top-0 z-30 bg-surface/95 backdrop-blur border-b border-borderline">
        <div className="max-w-6xl mx-auto px-3 sm:px-6 h-16 flex items-center justify-between gap-3">
          <Link to="/" className="flex items-center gap-2 font-bold text-lg text-ink min-h-0">
            <span className="w-9 h-9 rounded-xl bg-accent text-white flex items-center justify-center shrink-0">
              <Sprout className="w-5 h-5" />
            </span>
            <span>KhetRaksha</span>
          </Link>

          <nav className="hidden lg:flex items-center gap-1">
            {[...primaryNav, ...secondaryNav].map((item) => {
              const active = loc.pathname === item.to;
              return (
                <Link
                  key={item.to}
                  to={item.to}
                  className={`px-3 py-2 rounded-xl text-sm font-semibold inline-flex items-center gap-1.5 min-h-[40px] transition-colors ${
                    active ? "bg-accent-soft text-accent-deep" : "text-muted hover:text-ink hover:bg-canvas"
                  }`}
                >
                  {item.icon}
                  <span>{item.label}</span>
                </Link>
              );
            })}
          </nav>

          <div className="flex items-center gap-2 lg:hidden">
            <Link
              to="/settings"
              className="p-2 rounded-xl border border-borderline text-ink min-h-[44px] min-w-[44px] flex items-center justify-center"
              aria-label={t("nav.settings")}
            >
              <Settings className="w-5 h-5" />
            </Link>
            <button
              type="button"
              onClick={() => setMenuOpen((o) => !o)}
              className="p-2 rounded-xl border border-borderline text-ink min-h-[44px] min-w-[44px] flex items-center justify-center"
              aria-label="Menu"
            >
              {menuOpen ? <X className="w-5 h-5" /> : <Menu className="w-5 h-5" />}
            </button>
          </div>
        </div>

        {menuOpen && (
          <div className="lg:hidden border-t border-borderline bg-surface px-4 py-3 grid grid-cols-2 gap-2">
            {secondaryNav.map((item) => (
              <Link
                key={item.to}
                to={item.to}
                onClick={() => setMenuOpen(false)}
                className="px-3 py-2.5 rounded-xl bg-canvas border border-borderline text-sm font-semibold inline-flex items-center gap-2"
              >
                {item.icon}
                <span>{item.label}</span>
              </Link>
            ))}
            <Link
              to="/design"
              onClick={() => setMenuOpen(false)}
              className="px-3 py-2.5 rounded-xl bg-canvas border border-borderline text-sm font-semibold inline-flex items-center gap-2"
            >
              Design System
            </Link>
          </div>
        )}
      </header>

      <main className="flex-1 max-w-6xl w-full mx-auto px-3 sm:px-6 py-5 pb-24 lg:pb-8">
        {children}
      </main>

      {!simpleMode && (
        <nav className="no-print lg:hidden fixed bottom-0 left-0 right-0 z-30 bg-surface border-t border-borderline grid grid-cols-5">
          {primaryNav.map((item) => {
            const active = loc.pathname === item.to;
            return (
              <Link
                key={item.to}
                to={item.to}
                className={`flex flex-col items-center justify-center py-2 text-[11px] font-semibold min-h-[56px] ${
                  active ? "text-accent" : "text-muted"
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
  );
}
