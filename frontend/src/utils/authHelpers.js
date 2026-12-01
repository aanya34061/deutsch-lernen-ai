export const GOOGLE_CALLBACK_PATH = '/auth/google/callback';
const AUTH_PATHS = new Set(['/login', '/register', GOOGLE_CALLBACK_PATH]);

/**
 * Restrict post-login navigation to safe relative in-app paths.
 */
export function sanitizeRedirectPath(path) {
  if (typeof path !== 'string') return '/';
  const trimmed = path.trim();
  if (!trimmed || !trimmed.startsWith('/') || trimmed.startsWith('//')) return '/';
  if (/[\r\n\0\\]/.test(trimmed)) return '/';
  const pathnameOnly = trimmed.split('?')[0].split('#')[0];
  if (AUTH_PATHS.has(pathnameOnly)) return '/';
  return trimmed;
}

/**
 * Determine initial AuthPage mode ('login' or 'register') from the current route.
 */
export function getAuthModeFromPath(pathname) {
  return pathname === '/register' ? 'register' : 'login';
}

/**
 * Extract OAuth callback parameters and build a stable deduplication key.
 */
export function parseGoogleCallbackParams(search) {
  const params = new URLSearchParams(search || '');
  const code = params.get('code')?.trim() || '';
  const state = params.get('state')?.trim() || '';
  const error = params.get('error')?.trim() || '';
  const hasCallbackParams = Boolean(code || state || error);
  return {
    code,
    state,
    error,
    hasCallbackParams,
    dedupeKey: `${state}:${code}:${error}`,
  };
}

/**
 * Map OAuth or backend failure responses to clear user-facing error messages.
 */
export function getGoogleAuthErrorMessage({ error, apiDetail, fallback } = {}) {
  if (error === 'access_denied') {
    return 'Google sign-in was cancelled. You can try again or sign in with your username and password.';
  }
  if (typeof apiDetail === 'string' && apiDetail.trim()) {
    return apiDetail.trim();
  }
  if (error) {
    return 'Google sign-in could not be completed. Please try again.';
  }
  return fallback || 'Could not sign in with Google. Please try again.';
}
