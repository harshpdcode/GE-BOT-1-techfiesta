import React, { Component, lazy, Suspense, useEffect, useLayoutEffect, useState } from "react";
import { MotionConfig } from "framer-motion";
import { BrowserRouter, Navigate, Route, Routes, useLocation } from "react-router-dom";
import { AlertTriangle, LoaderCircle, RotateCw } from "lucide-react";
import { AppProvider } from "./AppContext";
import { Layout } from "./components/Layout";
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
  const [slow, setSlow] = useState(false);
  useEffect(() => {
    const timer = window.setTimeout(() => setSlow(true), 8000);
    return () => window.clearTimeout(timer);
  }, []);

  return (
    <section className="grid min-h-[48vh] place-items-center" role="status" aria-live="polite">
      <div className="w-full max-w-md rounded-2xl border border-borderline bg-surface p-6 text-center shadow-sm">
        <span className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-accent-soft text-accent">
          <LoaderCircle className="h-6 w-6 animate-spin" aria-hidden="true" />
        </span>
        <h1 className="mt-4 text-lg font-bold text-ink">Connecting to your workspace</h1>
        <p className="mt-2 text-sm text-muted">Your farm pages will appear as soon as your session is ready.</p>
        {slow && (
          <div className="mt-4 rounded-xl border border-status-amber/30 bg-amber-50 px-3 py-3 text-left text-sm text-amber-950">
            <div className="flex items-start gap-2">
              <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
              <p>The free demo server may be waking up. You can keep waiting or retry the connection.</p>
            </div>
            <button type="button" onClick={() => void retry()} className="mt-3 inline-flex items-center gap-2 font-bold text-accent-deep underline">
              <RotateCw className="h-4 w-4" aria-hidden="true" /> Retry connection
            </button>
          </div>
        )}
      </div>
    </section>
  );
}

function PageLoading() {
  return (
    <section className="grid min-h-[40vh] place-items-center" role="status" aria-live="polite">
      <div className="flex items-center gap-3 rounded-2xl border border-borderline bg-surface px-5 py-4 text-sm font-semibold text-ink shadow-sm">
        <LoaderCircle className="h-5 w-5 animate-spin text-accent" aria-hidden="true" />
        Loading this page…
      </div>
    </section>
  );
}

function RequestActivity() {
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
  if (!pending) return null;
  return <div className="fixed inset-x-0 top-0 z-[100] h-1 overflow-hidden bg-accent/15" role="status" aria-label="Loading farm data">
    <div className="h-full w-1/3 animate-[loading-bar_1.2s_ease-in-out_infinite] rounded-full bg-accent" />
  </div>;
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
