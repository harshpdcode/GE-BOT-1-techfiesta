import { MotionConfig } from "framer-motion";
import { BrowserRouter, Route, Routes } from "react-router-dom";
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

export default function App() {
  return (
    <MotionConfig reducedMotion="user">
      <AppProvider>
        <BrowserRouter>
          <Layout>
            <Routes>
              <Route path="/" element={<HomePage />} />
              <Route path="/login" element={<LoginPage />} />
              <Route path="/register" element={<RegisterPage />} />
              <Route path="/onboarding" element={<OnboardingPage />} />
              <Route path="/scan" element={<ScanPage />} />
              <Route path="/result/:id" element={<ResultPage />} />
              <Route path="/fields" element={<FieldsPage />} />
              <Route path="/fields/:id" element={<FieldDetailPage />} />
              <Route path="/soil" element={<SoilCardPage />} />
              <Route path="/rotation" element={<NextCropPage />} />
              <Route path="/fertilizer" element={<FertilizerPage />} />
              <Route path="/alerts" element={<AlertsPage />} />
              <Route path="/ask" element={<AskPage />} />
              <Route path="/expert" element={<ExpertConsolePage />} />
              <Route path="/dashboard" element={<DashboardPage />} />
              <Route path="/admin" element={<AdminPage />} />
              <Route path="/evidence" element={<EvidencePage />} />
              <Route path="/settings" element={<SettingsPage />} />
              <Route path="/design" element={<DesignPage />} />
            </Routes>
          </Layout>
        </BrowserRouter>
      </AppProvider>
    </MotionConfig>
  );
}
