import React, { lazy, Suspense, useState, useEffect, useCallback, useRef } from 'react';
import { Routes, Route, Navigate, useLocation, useNavigate } from 'react-router-dom';
import { AnimatePresence, MotionConfig } from 'framer-motion';
import Header from './components/Header';
import Sidebar from './components/Sidebar';
import Footer from './components/Footer';
import LoadingState from './components/LoadingState';
import { MotionPage } from './components/ui/MotionPrimitives';
const Family = lazy(()=>import('./pages/Family'))
const Dashboard = lazy(() => import('./pages/Dashboard'));
const LibraryPage = lazy(() => import('./pages/LibraryPage'));
const NotesPage = lazy(() => import('./pages/NotesPage'));
const QuestionBankPage = lazy(() => import('./pages/QuestionBankPage'));
const LessonsPage = lazy(() => import('./pages/LessonsPage'));
const LessonDetailPage = lazy(() => import('./pages/LessonDetailPage'));
const VocabularyPage = lazy(() => import('./pages/VocabularyPage'));
const GermanLevelsPage = lazy(() => import('./pages/GermanLevelsPage'));
const PracticeReadingPage = lazy(() => import('./pages/PracticeReadingPage'));
const PracticeListeningPage = lazy(() => import('./pages/PracticeListeningPage'));
const PracticeWritingPage = lazy(() => import('./pages/PracticeWritingPage'));
const PracticeSpeakingPage = lazy(() => import('./pages/PracticeSpeakingPage'));
const TutorPage = lazy(() => import('./pages/TutorPage'));
const ProgressPage = lazy(() => import('./pages/ProgressPage'));
const SettingsPage = lazy(() => import('./pages/SettingsPage'));
const AdminPage = lazy(() => import('./pages/AdminPage'));
const AdminSubscriptionsPage = lazy(() => import('./pages/AdminSubscriptionsPage'));
const AdminVocabularyPage = lazy(() => import('./pages/AdminVocabularyPage'));
const SubscriptionPage = lazy(() => import('./pages/SubscriptionPage'));
const PaymentResultPage = lazy(() => import('./pages/PaymentResultPage'));
const SubscriptionStatusPage = lazy(() => import('./pages/SubscriptionStatusPage'));
const GoetheExamPage = lazy(() => import('./pages/GoetheExamPage'));
const GoetheAttemptPage = lazy(() => import('./pages/GoetheAttemptPage'));
const GoetheResultPage = lazy(() => import('./pages/GoetheResultPage'));
const AdminGoethePage = lazy(() => import('./pages/AdminGoethePage'));
import PremiumFeatureLock from './components/PremiumFeatureLock';
import { getHealth, getDashboardSummary, updateLearnerLevel, getCurrentUser, refreshCsrfToken, logout, trackPageView, getSubscriptionStatus } from './services/api';
import { getSeoPage, SeoLandingPage } from './pages/SeoLandingPages';

const AuthPage = lazy(() => import('./pages/AuthPage.jsx'));

export default function App({ initialUser = null } = {}) {
  const location = useLocation();
  const navigate = useNavigate();
  const previousPath = useRef(location.pathname);
  const [summary, setSummary] = useState(null);
  const [healthStatus, setHealthStatus] = useState(null);
  const [currentLevel, setCurrentLevel] = useState('A1');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [mongoUnavailable, setMongoUnavailable] = useState(false);
  const [mobileSidebarOpen, setMobileSidebarOpen] = useState(false);
  const [currentUser, setCurrentUser] = useState(initialUser || undefined);
  const [subscriptionStatus, setSubscriptionStatus] = useState(null);
  const seoPage = getSeoPage(location.pathname);
  const refreshSubscriptionStatus = useCallback(async () => {
    if (!currentUser) {
      setSubscriptionStatus(null);
      return null;
    }
    const status = await getSubscriptionStatus();
    setSubscriptionStatus(status);
    return status;
  }, [currentUser]);

  useEffect(() => {
    if (initialUser) return undefined;
    if (seoPage && location.pathname !== '/') return undefined;
    let active = true;
    getCurrentUser()
      .then(async (user) => {
        await refreshCsrfToken();
        if (active) setCurrentUser(user);
      })
      .catch(() => { if (active) setCurrentUser(null); });
    return () => { active = false; };
  }, [initialUser, location.pathname, Boolean(seoPage)]);

  useEffect(() => {
    if (seoPage && !(location.pathname === '/' && currentUser)) return;
    let robots = document.head.querySelector('meta[name="robots"]');
    if (!robots) {
      robots = document.createElement('meta');
      robots.name = 'robots';
      document.head.appendChild(robots);
    }
    robots.content = 'noindex,nofollow';
    document.title = `${location.pathname === '/login' ? 'Sign in' : location.pathname === '/register' ? 'Create account' : 'Learning workspace'} | DeutschLernen AI`;
    document.head.querySelector('link[rel="canonical"]')?.remove();
  }, [location.pathname, seoPage, currentUser]);

  const fetchData = useCallback(async () => {
    if (currentUser?.age_band !== 'adult') return;
    setLoading(true);
    setError(null);
    setMongoUnavailable(false);
    try {
      const [healthResult, dashboardResult] = await Promise.allSettled([getHealth(), getDashboardSummary()]);
      const healthRes = healthResult.status === 'fulfilled' ? healthResult.value : null;
      if (dashboardResult.status === 'rejected') throw dashboardResult.reason;
      const dashRes = dashboardResult.value;

      setHealthStatus(healthRes);
      if (healthRes?.database?.status !== 'connected') {
        setMongoUnavailable(true);
      }

      setSummary(dashRes);
      if (dashRes?.current_level) {
        setCurrentLevel(dashRes.current_level);
      }
    } catch (err) {
      console.error('Error connecting to backend:', err);
      setSummary(null);
      const isDbErr = err.response?.status === 503 || err.message?.includes('Database');
      if (isDbErr) {
        setMongoUnavailable(true);
      }
      setError(err.response?.data?.detail || err.message || 'Failed to connect to backend server');
    } finally {
      setLoading(false);
    }
  }, [currentUser]);

  useEffect(() => {
    if (currentUser) fetchData();
  }, [fetchData, currentUser]);

  useEffect(() => {
    if (currentUser?.age_band !== 'adult') { setSubscriptionStatus(null); return; }
    refreshSubscriptionStatus().catch(() => setSubscriptionStatus({ is_active: false, status: 'free' }));
  }, [currentUser, location.pathname, refreshSubscriptionStatus]);

  useEffect(() => {
    if (currentUser?.age_band === 'adult') trackPageView(location.pathname).catch(() => {});
  }, [location.pathname, currentUser]);

  useEffect(() => {
    const isOnSummaryPage = ['/', '/progress'].includes(location.pathname);
    const routeChanged = previousPath.current !== location.pathname;
    previousPath.current = location.pathname;
    if (isOnSummaryPage && routeChanged) {
      fetchData();
    }
  }, [location.pathname, fetchData]);

  const handleLevelChange = async (newLevel) => {
    try {
      await updateLearnerLevel(newLevel);
      setCurrentLevel(newLevel);
      await fetchData();
    } catch (err) {
      console.error('Failed to change level:', err);
      alert('Failed to update level: ' + (err.response?.data?.detail || err.message));
    }
  };

  const handleLogout = async () => {
    try {
      await logout();
    } finally {
      setCurrentUser(null);
      setSummary(null);
      navigate('/', { replace: true });
    }
  };

  if (seoPage && !(location.pathname === '/' && currentUser)) {
    return <SeoLandingPage page={seoPage} />;
  }

  if (currentUser === undefined) {
    return (
      <MotionConfig reducedMotion="user">
        <div className="min-vh-100 d-flex align-items-center justify-content-center">
          <LoadingState message="Verifying your session…" />
        </div>
      </MotionConfig>
    );
  }

  if (!currentUser) {
    return (
      <MotionConfig reducedMotion="user">
        <Suspense fallback={<div className="min-vh-100 d-flex align-items-center justify-content-center" role="status">Opening sign in…</div>}>
          <AuthPage onAuthenticated={setCurrentUser} />
        </Suspense>
      </MotionConfig>
    );
  }

  if (currentUser.age_band !== 'adult' || location.search === '?family') {
    return <Suspense fallback={<p>Loading…</p>}><Family band={currentUser.age_band} logout={handleLogout}/></Suspense>
  }

  return (
    <MotionConfig reducedMotion="user">
      <div className="layout-wrapper">
        <Sidebar
          currentLevel={currentLevel}
          isOpen={mobileSidebarOpen}
          currentUser={currentUser}
          subscriptionStatus={subscriptionStatus}
          onClose={() => setMobileSidebarOpen(false)}
        />
        <div className="main-content">
          <a className="px-3 small" href="/settings?family">Family study and consent</a>
          <Header
            currentLevel={currentLevel}
            onLevelChange={handleLevelChange}
            healthStatus={healthStatus}
            onRefresh={fetchData}
            loading={loading}
            onToggleMobileSidebar={() => setMobileSidebarOpen(!mobileSidebarOpen)}
            onLogout={handleLogout}
          />
          <main className="content-body">
            <AnimatePresence mode="wait">
              <MotionPage key={location.pathname}>
                <Suspense fallback={<div role="status">Loading…</div>}><Routes location={location}>
                  <Route path="/subscription" element={<SubscriptionPage />} />
                  <Route path="/checkout" element={<SubscriptionPage checkoutMode />} />
                  <Route path="/subscription/status" element={<SubscriptionStatusPage />} />
                  <Route path="/payment/success" element={<PaymentResultPage state="success" onSubscriptionRefresh={refreshSubscriptionStatus} />} />
                  <Route path="/payment/failed" element={<PaymentResultPage state="failed" onSubscriptionRefresh={refreshSubscriptionStatus} />} />
                  <Route path="/payment/pending" element={<PaymentResultPage state="pending" onSubscriptionRefresh={refreshSubscriptionStatus} />} />
                  <Route path="/admin" element={currentUser.role === 'admin' ? <AdminPage /> : <Navigate to="/" replace />} />
                  <Route path="/admin/vocabulary" element={currentUser.role === 'admin' ? <AdminVocabularyPage /> : <Navigate to="/" replace />} />
                  <Route path="/admin/subscriptions" element={currentUser.role === 'admin' ? <AdminSubscriptionsPage /> : <Navigate to="/" replace />} />
                  <Route path="/admin/goethe" element={currentUser.role === 'admin' ? <AdminGoethePage /> : <Navigate to="/" replace />} />
                  <Route path="/goethe-exam" element={<GoetheExamPage subscriptionStatus={subscriptionStatus} />} />
                  <Route path="/goethe-exam/test/:testId" element={<GoetheAttemptPage />} />
                  <Route path="/goethe-exam/result/:attemptId" element={<GoetheResultPage />} />

                  {/* 1. Dashboard */}
                  <Route
                    path="/"
                    element={
                      <Dashboard
                        summary={summary}
                        loading={loading}
                        error={error}
                        mongoUnavailable={mongoUnavailable}
                        onRefresh={fetchData}
                        onLevelChange={handleLevelChange}
                        subscriptionStatus={subscriptionStatus}
                      />
                    }
                  />

                  {/* 2. My Library */}
                  <Route
                    path="/library"
                    element={<LibraryPage currentLevel={currentLevel} summary={summary} onRefreshDashboard={fetchData} />}
                  />
                  <Route
                    path="/notes"
                    element={
                      subscriptionStatus === null ? (
                        <LoadingState message="Checking Premium access…" />
                      ) : subscriptionStatus.is_active ? (
                        <NotesPage />
                      ) : (
                        <PremiumFeatureLock feature="notes" subscriptionStatus={subscriptionStatus} />
                      )
                    }
                  />
                  <Route
                    path="/question-bank"
                    element={
                      subscriptionStatus === null ? (
                        <LoadingState message="Checking Premium access…" />
                      ) : subscriptionStatus.is_active ? (
                        <QuestionBankPage />
                      ) : (
                        <PremiumFeatureLock feature="questions" subscriptionStatus={subscriptionStatus} />
                      )
                    }
                  />

                  {/* 3. Curriculum & Lessons */}
                  <Route path="/lessons" element={<LessonsPage currentLevel={currentLevel} />} />
                  <Route path="/lessons/:lessonId" element={<LessonDetailPage />} />

                  {/* 4. Vocabulary Deck */}
                  <Route path="/vocabulary" element={<VocabularyPage currentLevel={currentLevel} />} />

                  {/* 5. German Levels */}
                  <Route path="/levels" element={<GermanLevelsPage currentLevel={currentLevel} onLevelChange={handleLevelChange} />} />

                  {/* 6. Lesen (Reading) */}
                  <Route path="/lesen" element={<PracticeReadingPage currentLevel={currentLevel} />} />
                  <Route path="/practice/reading" element={<Navigate to="/lesen" replace />} />

                  {/* 7. Hören (Listening) */}
                  <Route path="/hoeren" element={<PracticeListeningPage currentLevel={currentLevel} />} />
                  <Route path="/practice/listening" element={<Navigate to="/hoeren" replace />} />

                  {/* 8. Schreiben (Writing) */}
                  <Route path="/schreiben" element={<PracticeWritingPage currentLevel={currentLevel} />} />
                  <Route path="/practice/writing" element={<Navigate to="/schreiben" replace />} />

                  {/* 9. Sprechen (Speaking) */}
                  <Route path="/sprechen" element={<PracticeSpeakingPage currentLevel={currentLevel} />} />
                  <Route path="/practice/speaking" element={<Navigate to="/sprechen" replace />} />

                  {/* 10. AI Tutor */}
                  <Route
                    path="/tutor"
                    element={
                      subscriptionStatus === null ? (
                        <LoadingState message="Checking Premium access…" />
                      ) : subscriptionStatus.is_active ? (
                        <TutorPage currentLevel={currentLevel} healthStatus={healthStatus} />
                      ) : (
                        <PremiumFeatureLock feature="tutor" subscriptionStatus={subscriptionStatus} />
                      )
                    }
                  />

                  {/* 11. Progress */}
                  <Route
                    path="/progress"
                    element={<ProgressPage summary={summary} currentLevel={currentLevel} loading={loading} error={error} onRefresh={fetchData} />}
                  />

                  {/* 12. Settings */}
                  <Route
                    path="/settings"
                    element={<SettingsPage healthStatus={healthStatus} onRefresh={fetchData} />}
                  />

                  {/* Fallback */}
                  <Route path="*" element={<Navigate to="/" replace />} />
                </Routes></Suspense>
              </MotionPage>
            </AnimatePresence>
          </main>
          <Footer />
        </div>
      </div>
    </MotionConfig>
  );
}
