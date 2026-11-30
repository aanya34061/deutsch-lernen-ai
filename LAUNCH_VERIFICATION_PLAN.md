# Deutsch Lernen AI Launch Verification Plan

This plan records the checks required before the first public launch. Production data must never be used for testing. Use isolated local or staging services, disposable accounts, and synthetic learner content only. Do not merge or deploy based on this checklist without a separate release decision.

## Current backend verification

- The full backend integration suite passed twice against a dedicated local MongoDB process: 110 passed on each run.
- Two hosted AI transport contract tests were added. They use mocked HTTP and do not contact a provider or return fake responses to application users.
- The full suite passed again after those tests were added: 112 passed.
- MongoDB ran on `127.0.0.1:27018` with a dedicated `/tmp/deutschlernen-mongo-test` data directory. The test fixture generated a unique `german_learning_test_<uuid>` database per test and dropped only that database.

### Recreate the isolated test database

Install/run a local MongoDB server. In one terminal, start a standalone process using a separate data directory and port. Keep it running in the foreground; MongoDB's `--fork` option is unsupported on macOS:

```bash
mkdir -p /tmp/deutschlernen-mongo-test
mongod --dbpath /tmp/deutschlernen-mongo-test --port 27018 --bind_ip 127.0.0.1 --logpath /tmp/deutschlernen-mongo-test/mongod.log
```

In another terminal, from `backend/`, set these exact test-only overrides and run the complete suite:

```bash
APP_ENV=development \
MONGODB_URI=mongodb://127.0.0.1:27018 \
MONGODB_DB_NAME=german_learning_test_runner \
./.venv/bin/pytest -q --tb=short
```

`APP_ENV` must not be `production`. `MONGODB_URI` must target the isolated local server (or a dedicated non-production test cluster). `MONGODB_DB_NAME` must be test-specific. The suite fixture appends a unique suffix and drops only its per-test database. Do not set `MONGODB_URI` to production or to the app's usual local port. Stop the MongoDB process with Ctrl+C after testing. The `/tmp` test files can be retained or removed later after confirming no process uses them.

## AI integration

### Free-first provider candidate

Cloudflare Workers AI currently exposes OpenAI-compatible chat completion and embedding endpoints. The selected models are:

- Chat: `@cf/zai-org/glm-4.7-flash` (multilingual text generation).
- Embeddings: `@cf/google/embeddinggemma-2` (multilingual, 768-dimensional embeddings).
- Speech recognition: `@cf/openai/whisper-large-v3-turbo` (model-specific audio schema via `/ai/run/{model}`).

Cloudflare documents GLM-4.7-Flash as multilingual and confirms it remains available on Workers Free. EmbeddingGemma 2 supports more than 100 languages and returns 768-dimensional vectors. Chat and embedding calls use the OpenAI-compatible `/v1/chat/completions` and `/v1/embeddings` endpoints; Whisper uses its model-specific REST API. `AI_API_BASE_URL` must end in `/ai/v1`, without an endpoint suffix.

Current Workers AI pricing documentation states that Workers Free includes 10,000 Neurons per day and calls fail when the allocation is exhausted. Workers Paid starts at $5/month and bills usage above the daily allocation. Cloudflare currently lists GLM-4.7-Flash as available on Workers Free; the other selected models are not on the paid-only model list. The application enforces additional request caps and requires an owner-set Free-plan confirmation flag before any Cloudflare request. This flag is an owner assertion, not a provider billing-plan API check; only the Cloudflare account owner can verify the account is on Workers Free. Never enable Workers Paid or prepaid AI Gateway credits for this launch.

### Configuration template (do not commit secrets)

Set these only in the backend's secret environment settings after provider approval:

```env
AI_PROVIDER=cloudflare-workers-ai
CLOUDFLARE_ACCOUNT_ID=<CLOUDFLARE_ACCOUNT_ID>
CLOUDFLARE_WORKERS_FREE_CONFIRMED=true
AI_API_BASE_URL=https://api.cloudflare.com/client/v4/accounts/<CLOUDFLARE_ACCOUNT_ID>/ai/v1
AI_API_KEY=<CLOUDFLARE_API_TOKEN>
AI_MODEL=@cf/zai-org/glm-4.7-flash
AI_EMBED_MODEL=@cf/google/embeddinggemma-2
AI_WHISPER_MODEL=@cf/openai/whisper-large-v3-turbo
AI_REQUEST_TIMEOUT_SECONDS=45
AI_MAX_INPUT_CHARS=20000
AI_MAX_OUTPUT_TOKENS=512
AI_MAX_AUDIO_BYTES=2000000
AI_MAX_GLOBAL_DAILY_REQUESTS=120
AI_MAX_USER_DAILY_REQUESTS=20
```

The API token must be authorized for Workers AI inference. Keep it server-side; never use a `VITE_` variable or expose it to the browser. Do not place credentials in Git, logs, issue text, or screenshots.

### AI verification sequence

1. Run provider contract tests (mocked HTTP; no vendor calls).
2. After account-owner approval and confirmation of Workers Free, verify provider authentication and one German chat response; confirm status, timeout, invalid-token, malformed-response, and quota handling.
3. Verify retrieval indexing and queries for German and English note text with the multilingual embedding model, including dimension-safe indexing and preservation of historical vectors.
4. Verify authenticated tutor chat, generated exercises and persisted attempts, writing evaluation and score semantics, and speaking follow-up/persisted session turns.
5. Verify exhaustion of the Free daily quota degrades gracefully and does not trigger a paid-plan change or fallback to a paid model.
6. Inspect backend logs and health output to confirm no token or learner prompt is exposed.

Steps 2–6 require a provider account/token and explicit approval before hosted inference. Mocked contract tests do not establish live availability, account eligibility, Free-plan status, data-processing acceptance, or model quality.

## Personal Library and private storage test plan

Use a staging deployment or isolated test environment, two disposable accounts (Owner A and User B), and synthetic files with unique marker text. Never use learner files. Record request IDs/status codes and timestamps, but do not capture secrets or full learner content.

1. **Authentication and upload:** sign in as A; upload a small TXT plus one supported document type; verify successful processing, metadata, size/type validation, and private object creation.
2. **Authenticated download:** download each file as A; verify bytes and content hash match the uploaded test file. Verify unauthenticated download returns 401.
3. **Ownership:** sign in as B; attempt to list, retrieve, download, update, and delete A's materials using known IDs. Each request must be denied (401/403/404 according to API contract), with no metadata or bytes leaked. Verify B's library remains unchanged.
4. **Deletion:** as A, delete a file and verify metadata, local staging copy, and private object are removed. Confirm a later authenticated download returns 404 and associated indexed chunks are removed.
5. **Redeployment persistence:** upload a second file as A, record metadata and hash, perform an approved code deployment/redeployment, then sign back in and verify listing and bytes still match. Confirm that ephemeral local storage was not the persistence source.
6. **Cleanup:** delete all disposable account content and the disposable accounts where supported; verify test objects are absent from the private bucket. Preserve test evidence without content or secrets.

**Pass criteria:** owner operations succeed; anonymous and cross-account file access fails without leakage; deletion removes all copies/chunks; the private object remains retrievable after redeployment. Do not run persistence step until a deployment is separately approved.

## Student experience checklist

Perform desktop and narrow mobile viewport checks, keyboard-only navigation, screen-reader/accessibility checks, and authenticated persistence checks with a disposable learner account.

### Lesen

- [ ] Open reading list and filter/select a CEFR level; confirm loading, empty, and error states.
- [ ] Open a passage; verify text, vocabulary, translations, and question prompts are readable and correctly ordered.
- [ ] Submit correct and incorrect answers; verify feedback does not reveal answers before submission.
- [ ] Confirm attempt and progress persist after refresh and sign-out/sign-in.
- [ ] Check keyboard focus, labels, contrast, and mobile wrapping.

### Hören

- [ ] Open each authored listening exercise across A1, A2, and B1.
- [ ] Confirm the exercise clearly distinguishes browser speech synthesis from recorded audio and external publisher resources.
- [ ] Test play, pause, replay, unavailable audio, and external-link behavior.
- [ ] Complete comprehension questions and confirm progress persists.
- [ ] Test keyboard operation and mobile audio controls.

### Schreiben

- [ ] Open each writing prompt and verify instructions, CEFR level, and expected response length.
- [ ] Save, retrieve, edit, and delete a draft; verify persistence after reload.
- [ ] Submit with AI disabled and confirm fallback is described as limited rule-based feedback with no numeric score.
- [ ] With approved live AI, verify correction, explanation, suggestions, score behavior, and graceful provider errors against instructor-reviewed samples.
- [ ] Verify rate-limit feedback, keyboard access, and responsive layout.

### Sprechen

- [ ] Start, continue, retrieve, and end a speaking session; verify session ownership and persistence.
- [ ] Test browser speech recognition permission granted, denied, unavailable, and cancelled.
- [ ] Verify typed fallback, German speech playback, microphone status, and clear user consent.
- [ ] With approved live AI, verify follow-up turns and graceful errors; do not present a scripted response as live AI.
- [ ] Check keyboard and screen-reader operation on desktop and mobile.

### AI Tutor

- [ ] Check disabled, configured, invalid-key, unreachable, timeout, and quota-exhausted states.
- [ ] Verify a general grammar explanation, correction, and one-question-at-a-time practice interaction.
- [ ] Upload/select synthetic notes; verify grounded answers cite the correct note/page and unsupported questions are identified as general knowledge.
- [ ] Test prompt injection text in an uploaded note and confirm the note is treated as untrusted.
- [ ] Generate exercises from a lesson and a note; verify schema validation, fallback messaging, submission, and persisted attempts.
- [ ] Confirm errors and logs contain no credentials or raw private content.

### Dashboard

- [ ] Verify new account, no activity, representative activity, and level-change states.
- [ ] Confirm totals include only the signed-in learner's real activity and update after a completed exercise.
- [ ] Refresh and sign out/in; confirm persistence and account isolation.
- [ ] Check charts/cards with keyboard, screen reader, and mobile layouts.

### Curriculum

- [ ] Browse A1, A2, and B1 modules, topics, and lessons; verify objectives, explanations, examples, vocabulary, common mistakes, summaries, and answer rationale.
- [ ] Complete lesson exercises for each supported type; check answer validation and feedback.
- [ ] Mark lessons complete, revisit them, and verify next/previous navigation and progress persistence.
- [ ] Check authored German with a qualified instructor before launch; automated structure checks are not linguistic validation.

### Personal Library

- [ ] Upload supported and unsupported file types; verify clear size/type errors.
- [ ] Add valid and unsafe links; confirm SSRF protections and sanitized errors.
- [ ] Open material details, edit metadata, create a study lesson, extract vocabulary, and review uncertainty flags.
- [ ] Verify citations and cleanup behavior when materials are changed or deleted.
- [ ] Complete the separate two-account private-storage plan above.

## Security, dependencies, monitoring, and release

- [x] Backend user-isolation regression cases are in the test suite; current full suite passed 118 tests against the isolated MongoDB instance. Final writing/auth regression checks passed 3/3 after the last code adjustment. Live Cloudflare provider and production account-isolation checks remain outstanding.
- [x] Python runtime lock audit previously reported no known vulnerabilities; repeat against current advisory data before release.
- [ ] Retry `npm audit` when the npm advisory endpoint is available; current audit attempt could not reach the endpoint.
- [ ] Configure Sentry DSN and alert rules (or select another monitoring destination); verify a sanitized test event and alert without exposing request/user data.
- [ ] Verify production env values and secrets in the deployment dashboard, including remote MongoDB, explicit CORS, private persistent storage, secure session settings, and Cloudflare AI remaining disabled until Workers Free is owner-confirmed and credentials are configured.
- [ ] Check deployment build and live health, login-required API behavior, upload limits, storage configuration, and rollback procedure in staging.
- [ ] Complete signed-in browser/accessibility/microphone/audio checks and qualified German instructor review.
- [ ] Have the account owner verify Workers Free and add the scoped Cloudflare token through a backend secret manager. No paid plan, paid model, account creation, or billing enablement is approved.
- [ ] Review final merge diff and merge only after automated and manual launch gates are signed off.

No merge or deployment is authorized by completion of this plan.
