import { MotionConfig } from "framer-motion";
import { BrowserRouter, Route, Routes } from "react-router-dom";
import { AppProvider } from "./AppContext";
import { Layout } from "./components/Layout";
import { HomePage } from "./pages/HomePage";
import { ScanPage } from "./pages/ScanPage";
import { ResultPage } from "./pages/ResultPage";
import { FieldsPage } from "./pages/FieldsPage";
import { FieldDetailPage } from "./pages/FieldDetailPage";
import { AlertsPage } from "./pages/AlertsPage";
import { AskPage } from "./pages/AskPage";
import { ExpertConsolePage } from "./pages/ExpertConsolePage";
import { DashboardPage } from "./pages/DashboardPage";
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
              <Route path="/scan" element={<ScanPage />} />
              <Route path="/result/:id" element={<ResultPage />} />
              <Route path="/fields" element={<FieldsPage />} />
              <Route path="/fields/:id" element={<FieldDetailPage />} />
              <Route path="/alerts" element={<AlertsPage />} />
              <Route path="/ask" element={<AskPage />} />
              <Route path="/expert" element={<ExpertConsolePage />} />
              <Route path="/dashboard" element={<DashboardPage />} />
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
