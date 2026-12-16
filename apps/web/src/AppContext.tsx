import React, { createContext, useContext, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";

interface AppPrefsContext {
  simpleMode: boolean;
  setSimpleMode: (v: boolean) => void;
  largeText: boolean;
  setLargeText: (v: boolean) => void;
  darkMode: boolean;
  setDarkMode: (v: boolean) => void;
  includeSimulated: boolean;
  setIncludeSimulated: (v: boolean) => void;
  languagePicked: boolean;
  markLanguagePicked: () => void;
  lang: string;
}

const Ctx = createContext<AppPrefsContext>({
  simpleMode: false,
  setSimpleMode: () => {},
  largeText: false,
  setLargeText: () => {},
  darkMode: false,
  setDarkMode: () => {},
  includeSimulated: true,
  setIncludeSimulated: () => {},
  languagePicked: false,
  markLanguagePicked: () => {},
  lang: "en",
});

export function AppProvider({ children }: { children: React.ReactNode }) {
  const { i18n } = useTranslation();
  const [simpleMode, setSimpleModeState] = useState(() => localStorage.getItem("kr_simple") === "true");
  const [largeText, setLargeTextState] = useState(() => localStorage.getItem("kr_large") === "true");
  const [darkMode, setDarkModeState] = useState(() => localStorage.getItem("kr_dark") === "true");
  const [includeSimulated, setIncludeSimulatedState] = useState(() => localStorage.getItem("kr_sim") !== "false");
  const [languagePicked, setLanguagePicked] = useState(() => localStorage.getItem("kr_lang_picked") === "true");

  useEffect(() => {
    document.documentElement.classList.toggle("large-text", largeText);
  }, [largeText]);

  useEffect(() => {
    document.documentElement.classList.toggle("dark", darkMode);
  }, [darkMode]);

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
        simpleMode,
        setSimpleMode,
        largeText,
        setLargeText,
        darkMode,
        setDarkMode,
        includeSimulated,
        setIncludeSimulated,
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
