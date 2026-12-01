import React from 'react';
import { BrowserRouter as Router, Routes, Route, Navigate } from 'react-router-dom';
import { LandingPage } from './pages/LandingPage';
import { LoginPage } from './pages/LoginPage';
import { RegisterPage } from './pages/RegisterPage';
import { FaceEnrollmentPage } from './pages/FaceEnrollmentPage';
import { VoiceEnrollmentPage } from './pages/VoiceEnrollmentPage';
import { MultimodalAuthPage } from './pages/MultimodalAuthPage';
import { DashboardPage } from './pages/DashboardPage';
import { HistoryPage } from './pages/HistoryPage';
import { SecurityPage } from './pages/SecurityPage';
import { SettingsPage } from './pages/SettingsPage';
import { DetailedAnalysisPage } from './pages/DetailedAnalysisPage';
import { IncidentDetailPage } from './pages/IncidentDetailPage';
import { IntegrationsPage } from './pages/IntegrationsPage';
import { EnrollmentManagementPage } from './pages/EnrollmentManagementPage';
import { DocumentVerificationPage } from './pages/DocumentVerificationPage';
import { EnterpriseAnalyticsPage } from './pages/EnterpriseAnalyticsPage';
import { DocsPage } from './pages/DocsPage';
import { RequestDemoPage } from './pages/RequestDemoPage';
import { StartTrialPage } from './pages/StartTrialPage';
import { TalkToArchitectPage } from './pages/TalkToArchitectPage';
import { FaceIdentityPage } from './pages/FaceIdentityPage';
import { FaceLivenessPage } from './pages/FaceLivenessPage';
import { VoiceAuthPage } from './pages/VoiceAuthPage';
import { SimulationPage } from './pages/SimulationPage';
import { ActivityPage } from './pages/ActivityPage';
import { RequireAuth, RedirectIfAuth, RequireOnboardingComplete } from './components/RequireAuth';
import { AuthProvider } from './auth/AuthContext';
import { ThemeProvider } from './theme/ThemeContext';

export function App() {
  return (
    <ThemeProvider>
    <Router future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
      <AuthProvider>
      <div className="min-h-screen bg-slate-50 text-slate-800 flex flex-col font-sans selection:bg-blue-600 selection:text-white">
        <main className="flex-1">
          <Routes>
            {/* Public routes */}
            <Route path="/" element={<LandingPage />} />
            <Route path="/docs" element={<DocsPage />} />
            <Route path="/request-demo" element={<RequestDemoPage />} />
            <Route path="/start-trial" element={<StartTrialPage />} />
            <Route path="/talk-to-architect" element={<TalkToArchitectPage />} />
            <Route path="/demo" element={<Navigate to="/request-demo" replace />} />
            <Route path="/login" element={
              <RedirectIfAuth><LoginPage /></RedirectIfAuth>
            } />
            <Route path="/register" element={
              <RedirectIfAuth><RegisterPage /></RedirectIfAuth>
            } />

            {/* Enrollment routes — require authentication (post-registration) */}
            <Route path="/enroll-face" element={
              <RequireAuth><FaceEnrollmentPage /></RequireAuth>
            } />
            <Route path="/enroll-voice" element={
              <RequireAuth><VoiceEnrollmentPage /></RequireAuth>
            } />

            {/* Protected routes — require authentication */}
            <Route path="/auth" element={
              <RequireAuth><RequireOnboardingComplete><MultimodalAuthPage /></RequireOnboardingComplete></RequireAuth>
            } />
            <Route path="/dashboard" element={
              <RequireAuth><RequireOnboardingComplete><DashboardPage /></RequireOnboardingComplete></RequireAuth>
            } />
            <Route path="/history" element={
              <RequireAuth><RequireOnboardingComplete><HistoryPage /></RequireOnboardingComplete></RequireAuth>
            } />
            <Route path="/enrollment" element={
              <RequireAuth><RequireOnboardingComplete><EnrollmentManagementPage /></RequireOnboardingComplete></RequireAuth>
            } />
            <Route path="/id-verification" element={
              <RequireAuth><RequireOnboardingComplete><DocumentVerificationPage /></RequireOnboardingComplete></RequireAuth>
            } />
            <Route path="/analytics" element={
              <RequireAuth><RequireOnboardingComplete><EnterpriseAnalyticsPage /></RequireOnboardingComplete></RequireAuth>
            } />
            <Route path="/security" element={
              <RequireAuth><RequireOnboardingComplete><SecurityPage /></RequireOnboardingComplete></RequireAuth>
            } />
            <Route path="/integrations" element={
              <RequireAuth><RequireOnboardingComplete><IntegrationsPage /></RequireOnboardingComplete></RequireAuth>
            } />
            <Route path="/settings" element={
              <RequireAuth><RequireOnboardingComplete><SettingsPage /></RequireOnboardingComplete></RequireAuth>
            } />
            <Route path="/analysis/:id" element={
              <RequireAuth><RequireOnboardingComplete><DetailedAnalysisPage /></RequireOnboardingComplete></RequireAuth>
            } />
            <Route path="/incident/:id" element={
              <RequireAuth><RequireOnboardingComplete><IncidentDetailPage /></RequireOnboardingComplete></RequireAuth>
            } />
            <Route path="/face-identity" element={
              <RequireAuth><RequireOnboardingComplete><FaceIdentityPage /></RequireOnboardingComplete></RequireAuth>
            } />
            <Route path="/face-liveness" element={
              <RequireAuth><RequireOnboardingComplete><FaceLivenessPage /></RequireOnboardingComplete></RequireAuth>
            } />
            <Route path="/voice-auth" element={
              <RequireAuth><RequireOnboardingComplete><VoiceAuthPage /></RequireOnboardingComplete></RequireAuth>
            } />
            <Route path="/simulation" element={
              <RequireAuth><RequireOnboardingComplete><SimulationPage /></RequireOnboardingComplete></RequireAuth>
            } />
            <Route path="/activity" element={
              <RequireAuth><RequireOnboardingComplete><ActivityPage /></RequireOnboardingComplete></RequireAuth>
            } />

            {/* Fallbacks */}
            <Route path="/multimodal" element={<Navigate to="/auth" replace />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </main>
      </div>
      </AuthProvider>
    </Router>
    </ThemeProvider>
  );
}

export default App;
