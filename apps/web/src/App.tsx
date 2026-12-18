import { MotionConfig } from "framer-motion";
import { BrowserRouter, Navigate, Route, Routes, useLocation } from "react-router-dom";
import { AppProvider } from "./AppContext";
import { Layout } from "./components/Layout";
import { HomePage } from "./pages/HomePage";
import { LoginPage } from "./pages/LoginPage";
import { RegisterPage } from "./pages/RegisterPage";
import { OnboardingPage } from "./pages/OnboardingPage";
import { ScanPage } from "./pages/ScanPage";
import { ResultPage } from "./pages/ResultPage";
import { FieldsPage } from "./pages/FieldsPage";
import { FieldDetailPage } from "./pages/FieldDetailPage";
import { SoilCardPage } from "./pages/SoilCardPage";
import { NextCropPage } from "./pages/NextCropPage";
import { FertilizerPage } from "./pages/FertilizerPage";
import { AlertsPage } from "./pages/AlertsPage";
import { AskPage } from "./pages/AskPage";
import { ExpertConsolePage } from "./pages/ExpertConsolePage";
import { DashboardPage } from "./pages/DashboardPage";
import { AdminPage } from "./pages/AdminPage";
import { EvidencePage } from "./pages/EvidencePage";
import { SettingsPage } from "./pages/SettingsPage";
import { DesignPage } from "./pages/DesignPage";
import { LandingPage } from "./pages/LandingPage";
import { useAppPrefs } from "./AppContext";

function RequireAuth({ children }: { children: React.ReactNode }) {
  const { user, loadingUser } = useAppPrefs();
  const location = useLocation();
  if (loadingUser) return <div className="min-h-screen animate-pulse bg-canvas p-8"><div className="h-8 max-w-sm rounded-xl bg-borderline" /></div>;
  return user ? <>{children}</> : <Navigate to={`/login?next=${encodeURIComponent(location.pathname + location.search)}`} replace />;
}
function RequireAdmin({ children }: { children: React.ReactNode }) {
  const { user } = useAppPrefs();
  return user?.role === "admin" ? <>{children}</> : <Navigate to="/" replace />;
}

export default function App() {
  return (
    <MotionConfig reducedMotion="user">
      <AppProvider>
        <BrowserRouter>
          <Layout>
            <Routes>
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
              <Route path="/design" element={<RequireAdmin><DesignPage /></RequireAdmin>} />
            </Routes>
          </Layout>
        </BrowserRouter>
      </AppProvider>
    </MotionConfig>
  );
}

function HomeRoute() {
  const { user, loadingUser } = useAppPrefs();
  if (loadingUser) return <div className="min-h-screen animate-pulse bg-canvas p-8"><div className="h-8 max-w-sm rounded-xl bg-borderline" /></div>;
  return user ? <HomePage /> : <LandingPage />;
}
