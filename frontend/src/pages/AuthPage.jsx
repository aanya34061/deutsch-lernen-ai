import React, { useEffect, useRef, useState } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import AlertMessage from '../components/AlertMessage';
import GoogleSignInButton from '../components/GoogleSignInButton';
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
        setSuccessMessage('Signed in with Google! Redirecting to your dashboard…');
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
    if (busy || googleBusy || authLockRef.current) return;
    authLockRef.current = true;
    setError('');
    setSuccessMessage('');
    setBusy(true);
    try {
      const user = await authenticate(mode === 'login' ? 'login' : 'register', {
        username: username.trim(),
        password,
        ...(mode === 'register' ? { name: name.trim() || undefined } : {}),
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
    if (busy || googleBusy || authLockRef.current || !googleEnabled) return;
    authLockRef.current = true;
    setError('');
    setSuccessMessage('');
    setGoogleBusy(true);
    try {
      const redirectTo = sanitizeRedirectPath(`${location.pathname}${location.search}`);
      const { authorization_url: authorizationUrl } = await startGoogleAuth(redirectTo);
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
        <section className="card shadow-sm border-0" style={{ width: '100%', maxWidth: 420 }}>
          <div className="card-body p-4 text-center">
            <h1 className="h4 fw-bold mb-2">🇩🇪 DeutschLernen AI</h1>
            {successMessage ? (
              <AlertMessage type="success" message={successMessage} />
            ) : (
              <div className="py-3">
                <div className="spinner-border text-primary mb-3" role="status" aria-hidden="true" />
                <p className="text-muted mb-0">Completing Google sign-in…</p>
              </div>
            )}
          </div>
        </section>
      </main>
    );
  }

  return (
    <main className="container min-vh-100 d-flex align-items-center justify-content-center py-4">
      <section className="card shadow-sm border-0" style={{ width: '100%', maxWidth: 420 }}>
        <div className="card-body p-4">
          <h1 className="h4 fw-bold mb-1">🇩🇪 DeutschLernen AI</h1>
          <p className="text-muted mb-4">
            {mode === 'login' ? 'Sign in to continue learning.' : 'Create your learner account.'}
          </p>

          {successMessage && <AlertMessage type="success" message={successMessage} />}
          {error && <AlertMessage type="danger" message={error} />}

          <div className="mb-3">
            <GoogleSignInButton
              onClick={handleGoogleSignIn}
              loading={googleBusy}
              disabled={isProcessing || googleConfigLoading || !googleEnabled}
            />
            {!googleConfigLoading && !googleEnabled && (
              <div className="form-text text-muted text-center mt-2">
                Google sign-in is unavailable until server OAuth credentials are configured.
              </div>
            )}
          </div>

          <div className="d-flex align-items-center my-3" aria-hidden="true">
            <hr className="flex-grow-1 m-0" />
            <span className="px-2 small text-muted text-uppercase">or</span>
            <hr className="flex-grow-1 m-0" />
          </div>

          <form onSubmit={submit}>
            {mode === 'register' && (
              <div className="mb-3">
                <label className="form-label" htmlFor="auth-name">Name</label>
                <input
                  id="auth-name"
                  className="form-control"
                  value={name}
                  onChange={(event) => setName(event.target.value)}
                  maxLength={80}
                  autoComplete="name"
                  disabled={isProcessing}
                />
              </div>
            )}
            <div className="mb-3">
              <label className="form-label" htmlFor="auth-username">Username</label>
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
              />
            </div>
            <div className="mb-3">
              <label className="form-label" htmlFor="auth-password">Password</label>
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
              />
              {mode === 'register' && <div className="form-text">Use at least 12 characters.</div>}
            </div>
            <button className="btn btn-primary w-100" type="submit" disabled={isProcessing}>
              {busy ? 'Please wait…' : mode === 'login' ? 'Sign in' : 'Create account'}
            </button>
          </form>

          <button
            className="btn btn-link w-100 mt-2"
            type="button"
            onClick={toggleMode}
            disabled={isProcessing}
          >
            {mode === 'login' ? 'Create an account' : 'Already registered? Sign in'}
          </button>
        </div>
      </section>
    </main>
  );
}
