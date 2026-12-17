import React, { useEffect, useRef, useState } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { AnimatePresence, motion } from 'framer-motion';
import AlertMessage from '../components/AlertMessage';
import GoogleSignInButton from '../components/GoogleSignInButton';
import ThreeHeroScene from '../components/ui/LazyThreeHeroScene';
import ThemeToggle from '../components/ui/ThemeToggle';
import { Tilt3DCard, easeArchitectural } from '../components/ui/MotionPrimitives';
import {
  authenticate,
  completeGoogleAuth,
  getGoogleAuthConfig,
  startGoogleAuth,
} from '../services/api';
import {
  GOOGLE_CALLBACK_PATH,
  getAuthModeFromPath,
  getGoogleAuthErrorMessage,
  parseGoogleCallbackParams,
  sanitizeRedirectPath,
} from '../utils/authHelpers';

const inFlightGoogleCallbacks = new Map();

export default function AuthPage({ onAuthenticated }) {
  const location = useLocation();
  const navigate = useNavigate();
  const isCallbackRoute = location.pathname === GOOGLE_CALLBACK_PATH;

  const [mode, setMode] = useState(() => getAuthModeFromPath(location.pathname));
  const [username, setUsername] = useState('');
  const [name, setName] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [successMessage, setSuccessMessage] = useState('');
  const [busy, setBusy] = useState(false);
  const [age,setAge] = useState('')
  const [accepted, setAccepted] = useState(false);
  const [googleBusy, setGoogleBusy] = useState(isCallbackRoute);
  const [googleConfigLoading, setGoogleConfigLoading] = useState(!isCallbackRoute);
  const [googleEnabled, setGoogleEnabled] = useState(false);

  const authLockRef = useRef(false);
  const onAuthenticatedRef = useRef(onAuthenticated);
  onAuthenticatedRef.current = onAuthenticated;

  useEffect(() => {
    const handlePageShow = (event) => {
      if (event.persisted && !isCallbackRoute) {
        authLockRef.current = false;
        setBusy(false);
        setGoogleBusy(false);
      }
    };
    window.addEventListener('pageshow', handlePageShow);
    return () => window.removeEventListener('pageshow', handlePageShow);
  }, [isCallbackRoute]);

  useEffect(() => {
    if (location.pathname === '/register') {
      setMode('register');
    } else if (location.pathname === '/login') {
      setMode('login');
    }
  }, [location.pathname]);

  useEffect(() => {
    if (isCallbackRoute) return;
    let active = true;
    setGoogleConfigLoading(true);
    getGoogleAuthConfig()
      .then((config) => {
        if (active) setGoogleEnabled(Boolean(config?.enabled));
      })
      .catch(() => {
        if (active) setGoogleEnabled(false);
      })
      .finally(() => {
        if (active) setGoogleConfigLoading(false);
      });
    return () => {
      active = false;
    };
  }, [isCallbackRoute]);

  useEffect(() => {
    if (!isCallbackRoute) return;

    let active = true;
    const { code, state, error: oauthError, hasCallbackParams, dedupeKey } =
      parseGoogleCallbackParams(location.search);

    if (!hasCallbackParams) {
      setGoogleBusy(false);
      setError('Google sign-in response was incomplete. Please try again.');
      navigate('/login', { replace: true });
      return;
    }

    setGoogleBusy(true);
    setError('');
    setSuccessMessage('');

    let pending = inFlightGoogleCallbacks.get(dedupeKey);
    if (!pending) {
      pending = completeGoogleAuth({
        code: code || undefined,
        state: state || undefined,
        error: oauthError || undefined,
      });
      inFlightGoogleCallbacks.set(dedupeKey, pending);
    }

    let redirectTimer;
    pending
      .then((user) => {
        if (!active) return;
        const targetPath = sanitizeRedirectPath(user?.redirect_to);
        setGoogleBusy(false);
        setSuccessMessage('Signed in with Google. Redirecting to your workspace…');
        redirectTimer = window.setTimeout(() => {
          if (!active) return;
          navigate(targetPath, { replace: true });
          onAuthenticatedRef.current(user);
        }, 350);
      })
      .catch((requestError) => {
        if (!active) return;
        setGoogleBusy(false);
        setError(
          getGoogleAuthErrorMessage({
            error: oauthError,
            apiDetail: requestError?.response?.data?.detail,
          }),
        );
        navigate('/login', { replace: true });
      });

    return () => {
      active = false;
      if (redirectTimer) window.clearTimeout(redirectTimer);
    };
  }, [isCallbackRoute, location.search, navigate]);

  const submit = async (event) => {
    event.preventDefault();
    if (mode === "register" && (!accepted || age !== 'adult')) return setError("Please review and accept the terms.");
    if (busy || googleBusy || authLockRef.current) return;
    authLockRef.current = true;
    setError('');
    setSuccessMessage('');
    setBusy(true);
    try {
      const user = await authenticate(mode === 'login' ? 'login' : 'register', {
        username: username.trim(),
        password,
        ...(mode === 'register' ? { age_band: age, name: name.trim() || undefined } : {}),
      });
      onAuthenticated(user);
    } catch (requestError) {
      setError(requestError.response?.data?.detail || 'Could not sign in. Please try again.');
    } finally {
      authLockRef.current = false;
      setBusy(false);
    }
  };

  const handleGoogleSignIn = async () => {
    if (!accepted || age !== 'adult' || busy || googleBusy || authLockRef.current || !googleEnabled) return;
    authLockRef.current = true;
    setError('');
    setSuccessMessage('');
    setGoogleBusy(true);
    try {
      const redirectTo = sanitizeRedirectPath(`${location.pathname}${location.search}`);
      const { authorization_url: authorizationUrl } = await startGoogleAuth(redirectTo, age);
      if (!authorizationUrl) {
        throw new Error('Missing Google authorization URL.');
      }
      window.location.assign(authorizationUrl);
    } catch (requestError) {
      authLockRef.current = false;
      setGoogleBusy(false);
      setError(
        getGoogleAuthErrorMessage({
          apiDetail: requestError?.response?.data?.detail,
          fallback: 'Could not start Google sign-in. Please try again.',
        }),
      );
    }
  };

  const toggleMode = () => {
    if (busy || googleBusy) return;
    const nextMode = mode === 'login' ? 'register' : 'login';
    setMode(nextMode);
    setError('');
    setSuccessMessage('');
    if (location.pathname === '/login' || location.pathname === '/register') {
      navigate(nextMode === 'register' ? '/register' : '/login', { replace: true });
    }
  };

  const isProcessing = busy || googleBusy;

  if (isCallbackRoute) {
    return (
      <main className="container min-vh-100 d-flex align-items-center justify-content-center py-4">
        <section className="card auth-card">
          <div className="card-body p-4 text-center">
            <div className="d-inline-flex align-items-center gap-2 mb-3">
              <span className="brand-cube-mark" style={{ width: 34, height: 34, fontSize: '0.82rem' }}>DL</span>
              <h1 className="h5 fw-bold mb-0">DeutschLernen AI</h1>
            </div>
            {successMessage ? (
              <AlertMessage type="success" message={successMessage} />
            ) : (
              <div className="py-3">
                <div className="spinner-border text-primary mb-3" role="status" aria-hidden="true" />
                <p className="text-muted mb-0">Completing Google authentication…</p>
              </div>
            )}
          </div>
        </section>
      </main>
    );
  }

  return (
    <div className="auth-split-shell">
      {/* Left Interactive 3D Architectural Showcase */}
      <section className="auth-showcase-pane">
        <ThreeHeroScene variant="auth" />
        <div className="position-relative" style={{ zIndex: 2 }}>
          <div className="d-inline-flex align-items-center gap-2">
            <span className="brand-cube-mark">DL</span>
            <span className="fw-bold tracking-tight">DeutschLernen AI</span>
          </div>
        </div>

        <motion.div
          className="auth-showcase-content"
          initial={{ opacity: 0, y: 18 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.5, ease: easeArchitectural }}
        >
          <span className="dashboard-level-badge">
            <i className="bi bi-cpu-fill" /> CEFR A1–B1 LANGUAGE ENGINE
          </span>
          <h2>Precision German mastery, engineered for focus.</h2>
          <p>
            Structured A1–B1 curriculum, Goethe-format mock examinations, spaced-repetition vocabulary, and an AI tutor grounded in your personal study library.
          </p>
          <div className="auth-feature-pills">
            <span className="auth-feature-pill"><i className="bi bi-award text-info" /> Goethe Exam Prep</span>
            <span className="auth-feature-pill"><i className="bi bi-cpu text-info" /> RAG AI Tutor</span>
            <span className="auth-feature-pill"><i className="bi bi-graph-up text-info" /> 4-Skill Analytics</span>
          </div>
        </motion.div>

        <div className="position-relative small text-white-50" style={{ zIndex: 2 }}>
          Interactive 3D Workspace · Dual Light &amp; Dark Modes
        </div>
      </section>

      {/* Right Authentication Form */}
      <main className="auth-form-pane">
        <div className="auth-theme-corner">
          <ThemeToggle />
        </div>

        <motion.div
          className="w-100 d-flex justify-content-center"
          initial={{ opacity: 0, y: 16 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.42, ease: easeArchitectural }}
        >
          <Tilt3DCard maxTilt={3} lift={0} className="w-100" style={{ maxWidth: 430 }}>
            <section className="card auth-card">
              <div className="card-body p-4">
                <div className="mb-4">
                  <span className="text-uppercase fw-bold text-primary" style={{ fontSize: '0.68rem', letterSpacing: '0.12em' }}>
                    {mode === 'login' ? 'Welcome back' : 'Get started'}
                  </span>
                  <h1 className="h4 fw-bold mt-1 mb-1">
                    {mode === 'login' ? 'Sign in to your workspace' : 'Create your learner account'}
                  </h1>
                  <p className="text-muted small mb-0">
                    {mode === 'login'
                      ? 'Continue your German curriculum, mock exams, and study library.'
                      : 'Start tracking progress across A1–B1 competencies.'}
                  </p>
                </div>

                {successMessage && <AlertMessage type="success" message={successMessage} />}
                {error && <AlertMessage type="danger" message={error} />}

                <label className="w-100 mb-2">For registration or Google sign-in
                  <select className="form-select" value={age} onChange={e=>{setAge(e.target.value);setAccepted(false)}}>
                    <option value="">Choose an age group</option><option value="child">Under 18</option><option value="adult">18 or older</option>
                  </select>
                </label>
                <p><a href="/learn-german-a1">Learn free without an account</a></p>
                {age==='child' && <p>New family registrations are closed. Explore the free guides or use an existing family login. Use your generated family username and password on the <a href="/login">sign-in page</a>. No name, birth date or Google account needed.</p>}
                {age==='adult' && <div className="mb-3">
                  {!isCallbackRoute && <div className="mb-3">
                    <label><input type="checkbox" checked={accepted} onChange={e=>setAccepted(e.target.checked)} /> For registration or Google sign-in, I agree to the Terms and acknowledge the Privacy Policy.</label>
                    <a href="/terms" target="_blank" rel="noopener">Terms</a> · <a href="/privacy" target="_blank" rel="noopener">Privacy Policy</a>
                  </div>}
                  <GoogleSignInButton
                    onClick={handleGoogleSignIn}
                    loading={googleBusy}
                    disabled={!accepted || isProcessing || googleConfigLoading || !googleEnabled}
                  />
                  {!googleConfigLoading && !googleEnabled && (
                    <div className="form-text text-muted text-center mt-2">
                      Google sign-in is unavailable until server OAuth credentials are configured.
                    </div>
                  )}
                </div>}

                <div className="d-flex align-items-center my-3" aria-hidden="true">
                  <hr className="flex-grow-1 m-0" />
                  <span className="px-2 small text-muted text-uppercase" style={{ fontSize: '0.7rem', letterSpacing: '0.1em' }}>or</span>
                  <hr className="flex-grow-1 m-0" />
                </div>

                {(mode==='login'||age==='adult') && <form onSubmit={submit}>
                  <AnimatePresence initial={false}>
                    {mode === 'register' && (
                      <motion.div
                        key="register-name"
                        initial={{ opacity: 0, height: 0 }}
                        animate={{ opacity: 1, height: 'auto' }}
                        exit={{ opacity: 0, height: 0 }}
                        transition={{ duration: 0.22 }}
                        className="mb-3 overflow-hidden"
                      >
                        <label className="form-label small fw-semibold" htmlFor="auth-name">Full Name</label>
                        <input
                          id="auth-name"
                          className="form-control"
                          value={name}
                          onChange={(event) => setName(event.target.value)}
                          maxLength={80}
                          autoComplete="name"
                          disabled={isProcessing}
                          placeholder="e.g. Alex Weber"
                        />
                      </motion.div>
                    )}
                  </AnimatePresence>

                  <div className="mb-3">
                    <label className="form-label small fw-semibold" htmlFor="auth-username">Username</label>
                    <input
                      id="auth-username"
                      className="form-control"
                      value={username}
                      onChange={(event) => setUsername(event.target.value)}
                      minLength={3}
                      maxLength={40}
                      pattern="[A-Za-z0-9_.-]+"
                      required
                      autoComplete="username"
                      disabled={isProcessing}
                      placeholder="username"
                    />
                  </div>

                  <div className="mb-3">
                    <label className="form-label small fw-semibold" htmlFor="auth-password">Password</label>
                    <input
                      id="auth-password"
                      type="password"
                      className="form-control"
                      value={password}
                      onChange={(event) => setPassword(event.target.value)}
                      minLength={12}
                      maxLength={128}
                      required
                      autoComplete={mode === 'login' ? 'current-password' : 'new-password'}
                      disabled={isProcessing}
                      placeholder="••••••••••••"
                    />
                    {mode === 'register' && <div className="form-text">Use at least 12 characters.</div>}
                  </div>

                  <motion.button
                    whileTap={{ scale: 0.985 }}
                    className="btn btn-primary w-100 py-2"
                    type="submit"
                    disabled={isProcessing}
                  >
                    {busy ? 'Authenticating…' : mode === 'login' ? 'Sign in' : 'Create account'}
                  </motion.button>
                </form>}

                <button
                  className="btn btn-link w-100 mt-2 text-decoration-none small"
                  type="button"
                  onClick={toggleMode}
                  disabled={isProcessing}
                >
                  {mode === 'login' ? 'New here? Create an account' : 'Already registered? Sign in'}
                </button>
              </div>
            </section>
          </Tilt3DCard>
        </motion.div>
      </main>
    </div>
  );
}
