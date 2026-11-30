# Google OAuth 2.0 Setup Guide — DeutschLernen AI

This guide explains how to configure Google OAuth 2.0 / OpenID Connect for DeutschLernen AI across **Local Development**, **Vercel Preview**, and **Vercel Production**.

## How the Implemented Flow Uses Redirect URLs

DeutschLernen AI uses **OAuth 2.0 Authorization Code Flow with PKCE (`S256`)**, OpenID Connect `nonce`, and a one-time `state` bound to an `HttpOnly` cookie (`deutsch_oauth_state`):

1. The React frontend calls `POST /api/v1/auth/google/start`.
2. The FastAPI backend resolves the callback URI as `<validated-origin>/auth/google/callback` (unless overridden by `GOOGLE_REDIRECT_URI`), stores the hashed `state`, `nonce`, and `code_verifier` in MongoDB (`oauth_states`), sets the `deutsch_oauth_state` cookie, and returns Google's authorization URL.
3. Google redirects the user's browser back to the frontend SPA route **`/auth/google/callback`**.
4. The React app sends `{ code, state, error }` to `POST /api/v1/auth/google/callback` over the same-origin `/api/v1/...` path (proxied by Vite locally or routed by `vercel.json` in Vercel).
5. The backend exchanges the code using `GOOGLE_CLIENT_SECRET`, verifies the Google ID token signature, `iss`, `aud`, `exp`, `nonce`, and `email_verified`, creates/links the user in MongoDB (`accounts`), and sets `deutsch_session` (`HttpOnly`) and `deutsch_csrf` cookies.

Because Google redirects to the frontend SPA route (`/auth/google/callback`), **do not** register `/api/v1/auth/google/callback` in Google Cloud Console.

---

## 1. Open Google Cloud Console

1. Go to [Google Cloud Console](https://console.cloud.google.com/).
2. Sign in with the Google account that will own the OAuth configuration.

## 2. Create or Select a Google Cloud Project

1. Click the project selector dropdown in the top navigation bar.
2. Select your existing project or click **New Project**, name it (e.g., `deutsch-lernen-ai`), and click **Create**.
3. Ensure the newly created or selected project is active in the top bar.

## 3. Configure the OAuth Consent Screen

1. In the left navigation menu, go to **Google Auth platform** (or **APIs & Services** → **OAuth consent screen**).
2. Choose **External** user type (unless restricting strictly to a Google Workspace organization) and click **Create** / **Get Started**.
3. Fill in the required app details:
   - **App name:** `DeutschLernen AI`
   - **User support email:** your support email address
   - **Authorized domains:**
     - `vercel.app` (or your custom production domain, if applicable)
   - **Developer contact information:** your email address
4. Under **Scopes / Data Access**, add the standard OpenID Connect scopes:
   - `openid`
   - `.../auth/userinfo.email`
   - `.../auth/userinfo.profile`
5. Under **Audience / Test users** (while publishing status is **Testing**):
   - Add the Google email addresses you will use to test locally and on Preview deployments.
   - Publish the app to **In production** before opening Google sign-in to all users.

## 4. Configure the OAuth Client

1. Go to **Google Auth platform → Clients** (or **APIs & Services → Credentials → Create Credentials → OAuth client ID**).
2. Choose **Application type:** **Web application**.
3. Enter a descriptive name, e.g. `DeutschLernen AI Web`.
   - You may use separate OAuth clients for **Local/Preview** vs. **Production** (recommended) or a single client with all exact URIs listed below.

## 5. Authorized JavaScript Origins

Add the exact origins (no trailing slashes, no paths):

- **Local Development:**
  - `http://localhost:5173`
  - `http://127.0.0.1:5173` *(optional, if you access Vite via `127.0.0.1`)*
- **Vercel Preview:**
  - `https://<your-preview-deployment>.vercel.app` *(exact preview URL; Google Cloud Console does **not** allow wildcard origins like `https://*.vercel.app`)*
- **Vercel Production:**
  - `https://deutsch-lernen-ai.vercel.app`

## 6. Authorized Redirect URIs

Add the exact `/auth/google/callback` URLs corresponding to your origins:

- **Local Development:**
  - `http://localhost:5173/auth/google/callback`
  - `http://127.0.0.1:5173/auth/google/callback` *(optional, if using `127.0.0.1`)*
- **Vercel Preview:**
  - `https://<your-preview-deployment>.vercel.app/auth/google/callback`
- **Vercel Production:**
  - `https://deutsch-lernen-ai.vercel.app/auth/google/callback`

Click **Create** (or **Save**).

## 7. Obtain the Google Client ID and Client Secret

1. After creating the Web OAuth client, Google displays a modal (or client detail page) showing:
   - **Client ID** (looks like `1234567890-xxxxxxxx.apps.googleusercontent.com`)
   - **Client secret** (looks like `GOCSPX-...`)
2. Copy both values securely.
   - **Never** expose `GOOGLE_CLIENT_SECRET` in `frontend/`, `VITE_*` variables, client bundles, git commits, or logs.

## 8. Configure Environment Variables Locally

1. **Backend (`backend/.env`):** copy from `backend/.env.example` and set:
   ```env
   APP_ENV=development
   MONGODB_URI=mongodb://localhost:27017
   MONGODB_DB_NAME=german_learning
   CORS_ORIGINS=http://localhost:5173,http://127.0.0.1:5173

   GOOGLE_CLIENT_ID=<your-google-client-id>
   GOOGLE_CLIENT_SECRET=<your-google-client-secret>
   # Optional explicit override; if omitted, resolves from the validated Origin header
   GOOGLE_REDIRECT_URI=http://localhost:5173/auth/google/callback
   GOOGLE_ALLOWED_REDIRECT_URIS=
   ```
2. **Frontend (`frontend/.env`):** copy from `frontend/.env.example` and set:
   ```env
   VITE_API_BASE_URL=/api/v1
   VITE_GOOGLE_CLIENT_ID=<your-google-client-id>
   ```
   Make sure `VITE_GOOGLE_CLIENT_SECRET` does **not** exist.

## 9. Configure Environment Variables in Vercel

In the Vercel Dashboard → **Project Settings → Environment Variables**, configure variables per environment (**Preview** vs. **Production**):

### Backend (Serverless Function Environment)
- `GOOGLE_CLIENT_ID`: your Google OAuth Client ID (Preview and Production)
- `GOOGLE_CLIENT_SECRET`: your Google OAuth Client Secret (Preview and Production; mark as sensitive/encrypted)
- `GOOGLE_REDIRECT_URI`:
  - **Production:** `https://deutsch-lernen-ai.vercel.app/auth/google/callback` (or leave unset so same-origin resolution uses `https://deutsch-lernen-ai.vercel.app/auth/google/callback`)
  - **Preview:** leave unset (recommended so each preview resolves `https://<preview-host>/auth/google/callback`) or set to your fixed preview alias
- `GOOGLE_ALLOWED_REDIRECT_URIS`: optional comma-separated extra allowed callback URLs (e.g., specific Preview URLs or custom domains)
- Ensure existing backend variables remain set: `APP_ENV=production`, `MONGODB_URI`, `MONGODB_DB_NAME`, `SESSION_COOKIE_NAME=deutsch_session`, `SESSION_TTL_DAYS=14`, and `CORS_ORIGINS=` (blank for same-origin Vercel deployment, or explicit `https://` origin if separate).

### Frontend (Vite Build Environment)
- `VITE_GOOGLE_CLIENT_ID`: your public Google OAuth Client ID
- `VITE_API_BASE_URL`: `/api/v1`

> **Important:** After changing `VITE_*` variables in Vercel, trigger a fresh deployment so Vite bundles the updated value. Do not modify Production environment variables until ready for release approval.

## 10. Test Google Login Locally and on Preview

### Local Testing
1. Start MongoDB locally.
2. Start the FastAPI backend from `backend/`:
   ```bash
   .venv/bin/uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
   ```
3. Start the Vite frontend from `frontend/`:
   ```bash
   npm run dev
   ```
4. Open `http://localhost:5173`.
5. Verify **Continue with Google** appears on both the **Sign in** and **Create an account** views.
6. Test these scenarios:
   - **Cancel flow:** Click **Continue with Google**, click **Cancel** on Google's consent screen, and verify you return to `/login` with a cancellation message.
   - **New Google account:** Sign in with an approved test Google account, verify redirect to `/`, confirm your name appears on the dashboard, refresh the page to confirm session persistence, and click **Log out**.
   - **Returning Google account:** Sign in again with the same Google account and verify your CEFR level, vocabulary, and progress are preserved.
   - **Email/password regression:** Confirm standard username/password registration and login still work.

### Vercel Preview Testing
1. Deploy the branch to a **Preview** deployment on Vercel.
2. Copy the exact Preview URL (e.g., `https://deutsch-lernen-ai-git-feature-owner.vercel.app`).
3. Add that exact origin (`https://deutsch-lernen-ai-git-feature-owner.vercel.app`) to **Authorized JavaScript origins** and `https://deutsch-lernen-ai-git-feature-owner.vercel.app/auth/google/callback` to **Authorized redirect URIs** in Google Cloud Console.
4. If using `GOOGLE_ALLOWED_REDIRECT_URIS` in Preview env vars, include that exact callback URL (or leave `GOOGLE_REDIRECT_URI` blank so same-origin resolution handles it).
5. Open the Preview URL on desktop and mobile, sign in with a Google test user, verify `deutsch_session` is set with `Secure`, `HttpOnly`, `SameSite=Strict`, verify protected routes load, and verify logout clears the session.
