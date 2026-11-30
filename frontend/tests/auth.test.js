import test from 'node:test';
import assert from 'node:assert';
import {
  GOOGLE_CALLBACK_PATH,
  getAuthModeFromPath,
  getGoogleAuthErrorMessage,
  parseGoogleCallbackParams,
  sanitizeRedirectPath,
} from '../src/utils/authHelpers.js';

test('Frontend Google authentication helpers', async (t) => {
  await t.test('sanitizeRedirectPath allows only safe relative app routes', () => {
    assert.strictEqual(sanitizeRedirectPath('/'), '/');
    assert.strictEqual(sanitizeRedirectPath('/lessons'), '/lessons');
    assert.strictEqual(sanitizeRedirectPath('/tutor?level=A2'), '/tutor?level=A2');

    assert.strictEqual(sanitizeRedirectPath('https://evil.example/phish'), '/');
    assert.strictEqual(sanitizeRedirectPath('//evil.example/phish'), '/');
    assert.strictEqual(sanitizeRedirectPath('/\\evil.example'), '/');
    assert.strictEqual(sanitizeRedirectPath('javascript:alert(1)'), '/');
    assert.strictEqual(sanitizeRedirectPath(GOOGLE_CALLBACK_PATH), '/');
    assert.strictEqual(sanitizeRedirectPath('/login'), '/');
    assert.strictEqual(sanitizeRedirectPath('/register'), '/');
    assert.strictEqual(sanitizeRedirectPath(null), '/');
  });

  await t.test('getAuthModeFromPath maps /register vs /login routes', () => {
    assert.strictEqual(getAuthModeFromPath('/register'), 'register');
    assert.strictEqual(getAuthModeFromPath('/login'), 'login');
    assert.strictEqual(getAuthModeFromPath('/'), 'login');
  });

  await t.test('parseGoogleCallbackParams extracts parameters and dedupe keys', () => {
    const ok = parseGoogleCallbackParams('?code=abc123&state=xyz789');
    assert.strictEqual(ok.code, 'abc123');
    assert.strictEqual(ok.state, 'xyz789');
    assert.strictEqual(ok.error, '');
    assert.strictEqual(ok.hasCallbackParams, true);
    assert.strictEqual(ok.dedupeKey, 'xyz789:abc123:');

    const cancelled = parseGoogleCallbackParams('?error=access_denied&state=xyz789');
    assert.strictEqual(cancelled.error, 'access_denied');
    assert.strictEqual(cancelled.hasCallbackParams, true);

    const empty = parseGoogleCallbackParams('');
    assert.strictEqual(empty.hasCallbackParams, false);
  });

  await t.test('getGoogleAuthErrorMessage produces clear user-friendly messages', () => {
    const cancelMsg = getGoogleAuthErrorMessage({ error: 'access_denied' });
    assert.ok(cancelMsg.toLowerCase().includes('cancelled'));

    const apiMsg = getGoogleAuthErrorMessage({
      apiDetail: 'Your Google email address must be verified before signing in.',
    });
    assert.strictEqual(apiMsg, 'Your Google email address must be verified before signing in.');

    const genericOAuth = getGoogleAuthErrorMessage({ error: 'server_error' });
    assert.ok(genericOAuth.toLowerCase().includes('could not be completed'));
  });
});
