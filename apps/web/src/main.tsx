import React, { useEffect } from "react";
import ReactDOM from "react-dom/client";
import "./i18n";
import "./index.css";
import App from "./App";

if ("serviceWorker" in navigator) {
  let hadController = Boolean(navigator.serviceWorker.controller);
  let reloadingForWorkerUpdate = false;
  navigator.serviceWorker.addEventListener("controllerchange", () => {
    if (!hadController) {
      hadController = true;
      return;
    }
    if (reloadingForWorkerUpdate) return;
    reloadingForWorkerUpdate = true;
    window.location.reload();
  });

  window.addEventListener("load", () => {
    navigator.serviceWorker
      .register("/sw.js", { updateViaCache: "none" })
      .then((registration) => registration.update().catch(() => {}))
      .catch(() => {});
  });
}

window.addEventListener("vite:preloadError", (event) => {
  event.preventDefault();
  const retryKey = `gebot_preload_retry:${window.location.pathname}`;
  const lastRetry = Number(sessionStorage.getItem(retryKey) || 0);
  if (!lastRetry || Date.now() - lastRetry > 30_000) {
    sessionStorage.setItem(retryKey, String(Date.now()));
    window.location.reload();
    return;
  }
  const root = document.getElementById("root");
  if (root) {
    const panel = document.createElement("main");
    panel.setAttribute("role", "alert");
    panel.setAttribute("style", "min-height:80vh;display:grid;place-items:center;background:#f7f6f2;color:#1e2e25;font:600 16px system-ui,sans-serif;text-align:center;padding:24px");
    panel.innerHTML = '<div><h1 style="font-size:24px">This page did not finish loading</h1><p style="color:#64736a">The connection or a recently updated page file may have interrupted loading.</p><button id="gebot-retry-page" style="border:0;border-radius:12px;background:#2f7d5b;color:white;padding:11px 18px;font:700 14px system-ui,sans-serif">Try again</button></div>';
    root.replaceChildren(panel);
    panel.querySelector("button")?.addEventListener("click", () => {
      sessionStorage.removeItem(retryKey);
      window.location.reload();
    });
  }
});

function Bootstrap() {
  useEffect(() => {
    document.getElementById("app-boot")?.remove();
    const retryKey = `gebot_preload_retry:${window.location.pathname}`;
    window.setTimeout(() => sessionStorage.removeItem(retryKey), 30_000);
  }, []);
  return <App />;
}

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <Bootstrap />
  </React.StrictMode>
);
