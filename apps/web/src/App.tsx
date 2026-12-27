import React, { Component, lazy, Suspense, useEffect, useLayoutEffect, useState } from "react";
import { MotionConfig } from "framer-motion";
import { BrowserRouter, Navigate, Route, Routes, useLocation } from "react-router-dom";
import { Activity, AlertTriangle, ArrowRight, RotateCw, Sprout } from "lucide-react";
import { motion } from "framer-motion";
import { useTranslation } from "react-i18next";
import { AppProvider } from "./AppContext";
import { Layout } from "./components/Layout";
import { Skeleton } from "./components/ui/Primitives";
const HomePage = lazy(() => import("./pages/HomePage").then((m) => ({ default: m.HomePage })));
const LoginPage = lazy(() => import("./pages/LoginPage").then((m) => ({ default: m.LoginPage })));
const RegisterPage = lazy(() => import("./pages/RegisterPage").then((m) => ({ default: m.RegisterPage })));
const OnboardingPage = lazy(() => import("./pages/OnboardingPage").then((m) => ({ default: m.OnboardingPage })));
const ScanPage = lazy(() => import("./pages/ScanPage").then((m) => ({ default: m.ScanPage })));
const ResultPage = lazy(() => import("./pages/ResultPage").then((m) => ({ default: m.ResultPage })));
const FieldsPage = lazy(() => import("./pages/FieldsPage").then((m) => ({ default: m.FieldsPage })));
const FieldDetailPage = lazy(() => import("./pages/FieldDetailPage").then((m) => ({ default: m.FieldDetailPage })));
const SoilCardPage = lazy(() => import("./pages/SoilCardPage").then((m) => ({ default: m.SoilCardPage })));
const NextCropPage = lazy(() => import("./pages/NextCropPage").then((m) => ({ default: m.NextCropPage })));
const FertilizerPage = lazy(() => import("./pages/FertilizerPage").then((m) => ({ default: m.FertilizerPage })));
const AlertsPage = lazy(() => import("./pages/AlertsPage").then((m) => ({ default: m.AlertsPage })));
const AskPage = lazy(() => import("./pages/AskPage").then((m) => ({ default: m.AskPage })));
const ExpertConsolePage = lazy(() => import("./pages/ExpertConsolePage").then((m) => ({ default: m.ExpertConsolePage })));
const DashboardPage = lazy(() => import("./pages/DashboardPage").then((m) => ({ default: m.DashboardPage })));
const AdminPage = lazy(() => import("./pages/AdminPage").then((m) => ({ default: m.AdminPage })));
const EvidencePage = lazy(() => import("./pages/EvidencePage").then((m) => ({ default: m.EvidencePage })));
const SettingsPage = lazy(() => import("./pages/SettingsPage").then((m) => ({ default: m.SettingsPage })));
const ProfilePage = lazy(() => import("./pages/ProfilePage").then((m) => ({ default: m.ProfilePage })));
const DesignPage = lazy(() => import("./pages/DesignPage").then((m) => ({ default: m.DesignPage })));
const LandingPage = lazy(() => import("./pages/LandingPage").then((m) => ({ default: m.LandingPage })));
import { useAppPrefs } from "./AppContext";

function RequireAuth({ children }: { children: React.ReactNode }) {
  const { user, loadingUser, refreshUser } = useAppPrefs();
  const location = useLocation();
  if (loadingUser) return <WorkspaceLoading retry={refreshUser} />;
  return user ? <>{children}</> : <Navigate to={`/login?next=${encodeURIComponent(location.pathname + location.search)}`} replace />;
}
function RequireAdmin({ children }: { children: React.ReactNode }) {
  const { user, loadingUser, refreshUser } = useAppPrefs();
  if (loadingUser) return <WorkspaceLoading retry={refreshUser} />;
  return user?.role === "admin" ? <>{children}</> : <Navigate to="/" replace />;
}

function WorkspaceLoading({ retry }: { retry: () => Promise<unknown> }) {
  const { t } = useTranslation();
  const [slow, setSlow] = useState(false);
  useEffect(() => {
    const timer = window.setTimeout(() => setSlow(true), 8000);
    return () => window.clearTimeout(timer);
  }, []);

  return (
    <section className="workspace-boot relative isolate min-h-[calc(100svh-1rem)] overflow-hidden bg-canvas px-4 py-5 sm:px-7 sm:py-7" role="status" aria-live="polite" aria-label={t("loading.workspaceTitle")}>
      <div className="pointer-events-none absolute -left-24 -top-28 -z-10 h-80 w-80 rounded-full bg-accent/10 blur-3xl" />
      <div className="pointer-events-none absolute -bottom-44 -right-24 -z-10 h-96 w-96 rounded-full bg-amber-100/60 blur-3xl" />
      <div className="mx-auto w-full max-w-6xl">
        <motion.header initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.28 }} className="flex items-center justify-between gap-4 rounded-2xl border border-borderline/80 bg-surface/90 px-4 py-3 shadow-sm backdrop-blur sm:px-5">
          <div className="flex min-w-0 items-center gap-3">
            <span className="grid h-11 w-11 shrink-0 place-items-center rounded-2xl bg-accent text-white shadow-[0_6px_18px_rgba(47,125,91,0.2)]"><Sprout className="h-6 w-6" aria-hidden="true" /></span>
            <div className="min-w-0"><div className="font-bold leading-tight text-ink">GE-BOT-1</div><div className="truncate text-[10px] font-bold uppercase tracking-[0.14em] text-accent">Go Earth Farm Monitor</div></div>
          </div>
          <div className="hidden items-center gap-2 rounded-full border border-borderline bg-canvas/80 px-3 py-2 sm:flex"><Skeleton className="h-3 w-3 rounded-full" /><Skeleton className="h-3 w-20" /></div>
          <Skeleton className="h-9 w-24 rounded-xl sm:hidden" />
        </motion.header>

        <motion.div initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.34, delay: 0.04 }} className="mt-4 grid gap-4 lg:grid-cols-[0.92fr_1.08fr]">
          <section className="flex min-h-[260px] flex-col justify-between rounded-[26px] border border-borderline/80 bg-surface p-5 shadow-[0_16px_42px_rgba(31,42,36,0.055)] sm:p-7 lg:min-h-[310px]">
            <div>
              <div className="inline-flex items-center gap-2 rounded-full border border-accent/20 bg-accent-soft/55 px-3 py-1.5"><span className="h-2 w-2 animate-pulse rounded-full bg-accent" /><span className="text-xs font-semibold text-accent-deep">{t("loading.workspaceStatus")}</span></div>
              <h1 className="mt-5 max-w-md text-2xl font-bold leading-tight text-ink sm:text-3xl">{t("loading.workspaceTitle")}</h1>
              <p className="mt-2 max-w-md text-sm leading-6 text-muted">{t("loading.workspaceHint")}</p>
              <div className="mt-6 space-y-2.5" aria-hidden="true"><Skeleton className="h-3 w-[86%] max-w-sm" /><Skeleton className="h-3 w-[68%] max-w-xs" /></div>
            </div>
            <div className="mt-7 flex flex-wrap items-center gap-3"><Skeleton className="h-11 w-36 rounded-xl" /><Skeleton className="h-11 w-28 rounded-xl" /></div>
          </section>

          <section className="rounded-[26px] border border-borderline/80 bg-surface p-4 shadow-[0_16px_42px_rgba(31,42,36,0.055)] sm:p-5" aria-hidden="true">
            <div className="flex items-center justify-between gap-4"><div className="flex items-center gap-3"><Skeleton className="h-10 w-10 rounded-xl" /><div className="space-y-2"><Skeleton className="h-4 w-40" /><Skeleton className="h-3 w-56 max-w-[55vw]" /></div></div><Skeleton className="h-8 w-20 rounded-full" /></div>
            <div className="relative mt-4 h-[190px] overflow-hidden rounded-2xl border border-[#d9e5d8] bg-[#edf4eb] sm:h-[218px]">
              <div className="absolute inset-0 opacity-60" style={{ backgroundImage: "linear-gradient(rgba(95,137,103,.12) 1px, transparent 1px), linear-gradient(90deg, rgba(95,137,103,.12) 1px, transparent 1px)", backgroundSize: "38px 38px" }} />
              <div className="absolute left-[7%] top-[15%] h-[68%] w-[72%] -rotate-3 rounded-[28px] border-[5px] border-white/90 bg-[#a9cba7]/70 shadow-sm" />
              <div className="absolute left-[16%] top-[26%] h-[42%] w-[27%] rotate-2 rounded-2xl border-2 border-white/90 bg-[#d1e3bc]/75" />
              <div className="absolute left-[47%] top-[24%] h-[44%] w-[25%] -rotate-2 rounded-2xl border-2 border-white/90 bg-[#9dc5a4]/70" />
              <Skeleton className="absolute bottom-3 left-3 h-8 w-28 rounded-xl bg-white/80" />
              <Skeleton className="absolute right-3 top-3 h-8 w-24 rounded-full bg-white/80" />
              <div className="absolute bottom-[19%] right-[16%] grid h-9 w-9 place-items-center rounded-full border-4 border-white bg-accent/75 text-white shadow-md"><Activity className="h-4 w-4" /></div>
            </div>
            <div className="mt-3 grid grid-cols-3 gap-2"><Skeleton className="h-9 rounded-xl" /><Skeleton className="h-9 rounded-xl" /><Skeleton className="h-9 rounded-xl" /></div>
          </section>
        </motion.div>

        <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-4" aria-hidden="true">
          {[0, 1, 2, 3].map((item) => <motion.div key={item} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.26, delay: 0.08 + item * 0.04 }} className="rounded-2xl border border-borderline/80 bg-surface p-3.5 shadow-sm sm:p-4"><div className="flex items-center justify-between"><Skeleton className="h-3 w-20" /><Skeleton className="h-8 w-8 rounded-xl" /></div><Skeleton className="mt-4 h-6 w-24" /><Skeleton className="mt-3 h-2.5 w-full" /></motion.div>)}
        </div>

        <div className="mt-4 flex min-h-10 items-center justify-center gap-2 text-xs font-medium text-muted"><span className="h-2 w-2 animate-pulse rounded-full bg-accent" /><span>{t("loading.workspaceStatus")}</span><span className="mx-1 h-1 w-1 rounded-full bg-borderline" /><span>{t("loading.activity")}</span></div>
        {slow && (
          <motion.div initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} className="mx-auto mt-2 flex max-w-2xl flex-col gap-3 rounded-2xl border border-status-amber/30 bg-amber-50/95 p-4 text-left text-sm text-amber-950 shadow-sm sm:flex-row sm:items-center sm:justify-between">
            <div className="flex items-start gap-2.5"><AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" /><div><p className="font-bold">{t("loading.slowTitle")}</p><p className="mt-0.5 text-amber-900/80">{t("loading.slowHint")}</p></div></div>
            <button type="button" onClick={() => void retry()} className="inline-flex min-h-10 shrink-0 items-center justify-center gap-2 self-start rounded-xl bg-accent px-4 py-2 font-bold text-white shadow-sm transition hover:bg-accent-deep active:scale-[0.98] sm:self-auto"><RotateCw className="h-4 w-4" aria-hidden="true" />{t("loading.retry")}<ArrowRight className="h-4 w-4" aria-hidden="true" /></button>
          </motion.div>
        )}
      </div>
    </section>
  );
}

function PageLoading() {
  const { t } = useTranslation();
  return (
    <section className="mx-auto min-h-[calc(100svh-15rem)] w-full max-w-6xl space-y-4 rounded-2xl" role="status" aria-live="polite" aria-label={t("loading.page")}>
      <div className="flex items-center gap-3"><Skeleton className="h-9 w-9 rounded-xl" /><div className="space-y-2"><Skeleton className="h-5 w-56" /><Skeleton className="h-3 w-72 max-w-full" /></div></div>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">{[0, 1, 2, 3].map((item) => <Skeleton key={item} className="h-28 rounded-2xl" />)}</div>
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-[1.5fr_1fr]"><Skeleton className="h-72 rounded-2xl" /><Skeleton className="h-72 rounded-2xl" /></div>
    </section>
  );
}

function RequestActivity() {
  const { t } = useTranslation();
  const { loadingUser } = useAppPrefs();
  const [pending, setPending] = useState(false);
  useLayoutEffect(() => {
    let showTimer = 0;
    const onNetwork = (event: Event) => {
      const active = Boolean((event as CustomEvent<{ pending: boolean }>).detail?.pending);
      window.clearTimeout(showTimer);
      if (active) showTimer = window.setTimeout(() => setPending(true), 250);
      else setPending(false);
    };
    window.addEventListener("gebot:network", onNetwork);
    return () => { window.clearTimeout(showTimer); window.removeEventListener("gebot:network", onNetwork); };
  }, []);
  if (!pending || loadingUser) return null;
  return <motion.div initial={{ opacity: 0, y: 5, scale: 0.98 }} animate={{ opacity: 1, y: 0, scale: 1 }} exit={{ opacity: 0, y: 5 }} className="pointer-events-none fixed bottom-[4.75rem] right-3 z-[25] inline-flex items-center gap-2 rounded-full border border-borderline/80 bg-surface/95 px-3 py-2 text-xs font-semibold text-muted shadow-md backdrop-blur sm:bottom-5 sm:right-5" role="status" aria-label={t("loading.activity")}>
    <span className="relative grid h-4 w-4 place-items-center"><span className="absolute inset-0 animate-ping rounded-full bg-accent/25" /><span className="relative h-2 w-2 rounded-full bg-accent" /></span><span>{t("loading.activity")}</span>
  </motion.div>;
}

class RouteErrorBoundary extends Component<{ children: React.ReactNode }, { failed: boolean }> {
  state = { failed: false };

  static getDerivedStateFromError() {
    return { failed: true };
  }

  render() {
    if (this.state.failed) {
      return (
        <section className="grid min-h-[48vh] place-items-center">
          <div className="w-full max-w-md rounded-2xl border border-status-red/30 bg-surface p-6 text-center shadow-sm">
            <AlertTriangle className="mx-auto h-8 w-8 text-status-red" aria-hidden="true" />
            <h1 className="mt-3 text-lg font-bold text-ink">This page could not be displayed</h1>
            <p className="mt-2 text-sm text-muted">Reload the page to reconnect and try again.</p>
            <button type="button" onClick={() => window.location.reload()} className="mt-4 inline-flex min-h-10 items-center gap-2 rounded-xl bg-accent px-4 py-2 font-bold text-white">
              <RotateCw className="h-4 w-4" aria-hidden="true" /> Reload page
            </button>
          </div>
        </section>
      );
    }
    return this.props.children;
  }
}

export default function App() {
  return (
    <MotionConfig reducedMotion="user">
      <AppProvider>
        <BrowserRouter>
          <RequestActivity />
          <Layout>
            <RouteErrorBoundary><Suspense fallback={<PageLoading />}><Routes>
              <Route path="/" element={<HomeRoute />} />
              <Route path="/login" element={<LoginPage />} />
              <Route path="/register" element={<RegisterPage />} />
              <Route path="/onboarding" element={<RequireAuth><OnboardingPage /></RequireAuth>} />
              <Route path="/scan" element={<RequireAuth><ScanPage /></RequireAuth>} />
              <Route path="/result/:id" element={<RequireAuth><ResultPage /></RequireAuth>} />
              <Route path="/fields" element={<RequireAuth><FieldsPage /></RequireAuth>} />
              <Route path="/fields/:id" element={<RequireAuth><FieldDetailPage /></RequireAuth>} />
              <Route path="/soil" element={<RequireAuth><SoilCardPage /></RequireAuth>} />
              <Route path="/rotation" element={<RequireAuth><NextCropPage /></RequireAuth>} />
              <Route path="/fertilizer" element={<RequireAuth><FertilizerPage /></RequireAuth>} />
              <Route path="/alerts" element={<RequireAuth><AlertsPage /></RequireAuth>} />
              <Route path="/ask" element={<RequireAuth><AskPage /></RequireAuth>} />
              <Route path="/expert" element={<RequireAdmin><ExpertConsolePage /></RequireAdmin>} />
              <Route path="/dashboard" element={<RequireAdmin><DashboardPage /></RequireAdmin>} />
              <Route path="/admin" element={<RequireAdmin><AdminPage /></RequireAdmin>} />
              <Route path="/evidence" element={<RequireAdmin><EvidencePage /></RequireAdmin>} />
              <Route path="/settings" element={<RequireAuth><SettingsPage /></RequireAuth>} />
              <Route path="/profile" element={<RequireAuth><ProfilePage /></RequireAuth>} />
              <Route path="/design" element={<RequireAdmin><DesignPage /></RequireAdmin>} />
            </Routes></Suspense></RouteErrorBoundary>
          </Layout>
        </BrowserRouter>
      </AppProvider>
    </MotionConfig>
  );
}

function HomeRoute() {
  const { user, loadingUser, refreshUser } = useAppPrefs();
  if (loadingUser) return <WorkspaceLoading retry={refreshUser} />;
  return user ? <HomePage /> : <LandingPage />;
}
