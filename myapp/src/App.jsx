import React, { Suspense, lazy } from 'react';
import { BrowserRouter as Router, Routes, Route, Navigate } from 'react-router-dom';
import './App.css';

const LandingPage = lazy(() => import('./components/LandingPage'));
const Auth = lazy(() => import('./components/Auth'));
const DashboardLayout = lazy(() => import('./components/DashboardLayout'));
const TrackerDashboard = lazy(() => import('./components/TrackerDashboard'));
const InputSection = lazy(() => import('./components/InputSection'));
const ResultPage = lazy(() => import('./components/ResultPage'));
const WorkoutsPage = lazy(() => import('./components/Workoutspage'));
const AICoach = lazy(() => import('./components/AICoach'));
const DashboardHistory = lazy(() => import('./components/Dashboard'));
const ProfilePage = lazy(() => import('./components/ProfilePage'));
const SettingsPage = lazy(() => import('./components/SettingsPage'));

const PageLoader = () => (
  <div className="min-h-screen w-full flex items-center justify-center bg-slate-900 text-emerald-400 font-sans">
    <div className="flex flex-col items-center gap-3">
      <div className="w-10 h-10 border-4 border-emerald-500/30 border-t-emerald-400 rounded-full animate-spin" />
      <span className="text-xs font-bold tracking-wider uppercase text-slate-300">Loading Foodie AI...</span>
    </div>
  </div>
);

const ProtectedRoute = ({ children }) => {
  const userEmail = localStorage.getItem('currentUserEmail');
  if (!userEmail) {
    return <Navigate to="/auth" replace />;
  }
  return children;
};

function App() {
  React.useEffect(() => {
    if (localStorage.getItem('theme') === 'dark') {
      document.documentElement.classList.add('dark');
    }
  }, []);

  const routerBasename = window.location.pathname.startsWith('/Foodie-AI') ? '/Foodie-AI' : '/';

  return (
    <Router basename={routerBasename}>
      <Suspense fallback={<PageLoader />}>
        <Routes>
          {/* Public Landing & Authentication routes */}
          <Route path="/" element={<LandingPage />} />
          <Route path="/auth" element={<Auth />} />

          {/* Authenticated workspace with sidebar navigation */}
          <Route
            element={
              <ProtectedRoute>
                <DashboardLayout />
              </ProtectedRoute>
            }
          >
            <Route path="/dashboard" element={<TrackerDashboard />} />
            <Route path="/inputs" element={<InputSection />} />
            <Route path="/results" element={<ResultPage />} />
            <Route path="/workouts" element={<WorkoutsPage />} />
            <Route path="/coach" element={<AICoach />} />
            <Route path="/history" element={<DashboardHistory />} />
            <Route path="/profile" element={<ProfilePage />} />
            <Route path="/settings" element={<SettingsPage />} />

            {/* Legacy redirects */}
            <Route path="/home" element={<Navigate to="/dashboard" replace />} />
          </Route>

          {/* Default fallback redirects to landing */}
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </Suspense>
    </Router>
  );
}

export default App;
