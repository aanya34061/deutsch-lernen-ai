# Project Progress

Last updated: 2026-11-25

This file summarizes the work recorded so far in [README.md](README.md) and [PRODUCTION_READINESS_AUDIT.md](PRODUCTION_READINESS_AUDIT.md). The latest detailed remediation report is dated 2026-11-23.

## Product implemented

DeutschLernen AI is a React/Vite frontend with a FastAPI and MongoDB backend for German study. It includes:

- CEFR A1–C2 level support, with authored curriculum and practice concentrated on A1–B1.
- Study library for uploaded files and links, lesson and exercise workflows, vocabulary management, and learner progress.
- Reading, listening, writing, and speaking practice views.
- Klara, a local/hosted AI tutor design with retrieval grounded in uploaded study materials; AI is disabled in the current production configuration.
- Authentication, user-scoped records, private file storage integration, and production deployment configuration.

## Completed and verified work

- Added shared MongoDB-backed request throttles for authentication, uploads/link imports, and AI endpoints.
- Hardened URL imports against DNS rebinding, unsafe redirect destinations, environment proxies, oversized responses, and unhelpful error leakage.
- Added user-isolation regression coverage for learner-owned records.
- Added a hash-pinned Python runtime dependency lock and optional privacy-scrubbed Sentry integration.
- Corrected and checked listening resource links; documented where the app uses browser speech synthesis versus recorded audio.
- Production Blob adapter upload, private download round-trip, and deletion passed using a unique audit object. Anonymous library file access returned 401.
- Public sign-in page received desktop/mobile layout and keyboard-focus checks. External LibriVox audio playback was verified.
- Structural scan covered 87 A1–B1 lessons and 264 exercises without finding answer-key consistency mismatches.
- Python dependency audit found no known vulnerabilities in the pinned runtime packages.
- Source changes were committed as `ab2c1bd` on branch `codex/production-readiness-fixes` and pushed to that branch; no main-branch merge is recorded.

## Checks recorded

- Frontend: 23 tests passed; production build passed.
- Rate limiting: 8 targeted tests passed.
- Targeted curriculum and URL security checks passed.
- Python compile checks and `git diff --check` passed.
- Production health reported healthy, with MongoDB and Blob configured and AI disabled.

## Remaining work

1. Select and configure an approved no-cost hosted AI provider and credentials, then verify tutor, writing feedback, and speaking follow-up in production.
2. Configure Sentry or another monitoring destination and alert rules.
3. Run the full backend integration suite against a dedicated non-production MongoDB database.
4. Verify authenticated Blob ownership behavior and persistence across a deployment using a disposable test account.
5. Complete authenticated browser, microphone, speech recognition, accessibility, and interactive listening checks.
6. Have a qualified German instructor review all lessons and answer explanations.
7. Run the npm advisory scan when the registry audit endpoint is reachable.
8. Merge the remediation branch to the default branch if that is part of the release plan.

## Current readiness

**Controlled beta only, with limitations disclosed.** Production health and several storage/security paths have been checked, but the full advertised product is not production-ready: production AI is disabled, authenticated end-to-end and deployment persistence checks are incomplete, human curriculum review is outstanding, and frontend dependency audit status is unknown.

## Latest workspace observation

At the time this log was created, `git status --short` showed no uncommitted changes. The audit report is the source of detail for test scope, limitations, and follow-up evidence.

## Git status check (2026-11-25)

- Checked the current branch and its tracking branch with `git status --short --branch` and `git branch -vv`.
- Current branch: `codex/production-readiness-fixes`; local HEAD `fec1ad3` is one commit ahead of `origin/codex/production-readiness-fixes` according to the local tracking refs.
- Checked `main` against `origin/main` with `git rev-list --left-right --count main...origin/main`; both local refs are at `f2c09da` (`Allow same-origin Vercel production requests`), with zero commits of divergence.
- The working tree currently has multiple modified tracked files and two untracked files (`PROGRESS.md` and `backend/tests/test_database_indexes.py`). The exact paths are available from `git status --short`.
- These are comparisons against locally available remote-tracking refs; no fetch was performed, so they do not confirm whether the remote has moved since the last fetch.
