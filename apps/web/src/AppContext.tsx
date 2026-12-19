import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { api, AuthUser } from "./lib/api";

interface AppPrefsContext {
  user: AuthUser | null;
  loadingUser: boolean;
  refreshUser: () => Promise<AuthUser | null>;
  setUser: (u: AuthUser | null) => void;
  logout: () => Promise<void>;
  activeFarmId: string;
  setActiveFarmId: (id: string) => void;
  activePlotId: string;
  setActivePlotId: (id: string) => void;
  simpleMode: boolean;
  setSimpleMode: (v: boolean) => void;
  largeText: boolean;
  setLargeText: (v: boolean) => void;
  darkMode: boolean;
  setDarkMode: (v: boolean) => void;
  includeSimulated: boolean;
  setIncludeSimulated: (v: boolean) => void;
  sharedDemo: { enabled: boolean; robotCount: number; robots: any[]; fields: any[] };
  languagePicked: boolean;
  markLanguagePicked: () => void;
  lang: string;
}

const Ctx = createContext<AppPrefsContext>({
  user: null,
  loadingUser: true,
  refreshUser: async () => null,
  setUser: () => {},
  logout: async () => {},
  activeFarmId: "",
  setActiveFarmId: () => {},
  activePlotId: "",
  setActivePlotId: () => {},
  simpleMode: false,
  setSimpleMode: () => {},
  largeText: false,
  setLargeText: () => {},
  darkMode: false,
  setDarkMode: () => {},
  includeSimulated: true,
  setIncludeSimulated: () => {},
  sharedDemo: { enabled: false, robotCount: 0, robots: [], fields: [] },
  languagePicked: false,
  markLanguagePicked: () => {},
  lang: "en",
});

export function AppProvider({ children }: { children: React.ReactNode }) {
  const { i18n } = useTranslation();
  const [user, setUser] = useState<AuthUser | null>(null);
  const [loadingUser, setLoadingUser] = useState(true);
  const [activeFarmId, setActiveFarmIdState] = useState(() => localStorage.getItem("gebot_farm_id") || "");
  const [activePlotId, setActivePlotIdState] = useState(() => localStorage.getItem("gebot_plot_id") || "");
  const [simpleMode, setSimpleModeState] = useState(() => localStorage.getItem("kr_simple") === "true");
  const [largeText, setLargeTextState] = useState(() => localStorage.getItem("kr_large") === "true");
  const [darkMode, setDarkModeState] = useState(() => localStorage.getItem("kr_dark") === "true");
  const [includeSimulated, setIncludeSimulatedState] = useState(() => localStorage.getItem("kr_sim") !== "false");
  const [sharedDemo, setSharedDemo] = useState<{ enabled: boolean; robotCount: number; robots: any[]; fields: any[] }>({ enabled: false, robotCount: 0, robots: [], fields: [] });
  const [languagePicked, setLanguagePicked] = useState(() => localStorage.getItem("kr_lang_picked") === "true");

  const refreshUser = useCallback(async () => {
    setLoadingUser(true);
    if (typeof document !== "undefined" && !document.cookie.includes("gebot_csrf=")) {
      setUser(null);
      setLoadingUser(false);
      return null;
    }
    try {
      const res = await api.me();
      setUser(res.user);
      if (res.user?.role !== "admin") {
        try {
          const demo = await api.demoAccess();
          setSharedDemo({ enabled: demo.enabled, robotCount: demo.robot_count || 0, robots: demo.robots || [], fields: demo.fields || [] });
        } catch {
          setSharedDemo({ enabled: false, robotCount: 0, robots: [], fields: [] });
        }
      } else setSharedDemo({ enabled: false, robotCount: 0, robots: [], fields: [] });
      if (res.user?.language && !localStorage.getItem("kr_lang")) {
        i18n.changeLanguage(res.user.language);
        localStorage.setItem("kr_lang", res.user.language);
      }
      return res.user;
    } catch {
      setUser(null);
      return null;
    } finally {
      setLoadingUser(false);
    }
  }, [i18n]);

  useEffect(() => {
    refreshUser();
  }, [refreshUser]);

  useEffect(() => {
    let active = true;
    if (user?.role !== "farmer") { setSharedDemo({ enabled: false, robotCount: 0, robots: [], fields: [] }); return; }
    const syncDemoAccess = () => api.demoAccess().then((demo) => {
      if (active) setSharedDemo({ enabled: demo.enabled, robotCount: demo.robot_count || 0, robots: demo.robots || [], fields: demo.fields || [] });
    }).catch(() => { if (active) setSharedDemo({ enabled: false, robotCount: 0, robots: [], fields: [] }); });
    void syncDemoAccess();
    const interval = window.setInterval(syncDemoAccess, 20_000);
    window.addEventListener("gebot-refresh", syncDemoAccess);
    return () => { active = false; window.clearInterval(interval); window.removeEventListener("gebot-refresh", syncDemoAccess); };
  }, [user?.id, user?.role]);

  const logout = async () => {
    try {
      await api.logout();
    } catch {
      // ignore
    }
    setUser(null);
    setSharedDemo({ enabled: false, robotCount: 0, robots: [], fields: [] });
    setActiveFarmIdState("");
    setActivePlotIdState("");
    localStorage.removeItem("gebot_farm_id");
    localStorage.removeItem("gebot_plot_id");
  };

  useEffect(() => {
    document.documentElement.classList.toggle("large-text", largeText);
  }, [largeText]);

  useEffect(() => {
    document.documentElement.classList.toggle("dark", darkMode);
  }, [darkMode]);

  const setActiveFarmId = (id: string) => {
    setActiveFarmIdState(id);
    if (id) localStorage.setItem("gebot_farm_id", id);
    else localStorage.removeItem("gebot_farm_id");
  };
  const setActivePlotId = (id: string) => {
    setActivePlotIdState(id);
    if (id) localStorage.setItem("gebot_plot_id", id);
    else localStorage.removeItem("gebot_plot_id");
  };
  const setSimpleMode = (v: boolean) => {
    setSimpleModeState(v);
    localStorage.setItem("kr_simple", String(v));
  };
  const setLargeText = (v: boolean) => {
    setLargeTextState(v);
    localStorage.setItem("kr_large", String(v));
  };
  const setDarkMode = (v: boolean) => {
    setDarkModeState(v);
    localStorage.setItem("kr_dark", String(v));
  };
  const setIncludeSimulated = (v: boolean) => {
    setIncludeSimulatedState(v);
    localStorage.setItem("kr_sim", String(v));
  };
  const markLanguagePicked = () => {
    setLanguagePicked(true);
    localStorage.setItem("kr_lang_picked", "true");
  };

  return (
    <Ctx.Provider
      value={{
        user,
        loadingUser,
        refreshUser,
        setUser,
        logout,
        activeFarmId,
        setActiveFarmId,
        activePlotId,
        setActivePlotId,
        simpleMode,
        setSimpleMode,
        largeText,
        setLargeText,
        darkMode,
        setDarkMode,
        includeSimulated,
        setIncludeSimulated,
        sharedDemo,
        languagePicked,
        markLanguagePicked,
        lang: i18n.language || "en",
      }}
    >
      {children}
    </Ctx.Provider>
  );
}

export function useAppPrefs() {
  return useContext(Ctx);
}
